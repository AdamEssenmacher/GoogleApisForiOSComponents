import copy
import hashlib
import importlib.util
import io
import json
import os
import plistlib
import re
from pathlib import Path
import shutil
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


consumers = load('review_consumers', 'scripts/signin-release/consumers.py')
validation = load('review_validation', 'scripts/signin-release/validate.py')
feed = load('review_feed', 'scripts/signin-release/integration_feed.py')
release = feed.release


def on_each_dotnet(runtime):
    return [runtime + ' dotnet=10.0.16', runtime + ' dotnet=11.0.1']


class ReviewRegressionTests(unittest.TestCase):
    def test_consumer_probe_matches_candidate_version_in_both_lanes(self):
        release.configure_channel('signin')
        self.addCleanup(release.configure_channel, 'firebase')
        for version in ('9.1.0', '9.1.0.1', '9.2.0', '9.2.0.1', '10.0.0', '10.0.0.1', '10.1.0', '10.1.0.1', '10.1.0.2', '10.1.0.3', '10.1.0.4'):
            amr = release.version(version) >= release.version('9.2.0')
            wrapper = release.version(version) >= release.version('10.0.0')
            with self.subTest(version=version), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                packages = [dict(id=n, version=version, sha256='expected') for n in sorted(release.SIGNIN_IDS)]
                release.write(folder / 'manifest.json', dict(channel='signin', packages=packages))
                for combined, lane in ((False, 'consumers'), (True, 'combined')):
                    for transitive in (False, True):
                        source = consumers.probe_source(combined, transitive, version)
                        for api in ('CreateAmrClaim()', 'CreateEssentialAmrClaim()', 'Constants.AmrClaimName'):
                            self.assertEqual(api in source, amr, (version, lane, transitive, api))
                        self.assertEqual('SignIn.WrapperIdentifier' in source, wrapper, (version, lane, transitive))
                        self.assertIn('CreateAuthTimeClaim()', source)
                        self.assertIn('CreateEssentialAuthTimeClaim()', source)
                        self.assertIn('user.RefreshToken.ExpirationDate', source)
                        for api in ('ConfigureWithCompletion(null)', 'ConfigureDebugProvider(key, null)', 'Constants.AppCheckErrorDomain'):
                            self.assertEqual(api in source, amr, (version, lane, transitive, api))
                        if amr:
                            guarded = source[source.index('#if !__MACCATALYST__'):source.index('#endif')]
                            self.assertIn('ConfigureDebugProvider(key, null)', guarded)
                            self.assertIn('Constants.AppCheckErrorDomain', guarded)
                        self.assertEqual('BindingProbe.Describe();' in source, transitive)
                        floor = int(re.search(r'selectors < (\d+)', source)[1])
                        self.assertEqual(floor, 73 if wrapper else 71 if amr else 67)
                        marker = re.search(r' claims=([^";]+)" \+ " dotnet=" \+ Environment.Version;', source)[1]
                        self.assertEqual(marker, ('auth_time,amr' if amr else 'auth_time') +
                                         (' wrapper=wrapperIdentifier' if wrapper else '') +
                                         (' firebase13=FIRAuth,FIRAnalytics,FIRFirestore' if combined else ''))
                        runtime = f'PASS classes=8 selectors={floor} claims={marker}'
                        release.write(folder / (lane + '.json'), dict(
                            Success=True, Cases=[dict(Success=True)], sourceCommit='abc', Lane=lane,
                            packageHashes={p['id']: p['sha256'] for p in packages},
                            Checks=sorted(release.SIGNIN_CHECKS) + on_each_dotnet(runtime)))
                with patch.dict(os.environ, UNIT_TEST_OUTCOME='success', PACKAGE_INSPECTION_OUTCOME='success', BUILD_COMMIT='abc'):
                    release.collect_validation(types.SimpleNamespace(results_dir=folder, package_dir=folder))

    def test_shared_native_frameworks_have_one_owner_in_combined_consumers(self):
        native_manifest = ROOT / 'source/Firebase/native-assets.json'
        if native_manifest.exists():
            # Firebase 13 uses Google's prebuilt closure. Swift Promises is no longer
            # a separate archive payload; RecaptchaInterop retains its AppCheckCore owner.
            manifest = json.loads(native_manifest.read_text())
            frameworks = [(p['id'], Path(a['path']).name) for p in manifest['packages']
                          for a in p['assets'] if a['kind'] == 'XCFramework']
            self.assertEqual([('Google.AppCheckCore', 'RecaptchaInterop.xcframework')],
                             [x for x in frameworks if x[1] == 'RecaptchaInterop.xcframework'])
            self.assertFalse(any(n == 'Promises.xcframework' for _, n in frameworks))
            core = next(p for p in manifest['packages'] if p['id'] == 'Firebase.Core')
            self.assertIn('AdamE.Google.iOS.AppCheckCore', core['dependencies'])
            return
        projects = {name: ET.parse(ROOT / path) for name, path in {
            'AppCheckCore': 'source/Google/AppCheckCore/AppCheckCore.csproj',
            'Core': 'source/Firebase/Core/Core.csproj',
            'Auth': 'source/Firebase/Auth/Auth.csproj',
        }.items()}
        for framework in ('Promises.xcframework', 'RecaptchaInterop.xcframework'):
            owners = [name for name, tree in projects.items() for item in tree.iter()
                      if item.tag in ('NativeReference', '_NativeReference')
                      and item.attrib['Include'].replace('\\', '/').split('/')[-1] == framework]
            self.assertEqual(['AppCheckCore'], owners, framework)
        dependencies = {item.attrib['Include']: item.attrib.get('Version')
                        for item in projects['Core'].iter('PackageReference')}
        self.assertEqual('[11.3.2.2,12.0.0)', dependencies['AdamE.Google.iOS.AppCheckCore'])

    def test_error_codes_compare_native_header_to_managed_values(self):
        header = 'kGIDSignInErrorCodeEMM = -6, kGIDSignInErrorCodeAmbiguousClaims = -7, kGIDSignInErrorCodeJSONSerializationFailure = -10, kGIDSignInErrorCodeRefreshTokenExpired = -11'
        managed = 'enum ErrorCode : long { Emm = -6, AmbiguousClaims = -7, JsonSerializationFailure = -10, RefreshTokenExpired = -11 }'
        validation.error_code_values(header, managed)
        for value in ('-6', '-7', '-10', '-11'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'error codes differ'):
                validation.error_code_values(header.replace(value, '-99'), managed)
            with self.subTest(managed=value), self.assertRaisesRegex(ValueError, 'error codes differ'):
                validation.error_code_values(header, managed.replace(value, '-99'))
        for missing in ('', 'kGIDSignInErrorCodeEMM = -6'):
            with self.assertRaisesRegex(ValueError, 'error codes differ'):
                validation.error_code_values(missing, managed)
        app_check = 'typedef NS_ERROR_ENUM(kGIDAppCheckErrorDomain, GIDAppCheckErrorCode) { kGIDAppCheckUnexpectedError = 1, };'
        managed += ' enum AppCheckErrorCode : long { UnexpectedError = 1 }'
        validation.error_code_values(header, managed)
        root = 'GoogleSignIn.framework'
        for suffix in ('/Headers/', '/Versions/A/Headers/'):
            entries = {root + suffix + 'GIDSignIn.h': header.encode(), root + suffix + 'GIDAppCheckError.h': app_check.encode()}
            validation.framework_error_codes(entries.__getitem__, entries, root, managed)
            for drift in (dict(header=app_check.replace('= 1', '= 2')), dict(managed=managed.replace('UnexpectedError = 1', 'UnexpectedError = 2')),
                          dict(managed=managed.replace(' enum AppCheckErrorCode : long { UnexpectedError = 1 }', ''))):
                with self.subTest(suffix=suffix, drift=drift), self.assertRaisesRegex(ValueError, 'App Check error codes differ'):
                    changed = dict(entries, **{root + suffix + 'GIDAppCheckError.h': drift.get('header', app_check).encode()})
                    validation.framework_error_codes(changed.__getitem__, changed, root, drift.get('managed', managed))
            for name in ('GIDSignIn.h', 'GIDAppCheckError.h'):
                partial = {k: v for k, v in entries.items() if not k.endswith('/' + name)}
                with self.subTest(suffix=suffix, missing=name), self.assertRaisesRegex(ValueError, 'Missing packed'):
                    validation.framework_error_codes(partial.__getitem__, partial, root, managed)

    def test_stale_native_archive_version_is_rejected(self):
        root = 'GoogleSignIn.xcframework/ios-arm64/GoogleSignIn.framework'
        for location in ('/Info.plist', '/Versions/A/Resources/Info.plist'):
            for native in ('9.0.0', '9.1.0'):
                with self.subTest(location=location, native=native):
                    entries = {root + location: plistlib.dumps(dict(CFBundleShortVersionString=native))}
                    if native == '9.1.0':
                        validation.framework_version(entries.__getitem__, entries, root, '9.1.0')
                    else:
                        with self.assertRaisesRegex(ValueError, 'version mismatch'):
                            validation.framework_version(entries.__getitem__, entries, root, '9.1.0')
        with self.assertRaisesRegex(ValueError, 'version mismatch'):
            validation.framework_version({}.__getitem__, [], root, '9.1.0')

    def test_rebuild_resources_are_inspected(self):
        name = 'GoogleSignIn_GoogleSignIn.bundle'
        for rid, location in (('iossimulator-arm64', ''), ('maccatalyst-arm64', 'Contents/Resources')):
            for damage in ('none', 'missing', 'changed', 'misplaced', 'duplicate', 'duplicate-shared', 'embedded'):
                with self.subTest(rid=rid, damage=damage), tempfile.TemporaryDirectory() as tmp:
                    project = Path(tmp) / 'Probe.csproj'
                    app = Path(tmp) / 'bin' / rid / 'Probe.app'
                    bundle = app / location / name
                    bundle.mkdir(parents=True)
                    (bundle / 'resource').write_text('original')
                    expected = {name: consumers.files(bundle)}
                    calls = []

                    def run(step, command, offline):
                        self.assertTrue(offline)
                        calls.append(step)
                        if '-t:Rebuild' in command:
                            if damage == 'missing':
                                shutil.rmtree(bundle)
                            elif damage == 'changed':
                                (bundle / 'resource').write_text('altered')
                            elif damage == 'misplaced':
                                shutil.move(bundle, app / 'elsewhere' / name)
                            elif damage == 'duplicate':
                                shutil.copytree(bundle, app / 'nested' / name)
                            elif damage == 'duplicate-shared':
                                (app / 'GoogleUtilities_Privacy.bundle').mkdir()
                                (app / 'nested/GoogleUtilities_Privacy.bundle').mkdir(parents=True)
                            elif damage == 'embedded':
                                (app / 'Frameworks/AppAuth.framework').mkdir(parents=True)

                    def build():
                        return consumers.build_application(run, 'probe', ['build'], project, rid, expected, rebuild=True)
                    if damage == 'none':
                        self.assertEqual(build(), app)
                    else:
                        with self.assertRaisesRegex(ValueError, 'static framework' if damage == 'embedded' else 'resource bundle'):
                            build()
                    self.assertEqual(calls, ['probe', 'probe-rebuild'])

    def test_a_consumer_run_on_a_runner_removes_its_own_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp, registered = Path(tmp).resolve(), []

            def record(function, *args, **kwargs):
                registered.append((function, args, kwargs))
            work = consumers.open_workspace(str(tmp), record)
            self.assertEqual(work.parent, tmp)
            (work / 'obj').mkdir()
            (work / 'obj/large').write_text('x')
            self.assertEqual(len(registered), 1)
            function, args, kwargs = registered.pop()
            function(*args, **kwargs)
            self.assertFalse(work.exists())
            self.assertTrue(tmp.is_dir())
            # Off a runner the workspace is kept to inspect.
            with patch.object(tempfile, 'tempdir', str(tmp)):
                local = consumers.open_workspace(None, record)
            self.assertTrue(local.is_dir())
            self.assertFalse(registered)

    def test_package_must_match_the_native_build_it_records(self):
        native = validation.native
        pins = native.source_pins()
        managed = 'enum ErrorCode : long { Emm = -6 } enum AppCheckErrorCode : long { UnexpectedError = 1 }'
        slices = [('ios-arm64', '', ['arm64']), ('ios-sim', 'simulator', ['arm64', 'x86_64']),
                  ('ios-catalyst', 'maccatalyst', ['arm64', 'x86_64'])]

        def package(fault=''):
            files = {}
            for name, identity in native.TARGETS.items():
                root = name + '.xcframework/'
                files[root + 'Info.plist'] = plistlib.dumps({'AvailableLibraries': [
                    dict(LibraryIdentifier=i, LibraryPath=name + '.framework', SupportedPlatform='ios',
                         SupportedArchitectures=a, **({'SupportedPlatformVariant': v} if v else {})) for i, v, a in slices]})
                for i, _, _ in slices:
                    folder = root + i + '/' + name + '.framework/'
                    files[folder + 'Info.plist'] = plistlib.dumps({'CFBundleShortVersionString': pins[identity]['state']['version']})
                    files[folder + name] = b'\xcf\xfa\xed\xfe dynamic' if fault == 'dynamic' and name == 'AppAuth' else b'!<arch>\nobjects'
                    if name == 'GoogleSignIn':
                        files[folder + 'Headers/GIDSignIn.h'] = b'kGIDSignInErrorCodeEMM = -6'
                        files[folder + 'Headers/GIDAppCheckError.h'] = b'kGIDAppCheckUnexpectedError = 1'
            files['resources/ios/GoogleSignIn_GoogleSignIn.bundle/PrivacyInfo.xcprivacy'] = b'privacy'
            for identity in set(native.TARGETS.values()):
                files['native-notices/' + pins[identity]['location'].rsplit('/', 1)[-1].removesuffix('.git') + '-LICENSE'] = b'terms'
            record = dict(sources=list(pins.values()), frameworks=sorted(native.TARGETS),
                          files={n: hashlib.sha256(b).hexdigest() for n, b in files.items()})
            if fault == 'sources':
                record['sources'] = copy.deepcopy(record['sources'])
                record['sources'][0]['state']['revision'] = '0' * 40
            elif fault == 'framework':
                files['GTMAppAuth.xcframework/ios-arm64/GTMAppAuth.framework/GTMAppAuth'] = b'!<arch>\naltered'
            elif fault == 'resource':
                files['resources/ios/GoogleSignIn_GoogleSignIn.bundle/PrivacyInfo.xcprivacy'] = b'altered'
            elif fault == 'missing':
                del files['resources/ios/GoogleSignIn_GoogleSignIn.bundle/PrivacyInfo.xcprivacy']
            elif fault == 'extra':
                files['FBLPromises.xcframework/Info.plist'] = b'owned by another package'
            manifest = '<BindingAssembly>' + ''.join(f'<NativeReference Name="{n}.xcframework"/>' for n in native.TARGETS) + '</BindingAssembly>'
            sidecar = io.BytesIO()
            with zipfile.ZipFile(sidecar, 'w') as z:
                z.writestr('manifest', manifest)
                for n, b in files.items():
                    if '.xcframework/' in n:
                        z.writestr(n, b)
            result = io.BytesIO()
            with zipfile.ZipFile(result, 'w') as z:
                z.writestr('native-provenance/NATIVE-BUILD.json', json.dumps(record))
                for target in ('net10.0-ios26.0', 'net10.0-maccatalyst26.0', 'net11.0-ios27.2', 'net11.0-maccatalyst27.2'):
                    if fault != 'sidecar' or target != 'net11.0-ios27.2':
                        z.writestr(f'lib/{target}/Google.SignIn.resources.zip', sidecar.getvalue())
                    if fault != 'assembly' or target != 'net11.0-ios27.2':
                        z.writestr(f'lib/{target}/Google.SignIn.dll', b'{BUILD_COMMIT}' if fault == 'placeholder' else b'abc')
                for n, b in files.items():
                    if '.xcframework/' not in n:
                        z.writestr(validation.packaged_path(n), b)
            return result.getvalue()

        targets = release.declared_targets(ET.parse(native.PROJECT))
        self.assertEqual(targets, [f'{dotnet}-{p}' for dotnet in release.SIGNIN_DOTNET_VERSIONS for p in ('ios', 'maccatalyst')])
        validation.inspect(package(), pins, native.TARGETS, managed, targets)
        for fault, message in (('sources', 'other native sources'), ('framework', 'Altered native file'), ('resource', 'Altered native file'),
                               ('missing', 'resources or notices differ'), ('extra', 'frameworks differ'), ('dynamic', 'static library'),
                               ('placeholder', 'left unfilled'), ('assembly', 'Missing assemblies'), ('sidecar', 'native resources: net11.0-ios')):
            with self.subTest(fault=fault), self.assertRaisesRegex(ValueError, message):
                validation.inspect(package(fault), pins, native.TARGETS, managed, targets)

    def test_restore_configuration_never_repeats_a_source(self):
        # NuGet merges sources with one address, and packages mapped to the lost one cannot be restored.
        for feed, mapped in ((None, 0), (Path('feed'), 2), (Path('R&D "new" <1>/feed'), 2)):
            with self.subTest(feed=feed):
                config = ET.fromstring(validation.native.nuget_config(feed))
                addresses = [e.get('value') for e in config.iter('add')]
                self.assertEqual(len(addresses), len(set(addresses)))
                self.assertIn('https://api.nuget.org/v3/index.json', addresses)
                self.assertEqual(len(list(config.iter('package'))), mapped)
                if feed:
                    self.assertIn(str(feed.resolve()), addresses)

    def test_dependency_ranges_follow_the_pinned_sources_and_admit_later_firebase_13_packages(self):
        native = validation.native
        native.validate_contract()
        original = native.PROJECT.read_text()
        support = json.loads((ROOT / 'source/Firebase/native-assets.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / 'source/Google/SignIn/SignIn.csproj'
            project.parent.mkdir(parents=True)
            shutil.copy2(native.PROJECT.parent / 'SignIn.targets', project.parent)
            (root / 'source/Firebase').mkdir()

            def check(text=original, utilities='8.1.5.3'):
                project.write_text(text)
                for p in support['packages']:
                    if p['package'].endswith('.GoogleUtilities'):
                        p['version'] = utilities
                (root / 'source/Firebase/native-assets.json').write_text(json.dumps(support))
                with patch.object(native, 'ROOT', root), patch.object(native, 'PROJECT', project):
                    native.validate_contract()
            for later in ('8.1.5.4', '8.2.0'):
                check(utilities=later)
            for version in ('9.0.0', '8.1.5.2'):
                with self.subTest(version=version), self.assertRaisesRegex(ValueError, 'is outside'):
                    check(utilities=version)
            for bounds in ('[8.1.5.3]', '[8.1.5.3,10.0.0)', '[8.1.0.4,9.0.0)', '8.1.5.3'):
                with self.subTest(bounds=bounds), self.assertRaisesRegex(ValueError, 'must be a range'):
                    check(original.replace('[8.1.5.3,9.0.0)', bounds))

    def test_native_platform_and_variant_both_identify_slice(self):
        libraries = [dict(SupportedPlatform='ios', SupportedArchitectures=['arm64'], LibraryIdentifier='device'),
                     dict(SupportedPlatform='ios', SupportedPlatformVariant='simulator',
                          SupportedArchitectures=['arm64', 'x86_64']),
                     dict(SupportedPlatform='ios', SupportedPlatformVariant='maccatalyst',
                          SupportedArchitectures=['arm64', 'x86_64'])]
        validation.native_libraries(libraries, 'fixture')
        with self.assertRaises(ValueError):
            validation.native_libraries(libraries + [dict(SupportedPlatform='macos', SupportedArchitectures=['arm64', 'x86_64'])], 'fixture')
        missing_device = copy.deepcopy(libraries)
        missing_device[0]['SupportedPlatform'] = 'macos'
        wrong_device = copy.deepcopy(libraries)
        wrong_device[0]['SupportedArchitectures'] = ['x86_64']
        wrong_device.append(dict(SupportedPlatform='macos', SupportedArchitectures=['arm64']))
        foreign_simulator = copy.deepcopy(libraries)
        foreign_simulator[1]['SupportedPlatform'] = 'tvos'
        for invalid in (missing_device, wrong_device, foreign_simulator, libraries + [libraries[0]]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validation.native_libraries(invalid, 'fixture')

    def test_combined_requires_distinct_lane_and_runtime_evidence(self):
        release.configure_channel('signin')
        self.addCleanup(release.configure_channel, 'firebase')
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            packages = [{'id': n, 'sha256': 'expected'} for n in sorted(release.SIGNIN_IDS)]
            release.write(folder / 'manifest.json', {'channel': 'signin', 'packages': packages})
            standalone = dict(Success=True, Cases=[{'Success': True}], sourceCommit='abc', Lane='consumers',
                              Checks=sorted(release.SIGNIN_CHECKS) + on_each_dotnet('PASS classes=8 selectors=58'),
                              packageHashes={p['id']: p['sha256'] for p in packages})
            release.write(folder / 'consumers.json', standalone)
            args = types.SimpleNamespace(results_dir=folder, package_dir=folder)
            with patch.dict(os.environ, UNIT_TEST_OUTCOME='success', PACKAGE_INSPECTION_OUTCOME='success', BUILD_COMMIT='abc'):
                release.write(folder / 'combined.json', standalone)
                with self.assertRaisesRegex(ValueError, 'wrong lane'):
                    release.collect_validation(args)
                combined = {**standalone, 'Lane': 'combined'}
                release.write(folder / 'combined.json', combined)
                with self.assertRaisesRegex(ValueError, 'combined Firebase'):
                    release.collect_validation(args)
                combined['Checks'] = sorted(release.SIGNIN_CHECKS) + on_each_dotnet(
                    'PASS classes=8 selectors=58 firebase13=FIRAuth,FIRAnalytics,FIRFirestore')
                release.write(folder / 'combined.json', combined)
                release.collect_validation(args)
                self.assertEqual(release.read(folder / 'validation.json')['combined'], 'passed')
                # A probe has to run on every .NET version, and only its own version counts.
                complete = combined['Checks']
                for checks in (complete[:-1], complete[:-1] + [complete[-1].replace('11.0.1', '10.0.16')],
                               [c for c in complete if c != 'net11-maccatalyst-transitive-maccatalyst-arm64']):
                    release.write(folder / 'combined.json', {**combined, 'Checks': checks})
                    with self.assertRaisesRegex(ValueError, 'platform/runtime matrix'):
                        release.collect_validation(args)

    def test_fixture_feed_enforces_exact_closure_and_versions(self):
        release.configure_channel('signin')
        self.addCleanup(release.configure_channel, 'firebase')
        roots = ['AdamE.Firebase.iOS.' + n for n in ('Auth', 'Analytics', 'CloudFirestore')]
        support = 'AdamE.Google.iOS.GoogleAppMeasurement'
        metadata = [dict(id=n, version='13.0.0', dependencies=[support]) for n in roots]
        metadata += [dict(id=support, version='13.0.0', dependencies=['AdamE.Google.iOS.GoogleUtilities'])]
        for fault in ('none', 'google', 'third-party', 'extra-firebase', 'missing', 'duplicate', 'version', 'firebase12', 'tamper'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                candidate = folder / 'candidate'
                candidate.mkdir()
                packages = []
                for index, name in enumerate(sorted(release.SIGNIN_IDS)):
                    path = candidate / f'sealed-{index}.nupkg'
                    path.write_text(name)
                    packages.append(dict(id=name, file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
                release.write(candidate / 'manifest.json', dict(channel='signin', packages=packages))
                identities = {n: dict(id=n, version='13.0.0') for n in roots + [support]}
                identities['shared'] = dict(id='AdamE.Google.iOS.GoogleUtilities', version='99.0.0')
                if fault in ('google', 'third-party', 'extra-firebase'):
                    identities['stray'] = dict(id={'google': 'AdamE.Google.iOS.Maps', 'third-party': 'Other.Package',
                                                  'extra-firebase': 'AdamE.Firebase.iOS.Messaging'}[fault], version='13.0.0')
                elif fault == 'missing':
                    del identities[roots[0]]
                elif fault == 'duplicate':
                    identities['duplicate'] = identities[roots[0]]
                elif fault == 'version':
                    identities[roots[0]] = dict(id=roots[0], version='13.1.0')
                elif fault == 'tamper':
                    (candidate / packages[0]['file']).write_text('tampered')
                records = copy.deepcopy(metadata)
                if fault == 'firebase12':
                    records[0]['version'] = '12.13.0'
                paths = []
                for index, key in enumerate(identities):
                    path = folder / f'fixture-{index}.nupkg'
                    path.write_text(json.dumps(identities[key]))
                    paths.append(path)
                output = folder / 'feed'
                output.mkdir()
                sentinel = output / 'previous'
                sentinel.touch()
                with patch.object(release, 'package_info', side_effect=lambda b: json.loads(b)):
                    if fault == 'none':
                        feed.stage_feed(candidate, paths, records, output)
                        self.assertEqual(len(list(output.glob('*.nupkg'))), 9)
                        self.assertFalse(sentinel.exists())
                    else:
                        with self.assertRaises(ValueError):
                            feed.stage_feed(candidate, paths, records, output)
                        self.assertTrue(sentinel.exists())

    def test_published_fixtures_require_identical_inputs_and_sealed_payloads(self):
        roots = ['AdamE.Firebase.iOS.' + n for n in ('Auth', 'Analytics', 'CloudFirestore')]
        # Sign-In is compiled with the shared packages of the same release, so they are fetched too.
        roots += sorted(release.SIGNIN_SHARED_IDS)
        metadata = [dict(id=n, version='13.1.1', dependencies=[]) for n in roots]
        current = {n: dict(id=n, fingerprint='f-' + n) for n in roots}
        payloads = {n: n.encode() for n in roots}

        def latest():
            return dict(releaseVersion='13.1.1', packages=[
                dict(id=n, version='13.1.1', fingerprint='f-' + n, payloadHash='h-' + n) for n in roots])

        def fetch(record):
            return payloads.get(record['id'])

        with patch.object(release, 'payload_hash', side_effect=lambda b: 'h-' + b.decode()):
            selected, reason = feed.published_fixtures(metadata, current, latest(), [fetch])
            self.assertEqual(selected, payloads)
            self.assertIsNone(reason)
            for fault in ('unreleased', 'version', 'fingerprint', 'absent'):
                with self.subTest(fault=fault):
                    published, fetchers = latest(), [fetch]
                    if fault == 'unreleased':
                        published = None
                    elif fault == 'version':
                        published['packages'][0]['version'] = '13.1.0'
                    elif fault == 'fingerprint':
                        published['packages'][0]['fingerprint'] = 'changed'
                    else:
                        fetchers = [lambda record: None]
                    selected, reason = feed.published_fixtures(metadata, current, published, fetchers)
                    self.assertIsNone(selected)
                    self.assertTrue(reason)
            tampered = latest()
            tampered['packages'][1]['payloadHash'] = 'other'
            with self.assertRaisesRegex(ValueError, 'differs from its release manifest'):
                feed.published_fixtures(metadata, current, tampered, [fetch])

    def test_fixture_staging_retains_major_version_policy_for_roots_and_dependencies(self):
        roots = ['AdamE.Firebase.iOS.' + n for n in ('Auth', 'Analytics', 'CloudFirestore')]
        dependency = 'AdamE.Firebase.iOS.Core'
        baseline = [dict(id=n, version='13.1.1', dependencies=[dependency]) for n in roots]
        baseline.append(dict(id=dependency, version='13.1.1', dependencies=[]))
        self.assertEqual(set(feed.fixture_packages(baseline)), set(roots + [dependency]))
        for name in (roots[0], dependency):
            with self.subTest(package=name):
                metadata = [{**p, 'version': '12.14.0'} if p['id'] == name else p for p in baseline]
                with self.assertRaisesRegex(ValueError, 'Only Firebase 13 fixtures are permitted'):
                    feed.fixture_packages(metadata)

    def test_91_release_requires_claims_probe_in_each_lane(self):
        release.configure_channel('signin')
        self.addCleanup(release.configure_channel, 'firebase')
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            packages = [dict(id=n, version='9.1.0.0', sha256='expected') for n in sorted(release.SIGNIN_IDS)]
            release.write(folder / 'manifest.json', dict(channel='signin', packages=packages))
            args = types.SimpleNamespace(results_dir=folder, package_dir=folder)
            def evidence(lane, claims):
                runtime = 'PASS classes=8 selectors=67' + (' claims=auth_time' if claims else '')
                if lane == 'combined':
                    runtime += ' firebase13=FIRAuth,FIRAnalytics,FIRFirestore'
                return dict(Success=True, Cases=[dict(Success=True)], sourceCommit='abc', Lane=lane,
                            packageHashes={p['id']: p['sha256'] for p in packages},
                            Checks=sorted(release.SIGNIN_CHECKS) + on_each_dotnet(runtime))
            with patch.dict(os.environ, UNIT_TEST_OUTCOME='success', PACKAGE_INSPECTION_OUTCOME='success', BUILD_COMMIT='abc'):
                for missing in ('consumers', 'combined', None):
                    for lane in ('consumers', 'combined'):
                        release.write(folder / (lane + '.json'), evidence(lane, lane != missing))
                    if missing:
                        with self.assertRaisesRegex(ValueError, 'claims runtime'):
                            release.collect_validation(args)
                    else:
                        release.collect_validation(args)
                for counts in ('classes=7 selectors=67', 'classes=8 selectors=66'):
                    incomplete = evidence('consumers', True)
                    incomplete['Checks'][-1] = 'PASS ' + counts + ' claims=auth_time dotnet=11.0.1'
                    release.write(folder / 'consumers.json', incomplete)
                    with self.assertRaisesRegex(ValueError, 'claims runtime'):
                        release.collect_validation(args)

    def test_92_requires_amr_app_check_and_its_complete_selector_inventory(self):
        release.configure_channel('signin')
        self.addCleanup(release.configure_channel, 'firebase')
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            packages = [dict(id=n, version='9.2.0.0', sha256='expected') for n in sorted(release.SIGNIN_IDS)]
            release.write(folder / 'manifest.json', dict(channel='signin', packages=packages))
            args = types.SimpleNamespace(results_dir=folder, package_dir=folder)
            def evidence(lane, runtime):
                if lane == 'combined':
                    runtime += ' firebase13=FIRAuth,FIRAnalytics,FIRFirestore'
                return dict(Success=True, Cases=[dict(Success=True)], sourceCommit='abc', Lane=lane,
                            packageHashes={p['id']: p['sha256'] for p in packages},
                            Checks=sorted(release.SIGNIN_CHECKS) + on_each_dotnet(runtime))
            valid = 'PASS classes=8 selectors=71 claims=auth_time,amr'
            with patch.dict(os.environ, UNIT_TEST_OUTCOME='success', PACKAGE_INSPECTION_OUTCOME='success', BUILD_COMMIT='abc'):
                for lane in ('consumers', 'combined'):
                    release.write(folder / (lane + '.json'), evidence(lane, valid))
                release.collect_validation(args)
                for lane in ('consumers', 'combined'):
                    for invalid in ('PASS classes=8 selectors=71 claims=auth_time',
                                    'PASS classes=8 selectors=69 claims=auth_time,amr',
                                    'PASS classes=8 selectors=70 claims=auth_time,amr',
                                    'PASS classes=7 selectors=71 claims=auth_time,amr'):
                        with self.subTest(lane=lane, runtime=invalid):
                            release.write(folder / (lane + '.json'), evidence(lane, invalid))
                            with self.assertRaisesRegex(ValueError, 'claims runtime'):
                                release.collect_validation(args)
                            release.write(folder / (lane + '.json'), evidence(lane, valid))

    def test_100_requires_wrapper_identifier_and_its_selectors(self):
        release.configure_channel('signin')
        self.addCleanup(release.configure_channel, 'firebase')
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            packages = [dict(id=n, version='10.0.0.0', sha256='expected') for n in sorted(release.SIGNIN_IDS)]
            release.write(folder / 'manifest.json', dict(channel='signin', packages=packages))
            args = types.SimpleNamespace(results_dir=folder, package_dir=folder)
            def evidence(lane, runtime):
                if lane == 'combined':
                    runtime += ' firebase13=FIRAuth,FIRAnalytics,FIRFirestore'
                return dict(Success=True, Cases=[dict(Success=True)], sourceCommit='abc', Lane=lane,
                            packageHashes={p['id']: p['sha256'] for p in packages},
                            Checks=sorted(release.SIGNIN_CHECKS) + on_each_dotnet(runtime))
            valid = 'PASS classes=8 selectors=73 claims=auth_time,amr wrapper=wrapperIdentifier'
            with patch.dict(os.environ, UNIT_TEST_OUTCOME='success', PACKAGE_INSPECTION_OUTCOME='success', BUILD_COMMIT='abc'):
                for lane in ('consumers', 'combined'):
                    release.write(folder / (lane + '.json'), evidence(lane, valid))
                release.collect_validation(args)
                for lane in ('consumers', 'combined'):
                    for invalid in ('PASS classes=8 selectors=73 claims=auth_time,amr',
                                    'PASS classes=8 selectors=71 claims=auth_time,amr wrapper=wrapperIdentifier',
                                    'PASS classes=8 selectors=72 claims=auth_time,amr wrapper=wrapperIdentifier',
                                    'PASS classes=7 selectors=73 claims=auth_time,amr wrapper=wrapperIdentifier'):
                        with self.subTest(lane=lane, runtime=invalid):
                            release.write(folder / (lane + '.json'), evidence(lane, invalid))
                            with self.assertRaisesRegex(ValueError, 'claims runtime'):
                                release.collect_validation(args)
                            release.write(folder / (lane + '.json'), evidence(lane, valid))


    def test_shared_support_packages_are_reused_from_the_firebase_channel(self):
        manifest = dict(sourceCommit='signin-commit',
                        changed=sorted(release.SIGNIN_IDS))
        release.configure_channel('signin')
        self.addCleanup(release.configure_channel, 'firebase')
        for package_id in sorted(release.SIGNIN_SHARED_IDS):
            with self.subTest(package=package_id):
                # Firebase published these under its own commit, so Sign-In reuses them as they are.
                self.assertIsNone(release.published_commit_requirement(manifest, package_id))
        # The release's own root still has to come from this commit.
        self.assertEqual('signin-commit',
                         release.published_commit_requirement(manifest, release.SIGNIN_ROOT_ID))
        # An unchanged package is never held to a commit, shared or not.
        self.assertIsNone(release.published_commit_requirement(dict(manifest, changed=[]),
                                                              release.SIGNIN_ROOT_ID))
        release.configure_channel('firebase')
        for package_id in sorted(release.SIGNIN_IDS):
            with self.subTest(channel='firebase', package=package_id):
                self.assertEqual('signin-commit',
                                 release.published_commit_requirement(manifest, package_id))


    def test_third_party_notices_match_the_pinned_native_versions(self):
        """The shipped notices carry native versions that nothing else gates.

        `External-Dependency-Info.txt` is packed as THIRD-PARTY-NOTICES.txt and is the only
        per-release Sign-In input with no runtime or build check, so a version bump that misses it
        would ship notices naming the previous native SDK.
        """
        pins = validation.native.source_pins()
        pinned = {name: pins[identity]['state']['version'] for name, identity in
                  (('GoogleSignIn', 'googlesignin-ios'), ('AppAuth', 'appauth-ios'), ('GTMAppAuth', 'gtmappauth'))}
        notices = (ROOT / 'source/Google/SignIn/External-Dependency-Info.txt').read_text()
        headline = notices.splitlines()[0]
        self.assertEqual(pinned, dict(re.findall(r'(\w+) (\d+\.\d+\.\d+)', headline)), headline)
        # The upstream section header and its tag URL name the same native Sign-In version.
        native = pinned['GoogleSignIn']
        self.assertIn('# GoogleSignIn %s\n' % native, notices)
        self.assertIn('GoogleSignIn-iOS/tree/%s\n' % native, notices)


if __name__ == '__main__':
    unittest.main()
