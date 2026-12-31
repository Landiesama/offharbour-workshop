"""Stage seven uses source chassis speed and elapsed wall time without editing TRS."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import copy
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication
import tank_workshop.part_wizard as module


class Sources:
    def __init__(self):
        self.parts = [{'nation': 'ussr', 'vehicle': 'Fixture', 'role': role,
                       'label': label, 'model': label + '.model'}
                      for role, label in [('hull', 'Hull'), ('chassis', 'Chosen'),
                                          ('turret', 'Turret'), ('gun', 'Gun')]]
        self.imported = []

    def xml(self, path, packed=False):
        if path.endswith('components/chassis.xml'):
            return ET.fromstring('<root><shared><Shared><rotationSpeed>26.125</rotationSpeed>'
                                 '</Shared></shared></root>')
        return ET.fromstring('<root><chassis><Wrong><rotationSpeed>50</rotationSpeed></Wrong>'
                             '<Chosen><rotationSpeed>26</rotationSpeed><hullPosition>0 1 0</hullPosition>'
                             '</Chosen><Linked resource="Shared"/></chassis>'
                             '<hull><turretPositions><turret>0 1 0</turret></turretPositions></hull>'
                             '<turrets0><Turret><gunPosition>0 0 1</gunPosition></Turret></turrets0></root>')


def fake_import(scene, sources, part, cache_root):
    sources.imported.append(part['model'])
    return [scene.add_empty(part['label']), scene.add_empty(part['label'] + '_extra')]


class ChassisTurnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self):
        sources = Sources()
        for name, value in [('import_part', fake_import),
                            ('list_vehicle_parts', lambda s, n, v: s.parts)]:
            patcher = patch.object(module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(module.PartAssemblyWizard, 'candidates',
                               lambda w: [p for p in w.sources.parts if p['role'] == w._role()])
        patcher.start()
        self.addCleanup(patcher.stop)
        w = module.PartAssemblyWizard(None, sources)
        def cleanup():
            w.reject()
            w.deleteLater()
            QCoreApplication.sendPostedEvents(w, QEvent.Type.DeferredDelete)
        self.addCleanup(cleanup)
        for part in sources.parts:
            w._step = next(i for i, value in enumerate(module.STEPS) if value[0] == part['role'])
            w.choose(part)
        w._step = module.TURRET_STEP_INDEX
        w._refresh_step()
        return w

    def enter(self):
        w = self.make()
        self.assertTrue(w.next_step())
        self.assertEqual(w.current_step(), 6)
        self.assertEqual(w.result(), 0)
        return w

    def test_source_exact_and_shared_fallback(self):
        s = Sources()
        self.assertEqual(module._chassis_speed_source(s, s.parts[1])[0], 26)
        self.assertEqual(module._chassis_speed_source(s, dict(s.parts[1], label='Linked'))[0], 26.125)
        speed, note = module._chassis_speed_source(s, dict(s.parts[1], label='Missing'))
        self.assertEqual(speed, 30)
        self.assertIn('缺省', note)

    def test_source_precision_retained_across_steps_and_new_instance(self):
        w = self.enter()
        self.assertEqual(w.chassis_speed_input.value(), 26)
        w.chassis_speed_input.setValue(30.123)
        self.assertEqual(w.chassis_performance['rotation_speed'], 30.123)
        w.previous_step()
        w.next_step()
        self.assertEqual(w.chassis_speed_input.value(), 30.123)
        w.previous_step()
        old = w._role_instance('chassis')
        w._instances.remove(old)
        w._add_instance('chassis', copy.deepcopy(old['part']))
        w.next_step()
        self.assertEqual(w.chassis_speed_input.value(), 30.123)
        w.previous_step()
        w._role_instance('chassis')['part'] = dict(old['part'], label='Linked')
        w.next_step()
        self.assertEqual(w.chassis_speed_input.value(), 26.125)

    def test_real_seconds_irregular_frames_pause_and_direction(self):
        w = self.enter()
        w.chassis_speed_input.setValue(30)
        for delta in (0.03, 0.17, 0.4, 0.11, 0.29):
            w._advance_chassis(delta)
        self.assertAlmostEqual(w._chassis_deg, 30)
        w.chassis_auto.setChecked(False)
        w._advance_chassis(50)
        self.assertAlmostEqual(w._chassis_deg, 30)
        with patch.object(module.time, 'perf_counter', return_value=100):
            w.chassis_auto.setChecked(True)
        with patch.object(module.time, 'perf_counter', return_value=100.5):
            w._advance_chassis()
        self.assertAlmostEqual(w._chassis_deg, 45)
        w.chassis_direction.setCurrentIndex(1)
        w._advance_chassis(0.5)
        self.assertAlmostEqual(w._chassis_deg, 30)

    def test_all_instances_outer_matrix_neutral_data_and_exit_restore(self):
        w = self.enter()
        chassis = w._role_instance('chassis')
        chassis['position'] = [3.0, 0.0, 4.0]
        duplicate = w._add_instance('hull', w._chosen['hull'], position=[2, 0, 1])
        w._import_instance(duplicate)
        w._update_viewport(reframe=False)
        neutral = {i['instance_id']: w._instance_matrix(i).copy() for i in w._instances}
        data = copy.deepcopy(w._instances)
        imports = len(w.sources.imported)
        w.chassis_speed_input.setValue(30)
        w._advance_chassis(1)
        outer = module.yaw_rotation(w._instance_world_position(chassis), 30)
        for instance in w._instances:
            np.testing.assert_allclose(w._instance_matrix(instance), outer @ neutral[instance['instance_id']])
        self.assertEqual(w._instances, data)
        self.assertEqual(len(w.sources.imported), imports)
        w.previous_step()
        self.assertEqual(w._chassis_deg, 0)
        self.assertFalse(w.chassis_timer.isActive())
        self.assertIsNone(w._chassis_clock)
        for instance in w._instances:
            np.testing.assert_allclose(w._instance_matrix(instance), neutral[instance['instance_id']])

    def test_addon_prepared_once_ticks_without_reimport_and_resets_on_exit(self):
        w = self.make()
        with patch('tank_workshop.chassis_motion_preview.ChassisMotionPreview') as addon:
            addon.return_value.advance.return_value = {}
            w.next_step()
            self.assertEqual(addon.call_count, 1)
            w._refresh_step()
            self.assertEqual(addon.call_count, 1)
            w.chassis_speed_input.setValue(30)
            w._advance_chassis(1)
            addon.return_value.advance.assert_called_with(30.0)
            w.previous_step()
            addon.return_value.reset.assert_called_once()
            self.assertEqual(w._chassis_motion_overrides, {})

    def test_mobility_distance_slider_braking_and_exit_cleanup(self):
        from unittest.mock import Mock
        w = self.enter()
        w.next_step()
        w.mobility_timer.stop()
        motion = Mock()
        motion.advance_distance.return_value = {}
        w._mobility_motion = motion
        with patch.object(w, '_update_mobility_source_note') as prediction:
            w._advance_mobility(1.0)
            prediction.assert_not_called()
        distance = w._mobility_result['distance_delta_m']
        motion.advance_distance.assert_called_once_with(distance)
        self.assertAlmostEqual(w._mobility_scene.distance, distance)
        w.mobility_sliders['power_factor'].setValue(150)
        self.assertEqual(w.mobility_inputs['power_factor'].value(), 1.5)
        self.assertEqual(w.mobility_performance['power_factor'], 1.5)
        w.mobility_inputs['terrain_factor'].setValue(2)
        self.assertEqual(w.mobility_sliders['terrain_factor'].value(), 200)
        speed = w._mobility_speed
        w.mobility_brake.setChecked(True)
        w._advance_mobility(.1)
        self.assertLess(w._mobility_speed, speed)
        w.previous_step()
        motion.reset.assert_called_once()
        self.assertFalse(w.mobility_timer.isActive())
        self.assertIsNone(w._mobility_motion)
        self.assertEqual(w._mobility_motion_overrides, {})

    def test_mobility_stage_follows_chassis_and_finishes_into_armor(self):
        w = self.enter()
        w.chassis_speed_input.setValue(31.25)
        self.assertTrue(w.next_step())
        self.assertEqual(w.current_step(), module.MOBILITY_STEP_INDEX)
        self.assertTrue(w.mobility_timer.isActive())
        w.mobility_forward.setValue(67.5)
        w.mobility_backward.setValue(22.5)
        self.assertEqual(w.mobility_performance,
                         {'version': 1, 'forward': 67.5, 'backward': 22.5,
                          'power_factor': 1.0, 'mass_factor': 1.0,
                          'terrain_factor': 1.0, 'brake_factor': 1.0,
                          'climb_angle': 25.0})
        w._advance_mobility(1.0)
        self.assertGreater(w._mobility_speed, 0)
        scene_items = [i for i in w.preview_viewport.items if i.get('scene_prop')]
        self.assertTrue(scene_items)
        first = {i['id']: i['matrix'].copy() for i in scene_items}
        travelled = w._mobility_scene.distance
        w._advance_mobility(1.0)
        self.assertGreater(w._mobility_scene.distance, travelled)
        moved = [i for i in scene_items if not np.allclose(i['matrix'], first[i['id']])]
        self.assertTrue(moved)
        self.assertIn('km/h', w.mobility_hud.text())
        w.mobility_reverse.setChecked(True)
        self.assertIn('倒车', w.mobility_hud.text())
        after_reverse = w._mobility_scene.distance
        w._advance_mobility(1.0)
        self.assertNotEqual(w._mobility_scene.distance, after_reverse)
        self.assertEqual(w.chassis_performance['rotation_speed'], 31.25)
        tank_items = [i for i in w.preview_viewport.items if not i.get('scene_prop')]
        self.assertTrue(all(('positions' in i) or i.get('empty') for i in tank_items))
        w.previous_step()
        self.assertFalse(any(i.get('scene_prop') for i in w.preview_viewport.items))
        self.assertEqual(w.current_step(), module.CHASSIS_STEP_INDEX)
        self.assertTrue(w.next_step())
        self.assertEqual(w.mobility_forward.value(), 67.5)
        self.assertEqual(w.mobility_backward.value(), 22.5)
        self.assertTrue(w.next_step())
        self.assertEqual(w.result(), w.DialogCode.Accepted)
        self.assertTrue(w.armor_stage_requested)
        self.assertFalse(w.mobility_timer.isActive())

    def test_speed_limits_xml_and_validation(self):
        from tank_workshop.mobility_performance import apply_mobility_performance
        vehicle = ET.fromstring('<Tank><speedLimits><forward>40</forward><backward>15</backward></speedLimits></Tank>')
        scene = type('SceneFixture', (), {'settings': {'mobility_performance':
                {'version': 1, 'forward': 67.5, 'backward': 22.5}}})()
        report = apply_mobility_performance(scene, vehicle)
        self.assertEqual(vehicle.findtext('speedLimits/forward'), '67.5')
        self.assertEqual(vehicle.findtext('speedLimits/backward'), '22.5')
        self.assertEqual(report['paths'], ['speedLimits/forward', 'speedLimits/backward'])
        for value in (-1, float('nan'), float('inf'), True):
            scene.settings['mobility_performance'] = {'version': 1, 'forward': value, 'backward': 10}
            with self.assertRaises(ValueError):
                apply_mobility_performance(scene, vehicle)

    def test_same_vehicle_default_chassis_and_done_stop(self):
        w = self.make()
        w._step = 1
        w._chosen['chassis'] = None
        w._instances = [i for i in w._instances if i['role'] != 'chassis']
        w._refresh_step()
        self.assertEqual(w._chosen['chassis'], w.sources.parts[1])
        w._step = module.CHASSIS_STEP_INDEX
        w._refresh_step()
        w._advance_chassis(1)
        self.assertTrue(w.next_step())
        self.assertEqual(w.current_step(), module.MOBILITY_STEP_INDEX)
        self.assertTrue(w.next_step())
        self.assertEqual(w.result(), w.DialogCode.Accepted)
        self.assertFalse(w.chassis_timer.isActive())
        self.assertEqual(w._chassis_deg, 0)
        self.assertEqual(w.chassis_performance['source_part'], w.sources.parts[1])

    def test_selection_pivots_and_all_model_edits_locked(self):
        w = self.enter()
        before = copy.deepcopy(w._instances)
        self.assertFalse(w.in_locked_stage())
        self.assertIsNone(w.pivot_instance())
        for instance in w._instances:
            self.assertFalse(w.select_instance(instance['instance_id']))
            w._on_picked(instance['instance_id'])
        for mode in 'GRS':
            self.assertFalse(w._begin_transform(mode))
        self.assertFalse(w.undo())
        self.assertFalse(w.delete_selected())
        self.assertIsNone(w.duplicate_selected())
        self.assertEqual(w._instances, before)
        self.assertEqual(w.preview_viewport.selected, set())
        self.assertEqual(w.preview_viewport.selectable_ids, set())
        self.assertFalse(w.preview_viewport.gizmo_enabled)
        self.assertFalse(any(item.get('pivot_marker') for item in w.preview_viewport.items))
        self.assertEqual(w.chassis_speed_input.decimals(), 3)
        self.assertEqual(w.chassis_direction.count(), 2)


if __name__ == '__main__':
    unittest.main()
