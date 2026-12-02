#!/usr/bin/env python3
"""Verify resource lookup after moving a running app's bundle."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='wuwa-resource-directory-') as directory:
    executable = Path(directory) / 'resource-directory-tests'
    subprocess.run([
        'xcrun', 'swiftc', '-swift-version', '5',
        '-module-cache-path', str(ROOT / 'build/module-cache'),
        str(ROOT / 'native/OriginalResourceDirectory.swift'),
        str(ROOT / 'tests/OriginalResourceDirectoryTests.swift'), '-o', str(executable)
    ], check=True)
    subprocess.run([str(executable)], check=True)
