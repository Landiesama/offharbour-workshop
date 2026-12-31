"""Client directory is user-selected and remembered; no machine path is assumed."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from tank_workshop import i18n
from tank_workshop.app import Window
from tank_workshop.app_settings import (detect_client_version, load_client_settings,
                                        save_client_settings)


class ClientSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        i18n.set_language('zh_CN')
        self.addCleanup(i18n.set_language, 'zh_CN')
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.environment = patch.dict(os.environ, {'WOT_WORKSHOP_CONFIG_DIR': self.directory.name})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.client = Path(self.directory.name) / 'client'
        (self.client / 'res' / 'packages').mkdir(parents=True)
        (self.client / 'res' / 'packages' / 'scripts.pkg').write_bytes(b'probe')
        (self.client / 'mods' / '2.3.1.2').mkdir(parents=True)
        (self.client / 'version.xml').write_text(
            '<version.xml><version> v.2.3.1.2 #921 </version></version.xml>', encoding='utf-8')

    def window(self):
        patch_object = patch.object(Window, 'refresh_client_inventory', lambda self: None)
        patch_object.start()
        self.addCleanup(patch_object.stop)
        window = Window()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        window.force_close = True
        return window

    def test_client_has_no_default_local_path(self):
        window = self.window()
        self.assertEqual(window.client_root.text(), '')
        report = window.ensure_prerequisites()
        self.assertEqual(report['status'], 'no_client')
        self.assertIn('未选择客户端', window.prerequisite_status.text())

    def test_detect_version_and_remember_selection(self):
        self.assertEqual(detect_client_version(self.client), '2.3.1.2')
        self.assertEqual(load_client_settings(), ('', ''))
        self.assertTrue(save_client_settings(str(self.client), '2.3.1.2'))
        self.assertEqual(load_client_settings(), (str(self.client), '2.3.1.2'))
        second = self.window()
        self.assertEqual(second.client_root.text(), str(self.client))
        self.assertEqual(second.client_version.text(), '2.3.1.2')

    def test_apply_client_root_detects_version_saves_and_installs(self):
        window = self.window()
        window.client_version.setText('1.0.0')
        with patch.object(Window, 'refresh_client_inventory', lambda self: None):
            window.apply_client_root(str(self.client))
        self.assertEqual(window.client_root.text(), str(self.client))
        self.assertEqual(window.client_version.text(), '2.3.1.2')
        self.assertEqual(load_client_settings(), (str(self.client), '2.3.1.2'))
        self.assertIn('自动安装', window.prerequisite_status.text())
        self.assertTrue((self.client / 'mods' / '2.3.1.2' / 'nosecrettanks.wotmod').is_file())
        self.assertTrue((self.client / 'mods' / '2.3.1.2' / 'offline_limiter_remover.wotmod').is_file())

    def test_invalid_typed_root_is_not_replaced_by_another_machine_path(self):
        window = self.window()
        with patch.object(Window, 'refresh_client_inventory', lambda self: None):
            window.apply_client_root(str(Path(self.directory.name) / 'not-a-client'))
        report = window.ensure_prerequisites()
        self.assertEqual(report['status'], 'invalid_client')
        self.assertEqual(window.client_root.text(), str(Path(self.directory.name) / 'not-a-client'))
        self.assertIn('客户端路径无效', window.prerequisite_status.text())

    def test_game_render_requires_a_selected_client(self):
        window = self.window()
        with patch('tank_workshop.app.QMessageBox.information') as message:
            self.assertIsNone(window.show_game_render())
        self.assertTrue(message.called)


if __name__ == '__main__':
    unittest.main()
