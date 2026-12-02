#!/usr/bin/env python3
"""Build, verify and publish both macOS editions from the current committed source."""
import argparse
from dependencies import validate_dependencies
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'vendor/wuwa-tappo-assets'
REPOSITORY = 'dzp62442/wuwa-tappo-mac'


def run(*cmd, cwd=ROOT, capture=False):
    result = subprocess.run(cmd, cwd=cwd, check=True, text=True, capture_output=capture)
    return result.stdout.strip() if capture else ''


def digest(path):
    with path.open('rb') as stream:
        result = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
        return result.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--skip-build', action='store_true')
    parser.add_argument('--standalone', action='store_true', help='Run isolated standard and offline GUI/restart acceptance')
    parser.add_argument('--push', action='store_true')
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    dependencies = validate_dependencies()
    package = json.loads((ROOT / 'package.json').read_text())
    version, build = package['version'], package['macosBuild']
    tag = 'v' + version
    recovery = json.loads((ROOT / dependencies['upstream']['recoveryManifest']).read_text())
    assert recovery['sourceVersion'] == version
    assert (ASSETS / dependencies['assets']['changelog']).is_file()
    assert f'## {version} · build {build}' in (ROOT / 'CHANGELOG.md').read_text()
    template = ROOT / f'docs/releases/{version}.md'
    assert template.is_file(), 'Missing reviewed release notes'
    head = run('git', 'rev-parse', 'HEAD', capture=True)
    if args.dry_run:
        print(f'{tag} build {build}: standard + offline full atlas; SHA256SUMS + RELEASE-MANIFEST; source {head}')
        return
    if args.push or args.publish:
        # Existing unrelated drafts may remain, but published runtime/build sources
        # must be committed. This command never stages files or creates commits.
        paths = ['native', 'original-adapter', 'scripts', 'dependencies.lock.json', 'package.json', '.github', 'README.md', 'CHANGELOG.md', str(template.relative_to(ROOT))]
        changed = run('git', 'diff', 'HEAD', '--name-only', '--', *paths, capture=True)
        untracked = run('git', 'ls-files', '--others', '--exclude-standard', '--', *paths, capture=True)
        changed = '\n'.join(filter(None, [changed, untracked]))
        if changed:
            raise SystemExit('Commit release-related changes before publishing:\n' + changed)
    run('python3', 'scripts/verify-assets.py', cwd=ASSETS)
    run('python3', 'scripts/check-repository.py')
    if not args.skip_build:
        run('python3', 'scripts/build-macos.py')
        run('python3', 'scripts/build-macos.py', '--offline-full-atlas')
    run('npm', 'test')
    for name in ['verify-original-port.py', 'verify-package.py', 'verify-click-store.py', 'verify-session-store.py', 'verify-game-mode.py', 'verify-resource-directory.py', 'verify-offline.py']:
        run('python3', 'scripts/' + name)
    if args.standalone:
        run('python3', 'scripts/verify-standalone.py')
        run('python3', 'scripts/verify-offline.py', '--ui')
    output = ROOT / 'dist' / f'release-{version}'
    output.mkdir(exist_ok=True)
    packages = [
        ('Wuwa-Tappo-mac-arm64.zip', f'Wuwa-Tappo-mac-{version}-arm64.zip', 'standard'),
        ('Wuwa-Tappo-mac-offline-full-atlas-arm64.zip', f'Wuwa-Tappo-mac-{version}-offline-full-atlas-arm64.zip', 'offline-full-atlas'),
    ]
    records = []
    for source, name, variant in packages:
        destination = output / name
        shutil.copy2(ROOT / 'dist' / source, destination)
        sha = digest(destination)
        (output / (name + '.sha256')).write_text(f'{sha}  {name}\n')
        records.append({'name': name, 'variant': variant, 'sha256': sha, 'size': destination.stat().st_size})
    (output / 'SHA256SUMS.txt').write_text(''.join(f'{row["sha256"]}  {row["name"]}\n' for row in records))
    (output / 'RELEASE-MANIFEST.json').write_text(json.dumps({
        'version': version, 'macosBuild': build, 'sourceCommit': head,
        'assetsCommit': run('git', 'rev-parse', 'HEAD', cwd=ASSETS, capture=True),
        'windowsSourceSha256': recovery['sourceSha256'],
        'windowsInstallerSha256': dependencies['upstream']['installerSha256'],
        'dependencies': dependencies, 'packages': records,
    }, indent=2) + '\n')
    notes = template.read_text().rstrip() + f'\n\n源码提交：[ `{head[:7]}` ](https://github.com/{REPOSITORY}/commit/{head}) · macOS 构建：{version} (build {build})\n'
    notes_path = output / 'RELEASE-NOTES.md'
    notes_path.write_text(notes)
    if args.push or args.publish:
        existing = subprocess.run(['git', 'rev-parse', '--verify', f'refs/tags/{tag}^{{commit}}'], cwd=ROOT, capture_output=True, text=True)
        if existing.returncode == 0:
            if existing.stdout.strip() != head:
                raise SystemExit(f'{tag} already points at another commit; no tag was overwritten')
        else:
            run('git', 'tag', '-a', tag, '-m', f'Wuwa Tappo macOS {version} build {build}', head)
        run('git', 'push', 'origin', 'HEAD:main')
        run('git', 'push', 'origin', f'refs/tags/{tag}')
    if args.publish:
        files = [output / row['name'] for row in records] + [output / (row['name'] + '.sha256') for row in records] + [output / 'SHA256SUMS.txt', output / 'RELEASE-MANIFEST.json']
        title = f'Wuwa Tappo macOS {version} (build {build})'
        existing = subprocess.run(['gh', 'release', 'view', tag, '--repo', REPOSITORY], cwd=ROOT, capture_output=True)
        if existing.returncode:
            run('gh', 'release', 'create', tag, '--repo', REPOSITORY, '--verify-tag', '--draft', '--title', title, '--notes-file', str(notes_path))
        run('gh', 'release', 'upload', tag, '--repo', REPOSITORY, *map(str, files), '--clobber')
        run('gh', 'release', 'edit', tag, '--repo', REPOSITORY, '--draft=false', '--latest', '--title', title, '--notes-file', str(notes_path))
    print(f'Prepared {tag} build {build}: {output}')


if __name__ == '__main__':
    main()
