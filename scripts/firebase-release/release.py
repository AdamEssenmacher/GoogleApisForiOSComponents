#!/usr/bin/env python3
"""Firebase release planning, artifact validation, and resumable publication.

Only `publish` writes to registries/GitHub. Other commands write local artifacts.
"""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import time
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
CONFIG = 'eng/firebase-release.json'
BASELINE = 'eng/firebase-release-baseline.json'
CHANNEL = 'firebase'
LABEL = 'Firebase'
TAG_PREFIX = 'firebase-v'
SIGNIN_IDS = {'AdamE.Google.iOS.' + name for name in
              ('SignIn', 'AppCheckCore', 'GTMSessionFetcher', 'PromisesObjC', 'GoogleUtilities')}
SIGNIN_ROOT_ID = 'AdamE.Google.iOS.SignIn'
# The four support packages are also in the Firebase dependency closure, so Firebase releases
# publish them. See reused_support_package.
SIGNIN_SHARED_IDS = SIGNIN_IDS - {SIGNIN_ROOT_ID}
SIGNIN_VERSIONS = ('9.1.0', '9.2.0', '10.0.0', '10.1.0')
SIGNIN_DOTNET_VERSIONS = ('net10.0', 'net11.0')
SIGNIN_CHECKS = {check for net in (v.removesuffix('.0') for v in SIGNIN_DOTNET_VERSIONS) for shape in ('direct', 'transitive') for check in (
    f'restore-{net}-ios-{shape}', f'restore-{net}-maccatalyst-{shape}',
    f'{net}-ios-{shape}-iossimulator-arm64', f'{net}-ios-{shape}-ios-arm64', f'{net}-maccatalyst-{shape}-maccatalyst-arm64')}
SIGNIN_CHECKS |= {f"{v.removesuffix('.0')}-ios-direct-iossimulator-arm64-rebuild" for v in SIGNIN_DOTNET_VERSIONS}
# Channels that publish bindings whose native SDKs the consumer's build downloads. Google's Maps,
# Places and ML Kit SDKs are proprietary, so these packages carry a download hook and no SDK binaries.
# 'packages' lists a channel's packages in dependency order. The root is the last: it changes whenever
# one it depends on does, so its version can name every release.
DOWNLOAD_CHANNELS = {
    'maps': {'label': 'Google Maps', 'tagPrefix': 'google-maps-v', 'root': 'AdamE.Google.iOS.Maps', 'target': 'Maps',
             'packages': ('AdamE.Google.iOS.Maps',),
             # Each .NET version the package targets has simulator evidence of its own.
             'dotnet': ('net10.0', 'net11.0')},
    'places': {'label': 'Google Places', 'tagPrefix': 'google-places-v', 'root': 'AdamE.Google.iOS.Places', 'target': 'Places',
               'packages': ('AdamE.Google.iOS.Places',),
               'dotnet': ('net10.0', 'net11.0')},
    'mlkit': {'label': 'ML Kit Barcode Scanning', 'tagPrefix': 'mlkit-barcode-scanning-v',
              'root': 'AdamE.MLKit.iOS.BarcodeScanning', 'target': 'MLKit',
              'packages': ('AdamE.MLKit.iOS.Core', 'AdamE.MLKit.iOS.BarcodeScanning'),
              # tests/E2E/MLKit/run.py can run fewer variants; a release needs them all.
              'cases': {f'AdamE.MLKit.iOS.{name}-is-the-candidate' for name in ('Core', 'BarcodeScanning')}
                       | {f'{variant}-{check}' for variant in ('alone', 'firebase12', 'firebase13')
                          for check in ('device-build', 'simulator-build', 'scan')}},
}
DOWNLOAD_PACKAGE_IDS = {p for c in DOWNLOAD_CHANNELS.values() for p in c['packages']}
# What a download-only package holds or depends on beyond its binding and its hook. ML Kit's SDK links
# against these shared packages, which Firebase releases publish, and against GoogleToolboxForMac,
# which is open source and built from its pod.
DOWNLOAD_EXTRAS = {
    'AdamE.MLKit.iOS.Core': {
        'framework': 'GoogleToolboxForMac.xcframework',
        'dependencies': {'AdamE.Google.iOS.' + name for name in
                         ('GTMSessionFetcher', 'GoogleDataTransport', 'GoogleUtilities', 'Nanopb', 'PromisesObjC')}},
    'AdamE.MLKit.iOS.BarcodeScanning': {'dependencies': {'AdamE.MLKit.iOS.Core'}},
}
DOWNLOAD_VALIDATIONS = ['unit-tests', 'package-structure', 'consumers', 'simulator']
# Validations proven by a workflow step's outcome. The others are proven by a result file.
STEP_OUTCOMES = {'unit-tests': 'UNIT_TEST_OUTCOME', 'package-structure': 'PACKAGE_INSPECTION_OUTCOME'}
DOWNLOAD_STEP_OUTCOMES = {**STEP_OUTCOMES, 'consumers': 'CONSUMER_SHAPES_OUTCOME'}
REPO = os.environ.get('GITHUB_REPOSITORY', 'AdamEssenmacher/GoogleApisForiOSComponents')
WORKFLOW = 'firebase-release.yml'
FIREBASE_VALIDATIONS = ['unit-tests', 'package-structure', 'smoke', 'surface', 'nullability',
                        'firestore-pipeline', 'firestore-aggregate', 'firestore-filters', 'macos-smoke',
                        'macos-surface', 'net11-surface', 'macos-net11-surface']
# Lanes that must show binding surface coverage evidence, not just passing cases.
SURFACE_VALIDATIONS = {'surface', 'macos-surface', 'net11-surface', 'macos-net11-surface'}
VALIDATIONS = list(FIREBASE_VALIDATIONS)


def configure_channel(channel):
    global CHANNEL, LABEL, TAG_PREFIX, CONFIG, BASELINE, VALIDATIONS
    CHANNEL = channel
    CONFIG = f'eng/{channel}-release.json'
    BASELINE = f'eng/{channel}-release-baseline.json'
    if channel in DOWNLOAD_CHANNELS:
        LABEL, TAG_PREFIX = DOWNLOAD_CHANNELS[channel]['label'], DOWNLOAD_CHANNELS[channel]['tagPrefix']
        VALIDATIONS = list(DOWNLOAD_VALIDATIONS)
        return
    LABEL = 'Google Sign-In' if channel == 'signin' else 'Firebase'
    TAG_PREFIX = 'google-signin-v' if channel == 'signin' else 'firebase-v'
    VALIDATIONS = (['unit-tests', 'package-structure', 'consumers', 'combined'] if channel == 'signin' else
                   list(FIREBASE_VALIDATIONS))


def root_package_id():
    """The package whose version is the channel's release version; Firebase has no single one."""
    if CHANNEL in DOWNLOAD_CHANNELS:
        return DOWNLOAD_CHANNELS[CHANNEL]['root']
    return SIGNIN_ROOT_ID if CHANNEL == 'signin' else None


def validate_scope(packages):
    if CHANNEL == 'signin':
        require({p['id'] for p in packages} == SIGNIN_IDS and len(packages) == len(SIGNIN_IDS),
                'Sign-In metadata must contain exactly its five owned packages')
        require(all(not p.get('firebase', False) for p in packages), 'Firebase cannot enter the Sign-In publication channel')
    if CHANNEL in DOWNLOAD_CHANNELS:
        expected = list(DOWNLOAD_CHANNELS[CHANNEL]['packages'])
        require([p['id'] for p in packages] == expected,
                f'{LABEL} metadata must contain exactly its own packages, in dependency order: ' + ', '.join(expected))


def root_package(packages):
    return next(p for p in packages if p['id'] == root_package_id())


def reused_support_package(package_id):
    """True for a Sign-In support package that a Firebase release publishes instead.

    These four are also in the Firebase dependency closure. Sign-In plans against its own previous
    release, so one of them counts as changed here whenever Firebase released it in between, even
    though that Firebase release built and published it under its own commit.
    """
    return CHANNEL == 'signin' and package_id in SIGNIN_SHARED_IDS


def published_commit_requirement(manifest, package_id):
    """The commit an already-published changed package must carry, or None when it is reused.

    docs/SIGNIN_RELEASES.md reuses an existing matching package from the feeds, so a shared support
    package already published at the planned version is not this release's to publish. The Sign-In
    root, a package missing from the feeds, and the whole Firebase channel stay subject to the
    commit requirement, and every other inspection applies either way.
    """
    if package_id not in manifest['changed'] or reused_support_package(package_id):
        return None
    return manifest['sourceCommit']


def validate_manifest_channel(manifest):
    require(manifest.get('channel', 'firebase') == CHANNEL, 'Wrong release channel')
    validate_scope(manifest.get('packages', []))


def require_signin_predecessor(release_version, latest):
    native = '.'.join(map(str, version(release_version)[:3]))
    require(native in SIGNIN_VERSIONS, 'Unexpected Sign-In release version')
    if latest and version(latest['releaseVersion']) == version(release_version):
        return  # The caller separately verifies the source commit for completed retries.
    previous = None if latest is None else '.'.join(map(str, version(latest['releaseVersion'])[:3]))
    index = SIGNIN_VERSIONS.index(native)
    expected = SIGNIN_VERSIONS[index - 1] if index else None
    require(previous == expected or (previous == native and version(release_version) > version(latest['releaseVersion'])),
            f'Missing preceding Sign-In release: expected {expected or "bootstrap"}, found {previous}')


def signin_checks(architecture):
    require(architecture in ('arm64', 'x86_64'), 'Unsupported consumer host architecture')
    return {c.replace('iossimulator-arm64', 'iossimulator-' + architecture)
            .replace('maccatalyst-arm64', 'maccatalyst-' + architecture) for c in SIGNIN_CHECKS}


def signin_runtimes(checks):
    """What the simulator probe reported on each .NET version, which must be every version the package targets."""
    reports = [m for m in (re.fullmatch(r'(PASS classes=.*) dotnet=(\d+\.\d+)\.\d+', c) for c in checks) if m]
    require(sorted('net' + m[2] for m in reports) == sorted(SIGNIN_DOTNET_VERSIONS), 'Incomplete Sign-In platform/runtime matrix')
    return [m[1] for m in reports]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def version(value):
    require(bool(re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?', value)),
            f'Expected a stable three/four-part version: {value}')
    return tuple(map(int, value.split('.'))) + (0,) * (4 - len(value.split('.')))


def normalized(value):
    parts = version(value)
    return '.'.join(map(str, parts[:3] if parts[3] == 0 else parts))


def native_build(config):
    settings = config['nativeBuild']
    # Native builds run on the self-hosted Mac labelled with its pinned Xcode (docs/SELF_HOSTED_MACOS_RUNNER.md).
    require(bool(re.fullmatch(r'xcode-\d+(?:\.\d+){1,2}', settings['runner'])), 'Expected a pinned self-hosted runner label')
    require(bool(re.fullmatch(r'\d+(?:\.\d+){1,2}', settings['xcode'])), 'Expected a pinned stable Xcode version')
    return settings


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if urllib.parse.urlsplit(req.full_url).netloc != urllib.parse.urlsplit(newurl).netloc:
            redirected.remove_header('Authorization')
        return redirected


def request(url, headers=None, missing=False):
    try:
        opener = urllib.request.build_opener(SafeRedirect())
        with opener.open(urllib.request.Request(url, headers=headers or {}), timeout=90) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if missing and error.code == 404:
            return None
        raise RuntimeError(f'HTTP {error.code} reading {urllib.parse.urlsplit(url).netloc}') from None


def github(path):
    headers = {'Accept': 'application/vnd.github+json'}
    if os.environ.get('GH_TOKEN'):
        headers['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    return json.loads(request('https://api.github.com/repos/' + REPO + '/' + path, headers))


def previous_release():
    releases = []
    page = 1
    while True:
        batch = github(f'releases?per_page=100&page={page}')
        releases.extend(r for r in batch if r['tag_name'].startswith(TAG_PREFIX) and not r['draft'])
        if len(batch) < 100:
            break
        page += 1
    if not releases:
        return None
    latest = max(releases, key=lambda r: version(r['tag_name'].removeprefix(TAG_PREFIX)))
    asset = next((a for a in latest['assets'] if a['name'] == 'manifest.json'), None)
    require(asset is not None, f'Previous {LABEL} release has no manifest; refusing to guess a baseline')
    manifest = json.loads(request(asset['browser_download_url']))
    if CHANNEL != 'firebase':
        validate_manifest_channel(manifest)
    return manifest


def build_fingerprint(metadata, input_root=None):
    input_root = input_root or ROOT
    with tempfile.TemporaryDirectory() as temp:
        selected = Path(temp) / 'selected.json'
        output = Path(temp) / 'normalized.json'
        write(selected, [p['key'] for p in metadata])
        # The result is a file; stream build output so compiler/restore errors reach CI logs.
        subprocess.run(['dotnet', 'run', '--project', str(ROOT / 'scripts/FirebaseReleaseFingerprint'),
                        '--verbosity', 'minimal', '--', str(input_root), str(selected), str(output)],
                       cwd=ROOT, check=True,
                       # This net10.0 console tool does not consume Apple workloads. Keep the
                       # repository SDK pin, but do not require its Apple workload set on Linux.
                       env={**os.environ, 'MSBuildEnableWorkloadResolver': 'false'})
        return digest(output.read_bytes())


def packed_package(package, root=None):
    """A package's record in the native ownership manifest, when its frameworks are packed from it.

    Returns the record and the generator module that reads it. Sign-In's own package has no such
    record: its project declares its native references.
    """
    root = root or ROOT
    manifest = root / 'source/Firebase/native-assets.json'
    if not manifest.exists():
        return None, None
    record = next((p for p in read(manifest)['packages'] if p['package'] == package['id']), None)
    if record is None:
        return None, None
    import importlib.util
    spec = importlib.util.spec_from_file_location('firebase_native_generator', root / 'tools/firebase13/generate.py')
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    return record, generator


def packed_publication_disabled(packages, root=None):
    """Whether any of these is a package the native ownership manifest packs while its publication is off.

    While that switch is off, a release version alone must not make these packages eligible.
    """
    path = (root or ROOT) / 'source/Firebase/native-assets.json'
    if not path.exists():
        return False
    manifest = json.loads(path.read_text())
    packed = {p['package']: p['version'] for p in manifest['packages']}
    return manifest.get('publicationEnabled') is not True and any(
        p['id'] in packed and version(p['version']) == version(packed[p['id']]) for p in packages)


def snapshot(metadata):
    return snapshot_at(metadata, ROOT, set(run('git', 'ls-files').splitlines()))


# What the packed producer runs: it stages from the archive and chooses the pack command. The checks
# it runs on a finished package are in package_inspection.py, which decides nothing about its contents.
PACKED_PRODUCER = ('tools/firebase13/native.py', 'tools/firebase13/generate.py')
# The sources and script Sign-In's own frameworks are built from.
SIGNIN_PRODUCER = 'tools/signin-native/'


def snapshot_at(metadata, input_root, tracked):
    """Fingerprint tracked inputs, not generated outputs or archive timestamps."""
    shared = ['Directory.Build.props', 'global.json', '.config/dotnet-tools.json', 'source/AssemblyInfo.cs']
    shared_data = {p: digest((input_root / p).read_bytes()) for p in shared}
    shared_data['cakeBuild'] = build_fingerprint(metadata, input_root)
    shared_data['nativeBuild'] = native_build(read(input_root / CONFIG))
    ownership = input_root / 'source/Firebase/native-assets.json'
    ownership = read(ownership) if ownership.exists() else None
    packed = {p['package']: p for p in ownership['packages']} if ownership else {}
    ids = {p['id']: p for p in metadata}
    require(len(ids) == len(metadata), 'Duplicate package IDs')
    records = []
    seen = set()
    for package in metadata:
        require(package['id'].startswith(('AdamE.Firebase.iOS.', 'AdamE.Google.iOS.', 'AdamE.MLKit.iOS.')), 'Unexpected package scope')
        require(set(package['dependencies']) <= seen, 'Metadata is not in dependency order')
        seen.add(package['id'])
        project = input_root / package['project']
        xml = ET.parse(project)
        require(xml.findtext('.//PackageId') == package['id'], 'Package ID differs from Cake export')
        require(version(xml.findtext('.//PackageVersion')) == version(package['version']),
                f"Project/Cake versions differ: {package['id']}")
        files = {p for p in tracked if p.startswith(project.parent.relative_to(input_root).as_posix() + '/')}

        def add_inputs(document, base, imported):
            for element in document.iter():
                if element.get('Pack', '').lower() == 'true' or element.tag in ('Compile', 'Import'):
                    include = element.get('Include') or element.get('Project')
                    if include and imported:
                        include = include.replace('$(MSBuildThisFileDirectory)', '')
                    if include and '$(' not in include and '*' not in include:
                        path = (base / include.replace('\\', '/')).resolve()
                        require(path.is_relative_to(input_root), f'Input outside repository: {include}')
                        name = path.relative_to(input_root).as_posix()
                        # A native build in the checkout leaves packed files behind; they are outputs.
                        if name in tracked and path.is_file():
                            files.add(name)
                            # An imported file can declare packed files of its own; they are inputs too.
                            if element.tag == 'Import' and not imported:
                                add_inputs(ET.parse(path), path.parent, True)
        add_inputs(xml, project.parent, False)
        references = {}
        for element in xml.findall('.//ProjectReference'):
            path = (project.parent / element.attrib['Include'].replace('\\', '/')).resolve()
            dependency_id = ET.parse(path).findtext('.//PackageId')
            require(dependency_id in ids, f'Out-of-scope project reference: {dependency_id}')
            references[dependency_id] = ids[dependency_id]['version']
        # Preserve the established fingerprint for packages without a native macOS target.
        fingerprint_metadata = dict(package)
        if fingerprint_metadata.get('macOSMinimumSupportedVersion') is None:
            fingerprint_metadata.pop('macOSMinimumSupportedVersion', None)
        inputs = {'metadata': fingerprint_metadata, 'shared': shared_data, 'projectReferences': references,
                  'files': {p: digest((input_root / p).read_bytes()) for p in sorted(files)}}
        record = packed.get(package['id'])
        if record and version(record['version']) == version(package['version']):
            # Only for a package packed from the archive, so every other fingerprint stays as it was.
            inputs['producer'] = {'source': ownership['source'], 'record': record,
                                  'files': {p: digest((input_root / p).read_bytes()) for p in PACKED_PRODUCER}}
        if package['id'] == SIGNIN_ROOT_ID:
            inputs['producer'] = {p: digest((input_root / p).read_bytes()) for p in sorted(tracked) if p.startswith(SIGNIN_PRODUCER)}
        records.append({**package, 'fingerprint': digest(json.dumps(inputs, sort_keys=True).encode())})
    return records


def check_versions(packages, baseline):
    old = {p['id']: p for p in baseline['packages']}
    changed = []
    for p in packages:
        before = old.get(p['id'])
        if before:
            require(version(p['version']) >= version(before['version']), f"Version downgrade: {p['id']}")
            if p['fingerprint'] != before['fingerprint']:
                require(version(p['version']) > version(before['version']),
                        f"Package inputs changed without a version bump: {p['id']}")
        if before is None or version(p['version']) > version(before['version']):
            changed.append(p['id'])
    return changed


def last_validated(head='HEAD', limit=50):
    """Newest main commit whose required validation check passed, or None.

    Pull requests skip native validation, so main diffs against this commit rather than the
    previous push: a failed native run stays in range until a later run passes.
    """
    gate = LABEL + ' validation'
    runs = github(f'actions/workflows/{WORKFLOW}/runs?branch=main&status=completed&per_page={limit}')['workflow_runs']
    for r in runs:
        if r['event'] not in ('push', 'workflow_dispatch'):
            continue
        jobs = github(f"actions/runs/{r['id']}/jobs?filter=latest&per_page=100")['jobs']
        if not any(j['name'] == gate and j['conclusion'] == 'success' for j in jobs):
            continue
        ancestor = subprocess.run(['git', 'merge-base', '--is-ancestor', r['head_sha'], head], cwd=ROOT,
                                  capture_output=True)
        if ancestor.returncode == 0:
            return r['head_sha']
    return None


def git_file(ref, path):
    result = subprocess.run(['git', 'show', f'{ref}:{path}'], cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        return None
    return json.loads(result.stdout)


def fixture_packages(metadata):
    """Discover the fixture closure; staging separately enforces supported versions."""
    records = {p['id']: p for p in metadata}
    require(len(records) == len(metadata), 'Duplicate integration metadata package')
    selected = {}
    pending = ['AdamE.Firebase.iOS.Auth', 'AdamE.Firebase.iOS.Analytics', 'AdamE.Firebase.iOS.CloudFirestore']
    while pending:
        name = pending.pop()
        if name in SIGNIN_IDS or name in selected:
            continue
        require(name in records, 'Missing integration metadata: ' + name)
        record = records[name]
        selected[name] = record['version']
        pending.extend(record['dependencies'])
    return selected


def validation_reasons(files, packages, channel, integration_metadata=()):
    """Classify validation inputs without changing package fingerprints or release policy."""
    packages = list(packages)
    if channel == 'signin':
        fixtures = fixture_packages(integration_metadata)
        packages.extend(p for p in integration_metadata if p['id'] in fixtures)
    directories = tuple(Path(p['project']).parent.as_posix() + '/' for p in packages)
    exact = {
        'global.json', 'Directory.Build.props', '.config/dotnet-tools.json',
        'source/AssemblyInfo.cs', '.github/workflows/firebase-release.yml', 'tools/ci/select-xcode.sh',
        'tools/e2e/select-simulator.sh',
        'build.cake', 'common.cake', 'poco.cake', 'custom_externals_download.cake', 'components.cake',
        'firebase_publish.cake', 'firebase_release.cake', 'legacy.cake', 'legacy_production.cake', 'eng/legacy-producer.json',
        f'eng/{channel}-release.json', f'eng/{channel}-release-baseline.json',
    }
    prefixes = ['tools/legacy/', 'tests/legacy-producer/', 'scripts/firebase-release/', 'scripts/FirebaseReleaseFingerprint/', 'tests/firebase-release/']
    if channel == 'firebase':
        exact.update(('tools/e2e/run-firebase-foundation.sh',
                      'scripts/firebase-binding-audit.json', 'scripts/firebase-binding-audit-suppressions.json',
                      'firebase13.cake', 'firebase13_common.cake', 'source/Firebase/native-assets.json'))
        # The Firebase 13 producer, and the MSBuild files it generates and packs, build every package.
        prefixes.extend(('scripts/FirebaseBindingAudit/', 'scripts/FirebaseBindingAudit.Tests/',
                         'tests/E2E/Firebase.Foundation/', 'tests/crashlytics/',
                         'tools/firebase13/', 'tests/firebase13/', 'tests/fixtures/firebase13/', 'source/Firebase/native/'))
    elif channel == 'signin':
        exact.update(('signin_publish.cake', 'source/Firebase/native-assets.json'))
        prefixes.extend(('scripts/signin-release/', SIGNIN_PRODUCER))
    elif channel == 'mlkit':
        exact.add('component_publish.cake')
        prefixes.append('tests/E2E/MLKit/')
    else:
        exact.update(('component_publish.cake', 'tools/e2e/run-google-foundation.sh',
                      'tools/e2e/check-consumer-shapes.sh'))
        prefixes.append('tests/E2E/Google.Foundation/')
        if channel == 'maps':
            exact.add('scripts/check-maps-resource-manifest.py')
    for package in packages:
        project = ROOT / package['project']
        for element in ET.parse(project).iter():
            if element.get('Pack', '').lower() == 'true' or element.tag in ('Compile', 'Import'):
                include = element.get('Include') or element.get('Project')
                if include and '$(' not in include and '*' not in include:
                    path = (project.parent / include.replace('\\', '/')).resolve()
                    if path.is_relative_to(ROOT):
                        exact.add(path.relative_to(ROOT).as_posix())
    return sorted({p for p in files if p in exact or p.startswith(directories + tuple(prefixes))})



def requires_new_channel_release(changed):
    # Shared dependencies have their own package versions and may advance through
    # Firebase while the published Sign-In root is reused byte-for-byte.
    return SIGNIN_ROOT_ID in changed if CHANNEL == 'signin' else bool(changed)


def plan(args):
    packages = snapshot(read(args.metadata))
    validate_scope(packages)
    config = read(ROOT / CONFIG)
    if CHANNEL == 'firebase':
        require(version(config['minimumFirebaseVersion']) >= version('12.12.0'), 'Firebase publication floor cannot precede 12.12')
    latest = previous_release() if args.online else None
    baseline = latest or read(ROOT / BASELINE)
    if args.base:
        original = git_file(args.base, BASELINE)
        require(original is None or original == read(ROOT / BASELINE), 'The initial baseline is immutable')
        require(original is not None or config['releaseVersion'] is None, 'Bootstrap must have publishing disabled')
    changed = check_versions(packages, baseline)
    release_version = config['releaseVersion']
    publication_off = packed_publication_disabled(packages)
    if release_version:
        version(release_version)
        # Sign-In's release version stays set after it ships, so there the switch only makes a release ineligible.
        require(CHANNEL == 'signin' or not publication_off,
                'Publication of the packed packages is off in source/Firebase/native-assets.json; releaseVersion must stay null')
        if CHANNEL == 'signin':
            root = next(p for p in packages if p['id'] == 'AdamE.Google.iOS.SignIn')
            require(normalized(release_version).split('.')[:3] in [v.split('.') for v in SIGNIN_VERSIONS], 'Unexpected Sign-In release version')
            require(version(root['version']) == version(release_version), 'Sign-In root/release versions differ')
        elif CHANNEL in DOWNLOAD_CHANNELS:
            require(version(root_package(packages)['version']) == version(release_version), f'{LABEL} package/release versions differ')
        else:
            require(version(release_version) >= version(config['minimumFirebaseVersion']), 'Release predates 12.12')
        for p in packages:
            if p['firebase']:
                require(version(p['version']) >= version(config['minimumFirebaseVersion']), 'Firebase package predates 12.12')
        if latest:
            require(version(release_version) >= version(latest['releaseVersion']), 'Release version went backwards')
            require(not requires_new_channel_release(changed) or version(release_version) > version(latest['releaseVersion']),
                    'Package changes require a new release version')
    reasons = []
    if args.manual:
        reasons.append('manual validation')
    if not args.base:
        reasons.append('missing comparison history')
    if not reasons:
        files = run('git', 'diff', '--name-only', args.base, 'HEAD').splitlines()
        integration = read(args.integration_metadata) if CHANNEL == 'signin' else ()
        reasons = validation_reasons(files, packages, CHANNEL, integration)
    old_config = git_file(args.base, CONFIG) if args.base else None
    triggered = args.manual or old_config is None or old_config.get('releaseVersion') != release_version
    pending = bool(release_version and triggered and (not latest or version(release_version) > version(latest['releaseVersion'])))
    # publish refuses these packages while the switch is off, so do not offer them for approval.
    eligible = pending and not publication_off
    if pending and publication_off:
        print(f'{LABEL} {release_version} is not eligible: publication of the packed packages is off in '
              'source/Firebase/native-assets.json. Once it is on, run the workflow manually.')
    if eligible:
        reasons.append('eligible release')
    # Unlike eligible, this ignores what triggered the run: a configured release that has not shipped
    # stays unpublished across later commits, including after a denied or failed deployment.
    unpublished = bool(release_version and (not latest or version(release_version) > version(latest['releaseVersion'])))
    if CHANNEL == 'firebase':
        # A new support package is Firebase's to publish, even before a release version is configured for it.
        # Published by Sign-In, it would carry a commit that the Firebase release then refuses.
        unpublished = unpublished or not SIGNIN_SHARED_IDS.isdisjoint(changed)
    result = {'schemaVersion': 1, 'sourceCommit': run('git', 'rev-parse', 'HEAD'),
              'releaseVersion': release_version, 'packages': packages, 'changed': changed,
              'eligible': eligible, 'unpublished': unpublished, 'relevant': bool(reasons), 'reasons': reasons, 'nativeBuild': native_build(config)}
    if CHANNEL != 'firebase':
        result['channel'] = CHANNEL
    write(args.output, result)
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            output.write(f"relevant={str(result['relevant']).lower()}\neligible={str(eligible).lower()}\n"
                         f"unpublished={str(unpublished).lower()}\n")
            output.write(f"runner={result['nativeBuild']['runner']}\nxcode={result['nativeBuild']['xcode']}\n")
    print(f"{LABEL} validation required: {result['relevant']}; release eligible: {eligible}; changed packages: {len(changed)}")
    print('Validation reasons: ' + (', '.join(reasons) if reasons else 'no matching inputs changed'))


def payload_hash(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)), 'Duplicate ZIP entries')
        return digest(json.dumps([(n, digest(archive.read(n))) for n in sorted(names)
                                  if not n.endswith('/') and n != '.signature.p7s']).encode())


def package_info(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        specs = [n for n in archive.namelist() if n.endswith('.nuspec')]
        require(len(specs) == 1, 'Expected exactly one nuspec')
        root = ET.fromstring(archive.read(specs[0]))
        for element in root.iter():
            element.tag = element.tag.split('}')[-1]
        meta = root.find('metadata')
        repository = meta.find('repository')
        return {'id': meta.findtext('id'), 'version': meta.findtext('version'), 'icon': meta.findtext('icon'),
                'commit': repository.get('commit') if repository is not None else None,
                'dependencies': [dict(d.attrib) for d in meta.findall('.//dependency')],
                'files': archive.namelist()}


class Feed:
    def __init__(self, name, source, token=None):
        self.name, self.source = name, source
        self.headers = {}
        if token:
            user = os.environ.get('GITHUB_ACTOR', REPO.split('/')[0])
            self.headers['Authorization'] = 'Basic ' + base64.b64encode(f'{user}:{token}'.encode()).decode()
        index = json.loads(request(source, self.headers))
        self.base = next((r['@id'] for r in index['resources'] if r['@type'].startswith('PackageBaseAddress/')), None)
        self.registration = next((r['@id'] for r in index['resources'] if r['@type'].startswith('RegistrationsBaseUrl')), None)
        require(self.base or self.registration, f'No package download resource in {name}')

    def fetch(self, package):
        package_id, v = package['id'].lower(), normalized(package['version'])
        if self.base:
            url = f"{self.base.rstrip('/')}/{package_id}/{v}/{package_id}.{v}.nupkg"
        else:
            leaf = request(f"{self.registration.rstrip('/')}/{package_id}/{v}.json", self.headers, missing=True)
            if leaf is None:
                return None
            url = json.loads(leaf)['packageContent']
        # Authentication is scoped to the feed host, never sent to a foreign content host.
        headers = self.headers if urllib.parse.urlsplit(url).netloc == urllib.parse.urlsplit(self.source).netloc else {}
        return request(url, headers, missing=True)


def feeds():
    return [Feed('nuget', 'https://api.nuget.org/v3/index.json'),
            Feed('github', f'https://nuget.pkg.github.com/{REPO.split("/")[0]}/index.json', os.environ.get('GH_TOKEN'))]


def check_feeds(args):
    """Reject all existing payload/structure conflicts before expensive native builds."""
    manifest = read(args.plan)
    validate_manifest_channel(manifest)
    packages = {p['id']: p for p in manifest['packages']}
    registries = feeds()
    report = []
    errors = []
    for p in manifest['packages']:
        row = {'id': p['id'], 'version': p['version'], 'feeds': {}, 'errors': []}
        available = []
        for feed in registries:
            data = feed.fetch(p)
            if data is None:
                row['feeds'][feed.name] = {'present': False}
                continue
            info = package_info(data)
            row['feeds'][feed.name] = {'present': True, 'payloadHash': payload_hash(data),
                                       'commit': info['commit'], 'dependencies': info['dependencies'],
                                       'frameworks': sorted({n.split('/')[1] for n in info['files'] if n.startswith('lib/')})}
            available.append(data)
            try:
                inspect_package(data, p, packages, published_commit_requirement(manifest, p['id']))
            except ValueError as error:
                row['errors'].append(f'{feed.name}: {error}')
        if len({payload_hash(data) for data in available}) > 1:
            row['errors'].append('Feeds disagree')
        report.append(row)
        status = '; '.join(row['errors']) or 'compatible (or not yet published)'
        print(f"{p['id']} {p['version']}: {status}", flush=True)
        errors.extend(f"{p['id']}: {error}" for error in row['errors'])
    write(args.output, report)
    require(not errors, 'Existing feed conflicts:\n' + '\n'.join(errors))


def contains_version(spec, value):
    """NuGet stable version ranges used by this repository."""
    v = version(value)
    def bound(s):
        parts = s.split('.')
        return version('.'.join(parts + ['0'] * max(0, 3 - len(parts))))
    if not spec.startswith(('[', '(')):
        return v >= bound(spec)
    inner = spec[1:-1]
    if ',' not in inner:
        return v == bound(inner)
    low, high = (s.strip() for s in inner.split(','))
    return ((not low or v > bound(low) or (spec[0] == '[' and v == bound(low)))
            and (not high or v < bound(high) or (spec[-1] == ']' and v == bound(high))))


MACOS_CONDITION = re.compile(
    r"^\$\(\[MSBuild\]::GetTargetPlatformIdentifier\('\$\(TargetFramework\)'\)\)\s*(==|!=)\s*'macos'$")


def applies_to(element, macos):
    """Evaluate the one platform condition binding projects use; other conditions count as true."""
    match = MACOS_CONDITION.match(element.attrib.get('Condition', '').strip())
    return not match or (match.group(1) == '==') == macos


def declared_targets(project):
    """The target frameworks a multi-targeted project builds; iOS and Mac Catalyst when it names none."""
    declared = next((e.text for e in project.iter('TargetFrameworks')), None) if project is not None else None
    return declared.split(';') if declared else ['net10.0-ios', 'net10.0-maccatalyst']


def built_for(folder, target):
    """Whether a lib/ folder holds a target framework: NuGet appends the platform SDK's version to its name."""
    return re.fullmatch(re.escape(target) + r'[0-9.]*', folder) is not None


def native_metadata(element, field, macos):
    """The value MSBuild would keep for one platform: the last applicable definition wins."""
    values = [child.text or '' for child in element.findall(field) if applies_to(child, macos)]
    return values[-1] if values else None


MACHO_CPU_TYPES = {0x0100000C: 'arm64', 0x01000007: 'x86_64'}


def macho_architectures(data):
    """Architectures in a Mach-O binary's own header: a universal file lists several, a thin file one."""
    magic = data[:4]
    if magic in (b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf'):
        size = 20 if magic.endswith(b'\xbe') else 32
        count = int.from_bytes(data[4:8], 'big')
        types = [int.from_bytes(data[8 + i * size:12 + i * size], 'big') for i in range(count)]
    elif magic in (b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe'):
        types = [int.from_bytes(data[4:8], 'little')]
    else:
        return set()
    return {MACHO_CPU_TYPES.get(t, hex(t)) for t in types}


def read_following_links(archive, name):
    """Read a ZIP entry, following the symbolic links a versioned macOS framework bundle uses."""
    for _ in range(4):
        entry = archive.getinfo(name)
        if (entry.external_attr >> 16) & 0o170000 != 0o120000:
            return archive.read(entry)
        name = os.path.normpath(os.path.join(os.path.dirname(name), archive.read(entry).decode()))
    raise ValueError(f'Too many symbolic links: {name}')


def binding_assembly(package_id):
    return package_id.removeprefix('AdamE.').replace('.iOS.', '.')


def download_targets(package):
    """The target frameworks a download-only package's project builds."""
    project = ET.parse(ROOT / package['project'])
    declared = [e.text for name in ('TargetFrameworks', 'TargetFramework') for e in project.iter(name) if e.text]
    require(bool(declared), f"No target framework in {package['project']}")
    return declared[0].split(';')


def download_package_files(package_id, icon, targets):
    """Every file a download-only package may hold: the binding, its hook, and NuGet's own metadata."""
    assembly = re.escape(binding_assembly(package_id))
    name = re.escape(package_id)
    # A package with a framework of its own also carries it, and the notices for it.
    kinds = 'dll|xml|pdb' + (r'|resources\.zip' if DOWNLOAD_EXTRAS.get(package_id, {}).get('framework') else '')
    notices = r'THIRD-PARTY-NOTICES\.txt|' if package_id in DOWNLOAD_EXTRAS else ''
    return re.compile(
        rf'{notices}{name}\.nuspec|_rels/\.rels|\[Content_Types\]\.xml|\.signature\.p7s|License\.md|{re.escape(icon)}|'
        rf'package/services/metadata/core-properties/[^/]+\.psmdcp|(build|buildTransitive)/{name}\.targets|'
        rf"lib/({'|'.join(map(re.escape, targets))})[0-9.]*/{assembly}\.({kinds})")


def embedded_framework_files(framework):
    """Every file an open-source framework built from its pod may hold, so no SDK can be nested inside it."""
    name = re.escape(framework.removesuffix('.xcframework'))
    resource = rf'Info\.plist|{name}(_\w+)?_Privacy\.bundle/(Contents/)?(Resources/)?(Info\.plist|PrivacyInfo\.xcprivacy)'
    # A Mac Catalyst slice is versioned: its top-level Headers, Modules and Resources are links.
    content = (rf'{name}|Headers|Modules|Resources|Headers/[^/]+\.h|Modules/module\.modulemap|'
               rf'_CodeSignature/CodeResources|(Resources/)?({resource})')
    return re.compile(rf'{name}\.xcframework/(Info\.plist|[^/]+/{name}\.framework/(Versions/Current|(Versions/A/)?({content})))')


def sdk_downloads(pod):
    """Pinned SwiftPM archive paths or CocoaPods archive filenames."""
    name, value = pod['Name'], pod['Version']
    # Google ships Maps as a Swift package from 11.0, with no pod.
    if name == 'GoogleMaps' and version(value) >= version('11.0.0'):
        return [f'/geosdk/swiftpm/{value}/{archive}' for archive in ('GoogleMaps_3p.xcframework.zip', 'GoogleMapsResources.zip')]
    return [f'{name}-{value}.tar.gz']


def inspect_download_package(data, package, packages=None, new_commit=None):
    """Inspect a binding whose native SDK the consumer's build downloads.

    The package has to carry the binding and the download hook for the pinned SDK versions, and
    none of the SDK itself.
    """
    info = package_info(data)
    extras = DOWNLOAD_EXTRAS.get(package['id'], {})
    require(info['id'] == package['id'] and version(info['version']) == version(package['version']), 'Package identity mismatch')
    if new_commit:
        require(info['commit'] == new_commit, f"Wrong repository commit: {info['id']}")
    shared = {d['id'] for d in info['dependencies'] if d['id'].startswith('AdamE.')}
    require(shared <= extras.get('dependencies', set()), f"Out-of-scope dependency: {info['id']}")
    missing = sorted(extras.get('dependencies', set()) - shared)
    require(not missing, f"Missing dependency: {info['id']} ({', '.join(missing)})")
    for dependency in info['dependencies']:
        if dependency['id'] in (packages or {}):
            require(contains_version(dependency['version'], packages[dependency['id']]['version']),
                    f"Unsatisfied dependency: {info['id']} -> {dependency}")
    require(any(d['id'] == 'Xamarin.Build.Download' for d in info['dependencies']),
            f"Missing Xamarin.Build.Download dependency: {info['id']}")
    names = info['files']
    # An allow-list, because an SDK binary can be packed under any name or folder.
    icon = info['icon'] or ''
    require(bool(re.fullmatch(r'[^/]+\.png', icon)), f"Expected a root PNG package icon: {info['id']}")
    targets = download_targets(package)
    allowed = download_package_files(info['id'], icon, targets)
    unexpected = sorted(n for n in names if not n.endswith('/') and not allowed.fullmatch(n))
    require(not unexpected, f"Unexpected files in a download-only package: {info['id']} ({', '.join(unexpected[:5])})")
    assembly = binding_assembly(info['id']) + '.dll'
    for target in targets:
        require(any(n.startswith('lib/') and n.endswith('/' + assembly) and built_for(n.split('/')[1], target) for n in names),
                f"Missing {target} assembly {assembly}: {info['id']}")
    # A pod is downloaded by the consumer unless it is the framework this package builds and carries.
    embedded = extras.get('framework')
    downloaded = [p for p in package.get('pods') or [] if f"{p['Name']}.xcframework" != embedded]
    require(bool(downloaded), f"Expected a native pod to download: {info['id']}")
    archives = sorted(archive for p in downloaded for archive in sdk_downloads(p))
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if embedded:
            resources = [n for n in names if n.endswith('.resources.zip')]
            require(bool(resources), f"Missing native resources: {info['id']}")
            for name in resources:
                with zipfile.ZipFile(io.BytesIO(archive.read(name))) as native:
                    expected = embedded_framework_files(embedded)
                    others = sorted(n for n in native.namelist() if n != 'manifest' and not n.endswith('/') and not expected.fullmatch(n))
                    require(not others, f"Unexpected native resources: {info['id']} ({', '.join(others[:5])})")
                    libraries = plistlib.loads(native.read(embedded + '/Info.plist'))['AvailableLibraries']
                    require({'', 'simulator'} <= {lib.get('SupportedPlatformVariant', '') for lib in libraries},
                            f'Missing native platform slices: {embedded}')
        for folder in ('build', 'buildTransitive'):
            name = f"{folder}/{info['id']}.targets"
            require(name in names, f"Missing {name}: {info['id']}")
            items = [e for e in ET.fromstring(archive.read(name)).iter('XamarinBuildDownload') if e.get('Include')]
            urls = [e.findtext('Url') or '' for e in items]
            require(len(urls) == len(archives), f'Expected exactly {len(archives)} XamarinBuildDownload item(s) in {name}')
            # CocoaPods tarballs have an opaque directory prefix. SwiftPM pins the entire path.
            found = sorted(url.path.rsplit('/', 1)[-1] if url.path.endswith('.tar.gz') else url.path
                           for url in map(urllib.parse.urlsplit, urls)
                           if url.scheme == 'https' and url.netloc == 'dl.google.com')
            require(found == archives,
                    f"{name} does not download {', '.join(archives)} from dl.google.com")
    return info['dependencies']


def inspect_native_framework(native, framework, platform, needed):
    """An XCFramework in a zip has the slices one platform links, with a library in each.

    needed names the iOS variants its metadata has to list; macOS always takes one universal slice.
    """
    require(framework.endswith('.xcframework'), f'Unexpected native reference: {framework}')
    libraries = plistlib.loads(native.read(framework + '/Info.plist'))['AvailableLibraries']
    if platform == 'macos':
        slices = [lib for lib in libraries
                  if lib['SupportedPlatform'] == 'macos' and not lib.get('SupportedPlatformVariant')]
        require(len(slices) == 1, f'Missing native macOS slice: {framework}')
        require(set(slices[0].get('SupportedArchitectures', ())) == {'arm64', 'x86_64'},
                f'Incomplete native macOS architectures: {framework}')
        # The plist is only a claim; an Intel app links against the binary itself.
        library = slices[0]['LibraryPath']
        binary = slices[0].get('BinaryPath') or library + '/' + Path(library).stem
        binary = framework + '/' + slices[0]['LibraryIdentifier'] + '/' + binary
        require(binary in native.namelist(), f'Missing native macOS binary: {binary}')
        require(macho_architectures(read_following_links(native, binary)) == {'arm64', 'x86_64'},
                f'Native macOS binary architectures differ from Info.plist: {framework}')
    else:
        variants = {lib.get('SupportedPlatformVariant', '') for lib in libraries if lib['SupportedPlatform'] == 'ios'}
        require(needed <= variants, f'Missing native platform slices: {framework}')
    for lib in libraries:
        prefix = framework + '/' + lib['LibraryIdentifier'] + '/' + lib['LibraryPath']
        require(any(n.startswith(prefix + '/') for n in native.namelist()), f'Missing native library: {prefix}')


def inspect_package(data, package, packages, new_commit=None):
    if package['id'] in DOWNLOAD_PACKAGE_IDS:
        return inspect_download_package(data, package, packages, new_commit)
    info = package_info(data)
    require(info['id'] == package['id'] and version(info['version']) == version(package['version']), 'Package identity mismatch')
    if new_commit:
        require(info['commit'] == new_commit, f"Wrong repository commit: {info['id']}")
    for dependency in info['dependencies']:
        if dependency['id'].startswith('AdamE.'):
            require(dependency['id'] in packages, f"Out-of-scope dependency: {dependency['id']}")
            require(contains_version(dependency['version'], packages[dependency['id']]['version']),
                    f"Unsatisfied dependency: {info['id']} -> {dependency}")
    names = info['files']
    project = ET.parse(ROOT / package['project']) if package.get('project') else None
    packed, generator = packed_package(package) if package.get('project') else (None, None)
    targets = declared_targets(project)
    libraries = [n for n in names if n.startswith('lib/')]
    for target in targets:
        held = [n for n in libraries if built_for(n.split('/')[1], target)]
        require(any(n.endswith('.dll') for n in held), f"Missing {target} assembly: {info['id']}")
        # A packed package's target frameworks share one copy of its frameworks, under build/.
        require(packed is not None or any(n.endswith('.resources.zip') for n in held),
                f"Missing {target} native resources: {info['id']}")
    undeclared = sorted({folder for folder in (n.split('/')[1] for n in libraries)
                         if not any(built_for(folder, target) for target in targets)})
    require(not undeclared, f"Unexpected {', '.join(undeclared)} assets: {info['id']}")
    # Only the layouts below are inspected, so frameworks must not slip through unread in another one.
    require(not any('.resources/' in n for n in libraries), f"Uncompressed native resources: {info['id']}")
    require(packed is None or not any(n.endswith('.resources.zip') for n in libraries),
            f"Native resources repeated beside an assembly: {info['id']}")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if packed is not None:
            expected = {f'build/{generator.framework_file(a, platform)}': (generator.framework_name(a), platform)
                        for a in packed['assets'] if a['kind'] == 'XCFramework' for platform in generator.platforms(a)}
            shipped = {n for n in names if n.startswith('build/frameworks/')}
            require(set(expected) == shipped,
                    f"Native frameworks differ from the ownership manifest: {info['id']}; "
                    f"missing={sorted(set(expected) - shipped)}, extra={sorted(shipped - set(expected))}")
            for name, (framework, platform) in expected.items():
                with zipfile.ZipFile(io.BytesIO(archive.read(name))) as native:
                    inspect_native_framework(native, framework, platform,
                                             {'maccatalyst'} if platform == 'maccatalyst' else {'', 'simulator'})
            # Only the generated targets link the frameworks, so a package reused from a feed needs them too:
            # build/ carries the link settings, and buildTransitive/ brings them to an app behind a library.
            for folder, content in (('build', generator.consumer_targets(packed)),
                                    ('buildTransitive', generator.transitive_targets())):
                targets_file = f"{folder}/{info['id']}.targets"
                require(targets_file in names and archive.read(targets_file).decode() == content,
                        f"Delivery targets differ from the ownership manifest: {targets_file}")
        for name in libraries:
            if name.endswith('.resources.zip'):
                platform = re.match(r'lib/net[0-9.]+-([a-z]+)', name).group(1)
                macos = platform == 'macos'
                with zipfile.ZipFile(io.BytesIO(archive.read(name))) as native:
                    references = ET.fromstring(native.read('manifest')).findall('NativeReference')
                    require(bool(references), f"Empty native manifest: {info['id']}")
                    for reference in references:
                        framework = reference.attrib['Name']
                        require(reference.findtext('Kind') == 'Framework', f'Unexpected native kind: {framework}')
                        inspect_native_framework(native, framework, platform, {'', 'simulator', 'maccatalyst'})
                    if new_commit and project is not None:
                        expected = {Path(e.attrib['Include'].replace('\\', '/')).name: e for e in project.iter()
                                    if e.tag in ('NativeReference', '_NativeReference') and applies_to(e, macos)}
                        actual_names = {r.attrib['Name'] for r in references}
                        require(set(expected) == actual_names,
                                f"Native references differ from project: {info['id']} ({name}); "
                                f"missing={sorted(set(expected) - actual_names)}, extra={sorted(actual_names - set(expected))}")
                        for reference in references:
                            for field in ('Kind', 'ForceLoad', 'SmartLink', 'Frameworks', 'WeakFrameworks', 'LinkerFlags'):
                                value = native_metadata(expected[reference.attrib['Name']], field, macos)
                                if value is not None:
                                    actual = reference.findtext(field) or ''
                                    if field in ('ForceLoad', 'SmartLink'):
                                        value, actual = value.lower(), actual.lower()
                                    require(' '.join(value.split()) == ' '.join(actual.split()),
                                            f"Native {field} metadata differs: {reference.attrib['Name']}")
    return info['dependencies']


def prepare(args):
    manifest = read(args.plan)
    validate_manifest_channel(manifest)
    packages = {p['id']: p for p in manifest['packages']}
    candidates = {}
    for path in Path(args.package_dir).glob('*.nupkg'):
        info = package_info(path.read_bytes())
        require(info['id'] in packages, f"Unexpected output package: {info['id']}")
        require(info['id'] not in candidates, f"Multiple candidates: {info['id']}")
        candidates[info['id']] = path
    require(set(candidates) == set(packages), f'Build output does not match {LABEL} closure')
    registries = feeds() if args.online and manifest['eligible'] else []
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    for p in manifest['packages']:
        existing = {f.name: f.fetch(p) for f in registries}
        available = [data for data in existing.values() if data is not None]
        if available:
            require(len({payload_hash(data) for data in available}) == 1, f"Feeds disagree: {p['id']}")
        data = available[0] if available else candidates[p['id']].read_bytes()
        # Without a feed to compare with, a support package may still be a Firebase release's own build.
        unverified = not registries and reused_support_package(p['id'])
        expected_commit = manifest['sourceCommit'] if not available and not unverified else published_commit_requirement(manifest, p['id'])
        p['packageDependencies'] = inspect_package(data, p, packages, expected_commit)
        p['file'] = f"{p['id']}.{normalized(p['version'])}.nupkg"
        p['sha256'], p['payloadHash'] = digest(data), payload_hash(data)
        p['reused'] = bool(available)
        p['destinations'] = [name for name, value in existing.items() if value is None]
        (output / p['file']).write_bytes(data)
    # Validate dependency-first order using the actual package graph as well as Cake.
    order = {p['id']: i for i, p in enumerate(manifest['packages'])}
    for p in manifest['packages']:
        for d in p['packageDependencies']:
            if d['id'] in order:
                require(order[d['id']] < order[p['id']], f"Packed dependency order differs from Cake: {p['id']} -> {d['id']}")
    write(output / 'manifest.json', manifest)


def finalize(args):
    folder = Path(args.package_dir)
    manifest = read(folder / 'manifest.json')
    validate_manifest_channel(manifest)
    results = read(args.results)
    if CHANNEL in DOWNLOAD_CHANNELS:
        # Both channels produce the same four statuses, so the evidence names what it was collected for.
        require(results.get('subject') == validation_subject(manifest), 'Validation results are for another candidate')
        results = results.get('results', {})
    require(set(results) == set(VALIDATIONS) and all(v == 'passed' for v in results.values()), 'Incomplete validation results')
    manifest['validation'] = results
    write(folder / 'manifest.json', manifest)
    (folder / 'SHA256SUMS').write_text(''.join(f"{p['sha256']}  {p['file']}\n" for p in manifest['packages']))
    lines = [f"# {LABEL} {manifest['releaseVersion'] or 'validation (publishing disabled)'}",
             '', f"Commit: `{manifest['sourceCommit']}`", '', 'All required validations passed.', '',
             '| Package | Version | Upload destinations | Reused |', '|---|---|---|---|']
    for p in manifest['packages']:
        label = f"[{p['id']}](https://www.nuget.org/packages/{p['id']}/{normalized(p['version'])})"
        lines.append(f"| {label} | {p['version']} | {', '.join(p['destinations']) or 'none'} | {p['reused']} |")
    lines += ['', f'[GitHub Packages](https://github.com/{REPO.split("/")[0]}?tab=packages&repo_name={REPO.split("/")[1]})']
    if CHANNEL == 'signin':
        pins = {p['identity']: p['state']['version'] for p in read(ROOT / SIGNIN_PRODUCER / 'Package.resolved')['pins']}
        lines += ['', ('Native Google Sign-In {googlesignin-ios}, AppAuth {appauth-ios} and GTMAppAuth {gtmappauth}, linked '
                  'statically against the Firebase 13 support packages.').format_map(pins)]
    if CHANNEL in DOWNLOAD_CHANNELS:
        pods = sorted({(pod['Name'], pod['Version']) for p in manifest['packages'] for pod in p['pods']})
        lines += ['', 'Native SDK versions: ' + ', '.join(f'{name} {value}' for name, value in pods)]
    if CHANNEL in DOWNLOAD_CHANNELS:
        lines += ['', "These packages contain no Google SDK. The consumer's build downloads it from Google."]
    (folder / 'release-notes.md').write_text('\n'.join(lines) + '\n')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as summary:
            summary.write('\n'.join(lines) + '\n')


def validation_subject(manifest):
    """What a download channel's evidence was collected for: the channel, and each package's version and bytes."""
    return {'channel': manifest.get('channel'),
            'packages': {p['id']: {'version': p['version'], 'sha256': p.get('sha256')} for p in manifest['packages']}}


def collect_validation(args):
    results = {}
    outcomes = DOWNLOAD_STEP_OUTCOMES if CHANNEL in DOWNLOAD_CHANNELS else STEP_OUTCOMES
    for name, variable in outcomes.items():
        require(os.environ.get(variable) == 'success', f'{name} did not succeed')
        results[name] = 'passed'
    versions = DOWNLOAD_CHANNELS.get(CHANNEL, {}).get('dotnet')
    for name, dotnet in [(v, d) for v in VALIDATIONS if v not in outcomes for d in versions or (None,)]:
        result = read(Path(args.results_dir) / (f'{name}-{dotnet}.json' if dotnet else name + '.json'))
        require(result.get('Success') is True and not result.get('FatalError'), f'{name} failed')
        cases = result.get('Cases', [])
        require(cases and all(c.get('Success') is True for c in cases), f'{name} has missing or failed cases')
        if CHANNEL in DOWNLOAD_CHANNELS:
            # The file name alone does not prove which package the simulator run restored.
            manifest = read(Path(args.package_dir) / 'manifest.json')
            validate_manifest_channel(manifest)
            require(result.get('Target') == DOWNLOAD_CHANNELS[CHANNEL]['target'], f'{name} evidence is for another package')
            require(version(result.get('PackageVersion') or '0.0.0') == version(root_package(manifest['packages'])['version']),
                    f'{name} evidence is for another package version')
            require(not dotnet or 'net{0}.{1}'.format(*(result.get('DotnetVersion') or '0.0').split('.')) == dotnet,
                    f'{name} evidence is not from {dotnet}')
            missing = sorted(DOWNLOAD_CHANNELS[CHANNEL].get('cases', set()) - {c.get('Name') for c in cases})
            require(not missing, f"{name} evidence is missing cases: {', '.join(missing)}")
        if CHANNEL == 'signin':
            require(result.get('sourceCommit') == os.environ.get('BUILD_COMMIT'), 'Consumer evidence has wrong source commit')
            require(result.get('packageHashes') and result.get('Checks'), 'Missing Sign-In consumer evidence')
            manifest = read(Path(args.package_dir) / 'manifest.json')
            validate_manifest_channel(manifest)
            require(result['packageHashes'] == {p['id']: p['sha256'] for p in manifest['packages']}, 'Consumer evidence has wrong packages')
            require(result.get('Lane') == name, 'Consumer evidence has wrong lane')
            require(signin_checks(result.get('RuntimeArchitecture', 'arm64')) <= set(result['Checks']),
                    'Incomplete Sign-In platform/runtime matrix')
            runtimes = signin_runtimes(result['Checks'])
            root = next(p for p in manifest['packages'] if p['id'] == 'AdamE.Google.iOS.SignIn')
            if version(root.get('version', '9.0.0')) >= version('9.1.0'):
                amr = version(root['version']) >= version('9.2.0')
                wrapper = version(root['version']) >= version('10.0.0')
                claims = 'auth_time,amr' if amr else 'auth_time'
                if wrapper:
                    claims += ' wrapper=wrapperIdentifier'
                probes = [re.fullmatch(r'PASS classes=(\d+) selectors=(\d+) claims=' + claims + r'(?: firebase13=FIRAuth,FIRAnalytics,FIRFirestore)?', c)
                          for c in runtimes]
                require(all(p and int(p[1]) >= 8 and int(p[2]) >= (73 if wrapper else 71 if amr else 67) for p in probes),
                        'Missing or incomplete Sign-In claims runtime evidence')
            if name == 'combined':
                require(all(re.fullmatch(r'PASS classes=\d+ selectors=\d+(?: claims=auth_time(?:,amr(?: wrapper=wrapperIdentifier)?)?)? firebase13=FIRAuth,FIRAnalytics,FIRFirestore', c)
                            for c in runtimes), 'Missing combined Firebase 13 runtime evidence')
        if CHANNEL == 'firebase':
            # The file name alone does not prove which host produced the result.
            require(result.get('Platform') == ('macos' if name.startswith('macos-') else 'ios'),
                    f'{name} evidence is from another platform')
            require((result.get('DotnetVersion') or '').startswith('11.' if 'net11' in name else '10.'),
                    f'{name} evidence is from another .NET version')
        if name in SURFACE_VALIDATIONS:
            coverage = result.get('BindingSurfaceCoverage') or {}
            require(coverage.get('Target') == 'all' and coverage.get('SurfaceCount', 0) > 0
                    and coverage.get('FailedCount') == 0
                    and coverage.get('ExercisedCount', 0) + coverage.get('WaivedCount', 0) == coverage['SurfaceCount'],
                    'Incomplete binding surface coverage')
        results[name] = 'passed'
    if CHANNEL in DOWNLOAD_CHANNELS:
        manifest = read(Path(args.package_dir) / 'manifest.json')
        validate_manifest_channel(manifest)
        results = {'subject': validation_subject(manifest), 'results': results}
    write(Path(args.results_dir) / 'validation.json', results)


def publish_packages(folder, packages, registries, wait_seconds=1800, poll_seconds=15):
    # Cache verified identities, not package bytes. Existing immutable versions need one download.
    verified = set()
    pending = []
    for p in packages:
        for feed in registries:
            data = feed.fetch(p)
            require(data is None or payload_hash(data) == p['payloadHash'], f"Existing package conflict: {feed.name}/{p['id']}")
            if data is not None:
                verified.add((feed.name, p['id'], p['version']))
    # Submit the entire dependency-ordered set before waiting for registry indexing.
    for p in packages:
        for feed in registries:
            if (feed.name, p['id'], p['version']) in verified:
                continue
            data = feed.fetch(p)  # Recheck missing destinations immediately before writing.
            if data is not None:
                require(payload_hash(data) == p['payloadHash'], f"Existing package conflict: {feed.name}/{p['id']}")
                continue
            key = os.environ['NUGET_API_KEY'] if feed.name == 'nuget' else os.environ['GH_TOKEN']
            subprocess.run(['dotnet', 'nuget', 'push', str(folder / p['file']), '--source', feed.source,
                            '--api-key', key], check=False)
            pending.append((feed, p))
    # A push result (including a conflict) is never proof of matching published bytes.
    deadline = time.monotonic() + wait_seconds
    while pending:
        remaining = []
        for feed, p in pending:
            data = feed.fetch(p)
            if data is None:
                remaining.append((feed, p))
            else:
                require(payload_hash(data) == p['payloadHash'], f"Published package conflict: {feed.name}/{p['id']}")
                print(f"Verified {feed.name}: {p['id']} {p['version']}")
        pending = remaining
        if pending:
            outstanding = ', '.join(f"{f.name}/{p['id']} {p['version']}" for f, p in pending)
            require(time.monotonic() < deadline, f'Publication incomplete: {outstanding}; rerun failed job')
            print(f'Waiting for registry validation/indexing: {outstanding}', flush=True)
            time.sleep(min(poll_seconds, max(0, deadline - time.monotonic())))


def publish(args):
    folder = Path(args.package_dir)
    manifest = read(folder / 'manifest.json')
    validate_manifest_channel(manifest)
    require(os.environ.get('GITHUB_REF') == 'refs/heads/main' and os.environ.get('GITHUB_EVENT_NAME') in ('push', 'workflow_dispatch'), 'Only main can publish')
    require(manifest['eligible'] and manifest['sourceCommit'] == os.environ.get('GITHUB_SHA'), 'Ineligible or wrong-commit artifacts')
    require(manifest.get('validation') == dict.fromkeys(VALIDATIONS, 'passed'), 'Missing successful validation')
    require(not packed_publication_disabled(manifest['packages']),
            'Publication of the packed packages is off in source/Firebase/native-assets.json')
    if CHANNEL == 'firebase':
        require(version(manifest['releaseVersion']) >= version('12.12.0'), 'Release predates 12.12')
    latest = previous_release()
    if latest:
        require(version(latest['releaseVersion']) <= version(manifest['releaseVersion']), 'A newer release already shipped')
        if version(latest['releaseVersion']) == version(manifest['releaseVersion']):
            require(latest['sourceCommit'] == manifest['sourceCommit'], 'Release version belongs to another commit')
    if CHANNEL == 'signin':
        require_signin_predecessor(manifest['releaseVersion'], latest)
    if CHANNEL != 'firebase':
        configured = read(ROOT / CONFIG)['releaseVersion']
        require(configured and version(configured) == version(manifest['releaseVersion']),
                f'{LABEL} publication is disabled or version differs')
    metadata = read(args.metadata)
    validate_scope(metadata)
    allowed = {p['id']: p for p in metadata}
    if CHANNEL != 'firebase':
        require(version(allowed[root_package_id()]['version']) == version(manifest['releaseVersion']),
                f'{LABEL} root/release versions differ')
    require(set(allowed) == {p['id'] for p in manifest['packages']} and len(allowed) == len(manifest['packages']), 'Manifest scope differs from Cake')
    for p in manifest['packages']:
        require(version(p['version']) == version(allowed[p['id']]['version']), 'Manifest package version differs from Cake')
        require(Path(p['file']).name == p['file'], 'Invalid artifact filename')
        data = (folder / p['file']).read_bytes()
        require(digest(data) == p['sha256'] and payload_hash(data) == p['payloadHash'], 'Artifact hash mismatch')
        expected_commit = manifest['sourceCommit'] if not p['reused'] else published_commit_requirement(manifest, p['id'])
        inspect_package(data, allowed[p['id']], allowed, expected_commit)
    registries = feeds()
    publish_packages(folder, manifest['packages'], registries)
    tag = TAG_PREFIX + manifest['releaseVersion']
    # gh creates the tag at the exact tested SHA. Existing tags must never be moved.
    tags = github('git/matching-refs/tags/' + urllib.parse.quote(tag, safe=''))
    exact = next((t for t in tags if t['ref'] == 'refs/tags/' + tag), None)
    if exact:
        obj = exact['object']
        while obj['type'] == 'tag':
            obj = github('git/tags/' + obj['sha'])['object']
        require(obj['sha'] == manifest['sourceCommit'], 'Existing tag points to another commit')
    if latest and latest['releaseVersion'] == manifest['releaseVersion']:
        print('Release already complete')
        return
    assets = [str(folder / p['file']) for p in manifest['packages']]
    assets += [str(folder / n) for n in ('manifest.json', 'SHA256SUMS')]
    existing = subprocess.run(['gh', 'release', 'view', tag, '--repo', REPO, '--json', 'isDraft,targetCommitish'],
                              text=True, capture_output=True)
    if existing.returncode == 0:
        draft = json.loads(existing.stdout)
        require(draft['isDraft'], 'An unexpected published release already exists')
        require(draft['targetCommitish'] == manifest['sourceCommit'], 'Existing draft targets another commit')
    else:
        run('gh', 'release', 'create', tag, '--repo', REPO, '--target', manifest['sourceCommit'], '--draft',
            '--title', LABEL + ' ' + manifest['releaseVersion'], '--generate-notes', '--notes-file', str(folder / 'release-notes.md'))
    # A draft makes interrupted release-asset uploads resumable without advertising completion.
    run('gh', 'release', 'upload', tag, *assets, '--repo', REPO, '--clobber')
    run('gh', 'release', 'edit', tag, '--repo', REPO, '--draft=false')


def main():
    channel_parser = argparse.ArgumentParser(add_help=False)
    channel_parser.add_argument('--channel', choices=('firebase', 'signin', *DOWNLOAD_CHANNELS), default='firebase')
    selection, _ = channel_parser.parse_known_args()
    configure_channel(selection.channel)
    parser = argparse.ArgumentParser(description=__doc__, parents=[channel_parser])
    sub = parser.add_subparsers(dest='command', required=True)
    s = sub.add_parser('snapshot')
    s.add_argument('--metadata', default=f'output/{CHANNEL}-metadata.json')
    s.add_argument('--output', default=BASELINE)
    p = sub.add_parser('plan')
    p.add_argument('--metadata', default=f'output/{CHANNEL}-metadata.json')
    p.add_argument('--output', default=f'output/{CHANNEL}-plan.json')
    p.add_argument('--base')
    p.add_argument('--integration-metadata', default='output/firebase-metadata.json',
                   help='Firebase metadata for Sign-In combined-consumer input classification')
    p.add_argument('--online', action='store_true')
    p.add_argument('--manual', action='store_true')
    p = sub.add_parser('check-feeds')
    p.add_argument('--plan', default=f'output/{CHANNEL}-plan.json')
    p.add_argument('--output', default=f'output/{CHANNEL}-feed-check.json')
    p = sub.add_parser('prepare')
    p.add_argument('--plan', default=f'output/{CHANNEL}-plan.json')
    # These two producers write the packages of a release to a folder of their own.
    p.add_argument('--package-dir', default={'firebase': 'output/firebase13', 'signin': 'output/signin-packages'}.get(CHANNEL, 'output'))
    p.add_argument('--output', default=f'output/{CHANNEL}-candidate')
    p.add_argument('--online', action='store_true')
    p = sub.add_parser('finalize')
    p.add_argument('--package-dir', default=f'output/{CHANNEL}-candidate')
    p.add_argument('--results', required=True)
    p = sub.add_parser('collect_validation')
    p.add_argument('--results-dir', required=True)
    p.add_argument('--package-dir', default=f'output/{CHANNEL}-candidate')
    p = sub.add_parser('publish')
    p.add_argument('--package-dir', default=f'output/{CHANNEL}-candidate')
    p.add_argument('--metadata', default=f'output/{CHANNEL}-metadata.json')
    sub.add_parser('probe-feeds')
    sub.add_parser('last-validated')
    args = parser.parse_args()
    if args.command == 'snapshot':
        packages = [{k: p[k] for k in ('id', 'version', 'fingerprint')} for p in snapshot(read(args.metadata))]
        write(args.output, {'schemaVersion': 1, 'published': False, 'packages': packages})
    elif args.command == 'probe-feeds':
        # Small existing dependency exercises actual download authorization, not just the public index.
        for feed in feeds():
            data = feed.fetch({'id': 'AdamE.Google.iOS.PromisesObjC', 'version': '2.4.0.5'})
            print(f'{feed.name}: authenticated lookup succeeded ({"present" if data else "absent"})')
    elif args.command == 'last-validated':
        print(last_validated() or '')
    else:
        globals()[args.command.replace('-', '_')](args)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, urllib.error.URLError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        sys.exit(1)
