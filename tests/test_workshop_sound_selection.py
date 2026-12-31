"""Dynamic sound selection contracts using offline XML and fake catalogue I/O."""
import copy
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from PySide6.QtCore import QThread
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication
import tank_workshop
from tank_workshop.gun_performance import _set_gun_sound, validate_performance
from tank_workshop.gun_performance_panel import DEFAULTS, GunPerformancePanel


class SoundBackendTests(unittest.TestCase):
    def test_effect_profile_validation_rejects_paths_and_predicates(self):
        data = copy.deepcopy(DEFAULTS)
        for profile in ('effect:shot_custom', 'effect:_105mm-test.2'):
            data['sound_profile'] = profile
            self.assertEqual(validate_performance(data)['sound_profile'], profile)
        for profile in ('effect:', 'effect:../shot', 'effect:shot/x', 'effect:shot[1]',
                        'effect:shot*', 'effect:shot sound', 'effect:1shot', None):
            data['sound_profile'] = profile
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                validate_performance(data)

    def test_effect_registry_sound_copy_preserves_originals(self):
        registry = ET.fromstring('<root><original><fx><shotSound><wwsoundPC>old_pc</wwsoundPC>'
                                '<wwsoundNPC>old_npc</wwsoundNPC></shotSound><flash>keep</flash></fx>'
                                '</original><custom><fx><shotSound><wwsoundPC>custom_pc</wwsoundPC>'
                                '<wwsoundNPC>custom_npc</wwsoundNPC></shotSound></fx></custom></root>')
        before = ET.tostring(registry)
        sources = SimpleNamespace(xml=lambda *args: registry)
        gun = ET.fromstring('<Gun><effects>original</effects></Gun>')
        report, raw = _set_gun_sound(sources, gun, 'Private', 'effect:custom')
        result = ET.fromstring(raw)
        effect = result.find(gun.findtext('effects'))
        self.assertEqual(effect.findtext('.//wwsoundPC'), 'custom_pc')
        self.assertEqual(effect.findtext('.//wwsoundNPC'), 'custom_npc')
        self.assertEqual(effect.findtext('.//flash'), 'keep')
        self.assertTrue(report['applied'])
        self.assertEqual(ET.tostring(registry), before)

    def test_missing_dynamic_template_leaves_gun_unchanged(self):
        registry = ET.fromstring('<root><original /></root>')
        gun = ET.fromstring('<Gun><effects>original</effects></Gun>')
        with self.assertRaises(ValueError):
            _set_gun_sound(SimpleNamespace(xml=lambda *a: registry), gun, 'Private', 'effect:missing')
        self.assertEqual(gun.findtext('effects'), 'original')


class SoundSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.panel = GunPerformancePanel()
        self.catalog = SimpleNamespace(
            scan_gun_sounds=Mock(return_value=[dict(key='shot_custom', pc='pc', npc='npc', label='Custom')]),
            preview_sound=Mock(return_value=Path('preview.mp3').resolve()),
            export_all_previews=Mock(return_value={'converted': 1}))
        self.module_patch = patch.dict('sys.modules', {'tank_workshop.gun_sound_catalog': self.catalog})
        self.attribute_patch = patch.object(tank_workshop, 'gun_sound_catalog', self.catalog, create=True)
        self.module_patch.start()
        self.attribute_patch.start()

    def tearDown(self):
        self.wait_for(lambda: not self.panel._sound_workers)
        self.panel.close()
        self.panel.deleteLater()
        self.app.processEvents()
        self.attribute_patch.stop()
        self.module_patch.stop()

    def wait_for(self, condition):
        deadline = time.monotonic() + 4
        while not condition() and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertTrue(condition(), 'background sound task did not complete')

    def source(self):
        source = object()
        self.panel.set_sound_sources(source)
        self.wait_for(lambda: not self.panel._sound_workers)
        return source

    def test_saved_unknown_key_roundtrips_silently_before_and_after_scan(self):
        spy = QSignalSpy(self.panel.changed)
        self.panel.load_values({'sound_profile': 'effect:saved_unknown'})
        self.assertEqual(self.panel.values()['sound_profile'], 'effect:saved_unknown')
        self.assertGreaterEqual(self.panel.sound_profile_combo.findData('effect:saved_unknown'), 0)
        self.source()
        self.assertEqual(self.panel.values()['sound_profile'], 'effect:saved_unknown')
        self.assertGreaterEqual(self.panel.sound_profile_combo.findData('effect:saved_unknown'), 0)
        self.assertEqual(spy.count(), 0)

    def test_catalogue_selects_item_data_and_free_text_is_not_saved(self):
        self.source()
        combo = self.panel.sound_profile_combo
        self.assertTrue(combo.isEditable())
        combo.setCurrentIndex(combo.findData('effect:shot_custom'))
        self.assertEqual(self.panel.values()['sound_profile'], 'effect:shot_custom')
        combo.setEditText('effect:not_in_catalogue')
        self.assertEqual(self.panel.values()['sound_profile'], 'effect:shot_custom')
        self.panel._sound_edit(-1)
        self.assertEqual(self.panel.values()['sound_profile'], 'effect:shot_custom')

    def test_same_source_scanned_once_and_refresh_rescans(self):
        source = self.source()
        self.panel.set_sound_sources(source)
        self.assertEqual(self.catalog.scan_gun_sounds.call_count, 1)
        self.panel.refresh_sounds()
        self.wait_for(lambda: not self.panel._sound_workers)
        self.assertEqual(self.catalog.scan_gun_sounds.call_count, 2)

    def test_wizard_prepares_sound_sources_once_per_source(self):
        from tank_workshop.part_wizard import PartAssemblyWizard
        source = object()
        fake = SimpleNamespace(sources=source, gun_performance_panel=Mock(),
                               _role_instance=lambda role: None)
        PartAssemblyWizard._prepare_gun_performance(fake)
        PartAssemblyWizard._prepare_gun_performance(fake)
        fake.gun_performance_panel.set_sound_sources.assert_called_once_with(source)
        fake.sources = object()
        PartAssemblyWizard._prepare_gun_performance(fake)
        self.assertEqual(fake.gun_performance_panel.set_sound_sources.call_count, 2)

    def test_invalid_effect_load_is_atomic(self):
        before = self.panel.values()
        for profile in ('effect:../bad', 'effect:tag[x]', 'effect:'):
            with self.assertRaises(ValueError):
                self.panel.load_values({'sound_profile': profile})
            self.assertEqual(self.panel.values(), before)

    def test_preview_decoding_runs_off_ui_thread_and_failure_is_visible(self):
        self.source()
        observed = []
        def preview(*args):
            observed.append(QThread.currentThread() == self.app.thread())
            raise RuntimeError('missing decoder fixture')
        self.catalog.preview_sound.side_effect = preview
        self.panel.sound_profile_combo.setCurrentIndex(self.panel.sound_profile_combo.findData('effect:shot_custom'))
        self.panel.preview_selected_sound()
        self.wait_for(lambda: not self.panel._sound_workers)
        self.assertEqual(observed, [False])
        self.assertIn('missing decoder fixture', self.panel.sound_status.text())

    def test_preview_plays_and_stop_cancels_pending_playback(self):
        self.source()
        self.panel._player = Mock()
        self.panel.sound_profile_combo.setCurrentIndex(self.panel.sound_profile_combo.findData('effect:shot_custom'))
        self.panel.preview_selected_sound()
        self.wait_for(lambda: not self.panel._sound_workers)
        self.panel._player.play.assert_called_once()
        self.catalog.preview_sound.assert_called_with(self.panel._sound_sources, 'shot_custom')
        self.panel.preview_selected_sound()
        self.panel.stop_sound()
        self.wait_for(lambda: not self.panel._sound_workers)
        self.panel._player.play.assert_called_once()

    def test_batch_conversion_returns_immediately_and_restores_button_on_error(self):
        self.source()
        entered, release = threading.Event(), threading.Event()
        ui_thread = []
        def export(_sources):
            ui_thread.append(QThread.currentThread() == self.app.thread())
            entered.set()
            release.wait(2)
            raise RuntimeError('conversion fixture failure')
        self.catalog.export_all_previews.side_effect = export
        try:
            self.panel.convert_all_sounds()
            self.assertFalse(self.panel.sound_convert_button.isEnabled())
            self.wait_for(entered.is_set)
            self.assertTrue(self.panel._sound_workers)
            self.assertEqual(ui_thread, [False])
        finally:
            release.set()
        self.wait_for(lambda: not self.panel._sound_workers)
        self.assertTrue(self.panel.sound_convert_button.isEnabled())
        self.assertIn('conversion fixture failure', self.panel.sound_status.text())


if __name__ == '__main__':
    unittest.main()
