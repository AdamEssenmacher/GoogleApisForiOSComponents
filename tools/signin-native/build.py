#!/usr/bin/env python3
"""Build Google Sign-In's own frameworks statically from pinned sources, and pack its binding.

Firebase 13 links its libraries statically, so Sign-In has to use the same static copies of
AppCheckCore, GTMSessionFetcher, GoogleUtilities and FBLPromises. SwiftPM compiles those here
only to build against; they are left out of the output, because the packages that own them ship
them. Everything runs on the producer's Mac. Consumers get ordinary packed frameworks.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / 'tools/signin-native'
PROJECT = ROOT / 'source/Google/SignIn/SignIn.csproj'
DESTINATION = ROOT / 'externals/signin-native'
WORK = ROOT / 'externals/signin-native-build'
CHECKOUTS = WORK / 'sources'
OUTPUT = ROOT / 'output'
CLOSURE = OUTPUT / 'signin-packages'
# Framework: the package identity that holds its sources.
TARGETS = {'GoogleSignIn': 'googlesignin-ios', 'AppAuth': 'appauth-ios',
           'AppAuthCore': 'appauth-ios', 'GTMAppAuth': 'gtmappauth'}
# Support package: the SwiftPM identity of the library it ships, whose headers Sign-In compiles against.
SHARED = {'AdamE.Google.iOS.AppCheckCore': 'app-check', 'AdamE.Google.iOS.GTMSessionFetcher': 'gtm-session-fetcher',
          'AdamE.Google.iOS.GoogleUtilities': 'googleutilities', 'AdamE.Google.iOS.PromisesObjC': 'promises'}
PLATFORMS = {'ios': ('generic/platform=iOS', 'Release-iphoneos', ['arm64']),
             'simulator': ('generic/platform=iOS Simulator', 'Release-iphonesimulator', ['arm64', 'x86_64']),
             'maccatalyst': ('generic/platform=macOS,variant=Mac Catalyst', 'Release-maccatalyst', ['arm64', 'x86_64'])}
# The names are compiled into the static libraries, which look for these folders in the app bundle.
BUNDLES = ['GoogleSignIn_GoogleSignIn.bundle', 'AppAuth_AppAuth.bundle',
           'AppAuth_AppAuthCore.bundle', 'GTMAppAuth_GTMAppAuth.bundle']
MARKER = 'NATIVE-BUILD.json'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def number(version):
    parts = tuple(map(int, version.split('.')))
    return parts + (0,) * (4 - len(parts))


def snapshot(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob('*'))
            if p.is_file() and p.name != MARKER}


def run(args, **kwargs):
    subprocess.run([str(a) for a in args], check=True, **kwargs)


def source_pins():
    """The reviewed source revision of every library in the build, by SwiftPM identity."""
    pins = {p['identity']: p for p in json.loads((PACKAGE / 'Package.resolved').read_text())['pins']}
    for name, pin in pins.items():
        require(re.fullmatch(r'https://github\.com/(google|openid)/[\w.-]+\.git', pin['location'])
                and re.fullmatch(r'[0-9a-f]{40}', pin['state']['revision']) and pin['state'].get('version'),
                'Unpinned or unofficial Sign-In source: ' + name)
    declared = dict(re.findall(r'url: "([^"]+)", exact: "([^"]+)"', (PACKAGE / 'Package.swift').read_text()))
    locked = {p['location']: p['state']['version'] for p in pins.values()}
    require(declared and all(locked.get(url) == value for url, value in declared.items()),
            'Package.swift and Package.resolved pin different sources')
    return pins


def validate_contract():
    """Check the sources against the binding project and the packages that ship the shared libraries."""
    pins = source_pins()
    project = ET.parse(PROJECT)
    version = project.findtext('.//PackageVersion')
    require(version.split('.')[:3] == pins['googlesignin-ios']['state']['version'].split('.'),
            'The binding version and the pinned Sign-In sources differ')
    support = {p['package']: p['version'] for p in
               json.loads((ROOT / 'source/Firebase/native-assets.json').read_text())['packages']}
    references = {r.get('Include'): r.get('Version') for r in project.iter('PackageReference')}
    require(set(references) == set(SHARED), 'Sign-In must depend on exactly the packages that ship its shared libraries')
    for package, identity in SHARED.items():
        built = pins[identity]['state']['version']
        # A range, so a later Firebase 13 release can bring newer support packages. It starts at the
        # native version Sign-In is compiled against and stops before the next, incompatible, major.
        bounds = re.fullmatch(r'\[(\d+\.\d+\.\d+(?:\.\d+)?),(\d+)\.0\.0\)', references[package])
        major = int(built.split('.')[0])
        require(bounds and bounds[1].split('.')[:3] == built.split('.') and int(bounds[2]) == major + 1,
                f'{package} must be a range from a {built} package up to {major + 1}.0.0, not {references[package]}')
        require(number(bounds[1]) <= number(support[package]) < (major + 1,),
                f'{package} {support[package]} is outside {references[package]}')
    frameworks = {Path(r.get('Include').replace('\\', '/')).name for r in project.iter('NativeReference')}
    require(frameworks == {n + '.xcframework' for n in TARGETS}, 'SignIn.csproj references other frameworks than this script builds')
    targets = (PROJECT.parent / 'SignIn.targets').read_text()
    require(all(b in targets for b in BUNDLES), 'SignIn.targets does not add every resource bundle')
    return pins


def target_objects(derived, name, architecture):
    """The compiled objects of one SwiftPM target, which Xcode writes to its own folder."""
    folders = [d for suffix in ('.build', '-t.build')
               for d in (derived / 'Build/Intermediates.noindex').glob(f'**/{name}{suffix}/Objects-normal/{architecture}')]
    objects = sorted(folders[0].glob('*.o')) if len(folders) == 1 else []
    require(objects, f'Expected one folder of {architecture} objects for {name} under {derived}')
    return objects


def framework_headers(derived, name):
    if name == 'GoogleSignIn':
        return sorted((CHECKOUTS / 'checkouts/GoogleSignIn-iOS/GoogleSignIn/Sources/Public/GoogleSignIn').glob('*.h'))
    if name in ('AppAuth', 'AppAuthCore'):
        return sorted((CHECKOUTS / 'checkouts/AppAuth-iOS/Sources' / name).rglob('*.h'))
    return sorted((derived / 'Build/Intermediates.noindex').glob('**/GTMAppAuth*.build/**/GTMAppAuth-Swift.h'))[:1]


def checkout(pin):
    return CHECKOUTS / 'checkouts' / pin['location'].rsplit('/', 1)[-1].removesuffix('.git')


def build_platform(platform, out, pins):
    destination, products, architectures = PLATFORMS[platform]
    derived = WORK / platform
    log = WORK / (platform + '.log')
    print('Building Sign-In for ' + platform, flush=True)
    with log.open('w') as stream:
        result = subprocess.run(
            ['xcodebuild', '-scheme', 'AdamESignInNative', '-destination', destination, '-configuration', 'Release',
             '-derivedDataPath', str(derived), '-clonedSourcePackagesDirPath', str(CHECKOUTS),
             '-onlyUsePackageVersionsFromResolvedFile', 'CODE_SIGNING_ALLOWED=NO', 'ONLY_ACTIVE_ARCH=NO',
             'ARCHS=' + ' '.join(architectures), 'GCC_GENERATE_DEBUGGING_SYMBOLS=NO',
             'SWIFT_SERIALIZE_DEBUGGING_OPTIONS=NO', 'build'], cwd=PACKAGE, stdout=stream, stderr=subprocess.STDOUT)
    require(result.returncode == 0, f'xcodebuild failed for {platform}; end of {log}:\n' + log.read_text()[-6000:])
    for name, pin in pins.items():
        source = checkout(pin)
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip()
        changes = subprocess.check_output(['git', 'status', '--porcelain'], cwd=source, text=True)
        require(revision == pin['state']['revision'] and not changes, 'Source checkout differs from its pin: ' + name)
    for name, identity in TARGETS.items():
        framework = out / 'slices' / platform / (name + '.framework')
        (framework / 'Headers').mkdir(parents=True)
        archives = []
        for architecture in architectures:
            archive = out / 'slices' / platform / f'{name}-{architecture}.a'
            run(['xcrun', 'libtool', '-static', '-o', archive, *target_objects(derived, name, architecture)],
                env=dict(os.environ, ZERO_AR_DATE='1'))
            archives.append(archive)
        run(['xcrun', 'lipo', '-create', *archives, '-output', framework / name])
        headers = framework_headers(derived, name)
        require(headers, 'Missing headers: ' + name)
        for header in headers:
            shutil.copy2(header, framework / 'Headers' / header.name)
        if name == 'GoogleSignIn':
            # The binding audit imports this framework by module name.
            (framework / 'Modules').mkdir()
            (framework / 'Modules/module.modulemap').write_text(
                'framework module GoogleSignIn {\n  umbrella header "GoogleSignIn.h"\n  export *\n  module * { export * }\n}\n')
        version = pins[identity]['state']['version']
        (framework / 'Info.plist').write_bytes(plistlib.dumps({
            'CFBundleIdentifier': 'org.adame.native.' + name, 'CFBundleName': name, 'CFBundleExecutable': name,
            'CFBundlePackageType': 'FMWK', 'CFBundleShortVersionString': version, 'CFBundleVersion': version,
            'MinimumOSVersion': '15.0'}))
    for bundle in BUNDLES:
        source = derived / 'Build/Products' / products / bundle
        require(source.is_dir(), 'Missing resource bundle: ' + str(source))
        shutil.copytree(source, out / 'resources' / platform / bundle, symlinks=True)


def build_native():
    pins = validate_contract()
    inputs = {p.relative_to(PACKAGE).as_posix(): sha(p) for p in sorted(PACKAGE.rglob('*'))
              if p.is_file() and p.suffix in ('.py', '.swift', '.resolved', '.c', '.h') and '.build' not in p.parts}
    inputs['xcode'] = subprocess.check_output(['xcodebuild', '-version'], text=True).strip()
    marker = DESTINATION / MARKER
    if marker.exists():
        previous = json.loads(marker.read_text())
        if previous['inputs'] == inputs and previous['files'] == snapshot(DESTINATION):
            print('Reusing the verified Sign-In native build')
            return
    WORK.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.signin-native-', dir=ROOT / 'externals') as temp:
        out = Path(temp) / 'signin-native'
        out.mkdir()
        for platform in PLATFORMS:
            # Objects left by an earlier build must not be archived with this one's.
            shutil.rmtree(WORK / platform, ignore_errors=True)
            build_platform(platform, out, pins)
        for name in TARGETS:
            run(['xcodebuild', '-create-xcframework',
                 *[a for p in PLATFORMS for a in ('-framework', out / 'slices' / p / (name + '.framework'))],
                 '-output', out / (name + '.xcframework')], stdout=subprocess.DEVNULL)
        shutil.rmtree(out / 'slices')
        (out / 'native-notices').mkdir()
        for identity in sorted(set(TARGETS.values())):
            source = checkout(pins[identity])
            notices = [p for p in source.iterdir() if p.is_file() and p.name.upper().startswith(('LICENSE', 'NOTICE', 'COPYING'))]
            require(notices, 'Missing upstream licence: ' + identity)
            for notice in notices:
                shutil.copy2(notice, out / 'native-notices' / (source.name + '-' + notice.name))
        (out / MARKER).write_text(json.dumps({'inputs': inputs, 'sources': list(pins.values()),
                                             'frameworks': sorted(TARGETS), 'files': snapshot(out)}, indent=2) + '\n')
        shutil.rmtree(DESTINATION, ignore_errors=True)
        out.rename(DESTINATION)
    print('Built the Sign-In native frameworks in ' + DESTINATION.relative_to(ROOT).as_posix())


def nuget_config(feed):
    nuget = '<add key="nuget" value="https://api.nuget.org/v3/index.json"/>'
    if not feed:
        # One source only: NuGet merges two with the same address, and with them their mappings.
        return f'<configuration><packageSources><clear/>{nuget}</packageSources></configuration>'
    return f'''<configuration>
  <packageSources><clear/><add key="shared" value={quoteattr(str(feed.resolve()))}/>{nuget}</packageSources>
  <packageSourceMapping>
    <packageSource key="shared"><package pattern="AdamE.*"/></packageSource>
    <packageSource key="nuget"><package pattern="*"/></packageSource>
  </packageSourceMapping>
</configuration>
'''


def pack(feed):
    """Pack the binding into output/, and into output/signin-packages with the support packages it was compiled with.

    They come from feed when given, so a Firebase release that is not published yet can be used,
    and from nuget.org otherwise.
    """
    commit = os.environ.get('BUILD_COMMIT') or subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    # The machine's package folder may hold another build of the same version, which would win over the feed.
    packages = WORK / 'nuget'
    shutil.rmtree(packages, ignore_errors=True)
    config = WORK / 'NuGet.config'
    config.write_text(nuget_config(feed))
    # Emptied first: a release takes exactly this folder. The support packages stay out of output/,
    # where products built from the locked baseline put their own, older ones.
    shutil.rmtree(CLOSURE, ignore_errors=True)
    CLOSURE.mkdir(parents=True)
    info = WORK / 'AssemblyInfo.cs'
    info.write_text((ROOT / 'source/AssemblyInfo.cs').read_text()
                    .replace('{BUILD_COMMIT}', commit)
                    .replace('{BUILD_NUMBER}', os.environ.get('BUILD_NUMBER', 'LOCAL'))
                    .replace('{BUILD_TIMESTAMP}', datetime.now(timezone.utc).isoformat()))
    run(['dotnet', 'pack', PROJECT, '-c', 'Release', '-o', CLOSURE, '-p:RestoreConfigFile=' + str(config),
         '-p:RestorePackagesPath=' + str(packages), '-p:RestoreForce=true', '-p:RepositoryCommit=' + commit,
         '-p:SignInBuildInfoPath=' + str(info), '-p:UseSharedCompilation=false'], cwd=ROOT)
    for package in SHARED:
        restored = list((packages / package.lower()).glob('*/*.nupkg'))
        require(len(restored) == 1, 'Expected one restored version of ' + package)
        shutil.copy2(restored[0], CLOSURE / (package + '.' + restored[0].parent.name + '.nupkg'))
    for package in CLOSURE.glob('AdamE.Google.iOS.SignIn.*.nupkg'):
        shutil.copy2(package, OUTPUT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['validate', 'externals', 'nuget'])
    parser.add_argument('--feed', type=Path, help='Folder of Firebase 13 packages to restore from instead of nuget.org')
    args = parser.parse_args()
    if args.command == 'validate':
        validate_contract()
        print('PASS Sign-In native sources, binding project and support packages agree')
        return
    build_native()
    if args.command == 'nuget':
        pack(args.feed)


if __name__ == '__main__':
    main()
