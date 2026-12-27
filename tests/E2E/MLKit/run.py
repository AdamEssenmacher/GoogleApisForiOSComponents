#!/usr/bin/env python3
"""Build apps against packed ML Kit packages and scan a barcode in the iOS Simulator.

  python3 tests/E2E/MLKit/run.py --package-dir output

ML Kit comes from --package-dir and everything else from nuget.org. The variants cover an app that uses
nothing but ML Kit, through a class library, and apps that also use Firebase Auth and Google Sign-In from
the Firebase 12 or Firebase 13 generation. A NuGet version-conflict warning fails the build. Each variant
is also linked for a device. No API key or Firebase project is needed.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
PROBE = Path(__file__).resolve().parent / 'Probe'
IDS = ('AdamE.MLKit.iOS.Core', 'AdamE.MLKit.iOS.BarcodeScanning')
BUNDLE = 'com.googleapisforioscomponents.tests.mlkit'
VARIANTS = {
    'alone': {'library': True, 'packages': {}},
    'firebase12': {'packages': {'AdamE.Firebase.iOS.Auth': '12.19.3.2', 'AdamE.Google.iOS.SignIn': '10.1.0.2'}},
    'firebase13': {'packages': {'AdamE.Firebase.iOS.Auth': '13.3.0', 'AdamE.Google.iOS.SignIn': '10.1.0.3'}},
}
# ML Kit's SDK has no arm64 simulator slice.
SIMULATOR, DEVICE = 'iossimulator-x64', 'ios-arm64'


running, cancelled = set(), False


def stop(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def cancel(*_):
    """Stop every build at once, so that leaving the thread pool does not wait for them and the cleanup runs."""
    global cancelled
    cancelled = True
    # A CI runner sends SIGINT and, seconds later, SIGTERM. The second must not interrupt the cleanup.
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, signal.SIG_IGN)
    for process in list(running):
        stop(process)
    sys.exit(1)


def run(*args, timeout=None, **kwargs):
    # A session of its own, so that stopping it also stops the compilers and linkers it started.
    process = subprocess.Popen(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True, **kwargs)
    running.add(process)
    try:
        if cancelled:  # It may have started after cancel() went through the others.
            stop(process)
        output, _ = process.communicate(timeout=timeout)
        if cancelled:
            raise SystemExit(1)
        return subprocess.CompletedProcess(args, process.returncode, output)
    finally:
        if process.poll() is None:
            stop(process)
            process.wait()
        running.discard(process)


def simctl(*args):
    return subprocess.check_output(['xcrun', 'simctl', *args], text=True)


def candidates(folder):
    """The one packed version of each ML Kit package."""
    found = {}
    for package in IDS:
        paths = [p for p in folder.glob(package + '.*.nupkg') if re.fullmatch(r'[\d.]+', p.name[len(package) + 1:-6])]
        if len(paths) != 1:
            raise SystemExit(f'Expected exactly one {package} package in {folder}, found {len(paths)}')
        found[package] = (paths[0], paths[0].name[len(package) + 1:-6])
    return found


def scaffold(work, name, version):
    variant, folder = VARIANTS[name], work / name
    app, library = folder / 'App', folder / 'Library'
    shutil.copytree(PROBE, app)
    references = {IDS[1]: version, **variant['packages']}
    common = ('<TargetFramework>net10.0-ios</TargetFramework><Nullable>enable</Nullable><ImplicitUsings>true</ImplicitUsings>'
              '<SupportedOSPlatformVersion>16.0</SupportedOSPlatformVersion><IsPackable>false</IsPackable>'
              # An app must be able to restore these packages together without a version conflict.
              '<WarningsAsErrors>$(WarningsAsErrors);NU1605;NU1608</WarningsAsErrors>')

    def project(path, kind, items, extra=''):
        path.write_text(f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>{kind}</OutputType>{common}{extra}'
                        f'</PropertyGroup><ItemGroup>{items}</ItemGroup></Project>\n')
    packages = ''.join(f'<PackageReference Include="{i}" Version="[{v}]" />' for i, v in references.items())
    if variant.get('library'):
        library.mkdir()
        (app / 'Scanner.cs').rename(library / 'Scanner.cs')
        project(library / 'ProbeLibrary.csproj', 'Library', packages)
        packages = '<ProjectReference Include="../Library/ProbeLibrary.csproj" />'
    symbols = '<DefineConstants>$(DefineConstants);FIREBASE</DefineConstants>' if variant['packages'] else ''
    # Link everything, so that unused SDK code cannot hide a missing dependency.
    project(app / 'Probe.csproj', 'Exe', packages, symbols + '<MtouchLink>None</MtouchLink>')
    return app


def build(app, runtime, environment):
    log = app.parent / f'{runtime}.log'
    # Only the native link matters for the device, so skip signing and compiling every assembly ahead of time.
    options = ['-p:EnableCodeSigning=false', '-p:UseInterpreter=true'] if runtime == DEVICE else []
    result = run('dotnet', 'build', 'Probe.csproj', '-c', 'Debug', '-r', runtime, '-p:UseSharedCompilation=false', *options,
                 cwd=app, env=environment)
    log.write_text(result.stdout)
    errors = sorted({line.split(' [')[0].strip() for line in result.stdout.splitlines() if re.search(r'\berror\b.*:', line)})
    return result.returncode == 0, '; '.join(errors[:4]) or ('' if result.returncode == 0 else 'see ' + str(log))


def intel_runtime():
    """The newest installed iOS runtime that can still run Intel apps; iOS 27 runtimes cannot."""
    runtimes = [r for r in json.loads(simctl('list', 'runtimes', '-j'))['runtimes']
                if r['isAvailable'] and r.get('platform', 'iOS') == 'iOS' and 'x86_64' in r.get('supportedArchitectures', ())]
    if not runtimes:
        raise SystemExit("No installed iOS Simulator runtime runs x86_64 apps, which is all ML Kit's SDK supports. "
                         'Install iOS 18.6: xcodebuild -downloadPlatform iOS -buildVersion 18.6')
    runtime = max(runtimes, key=lambda r: tuple(map(int, r['version'].split('.'))))
    return runtime, next(d for d in reversed(runtime['supportedDeviceTypes']) if d['productFamily'] == 'iPhone')


def scan(app, device):
    bundle = next((app / 'bin').glob(f'**/{SIMULATOR}/*.app'))
    simctl('install', device, str(bundle))
    try:
        # The app exits by itself; the generous limit is for a hang, on a Mac that may be busy with other work.
        output = run('xcrun', 'simctl', 'launch', '--console-pty', '--terminate-running-process', device, BUNDLE, timeout=300).stdout
    except subprocess.TimeoutExpired as error:
        output = (error.stdout or b'').decode(errors='replace') + '\nTimed out'
    (app.parent / 'simulator.log').write_text(output)
    result = re.search(r'E2E_RESULT:(\{.*\})', output)
    if not result:
        return False, 'no result: ' + output[-400:]
    result = json.loads(result[1])
    # Two copies of a shared library would show up here, whatever the scan returned.
    duplicates = sorted(set(re.findall(r'Class (\w+) is implemented in both [^\n]*' + re.escape(bundle.name), output)))
    if duplicates:
        return False, 'classes loaded twice: ' + ', '.join(duplicates[:5])
    return result['Success'], ' '.join(filter(None, (result['Firebase'] and 'Firebase ' + result['Firebase'], result['Message'])))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--package-dir', type=Path, default=ROOT / 'output')
    parser.add_argument('--output', type=Path, help='where to write the result as JSON')
    parser.add_argument('--logs', type=Path, help='where to copy the build and simulator logs')
    parser.add_argument('--variants', default=','.join(VARIANTS))
    args = parser.parse_args()
    names = args.variants.split(',')
    packages = candidates(args.package_dir.resolve())
    runtime, device_type = intel_runtime()
    cases = []

    def record(name, success, message):
        cases.append({'Name': name, 'Success': bool(success), 'Message': message})
        print(('PASS ' if success else 'FAIL ') + name + (': ' + message if message else ''), flush=True)

    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, cancel)
    # NuGet drops project references below a symlinked folder, which /var is.
    work = Path(tempfile.mkdtemp(prefix='mlkit-e2e-')).resolve()
    device = None
    try:
        feed = work / 'feed'
        feed.mkdir()
        for path, _ in packages.values():
            shutil.copy2(path, feed)
        shutil.copy2(ROOT / 'global.json', work)
        (work / 'NuGet.config').write_text(
            '<configuration><packageSources><clear /><add key="local" value="feed" />'
            '<add key="nuget.org" value="https://api.nuget.org/v3/index.json" /></packageSources><packageSourceMapping>'
            '<packageSource key="local"><package pattern="AdamE.MLKit.*" /></packageSource>'
            '<packageSource key="nuget.org"><package pattern="*" /></packageSource></packageSourceMapping></configuration>\n')
        environment = {**os.environ, 'NUGET_PACKAGES': str(work / 'packages'), 'XamarinBuildDownloadDir': str(work / 'xbd') + '/',
                       'DOTNET_CLI_USE_MSBUILD_SERVER': '0', 'MSBUILDDISABLENODEREUSE': '1'}
        apps = {name: scaffold(work, name, packages[IDS[1]][1]) for name in names}

        def build_variant(name):
            # One after the other: both write the project's restore result.
            return name, build(apps[name], DEVICE, environment), build(apps[name], SIMULATOR, environment)

        # The first variant downloads the SDK and packages the others then share.
        built = [build_variant(names[0])]
        with ThreadPoolExecutor(2) as pool:
            built += pool.map(build_variant, names[1:])
        for package, (path, version) in packages.items():
            restored = work / 'packages' / package.lower() / version / f'{package.lower()}.{version}.nupkg'
            record(f'{package}-is-the-candidate', restored.is_file() and restored.read_bytes() == path.read_bytes(), version)
        device = simctl('create', f'mlkit-e2e-{os.getpid()}', device_type['identifier'], runtime['identifier']).strip()
        simctl('boot', device)
        simctl('bootstatus', device)
        for name, linked, simulator in built:
            record(f'{name}-device-build', *linked)
            record(f'{name}-simulator-build', *simulator)
            if simulator[0]:
                record(f'{name}-scan', *scan(apps[name], device))
    finally:
        if args.logs:
            for log in work.glob('*/*.log'):
                args.logs.mkdir(parents=True, exist_ok=True)
                shutil.copy2(log, args.logs / f'{log.parent.name}-{log.name}')
        if device:
            subprocess.run(['xcrun', 'simctl', 'delete', device], check=False)
        shutil.rmtree(work, ignore_errors=True)
    success = all(c['Success'] for c in cases)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({'Success': success, 'FatalError': None, 'Target': 'MLKit',
                                           'PackageVersion': packages[IDS[1]][1], 'Runtime': runtime['name'],
                                           'Cases': cases}, indent=2) + '\n')
    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
