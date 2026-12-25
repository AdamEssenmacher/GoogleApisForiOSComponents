#!/usr/bin/env python3
"""Run the existing binding audit against the staged Firebase frameworks.

Stage them first with `native.py externals`, which verifies the pinned archive.
"""
import argparse
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
from generate import ROOT, MANIFEST, platforms
from native import STAGE, staged_framework, validate_schema


def whole_framework(package, asset, directory):
    """One XCFramework with every platform's slices again: the audit checks each slice a project builds for.

    Staging keeps one trimmed copy per platform, so this links their slices side by side.
    """
    copies=[staged_framework(package,asset,platform) for platform in platforms(asset)]
    for copy in copies:
        if not copy.exists():raise ValueError('Stage the verified archive before auditing: '+str(copy))
    whole=directory/copies[0].name;whole.mkdir(parents=True)
    libraries=[]
    for copy in copies:
        for library in plistlib.loads((copy/'Info.plist').read_bytes())['AvailableLibraries']:
            (whole/library['LibraryIdentifier']).symlink_to((copy/library['LibraryIdentifier']).resolve(),target_is_directory=True)
            libraries.append(library)
    info=plistlib.loads((copies[0]/'Info.plist').read_bytes());info['AvailableLibraries']=libraries
    (whole/'Info.plist').write_bytes(plistlib.dumps(info))
    return whole.resolve()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sharpie-path',required=True)
    args=parser.parse_args()
    m=json.loads(MANIFEST.read_text());validate_schema(m)
    directory=ROOT/'externals';directory.mkdir(exist_ok=True)
    assembled=STAGE/'_audit';shutil.rmtree(assembled,ignore_errors=True)
    for package in m['packages']:
        for asset in package['assets']:
            if asset['kind']!='XCFramework':continue
            source=whole_framework(package,asset,assembled)
            destination=directory/source.name
            if destination.is_symlink() and destination.resolve()==source:continue
            if destination.exists() or destination.is_symlink():
                raise ValueError('Existing native input would be overwritten; use a clean feature worktree: '+str(destination))
            destination.symlink_to(source,target_is_directory=True)
    targets=','.join(p['id'].split('.',1)[1] for p in m['packages'] if p['id'].startswith('Firebase.'))
    subprocess.run(['scripts/compare-firebase-bindings.sh','--targets',targets,'--sharpie-path',args.sharpie_path,
                    '--output-dir','output/firebase13-api-audit'],cwd=ROOT,check=True)


if __name__=='__main__':main()
