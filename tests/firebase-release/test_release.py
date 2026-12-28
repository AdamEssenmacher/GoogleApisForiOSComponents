import importlib.util
import io
import json
import os
from functools import partial
from pathlib import Path
import plistlib
import tempfile
import subprocess
import sys
import types
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('release', ROOT / 'scripts/firebase-release/release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def lane_platform(name):
    return 'macos' if name.startswith('macos-') else 'ios'


def lane_dotnet(name):
    return '11.0.1' if 'net11' in name else '10.0.16'


def fat_macho(*cpu_types):
    return b'\xca\xfe\xba\xbe' + len(cpu_types).to_bytes(4, 'big') + b''.join(
        t.to_bytes(4, 'big') + bytes(16) for t in cpu_types)


FAT_MACHO = fat_macho(0x0100000C, 0x01000007)


def package(package_id='AdamE.Firebase.iOS.Core', value='12.12.0', dependency='', commit='abc', extra=None,
            macos=False, macos_slice=True, macos_frameworks='Foundation AppKit',
            macos_architectures=('arm64', 'x86_64'), macos_binary=None, packed=None, variants=('', 'simulator', 'maccatalyst'),
            transitive=None):
    """macos adds a net10.0-macos target whose manifest links macos_frameworks; macos_slice controls its native slice.

    packed, the package's delivery targets, gives it the layout of the packed Firebase packages: two .NET
    versions sharing one zipped framework per platform, which holds only that platform's slices.
    transitive is its buildTransitive/ file.
    """
    buffer = io.BytesIO()
    def put(archive, name, data):
        # ZipInfo pins the 1980 timestamp so repeated calls produce identical bytes.
        archive.writestr(zipfile.ZipInfo(name), data)
    def manifest(frameworks):
        return ('<BindingAssembly><NativeReference Name="Core.xcframework"><Kind>Framework</Kind>'
                f'{frameworks}</NativeReference></BindingAssembly>')
    libraries = [{'LibraryIdentifier': 'ios-arm64' + ('-' + variant if variant else ''), 'LibraryPath': 'Core.framework',
                  'SupportedPlatform': 'ios', 'SupportedPlatformVariant': variant}
                 for variant in variants]
    if macos and macos_slice:
        libraries.append({'LibraryIdentifier': 'macos-arm64_x86_64', 'LibraryPath': 'Core.framework',
                          'SupportedPlatform': 'macos', 'SupportedArchitectures': list(macos_architectures)})
    def own(library, platform):
        if library['SupportedPlatform'] == 'macos' or platform == 'macos':
            return library['SupportedPlatform'] == platform
        return (library['SupportedPlatformVariant'] == 'maccatalyst') == (platform == 'maccatalyst')
    def frameworks_zip(platform):
        kept = [library for library in libraries if not packed or own(library, platform)]
        frameworks = f'<Frameworks>{macos_frameworks}</Frameworks>' if platform == 'macos' else \
            '<Frameworks>Foundation UIKit</Frameworks>' if macos else ''
        target = io.BytesIO()
        with zipfile.ZipFile(target, 'w') as native:
            if not packed:
                put(native, 'manifest', manifest(frameworks))
            for library in kept:
                put(native, f"Core.xcframework/{library['LibraryIdentifier']}/Core.framework/Core",
                    macos_binary or FAT_MACHO if library['SupportedPlatform'] == 'macos' else 'binary')
            put(native, 'Core.xcframework/Info.plist', plistlib.dumps({'AvailableLibraries': kept}))
        return target.getvalue()
    with zipfile.ZipFile(buffer, 'w') as archive:
        put(archive, 'package.nuspec', f'<package><metadata><id>{package_id}</id><version>{value}</version>'
            f'<repository commit="{commit}"/><dependencies>{dependency}</dependencies></metadata></package>')
        for platform in ('ios', 'maccatalyst') + (('macos',) if macos else ()):
            put(archive, f'lib/net10.0-{platform}/Firebase.Core.dll', 'assembly')
            if packed:
                put(archive, f'lib/net11.0-{platform}27.2/Firebase.Core.dll', 'assembly')
                put(archive, f'build/frameworks/{platform}/Core.xcframework.zip', frameworks_zip(platform))
            else:
                put(archive, f'lib/net10.0-{platform}/Firebase.Core.resources.zip', frameworks_zip(platform))
        if packed:
            put(archive, f'build/{package_id}.targets', packed)
        if transitive:
            put(archive, f'buildTransitive/{package_id}.targets', transitive)
        for name, data in (extra or {}).items():
            put(archive, name, data)
    return buffer.getvalue()


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.p = {'id': 'AdamE.Firebase.iOS.Core', 'version': '12.12.0', 'fingerprint': 'new'}

    def test_fingerprint_build_failure_exposes_compiler_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            dotnet = Path(tmp) / 'dotnet'
            dotnet.write_text('#!/bin/sh\necho "resolver=$MSBuildEnableWorkloadResolver"\necho "error CS1002: ; expected"\nexit 1\n')
            dotnet.chmod(0o755)
            script = (f"import importlib.util; spec=importlib.util.spec_from_file_location('release', {str(ROOT / 'scripts/firebase-release/release.py')!r}); "
                      "release=importlib.util.module_from_spec(spec); spec.loader.exec_module(release); "
                      "release.build_fingerprint([{'key':'Firebase.Core'}])")
            result = subprocess.run([sys.executable, '-c', script], text=True, capture_output=True,
                                    env={**os.environ, 'PATH': tmp + os.pathsep + os.environ['PATH']})
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('error CS1002: ; expected', result.stdout + result.stderr)
            self.assertIn('resolver=false', result.stdout)

    def test_changed_input_without_bump_fails(self):
        with self.assertRaisesRegex(ValueError, 'without a version bump'):
            release.check_versions([self.p], {'packages': [{**self.p, 'fingerprint': 'old'}]})

    def test_explicit_bump_and_unchanged_dependency(self):
        dep = {'id': 'AdamE.Google.iOS.Nanopb', 'version': '3.30910.0.5', 'fingerprint': 'same'}
        self.assertEqual(release.check_versions([dep, self.p], {'packages': [dep, {**self.p, 'version': '12.11.0'}]}), [self.p['id']])

    def test_version_downgrade_fails(self):
        with self.assertRaisesRegex(ValueError, 'downgrade'):
            release.check_versions([self.p], {'packages': [{**self.p, 'version': '12.13.0'}]})

    def test_normalization(self):
        self.assertEqual(release.normalized('11.2.0.0'), '11.2.0')
        self.assertEqual(release.normalized('2.4.0.5'), '2.4.0.5')
        with self.assertRaises(ValueError):
            release.version('12.12.0-preview')

    def test_nuget_ranges(self):
        self.assertTrue(release.contains_version('[2.4,3.0)', '2.4.0.5'))
        self.assertFalse(release.contains_version('[2.4,3.0)', '3.0.0'))
        self.assertTrue(release.contains_version('[12.12.0]', '12.12.0.0'))
        self.assertFalse(release.contains_version('[12.12.0]', '12.12.0.1'))

    def test_signatures_do_not_change_payload_identity(self):
        self.assertEqual(release.payload_hash(package()), release.payload_hash(package(extra={'.signature.p7s': 'signature'})))
        self.assertNotEqual(release.payload_hash(package()), release.payload_hash(package(extra={'unexpected.txt': 'different'})))

    def test_exact_commit_and_scope(self):
        data = package()
        release.inspect_package(data, self.p, {self.p['id']: self.p}, 'abc')
        with self.assertRaisesRegex(ValueError, 'Wrong repository commit'):
            release.inspect_package(data, self.p, {self.p['id']: self.p}, 'def')
        data = package(dependency='<dependency id="AdamE.Google.iOS.SignIn" version="9.0.0"/>')
        with self.assertRaisesRegex(ValueError, 'Out-of-scope'):
            release.inspect_package(data, self.p, {self.p['id']: self.p})

    def test_dependency_range_is_enforced(self):
        data = package(dependency='<dependency id="AdamE.Google.iOS.Nanopb" version="[4.0,5.0)"/>')
        packages = {self.p['id']: self.p, 'AdamE.Google.iOS.Nanopb': {'version': '3.30910.0.5'}}
        with self.assertRaisesRegex(ValueError, 'Unsatisfied dependency'):
            release.inspect_package(data, self.p, packages)

    def test_native_reference_declaration_forms_and_missing_frameworks(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(release, 'ROOT', Path(tmp)):
            project = Path(tmp) / 'Core.csproj'
            p = {**self.p, 'project': 'Core.csproj'}
            for item in ('NativeReference', '_NativeReference'):
                with self.subTest(item=item):
                    project.write_text(f'<Project><ItemGroup><{item} Include="../Core.xcframework">'
                                       f'<Kind>Framework</Kind></{item}></ItemGroup></Project>')
                    release.inspect_package(package(), p, {p['id']: p}, 'abc')
            project.write_text('<Project><ItemGroup><_NativeReference Include="Missing.xcframework"/></ItemGroup></Project>')
            with self.assertRaisesRegex(ValueError, 'missing=.*Missing.xcframework'):
                release.inspect_package(package(), p, {p['id']: p}, 'abc')

    def test_macos_target_is_inspected_per_platform(self):
        condition = "$([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) == 'macos'"
        def write(project, frameworks='net10.0-ios;net10.0-maccatalyst;net10.0-macos'):
            project.write_text(
                f'<Project><PropertyGroup><TargetFrameworks>{frameworks}</TargetFrameworks></PropertyGroup><ItemGroup>'
                '<NativeReference Include="../Core.xcframework"><Kind>Framework</Kind>'
                f'<Frameworks>Foundation UIKit</Frameworks><Frameworks Condition="{condition}">Foundation AppKit</Frameworks>'
                '</NativeReference></ItemGroup></Project>')
        with tempfile.TemporaryDirectory() as tmp, patch.object(release, 'ROOT', Path(tmp)):
            project = Path(tmp) / 'Core.csproj'
            p = {**self.p, 'project': 'Core.csproj'}
            scope = {p['id']: p}
            write(project)
            release.inspect_package(package(macos=True), p, scope, 'abc')
            for data, error in ((package(), 'Missing net10.0-macos assembly'),
                                (package(macos=True, macos_slice=False), 'Missing native macOS slice'),
                                (package(macos=True, macos_architectures=('arm64',)), 'Incomplete native macOS architectures'),
                                (package(macos=True, macos_binary=fat_macho(0x0100000C)),
                                 'binary architectures differ from Info.plist'),
                                (package(macos=True, macos_binary=b'\xcf\xfa\xed\xfe\x0c\x00\x00\x01' + bytes(24)),
                                 'binary architectures differ from Info.plist'),
                                (package(macos=True, extra={'lib/net10.0-macos/Firebase.Extra.resources/manifest': ''}),
                                 'Uncompressed native resources'),
                                (package(macos=True, macos_frameworks='Foundation UIKit'), 'Native Frameworks metadata differs')):
                with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                    release.inspect_package(data, p, scope, 'abc')
            # A project that does not target macOS must not ship macOS assets.
            write(project, 'net10.0-ios;net10.0-maccatalyst')
            with self.assertRaisesRegex(ValueError, 'Unexpected net10.0-macos assets'):
                release.inspect_package(package(macos=True), p, scope, 'abc')

    def test_packed_package_is_inspected_against_the_ownership_manifest(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(release, 'ROOT', Path(tmp)):
            root = Path(tmp)
            (root / 'tools/firebase13').mkdir(parents=True)
            (root / 'tools/firebase13/generate.py').write_bytes((ROOT / 'tools/firebase13/generate.py').read_bytes())
            # Its frameworks are declared by generated files, not by the project.
            (root / 'Core.csproj').write_text(
                '<Project><PropertyGroup><TargetFrameworks>net10.0-ios;net10.0-maccatalyst;net10.0-macos;'
                'net11.0-ios;net11.0-maccatalyst;net11.0-macos</TargetFrameworks></PropertyGroup><Import Project="native/AdamE.Firebase.iOS.Core.props"/></Project>')
            core = {'kind': 'XCFramework', 'path': 'Firebase/Core.xcframework',
                    'metadata': {'Kind': 'Framework', 'Frameworks': 'Foundation UIKit'},
                    'platformMetadata': {'macos': {'Frameworks': 'Foundation AppKit'}}}
            switched = {'kind': 'XCFramework', 'path': 'Firebase/AdSupport.xcframework', 'metadata': {'Kind': 'Framework'},
                        'condition': "'$(WithoutAdIdSupport)' != 'true'"}
            def owns(*assets):
                release.write(root / 'source/Firebase/native-assets.json',
                              {'packages': [{'id': 'Firebase.Core', 'package': 'AdamE.Firebase.iOS.Core', 'version': '12.12.0', 'assets': list(assets)}]})
            p = {**self.p, 'project': 'Core.csproj'}
            scope = {p['id']: p}
            owns(core)
            record, generator = release.packed_package(p)
            targets = generator.consumer_targets(record)
            transitive = generator.transitive_targets()
            package = partial(globals()['package'], transitive=transitive)
            # NuGet appends the platform SDK's version to a target framework's name.
            release.inspect_package(package(macos=True, packed=targets), p, scope, 'abc')
            for data, error in ((package(macos=True, packed=targets, variants=('', 'maccatalyst')), 'Missing native platform slices'),
                                (package(macos=True, packed=targets, macos_binary=fat_macho(0x0100000C)),
                                 'binary architectures differ from Info.plist'),
                                (package(macos=True, packed=targets.replace('AppKit', 'UIKit')), 'Delivery targets differ'),
                                # Frameworks beside an assembly would be linked twice and repeated per target.
                                (package(macos=True, packed=targets, extra={'lib/net11.0-ios27.2/Firebase.Core.resources.zip': ''}),
                                 'Native resources repeated beside an assembly'),
                                (package(macos=True, packed=targets, extra={'build/frameworks/ios/Extra.xcframework.zip': ''}),
                                 'extra=.*ios/Extra.xcframework.zip'),
                                (package(macos=True, packed=targets, extra={'lib/net11.0-tvos27.2/Firebase.Core.dll': ''}),
                                 'Unexpected net11.0-tvos27.2 assets'),
                                (package(macos=True), 'Missing net11.0-ios assembly')):
                with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                    release.inspect_package(data, p, scope, 'abc')
            # A package reused from a feed is inspected without a commit, and still needs both files.
            for data in (package(macos=True, packed=targets, transitive=None),
                         package(macos=True, packed=targets, transitive='<Project />'),
                         package(macos=True, packed='<Project />')):
                with self.assertRaisesRegex(ValueError, 'Delivery targets differ'):
                    release.inspect_package(data, p, scope)
            release.inspect_package(package(macos=True, packed=targets), p, scope)
            # A framework behind a consumer switch is in the package whichever way the switch is set.
            owns(core, switched)
            with self.assertRaisesRegex(ValueError, 'missing=.*AdSupport.xcframework.zip'):
                release.inspect_package(package(macos=True, packed=targets), p, scope, 'abc')

    def test_platform_condition_selects_native_references(self):
        project = ET.fromstring(
            '<Project><ItemGroup><NativeReference Include="A.xcframework"/>'
            '''<NativeReference Include="B.xcframework" Condition="$([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) != 'macos'"/>'''
            '''<NativeReference Include="C.xcframework" Condition="'$(Other)'!='True'"/></ItemGroup></Project>''')
        def names(macos):
            return [e.attrib['Include'][0] for e in project.iter('NativeReference') if release.applies_to(e, macos)]
        self.assertEqual(['A', 'B', 'C'], names(False))
        self.assertEqual(['A', 'C'], names(True))

    def test_only_404_means_missing(self):
        for code in (401, 403, 429, 500, 404):
            with self.subTest(code=code), patch('urllib.request.OpenerDirector.open', side_effect=urllib.error.HTTPError('https://feed', code, '', {}, None)):
                if code == 404:
                    self.assertIsNone(release.request('https://feed', missing=True))
                else:
                    with self.assertRaises(RuntimeError):
                        release.request('https://feed', missing=True)

    def test_redirect_drops_credentials(self):
        req = urllib.request.Request('https://feed/package', headers={'Authorization': 'secret'})
        redirected = release.SafeRedirect().redirect_request(req, None, 302, '', {}, 'https://cdn/package')
        self.assertIsNone(redirected.get_header('Authorization'))

    def test_feed_states_reuse_and_conflict(self):
        for state in ('neither', 'nuget', 'both', 'conflict'):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                built = folder / 'built'
                built.mkdir()
                (built / 'core.nupkg').write_bytes(package())
                plan = {'eligible': True, 'sourceCommit': 'abc', 'packages': [self.p], 'changed': []}
                release.write(folder / 'plan.json', plan)
                published = package(commit='original')
                nuget = None if state == 'neither' else published
                github = None if state in ('neither', 'nuget') else package(commit='conflict') if state == 'conflict' else published
                registries = [types.SimpleNamespace(name=name, fetch=lambda p, data=data: data) for name, data in [('nuget', nuget), ('github', github)]]
                args = types.SimpleNamespace(plan=folder / 'plan.json', package_dir=built, output=folder / 'candidate', online=True)
                with patch.object(release, 'feeds', return_value=registries):
                    if state == 'conflict':
                        with self.assertRaisesRegex(ValueError, 'Feeds disagree'):
                            release.prepare(args)
                    else:
                        release.prepare(args)
                        result = release.read(folder / 'candidate/manifest.json')['packages'][0]
                        self.assertEqual(result['destinations'], {'neither': ['nuget', 'github'], 'nuget': ['github'], 'both': []}[state])
                        self.assertEqual(result['reused'], state != 'neither')
                        expected = package() if state == 'neither' else published
                        self.assertEqual((folder / 'candidate' / result['file']).read_bytes(), expected)

    def test_feed_preflight_cli_dispatch(self):
        with patch.object(sys, 'argv', ['release.py', 'check-feeds']), patch.object(release, 'check_feeds') as check:
            release.main()
        check.assert_called_once()
        self.assertEqual(check.call_args.args[0].plan, 'output/firebase-plan.json')

    def test_feed_preflight_reports_all_conflicts_and_incompatible_packages(self):
        other = {**self.p, 'id': 'AdamE.Google.iOS.PromisesObjC', 'version': '2.4.0.5'}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            release.write(folder / 'plan.json', {'sourceCommit': 'abc', 'changed': [], 'packages': [self.p, other]})
            def fetch(p, commit):
                data = package(p['id'], p['version'], commit=commit)
                if p['id'] == other['id']:
                    source = zipfile.ZipFile(io.BytesIO(data))
                    buffer = io.BytesIO()
                    with source, zipfile.ZipFile(buffer, 'w') as archive:
                        for name in source.namelist():
                            archive.writestr(name.replace('net10.0', 'net9.0'), source.read(name))
                    data = buffer.getvalue()
                return data
            registries = [types.SimpleNamespace(name=name, fetch=lambda p, c=name: fetch(p, c)) for name in ('nuget', 'github')]
            with patch.object(release, 'feeds', return_value=registries):
                with self.assertRaisesRegex(ValueError, 'Existing feed conflicts'):
                    release.check_feeds(types.SimpleNamespace(plan=folder / 'plan.json', output=folder / 'report.json'))
            rows = release.read(folder / 'report.json')
            self.assertEqual(len(rows), 2)
            self.assertIn('Feeds disagree', rows[0]['errors'])
            self.assertIn('Feeds disagree', rows[1]['errors'])
            self.assertTrue(any('Missing net10.0-ios assembly' in e for e in rows[1]['errors']))
            self.assertEqual(rows[0]['feeds']['github']['commit'], 'github')

    def test_unexpected_output_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            release.write(folder / 'plan.json', {'eligible': False, 'packages': [self.p]})
            (folder / 'signin.nupkg').write_bytes(package('AdamE.Google.iOS.SignIn'))
            with self.assertRaisesRegex(ValueError, 'Unexpected output'):
                release.prepare(types.SimpleNamespace(plan=folder / 'plan.json', package_dir=folder, output=folder / 'candidate', online=False))

    def test_new_version_cannot_reuse_another_commits_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'core.nupkg').write_bytes(package())
            release.write(folder / 'plan.json', {'eligible': True, 'sourceCommit': 'abc',
                                               'changed': [self.p['id']], 'packages': [self.p]})
            feed = types.SimpleNamespace(name='nuget', fetch=lambda p: package(commit='different'))
            with patch.object(release, 'feeds', return_value=[feed]):
                with self.assertRaisesRegex(ValueError, 'Wrong repository commit'):
                    release.prepare(types.SimpleNamespace(plan=folder / 'plan.json', package_dir=folder,
                                                          output=folder / 'candidate', online=True))

    def test_incomplete_validation_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            release.write(folder / 'manifest.json', {})
            release.write(folder / 'results.json', {'smoke': 'passed'})
            with self.assertRaisesRegex(ValueError, 'Incomplete validation'):
                release.finalize(types.SimpleNamespace(package_dir=folder, results=folder / 'results.json'))

    def test_pr_cannot_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            release.write(folder / 'manifest.json', {})
            with patch.dict(os.environ, {'GITHUB_REF': 'refs/pull/1/merge', 'GITHUB_EVENT_NAME': 'pull_request'}):
                with self.assertRaisesRegex(ValueError, 'Only main'):
                    release.publish(types.SimpleNamespace(package_dir=folder))

    def test_last_validated_skips_failed_untrusted_and_unrelated_runs(self):
        runs = [{'id': 1, 'event': 'push', 'head_sha': 'failed'},
                {'id': 2, 'event': 'pull_request', 'head_sha': 'pr'},
                {'id': 3, 'event': 'push', 'head_sha': 'rewritten'},
                {'id': 4, 'event': 'workflow_dispatch', 'head_sha': 'good'},
                {'id': 5, 'event': 'push', 'head_sha': 'older'}]
        gates = {1: 'failure', 2: 'success', 3: 'success', 4: 'success', 5: 'success'}
        def github(path):
            if path.startswith('actions/workflows/'):
                return {'workflow_runs': runs}
            run_id = int(path.split('/')[2])
            return {'jobs': [{'name': 'Firebase validation', 'conclusion': gates[run_id]},
                             {'name': 'Google Sign-In validation', 'conclusion': 'failure'}]}
        def ancestry(args, **kwargs):
            return subprocess.CompletedProcess(args, 1 if args[3] == 'rewritten' else 0)
        with patch.object(release, 'github', side_effect=github), patch.object(release.subprocess, 'run', side_effect=ancestry):
            self.assertEqual(release.last_validated(), 'good')
            release.LABEL = 'Google Sign-In'
            try:
                self.assertIsNone(release.last_validated())
            finally:
                release.LABEL = 'Firebase'

    def test_disabled_configuration_and_unrelated_changes(self):
        baseline = {'packages': [self.p]}
        config = {'releaseVersion': None, 'minimumFirebaseVersion': '12.12.0',
                  'nativeBuild': {'runner': 'xcode-27.1', 'xcode': '27.1'}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(release, 'snapshot', return_value=[{**self.p, 'project': 'source/Firebase/Core/Core.csproj'}]), \
                patch.object(release, 'read', side_effect=[[], config, baseline, baseline]), \
                patch.object(release, 'git_file', side_effect=[baseline, config]), \
                patch.object(release, 'run', side_effect=['Readme.md', 'abc']):
            dest = Path(tmp) / 'plan.json'
            release.plan(types.SimpleNamespace(metadata='unused', online=False, base='base', manual=False, output=dest))
            result = json.loads(dest.read_text())
            self.assertFalse(result['eligible'])
            self.assertFalse(result['unpublished'])
            self.assertFalse(result['relevant'])

    def test_packed_packages_cannot_become_eligible_while_their_publication_is_off(self):
        manifest = json.loads((ROOT / 'source/Firebase/native-assets.json').read_text())
        # The checkout may have the switch on; this test is about a tree where it is off.
        check = release.packed_publication_disabled
        with tempfile.TemporaryDirectory() as off:
            (Path(off) / 'source/Firebase').mkdir(parents=True)
            (Path(off) / 'source/Firebase/native-assets.json').write_text(json.dumps({**manifest, 'publicationEnabled': False}))
            with patch.object(release, 'packed_publication_disabled', lambda packages, root=None: check(packages, root or Path(off))):
                self.packed_packages_stay_ineligible(manifest)

    def packed_packages_stay_ineligible(self, manifest):
        record = next(p for p in manifest['packages'] if p['package'] == 'AdamE.Firebase.iOS.Core')
        p = {**self.p, 'version': record['version'], 'project': 'source/Firebase/Core/Core.csproj', 'firebase': True}
        baseline = {'packages': [{**p, 'version': '12.19.3', 'fingerprint': 'old'}]}
        for release_version, blocked in ((None, False), (record['version'], True)):
            config = {'releaseVersion': release_version, 'minimumFirebaseVersion': '12.12.0',
                      'nativeBuild': {'runner': 'xcode-27.3', 'xcode': '27.3'}}
            with self.subTest(release_version=release_version), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(release, 'snapshot', return_value=[p]), \
                    patch.object(release, 'read', side_effect=[[], config, baseline, baseline]), \
                    patch.object(release, 'git_file', side_effect=[baseline, config]), \
                    patch.object(release, 'run', side_effect=['source/Firebase/Core/ApiDefinition.cs', 'abc']):
                args = types.SimpleNamespace(metadata='unused', online=False, base='base', manual=True, output=Path(tmp) / 'plan.json')
                if blocked:
                    with self.assertRaisesRegex(ValueError, 'Publication of the packed packages is off'):
                        release.plan(args)
                else:
                    release.plan(args)
                    self.assertFalse(json.loads(args.output.read_text())['eligible'])
        # The publish step checks for itself: a candidate planned before the switch was read is still refused.
        self.assertTrue(release.packed_publication_disabled([p]))
        self.assertFalse(release.packed_publication_disabled([{**p, 'version': '12.19.3'}]))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            release.write(folder / 'manifest.json', {'eligible': True, 'sourceCommit': 'abc', 'releaseVersion': record['version'],
                          'changed': [p['id']], 'validation': dict.fromkeys(release.VALIDATIONS, 'passed'), 'packages': [p]})
            env = {'GITHUB_REF': 'refs/heads/main', 'GITHUB_EVENT_NAME': 'push', 'GITHUB_SHA': 'abc'}
            with patch.dict(os.environ, env), patch.object(release, 'previous_release', side_effect=AssertionError('must stop first')), \
                    self.assertRaisesRegex(ValueError, 'Publication of the packed packages is off'):
                release.publish(types.SimpleNamespace(package_dir=folder, metadata=folder / 'metadata.json'))
            # With the switch on, the same candidate gets past this check.
            root = folder / 'root'
            (root / 'source/Firebase').mkdir(parents=True)
            (root / 'source/Firebase/native-assets.json').write_text(json.dumps({**manifest, 'publicationEnabled': True}))
            self.assertFalse(release.packed_publication_disabled([p], root))

    def test_pending_release_only_validates_changes_in_current_diff(self):
        p = {**self.p, 'project': 'source/Firebase/Core/Core.csproj', 'firebase': True}
        baseline = {'packages': [{**p, 'version': '12.11.0', 'fingerprint': 'old'}]}
        config = {'releaseVersion': '12.12.0', 'minimumFirebaseVersion': '12.12.0',
                  'nativeBuild': {'runner': 'xcode-27.1', 'xcode': '27.1'}}
        for filename, manual, relevant in [('Readme.md', False, False),
                ('source/Google/Maps/ApiDefinition.cs', False, False),
                ('source/Firebase/Core/ApiDefinition.cs', False, True),
                ('source/AssemblyInfo.cs', False, True), ('Readme.md', True, True)]:
            with self.subTest(filename=filename, manual=manual), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(release, 'snapshot', return_value=[p]), \
                    patch.object(release, 'read', side_effect=[[], config, baseline, baseline]), \
                    patch.object(release, 'git_file', side_effect=[baseline, config]), \
                    patch.object(release, 'run', side_effect=[filename, 'abc']):
                dest = Path(tmp) / 'plan.json'
                release.plan(types.SimpleNamespace(metadata='unused', online=False, base='base', manual=manual, output=dest))
                result = json.loads(dest.read_text())
                self.assertEqual(result['changed'], [p['id']])
                self.assertEqual(result['relevant'], relevant)
                self.assertEqual(result['eligible'], manual)
                # Stays set when nothing in this run triggered the release, so Sign-In keeps waiting.
                self.assertTrue(result['unpublished'])

    def test_a_new_support_package_holds_signin_before_a_firebase_release_is_configured(self):
        config = {'releaseVersion': None, 'minimumFirebaseVersion': '12.12.0',
                  'nativeBuild': {'runner': 'xcode-27.1', 'xcode': '27.1'}}
        old = [{**self.p, 'id': name, 'version': '8.1.5.3', 'project': 'source/Firebase/Core/Core.csproj', 'firebase': False}
               for name in ('AdamE.Google.iOS.GoogleUtilities', 'AdamE.Google.iOS.Nanopb')]
        # Sign-In publishes only its own support packages, so a change to another package does not hold it.
        for changed, held in ((None, False), ('AdamE.Google.iOS.Nanopb', False), ('AdamE.Google.iOS.GoogleUtilities', True)):
            new = [{**p, 'version': '8.1.5.4', 'fingerprint': 'new'} if p['id'] == changed else p for p in old]
            with self.subTest(changed=changed), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(release, 'snapshot', return_value=new), \
                    patch.object(release, 'read', side_effect=[[], config, {'packages': old}, {'packages': old}]), \
                    patch.object(release, 'git_file', side_effect=[{'packages': old}, config]), \
                    patch.object(release, 'run', side_effect=['Readme.md', 'abc']):
                dest = Path(tmp) / 'plan.json'
                release.plan(types.SimpleNamespace(metadata='unused', online=False, base='base', manual=False, output=dest))
                result = json.loads(dest.read_text())
                self.assertFalse(result['eligible'])
                self.assertEqual(result['unpublished'], held)

    def test_every_surface_lane_needs_coverage_evidence(self):
        coverage = {'Target': 'all', 'SurfaceCount': 2, 'ExercisedCount': 2, 'WaivedCount': 0, 'FailedCount': 0}
        self.assertLessEqual(release.SURFACE_VALIDATIONS, set(release.VALIDATIONS))
        for lane in sorted(release.SURFACE_VALIDATIONS):
            # A host built without the generated inventory runs the smoke cases and still reports success.
            for evidence in (None, dict(coverage, SurfaceCount=0, ExercisedCount=0)):
                with self.subTest(lane=lane, evidence=evidence), tempfile.TemporaryDirectory() as tmp:
                    folder = Path(tmp)
                    for name in release.VALIDATIONS[2:]:
                        release.write(folder / (name + '.json'), {
                            'Success': True, 'FatalError': None, 'Cases': [{'Success': True}], 'Platform': lane_platform(name), 'DotnetVersion': lane_dotnet(name),
                            'BindingSurfaceCoverage': evidence if name == lane else coverage})
                    with patch.dict(os.environ, {'UNIT_TEST_OUTCOME': 'success', 'PACKAGE_INSPECTION_OUTCOME': 'success'}):
                        with self.assertRaisesRegex(ValueError, 'Incomplete binding surface coverage'):
                            release.collect_validation(types.SimpleNamespace(results_dir=folder))

    def test_validation_evidence_must_come_from_the_lanes_own_platform(self):
        coverage = {'Target': 'all', 'SurfaceCount': 2, 'ExercisedCount': 2, 'WaivedCount': 0, 'FailedCount': 0}
        # iOS results filed under a macOS lane, the reverse, and a host that does not say.
        for lane, platform in (('macos-smoke', 'ios'), ('macos-surface', 'ios'), ('smoke', 'macos'), ('macos-smoke', None)):
            with self.subTest(lane=lane, platform=platform), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                for name in release.VALIDATIONS[2:]:
                    release.write(folder / (name + '.json'), {
                        'Success': True, 'FatalError': None, 'Cases': [{'Success': True}],
                        'Platform': platform if name == lane else lane_platform(name), 'DotnetVersion': lane_dotnet(name), 'BindingSurfaceCoverage': coverage})
                with patch.dict(os.environ, {'UNIT_TEST_OUTCOME': 'success', 'PACKAGE_INSPECTION_OUTCOME': 'success'}):
                    with self.assertRaisesRegex(ValueError, lane + ' evidence is from another platform'):
                        release.collect_validation(types.SimpleNamespace(results_dir=folder))

    def test_validation_evidence_must_come_from_the_lanes_own_dotnet_version(self):
        coverage = {'Target': 'all', 'SurfaceCount': 2, 'ExercisedCount': 2, 'WaivedCount': 0, 'FailedCount': 0}
        for lane, dotnet in (('net11-surface', '10.0.16'), ('macos-net11-surface', None), ('surface', '11.0.1')):
            with self.subTest(lane=lane, dotnet=dotnet), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                for name in release.VALIDATIONS[2:]:
                    release.write(folder / (name + '.json'), {
                        'Success': True, 'FatalError': None, 'Cases': [{'Success': True}], 'Platform': lane_platform(name),
                        'DotnetVersion': dotnet if name == lane else lane_dotnet(name), 'BindingSurfaceCoverage': coverage})
                with patch.dict(os.environ, {'UNIT_TEST_OUTCOME': 'success', 'PACKAGE_INSPECTION_OUTCOME': 'success'}):
                    with self.assertRaisesRegex(ValueError, lane + ' evidence is from another .NET version'):
                        release.collect_validation(types.SimpleNamespace(results_dir=folder))

    def test_validation_evidence_rejects_failure_skipped_and_incomplete_results(self):
        for fault in (None, 'unit', 'inspection', 'case', 'surface', 'missing'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                for name in release.VALIDATIONS[2:]:
                    release.write(folder / (name + '.json'), {
                        'Success': True, 'FatalError': None, 'Cases': [{'Success': fault != 'case'}],
                        'Platform': lane_platform(name), 'DotnetVersion': lane_dotnet(name),
                        'BindingSurfaceCoverage': {'Target': 'all', 'SurfaceCount': 2,
                            'ExercisedCount': 1 if fault == 'surface' else 2, 'WaivedCount': 0, 'FailedCount': 0}})
                if fault == 'missing':
                    (folder / 'smoke.json').unlink()
                env = {'UNIT_TEST_OUTCOME': 'failure' if fault == 'unit' else 'success',
                       'PACKAGE_INSPECTION_OUTCOME': 'skipped' if fault == 'inspection' else 'success'}
                with patch.dict(os.environ, env):
                    args = types.SimpleNamespace(results_dir=folder)
                    if fault:
                        with self.assertRaises((ValueError, FileNotFoundError)):
                            release.collect_validation(args)
                        self.assertFalse((folder / 'validation.json').exists())
                    else:
                        release.collect_validation(args)
                        self.assertEqual(release.read(folder / 'validation.json'), dict.fromkeys(release.VALIDATIONS, 'passed'))

    def test_publish_submits_all_before_waiting_and_caches_existing_versions(self):
        packages = [{**self.p, 'id': name, 'file': name + '.nupkg', 'payloadHash': release.payload_hash(package())}
                    for name in ('dependency', 'consumer', 'existing')]
        calls, pushes = [], []
        clock = [0]
        def fetch(p):
            calls.append(p['id'])
            return package() if p['id'] == 'existing' or clock[0] >= 150 else None
        def push(args, **kwargs):
            pushes.append(Path(args[3]).stem)
        def sleep(seconds):
            self.assertEqual(pushes, ['dependency', 'consumer'])
            clock[0] += seconds
        feed = types.SimpleNamespace(name='nuget', source='nuget', fetch=fetch)
        with patch.dict(os.environ, {'NUGET_API_KEY': 'test'}), \
                patch.object(release.subprocess, 'run', side_effect=push), \
                patch.object(release.time, 'monotonic', side_effect=lambda: clock[0]), \
                patch.object(release.time, 'sleep', side_effect=sleep):
            release.publish_packages(Path('/tmp'), packages, [feed], wait_seconds=1800)
        self.assertEqual(calls.count('existing'), 1)
        self.assertEqual(pushes, ['dependency', 'consumer'])
        self.assertGreater(clock[0], 120)

    def test_publish_wait_reports_all_outstanding_and_rejects_conflicts_and_errors(self):
        packages = [{**self.p, 'id': name, 'file': name + '.nupkg', 'payloadHash': release.payload_hash(package())}
                    for name in ('dependency', 'consumer')]
        for state in ('timeout', 'conflict', 'unavailable'):
            calls = [0]
            def fetch(p):
                calls[0] += 1
                if calls[0] <= 4:
                    return None
                if state == 'conflict':
                    return package(commit='other')
                if state == 'unavailable':
                    raise RuntimeError('HTTP 503')
                return None
            feed = types.SimpleNamespace(name='nuget', source='nuget', fetch=fetch)
            with self.subTest(state=state), patch.dict(os.environ, {'NUGET_API_KEY': 'test'}), \
                    patch.object(release.subprocess, 'run'), patch.object(release.time, 'sleep'):
                expected = {'timeout': 'dependency.*consumer', 'conflict': 'conflict', 'unavailable': 'HTTP 503'}[state]
                with self.assertRaisesRegex((ValueError, RuntimeError), expected):
                    release.publish_packages(Path('/tmp'), packages, [feed], wait_seconds=0)

    def test_toolchain_pins_affect_package_inputs_but_release_labels_do_not(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(release, 'ROOT', Path(tmp)), \
                patch.object(release, 'run', return_value='source/Core/Core.csproj'), \
                patch.object(release, 'build_fingerprint', return_value='normalized-cake'):
            root = Path(tmp)
            for name in ('build.cake', 'common.cake', 'poco.cake', 'Directory.Build.props', 'global.json',
                         '.config/dotnet-tools.json', 'source/AssemblyInfo.cs', 'custom_externals_download.cake'):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('shared input')
            project = root / 'source/Core/Core.csproj'
            project.parent.mkdir(parents=True)
            project.write_text(f'<Project><PropertyGroup><PackageId>{self.p["id"]}</PackageId>'
                               '<PackageVersion>12.12.0</PackageVersion></PropertyGroup></Project>')
            metadata = [{'id': self.p['id'], 'version': '12.12.0', 'dependencies': [], 'project': 'source/Core/Core.csproj'}]
            config = {'releaseVersion': '12.12.0', 'nativeBuild': {'runner': 'xcode-27.1', 'xcode': '27.1'}}
            release.write(root / release.CONFIG, config)
            before = release.snapshot(metadata)
            def with_macos_minimum(value):
                return release.snapshot([{**metadata[0], 'macOSMinimumSupportedVersion': value}])

            self.assertEqual(before[0]['fingerprint'], with_macos_minimum(None)[0]['fingerprint'])
            with self.assertRaisesRegex(ValueError, 'without a version bump'):
                release.check_versions(with_macos_minimum('15.0'), {'packages': with_macos_minimum('14.0')})

            config['releaseVersion'] = '12.12.0.1'
            release.write(root / release.CONFIG, config)
            self.assertEqual(before, release.snapshot(metadata))
            for setting, value in (('xcode', '27.2'), ('runner', 'xcode-27.2')):
                with self.subTest(setting=setting):
                    config['nativeBuild'] = {'runner': 'xcode-27.1', 'xcode': '27.1'}
                    config['nativeBuild'][setting] = value
                    release.write(root / release.CONFIG, config)
                    with self.assertRaisesRegex(ValueError, 'without a version bump'):
                        release.check_versions(release.snapshot(metadata), {'packages': before})

            config['nativeBuild'] = {'runner': 'xcode-27.1', 'xcode': '27.1'}
            release.write(root / release.CONFIG, config)
            for name in ('global.json', '.config/dotnet-tools.json', 'Directory.Build.props'):
                with self.subTest(shared_file=name):
                    path = root / name
                    original = path.read_text()
                    path.write_text('changed shared toolchain or packaging input')
                    with self.assertRaisesRegex(ValueError, 'without a version bump'):
                        release.check_versions(release.snapshot(metadata), {'packages': before})
                    path.write_text(original)

    def test_prepare_reads_each_channels_packages_from_where_they_are_built(self):
        self.addCleanup(release.configure_channel, 'firebase')
        for channel, expected in (('firebase', 'output/firebase13'), ('signin', 'output/signin-packages'), ('maps', 'output'), ('places', 'output'), ('mlkit', 'output')):
            with self.subTest(channel=channel), patch.object(sys, 'argv', ['release.py', '--channel', channel, 'prepare']), \
                    patch.object(release, 'prepare') as prepare:
                release.main()
                self.assertEqual(prepare.call_args.args[0].package_dir, expected)

    def test_packed_producer_and_checkout_build_pins_are_package_inputs(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(release, 'build_fingerprint', return_value='normalized-cake'):
            root = Path(tmp) / 'checkout'
            def tree(at, xcode='27.3'):
                for name in ('Directory.Build.props', 'global.json', '.config/dotnet-tools.json', 'source/AssemblyInfo.cs',
                             *release.PACKED_PRODUCER):
                    (at / name).parent.mkdir(parents=True, exist_ok=True)
                    (at / name).write_text('shared input')
                for name in ('Core', 'SignIn'):
                    project = at / 'source' / name / (name + '.csproj')
                    project.parent.mkdir(parents=True, exist_ok=True)
                    project.write_text(f'<Project><PropertyGroup><PackageId>AdamE.Firebase.iOS.{name}</PackageId>'
                                       '<PackageVersion>13.1.1</PackageVersion></PropertyGroup></Project>')
                release.write(at / release.CONFIG, {'releaseVersion': None, 'nativeBuild': {'runner': 'xcode-' + xcode, 'xcode': xcode}})
            tree(root)
            metadata = [{'id': 'AdamE.Firebase.iOS.' + name, 'version': '13.1.1', 'dependencies': [],
                         'project': f'source/{name}/{name}.csproj'} for name in ('Core', 'SignIn')]
            def prints():
                return [p['fingerprint'] for p in release.snapshot_at(metadata, root, set())]

            # Without an ownership manifest nothing is packed from the archive.
            unpacked = prints()
            manifest = {'source': {'sha256': 'archive'}, 'packages': [{'package': 'AdamE.Firebase.iOS.Core', 'version': '13.1.1.0', 'assets': []}]}
            release.write(root / 'source/Firebase/native-assets.json', manifest)
            packed = prints()
            self.assertNotEqual(packed[0], unpacked[0])
            # A package the manifest does not pack keeps the fingerprint it always had.
            self.assertEqual(packed[1], unpacked[1])

            # The producer decides how a packed package is built, so an edit to it is a changed input.
            (root / 'tools/firebase13/native.py').write_text("command=['dotnet','pack','-c','Debug']")
            edited = prints()
            self.assertNotEqual(edited[0], packed[0])
            self.assertEqual(edited[1], unpacked[1])
            (root / 'tools/firebase13/native.py').write_text('shared input')
            for change in ({**manifest, 'source': {'sha256': 'another archive'}},
                           {**manifest, 'packages': [{**manifest['packages'][0], 'assets': [{'path': 'Extra.xcframework'}]}]}):
                release.write(root / 'source/Firebase/native-assets.json', change)
                self.assertNotEqual(prints()[0], packed[0])
            # A record for another version of the package describes a build this one did not come from.
            release.write(root / 'source/Firebase/native-assets.json', {**manifest, 'packages': [{**manifest['packages'][0], 'version': '14.0.0'}]})
            self.assertEqual(prints(), unpacked)
            (root / 'source/Firebase/native-assets.json').unlink()

            # The runner and Xcode are inputs of every package.
            tree(root, xcode='27.4')
            self.assertNotEqual(prints()[1], unpacked[1])

    def test_signin_native_sources_are_inputs_of_its_own_package_only(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(release, 'build_fingerprint', return_value='normalized-cake'):
            root = Path(tmp).resolve()
            source = release.SIGNIN_PRODUCER + 'Package.resolved'
            release.write(root / release.CONFIG, {'nativeBuild': {'runner': 'xcode-27.3', 'xcode': '27.3'}})
            for name in ('Directory.Build.props', 'global.json', '.config/dotnet-tools.json', 'source/AssemblyInfo.cs', source):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text('input')
            metadata = []
            for name in ('GoogleUtilities', 'SignIn'):
                (root / (name + '.csproj')).write_text(f'<Project><PropertyGroup><PackageId>AdamE.Google.iOS.{name}</PackageId>'
                                                       '<PackageVersion>1.0.0</PackageVersion></PropertyGroup></Project>')
                metadata.append({'id': 'AdamE.Google.iOS.' + name, 'version': '1.0.0', 'dependencies': [], 'project': name + '.csproj'})
            def prints():
                return [p['fingerprint'] for p in release.snapshot_at(metadata, root, {source})]
            before = prints()
            # A packed file that is not in the repository is left by a native build in this checkout.
            project = root / 'SignIn.csproj'
            project.write_text(project.read_text().replace('</Project>', '<ItemGroup><None Include="built.json" Pack="True" /></ItemGroup></Project>'))
            (root / 'built.json').write_text('build record')
            self.assertEqual(prints(), before)
            (root / source).write_text('another revision')
            after = prints()
            self.assertEqual(before[0], after[0])
            self.assertNotEqual(before[1], after[1])

    def test_publish_retry_only_writes_missing_feed(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = package()
            p = {**self.p, 'file': 'core.nupkg', 'sha256': release.digest(data),
                 'payloadHash': release.payload_hash(data), 'reused': False}
            manifest = {'eligible': True, 'sourceCommit': 'abc', 'releaseVersion': '12.12.0', 'changed': [p['id']],
                        'validation': dict.fromkeys(release.VALIDATIONS, 'passed'), 'packages': [p]}
            release.write(folder / 'manifest.json', manifest)
            release.write(folder / 'metadata.json', [self.p])
            (folder / p['file']).write_bytes(data)
            state = {'nuget': None, 'github': data}
            registries = [types.SimpleNamespace(name=name, source=name, fetch=lambda p, n=name: state[n]) for name in state]
            pushes = []
            existing_draft = None
            def execute(args, **kwargs):
                if args[:3] == ['dotnet', 'nuget', 'push']:
                    feed = args[args.index('--source') + 1]
                    pushes.append(feed)
                    state[feed] = data
                    return types.SimpleNamespace(returncode=0)
                return types.SimpleNamespace(returncode=0 if existing_draft else 1,
                                             stdout=json.dumps(existing_draft) if existing_draft else '')
            env = {'GITHUB_REF': 'refs/heads/main', 'GITHUB_EVENT_NAME': 'push', 'GITHUB_SHA': 'abc',
                   'GH_TOKEN': 'test', 'NUGET_API_KEY': 'test'}
            with patch.dict(os.environ, env), patch.object(release, 'feeds', return_value=registries), \
                    patch.object(release, 'previous_release', return_value=None), patch.object(release, 'github', return_value=[]), \
                    patch.object(release.subprocess, 'run', side_effect=execute), patch.object(release, 'run'):
                args = types.SimpleNamespace(package_dir=folder, metadata=folder / 'metadata.json')
                release.publish(args)
                release.publish(args)
                self.assertEqual(pushes, ['nuget'])
                existing_draft = {'isDraft': True, 'targetCommitish': 'different'}
                with self.assertRaisesRegex(ValueError, 'draft targets another commit'):
                    release.publish(args)
                (folder / p['file']).write_bytes(b'tampered')
                with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                    release.publish(args)


if __name__ == '__main__':
    unittest.main()
