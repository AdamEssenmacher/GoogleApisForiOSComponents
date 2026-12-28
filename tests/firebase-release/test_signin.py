import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('signin_release', ROOT / 'scripts/firebase-release/release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
spec = importlib.util.spec_from_file_location('signin_validation', ROOT / 'scripts/signin-release/validate.py')
validation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validation)


def packages():
    return [{'id': n, 'version': '9.1.0' if n.endswith('.SignIn') else '1.0.0', 'fingerprint': 'unchanged',
             'project': n + '.csproj', 'firebase': False} for n in sorted(release.SIGNIN_IDS)]


class SignInTests(unittest.TestCase):
    def setUp(self):
        release.configure_channel('signin')
        self.addCleanup(release.configure_channel, 'firebase')

    def test_configuration_is_independent_and_firebase_defaults_remain(self):
        self.assertEqual(release.CONFIG, 'eng/signin-release.json')
        self.assertEqual(release.TAG_PREFIX, 'google-signin-v')
        release.configure_channel('firebase')
        self.assertEqual(release.CONFIG, 'eng/firebase-release.json')
        self.assertEqual(release.TAG_PREFIX, 'firebase-v')
        self.assertEqual(len(release.VALIDATIONS), 12)
        self.assertLessEqual({'macos-smoke', 'macos-surface', 'net11-surface', 'macos-net11-surface'}, set(release.VALIDATIONS))

    def test_exact_scope(self):
        release.validate_scope(packages())
        for changed in (packages()[:-1], packages() + [packages()[0]],
                        packages() + [{'id': 'AdamE.Firebase.iOS.Core'}],
                        packages() + [{'id': 'AdamE.Google.iOS.Maps'}]):
            with self.assertRaisesRegex(ValueError, 'exactly'):
                release.validate_scope(changed)

    def test_cross_channel_artifacts_rejected(self):
        for channel in (None, 'firebase'):
            with self.assertRaisesRegex(ValueError, 'Wrong release channel'):
                release.validate_manifest_channel({'channel': channel, 'packages': packages()})
        release.validate_manifest_channel({'channel': 'signin', 'packages': packages()})

    def test_predecessors(self):
        previous = None
        for target in release.SIGNIN_VERSIONS:
            release.require_signin_predecessor(target, previous)
            previous = {'releaseVersion': target}
            release.require_signin_predecessor(target, previous)  # Completed retry.
        release.require_signin_predecessor('10.1.0.1', {'releaseVersion': '10.1.0'})
        for target, previous in [('9.2.0', None), ('10.0.0', {'releaseVersion': '9.1.0'}),
                                 ('10.1.0', {'releaseVersion': '9.2.0'}), ('9.1.0', {'releaseVersion': '10.1.0'})]:
            with self.assertRaisesRegex(ValueError, 'preceding'):
                release.require_signin_predecessor(target, previous)
        with self.assertRaisesRegex(ValueError, 'Unexpected'):
            release.require_signin_predecessor('9.0.0', None)

    def test_bootstrap_cannot_publish_even_with_forged_eligibility(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(release, 'ROOT', Path(tmp)):
            manifest = {'channel': 'signin', 'eligible': True, 'sourceCommit': 'abc', 'releaseVersion': '9.1.0',
                        'packages': packages(), 'validation': dict.fromkeys(release.VALIDATIONS, 'passed')}
            release.write(Path(tmp) / 'manifest.json', manifest)
            release.write(Path(tmp) / release.CONFIG, {'releaseVersion': None})
            with patch.dict(os.environ, GITHUB_REF='refs/heads/main', GITHUB_EVENT_NAME='push', GITHUB_SHA='abc'), \
                    patch.object(release, 'previous_release', return_value=None), patch.object(release, 'feeds') as feeds:
                with self.assertRaisesRegex(ValueError, 'disabled'):
                    release.publish(types.SimpleNamespace(package_dir=tmp))
                feeds.assert_not_called()

    def test_pr_cannot_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            release.write(Path(tmp) / 'manifest.json', {'channel': 'signin', 'packages': packages()})
            with patch.dict(os.environ, GITHUB_REF='refs/pull/42/merge', GITHUB_EVENT_NAME='pull_request'):
                with self.assertRaisesRegex(ValueError, 'Only main'):
                    release.publish(types.SimpleNamespace(package_dir=tmp))

    def test_history_ignores_firebase_releases(self):
        manifest = {'channel': 'signin', 'releaseVersion': '9.1.0', 'packages': packages()}
        releases = [{'tag_name': 'firebase-v99.0.0', 'draft': False, 'assets': []},
                    {'tag_name': 'google-signin-v9.1.0', 'draft': False,
                     'assets': [{'name': 'manifest.json', 'browser_download_url': 'https://example.test/signin'}]}]
        with patch.object(release, 'github', return_value=releases), \
                patch.object(release, 'request', return_value=json.dumps(manifest).encode()) as request:
            self.assertEqual(release.previous_release(), manifest)
            request.assert_called_once_with('https://example.test/signin')

    def test_matrix_tracks_host_architecture_without_changing_device(self):
        self.assertEqual(release.signin_checks('arm64'), release.SIGNIN_CHECKS)
        intel = release.signin_checks('x86_64')
        self.assertIn('net11-ios-direct-iossimulator-x86_64', intel)
        self.assertIn('net11-maccatalyst-direct-maccatalyst-x86_64', intel)
        self.assertIn('net11-ios-direct-ios-arm64', intel)
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            release.signin_checks('unknown')

    def plan_fixture(self, release_version=None, immutable=True):
        with tempfile.TemporaryDirectory() as tmp, patch.object(release, 'ROOT', Path(tmp)):
            folder = Path(tmp)
            records = packages()
            for p in records:
                (folder / p['project']).write_text('<Project/>')
            baseline = {'packages': records}
            release.write(folder / release.BASELINE, baseline)
            release.write(folder / release.CONFIG, {'releaseVersion': release_version,
                'nativeBuild': {'runner': 'xcode-27.1', 'xcode': '27.1'}})
            release.write(folder / 'metadata.json', records)
            def git_file(ref, path):
                if path == release.BASELINE:
                    return baseline if immutable else {'packages': []}
                return {'releaseVersion': release_version}
            def run(*args):
                return 'eng/signin-release.json' if args[1] == 'diff' else 'abc'
            output = folder / 'plan.json'
            with patch.object(release, 'snapshot', return_value=records), patch.object(release, 'git_file', side_effect=git_file), \
                    patch.object(release, 'run', side_effect=run):
                release.plan(types.SimpleNamespace(metadata=folder / 'metadata.json', output=output,
                                                  base='main', online=False, manual=True))
            return release.read(output)

    def test_shared_dependency_release_does_not_require_a_signin_binding_revision(self):
        shared = ['AdamE.Google.iOS.AppCheckCore', 'AdamE.Google.iOS.GTMSessionFetcher']
        self.assertFalse(release.requires_new_channel_release(shared))
        self.assertFalse(release.requires_new_channel_release([]))
        self.assertTrue(release.requires_new_channel_release(shared + ['AdamE.Google.iOS.SignIn']))
        # Unchanged root version still rejects any real root input/payload change.
        root = packages()[-1]
        with self.assertRaisesRegex(ValueError, 'without a version bump'):
            release.check_versions([{**root, 'fingerprint':'changed'}], {'packages':[root]})
        release.configure_channel('firebase')
        try: self.assertTrue(release.requires_new_channel_release(shared))
        finally: release.configure_channel('signin')

    def test_manual_bootstrap_validation_is_not_release_eligible(self):
        manifest = self.plan_fixture()
        self.assertTrue(manifest['relevant'])
        self.assertFalse(manifest['eligible'])
        self.assertEqual(manifest['channel'], 'signin')

    def test_immutable_bootstrap_baseline(self):
        with self.assertRaisesRegex(ValueError, 'immutable'):
            self.plan_fixture(immutable=False)

    def test_release_is_not_offered_while_the_firebase_publication_switch_is_off(self):
        for off in (True, False):
            with self.subTest(off=off), patch.object(release, 'packed_publication_disabled', return_value=off):
                plan = self.plan_fixture('9.1.0')
                # The plan itself succeeds: the release version stays set after a release has shipped.
                self.assertTrue(plan['unpublished'])
                self.assertEqual(plan['eligible'], not off)
                self.assertEqual('eligible release' in plan['reasons'], not off)

    def test_packages_are_uploaded_only_for_an_eligible_release(self):
        # An artifact here is public, and both candidates hold packages that carry Google's frameworks.
        text = (ROOT / '.github/workflows/firebase-release.yml').read_text()
        steps = [s for s in re.split(r'\n      - ', text) if 'actions/upload-artifact@' in s]
        for name, plan in (('firebase', 'plan'), ('signin', 'signin-plan')):
            folder = f'output/{name}-candidate'
            uploads = [s for s in steps if folder in s]
            with self.subTest(channel=name):
                self.assertEqual(len(uploads), 2)
                for step in uploads:
                    paths = re.findall(rf'{folder}\S*', step)
                    record = paths == [folder + '/manifest.json', folder + '/SHA256SUMS']
                    self.assertTrue(record or paths == [folder], paths)
                    self.assertIn(f"if: needs.{plan}.outputs.eligible {'!=' if record else '=='} 'true'", step)

    def test_only_explicit_release_version_enables_candidate(self):
        self.assertTrue(self.plan_fixture('9.1.0')['eligible'])
        with self.assertRaisesRegex(ValueError, 'root/release'):
            self.plan_fixture('9.2.0')

    def test_support_packages_need_this_commit_only_when_a_feed_lacks_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'built').mkdir()
            for p in packages():
                (folder / 'built' / (p['id'] + '.nupkg')).write_text(p['id'])
            required = {}

            def inspect(data, package, scope, commit=None):
                required[package['id']] = commit
                return []

            def staged(eligible, feeds):
                release.write(folder / 'plan.json', {'channel': 'signin', 'sourceCommit': 'abc', 'eligible': eligible,
                                                     'packages': packages(), 'changed': sorted(release.SIGNIN_IDS)})
                with patch.object(release, 'feeds', return_value=feeds), patch.object(release, 'inspect_package', side_effect=inspect), \
                        patch.object(release, 'payload_hash', side_effect=release.digest), \
                        patch.object(release, 'package_info', side_effect=lambda data: {'id': data.decode()}):
                    release.prepare(types.SimpleNamespace(plan=folder / 'plan.json', package_dir=folder / 'built',
                                                          output=folder / 'candidate', online=True))
                return {required[n] for n in release.SIGNIN_SHARED_IDS}, required[release.SIGNIN_ROOT_ID]

            published = types.SimpleNamespace(name='nuget', fetch=lambda p: None if p['id'] == release.SIGNIN_ROOT_ID else p['id'].encode())
            empty = types.SimpleNamespace(name='nuget', fetch=lambda p: None)
            # An ordinary validation run reads no feed, and Firebase built these from its own commit.
            self.assertEqual(staged(False, []), ({None}, 'abc'))
            self.assertEqual(staged(True, [published]), ({None}, 'abc'))
            self.assertEqual(staged(True, [empty]), ({'abc'}, 'abc'))

    def test_incomplete_or_wrong_consumer_evidence_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            manifest = {'channel': 'signin', 'sourceCommit': 'abc', 'packages': [{**p, 'sha256': 'expected'} for p in packages()]}
            release.write(folder / 'manifest.json', manifest)
            result = {'Success': True, 'Cases': [{'Success': True}], 'sourceCommit': 'abc',
                      'Checks': ['offline'], 'packageHashes': {p['id']: 'wrong' for p in packages()}}
            release.write(folder / 'consumers.json', result)
            with patch.dict(os.environ, UNIT_TEST_OUTCOME='success', PACKAGE_INSPECTION_OUTCOME='success', BUILD_COMMIT='abc'):
                with self.assertRaisesRegex(ValueError, 'wrong packages'):
                    release.collect_validation(types.SimpleNamespace(results_dir=folder, package_dir=folder))


if __name__ == '__main__':
    unittest.main()
