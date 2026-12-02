"""The sync report renders from saved evidence without network or extraction."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('sync_upstream', ROOT / 'scripts/sync-upstream.py')
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class SyncReportTests(unittest.TestCase):
    def test_saved_json_is_the_markdown_source(self):
        report = json.loads((ROOT / 'schemas/update-report.fixtures.json').read_text())[2]
        report.update(previousVersion=None, manifest={'sourceSha256': 'b' * 64},
                      resourceCount=132, assetsAudit=None, currentFeatures={},
                      previousFeatures=None, patchDrift=[])
        markdown = sync.render_sync_report(report)
        self.assertEqual(markdown, sync.render_sync_report(json.loads(json.dumps(report))))
        self.assertIn('1.0.6', markdown)
        self.assertIn('a' * 64, markdown)
        self.assertIn('cdnContent', markdown)
        self.assertNotIn('--commit', markdown)
        with self.assertRaises(ValueError):
            sync.render_sync_report(dict(report, schemaVersion=2))


if __name__ == '__main__':
    unittest.main()
