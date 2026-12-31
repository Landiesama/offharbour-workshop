"""Stage two of the linear guide: the barrel pitches, every part position locks."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

import numpy as np
from PySide6.QtWidgets import QApplication, QDialog

from tank_workshop.part_wizard import (PITCH_STEP_INDEX, PartAssemblyWizard,
                                       gun_pitch_limits, pitch_rotation)

VEHICLE_XML = (b'<root><chassis><Chassis_A><hullPosition>0 0.9 0</hullPosition></Chassis_A></chassis>'
               b'<hull><turretPositions><turret>0 0.715476 0.6685</turret></turretPositions></hull>'
               b'<turrets0><Turret_A><gunPosition>0 0.20942 0.8174</gunPosition></Turret_A></turrets0>'
               b'<guns0><gun><pitchLimits><minPitch>-6</minPitch><maxPitch>17</maxPitch>'
               b'</pitchLimits></gun></guns0></root>')


class Sources:
    def __init__(self, high=False):
        self.high = high
        self.parts = {'Car': [
            {'nation': 'ussr', 'vehicle': 'Car', 'role': 'hull', 'label': 'Hull',
             'model': 'vehicles/russian/Car/normal/lod0/Hull.model'},
            {'nation': 'ussr', 'vehicle': 'Car', 'role': 'chassis', 'label': 'Chassis_A',
             'model': 'vehicles/russian/Car/normal/lod0/Chassis.model'},
            {'nation': 'ussr', 'vehicle': 'Car', 'role': 'turret', 'label': 'Turret_A',
             'model': 'vehicles/russian/Car/normal/lod0/Turret_01.model'},
            {'nation': 'ussr', 'vehicle': 'Car', 'role': 'gun', 'label': 'Gun_A',
             'model': 'vehicles/russian/Car/normal/lod0/Gun_01.model'}]}

    def catalog(self, nation):
        return [{'name': name} for name in self.parts]

    def xml(self, path, packed=False):
        from tank_workshop.native import parse_xml
        if self.high:
            return parse_xml(VEHICLE_XML.replace(b'<maxPitch>17</maxPitch>', b'<maxPitch>120</maxPitch>')
                             .replace(b'<minPitch>-6</minPitch>', b'<minPitch>-45</minPitch>'))
        return parse_xml(VEHICLE_XML)


def fake_import(scene, sources, part, cache_root):
    node = scene.add_empty(part['label'])
    node.role = part['role']
    node.settings.update(source_role=part['role'], source_model=part['model'])
    return [node]


class PitchStageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, high=False):
        import tank_workshop.part_wizard as module
        self.addCleanup(setattr, module, 'import_part', module.import_part)
        module.import_part = fake_import
        self.addCleanup(setattr, module, 'list_vehicle_parts', module.list_vehicle_parts)
        module.list_vehicle_parts = lambda sources, nation, vehicle: sources.parts[vehicle]
        wizard = PartAssemblyWizard(None, Sources(high=high), 'ussr')
        self.addCleanup(wizard.pitch_timer.stop)

        def cleanup():
            wizard.pitch_timer.stop()
            wizard.reject()
        self.addCleanup(cleanup)
        return wizard

    def ready(self, gun=True, high=False):
        """Walk the four picker steps; returns the wizard sitting on the gun step."""
        w = self.make(high=high)
        w.choose(w.candidates()[0]); w.next_step()
        w.choose(w.candidates()[0]); w.next_step()
        w.skip_checkbox.setChecked(True); w.next_step()
        if gun:
            w.choose(w.candidates()[0])
        return w

    def on_stage_two(self, high=False):
        w = self.ready(high=high)
        self.assertTrue(w.next_step())
        return w

    @staticmethod
    def roles(w):
        return {i['role']: i['instance_id'] for i in w._instances}

    def matrix(self, w, instance_id):
        return next(i['matrix'] for i in w.preview_viewport.items if i['id'] == instance_id)

    def test_gun_step_leads_into_stage_two(self):
        w = self.on_stage_two()
        self.assertEqual(w.current_step(), PITCH_STEP_INDEX)
        self.assertTrue(w.in_pitch_stage())
        self.assertIn('调整你的炮管', w.step_title())
        self.assertTrue(w.pitch_panel.isVisibleTo(w))
        self.assertFalse(w.candidate_list.isVisibleTo(w))
        self.assertTrue(w.pitch_timer.isActive())
        self.assertEqual(w.next_button.text(), '下一步')   # stage three follows

    def test_sliders_start_at_the_source_pitch_limits(self):
        w = self.on_stage_two()
        self.assertEqual(w.elev_slider.value(), 170)     # 17.0 degrees
        self.assertEqual(w.depress_slider.value(), 60)   # 6.0 degrees
        self.assertEqual(w.pitch_limits, {'max_pitch': 17.0, 'min_pitch': -6.0})

    def test_sliders_keep_headroom_up_to_90_and_30(self):
        w = self.on_stage_two()
        self.assertEqual(w.elev_slider.maximum(), 900)     # 90° elevation
        self.assertEqual(w.depress_slider.maximum(), 300)  # 30° depression
        w.elev_slider.setValue(900)
        w.depress_slider.setValue(300)
        self.assertEqual(w.pitch_limits, {'max_pitch': 90.0, 'min_pitch': -30.0})
        self.assertAlmostEqual(w._pitch_deg, -30.0)

    def test_source_limits_beyond_the_caps_are_clamped(self):
        w = self.on_stage_two(high=True)
        self.assertEqual(w.elev_slider.value(), 900)     # clamped from 120°
        self.assertEqual(w.depress_slider.value(), 300)  # clamped from 45°
        self.assertEqual(w.elev_value.value(), 90.0)      # clamped from 120°
        self.assertEqual(w.depress_value.value(), 30.0)   # clamped from 45°

    def test_slider_drives_the_gun_matrix_only(self):
        w = self.on_stage_two()
        ids = self.roles(w)
        hull_before = self.matrix(w, ids['hull']).copy()
        chassis_before = self.matrix(w, ids['chassis']).copy()
        gun_before = self.matrix(w, ids['gun']).copy()
        w.set_pitch_preview(10.0)
        self.assertAlmostEqual(w._pitch_deg, 10.0)
        np.testing.assert_allclose(self.matrix(w, ids['hull']), hull_before, atol=1e-12)
        np.testing.assert_allclose(self.matrix(w, ids['chassis']), chassis_before, atol=1e-12)
        gun_after = self.matrix(w, ids['gun'])
        self.assertFalse(np.allclose(gun_after, gun_before))
        # The pivot origin itself does not move while the barrel swings.
        np.testing.assert_allclose(gun_after[:3, 3], gun_before[:3, 3], atol=1e-9)
        # +10 degrees lifts the barrel: a forward point gains height, not loses it.
        forward = gun_after @ np.array([0.0, 0.0, 1.0, 1.0])
        self.assertGreater(forward[1] - gun_before[2, 3], 0.0)

    def test_slider_change_is_immediate_and_moves_the_barrel(self):
        w = self.on_stage_two()
        gun = self.roles(w)['gun']
        w.elev_slider.setValue(120)          # emitted as if the user dragged it
        self.assertAlmostEqual(w._pitch_deg, 12.0)
        self.assertEqual(w.elev_value.value(), 12.0)
        self.assertIn('+12.0', w.pitch_angle_label.text())
        raised = self.matrix(w, gun).copy()
        w.depress_slider.setValue(50)
        self.assertAlmostEqual(w._pitch_deg, -5.0)
        self.assertFalse(np.allclose(self.matrix(w, gun), raised))

    def test_auto_sweep_swings_between_limits(self):
        w = self.on_stage_two()
        angles = [w._advance_pitch() for _ in range(120)]
        self.assertGreaterEqual(min(angles), -6.0 - 1e-9)
        self.assertLessEqual(max(angles), 17.0 + 1e-9)
        self.assertGreater(len({round(a, 3) for a in angles}), 5)
        w.auto_sweep.setChecked(False)
        self.assertFalse(w.pitch_timer.isActive())

    def test_positions_locked_but_pivot_origin_movable(self):
        w = self.on_stage_two()
        ids = self.roles(w)
        marker = w.pivot_marker_id()
        self.assertFalse(w.select_instance(ids['hull']))
        self.assertFalse(w.select_instance(ids['gun']))
        self.assertEqual(w.preview_viewport.selected, {marker})
        self.assertEqual(w.preview_viewport.active, marker)
        self.assertFalse(w._begin_transform('R'))
        self.assertFalse(w._begin_transform('S'))
        self.assertIsNone(w.preview_viewport.modal_transform)
        self.assertTrue(w._begin_transform('G'))
        self.assertIsNotNone(w.preview_viewport.modal_transform)

    def test_delete_and_duplicate_locked(self):
        w = self.on_stage_two()
        w.select_instance(self.roles(w)['gun'])
        self.assertFalse(w.delete_selected())
        self.assertIsNone(w.duplicate_selected())
        self.assertEqual(len(w._instances), 3)

    def test_pivot_spin_moves_only_the_marker_not_the_gun(self):
        w = self.on_stage_two()
        ids = self.roles(w)
        hull_before = self.matrix(w, ids['hull']).copy()
        gun_before = self.matrix(w, ids['gun']).copy()
        trs = [(i['position'][:], i['rotation_deg'][:], i['scale'][:]) for i in w._instances]
        pivot_before = w.pivot_settings['gun']['world_position']
        w.pivot_spins[1].setValue(pivot_before[1] + 0.25)
        np.testing.assert_allclose(self.matrix(w, ids['gun']), gun_before, atol=1e-12)
        np.testing.assert_allclose(self.matrix(w, w.pivot_marker_id())[:3, 3],
                                   np.array(pivot_before) + [0, .25, 0], atol=1e-5)
        self.assertEqual(trs, [(i['position'], i['rotation_deg'], i['scale']) for i in w._instances])
        np.testing.assert_allclose(self.matrix(w, ids['hull']), hull_before, atol=1e-12)

    def test_finish_records_pitch_limits_and_closes(self):
        w = self.on_stage_two()
        w.elev_slider.setValue(125)
        w.depress_slider.setValue(35)
        self.assertTrue(w.finish())
        self.assertEqual(w.pitch_limits, {'max_pitch': 12.5, 'min_pitch': -3.5})
        self.assertEqual(w.result(), QDialog.DialogCode.Accepted)
        self.assertFalse(w.pitch_timer.isActive())
        gun = next(i for i in w._instances if i['role'] == 'gun')
        self.assertEqual(gun['pitch_limits'], {'max_pitch': 12.5, 'min_pitch': -3.5})

    def test_previous_step_returns_to_gun_and_stops_the_sweep(self):
        w = self.on_stage_two()
        self.assertTrue(w.previous_step())
        self.assertEqual(w.current_step(), PITCH_STEP_INDEX - 1)
        self.assertFalse(w.pitch_timer.isActive())
        self.assertFalse(w.pitch_panel.isVisibleTo(w))
        self.assertTrue(w.candidate_list.isVisibleTo(w))
        self.assertEqual([p['role'] for p in w.candidates()], ['gun'])

    def test_no_gun_routes_through_chassis_and_mobility_before_armor(self):
        w = self.ready(gun=False)
        self.assertTrue(w.next_step())
        from tank_workshop.part_wizard import CHASSIS_STEP_INDEX, MOBILITY_STEP_INDEX
        self.assertEqual(w.current_step(), CHASSIS_STEP_INDEX)
        self.assertTrue(w.next_step())
        self.assertEqual(w.current_step(), MOBILITY_STEP_INDEX)
        self.assertTrue(w.next_step())
        self.assertEqual(w.result(), QDialog.DialogCode.Accepted)
        self.assertNotIn('gun', [p['role'] for p in w.selected_parts])
        self.assertTrue(w.armor_stage_requested)


class PitchLimitTests(unittest.TestCase):
    def test_limits_come_from_the_vehicle_xml(self):
        self.assertEqual(gun_pitch_limits(Sources(), Sources().parts['Car'][3]), (-6.0, 17.0))

    def test_missing_limits_fall_back(self):
        class Bare:
            def xml(self, path, packed=False):
                from tank_workshop.native import parse_xml
                return parse_xml(b'<root><guns0><gun/></guns0></root>')
        part = {'nation': 'ussr', 'vehicle': 'Car', 'label': 'Gun_A'}
        self.assertEqual(gun_pitch_limits(Bare(), part), (-8.0, 20.0))
        self.assertEqual(gun_pitch_limits(Bare(), {}), (-8.0, 20.0))

    def test_pitch_rotation_keeps_the_pivot_and_lifts_the_barrel(self):
        pivot = np.array([0.0, 1.0, 0.5])
        matrix = pitch_rotation(pivot, 15.0)
        np.testing.assert_allclose((matrix @ np.r_[pivot, 1.0])[:3], pivot, atol=1e-12)
        forward = (matrix @ np.array([0.0, 0.0, 1.0, 0.0]))[:3]
        self.assertGreater(forward[1], 0.2)
        self.assertAlmostEqual(np.linalg.norm(forward), 1.0, places=9)


if __name__ == '__main__':
    unittest.main()
