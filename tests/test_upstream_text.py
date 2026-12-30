"""Check the archived module correspondence without writing to recovered/."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
compare = runpy.run_path(str(ROOT / 'scripts/compare-upstream-text.py'))['compare']


class UpstreamTextTests(unittest.TestCase):
    def test_inventory_covers_both_versions(self):
        archive = ROOT / 'recovered/wuwa-tappo-cn-1.0.7'
        rows = json.loads((archive / 'TEXT-DIFF.json').read_text())['textFiles']
        for field, version in [('previous', '1.0.6'), ('current', '1.0.7')]:
            folder = ROOT / f'recovered/wuwa-tappo-cn-{version}/frontend'
            expected = [p.relative_to(folder).as_posix() for p in folder.rglob('*')
                        if p.suffix in {'.css', '.js', '.html', '.ts'}]
            self.assertCountEqual([row[field] for row in rows if row[field]], expected)

    def test_unknown_graph_change_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for version, deps in [('a', []), ('b', ['./new.js'])]:
                folder = Path(tmp) / f'recovered/wuwa-tappo-cn-{version}/frontend'
                folder.mkdir(parents=True)
                (folder / 'index.html').write_text('<script src="./entry.js"></script><link href="./assets/main.css">')
                (folder / 'entry.js').write_text('((m.f=' + json.dumps(deps) + '))')
            original = compare.__globals__['ROOT']
            try:
                compare.__globals__['ROOT'] = Path(tmp)
                with self.assertRaisesRegex(ValueError, 'Preload graph changed shape'):
                    compare('a', 'b')
            finally:
                compare.__globals__['ROOT'] = original
