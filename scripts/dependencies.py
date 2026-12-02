#!/usr/bin/env python3
"""Read and verify the application's pinned upstream and asset evidence."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from update_report import validate_report

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT.parent / 'wuwa-tappo-assets'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def local_file(root, name):
    require(isinstance(name, str) and name, 'Missing evidence path')
    path = (root / name).resolve()
    require(root.resolve() in path.parents and path.is_file(), f'Invalid evidence path: {name}')
    return path


def read_lock(root=ROOT):
    data = json.loads((root / 'dependencies.lock.json').read_text())
    require(data['schemaVersion'] == 1, 'Unsupported dependency schemaVersion')
    upstream, assets = data['upstream'], data['assets']
    require(re.fullmatch(r'\d+\.\d+\.\d+', upstream['version']), 'Invalid upstream version')
    require(assets['repository'] == 'lliooly/wuwa-tappo-assets', 'Unexpected asset repository')
    require(re.fullmatch(r'[0-9a-f]{40}', assets['commit']), 'Assets must use a full commit SHA')
    for key in ['installerSha256', 'mainExeSha256']:
        require(re.fullmatch(r'[0-9a-f]{64}', upstream[key]), f'Invalid {key}')
    require(upstream['installerUrl'].startswith('https://mc-wuwatappo.kurogames-global.com/'), 'Unexpected installer URL')
    require(isinstance(upstream['officialDownloadVerified'], bool), 'Missing sample verification status')
    require(isinstance(upstream['sampleSource'], str) and upstream['sampleSource'].strip(), 'Missing sample source')
    return data


def validate_dependencies(root=ROOT, assets_root=ASSETS):
    data = read_lock(root)
    upstream, assets = data['upstream'], data['assets']
    package = json.loads((root / 'package.json').read_text())
    require(package['version'] == upstream['version'], 'Package version differs from dependency lock')
    recovery = json.loads(local_file(root, upstream['recoveryManifest']).read_text())
    require(recovery['sourceVersion'] == upstream['version'], 'Recovery version differs from lock')
    require(recovery['sourceSha256'] == upstream['mainExeSha256'], 'Main EXE hash differs from lock')
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=assets_root, text=True).strip()
    require(head == assets['commit'], 'Asset checkout differs from lock; checkout the pinned commit or verify and update the lock')
    changed = subprocess.check_output(['git', 'diff', '--name-only', 'HEAD', '--', 'assets', 'data', 'changelog'], cwd=assets_root, text=True)
    untracked = subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard', '--', 'assets', 'data', 'changelog'], cwd=assets_root, text=True)
    require(not (changed.strip() or untracked.strip()), 'Commit asset/evidence changes before pinning the snapshot')
    audit = json.loads(local_file(assets_root, assets['audit']).read_text())
    require(audit['version'] == upstream['version'], 'Asset audit version differs from lock')
    if 'schemaVersion' in audit:
        validate_report(audit, 'asset-audit', allow_legacy=False)
        source = audit['source']
        require(source['installerSha256'] == upstream['installerSha256'], 'Installer hash differs from asset audit')
        require(source['mainExeSha256'] == upstream['mainExeSha256'], 'Main EXE hash differs from asset audit')
        require(source['location'] == upstream['sampleSource'], 'Sample source differs from asset audit')
        if source.get('installerUrl'):
            require(source['installerUrl'] == upstream['installerUrl'], 'Installer URL differs from asset audit')
    else:
        require(audit['installer']['sha256'] == upstream['installerSha256'], 'Installer hash differs from asset audit')
        require(audit['mainExe']['sha256'] == upstream['mainExeSha256'], 'Main EXE hash differs from asset audit')
        require(audit['officialInstallerUrl'] == upstream['installerUrl'], 'Installer URL differs from asset audit')
        require(audit['sampleSource'] == upstream['sampleSource'], 'Sample source differs from asset audit')
    log = local_file(assets_root, assets['changelog'])
    text = log.read_text()
    require(upstream['version'] in text and upstream['installerSha256'] in text, 'Asset changelog lacks version or installer hash')
    index = local_file(assets_root, assets['changelogIndex'])
    require(log.name in index.read_text(), 'Asset changelog missing from index')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--field', choices=['assets.commit', 'assets.repository', 'upstream.version'])
    args = parser.parse_args()
    if args.field:
        section, field = args.field.split('.')
        print(read_lock()[section][field])
    else:
        validate_dependencies()
        print('PASS: upstream sample, recovery, asset commit and audit log agree')


if __name__ == '__main__':
    main()
