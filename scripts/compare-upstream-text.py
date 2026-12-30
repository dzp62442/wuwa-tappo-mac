#!/usr/bin/env python3
"""Inventory every release text file and separate changed imports from content changes."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def dependency_graph(root):
    html = (root / 'index.html').read_text()
    entry = re.search(r'src="\./([^"]+\.js)"', html)[1]
    css = re.search(r'href="\./(assets/[^"]+\.css)"', html)[1]
    text = (root / entry).read_text()
    dependencies = json.loads('[' + re.search(r'm\.f=\[(.*?)\]\)\)', text)[1] + ']')
    return entry, css, ['assets/' + item.removeprefix('./') for item in dependencies]


def compare(base='1.0.6', version='1.0.7'):
    previous = ROOT / f'recovered/wuwa-tappo-cn-{base}/frontend'
    current = ROOT / f'recovered/wuwa-tappo-cn-{version}/frontend'
    old_entry, old_css, old_deps = dependency_graph(previous)
    new_entry, new_css, new_deps = dependency_graph(current)
    added, removed = [], []
    if (base, version) == ('1.0.6', '1.0.7'):
        # DeviceLimit adds a route and stylesheet. The close helper replaces modalBridge.
        removed = ['assets/modalBridge-D43K2W_-.js']
        added = ['assets/close-GcmoWd-R.js', 'assets/DeviceLimit-w2lLPir6.js', 'assets/DeviceLimit-C0faLkgR.css']
        for path in removed:
            old_deps.remove(path)
        for path in added:
            new_deps.remove(path)
        helper = 'assets/_plugin-vue_export-helper-DlAUqK2U.js'
        new_deps.remove(helper)
        new_deps.insert(old_deps.index(helper), helper)
    if len(old_deps) != len(new_deps):
        raise ValueError('Preload graph changed shape; explicitly map the new module graph before comparing')
    pairs = dict(zip(old_deps, new_deps))
    pairs.update({old_entry: new_entry, old_css: new_css})
    for path in previous.rglob('*'):
        rel = path.relative_to(previous).as_posix()
        if path.is_file() and path.suffix in {'.js', '.css', '.html', '.ts'} and rel not in pairs and rel not in removed:
            if not (current / rel).is_file():
                rewritten = path.read_text()
                for left, right in pairs.items():
                    rewritten = rewritten.replace(Path(left).name, Path(right).name)
                candidates = [candidate.relative_to(current).as_posix() for candidate in current.rglob('*')
                              if candidate.is_file() and candidate.suffix == path.suffix
                              and candidate.relative_to(current).as_posix() not in pairs.values()
                              and candidate.read_text() == rewritten]
                if len(candidates) != 1:
                    raise ValueError(f'Unmapped previous text file: {rel}')
                pairs[rel] = candidates[0]
            else:
                pairs[rel] = rel
    actual = {p.relative_to(current).as_posix() for p in current.rglob('*')
              if p.is_file() and p.suffix in {'.js', '.css', '.html', '.ts'}}
    if set(pairs.values()) | set(added) != actual or len(set(pairs.values())) != len(pairs):
        raise ValueError('Not all new text files were compared')
    rows = []
    for old, new in sorted(pairs.items()):
        before, after = (previous / old).read_text(), (current / new).read_text()
        imports_updated = before
        for left, right in pairs.items():
            imports_updated = imports_updated.replace(Path(left).name, Path(right).name)
        kind = 'identical' if before == after else 'imports-only' if imports_updated == after else 'content-changed'
        row = {'previous': old, 'current': new, 'classification': kind,
               'sha256': hashlib.sha256((current / new).read_bytes()).hexdigest()}
        if kind == 'content-changed' and new.endswith('.css'):
            old_rules = set(re.findall(r'[^{}]+\{[^{}]*\}', imports_updated))
            new_rules = set(re.findall(r'[^{}]+\{[^{}]*\}', after))
            row.update(addedRules=sorted(new_rules-old_rules), removedRules=sorted(old_rules-new_rules))
        rows.append(row)
    for path in added + removed:
        is_new = path in added
        rows.append({'previous': None if is_new else path, 'current': path if is_new else None,
                     'classification': 'added' if is_new else 'removed',
                     'sha256': hashlib.sha256(((current if is_new else previous) / path).read_bytes()).hexdigest()})
    output = current.parent / 'TEXT-DIFF.json'
    output.write_text(json.dumps({'baseVersion': base, 'version': version, 'textFiles': rows}, ensure_ascii=False, indent=2) + '\n')
    print(f'Compared all {len(rows)} text files: ' + ', '.join(f'{kind}={sum(r["classification"] == kind for r in rows)}' for kind in ['identical','imports-only','content-changed','added','removed']))
    return rows


if __name__ == '__main__':
    compare()
