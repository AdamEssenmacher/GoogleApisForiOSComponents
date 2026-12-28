#!/usr/bin/env python3
"""Inspect the sealed Sign-In package against its own native build, and keep that build's record."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import plistlib
import re
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('release', ROOT / 'scripts/firebase-release/release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
spec = importlib.util.spec_from_file_location('signin_native', ROOT / 'tools/signin-native/build.py')
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)


def native_libraries(libraries, framework):
    """Index the slices of one xcframework."""
    indexed = {}
    for lib in libraries:
        key = (lib['SupportedPlatform'], lib.get('SupportedPlatformVariant', ''))
        if key in indexed:
            raise ValueError('Duplicate native platform slice: ' + framework)
        indexed[key] = lib
    actual = {key: set(lib['SupportedArchitectures']) for key, lib in indexed.items()}
    expected = {('ios', ''): {'arm64'}, ('ios', 'simulator'): {'arm64', 'x86_64'},
                ('ios', 'maccatalyst'): {'arm64', 'x86_64'}}
    if actual != expected:
        raise ValueError('Unexpected native slices/architectures: ' + framework)
    return indexed


def framework_version(read, entries, root, expected):
    paths = [root + suffix for suffix in ('/Info.plist', '/Resources/Info.plist',
                                          '/Versions/A/Resources/Info.plist')]
    actual = None
    for path in paths:
        if path not in entries:
            continue
        try:
            actual = plistlib.loads(read(path)).get('CFBundleShortVersionString')
            break
        except plistlib.InvalidFileException:
            continue  # A versioned-framework symlink can precede its actual plist.
    if not actual or release.version(actual) != release.version(expected):
        raise ValueError(f'Native framework version mismatch: {root}; expected {expected}, found {actual}')


def error_code_values(header, managed_source, prefix='kGIDSignInErrorCode', enum_name='ErrorCode', label='Sign-In'):
    native = {name.casefold(): int(value) for name, value in re.findall(
        r'\b' + prefix + r'(\w+)\s*=\s*(-?\d+)', header)}
    enum = re.search(r'\benum ' + enum_name + r'\s*:\s*long\s*\{([^}]+)\}', managed_source)
    managed = {} if enum is None else {name.casefold(): int(value) for name, value in re.findall(
        r'\b(\w+)\s*=\s*(-?\d+)', enum[1])}
    if not native or native != managed:
        raise ValueError(f'Native/managed {label} error codes differ: native={native}, managed={managed}')


def framework_header(entries, root, name):
    paths = [root + suffix + name for suffix in ('/Headers/', '/Versions/A/Headers/')]
    return next((path for path in paths if path in entries), None)


def framework_error_codes(read, entries, root, managed_source):
    header = framework_header(entries, root, 'GIDSignIn.h')
    app_check = framework_header(entries, root, 'GIDAppCheckError.h')
    if header is None or app_check is None:
        raise ValueError('Missing packed Sign-In error-code header: ' + root)
    error_code_values(read(header).decode(), managed_source)
    error_code_values(read(app_check).decode(), managed_source,
                      prefix='kGIDAppCheck', enum_name='AppCheckErrorCode', label='App Check')


def static_library(data):
    """Whether every architecture in a framework binary is a static archive, not a dynamic library."""
    if data[:4] == b'\xca\xfe\xba\xbe':
        count = int.from_bytes(data[4:8], 'big')
        offsets = [int.from_bytes(data[16 + 20 * i:20 + 20 * i], 'big') for i in range(count)]
    else:
        offsets = [0]
    return bool(offsets) and all(data[o:o + 8] == b'!<arch>\n' for o in offsets)


RESOURCES = 'build/native-resources/'


def signin_bundles(data, platform, rid):
    """The packed resource bundles an application for this runtime has to receive, as hashes by file."""
    folder = 'maccatalyst' if platform == 'maccatalyst' else 'simulator' if rid.startswith('iossimulator') else 'ios'
    prefix = RESOURCES + folder + '/'
    bundles = {}
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        for name in package.namelist():
            if name.startswith(prefix) and not name.endswith('/'):
                bundle, relative = name[len(prefix):].split('/', 1)
                bundles.setdefault(bundle, {})[relative] = hashlib.sha256(package.read(name)).hexdigest()
    if not bundles:
        raise ValueError('Missing packed Sign-In resource bundles: ' + folder)
    return bundles


def support_bundles(data, platform, rid):
    """The names of the bundles a Firebase 13 support package adds to an application for this runtime."""
    folder = 'catalyst' if platform == 'maccatalyst' else 'simulator' if rid.startswith('iossimulator') else 'device'
    prefix = 'build/bundles/' + folder + '/'
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        return {n[len(prefix):].split('/', 1)[0] for n in package.namelist() if n.startswith(prefix) and n != prefix}


def packaged_path(name):
    """Where the package holds a file of the native build, outside its frameworks."""
    return RESOURCES + name[len('resources/'):] if name.startswith('resources/') else name


def inspect(data, pins, frameworks, managed_source, targets):
    """Compare the package with the record of the native build it was packed from.

    targets are the project's target frameworks; each has its own assembly and copy of the frameworks.
    """
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = {n for n in archive.namelist() if not n.endswith('/')}
        record = json.loads(archive.read('native-provenance/NATIVE-BUILD.json'))
        if {p['identity']: p for p in record['sources']} != pins or set(record['frameworks']) != set(frameworks):
            raise ValueError('The package was built from other native sources than this checkout pins')
        native = {n: h for n, h in record['files'].items() if n.split('/')[0].endswith('.xcframework')}
        loose = {packaged_path(n): h for n, h in record['files'].items() if n not in native}
        if {n for n in names if n.startswith((RESOURCES, 'native-notices/'))} != set(loose):
            raise ValueError('Packed resources or notices differ from the native build')
        for name, expected in loose.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError('Altered native file: ' + name)
        for identity in frameworks.values():
            repository = pins[identity]['location'].rsplit('/', 1)[-1].removesuffix('.git')
            if not any(n.startswith('native-notices/' + repository + '-') for n in loose):
                raise ValueError('Missing upstream licence: ' + repository)
        assemblies = [n for n in names if n.endswith('/Google.SignIn.dll')]
        if len(assemblies) != len(targets) or any(b'{BUILD_' in archive.read(n) for n in assemblies):
            raise ValueError('Missing assemblies, or build information left unfilled')
        for target in targets:
            sidecars = [n for n in names if n.startswith('lib/') and release.built_for(n.split('/')[1], target) and n.endswith('.resources.zip')]
            if len(sidecars) != 1:
                raise ValueError('Missing/duplicate native resources: ' + target)
            with zipfile.ZipFile(io.BytesIO(archive.read(sidecars[0]))) as sidecar:
                read, entries = sidecar.read, {n for n in sidecar.namelist() if not n.endswith('/')}
                references = {r.attrib['Name'] for r in ET.fromstring(read('manifest')).findall('NativeReference')}
                if references != {f + '.xcframework' for f in frameworks} or entries != set(native) | {'manifest'}:
                    raise ValueError('Packed frameworks differ from the native build: ' + target)
                for name, expected in native.items():
                    if hashlib.sha256(read(name)).hexdigest() != expected:
                        raise ValueError('Altered native file: ' + name)
                for framework, identity in frameworks.items():
                    bundle = framework + '.xcframework'
                    for lib in native_libraries(plistlib.loads(read(bundle + '/Info.plist'))['AvailableLibraries'], bundle).values():
                        root = bundle + '/' + lib['LibraryIdentifier'] + '/' + lib['LibraryPath']
                        framework_version(read, entries, root, pins[identity]['state']['version'])
                        if not static_library(read(root + '/' + framework)):
                            raise ValueError('Firebase 13 needs a static library: ' + root)
                        if framework == 'GoogleSignIn':
                            framework_error_codes(read, entries, root, managed_source)


def main():
    release.configure_channel('signin')
    folder = ROOT / 'output/signin-candidate'
    candidate = release.read(folder / 'manifest.json')
    release.validate_manifest_channel(candidate)
    pins = native.validate_contract()
    for package in candidate['packages']:
        data = (folder / package['file']).read_bytes()
        if hashlib.sha256(data).hexdigest() != package['sha256']:
            raise ValueError('Candidate hash mismatch')
        if any(d['id'] == 'Xamarin.Build.Download' for d in release.package_info(data)['dependencies']):
            raise ValueError('Packed Sign-In closure unexpectedly depends on XBD')
        if package['id'] == release.SIGNIN_ROOT_ID:
            inspect(data, pins, native.TARGETS, (ROOT / 'source/Google/SignIn/Enums.cs').read_text(),
                    release.declared_targets(ET.parse(native.PROJECT)))
            evidence = ROOT / 'output/signin-resolution'
            evidence.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                (evidence / 'NATIVE-BUILD.json').write_bytes(archive.read('native-provenance/NATIVE-BUILD.json'))
    print('PASS packed Sign-In matches its native build')


if __name__ == '__main__':
    main()
