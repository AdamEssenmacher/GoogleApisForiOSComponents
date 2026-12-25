#!/usr/bin/env python3
"""Generate the MSBuild files that pack and deliver Firebase native assets, from the ownership manifest.

Written to source/Firebase/native/:

  <PackageId>.props    Imported by the binding project. Its frameworks become NativeReference items,
                       one trimmed copy per target platform, so each target framework's native sidecar
                       carries only its own slices. Everything else the package ships is packed from
                       the staged build/ folder.
  <PackageId>.targets  Shipped as build/<PackageId>.targets, only for packages with assets that an
                       application build has to add itself: resource bundles (static frameworks do
                       not carry theirs into the app), frameworks behind a consumer switch (shipped
                       as zipped XCFrameworks, which keep their links and short package paths),
                       tools, and native symbols a binding looks up by name at run time (the app
                       exports only the symbols its build is told to keep).
  Firebase.Native.Transitive.targets
                       Shipped as buildTransitive/<PackageId>.targets; imports the build/ copy so
                       paths relative to it resolve the same way for transitive references.
"""
import json
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / 'source/Firebase/native-assets.json'
GENERATED = ROOT / 'source/Firebase/native'
ACTIVE = "'$(IsBindingProject)' != 'true' And '$(DesignTimeBuild)' != 'true' And '$(IsCrossTargetingBuild)' != 'true' And ({platforms}) And ('$(OutputType)' != 'Library' Or '$(IsAppExtension)' == 'True')"
TRANSITIVE = 'Firebase.Native.Transitive.targets'

# XCFramework slice -> (target platform, resource variant).
SLICES = {
    'ios-arm64': ('ios', 'device'),
    'ios-arm64_x86_64-simulator': ('ios', 'simulator'),
    'ios-arm64_x86_64-maccatalyst': ('maccatalyst', 'catalyst'),
    'macos-arm64_x86_64': ('macos', 'macos'),
}
PLATFORMS = ('ios', 'maccatalyst', 'macos')


def slices_for(platform):
    """The XCFramework slices a platform's copy of a framework keeps."""
    return [name for name, (owner, _) in SLICES.items() if owner == platform]


def platforms(asset):
    """The platforms a framework ships for: all of them unless the archive lacks a slice."""
    return asset.get('platforms', list(PLATFORMS))


def package_platforms(package):
    """A package targets every platform one of its frameworks ships for."""
    shipped = {name for asset in package['assets'] if asset['kind'] == 'XCFramework' for name in platforms(asset)}
    return [name for name in PLATFORMS if name in shipped]


def is_loose(asset):
    """A framework behind a consumer property cannot live in the sidecar, which is always linked.

    It ships zipped under build/ (see switchable_file) and the application build references that
    file only when the property allows it.
    """
    return asset['kind'] == 'XCFramework' and bool(asset.get('condition'))


def framework_name(asset):
    return PurePosixPath(asset['path']).name


def bundle_slice(asset):
    return asset['path'].split('.xcframework/', 1)[1].split('/', 1)[0]


def bundle_variant(asset):
    return SLICES[bundle_slice(asset)][1]


# Where each kind of asset sits below a package's build/ folder. Staging, the generated targets
# and package inspection all take the location from here, so they cannot drift apart.
TOOLS = 'tools/'


def bundle_folder(asset):
    return 'bundles/' + bundle_variant(asset) + '/' + asset['logical']


def switchable_file(asset, platform):
    return 'frameworks/' + platform + '/' + framework_name(asset) + '.zip'


def tool_file(asset):
    return TOOLS + PurePosixPath(asset['path']).name


def has_consumer_targets(package):
    return any(a['kind'] in ('Bundle', 'Tool') or is_loose(a) or a.get('symbols') for a in package['assets'])


def platform_condition(names, variable):
    return ' Or '.join("'" + variable + "' == '" + name + "'" for name in names)


def link_metadata(asset, platform):
    """The link settings one platform ends up with."""
    return {**asset['metadata'], **asset.get('platformMetadata', {}).get(platform, {})}


def add_metadata(item, asset, variable):
    """Link metadata, then what a platform links differently (AppKit where iOS links UIKit)."""
    for key, value in asset['metadata'].items():
        ET.SubElement(item, key).text = value
    for platform, replaced in asset.get('platformMetadata', {}).items():
        for key, value in replaced.items():
            ET.SubElement(item, key, Condition=platform_condition([platform], variable)).text = value


def xml(root):
    ET.indent(root, space='  ')
    return ET.tostring(root, encoding='unicode') + '\n'


def producer_props(package, source):
    name = package['package']
    root = ET.Element('Project')
    # Naming the archive here makes a re-pinned archive a visible change to every package's inputs.
    root.append(ET.Comment(' Generated by tools/firebase13/generate.py. Payload: ' + source['id'] + ', SHA-256 ' + source['sha256'] + '. '))
    properties = ET.SubElement(root, 'PropertyGroup')
    ET.SubElement(properties, 'Firebase13NativeRoot', Condition="'$(Firebase13NativeRoot)' == ''").text = '$(MSBuildThisFileDirectory)../../../externals/firebase13/'
    ET.SubElement(properties, '_FirebaseNativePlatform').text = "$([MSBuild]::GetTargetPlatformIdentifier('$(TargetFramework)'))"
    group = ET.SubElement(root, 'ItemGroup')
    for asset in package['assets']:
        if asset['kind'] != 'XCFramework' or is_loose(asset):
            continue
        item = ET.SubElement(group, 'NativeReference',
                             Include='$(Firebase13NativeRoot)' + name + '/frameworks/$(_FirebaseNativePlatform)/' + framework_name(asset),
                             Condition=platform_condition(platforms(asset), '$(_FirebaseNativePlatform)'))
        add_metadata(item, asset, '$(_FirebaseNativePlatform)')
    if has_consumer_targets(package):
        packed = ET.SubElement(root, 'ItemGroup')
        # NuGet keeps each file's folder below a directory PackagePath, and an extensionless file
        # (a framework binary, a tool) keeps its own name there instead of being taken for a folder.
        ET.SubElement(packed, 'None', Include='$(Firebase13NativeRoot)' + name + '/build/**/*', Pack='True', PackagePath='build/')
        ET.SubElement(packed, 'None', Include='$(MSBuildThisFileDirectory)' + name + '.targets', Pack='True', PackagePath='build/' + name + '.targets')
        ET.SubElement(packed, 'None', Include='$(MSBuildThisFileDirectory)' + TRANSITIVE, Pack='True', PackagePath='buildTransitive/' + name + '.targets')
    return xml(root)


def consumer_targets(package):
    root = ET.Element('Project')
    target = ET.SubElement(root, 'Target', Name='_FirebaseNative_' + package['package'].replace('.', '_'),
                           BeforeTargets='_BeforeCoreCompileInterfaceDefinitions',
                           Condition=ACTIVE.format(platforms=platform_condition(package_platforms(package), '$(TargetPlatformIdentifier)')))
    for asset in package['assets']:
        if is_loose(asset):
            condition = asset['condition']
            if platforms(asset) != package_platforms(package):
                condition = '(' + platform_condition(platforms(asset), '$(TargetPlatformIdentifier)') + ') And ' + condition
            group = ET.SubElement(target, 'ItemGroup', Condition=condition)
            # The identifier keeps the casing of the consumer's target framework ("net10.0-iOS" gives
            # "iOS"), and the folder is lower case: on a case-sensitive volume only that spelling exists.
            item = ET.SubElement(group, 'NativeReference',
                                 Include='$(MSBuildThisFileDirectory)' + switchable_file(asset, '$(TargetPlatformIdentifier.ToLowerInvariant())'))
            add_metadata(item, asset, '$(TargetPlatformIdentifier)')
        elif asset['kind'] == 'Bundle':
            item_name = '_FirebaseBundle_' + ''.join(c if c.isalnum() else '_' for c in asset['id'])
            group = ET.SubElement(target, 'ItemGroup', Condition=asset['condition'])
            ET.SubElement(group, item_name,
                          Include='$(MSBuildThisFileDirectory)' + bundle_folder(asset) + '/**/*')
            resource = ET.SubElement(group, 'BundleResource', Include='@(' + item_name + ')')
            ET.SubElement(resource, 'LogicalName').text = asset['logical'] + '/%(' + item_name + '.RecursiveDir)%(' + item_name + '.Filename)%(' + item_name + '.Extension)'
        if asset.get('symbols'):
            # A static framework's symbol is only found by name at run time if the app links and exports it.
            group = ET.SubElement(target, 'ItemGroup')
            if platforms(asset) != package_platforms(package):
                group.set('Condition', platform_condition(platforms(asset), '$(TargetPlatformIdentifier)'))
            for symbol in asset['symbols']:
                ET.SubElement(group, 'ReferenceNativeSymbol', Include=symbol, SymbolType='Field')
    if package['id'] == 'Firebase.Crashlytics':
        ET.SubElement(root, 'Import', Project='$(MSBuildThisFileDirectory)Firebase.Crashlytics.Upload.targets')
    return xml(root)


def generate(manifest):
    transitive = ET.Element('Project')
    ET.SubElement(transitive, 'Import', Project='$(MSBuildThisFileDirectory)../build/$(MSBuildThisFile)')
    outputs = {TRANSITIVE: xml(transitive)}
    for package in manifest['packages']:
        outputs[package['package'] + '.props'] = producer_props(package, manifest['source'])
        if has_consumer_targets(package):
            outputs[package['package'] + '.targets'] = consumer_targets(package)
    return outputs


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    for name, content in generate(json.loads(MANIFEST.read_text())).items():
        path = GENERATED / name
        if args.check:
            if not path.exists() or path.read_text() != content:
                raise SystemExit('Stale generated file: ' + str(path))
        else:
            path.write_text(content)
