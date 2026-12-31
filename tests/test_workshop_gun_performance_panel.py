"""Offline Qt contract tests, intentionally independent of app/backend imports."""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'

from copy import deepcopy
import unittest

from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from tank_workshop.gun_performance_panel import DEFAULTS, GunPerformancePanel


class GunPerformancePanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.panel = GunPerformancePanel()
        self.panel.resize(260, 650)
        self.panel.show()
        self.app.processEvents()
        self.spy = QSignalSpy(self.panel.changed)

    def tearDown(self):
        self.panel.close()
        self.panel.deleteLater()
        self.app.processEvents()

    def mode(self, name):
        self.panel.modeCombo.setCurrentIndex(self.panel.modeCombo.findData(name))
        self.app.processEvents()

    def test_total_ammo_capacity_control_and_legacy_default(self):
        self.assertEqual(self.panel.values()['max_ammo'], DEFAULTS['max_ammo'])
        self.panel.max_ammo_spin.setValue(87)
        self.assertEqual(self.panel.values()['max_ammo'], 87)
        self.assertEqual(self.spy.count(), 1)
        saved = self.panel.values()
        self.panel.load_values(saved)
        self.assertEqual(self.panel.max_ammo_spin.value(), 87)
        self.assertEqual(self.spy.count(), 1)
        legacy = deepcopy(DEFAULTS)
        legacy.pop('max_ammo')
        self.panel.load_values(legacy)
        self.assertEqual(self.panel.values()['max_ammo'], DEFAULTS['max_ammo'])
        self.assertEqual(self.panel.max_ammo_spin.minimum(), 1)
        self.assertEqual(self.panel.max_ammo_spin.maximum(), 100000)

    def test_modes_visibility_and_round_trip(self):
        for mode in ('single', 'clip', 'autoreload'):
            with self.subTest(mode=mode):
                data = deepcopy(DEFAULTS)
                data.update(mode=mode, reload_time=12.345, burst_interval=1.234,
                            reload_times=[5.123, 6.234, 7.345])
                self.panel.load_values(data)
                self.assertEqual(data, self.panel.values())
                self.assertEqual(self.panel.reload_group.isVisible(), mode != 'autoreload')
                self.assertEqual(self.panel.magazine_group.isVisible(), mode != 'single')
                self.assertEqual(self.panel.autoreload_group.isVisible(), mode == 'autoreload')
        self.assertEqual(self.spy.count(), 0)
        self.assertTrue(self.panel.scroll_area.widgetResizable())

    def test_sound_profile_options_round_trip(self):
        options = [self.panel.sound_profile_combo.itemData(i)
                   for i in range(self.panel.sound_profile_combo.count())]
        self.assertEqual(options, ['source', 'auto', '150_plus', '128_149', '105_120'])
        self.panel.sound_profile_combo.setCurrentIndex(options.index('150_plus'))
        self.assertEqual(self.panel.values()['sound_profile'], '150_plus')
        self.assertEqual(self.spy.count(), 1)
        legacy = deepcopy(DEFAULTS)
        legacy.pop('sound_profile')
        self.panel.load_values(legacy)
        self.assertEqual(self.panel.values()['sound_profile'], 'source')

    def test_single_edit_emits_full_snapshot_once(self):
        self.panel.reload_time_spin.setValue(11.123)
        self.assertEqual(self.spy.count(), 1)
        snapshot = self.spy.at(0)[0]
        self.assertEqual(snapshot['reload_time'], 11.123)
        self.assertEqual(len(snapshot['shells']), 3)
        snapshot['shells'][0]['damage'] = 9999
        self.assertEqual(self.panel.values()['shells'][0]['damage'], 240)
        self.assertFalse(self.panel.reload_time_spin.keyboardTracking())
        self.panel.reload_time_spin.setValue(11.123)
        self.assertEqual(self.spy.count(), 1)

    def test_keyboard_commit_emits_once(self):
        spin = self.panel.reload_time_spin
        spin.setFocus()
        spin.selectAll()
        QTest.keyClicks(spin, '12.345')
        self.assertEqual(self.spy.count(), 0)
        QTest.keyClick(spin, Qt.Key_Return)
        self.assertEqual(self.spy.count(), 1)
        self.assertEqual(self.panel.values()['reload_time'], 12.345)

    def test_capacity_restores_removed_entries_and_no_duplicate_callbacks(self):
        self.mode('autoreload')
        self.panel.reload_time_spins[2].setValue(19.321)
        self.panel.clip_size_spin.setValue(2)
        self.assertEqual(self.panel.values()['reload_times'], [8.0, 8.0])
        self.panel.clip_size_spin.setValue(4)
        self.assertEqual(self.panel.values()['reload_times'], [8.0, 8.0, 19.321, 8.0])
        self.assertEqual(len(self.panel.reload_time_spins), 4)
        for count in (2, 4, 1, 4):
            self.panel.clip_size_spin.setValue(count)
        before = self.spy.count()
        self.panel.reload_time_spins[2].setValue(20.456)
        self.assertEqual(self.spy.count(), before + 1)
        self.assertEqual(self.panel.values()['reload_times'][2], 20.456)
        self.assertEqual(self.panel.reload_time_spins[2].objectName(), 'autoreload_time_2')

    def test_hidden_values_survive_modes(self):
        self.panel.reload_time_spin.setValue(13)
        self.mode('clip')
        self.panel.burst_interval_spin.setValue(1.5)
        self.mode('autoreload')
        self.panel.reload_time_spins[0].setValue(9)
        for mode in ('single', 'clip', 'autoreload'):
            self.mode(mode)
            values = self.panel.values()
            self.assertEqual(values['reload_time'], 13)
            self.assertEqual(values['burst_interval'], 1.5)
            self.assertEqual(values['reload_times'][0], 9)

    def test_shells_repeat_types_independently_and_he_radius(self):
        for index, controls in enumerate(self.panel.shell_controls):
            controls['type'].setCurrentText('HEAT')
            controls['damage'].setValue(200 + index)
        values = self.panel.values()
        self.assertEqual([s['type'] for s in values['shells']], ['HEAT'] * 3)
        self.assertEqual([s['damage'] for s in values['shells']], [200, 201, 202])
        controls = self.panel.shell_controls[0]
        controls['type'].setCurrentText('HE')
        self.assertFalse(controls['explosion_radius'].isHidden())
        controls['explosion_radius'].setValue(4.125)
        controls['type'].setCurrentText('AP')
        self.assertTrue(controls['explosion_radius'].isHidden())
        self.assertEqual(self.panel.values()['shells'][0]['explosion_radius'], 4.125)

    def test_unknown_fields_and_precision_survive_silent_load(self):
        data = deepcopy(DEFAULTS)
        data['native_metadata'] = {'order': [3, 2, 1]}
        data['reload_time'] = 8.123456789
        data['shells'][0]['custom'] = {'id': 'native-shell'}
        self.panel.load_values(data)
        self.assertEqual(self.panel.values(), data)
        self.assertEqual(self.spy.count(), 0)
        self.panel.shell_controls[1]['damage'].setValue(250)
        values = self.panel.values()
        self.assertEqual(values['native_metadata'], data['native_metadata'])
        self.assertEqual(values['shells'][0]['custom'], {'id': 'native-shell'})
        self.assertEqual(values['reload_time'], 8.123456789)
        values['native_metadata']['order'].clear()
        self.assertEqual(self.panel.values()['native_metadata']['order'], [3, 2, 1])

    def test_partial_load_defaults_and_source_note(self):
        self.panel.load_values({'mode': 'autoreload', 'clip_size': 5,
                                'shells': [{'type': 'AP'}, {'type': 'AP'}, {'type': 'HEAT'}]})
        self.assertEqual(self.panel.values()['reload_times'], [8.0] * 5)
        self.assertEqual(self.spy.count(), 0)
        self.panel.set_source_note('从后台加载的参数')
        self.assertEqual(self.panel.source_note.text(), '从后台加载的参数')

    def test_researched_fields_and_mode_minima(self):
        data = deepcopy(DEFAULTS)
        data.update(mode='autoreload', reload_times=[18.0, 15.0, 12.0])
        data['shells'][0].pop('penetration_500m')
        data['shells'][0]['penetration'] = 212.5
        self.panel.load_values(data)
        self.assertEqual(self.panel.values()['reload_times'], [18.0, 15.0, 12.0])
        self.assertEqual(self.panel.values()['shells'][0]['penetration_500m'], 212.5)
        self.assertEqual(self.panel.clip_size_spin.minimum(), 2)
        for mode in ('clip', 'autoreload'):
            bad = deepcopy(DEFAULTS)
            bad.update(mode=mode, clip_size=1, reload_times=[8.0])
            with self.assertRaises(ValueError):
                self.panel.load_values(bad)
        self.panel.load_values({'mode': 'single', 'clip_size': 1, 'reload_times': [9.0]})
        self.assertEqual(self.panel.clip_size_spin.value(), 1)
        before = self.spy.count()
        self.mode('autoreload')
        self.assertEqual(self.spy.count(), before + 1)
        self.assertEqual(self.panel.values()['reload_times'], [9.0, 8.0])
        self.assertEqual(self.panel.values()['clip_size'], 2)

    def test_load_blocks_child_signals(self):
        child_spy = QSignalSpy(self.panel.reload_time_spin.valueChanged)
        mode_spy = QSignalSpy(self.panel.modeCombo.currentIndexChanged)
        data = deepcopy(DEFAULTS)
        data.update(mode='clip', reload_time=15)
        self.panel.load_values(data)
        self.assertEqual(child_spy.count(), 0)
        self.assertEqual(mode_spy.count(), 0)
        self.assertEqual(self.spy.count(), 0)
        self.panel.reload_time_spin.setValue(16)
        self.assertEqual(child_spy.count(), 1)
        self.assertEqual(self.spy.count(), 1)

    def test_invalid_load_is_atomic(self):
        bad_values = [
            {'reload_time': float('nan')}, {'reload_time': float('inf')},
            {'reload_time': 0}, {'reload_time': -1}, {'reload_time': True},
            {'clip_size': 0}, {'clip_size': 101}, {'clip_size': 2.5},
            {'mode': 'unknown'}, {'version': 2}, {'version': True},
            {'reload_times': [8, 8]}, {'reload_times': [8, -1, 8]},
            {'shells': []}, {'burst_interval': 0}, {'reload_time': 10 ** 1000},
        ]
        for patch in bad_values:
            with self.subTest(patch=patch):
                before = self.panel.values()
                with self.assertRaises(ValueError):
                    self.panel.load_values(patch)
                self.assertEqual(self.panel.values(), before)
        self.assertEqual(self.spy.count(), 0)

    def test_explicit_validation_rejects_shell_invalid_numbers(self):
        for key, number in [('damage', 0), ('penetration', float('nan')),
                            ('velocity', -1), ('module_damage', float('inf')),
                            ('price', 1.5), ('explosion_radius', -1)]:
            data = deepcopy(DEFAULTS)
            data['shells'][2][key] = number
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.panel.validate(data)
        data = deepcopy(DEFAULTS)
        data['shells'][2]['price'] = 0
        self.assertEqual(self.panel.validate(data), data)


if __name__ == '__main__':
    unittest.main()
