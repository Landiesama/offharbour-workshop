"""Bundled prerequisites: presence check, auto-install, duplicate protection."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tank_workshop import prerequisites
from tank_workshop.app import Window
from PySide6.QtWidgets import QApplication


class PrerequisiteTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.client = Path(self.directory.name) / 'client'
        (self.client / 'res' / 'packages').mkdir(parents=True)
        (self.client / 'res' / 'packages' / 'scripts.pkg').write_bytes(b'probe')
        self.mods = self.client / 'mods' / '2.3.1.2'
        self.mods.mkdir(parents=True)

    def test_bundled_files_exist_and_match_hashes(self):
        rows = prerequisites.bundled_status()
        self.assertEqual([row['name'] for row in rows], list(prerequisites.PREREQUISITES))
        for row in rows:
            self.assertTrue(row['exists'], row)
            self.assertTrue(row['hash_ok'], row)
            self.assertEqual(row['bytes'], len((prerequisites.resource_dir() / row['name']).read_bytes()))

    def test_missing_prerequisites_are_installed_once(self):
        first = prerequisites.check_and_install(self.client, '2.3.1.2')
        self.assertEqual(first['status'], 'ok')
        self.assertEqual(sorted(first['installed']), sorted(prerequisites.PREREQUISITES))
        self.assertEqual(first['present'], [])
        for name in prerequisites.PREREQUISITES:
            self.assertEqual((self.mods / name).read_bytes(),
                             (prerequisites.resource_dir() / name).read_bytes())
        second = prerequisites.check_and_install(self.client, '2.3.1.2')
        self.assertEqual(second['status'], 'ok')
        self.assertEqual(second['installed'], [])
        self.assertEqual(sorted(second['present']), sorted(prerequisites.PREREQUISITES))

    def test_duplicate_variant_is_present_and_not_duplicated(self):
        (self.mods / 'nosecrettanks (1).wotmod').write_bytes(b'older duplicate')
        report = prerequisites.check_and_install(self.client, '2.3.1.2')
        self.assertEqual(report['status'], 'ok')
        self.assertIn('nosecrettanks.wotmod', report['present'])
        self.assertEqual(report['variants'].get('nosecrettanks.wotmod'), 'nosecrettanks (1).wotmod')
        self.assertEqual(report['installed'], ['offline_limiter_remover.wotmod'])
        self.assertFalse((self.mods / 'nosecrettanks.wotmod').exists())
        self.assertEqual(sorted(path.name for path in self.mods.glob('*.wotmod')),
                         ['nosecrettanks (1).wotmod', 'offline_limiter_remover.wotmod'])

    def test_missing_client_writes_nothing(self):
        report = prerequisites.check_and_install('', '2.3.1.2')
        self.assertEqual(report['status'], 'no_client')
        self.assertEqual(report['installed'], [])
        invalid = prerequisites.check_and_install(Path(self.directory.name) / 'nope', '2.3.1.2')
        self.assertEqual(invalid['status'], 'invalid_client')
        self.assertFalse(invalid['installed'])

    def test_invalid_version_is_reported_without_writes(self):
        report = prerequisites.check_and_install(self.client, '../2.3.1.2')
        self.assertEqual(report['status'], 'error')
        self.assertEqual(report['installed'], [])
        self.assertEqual(list(self.mods.iterdir()), [])

    def test_window_startup_check_installs_and_updates_status(self):
        app = QApplication.instance() or QApplication([])
        with patch.object(Window, 'refresh_client_inventory', lambda self: None):
            window = Window()
            try:
                window.client_root.setText(str(self.client))
                window.client_version.setText('2.3.1.2')
                report = window.ensure_prerequisites()
                self.assertEqual(report['status'], 'ok')
                self.assertEqual(sorted(report['installed']), sorted(prerequisites.PREREQUISITES))
                self.assertIn('自动安装', window.prerequisite_status.text())
                self.assertTrue(all((self.mods / name).is_file() for name in prerequisites.PREREQUISITES))
            finally:
                window.force_close = True
                window.close()
                window.deleteLater()
                app.processEvents()


if __name__ == '__main__':
    unittest.main()
