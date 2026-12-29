import importlib.util
import io
import os
from pathlib import Path
import plistlib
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
            item='XamarinBuildDownload',
            assemblies=('lib/net10.0-ios26.0/Google.Maps.dll', 'lib/net11.0-ios27.2/Google.Maps.dll')):
    items = ''.join(f'<{item} Include="x"><Url>{u}</Url></{item}>' for u in ([url] if isinstance(url, str) else url))
    targets = f'<Project><ItemGroup>{items}</ItemGroup></Project>'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('AdamE.Google.iOS.Maps.nuspec',
                         '<package><metadata><id>AdamE.Google.iOS.Maps</id><version>9.2.0.10</version>'
                         f'<icon>googleiosmaps_128x128.png</icon><repository type="git" commit="{commit}" /><dependencies>{dependency}</dependencies>'
                         '</metadata></package>')
        for assembly in assemblies:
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

    def test_the_workflow_names_each_validation_job_as_the_planner_looks_it_up(self):
        workflow = (ROOT / '.github/workflows/firebase-release.yml').read_text()
        for channel in ('firebase', 'signin', *release.DOWNLOAD_CHANNELS):
            release.configure_channel(channel)
            self.assertIn(f'\n    name: {release.LABEL} validation\n', workflow)

    def test_scope_is_exactly_the_channels_package(self):
        release.validate_scope([MAPS])
        places = {**MAPS, 'id': 'AdamE.Google.iOS.Places'}
        for packages in ([], [places], [MAPS, places], [MAPS, MAPS]):
            with self.assertRaisesRegex(ValueError, 'exactly its own packages'):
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
                release.inspect_package(package(extra=[assembly]), MAPS, {MAPS['id']: MAPS})
        for present, missing in (('net11.0-ios27.2', 'net10.0-ios'), ('net10.0-ios26.0', 'net11.0-ios')):
            with self.assertRaisesRegex(ValueError, f'Missing {missing} assembly Google.Maps.dll'):
                release.inspect_package(package(assemblies=[f'lib/{present}/Google.Maps.dll']), MAPS, {MAPS['id']: MAPS})

    def test_the_url_has_to_sit_on_a_download_item(self):
        with self.assertRaisesRegex(ValueError, 'exactly 1 XamarinBuildDownload item'):
            release.inspect_package(package(item='None'), MAPS, {MAPS['id']: MAPS})

    def test_download_must_be_the_pinned_sdk_from_google(self):
        for url in (URL.replace('9.2.0', '9.3.0'), URL.replace('dl.google.com', 'example.com'),
                    URL.replace('https:', 'http:'), URL.replace('GoogleMaps', 'GooglePlaces')):
            with self.assertRaisesRegex(ValueError, 'does not download GoogleMaps-9.2.0.tar.gz'):
                release.inspect_package(package(url=url), MAPS, {MAPS['id']: MAPS})

    def test_maps_11_downloads_both_archives_of_its_swift_package(self):
        maps = {**MAPS, 'pods': [{'Name': 'GoogleMaps', 'Version': '11.0.0'}]}
        base = 'https://dl.google.com/geosdk/swiftpm/11.0.0/'
        sdk, resources = base + 'GoogleMaps_3p.xcframework.zip', base + 'GoogleMapsResources.zip'
        release.inspect_package(package(url=[sdk, resources]), maps, {MAPS['id']: maps})
        with self.assertRaisesRegex(ValueError, 'exactly 2 XamarinBuildDownload item'):
            release.inspect_package(package(url=sdk), maps, {MAPS['id']: maps})
        for urls in ([sdk, sdk], [sdk, resources.replace('11.0.0', '11.3.0')],
                     [sdk.replace('/geosdk/', '/dl/geosdk/'), resources],
                     [sdk, resources.replace('/geosdk/', '/dl/geosdk/')],
                     [sdk.replace('dl.google.com', 'example.com'), resources]):
            with self.subTest(urls=urls), self.assertRaisesRegex(
                    ValueError, 'does not download .*GoogleMapsResources.zip.*GoogleMaps_3p.xcframework.zip'):
                release.inspect_package(package(url=urls), maps, {MAPS['id']: maps})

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
        for dotnet in ('10.0', '11.0'):
            release.write(folder / f'results/simulator-net{dotnet}.json',
                          {'Success': True, 'FatalError': None, 'Target': 'Maps', 'PackageVersion': '9.2.0.10',
                           'DotnetVersion': dotnet + '.1',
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
                                         ({'DotnetVersion': '10.0.1'}, 'not from net11.0'),
                                         ({'DotnetVersion': None}, 'not from net10.0'),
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


CORE = {'id': 'AdamE.MLKit.iOS.Core', 'version': '12.0.0.4', 'fingerprint': 'c', 'firebase': False,
        'project': 'source/MLKit/Core/Core.csproj', 'dependencies': [],
        'pods': [{'Name': 'MLKitCommon', 'Version': '12.0.0'}, {'Name': 'MLImage', 'Version': '1.0.0-beta6'},
                 {'Name': 'GoogleToolboxForMac', 'Version': '4.2.1'}]}
BARCODE = {'id': 'AdamE.MLKit.iOS.BarcodeScanning', 'version': '6.0.0.4', 'fingerprint': 'b', 'firebase': False,
           'project': 'source/MLKit/BarcodeScanning/BarcodeScanning.csproj', 'dependencies': [CORE['id']],
           'pods': [{'Name': 'MLKitBarcodeScanning', 'Version': '6.0.0'}]}
MLKIT = {p['id']: p for p in (CORE, BARCODE)}
CASES = release.DOWNLOAD_CHANNELS['mlkit']['cases']
SHARED = {'GTMSessionFetcher': '[3.5.0, 6.0.0)', 'GoogleDataTransport': '[10.1.0, 11.0.0)', 'GoogleUtilities': '[8.1.0, 9.0.0)',
          'Nanopb': '[3.30910.0, 4.0.0)', 'PromisesObjC': '[2.4.0, 3.0.0)'}


def mlkit_package(package, dependencies=None, archives=None, native=('GoogleToolboxForMac.xcframework/ios-arm64/GoogleToolboxForMac.framework/GoogleToolboxForMac',), extra=(),
                  variants=('', 'simulator')):
    core, assembly = package is CORE, package['id'].replace('AdamE.', '').replace('.iOS.', '.')
    if dependencies is None:
        dependencies = {'AdamE.Google.iOS.' + k: v for k, v in SHARED.items()} if core else {CORE['id']: CORE['version']}
    if archives is None:
        archives = ['MLKitCommon-12.0.0', 'MLImage-1.0.0-beta6'] if core else ['MLKitBarcodeScanning-6.0.0']
    dependencies = {'Xamarin.Build.Download': '0.11.4', **dependencies}
    items = ''.join(f'<XamarinBuildDownload Include="{a}"><Url>https://dl.google.com/dl/cpdc/0/{a}.tar.gz</Url></XamarinBuildDownload>'
                    for a in archives)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr(package['id'] + '.nuspec', f"<package><metadata><id>{package['id']}</id><version>{package['version']}</version>"
                         '<icon>icon.png</icon><repository type="git" commit="abc" /><dependencies>'
                         + ''.join(f'<dependency id="{i}" version="{v}" />' for i, v in dependencies.items())
                         + '</dependencies></metadata></package>')
        for name in ('icon.png', 'THIRD-PARTY-NOTICES.txt', f'lib/net10.0-ios26.0/{assembly}.dll', *extra):
            archive.writestr(name, b'x')
        for folder in ('build', 'buildTransitive'):
            archive.writestr(f"{folder}/{package['id']}.targets", f'<Project><ItemGroup>{items}</ItemGroup></Project>')
        if core and native:
            resources = io.BytesIO()
            with zipfile.ZipFile(resources, 'w') as inner:
                libraries = [{'SupportedPlatform': 'ios', **({'SupportedPlatformVariant': v} if v else {})} for v in variants]
                inner.writestr('manifest', '<BindingAssembly />')
                inner.writestr('GoogleToolboxForMac.xcframework/Info.plist', plistlib.dumps({'AvailableLibraries': libraries}))
                for name in native:
                    inner.writestr(name, b'x')
            archive.writestr(f'lib/net10.0-ios26.0/{assembly}.resources.zip', resources.getvalue())
    return buffer.getvalue()


class MLKitChannelTests(unittest.TestCase):
    def setUp(self):
        release.configure_channel('mlkit')
        self.addCleanup(release.configure_channel, 'firebase')

    def inspect(self, package, **changes):
        return release.inspect_package(mlkit_package(package, **changes), package, MLKIT, 'abc')

    def test_the_channel_publishes_only_core_and_barcode_scanning(self):
        self.assertEqual((release.CONFIG, release.TAG_PREFIX), ('eng/mlkit-release.json', 'mlkit-barcode-scanning-v'))
        release.validate_scope([CORE, BARCODE])
        for packages in ([CORE], [BARCODE], [BARCODE, CORE], [CORE, BARCODE, {**CORE, 'id': 'AdamE.MLKit.iOS.Vision'}]):
            with self.assertRaisesRegex(ValueError, 'exactly its own packages'):
                release.validate_scope(packages)
        # The release is named after the package that changes in every release.
        self.assertIs(release.root_package([CORE, BARCODE]), BARCODE)
        self.assertTrue(release.requires_new_channel_release([CORE['id']]))

    def test_both_packages_pass(self):
        self.assertEqual({d['id'] for d in self.inspect(CORE)} - {'Xamarin.Build.Download'},
                         {'AdamE.Google.iOS.' + name for name in SHARED})
        self.assertIn(CORE['id'], [d['id'] for d in self.inspect(BARCODE)])

    def test_core_declares_each_shared_package_its_sdk_links_against(self):
        for name in SHARED:
            kept = {'AdamE.Google.iOS.' + k: v for k, v in SHARED.items() if k != name}
            with self.assertRaisesRegex(ValueError, f'Missing dependency.*{name}'):
                self.inspect(CORE, dependencies=kept)
        with self.assertRaisesRegex(ValueError, 'Out-of-scope dependency'):
            self.inspect(BARCODE, dependencies={CORE['id']: '12.0.0.4', 'AdamE.Firebase.iOS.Core': '13.1.1'})
        with self.assertRaisesRegex(ValueError, 'Unsatisfied dependency'):
            self.inspect(BARCODE, dependencies={CORE['id']: '12.0.0.5'})

    def test_core_carries_its_open_source_framework_and_no_google_sdk(self):
        with self.assertRaisesRegex(ValueError, 'Unexpected native resources.*MLKitCommon'):
            self.inspect(CORE, native=('MLKitCommon.framework/MLKitCommon',))
        # Nor nested in the framework it does carry, where nothing references it and the scan tests would still pass.
        own = 'GoogleToolboxForMac.xcframework/ios-arm64/GoogleToolboxForMac.framework'
        for name in ('GoogleToolboxForMac.xcframework/ios-arm64/MLKitCommon.framework/MLKitCommon',
                     'GoogleToolboxForMac.xcframework/MLKitCommon.framework/MLKitCommon', own + '/Frameworks/MLKitCommon.framework/MLKitCommon',
                     own + '/MLKitCommon', own + '/Resources/MLKitCommon', own + '/Headers/MLKitCommon'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'Unexpected native resources.*MLKitCommon'):
                self.inspect(CORE, native=(own + '/GoogleToolboxForMac', name))
        catalyst = 'GoogleToolboxForMac.xcframework/ios-arm64_x86_64-maccatalyst/GoogleToolboxForMac.framework'
        self.inspect(CORE, native=[own + '/' + n for n in (
            'GoogleToolboxForMac', 'Info.plist', 'Headers/GTMNSData+zlib.h', 'Modules/module.modulemap', '_CodeSignature/CodeResources',
            'GoogleToolboxForMac_Privacy.bundle/PrivacyInfo.xcprivacy', 'GoogleToolboxForMac_Logger_Privacy.bundle/Info.plist')] + [catalyst + '/' + n for n in (
            'GoogleToolboxForMac', 'Headers', 'Resources', 'Versions/Current', 'Versions/A/GoogleToolboxForMac', 'Versions/A/Resources/Info.plist',
            'Versions/A/Resources/GoogleToolboxForMac_Privacy.bundle/Contents/Resources/PrivacyInfo.xcprivacy')])
        with self.assertRaisesRegex(ValueError, 'Missing native resources'):
            self.inspect(CORE, native=())
        with self.assertRaisesRegex(ValueError, 'Missing native platform slices'):
            self.inspect(CORE, variants=('',))
        # Barcode Scanning has no framework of its own.
        with self.assertRaisesRegex(ValueError, 'Unexpected files'):
            self.inspect(BARCODE, extra=['lib/net10.0-ios26.0/MLKit.BarcodeScanning.resources.zip'])

    def test_every_pinned_sdk_archive_is_downloaded(self):
        for archives in (['MLKitCommon-12.0.0'], ['MLKitCommon-12.0.0', 'MLImage-1.0.0-beta5'],
                         ['MLKitCommon-12.0.0', 'MLImage-1.0.0-beta6', 'MLKitVision-8.0.0']):
            with self.assertRaisesRegex(ValueError, 'XamarinBuildDownload item|does not download'):
                self.inspect(CORE, archives=archives)

    def test_evidence_is_tied_to_the_barcode_scanning_version(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, dict.fromkeys(release.DOWNLOAD_STEP_OUTCOMES.values(), 'success')):
            folder = Path(tmp)
            release.write(folder / 'manifest.json', {'channel': 'mlkit', 'packages': [{**p, 'sha256': p['id']} for p in (CORE, BARCODE)]})
            result = {'Success': True, 'Target': 'MLKit', 'PackageVersion': '6.0.0.4',
                      'Cases': [{'Name': name, 'Success': True} for name in sorted(CASES)]}
            arguments = types.SimpleNamespace(results_dir=folder, package_dir=folder)
            release.write(folder / 'simulator.json', result)
            release.collect_validation(arguments)
            release.write(folder / 'simulator.json', {**result, 'PackageVersion': '12.0.0.4'})
            with self.assertRaisesRegex(ValueError, 'another package version'):
                release.collect_validation(arguments)
            for name in CASES:
                with self.subTest(missing=name):
                    release.write(folder / 'simulator.json', {**result, 'Cases': [c for c in result['Cases'] if c['Name'] != name]})
                    with self.assertRaisesRegex(ValueError, 'missing cases: ' + name):
                        release.collect_validation(arguments)

    def test_the_required_cases_are_the_ones_the_consumer_test_records(self):
        spec = importlib.util.spec_from_file_location('mlkit_run', ROOT / 'tests/E2E/MLKit/run.py')
        run = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run)
        self.assertEqual(CASES, {f'{package}-is-the-candidate' for package in run.IDS}
                         | {f'{variant}-{check}' for variant in run.VARIANTS for check in ('device-build', 'simulator-build', 'scan')})

    def test_only_the_channels_own_test_tooling_is_a_validation_input(self):
        files = ['tests/E2E/MLKit/run.py', 'component_publish.cake', 'source/MLKit/Core/Core.targets', 'components.cake',
                 'tests/E2E/Google.Foundation/README.md', 'tools/e2e/run-google-foundation.sh', 'source/MLKit/Vision/Vision.csproj']
        self.assertEqual(release.validation_reasons(files, [CORE, BARCODE], 'mlkit'), sorted(files[:4]))


if __name__ == '__main__':
    unittest.main()
