"""First-run language selection and four-language shell translation."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QLabel

from tank_workshop import i18n
from tank_workshop.app import Window
from tank_workshop.language_dialog import LanguageDialog, choose_language
from tank_workshop.workbench import WorkbenchBar, WorkbenchCard


class LanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.addCleanup(i18n.set_language, 'zh_CN')
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.environment = patch.dict(os.environ, {'WOT_WORKSHOP_CONFIG_DIR': self.directory.name})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        i18n.set_language('zh_CN')

    def test_four_languages_and_shell_translations(self):
        self.assertEqual(i18n.LANGUAGE_CODES, ('zh_CN', 'en', 'ru', 'fr'))
        self.assertEqual([native for _code, native, _english in i18n.LANGUAGES],
                         ['简体中文', 'English', 'Русский', 'Français'])
        self.assertEqual(i18n.text_for('en', '坦克工坊'), 'Tank Workshop')
        self.assertEqual(i18n.text_for('ru', '坦克工坊'), 'Танковая мастерская')
        self.assertEqual(i18n.text_for('fr', '坦克工坊'), 'Atelier des chars')
        self.assertEqual(i18n.text_for('zh_CN', '坦克工坊'), '坦克工坊')
        for code in i18n.LANGUAGE_CODES:
            for source in ('下一步', '语言', '检查 / 导出', '请选择界面语言。之后可在工坊首页更改。'):
                self.assertTrue(i18n.text_for(code, source))

    def test_default_is_chinese_and_unknown_language_is_rejected(self):
        self.assertEqual(i18n.get_language(), 'zh_CN')
        self.assertEqual(i18n.trs('坦克工坊'), '坦克工坊')
        with self.assertRaises(ValueError):
            i18n.set_language('de')

    def test_preference_roundtrip_and_first_run(self):
        self.assertTrue(i18n.is_first_run())
        i18n.save_language('ru')
        self.assertFalse(i18n.is_first_run())
        self.assertEqual(i18n.saved_language(), 'ru')
        payload = json.loads(Path(i18n.preferences_path()).read_text(encoding='utf-8'))
        self.assertEqual(payload['language'], 'ru')

    def test_dialog_offers_four_choices_and_previews_each(self):
        dialog = LanguageDialog(None, current='zh_CN', first_run=True)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(list(dialog.radios), ['zh_CN', 'en', 'ru', 'fr'])
        self.assertIsNone(dialog.cancel_button)
        self.assertEqual(dialog.selected_language(), 'zh_CN')
        dialog.select('fr')
        self.assertEqual(dialog.selected_language(), 'fr')
        self.assertEqual(dialog.ok_button.text(), 'Continuer')
        self.assertIn('Choisissez la langue', dialog.intro.text())
        dialog.select('ru')
        self.assertEqual(dialog.ok_button.text(), 'Продолжить')
        second = LanguageDialog(None, current='en', first_run=False)
        self.addCleanup(second.deleteLater)
        self.assertIsNotNone(second.cancel_button)
        self.assertEqual(second.selected_language(), 'en')

    def test_first_run_initialize_saves_choice_and_does_not_ask_again(self):
        with patch('tank_workshop.language_dialog.choose_language', return_value='fr') as chooser:
            self.assertEqual(i18n.initialize_language(), 'fr')
            self.assertEqual(chooser.call_count, 1)
            self.assertEqual(chooser.call_args.kwargs['first_run'], True)
        self.assertEqual(i18n.saved_language(), 'fr')
        self.assertEqual(i18n.get_language(), 'fr')
        with patch('tank_workshop.language_dialog.choose_language',
                   side_effect=AssertionError('dialog should not be shown again')):
            self.assertEqual(i18n.initialize_language(), 'fr')

    def test_first_run_survives_when_settings_cannot_be_saved(self):
        with patch('tank_workshop.language_dialog.choose_language', return_value='en'), \
                patch.object(i18n, 'save_language', side_effect=OSError('denied')):
            self.assertEqual(i18n.initialize_language(), 'en')
        self.assertEqual(i18n.get_language(), 'en')

    def test_preferences_fall_back_to_next_writable_location(self):
        blocked = Path(self.directory.name) / 'blocked'
        blocked.write_text('not a directory', encoding='utf-8')
        fallback = Path(self.directory.name) / 'fallback' / 'settings.json'
        candidates = [blocked / 'settings.json', fallback]
        with patch.object(i18n, 'config_candidates', return_value=candidates):
            i18n._active_preferences_path = None
            path = i18n.save_preferences({'language': 'fr'})
            self.assertEqual(path, fallback)
            self.assertEqual(i18n.load_preferences(), {'language': 'fr'})
            self.assertEqual(i18n.saved_language(), 'fr')

    def test_first_run_dialog_does_not_arm_quit_on_last_window_closed(self):
        previous = self.app.quitOnLastWindowClosed()
        self.addCleanup(self.app.setQuitOnLastWindowClosed, previous)
        self.app.setQuitOnLastWindowClosed(True)
        seen = {}

        def choose(*args, **kwargs):
            seen['during'] = self.app.quitOnLastWindowClosed()
            return 'en'

        with patch('tank_workshop.language_dialog.choose_language', side_effect=choose):
            self.assertEqual(i18n.initialize_language(), 'en')
        self.assertFalse(seen['during'])
        self.assertTrue(self.app.quitOnLastWindowClosed())

    def test_english_window_shell_and_workbench_bar(self):
        i18n.set_language('en')
        with patch.object(Window, 'refresh_client_inventory', lambda self: None):
            window = Window()
            try:
                self.assertEqual(window.windowTitle(), 'WoT Vehicle Workshop')
                cards = window._home_page.findChildren(WorkbenchCard)
                self.assertEqual([card.key for card in cards],
                                 ['tank', 'helicopter_external', 'ship_external'])
                labels = [label.text() for card in cards for label in card.findChildren(QLabel)]
                self.assertTrue(any('Tank Workshop' in label for label in labels))
                self.assertIn('Language', window._home_page.language_button.text())
                bar = WorkbenchBar('tank', editing=True)
                try:
                    self.assertIn('Tank Workshop', bar.title_label.text())
                    self.assertEqual(bar.save_button.text(), 'Save')
                    self.assertEqual(bar.export_button.text(), 'Review / Export')
                finally:
                    bar.deleteLater()
            finally:
                window.force_close = True
                window.close()
                window.deleteLater()
                self.app.processEvents()

    def test_chinese_window_keeps_existing_titles(self):
        with patch.object(Window, 'refresh_client_inventory', lambda self: None):
            window = Window()
            try:
                self.assertEqual(window.windowTitle(), 'WoT 载具工坊')
                self.assertEqual(window._home_page.language_button.text(), '语言: 简体中文')
                cards = window._home_page.findChildren(WorkbenchCard)
                labels = [label.text() for card in cards for label in card.findChildren(QLabel)]
                self.assertIn('坦克工坊', labels)
            finally:
                window.force_close = True
                window.close()
                window.deleteLater()
                self.app.processEvents()


if __name__ == '__main__':
    unittest.main()
