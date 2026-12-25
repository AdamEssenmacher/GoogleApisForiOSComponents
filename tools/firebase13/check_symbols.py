#!/usr/bin/env python3
"""Check every explicitly named Firebase Objective-C binding class against native exports.

This catches class renames that package layout checks cannot detect. It also checks the native
symbols a binding looks up by name at run time: each has to be declared in the ownership manifest,
which makes the application build keep it, and exported by its framework on every platform. It
does not establish selector coverage, authentication behavior, or service correctness.
"""
import json
from pathlib import Path
import plistlib
import re
import subprocess
from generate import ROOT, package_platforms, platforms
from native import staged_framework


def main():
    manifest = json.loads((ROOT / 'source/Firebase/native-assets.json').read_text())
    exports = {}
    binaries = []
    architecture_checks = 0
    for package in manifest['packages']:
        for asset in package['assets']:
            if asset['kind'] != 'XCFramework':
                continue
            for platform in platforms(asset):
                framework = staged_framework(package, asset, platform)
                if not framework.exists():
                    raise ValueError('Stage the verified Firebase archive before native-symbol validation: ' + str(framework))
                info = plistlib.loads((framework / 'Info.plist').read_bytes())
                for lib in info['AvailableLibraries']:
                    binary = framework / lib['LibraryIdentifier'] / lib['LibraryPath'] / framework.stem
                    architectures = subprocess.check_output(['xcrun', 'lipo', '-archs', str(binary)]).decode().split()
                    if set(architectures) != set(lib['SupportedArchitectures']):
                        raise ValueError('Mach-O architectures differ from XCFramework metadata: ' + str(binary))
                    architecture_checks += 1
                    # One slice per platform is enough for class names: the device slice on iOS.
                    if 'simulator' not in lib['LibraryIdentifier']:
                        binaries.append((platform, binary, asset))
    failures = []
    kept = 0
    for platform, binary, asset in binaries:
        result = subprocess.run(['xcrun', 'nm', '-arch', 'arm64', '-gU', str(binary)], check=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        exports.setdefault(platform, set()).update(re.findall(r'_OBJC_CLASS_\$_(\w+)', result.stdout))
        defined = {line.split()[-1] for line in result.stdout.splitlines() if line.strip()}
        for symbol in asset.get('symbols', []):
            kept += 1
            if '_' + symbol not in defined:
                failures.append(f"{asset['id']}: the {platform} library does not export {symbol}")
    checked = 0
    for package in manifest['packages']:
        project = ROOT / package['project']
        declared = {symbol for asset in package['assets'] for symbol in asset.get('symbols', [])}
        for source in project.parent.glob('*.cs'):
            text = source.read_text(encoding='utf-8-sig')
            for symbol in re.findall(r'\bdlsym\s*\([^,()]+,\s*"(\w+)"\s*\)', text):
                if symbol not in declared:
                    failures.append(f'{source.relative_to(ROOT)}: looks up {symbol} by name, which no framework of {package["id"]} declares under "symbols"')
            for match in re.finditer(r'((?:\s*\[[^\]]*\])+\s*)interface\s+(\w+)', text):
                attributes, managed_name = match.groups()
                if '[Protocol' in attributes:
                    continue
                base_type = re.search(r'\[BaseType\s*\([^\]]*Name\s*=\s*"([^"]+)"', attributes)
                if base_type:
                    native_name = base_type.group(1)
                    checked += 1
                    for platform in package_platforms(package):
                        if native_name not in exports[platform]:
                            failures.append(f'{source.relative_to(ROOT)}: {managed_name} maps to {native_name}, which the {platform} libraries do not export')
    if failures:
        raise ValueError('\n'.join(failures))
    print(f'Validated {kept} kept native symbols, {checked} explicit Objective-C binding class names against the libraries of each platform their package targets ({len(binaries)} libraries) and {architecture_checks} Mach-O slices.')


if __name__ == '__main__':
    main()
