#!/usr/bin/env python3
"""Verify evidence boundaries: recovery unchanged; staged edits are declared."""
from pathlib import Path
import hashlib
import json
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'recovered/wuwa-tappo-cn-1.0.7/frontend'
STAGED = ROOT / 'dist/Wuwa Tappo.app/Contents/Resources/original'
manifest = json.loads((STAGED / 'adapter-manifest.json').read_text())
recovery = json.loads((SOURCE.parent / 'manifest.json').read_text())
archived = {item['path'].lstrip('/'): item['sha256'] for item in recovery['resources']}
assert {entry['path']: entry['sha256'] for entry in manifest['sourceFiles']} == archived, 'Build manifest differs from extraction evidence'
assert {str(path.relative_to(SOURCE)) for path in SOURCE.rglob('*') if path.is_file()} == set(archived), 'Recovered file inventory changed'
# Verify the independent extraction evidence still belongs to the archived executable.
executable = ROOT / recovery['source']
if executable.exists():
    with executable.open('rb') as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    assert digest.hexdigest() == recovery['sourceSha256'], 'Archived Windows source executable changed'
allowed = {'index.html', 'assets/index-BgjmWemv.js', 'assets/index-D6nMp6kH.js', 'assets/index-Bf6bMMDu.js', 'assets/login-D9Y2Kz9s.js'}
stylesheet = 'assets/index-CbmlPvlT.css'
allowed.update({stylesheet, 'assets/switchDisplayMonitor-Dqw3HSV8.js'})
for css_path in [STAGED / stylesheet, STAGED.parent / 'panel/panel.css']:
    css = css_path.read_text()
    assert not re.search(r'url\([^)]*975MaruSC', css), f'Embedded CN font still active: {css_path.name}'
    for face in ['PingFangSC-Medium', 'PingFangSC-Semibold']:
        assert css.count(f'local("{face}")') == 1, f'Missing local font: {face}'
original_style = (SOURCE / stylesheet).read_text()
for filename, face in [('975MaruSC-Medium-CqkJPt5f.woff2', 'PingFangSC-Medium'),
                       ('975MaruSC-Bold-iviPgHHc.woff2', 'PingFangSC-Semibold')]:
    original_style = original_style.replace(f'url(./{filename}) format("woff2")', f'local("{face}")')
assert (STAGED / stylesheet).read_text() == original_style, 'Unexpected change to the official layout or theme'
changed = []
for entry in manifest['sourceFiles']:
    path = entry['path']
    assert hashlib.sha256((SOURCE / path).read_bytes()).hexdigest() == entry['sha256'], f'Recovery was modified: {path}'
    copied = hashlib.sha256((STAGED / path).read_bytes()).hexdigest()
    if copied != entry['sha256']:
        assert path in allowed, f'Undeclared release modification: {path}'
        changed.append(path)
assert set(changed) == allowed
official_css = {path for path in archived if path.endswith('.css')}
assert {path.relative_to(STAGED).as_posix() for path in STAGED.rglob('*.css')
        if 'library' not in path.relative_to(STAGED).parts} == official_css, 'A non-official stylesheet overrides the Windows UI'
assert 'macos-panel.css' not in (STAGED / 'index.html').read_text(), 'Custom panel theme was injected'
for path in [ROOT / 'native/OriginalFrontend.swift', STAGED / 'audit.js']:
    for module in re.findall(r"wuwa://app/(assets/[^'\"\s]+\.js)", path.read_text()):
        assert (STAGED / module).is_file(), f'{path.name} imports missing release module: {module}'
for path in sorted((STAGED / 'assets').glob('*.js')):
    subprocess.run(['node', '--check', str(path)], check=True, capture_output=True)
subprocess.run(['node', '--check', str(STAGED / 'tauri-adapter.js')], check=True, capture_output=True)
asset_map = (STAGED / 'offline-assets.js').read_text()
asset_map = json.loads(asset_map.split('=', 1)[1].removesuffix(';'))
from urllib.parse import unquote, urlsplit
catalog = json.loads((ROOT / 'vendor/wuwa-tappo-assets/data/catalog.json').read_text())
for item in catalog['items']:
    for file in item['files'].values():
        if source := file.get('sourceUrl'):
            target = asset_map[source.split('?', 1)[0]]
            assert target == asset_map[urlsplit(source).path.lstrip('/')], source
            resolved = STAGED / unquote(urlsplit(target).path).lstrip('/')
            assert hashlib.sha256(resolved.read_bytes()).hexdigest() == file['sha256'], source
for url in asset_map.values():
    assert (STAGED / unquote(urlsplit(url).path).lstrip('/')).is_file(), url
assert len(json.loads((STAGED / 'public/atlas.json').read_text())['data']) == 940
print(f'PASS: {len(archived)} recovered files match extraction manifest; only {len(changed)} staged files patched')
print(f'PASS: release JS syntax, {len(asset_map)} explicit local asset mappings, 940 public gallery entries')
print(f'PASS: all {len(official_css)} official stylesheets present; only the two CN font sources adapted')
