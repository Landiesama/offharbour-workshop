"""Stage three: turret spins 360°, a casemate sweeps its left/right traverse."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

import numpy as np
from PySide6.QtWidgets import QApplication, QDialog

from tank_workshop.part_wizard import (TURRET_STEP_INDEX, PartAssemblyWizard,
                                       turret_yaw_limits, yaw_rotation)

VEHICLE_XML = (b'<root><chassis><Chassis_A><hullPosition>0 0.9 0</hullPosition></Chassis_A></chassis>'
               b'<hull><turretPositions><turret>0 0.715476 0.6685</turret></turretPositions></hull>'
               b'<turrets0><Turret_A><gunPosition>0 0.20942 0.8174</gunPosition>'
               b'<guns><Gun_A><turretYawLimits>-20 25</turretYawLimits>'
               b'<pitchLimits><minPitch>-6</minPitch><maxPitch>17</maxPitch></pitchLimits>'
               b'</Gun_A></guns></Turret_A></turrets0></root>')
# A freely turning turret simply omits turretYawLimits, as IS-3 does.
FREE_XML = (b'<root><chassis><Chassis_A><hullPosition>0 0.9 0</hullPosition></Chassis_A></chassis>'
            b'<hull><turretPositions><turret>0 0.715476 0.6685</turret></turretPositions></hull>'
            b'<turrets0><Turret_A><gunPosition>0 0.20942 0.8174</gunPosition>'
            b'<guns><Gun_A><pitchLimits><minPitch>-6</minPitch><maxPitch>17</maxPitch></pitchLimits>'
            b'</Gun_A></guns></Turret_A></turrets0></root>')


class Sources:
    def __init__(self, limited=True):
        self.limited = limited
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
        return parse_xml(VEHICLE_XML if self.limited else FREE_XML)


def fake_import(scene, sources, part, cache_root):
    node = scene.add_empty(part['label'])
    node.role = part['role']
    node.settings.update(source_role=part['role'], source_model=part['model'])
    return [node]


class TurretStageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, limited=True):
        import tank_workshop.part_wizard as module
        self.addCleanup(setattr, module, 'import_part', module.import_part)
        module.import_part = fake_import
        self.addCleanup(setattr, module, 'list_vehicle_parts', module.list_vehicle_parts)
        module.list_vehicle_parts = lambda sources, nation, vehicle: sources.parts[vehicle]
        wizard = PartAssemblyWizard(None, Sources(limited=limited), 'ussr')
        self.addCleanup(wizard.pitch_timer.stop)
        self.addCleanup(wizard.turret_timer.stop)
        self.addCleanup(wizard.reject)
        return wizard

    def on_stage_three(self, turret=True, limited=True):
        w = self.make(limited=limited)
        w.choose(w.candidates()[0]); w.next_step()          # hull
        w.choose(w.candidates()[0]); w.next_step()          # chassis
        if turret:
            w.choose(w.candidates()[0])
        else:
            w.skip_checkbox.setChecked(True)
        w.next_step()                                       # -> gun step
        w.choose(w.candidates()[0])                         # gun
        w.next_step()                                       # -> pitch
        w.next_step()                                       # -> turret origin
        return w

    @staticmethod
    def roles(w):
        return {i['role']: i['instance_id'] for i in w._instances}

    def matrix(self, w, instance_id):
        return next(i['matrix'] for i in w.preview_viewport.items if i['id'] == instance_id)

    def test_stage_three_opens_after_the_barrel_stage(self):
        w = self.on_stage_three()
        self.assertEqual(w.current_step(), TURRET_STEP_INDEX)
        self.assertTrue(w.in_turret_stage())
        self.assertTrue(w.turret_panel.isVisibleTo(w))
        self.assertFalse(w.pitch_panel.isVisibleTo(w))
        self.assertTrue(w.turret_timer.isActive())
        self.assertEqual(w.next_button.text(), '下一步')
        self.assertIn('调整炮塔原点', w.step_title())

    def test_turret_spins_full_turn_and_carries_the_gun(self):
        w = self.on_stage_three(limited=False)
        self.assertEqual((w.left_slider.value(), w.right_slider.value()), (1800, 1800))
        self.assertEqual(w._turret_limits_from_sliders()['full_rotation'], True)
        ids = self.roles(w)
        hull_before = self.matrix(w, ids['hull']).copy()
        chassis_before = self.matrix(w, ids['chassis']).copy()
        turret_before = self.matrix(w, ids['turret']).copy()
        gun_before = self.matrix(w, ids['gun']).copy()
        angles = []
        for _ in range(12):
            angles.append(w._advance_turret(0.04))
        self.assertGreater(len({round(a, 2) for a in angles}), 6)
        self.assertTrue(all(0 <= a < 360 for a in angles))
        self.assertFalse(np.allclose(self.matrix(w, ids['turret']), turret_before))
        self.assertFalse(np.allclose(self.matrix(w, ids['gun']), gun_before), '炮塔转动时主炮必须跟着走')
        np.testing.assert_allclose(self.matrix(w, ids['hull']), hull_before, atol=1e-12)
        np.testing.assert_allclose(self.matrix(w, ids['chassis']), chassis_before, atol=1e-12)
        # The pivot itself stays put while the turret turns.
        np.testing.assert_allclose(self.matrix(w, ids['turret'])[:3, 3], turret_before[:3, 3], atol=1e-9)

    def test_casemate_turret_sweeps_within_its_rotation_limit(self):
        w = self.on_stage_three(turret=False)
        self.assertFalse(w.has_turret_body())
        self.assertEqual(w.left_slider.value(), 200)     # 20.0 degrees
        self.assertEqual(w.right_slider.value(), 250)    # 25.0 degrees
        self.assertEqual(w._turret_limits_from_sliders()['full_rotation'], False)
        self.assertIn('隐形炮塔', w.status_label.text())
        gun = self.roles(w)['gun']
        before = self.matrix(w, gun).copy()
        angles = [w._advance_turret(0.04) for _ in range(120)]
        self.assertGreaterEqual(min(angles), -20.0 - 1e-9)
        self.assertLessEqual(max(angles), 25.0 + 1e-9)
        self.assertFalse(np.allclose(self.matrix(w, gun), before))

    def test_widening_the_limit_turns_the_sweep_into_a_full_turn(self):
        w = self.on_stage_three(turret=False)
        w.left_slider.setValue(1800)
        w.right_slider.setValue(1800)
        self.assertTrue(w._turret_limits_from_sliders()['full_rotation'])
        angles = [w._advance_turret(0.04) for _ in range(12)]
        self.assertGreater(len({round(a, 1) for a in angles}), 6)
        self.assertTrue(all(0 <= a < 360 for a in angles))

    def test_only_the_pivot_origin_can_move(self):
        w = self.on_stage_three()
        ids = self.roles(w)
        marker = w.pivot_marker_id()
        self.assertFalse(w.select_instance(ids['hull']))
        self.assertFalse(w.select_instance(ids['turret']))
        self.assertEqual(w.preview_viewport.selected, {marker})
        self.assertEqual(w.preview_viewport.active, marker)
        self.assertFalse(w._begin_transform('R'))
        self.assertFalse(w._begin_transform('S'))
        self.assertTrue(w._begin_transform('G'))
        self.assertIsNotNone(w.preview_viewport.modal_transform)
        w.preview_viewport.finish_transform(False)
        w._finish_transform(False)
        self.assertFalse(w.delete_selected())
        self.assertIsNone(w.duplicate_selected())

    def test_turret_pivot_spins_move_marker_without_moving_models(self):
        w = self.on_stage_three()
        ids = self.roles(w)
        before = {role: self.matrix(w, iid).copy() for role, iid in ids.items()}
        trs = [(i['position'][:], i['rotation_deg'][:], i['scale'][:]) for i in w._instances]
        pivot_before = w.pivot_settings['turret']['world_position']
        w.turret_pivot_spins[2].setValue(pivot_before[2] + 0.4)
        for role, iid in ids.items():
            np.testing.assert_allclose(self.matrix(w, iid), before[role], atol=1e-12)
        np.testing.assert_allclose(self.matrix(w, w.pivot_marker_id())[:3, 3],
                                   np.array(pivot_before) + [0, 0, .4], atol=1e-5)
        self.assertEqual(trs, [(i['position'], i['rotation_deg'], i['scale']) for i in w._instances])

    def test_yaw_slider_holds_then_animation_resumes(self):
        w = self.on_stage_three(limited=False)
        w.set_yaw_preview(90.0)
        self.assertAlmostEqual(w._yaw_deg, 90.0)
        gun = self.roles(w)['gun']
        held = self.matrix(w, gun).copy()
        w.yaw_slider.setValue(900)      # as if dragged
        np.testing.assert_allclose(self.matrix(w, gun), held, atol=1e-9)
        self.assertIn('+90.0', w.yaw_angle_label.text())

    def test_limited_turret_clamps_the_preview_angle(self):
        w = self.on_stage_three()
        self.assertAlmostEqual(w.set_yaw_preview(90.0), 25.0)
        self.assertAlmostEqual(w.set_yaw_preview(-90.0), -20.0)

    def test_finish_records_turret_limits(self):
        w = self.on_stage_three(limited=False)
        self.assertTrue(w.finish())
        self.assertEqual(w.turret_limits['full_rotation'], True)
        self.assertEqual(w.result(), QDialog.DialogCode.Accepted)
        self.assertFalse(w.turret_timer.isActive())

    def test_casemate_finish_records_edited_traverse(self):
        w = self.on_stage_three(turret=False)
        w.left_slider.setValue(120)
        w.right_slider.setValue(300)
        self.assertTrue(w.finish())
        self.assertEqual(w.turret_limits, {'full_rotation': False, 'yaw_min': -12.0, 'yaw_max': 30.0, 'rotation_speed': 30.0})

    def test_previous_step_returns_to_the_barrel_stage(self):
        w = self.on_stage_three(limited=False)
        self.assertTrue(w.previous_step())
        self.assertEqual(w.current_step(), TURRET_STEP_INDEX - 1)
        self.assertFalse(w.turret_timer.isActive())
        self.assertFalse(w.turret_panel.isVisibleTo(w))
        self.assertTrue(w.pitch_panel.isVisibleTo(w))


class TurretLimitTests(unittest.TestCase):
    def test_limited_turret_reads_the_source_traverse(self):
        self.assertEqual(turret_yaw_limits(Sources(limited=True), Sources().parts['Car'][3]), (-20.0, 25.0))

    def test_free_turret_has_no_limit(self):
        self.assertIsNone(turret_yaw_limits(Sources(limited=False), Sources().parts['Car'][3]))

    def test_missing_limits_are_treated_as_free_rotation(self):
        class Bare:
            def xml(self, path, packed=False):
                from tank_workshop.native import parse_xml
                return parse_xml(b'<root><turrets0><Turret_A><guns><Gun_A/></guns></Turret_A></turrets0></root>')
        self.assertIsNone(turret_yaw_limits(Bare(), Sources().parts['Car'][3]))
        self.assertIsNone(turret_yaw_limits(Bare(), {}))

    def test_yaw_rotation_turns_around_the_pivot(self):
        pivot = np.array([0.0, 1.0, 0.5])
        matrix = yaw_rotation(pivot, 90.0)
        np.testing.assert_allclose((matrix @ np.r_[pivot, 1.0])[:3], pivot, atol=1e-12)
        forward = (matrix @ np.array([0.0, 0.0, 1.0, 0.0]))[:3]
        np.testing.assert_allclose(forward, [1.0, 0.0, 0.0], atol=1e-9)
        self.assertAlmostEqual(np.linalg.norm(forward), 1.0, places=9)


if __name__ == '__main__':
    unittest.main()
