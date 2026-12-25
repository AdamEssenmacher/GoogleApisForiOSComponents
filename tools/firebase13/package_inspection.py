"""Checks on a finished package: its contents against the ownership manifest and the official archive.

Nothing here changes what a package contains. The producer, native.py, runs these checks
after packing and for its packages-validate command. Keeping them apart from it means a
check can change without changing any package's release fingerprint.
"""
import hashlib
import plistlib
import posixpath
import re
import stat
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from generate import (ROOT, TRANSITIVE, bundle_folder, framework_name, generate, has_consumer_targets, is_loose, link_metadata,
                      package_platforms, platforms, slices_for, switchable_file, tool_file)

NUGET_ORG_LIMIT = 250 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Archive:
    """The validated archive, read through its own symbolic links."""

    def __init__(self, path):
        self.zip = zipfile.ZipFile(path)
        self.entries = {i.filename.rstrip('/'): i for i in self.zip.infolist()}
        self.links = {n: self.zip.read(i).decode() for n, i in self.entries.items() if stat.S_ISLNK(i.external_attr >> 16)}

    def resolve(self, name):
        parts = name.split('/')
        for _ in range(32):
            for end in range(1, len(parts) + 1):
                prefix = '/'.join(parts[:end])
                if prefix in self.links:
                    target = posixpath.normpath(posixpath.join(posixpath.dirname(prefix), self.links[prefix]))
                    parts = target.split('/') + parts[end:]
                    break
            else:
                return '/'.join(parts)
        raise ValueError('Unresolvable archive link: ' + name)

    def content(self, name):
        resolved = self.resolve(name)
        require(resolved in self.entries and not self.entries[resolved].is_dir(), 'Not a file in the official archive: ' + name)
        return hashlib.sha256(self.zip.read(self.entries[resolved])).hexdigest()

    def tree(self, prefix):
        """Relative names of the files and links under a folder."""
        start = prefix + '/'
        return {n[len(start):] for n, i in self.entries.items() if n.startswith(start) and not i.is_dir()}


def inspect_dependencies(nuspec, p, m, frameworks):
    deps = [n for n in nuspec.iter() if n.tag.split('}')[-1]=='dependency']
    def version(v):
        parts=v.split('.')
        while len(parts)>3 and parts[-1]=='0':parts.pop()
        return '.'.join(parts)
    def value(tag):
        return next(n.text for n in nuspec.iter() if n.tag.split('}')[-1] == tag)
    require(value('id') == p['package'] and version(value('version')) == version(p['version']), 'NuGet identity/version mismatch')
    require({n.get('id') for n in deps} == set(p['dependencies']), 'Unexpected package dependency closure')
    versions={n['package']:version(n['version']) for n in m['packages']}
    require(all(n.get('version')=='['+versions[n.get('id')]+']' for n in deps), 'Native dependency must have an exact bounded version')
    groups=[n for n in nuspec.iter() if n.tag.split('}')[-1]=='group']
    # NuGet reads dependencies per target framework: an assembly whose framework has no group of
    # exactly that name, platform version included, restores with none of them.
    require(sorted(n.get('targetFramework','') for n in groups)==sorted(frameworks), 'Dependency groups differ from the target frameworks the package ships')
    for group in groups:
        declared=[n.get('id') for n in group if n.tag.split('}')[-1]=='dependency']
        require(len(declared)==len(set(declared)) and set(declared)==set(p['dependencies']), 'Missing/duplicate dependency in target framework group')


# Files a package may hold at its root besides its nuspec and icon, and the entries NuGet adds when packing.
PACKAGE_DOCUMENTS = {'[Content_Types].xml', 'License.md', 'NUGET_README.md', 'THIRD-PARTY-NOTICES.txt', 'UPSTREAM-NOTICES.txt', 'readme.txt'}
NUGET_METADATA = re.compile(r'_rels/\.rels|package/services/metadata/core-properties/[^/]+\.psmdcp')


def own_build_files(p):
    """Build files a project writes by hand and packs itself, by package path: Crashlytics' symbol upload."""
    project = ROOT/p['project']; files = {}
    for node in ET.parse(project).iter('None'):
        destination = (node.get('PackagePath') or '').replace('\\', '/')
        include = node.get('Include') or ''
        if node.get('Pack', '').lower() == 'true' and destination.startswith(('build/', 'buildTransitive/')) and '$(' not in include and '*' not in include:
            files[destination] = project.parent/include.replace('\\', '/')
    return files


def inspect_package(path, p, m, archive):
    """Check a package against the manifest, and every native file in it against the archive.

    Native files are allowed in two places only: the per-platform sidecar beside each assembly
    and the build/ folder. Anything else in the package has to be on the short list below.
    """
    require(path.stat().st_size < NUGET_ORG_LIMIT, 'Package exceeds the nuget.org size limit: ' + path.name)
    generated = generate(m)
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as scratch:
        names = [n for n in z.namelist() if not n.endswith('/')]
        assembly = ET.parse(ROOT/p['project']).findtext('PropertyGroup/AssemblyName')
        frameworks = {n.split('/')[1] for n in names if n.startswith('lib/') and n.endswith('/' + assembly + '.dll')}
        require(not any('Podfile' in n or '.podspec' in n or 'Xamarin.Build.Download' in n for n in names), 'CocoaPods or download remnant in NuGet: ' + p['package'])
        require(z.read('UPSTREAM-NOTICES.txt') == (ROOT/'source/Firebase/native/UPSTREAM-NOTICES.txt').read_bytes(), 'Missing/upstream notices differ')
        # Besides build/, a package holds its assemblies with their sidecars, the documents named
        # below, and the entries NuGet writes itself. Nothing else is compared with the archive, so
        # nothing else may be there.
        nuspecs = [n for n in names if '/' not in n and n.endswith('.nuspec')]
        require(len(nuspecs) == 1, 'Expected one nuspec at the package root: ' + p['package'])
        nuspec = ET.fromstring(z.read(nuspecs[0]))
        icon = next((n.text for n in nuspec.iter() if n.tag.split('}')[-1] == 'icon'), None)
        documents = PACKAGE_DOCUMENTS | {nuspecs[0]} | ({icon} if icon and icon.endswith('.png') else set())
        libraries = re.compile(r'lib/net10\.0-(?:' + '|'.join(package_platforms(p)) + r')[0-9.]*/' + re.escape(assembly) + r'\.(?:dll|xml|resources\.zip)')
        stray = [n for n in names if not n.startswith(('build/', 'buildTransitive/')) and n not in documents
                 and not NUGET_METADATA.fullmatch(n) and not libraries.fullmatch(n)]
        require(not stray, 'Unexpected package entry: ' + ', '.join(stray[:5]))
        inspect_dependencies(nuspec, p, m, frameworks)

        def inspect_frameworks(container, expected, platform, where):
            """A zip of XCFrameworks holds exactly the expected ones, trimmed to one platform, unaltered."""
            entries = {i.filename: i for i in container.infolist() if not i.is_dir() and '.xcframework/' in i.filename}
            other = {i.filename for i in container.infolist() if not i.is_dir()} - set(entries)
            if where == 'sidecar':
                # The Apple SDK links a sidecar's frameworks from the manifest it writes beside them:
                # without an entry there, a framework is in the package but never linked.
                require('manifest' in other, 'Missing binding manifest in sidecar')
                other.remove('manifest')
                references = {n.get('Name'): n for n in ET.fromstring(container.read('manifest')).findall('NativeReference')}
                require(set(references) == set(expected), 'Binding manifest does not reference the sidecar\'s frameworks: ' + ', '.join(sorted(set(references) ^ set(expected))[:5]))
                for name, asset in expected.items():
                    for key, value in link_metadata(asset, platform).items():
                        actual = references[name].findtext(key) or ''
                        if value.lower() in ('true', 'false'):
                            value, actual = value.lower(), actual.lower()
                        require(value.split() == actual.split(), 'Binding manifest link settings differ from the ownership manifest: ' + name + ' ' + key)
            require(not other, 'Unexpected entries in ' + where + ': ' + ', '.join(sorted(other)[:5]))
            require({n.split('/', 1)[0] for n in entries} == set(expected), 'Frameworks differ from manifest ownership: ' + where)
            for name, asset in expected.items():
                info = plistlib.loads(container.read(name + '/Info.plist'))
                require({x['LibraryIdentifier'] for x in info['AvailableLibraries']} == set(slices_for(platform)), 'Unexpected slices in ' + where + ': ' + name)
                official_libraries = plistlib.loads(archive.zip.read(archive.entries[asset['path'] + '/Info.plist']))['AvailableLibraries']
                require(info['AvailableLibraries'] == [x for x in official_libraries if x['LibraryIdentifier'] in slices_for(platform)], 'XCFramework metadata differs from the official archive: ' + name)
                shipped = {n[len(name) + 1:]: i for n, i in entries.items() if n.startswith(name + '/') and n != name + '/Info.plist'}
                official = {r for r in archive.tree(asset['path']) if r.split('/', 1)[0] in slices_for(platform)}
                require(set(shipped) == official, 'Framework files differ from the official archive: ' + name)
                for relative, entry in shipped.items():
                    source = asset['path'] + '/' + relative
                    if stat.S_ISLNK(entry.external_attr >> 16):
                        require(archive.links.get(source) == container.read(entry).decode(), 'Altered link: ' + source)
                    else:
                        require(hashlib.sha256(container.read(entry)).hexdigest() == archive.content(source), 'Altered native file: ' + source)

        # Frameworks that are always linked: one sidecar per platform, holding only that platform's slices.
        for platform in package_platforms(p):
            folders = sorted({n.rsplit('/', 1)[0] for n in names if n.startswith('lib/net10.0-'+platform) and n.endswith('/'+assembly+'.dll')})
            require(folders, 'Missing managed platform assembly: ' + platform)
            expected = {framework_name(a): a for a in p['assets'] if a['kind'] == 'XCFramework' and not is_loose(a) and platform in platforms(a)}
            sidecars = sorted(n for n in names if n.startswith('lib/net10.0-' + platform) and n.endswith('.resources.zip'))
            # A build reads the sidecar from the folder of the assembly it resolved, and from nowhere else.
            require(sidecars == ([f + '/' + assembly + '.resources.zip' for f in folders] if expected else []), 'Native sidecar is not beside its managed assembly for ' + platform + ': ' + p['package'])
            for sidecar in sidecars:
                with zipfile.ZipFile(z.extract(sidecar, scratch)) as resources:
                    inspect_frameworks(resources, expected, platform, 'sidecar')

        # Everything an application build adds itself ships under build/: zipped switchable
        # frameworks, and resource bundles and tools as plain files.
        files, switchable = {}, {}
        for asset in p['assets']:
            if is_loose(asset):
                for platform in platforms(asset):
                    switchable['build/' + switchable_file(asset, platform)] = (asset, platform)
            elif asset['kind'] == 'Bundle':
                for relative in archive.tree(asset['path']):
                    files['build/' + bundle_folder(asset) + '/' + relative] = asset['path'] + '/' + relative
            elif asset['kind'] == 'Tool':
                files['build/' + tool_file(asset)] = asset['path']
        # Anything below the top of build/ is payload; the MSBuild files sit directly in it.
        native = {n for n in names if n.startswith(('build/', 'buildTransitive/')) and n.count('/') > 1}
        require(native == set(files) | set(switchable), 'Native files differ from the manifest: ' + ', '.join(sorted(native ^ (set(files) | set(switchable)))[:5]))
        for name, source in files.items():
            require(hashlib.sha256(z.read(name)).hexdigest() == archive.content(source), 'Altered native file: ' + name)
        for name, (asset, platform) in switchable.items():
            with zipfile.ZipFile(z.extract(name, scratch)) as framework:
                inspect_frameworks(framework, {framework_name(asset): asset}, platform, name)

        targets = {n for n in names if n.startswith(('build/', 'buildTransitive/')) and n not in native}
        allowed = set()
        if has_consumer_targets(p):
            require(z.read('build/' + p['package'] + '.targets').decode() == generated[p['package'] + '.targets'], 'Missing/stale delivery target')
            require(z.read('buildTransitive/' + p['package'] + '.targets').decode() == generated[TRANSITIVE], 'Missing/stale transitive target')
            allowed = {'build/' + p['package'] + '.targets', 'buildTransitive/' + p['package'] + '.targets'}
        own = own_build_files(p)
        require(targets == allowed | set(own), 'Unexpected build files in NuGet: ' + ', '.join(sorted(targets ^ (allowed | set(own)))))
        for name, source in own.items():
            # An emptied file still imports cleanly, so the build it was meant to change just stops happening.
            require(z.read(name) == source.read_bytes(), 'Build file differs from its source: ' + name)
    print(f'PASS packed package: {path.name} ({path.stat().st_size / 1e6:.1f} MB)')
