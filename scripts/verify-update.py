#!/usr/bin/env python3
"""Exercise the production update checks and atomic swap with disposable signed apps."""
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    subprocess.run(args, check=True)


with tempfile.TemporaryDirectory(prefix='wuwa-update-') as temp:
    folder = Path(temp)
    runner = folder / 'update-tests'
    run('xcrun', 'swiftc', '-swift-version', '5', '-module-cache-path', ROOT / 'build/module-cache',
        ROOT / 'native/ReleaseUpdate.swift', ROOT / 'native/UpdateInstaller.swift',
        ROOT / 'tests/ReleaseUpdateTests.swift', '-o', runner)
    # Sign a native fixture built for this runner, independent of platform binary signing rules.
    fixture = folder / 'fixture'
    subprocess.run(['xcrun', 'clang', '-x', 'c', '-', '-o', fixture],
                   input=b'int main(void) { return 0; }\n', check=True)
    for name, build, variant in [('Renamed.app', 21, 'standard'), ('Wuwa Tappo.app', 22, 'standard'),
                                 ('Wuwa Tappo.app', 22, 'offline-full-atlas')]:
        app = folder / name
        contents = app / 'Contents'
        (contents / 'MacOS').mkdir(parents=True, exist_ok=True)
        shutil.copy(fixture, contents / 'MacOS/WuwaTappo')
        identifier = 'io.lliooly.wuwa-tappo.mac'
        (contents / 'Info.plist').write_bytes(plistlib.dumps({
            'CFBundleIdentifier': identifier, 'CFBundleExecutable': 'WuwaTappo', 'CFBundlePackageType': 'APPL',
            'CFBundleShortVersionString': '1.0.7', 'CFBundleVersion': str(build), 'WuwaDistributionVariant': variant,
        }))
        run('codesign', '--force', '--sign', '-', '--identifier', identifier, app)
        if build == 22:
            run('ditto', '-c', '-k', '--keepParent', app, folder / (variant + '.zip'))
    run(runner, folder)
