"""Dependency validation must reject plausible but inconsistent release evidence."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
SPEC = importlib.util.spec_from_file_location('dependencies', Path(__file__).resolve().parents[1] / 'scripts/dependencies.py')
dependencies = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dependencies)


class DependenciesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'mac'
        self.assets = Path(self.temp.name) / 'assets'
        self.lock = copy.deepcopy(dependencies.read_lock())
        self.write(self.root, 'dependencies.lock.json', self.lock)
        self.write(self.root, 'package.json', {'version': self.lock['upstream']['version']})
        self.write(self.root, self.lock['upstream']['recoveryManifest'], {
            'sourceVersion': self.lock['upstream']['version'],
            'sourceSha256': self.lock['upstream']['mainExeSha256'],
        })
        self.audit = {
            'version': self.lock['upstream']['version'],
            'installer': {'sha256': self.lock['upstream']['installerSha256']},
            'mainExe': {'sha256': self.lock['upstream']['mainExeSha256']},
            'officialInstallerUrl': self.lock['upstream']['installerUrl'],
            'sampleSource': self.lock['upstream']['sampleSource'],
        }
        self.write(self.assets, self.lock['assets']['audit'], self.audit)
        log = self.assets / self.lock['assets']['changelog']
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(self.lock['upstream']['version'] + self.lock['upstream']['installerSha256'])
        (self.assets / self.lock['assets']['changelogIndex']).write_text(log.name)
        self.git = patch.object(dependencies.subprocess, 'check_output', side_effect=[self.lock['assets']['commit'] + '\n', '', '']).start()
        self.addCleanup(patch.stopall)

    def write(self, root, name, data):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    def validate(self):
        return dependencies.validate_dependencies(self.root, self.assets)

    def test_valid_snapshot(self):
        self.assertEqual(self.validate(), self.lock)

    def test_versioned_asset_audit_can_be_consumed_without_legacy_fields(self):
        audit = {
            'schemaVersion': 1, 'reportType': 'asset-audit',
            'generatedAt': '2026-12-02T04:00:00Z', 'version': self.lock['upstream']['version'],
            'source': {'kind': 'installer', 'location': self.lock['upstream']['sampleSource'],
                       'installerSha256': self.lock['upstream']['installerSha256'],
                       'mainExeSha256': self.lock['upstream']['mainExeSha256']},
            'coverage': {'bundled': 'checked', 'peIcons': 'partial', 'publicAtlas': 'skipped', 'cdnContent': 'skipped'},
        }
        self.write(self.assets, self.lock['assets']['audit'], audit)
        self.assertEqual(self.validate(), self.lock)

    def test_installer_hash_must_match_evidence(self):
        self.audit['installer']['sha256'] = '0' * 64
        self.write(self.assets, self.lock['assets']['audit'], self.audit)
        with self.assertRaisesRegex(ValueError, 'Installer hash'):
            self.validate()

    def test_other_checkout_is_rejected(self):
        self.git.side_effect = ['0' * 40]
        with self.assertRaisesRegex(ValueError, 'checkout differs'):
            self.validate()

    def test_modified_and_untracked_assets_are_rejected(self):
        for tracked, untracked in [('data/catalog.json', ''), ('', 'assets/new.png')]:
            with self.subTest(tracked=tracked, untracked=untracked):
                self.git.side_effect = [self.lock['assets']['commit'], tracked, untracked]
                with self.assertRaisesRegex(ValueError, 'Commit asset/evidence'):
                    self.validate()

    def test_log_must_be_indexed(self):
        (self.assets / self.lock['assets']['changelogIndex']).write_text('')
        with self.assertRaisesRegex(ValueError, 'missing from index'):
            self.validate()

    def test_evidence_cannot_escape_repository(self):
        self.lock['assets']['audit'] = '../outside.json'
        self.write(self.root, 'dependencies.lock.json', self.lock)
        with self.assertRaisesRegex(ValueError, 'Invalid evidence path'):
            self.validate()

    def test_package_version_must_match(self):
        self.write(self.root, 'package.json', {'version': '0.0.0'})
        with self.assertRaisesRegex(ValueError, 'Package version'):
            self.validate()


if __name__ == '__main__':
    unittest.main()
