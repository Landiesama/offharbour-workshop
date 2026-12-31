"""Exact numeric entry beside the pitch and traverse sliders."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

import numpy as np
from PySide6.QtWidgets import QApplication

from tank_workshop.part_wizard import PartAssemblyWizard

VEHICLE_XML = (b'<root><chassis><Chassis_A><hullPosition>0 0.9 0</hullPosition></Chassis_A></chassis>'
               b'<hull><turretPositions><turret>0 0.7 0</turret></turretPositions></hull>'
               b'<turrets0><Turret_A><gunPosition>0 0.2 0.8</gunPosition>'
               b'<guns><Gun_A><turretYawLimits>-12 12</turretYawLimits>'
               b'<pitchLimits><minPitch>-6</minPitch><maxPitch>17</maxPitch></pitchLimits>'
               b'</Gun_A></guns></Turret_A></turrets0></root>')


class Sources:
    def __init__(self):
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
        return parse_xml(VEHICLE_XML)


def fake_import(scene, sources, part, cache_root):
    node = scene.add_empty(part['label'])
    node.role = part['role']
    node.settings.update(source_role=part['role'], source_model=part['model'])
    return [node]


class DegreeEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self):
        import tank_workshop.part_wizard as module
        self.addCleanup(setattr, module, 'import_part', module.import_part)
        module.import_part = fake_import
        self.addCleanup(setattr, module, 'list_vehicle_parts', module.list_vehicle_parts)
        module.list_vehicle_parts = lambda sources, nation, vehicle: sources.parts[vehicle]
        wizard = PartAssemblyWizard(None, Sources(), 'ussr')
        for timer in ('pitch_timer', 'turret_timer'):
            self.addCleanup(getattr(wizard, timer).stop)
        self.addCleanup(wizard.reject)
        return wizard

    def to_pitch(self):
        w = self.make()
        w.choose(w.candidates()[0]); w.next_step()
        w.choose(w.candidates()[0]); w.next_step()
        w.skip_checkbox.setChecked(True); w.next_step()
        w.choose(w.candidates()[0]); w.next_step()
        return w

    def to_turret(self):
        w = self.to_pitch()
        w.next_step()
        return w

    def test_boxes_sit_next_to_sliders_and_show_source_values(self):
        w = self.to_pitch()
        self.assertEqual(w.elev_value.value(), 17.0)
        self.assertEqual(w.depress_value.value(), 6.0)
        self.assertEqual(w.elev_value.suffix(), '°')
        self.assertEqual(w.depress_value.suffix(), '°')
        self.assertEqual((w.elev_value.minimum(), w.elev_value.maximum()), (0.0, 90.0))
        self.assertEqual((w.depress_value.minimum(), w.depress_value.maximum()), (0.0, 30.0))

    def test_typing_an_exact_angle_drives_slider_and_preview(self):
        w = self.to_pitch()
        gun = next(i['instance_id'] for i in w._instances if i['role'] == 'gun')
        before = next(i['matrix'] for i in w.preview_viewport.items if i['id'] == gun).copy()
        w.elev_value.setValue(37.5)
        self.assertEqual(w.elev_slider.value(), 375)
        self.assertAlmostEqual(w._pitch_deg, 37.5)
        self.assertEqual(w.pitch_limits['max_pitch'], 37.5)
        after = next(i['matrix'] for i in w.preview_viewport.items if i['id'] == gun)
        self.assertFalse(np.allclose(after, before))
        w.depress_value.setValue(12.5)
        self.assertEqual(w.depress_slider.value(), 125)
        self.assertAlmostEqual(w._pitch_deg, -12.5)
        self.assertEqual(w.pitch_limits['min_pitch'], -12.5)

    def test_box_clamps_to_its_range_and_slider_moves_box_back(self):
        w = self.to_pitch()
        w.elev_value.setValue(999)                     # spin box clamps to 90
        self.assertEqual(w.elev_value.value(), 90.0)
        self.assertEqual(w.elev_slider.value(), 900)
        w.elev_slider.setValue(250)                    # dragging updates the box
        self.assertEqual(w.elev_value.value(), 25.0)
        self.assertAlmostEqual(w._pitch_deg, 25.0)

    def test_traverse_boxes_accept_exact_limits(self):
        w = self.to_turret()
        self.assertEqual(w.left_value.value(), 12.0)
        self.assertEqual(w.right_value.value(), 12.0)
        w.left_value.setValue(21.5)
        w.right_value.setValue(33.0)
        self.assertEqual((w.left_slider.value(), w.right_slider.value()), (215, 330))
        self.assertEqual(w.turret_limits, {'full_rotation': False, 'yaw_min': -21.5, 'yaw_max': 33.0, 'rotation_speed': 30.0})

    def test_yaw_angle_box_follows_the_limited_range(self):
        w = self.to_turret()
        w.set_yaw_preview(-10.0)
        self.assertEqual(w.yaw_value.value(), -10.0)
        w.yaw_value.setValue(9.0)
        self.assertEqual(w.yaw_slider.value(), 90)
        self.assertAlmostEqual(w._yaw_deg, 9.0)
        # Outside the traverse limit the box cannot leave the allowed span.
        self.assertEqual(w.yaw_value.minimum(), -12.0)
        self.assertEqual(w.yaw_value.maximum(), 12.0)

    def test_animation_keeps_the_yaw_box_in_step(self):
        w = self.to_turret()
        w._advance_turret()
        self.assertAlmostEqual(w.yaw_value.value(), round(w._yaw_deg, 1), places=1)


if __name__ == '__main__':
    unittest.main()
