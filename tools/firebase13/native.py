#!/usr/bin/env python3
"""Validate Firebase's official archive and build packages that carry its native frameworks.

The producer verifies the pinned archive, stages each package's frameworks and resources from
it, packs them, and then runs the checks in package_inspection.py on every package.
Nothing is downloaded or built natively on a consumer's machine.

Everything here decides what a package contains, so this file is an input to each packed
package's release fingerprint. Checks on a finished package belong in package_inspection.py,
which is not.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import plistlib
import re
import shutil
import subprocess
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from generate import (ROOT, MANIFEST, GENERATED, PLATFORMS, SLICES, TOOLS, TRANSITIVE, bundle_folder, bundle_slice,
                      bundle_variant, framework_name, generate, has_consumer_targets, is_loose, link_metadata, package_platforms, platforms,
                      slices_for, switchable_file, tool_file)
from package_inspection import Archive, inspect_package

STAGE = ROOT / 'externals/firebase13'
ARCHIVES = ROOT / 'externals/firebase13-archive'
OUTPUT = ROOT / 'output/firebase13'
HANDWRITTEN = {'Firebase.Native.Pack.targets'}
MACOS_MINIMUM = "$([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)')) == 'macos'"
# How the archive's XCFramework metadata names each platform's slices, with their architectures.
SLICE_KINDS = {
    'ios': {('ios', ''): {'arm64'}, ('ios', 'simulator'): {'arm64', 'x86_64'}},
    'maccatalyst': {('ios', 'maccatalyst'): {'arm64', 'x86_64'}},
    'macos': {('macos', ''): {'arm64', 'x86_64'}},
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def validate_cake_graph(m, text):
    symbols={symbol:identity for symbol,identity in re.findall(r'Artifact\s+(\w+)\s*=\s*new Artifact\s*\("([^"]+)"',text)}
    declared={}
    for symbol,expression in re.findall(r'(\w+)\.Dependencies\s*=\s*([^;]+);',text):
        if symbol not in symbols: continue
        refs=[] if expression.strip()=='null' else re.findall(r'\b\w+_ARTIFACT\b',expression)
        require(expression.strip()=='null' or expression.strip().startswith('new [] {'), 'Unrecognized Cake dependency declaration')
        require(len(refs)==len(set(refs)), 'Duplicate Cake dependency')
        declared[symbols[symbol]]={symbols[r] for r in refs}
    bypackage={p['package']:p['id'] for p in m['packages']}
    for package in m['packages']:
        require(package['id'] in declared and declared[package['id']]=={bypackage[d] for d in package['dependencies']}, 'Cake dependency graph differs from ownership manifest: '+package['id'])
    # The release tools read a package's macOS support from its Cake declaration.
    macos={symbols[symbol] for symbol in re.findall(r'(\w+)\.MacOSMinimumSupportedVersion\s*=',text) if symbol in symbols}
    require(macos & set(bypackage.values())=={p['id'] for p in m['packages'] if 'macos' in package_platforms(p)}, 'Cake macOS declarations differ from the ownership manifest')


def validate_schema(m):
    require(m['schema'] == 1 and isinstance(m['publicationEnabled'], bool), 'publicationEnabled must be true or false')
    s = m['source']
    require(re.fullmatch(r'13\.\d+\.\d+', s['version']) and m['releaseVersion']==s['version'], 'Only pinned Firebase13 release versions are accepted')
    require(s['url'] == f"https://github.com/firebase/firebase-ios-sdk/releases/download/{s['version']}/Firebase.zip", 'Unapproved/mutable source URL')
    require(re.fullmatch(r'[a-f0-9]{64}', s['sha256']) and s['kind'] == 'Zip', 'Invalid source digest/kind')
    require(s['id'] == 'FirebaseiOSSDK-' + s['version'] and s['extractionRoot'] == 'Firebase', 'Invalid archive declaration')
    ids, ownership, destinations = set(), set(), set()
    packages = {p['package']: p for p in m['packages']}
    require(len(packages) == len(m['packages']) == 23, 'Unexpected Firebase package closure')
    for p in m['packages']:
        require(len(p['dependencies']) == len(set(p['dependencies'])), 'Duplicate manifest dependency')
        require(all(n in packages for n in p['dependencies']), 'Dependency outside Firebase closure')
        project = ET.parse(ROOT / p['project']).getroot()
        require(project.findtext('PropertyGroup/PackageId') == p['package'], 'Package owner/project mismatch')
        require(project.findtext('PropertyGroup/PackageVersion') == p['version'], 'Package version mismatch')
        require(project.findtext('PropertyGroup/TargetFrameworks') == ';'.join('net10.0-' + name for name in package_platforms(p)), 'Target frameworks differ from the platforms the manifest ships: ' + p['id'])
        require(any(n.get('Condition') == MACOS_MINIMUM for n in project.iter('SupportedOSPlatformVersion')) == ('macos' in package_platforms(p)), 'macOS minimum version must be declared exactly when macOS is targeted: ' + p['id'])
        guard=project.find("Target[@Name='_RequireVerifiedFirebase13Producer']")
        require(guard is not None and guard.get('BeforeTargets') == 'GenerateNuspec' and guard.get('Condition') == "'$(Firebase13BuildInfoPath)' == ''" and guard.find('Error') is not None, 'Verified producer pack guard required')
        # Native payloads are declared only in the generated props, so the manifest stays their one owner.
        require(not list(project.iter('NativeReference')) and not list(project.iter('BundleResource')), 'Native payloads belong in the generated props')
        require(not any(n.get('Include') == 'Xamarin.Build.Download' for n in project.iter('PackageReference')), 'Packed delivery takes no download dependency')
        imports = [n.get('Project', '').replace('\\', '/') for n in project.iter('Import')]
        require(sum(i.endswith('/native/' + p['package'] + '.props') for i in imports) == 1, 'Generated native props import required')
        references=list(project.iter('ProjectReference'))
        require(len(references)==len({n.get('Include') for n in references}), 'Duplicate project reference')
        require(any(i.endswith('Firebase.Native.Pack.targets') for i in imports), 'Exact dependency pack targets required')
        refs = {str((ROOT / p['project']).parent.joinpath(n.get('Include').replace('\\', '/')).resolve()) for n in project.iter('ProjectReference')}
        require(len(refs)==len(references), 'Duplicate resolved project reference')
        require(refs == {str((ROOT / packages[n]['project']).resolve()) for n in p['dependencies']}, 'Dependency consumption differs from ownership manifest')
        owned = [a['path'] for a in p['assets'] if a['kind'] == 'XCFramework']
        for a in p['assets']:
            require(a['id'] not in ids, 'Duplicate asset ID'); ids.add(a['id'])
            path = PurePosixPath(a['path'])
            require(not path.is_absolute() and a['path'].startswith('Firebase/') and not any(x in ('', '.', '..') for x in a['path'].split('/')) and '\\' not in a['path'] and ':' not in a['path'], 'Unsafe asset path')
            require(a['owner'] == p['id'] and a['kind'] in ('XCFramework', 'Bundle', 'Tool'), 'Invalid asset owner/kind')
            if a['kind'] == 'XCFramework':
                require(path.name not in ownership, 'Duplicate framework ownership'); ownership.add(path.name)
                require(platforms(a) and platforms(a)[0] == 'ios' and set(platforms(a)) <= set(PLATFORMS) and len(platforms(a)) == len(set(platforms(a))), 'Invalid framework platforms: ' + a['id'])
                require(all(name in platforms(a) and replaced and set(replaced) <= set(a['metadata']) for name, replaced in a.get('platformMetadata', {}).items()), 'Platform metadata must replace existing metadata on a platform the framework ships for: ' + a['id'])
            if 'symbols' in a:
                require(a['kind'] == 'XCFramework' and not is_loose(a) and a['symbols'] and all(isinstance(s, str) and re.fullmatch(r'[A-Za-z_]\w*', s) for s in a['symbols']) and len(a['symbols']) == len(set(a['symbols'])), 'Kept symbols must be names in an always-linked framework: ' + a['id'])
            if a['kind'] == 'Bundle':
                key = (a['logical'], a.get('condition'))
                require(key not in destinations, 'Duplicate logical bundle'); destinations.add(key)
                require(any(a['path'].startswith(o + '/') for o in owned) and bundle_slice(a) in SLICES and path.name == a['logical'], 'Bundle outside a framework slice this package owns: ' + a['id'])
                require(a.get('condition'), 'Bundle needs the build condition that selects its slice: ' + a['id'])
            if a['kind'] == 'Tool':
                require(re.fullmatch(r'[a-f0-9]{64}', a.get('sha256', '')), 'Tool digest required: ' + a['id'])
    # The upload targets are written by hand; hold them to the manifest's tool and to where it is packed.
    upload = ET.parse(ROOT / 'source/Firebase/Crashlytics/Crashlytics.targets')
    tool = next(a for p in m['packages'] for a in p['assets'] if a['kind'] == 'Tool' and a['path'].endswith('/' + upload.findtext('.//_FirebaseScriptName')))
    require(upload.findtext('.//_FirebaseCrashlyticsScriptSha256') == tool['sha256'], 'Crashlytics upload targets pin a different tool digest than the manifest')
    require(upload.findtext('.//_FirebaseCrashlyticsSDKBaseFolder') == '$(MSBuildThisFileDirectory)' + TOOLS, 'Crashlytics upload targets look for the tool outside the packed folder')
    validate_cake_graph(m,(ROOT/'components.cake').read_text())
    generated = generate(m)
    for name, content in generated.items():
        path = GENERATED / name
        require(path.exists() and path.read_text() == content, 'Stale generated file: ' + name)
    present = {f.name for f in GENERATED.iterdir() if f.suffix in ('.props', '.targets')}
    require(present == set(generated) | HANDWRITTEN, 'Unexpected MSBuild files beside the generated ones: ' + ', '.join(sorted(present ^ (set(generated) | HANDWRITTEN))))
    return packages


def archive_validate(m, archive):
    require(digest(archive) == m['source']['sha256'], 'Archive SHA-256 mismatch')
    # Reject unsafe paths and links before anything is extracted for staging.
    from archive_safety import preflight
    preflight(archive)
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        require(z.read('Firebase/NOTICES') == (ROOT/'source/Firebase/native/UPSTREAM-NOTICES.txt').read_bytes(), 'Upstream notices differ from archive')
        tagged=(ROOT/'tests/fixtures/firebase13'/m['releaseVersion']/'Package.swift').read_text()
        require('let firebaseVersion = "'+m['releaseVersion']+'"' in tagged, 'Tagged Package.swift version mismatch')
        require(z.read('Firebase/METADATA.md') == (ROOT / 'tests/fixtures/firebase13' / m['releaseVersion'] / 'METADATA.md').read_bytes(), 'METADATA differs from committed fixture')
        for p in m['packages']:
            for a in p['assets']:
                require(a['path'] in names or any(n.startswith(a['path'] + '/') for n in names), 'Missing payload: ' + a['id'])
                if a['kind'] == 'Tool':
                    require(hashlib.sha256(z.read(a['path'])).hexdigest() == a['sha256'], 'Tool digest mismatch')
                if a['kind'] == 'Bundle':
                    prefix = a['path'].split('.xcframework/')[0] + '.xcframework/'
                    copies = sorted({n[:n.index('.bundle/')+7] for n in names if n.startswith(prefix) and '/' + a['logical'] + '/' in n})
                    def resources(bundle):
                        start = bundle + '/'
                        result={}
                        for n in names:
                            if not n.startswith(start) or n.endswith('/'):
                                continue
                            relative=n[len(start):]
                            if relative in ('Info.plist','Contents/Info.plist'):
                                continue
                            relative=relative.removeprefix('Contents/Resources/')
                            result[relative]=hashlib.sha256(z.read(n)).hexdigest()
                        return result
                    # Bundle Info.plist contains SDK-specific build metadata; use each actual slice.
                    for copy in copies:
                        if any('/' + slice + '/' in copy for slice in SLICES):
                            require(a['logical'] == 'InAppMessagingDisplayResources.bundle' or resources(copy) == resources(a['path']), 'Resource payload differs across supported slices: ' + copy)
                if a['kind'] != 'XCFramework':
                    continue
                info = plistlib.loads(z.read(a['path'] + '/Info.plist'))
                libs = info['AvailableLibraries']
                slices = {(x['SupportedPlatform'], x.get('SupportedPlatformVariant', '')):set(x['SupportedArchitectures']) for x in libs}
                expected = {kind: architectures for platform in platforms(a) for kind, architectures in SLICE_KINDS[platform].items()}
                require(all(slices.get(k) == v for k,v in expected.items()), 'Missing/unexpected supported slices: ' + a['id'])
                left_out = {kind for platform in PLATFORMS if platform not in platforms(a) for kind in SLICE_KINDS[platform]}
                require(not left_out & set(slices), 'The archive has a slice for a platform the manifest leaves out: ' + a['id'])
                require({x['LibraryIdentifier'] for x in libs if (x['SupportedPlatform'], x.get('SupportedPlatformVariant','')) in expected} == {s for platform in platforms(a) for s in slices_for(platform)}, 'Unexpected slice names: ' + a['id'])
                for lib in libs:
                    if (lib['SupportedPlatform'], lib.get('SupportedPlatformVariant','')) not in expected:
                        continue
                    prefix=a['path']+'/'+lib['LibraryIdentifier']+'/'+lib['LibraryPath']
                    paths=[prefix+'/Info.plist',prefix+'/Versions/A/Resources/Info.plist']
                    actual=None
                    for path in paths:
                        if path in names:
                            try: actual=plistlib.loads(z.read(path)).get('CFBundleShortVersionString')
                            except plistlib.InvalidFileException: continue
                            if actual: break
                    require(actual == a['binaryVersion'], 'Unexpected binary version: '+prefix)
                # Compare complete product copies except their detached XCFramework signatures.
                # Google signs identical payloads separately; the full archive digest pins signatures too.
                basename = PurePosixPath(a['path']).name
                copies = sorted({n.split(basename + '/',1)[0] + basename for n in names if '/' + basename + '/' in n})
                def fingerprints(prefix):
                    start = prefix + '/'
                    return {n[len(start):]: hashlib.sha256(z.read(n)).hexdigest() for n in names if n.startswith(start) and not n.endswith('/') and not n[len(start):].startswith('_CodeSignature/')}
                canonical = fingerprints(a['path'])
                for copy in copies:
                    require(fingerprints(copy) == canonical, 'Conflicting framework product copies: ' + copy)
        supported = {PurePosixPath(a['path']).name for p in m['packages'] for a in p['assets'] if a['kind'] == 'XCFramework'}
        metadata = z.read('Firebase/METADATA.md').decode()
        sections = re.split(r'^## ', metadata, flags=re.M)
        for section in sections:
            product = section.splitlines()[0] if section.splitlines() else ''
            if product.split(' ')[0] not in {PurePosixPath(a['path']).stem for p in m['packages'] for a in p['assets'] if a['kind']=='XCFramework' and a['path'].split('/')[1].startswith('Firebase')}:
                continue
            require(set(re.findall(r'^- (\S+\.xcframework)$', section, re.M)) <= supported, 'Unowned framework in supported product: ' + product)
    print('PASS official archive: digest, paths/links, metadata, slices, ownership, duplicate frameworks and tools')


def acquire(m, archive, cache):
    """Return the pinned official archive, downloading it to the producer cache when absent."""
    if archive:
        return archive
    source = m['source']
    path = cache / (source['id'] + '.zip')
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.name + '.partial')
        print('Downloading', source['url'], flush=True)
        with urllib.request.urlopen(source['url'], timeout=120) as response, open(partial, 'wb') as output:
            shutil.copyfileobj(response, output, 1024 * 1024)
        require(digest(partial) == source['sha256'], 'Downloaded archive SHA-256 mismatch')
        partial.replace(path)
    return path


def trim_xcframework(path, keep):
    """Keep the named slices. Google's outer signature covers every slice, so it cannot be kept."""
    info_path = path / 'Info.plist'
    info = plistlib.loads(info_path.read_bytes())
    kept = [library for library in info['AvailableLibraries'] if library['LibraryIdentifier'] in keep]
    require({library['LibraryIdentifier'] for library in kept} == set(keep), 'Slice missing from framework: ' + path.name)
    for library in info['AvailableLibraries']:
        if library not in kept:
            shutil.rmtree(path / library['LibraryIdentifier'])
    info['AvailableLibraries'] = kept
    info_path.write_bytes(plistlib.dumps(info))
    shutil.rmtree(path / '_CodeSignature', ignore_errors=True)


def stage(selected, archive):
    """Copy each package's payload out of the validated archive into the layout the generated props pack."""
    scratch = STAGE / '_extract'
    shutil.rmtree(scratch, ignore_errors=True)  # An interrupted run must not leak files into this one.
    try:
        stage_packages(selected, archive, scratch)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    print('PASS staged', len(selected), 'packages in', STAGE)


def stage_packages(selected, archive, scratch):
    for package in selected:
        home = STAGE / package['package']
        if home.exists():
            shutil.rmtree(home)
        home.mkdir(parents=True)
        for asset in package['assets']:
            # unzip keeps the symbolic links of the versioned Mac Catalyst frameworks.
            pattern = asset['path'] if asset['kind'] == 'Tool' else asset['path'] + '/*'
            if asset['kind'] != 'Bundle':  # Bundles arrive with the framework that contains them.
                scratch.mkdir(parents=True, exist_ok=True)
                subprocess.run(['unzip', '-q', '-o', str(archive), pattern, '-d', str(scratch)], check=True)
        for asset in package['assets']:
            source = scratch / asset['path']
            if asset['kind'] == 'XCFramework':
                for platform in platforms(asset):
                    parent = home / 'frameworks' / platform
                    parent.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(source, parent / source.name, symlinks=True)
                    trim_xcframework(parent / source.name, slices_for(platform))
                    if is_loose(asset):
                        # A NuGet cannot hold links as plain files; the SDK accepts a zipped XCFramework.
                        packed = home / 'build' / switchable_file(asset, platform)
                        packed.parent.mkdir(parents=True, exist_ok=True)
                        subprocess.run(['zip', '-q', '-r', '-y', '-X', str(packed), source.name], cwd=parent, check=True)
            elif asset['kind'] == 'Bundle':
                shutil.copytree(source, home / 'build' / bundle_folder(asset))
            else:
                require(digest(source) == asset['sha256'], 'Tool digest mismatch: ' + asset['id'])
                (home / 'build' / TOOLS).mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, home / 'build' / tool_file(asset))


def staged_framework(package, asset, platform='ios'):
    """Where stage() put one platform's copy of a framework; used by the audit and symbol checks."""
    return STAGE / package['package'] / 'frameworks' / platform / framework_name(asset)


def order(packages, names):
    byid={p['id']:p for p in packages.values()}
    selected=list(byid) if not names else names.replace('Google.GoogleAppMeasurement','Google.AppMeasurement').split(',')
    require(all(n in byid for n in selected), 'Only Firebase and its declared native dependencies are supported here')
    done, visiting, result=set(),set(),[]
    def visit(key):
        if key in done:return
        require(key not in visiting, 'Dependency cycle');visiting.add(key)
        p=byid[key]
        for dep in p['dependencies']:visit(packages[dep]['id'])
        visiting.remove(key);done.add(key);result.append(p)
    for key in selected:visit(key)
    return result


def nupkg(p):
    return OUTPUT / (p['package'] + '.' + p['version'].removesuffix('.0') + '.nupkg')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['native-assets-validate','archive-validate','release-check','externals','nuget','libs','packages-validate'])
    parser.add_argument('--names', default='')
    parser.add_argument('--archive', type=Path, help='The pinned official ZIP; downloaded to --cache when omitted')
    parser.add_argument('--cache', type=Path, default=ARCHIVES, help='Where the producer keeps the downloaded archive')
    args=parser.parse_args()
    m=json.loads(MANIFEST.read_text());packages=validate_schema(m)
    selected=order(packages,args.names)
    if args.command=='archive-validate':require(args.archive is not None,'--archive is required')
    if args.command!='native-assets-validate':
        archive=acquire(m,args.archive,args.cache.resolve())
        archive_validate(m,archive)
    if args.command in ('externals','nuget','libs'):
        stage(selected,archive)
    if args.command in ('nuget','libs'):
        OUTPUT.mkdir(parents=True,exist_ok=True)
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()
        info=ROOT/'output/firebase13-build-info.cs'
        import os
        info.write_text((ROOT/'source/AssemblyInfo.cs').read_text().replace('{BUILD_COMMIT}',commit).replace('{BUILD_NUMBER}',os.environ.get('GITHUB_RUN_NUMBER','LOCAL')).replace('{BUILD_TIMESTAMP}',datetime.now(timezone.utc).isoformat()))
        for p in selected:
            command=['dotnet',('pack' if args.command=='nuget' else 'build'),str(ROOT/p['project']),'-c','Release']
            if args.command=='nuget':command+=['-o',str(OUTPUT)]
            command+=['-p:UseSharedCompilation=false','-p:RepositoryCommit='+commit,'-p:Firebase13BuildInfoPath='+str(info)]
            subprocess.run(command,cwd=ROOT,check=True)
    if args.command=='packages-validate' and not args.names:
        require({p.name for p in OUTPUT.glob('*.nupkg')} == {nupkg(p).name for p in selected}, 'Missing/extra packages in Firebase output')
    if args.command in ('nuget','packages-validate'):
        official=Archive(archive)
        for p in selected:inspect_package(nupkg(p),p,m,official)
    print('PASS',args.command,':',len(selected),'packages; publication','enabled' if m['publicationEnabled'] else 'disabled')


if __name__=='__main__':
    main()
