"""Check cross-language contract fixtures, legacy input and malformed report rejection."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from update_report import validate_report


class ReportContractTests(unittest.TestCase):
    def setUp(self):
        self.fixtures = json.loads((ROOT / 'schemas/update-report.fixtures.json').read_text())

    def test_all_report_types(self):
        for fixture in self.fixtures:
            self.assertEqual(validate_report(fixture, allow_legacy=False), fixture)

    def test_legacy_is_accepted_without_rewriting(self):
        legacy = {'version': '1.0.6', 'historicalField': 42}
        before = copy.deepcopy(legacy)
        self.assertEqual(validate_report(legacy), before)
        self.assertEqual(legacy, before)
        with self.assertRaises(ValueError):
            validate_report(legacy, allow_legacy=False)

    def test_future_schema_and_incomplete_coverage_are_rejected(self):
        for mutate in [lambda r: r.update(schemaVersion=2),
                       lambda r: r['coverage'].pop('cdnContent'),
                       lambda r: r['source'].update(installerSha256='not-a-hash'),
                       lambda r: r.update(generatedAt='2026-12-02T00:00:00'),
                       lambda r: r.update(installerSha256='c' * 64)]:
            report = copy.deepcopy(self.fixtures[0])
            mutate(report)
            with self.assertRaises(ValueError):
                validate_report(report)

    def test_wrong_report_type_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Unexpected reportType'):
            validate_report(self.fixtures[0], 'asset-audit')

    def test_executable_is_not_an_installer(self):
        report = copy.deepcopy(self.fixtures[0])
        report['source']['kind'] = 'executable'
        with self.assertRaises(ValueError):
            validate_report(report)
        report['source']['installerSha256'] = None
        validate_report(report)


if __name__ == '__main__':
    unittest.main()
