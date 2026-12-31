"""Real-time turret traverse: source identity, °/s integration and wizard UI state."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from copy import deepcopy
from unittest.mock import patch
import xml.etree.ElementTree as ET

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

import tank_workshop.part_wizard as module
import test_workshop_turret_stage as fixtures


class Sources(fixtures.Sources):
    def __init__(self, limited=False):
        super().__init__(limited)
        self.reads = []
        self.definitions = {}

    def xml(self, path, packed=False):
        self.reads.append(path)
        if path in self.definitions:
            return ET.fromstring(self.definitions[path])
        if '/components/' in path:
            raise FileNotFoundError(path)
        data = fixtures.VEHICLE_XML if self.limited else fixtures.FREE_XML
        return ET.fromstring(data.replace(b'<Turret_A>', b'<Turret_A><rotationSpeed>30</rotationSpeed>', 1))


class TurretSpeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wizard(self, limited=False, turret=True):
        source = Sources(limited)
        importer = patch.object(module, 'import_part', fixtures.fake_import)
        lister = patch.object(module, 'list_vehicle_parts', lambda sources, nation, vehicle: sources.parts[vehicle])
        importer.start(); lister.start()
        self.addCleanup(importer.stop); self.addCleanup(lister.stop)
        w = module.PartAssemblyWizard(None, source, 'ussr')
        self.addCleanup(w.reject)
        w.choose(w.candidates()[0]); w.next_step(); w.next_step()
        if turret:
            w.choose(w.candidates()[0])
        else:
            w.skip_checkbox.setChecked(True)
        w.next_step(); w.choose(w.candidates()[0]); w.next_step(); w.next_step()
        w.pitch_timer.stop(); w.turret_timer.stop()
        return w

    def test_full_rotation_exact_seconds_and_wrap(self):
        w = self.wizard()
        self.assertEqual(w._yaw_deg, 0)
        self.assertEqual(w.turret_limits['rotation_speed'], 30)
        self.assertAlmostEqual(w._advance_turret(1), 30)
        w.set_yaw_preview(0)
        self.assertAlmostEqual(w._advance_turret(10), 300)
        self.assertAlmostEqual(w._advance_turret(3), 30)

    def test_irregular_intervals_integrate_without_frame_time_clamp(self):
        w = self.wizard()
        with patch.object(module.time, 'perf_counter', side_effect=[100, 100.01, 100.2, 101.3, 110]):
            w._reset_yaw_clock()
            angles = [w._advance_turret() for _ in range(4)]
        for actual, expected in zip(angles, (.3, 6, 39, 300)):
            self.assertAlmostEqual(actual, expected, places=8)

    def test_limited_constant_speed_and_multiple_reflections(self):
        w = self.wizard(limited=True)
        self.assertEqual(w._yaw_deg, 0)
        self.assertAlmostEqual(w._advance_turret(.5), 15)
        self.assertAlmostEqual(w._advance_turret(.5), 20)
        self.assertEqual(w._yaw_direction, -1)
        self.assertAlmostEqual(w._advance_turret(1), -10)
        w.set_yaw_preview(0); w._yaw_direction = 1
        # Width 45, period distance 90; 300 degrees crosses six boundaries.
        self.assertAlmostEqual(w._advance_turret(10), 20)
        self.assertEqual(w._yaw_direction, -1)

    def test_zero_width_limit_is_stationary(self):
        w = self.wizard(limited=True)
        w.left_slider.setValue(0); w.right_slider.setValue(0)
        self.assertEqual(w._advance_turret(1000), 0)
        self.assertEqual(w.turret_limits['rotation_speed'], 30)

    def test_pause_auto_drag_numeric_and_pivot_resume_without_catchup(self):
        w = self.wizard()
        clock = [10.0]
        with patch.object(module.time, 'perf_counter', side_effect=lambda: clock[0]):
            w._reset_yaw_clock()
            clock[0] += 1
            self.assertAlmostEqual(w._advance_turret(), 30)
            w.yaw_auto.setChecked(False)
            clock[0] += 100
            self.assertAlmostEqual(w._advance_turret(), 30)
            w.yaw_auto.setChecked(True)
            clock[0] += 1
            self.assertAlmostEqual(w._advance_turret(), 60)
            w.turret_speed_slider.setSliderDown(True)
            clock[0] += 50
            self.assertAlmostEqual(w._advance_turret(), 60)
            w.turret_speed_slider.setSliderDown(False)
            clock[0] += 1
            self.assertAlmostEqual(w._advance_turret(), 90)
            w.eventFilter(w.turret_speed_input, QEvent(QEvent.Type.FocusIn))
            clock[0] += 50
            self.assertAlmostEqual(w._advance_turret(), 90)
            w.eventFilter(w.turret_speed_input, QEvent(QEvent.Type.FocusOut))
            clock[0] += 1
            self.assertAlmostEqual(w._advance_turret(), 120)
            w._begin_pivot_edit()
            clock[0] += 100
            self.assertEqual(w._advance_turret(), 0)
            w._finish_pivot_edit()
            clock[0] += 1
            self.assertAlmostEqual(w._advance_turret(), 150)

    def test_speed_controls_sync_keep_pose_trs_and_pivot(self):
        w = self.wizard()
        w.set_yaw_preview(45)
        before = deepcopy([(i['position'], i['rotation_deg'], i['scale']) for i in w._instances])
        pivots = deepcopy(w.pivot_settings)
        w.turret_speed_slider.setValue(123)
        self.assertAlmostEqual(w.turret_speed_input.value(), 12.3)
        w.turret_speed_input.setValue(45.678)
        self.assertEqual(w.turret_speed_slider.value(), 457)
        self.assertAlmostEqual(w.turret_limits['rotation_speed'], 45.678)
        self.assertEqual(w._yaw_deg, 45)
        self.assertEqual(before, [(i['position'], i['rotation_deg'], i['scale']) for i in w._instances])
        self.assertEqual(pivots, w.pivot_settings)
        self.assertEqual((w.turret_speed_slider.minimum(), w.turret_speed_slider.maximum()), (1, 1800))
        self.assertEqual(w.turret_speed_input.decimals(), 3)
        self.assertEqual(w.turret_speed_input.suffix(), '°/s')

    def test_range_edits_resume_from_current_pose_without_jump(self):
        w = self.wizard(limited=True)
        w.turret_speed_input.setValue(10)
        w.set_yaw_preview(10)
        w.left_slider.setValue(300)
        self.assertEqual(w._yaw_deg, 10)
        self.assertAlmostEqual(w._advance_turret(.5), 15)
        w.right_slider.setValue(100)
        self.assertEqual(w._yaw_deg, 10)
        self.assertAlmostEqual(w._advance_turret(.5), 5)
        self.assertEqual(w.turret_limits['rotation_speed'], 10)

    def test_full_to_limited_keeps_equivalent_current_heading(self):
        w = self.wizard()
        w.set_yaw_preview(300)
        w.left_slider.setValue(1000)
        self.assertEqual(w._yaw_deg, -60)
        self.assertAlmostEqual(w._advance_turret(1), -30)
        w.left_slider.setValue(1800)
        w.right_slider.setValue(1799)
        self.assertFalse(w._full_rotation_now())
        self.assertFalse(w.turret_limits['full_rotation'])

    def test_navigation_limits_and_finish_preserve_speed(self):
        w = self.wizard()
        w.turret_speed_input.setValue(42.125)
        w.left_slider.setValue(200); w.right_slider.setValue(300)
        self.assertAlmostEqual(w._turret_limits_from_sliders()['rotation_speed'], 42.125)
        self.assertEqual(w._yaw_deg, 0)
        w.previous_step(); w.next_step()
        self.assertAlmostEqual(w.turret_speed_input.value(), 42.125)
        self.assertEqual((w.left_slider.value(), w.right_slider.value()), (200, 300))
        self.assertTrue(w.finish())
        self.assertAlmostEqual(w.turret_limits['rotation_speed'], 42.125)
        self.assertAlmostEqual(w._role_instance('turret')['turret_limits']['rotation_speed'], 42.125)

    def test_source_identity_changes_reset_only_for_changed_parts(self):
        w = self.wizard()
        w.turret_speed_input.setValue(12.5)
        w._prepare_turret_speed()
        self.assertEqual(w.turret_speed_input.value(), 12.5)
        replacement = dict(w._chosen['gun'], label='Other_Gun')
        w._chosen['gun'] = replacement
        w._prepare_turret_speed()
        self.assertEqual(w.turret_speed_input.value(), 30)

    def test_gun_performance_only_on_pitch_stage_preserves_values(self):
        w = self.wizard()
        panel = w.gun_performance_panel
        self.assertFalse(panel.isVisibleTo(w))
        w.previous_step()
        self.assertTrue(panel.isVisibleTo(w))
        panel.reload_time_spin.setValue(12.34)
        values = w.gun_performance
        w.next_step()
        self.assertFalse(panel.isVisibleTo(w))
        self.assertEqual(w.gun_performance, values)
        w.previous_step()
        self.assertTrue(panel.isVisibleTo(w))
        self.assertEqual(w.gun_performance, values)

    def test_fallback_is_explicit_in_source_note(self):
        w = self.wizard()
        w.sources.definitions['scripts/item_defs/vehicles/ussr/Car.xml'] = '<root><turrets0><Turret_A/></turrets0></root>'
        w._turret_speed_source_identity = None
        w._prepare_turret_speed()
        self.assertEqual(w.turret_speed_input.value(), 30)
        self.assertIn('缺省值 30.0°/s', w.turret_speed_note.text())
        self.assertIn('缺省值 30.0°/s', w._turret_stage_text())


class TurretSpeedSourceTests(unittest.TestCase):
    def setUp(self):
        self.source = Sources()
        self.turret = {'nation': 'ussr', 'vehicle': 'Other_Car', 'label': 'Turret_B'}
        self.gun = {'nation': 'ussr', 'vehicle': 'Car', 'label': 'Gun_B'}
        self.source.definitions.update({
            'scripts/item_defs/vehicles/ussr/Other_Car.xml': '<root><turrets0><Wrong><rotationSpeed>99</rotationSpeed></Wrong><Turret_B><rotationSpeed>18.75</rotationSpeed></Turret_B></turrets0></root>',
            'scripts/item_defs/vehicles/ussr/Car.xml': '<root><turrets0><Turret_A><rotationSpeed>90</rotationSpeed><guns><Gun_A/></guns></Turret_A><Turret_B><rotationSpeed>24.5</rotationSpeed><guns><Gun_B/></guns></Turret_B></turrets0></root>',
        })

    def test_selected_turret_exact_vehicle_and_label_beats_gun_vehicle(self):
        self.assertEqual(module.turret_rotation_speed(self.source, self.turret, self.gun), 18.75)
        self.assertEqual(self.source.reads, ['scripts/item_defs/vehicles/ussr/Other_Car.xml'])

    def test_hidden_turret_matches_named_gun_not_first_turret(self):
        self.assertEqual(module.turret_rotation_speed(self.source, None, self.gun), 24.5)
        self.gun['label'] = 'Missing'
        self.assertEqual(module.turret_rotation_speed(self.source, None, self.gun), 30)

    def test_shared_and_resource_references_stay_exact_and_bounded(self):
        path = 'scripts/item_defs/vehicles/ussr/Other_Car.xml'
        registry = 'scripts/item_defs/vehicles/ussr/components/turrets.xml'
        self.source.definitions[path] = '<root><turrets0><Turret_B/></turrets0></root>'
        self.source.definitions[registry] = '<root><ids><Turret_B>1</Turret_B></ids><shared><Wrong><rotationSpeed>90</rotationSpeed></Wrong><Turret_B><rotationSpeed>36.25</rotationSpeed></Turret_B></shared></root>'
        self.assertEqual(module.turret_rotation_speed(self.source, self.turret), 36.25)
        self.source.definitions[path] = '<root><turrets0><Turret_B resource="components/turrets.xml#Shared_B"/></turrets0></root>'
        self.source.definitions[registry] = '<root><shared><Shared_B><rotationSpeed>46.125</rotationSpeed></Shared_B></shared></root>'
        self.assertEqual(module.turret_rotation_speed(self.source, self.turret), 46.125)
        self.source.definitions[registry] = '<root><shared><Shared_B resource="turrets.xml#Shared_B"/></shared></root>'
        self.source.reads.clear()
        self.assertEqual(module.turret_rotation_speed(self.source, self.turret), 30)
        self.assertLessEqual(len(self.source.reads), 2)

    def test_hidden_turret_gun_membership_can_come_from_shared_turret(self):
        self.source.definitions['scripts/item_defs/vehicles/ussr/Car.xml'] = '<root><turrets0><Unrelated><guns><Other/></guns></Unrelated><Turret_B resource="components/turrets.xml#Shared_B"/></turrets0></root>'
        self.source.definitions['scripts/item_defs/vehicles/ussr/components/turrets.xml'] = '<root><ids><Shared_B>1</Shared_B></ids><shared><Shared_B><rotationSpeed>21.75</rotationSpeed><guns><Gun_B/></guns></Shared_B></shared></root>'
        self.assertEqual(module.turret_rotation_speed(self.source, None, self.gun), 21.75)

    def test_missing_invalid_and_unmatched_source_use_30(self):
        self.assertEqual(module.turret_rotation_speed(self.source, {}), 30)
        self.turret['label'] = 'Missing'
        self.assertEqual(module.turret_rotation_speed(self.source, self.turret, self.gun), 30)
        for value in ('nan', '0', '-10', 'broken'):
            with self.subTest(value=value):
                self.source.definitions['scripts/item_defs/vehicles/ussr/Other_Car.xml'] = '<root><turrets0><Turret_B><rotationSpeed>%s</rotationSpeed></Turret_B></turrets0></root>' % value
                self.turret['label'] = 'Turret_B'
                self.assertEqual(module.turret_rotation_speed(self.source, self.turret), 30)


if __name__ == '__main__':
    unittest.main()
