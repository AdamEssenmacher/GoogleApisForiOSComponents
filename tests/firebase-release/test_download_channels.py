import importlib.util
import io
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('download_release', ROOT / 'scripts/firebase-release/release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

MAPS = {'id': 'AdamE.Google.iOS.Maps', 'version': '9.2.0.10', 'fingerprint': 'f', 'firebase': False,
        'project': 'source/Google/Maps/Maps.csproj', 'dependencies': [],
        'pods': [{'Name': 'GoogleMaps', 'Version': '9.2.0'}]}
URL = 'https://dl.google.com/dl/cpdc/0123456789abcdef/GoogleMaps-9.2.0.tar.gz'


def package(url=URL, commit='abc', dependency='<dependency id="Xamarin.Build.Download" version="0.11.4" />', extra=(),
            item='XamarinBuildDownload', assembly='lib/net10.0-ios26.0/Google.Maps.dll'):
    targets = f'<Project><ItemGroup><{item} Include="x"><Url>{url}</Url></{item}></ItemGroup></Project>'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('AdamE.Google.iOS.Maps.nuspec',
                         '<package><metadata><id>AdamE.Google.iOS.Maps</id><version>9.2.0.10</version>'
                         f'<icon>googleiosmaps_128x128.png</icon><repository type="git" commit="{commit}" /><dependencies>{dependency}</dependencies>'
                         '</metadata></package>')
        if assembly:
            archive.writestr(assembly, b'managed')
        for name in ('_rels/.rels', '[Content_Types].xml', 'License.md', 'googleiosmaps_128x128.png',
                     'package/services/metadata/core-properties/nuget.psmdcp'):
            archive.writestr(name, b'metadata')
        archive.writestr('build/AdamE.Google.iOS.Maps.targets', targets)
        archive.writestr('buildTransitive/AdamE.Google.iOS.Maps.targets', targets)
        for name in extra:
            archive.writestr(name, b'native')
    return buffer.getvalue()


class DownloadChannelTests(unittest.TestCase):
    def setUp(self):
        release.configure_channel('maps')
        self.addCleanup(release.configure_channel, 'firebase')

    def test_each_channel_has_its_own_configuration(self):
        self.assertEqual((release.CONFIG, release.TAG_PREFIX, release.LABEL),
                         ('eng/maps-release.json', 'google-maps-v', 'Google Maps'))
        self.assertEqual(release.VALIDATIONS, ['unit-tests', 'package-structure', 'consumers', 'simulator'])
        release.configure_channel('places')
        self.assertEqual((release.BASELINE, release.TAG_PREFIX), ('eng/places-release-baseline.json', 'google-places-v'))
        self.assertEqual(release.root_package_id(), 'AdamE.Google.iOS.Places')

    def test_scope_is_exactly_the_channels_package(self):
        release.validate_scope([MAPS])
        places = {**MAPS, 'id': 'AdamE.Google.iOS.Places'}
        for packages in ([], [places], [MAPS, places], [MAPS, MAPS]):
            with self.assertRaisesRegex(ValueError, 'exactly its one package'):
                release.validate_scope(packages)

    def test_artifacts_of_another_channel_are_rejected(self):
        release.validate_manifest_channel({'channel': 'maps', 'packages': [MAPS]})
        for channel in (None, 'firebase', 'signin', 'places'):
            with self.assertRaisesRegex(ValueError, 'Wrong release channel'):
                release.validate_manifest_channel({'channel': channel, 'packages': [MAPS]})

    def test_binding_with_its_download_hook_passes(self):
        dependencies = release.inspect_package(package(), MAPS, {MAPS['id']: MAPS}, 'abc')
        self.assertEqual([d['id'] for d in dependencies], ['Xamarin.Build.Download'])

    def test_anything_beyond_the_binding_and_its_hook_is_rejected(self):
        for name in ('lib/net10.0-ios26.0/Google.Maps.resources.zip',
                     'build/GoogleMaps.xcframework/Info.plist',
                     'content/GoogleMaps.bundle/Assets.car',
                     'runtimes/ios/native/libGoogleMaps.a',
                     'runtimes/ios/native/GoogleMaps',  # A framework's executable has no extension.
                     'lib/net10.0-ios26.0/GoogleMaps',
                     'bubble_left.png',  # An SDK image beside the package icon.
                     'build/Other.targets'):
            with self.assertRaisesRegex(ValueError, 'Unexpected files in a download-only package'):
                release.inspect_package(package(extra=[name]), MAPS, {MAPS['id']: MAPS})

    def test_the_binding_assembly_itself_is_required(self):
        for assembly in ('lib/net10.0-ios26.0/Google.Places.dll', 'lib/net10.0-ios26.0/fr/Google.Maps.resources.dll',
                         'lib/net10.0-maccatalyst26.0/Google.Maps.dll'):
            with self.assertRaisesRegex(ValueError, 'Unexpected files|Missing net10.0-ios assembly'):
                release.inspect_package(package(assembly=assembly), MAPS, {MAPS['id']: MAPS})
        with self.assertRaisesRegex(ValueError, 'Missing net10.0-ios assembly Google.Maps.dll'):
            release.inspect_package(package(assembly=None), MAPS, {MAPS['id']: MAPS})

    def test_the_url_has_to_sit_on_a_download_item(self):
        with self.assertRaisesRegex(ValueError, 'exactly one XamarinBuildDownload item'):
            release.inspect_package(package(item='None'), MAPS, {MAPS['id']: MAPS})

    def test_download_must_be_the_pinned_sdk_from_google(self):
        for url in (URL.replace('9.2.0', '9.3.0'), URL.replace('dl.google.com', 'example.com'),
                    URL.replace('https:', 'http:'), URL.replace('GoogleMaps', 'GooglePlaces')):
            with self.assertRaisesRegex(ValueError, 'does not download GoogleMaps-9.2.0.tar.gz'):
                release.inspect_package(package(url=url), MAPS, {MAPS['id']: MAPS})

    def test_commit_and_dependencies_are_checked(self):
        with self.assertRaisesRegex(ValueError, 'Wrong repository commit'):
            release.inspect_package(package(commit='other'), MAPS, {MAPS['id']: MAPS}, 'abc')
        with self.assertRaisesRegex(ValueError, 'Missing Xamarin.Build.Download'):
            release.inspect_package(package(dependency=''), MAPS, {MAPS['id']: MAPS})
        with self.assertRaisesRegex(ValueError, 'Out-of-scope dependency'):
            release.inspect_package(package(dependency='<dependency id="AdamE.Firebase.iOS.Core" version="1.0.0" />'),
                                    MAPS, {MAPS['id']: MAPS})

    def evidence(self, folder, **changes):
        release.write(folder / 'candidate/manifest.json', {'channel': 'maps', 'releaseVersion': None, 'sourceCommit': 'abc',
                                                           'packages': [{**MAPS, 'sha256': 'maps-bytes', 'file': 'maps.nupkg',
                                                                         'destinations': [], 'reused': False}]})
        release.write(folder / 'results/simulator.json',
                      {'Success': True, 'FatalError': None, 'Target': 'Maps', 'PackageVersion': '9.2.0.10',
                       'Cases': [{'Name': 'maps-managed-binding-loads', 'Success': True}], **changes})
        return types.SimpleNamespace(results_dir=folder / 'results', package_dir=folder / 'candidate')

    def test_validation_needs_three_step_outcomes_and_matching_simulator_evidence(self):
        passed = {'UNIT_TEST_OUTCOME': 'success', 'PACKAGE_INSPECTION_OUTCOME': 'success', 'CONSUMER_SHAPES_OUTCOME': 'success'}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.dict(os.environ, passed):
                release.collect_validation(self.evidence(folder))
                collected = release.read(folder / 'results/validation.json')
                self.assertEqual(collected['results'], dict.fromkeys(release.VALIDATIONS, 'passed'))
                self.assertEqual(collected['subject'], {'channel': 'maps', 'packages': {
                    MAPS['id']: {'version': '9.2.0.10', 'sha256': 'maps-bytes'}}})
                for changes, message in (({'Target': 'Places'}, 'another package'),
                                         ({'PackageVersion': '9.2.0.8'}, 'another package version'),
                                         ({'Cases': []}, 'missing or failed cases'),
                                         ({'Success': False}, 'simulator failed')):
                    with self.assertRaisesRegex(ValueError, message):
                        release.collect_validation(self.evidence(folder, **changes))
            with patch.dict(os.environ, {**passed, 'CONSUMER_SHAPES_OUTCOME': 'failure'}):
                with self.assertRaisesRegex(ValueError, 'consumers did not succeed'):
                    release.collect_validation(self.evidence(folder))

    def test_evidence_seals_only_the_candidate_it_was_collected_for(self):
        passed = {'UNIT_TEST_OUTCOME': 'success', 'PACKAGE_INSPECTION_OUTCOME': 'success', 'CONSUMER_SHAPES_OUTCOME': 'success'}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.dict(os.environ, passed):
                release.collect_validation(self.evidence(folder))
            sealed = types.SimpleNamespace(package_dir=folder / 'candidate', results=folder / 'results/validation.json')
            with patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': ''}):
                release.finalize(sealed)
                self.assertEqual(release.read(folder / 'candidate/manifest.json')['validation'],
                                 dict.fromkeys(release.VALIDATIONS, 'passed'))
                # The same evidence against Places, another Maps version, and other Maps bytes.
                places = {**MAPS, 'id': 'AdamE.Google.iOS.Places', 'version': '7.4.0.4', 'sha256': 'places-bytes',
                          'file': 'places.nupkg', 'destinations': [], 'reused': False}
                for channel, candidate in (('places', places),
                                           ('maps', {**places, 'id': MAPS['id'], 'version': '9.2.0.11', 'sha256': 'maps-bytes'}),
                                           ('maps', {**places, 'id': MAPS['id'], 'version': '9.2.0.10'})):
                    release.configure_channel(channel)
                    release.write(folder / 'other/manifest.json', {'channel': channel, 'releaseVersion': None,
                                                                   'sourceCommit': 'abc', 'packages': [candidate]})
                    with self.assertRaisesRegex(ValueError, 'another candidate'):
                        release.finalize(types.SimpleNamespace(package_dir=folder / 'other', results=sealed.results))
                # A bare status dictionary, the shape the other channels use, names no candidate.
                release.configure_channel('maps')
                release.write(folder / 'bare.json', dict.fromkeys(release.VALIDATIONS, 'passed'))
                with self.assertRaisesRegex(ValueError, 'another candidate'):
                    release.finalize(types.SimpleNamespace(package_dir=folder / 'candidate', results=folder / 'bare.json'))

    def test_only_the_channels_own_test_tooling_is_a_validation_input(self):
        files = ['tools/e2e/run-google-foundation.sh', 'tests/E2E/Google.Foundation/README.md',
                 'component_publish.cake', 'source/Google/Maps/Extensions.cs', 'scripts/check-maps-resource-manifest.py',
                 'source/Google/Places/Extension.cs', 'scripts/signin-release/validate.py',
                 'tests/E2E/Firebase.Foundation/README.md', 'signin_publish.cake']
        self.assertEqual(release.validation_reasons(files, [MAPS], 'maps'), sorted(files[:5]))
        places = {**MAPS, 'project': 'source/Google/Places/Places.csproj'}
        self.assertEqual(release.validation_reasons(files, [places], 'places'), sorted(files[:3] + files[5:6]))


if __name__ == '__main__':
    unittest.main()
