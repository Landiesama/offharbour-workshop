"""The chassis step starts with the hull's own chassis, and stays changeable."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

from PySide6.QtWidgets import QApplication

from tank_workshop.part_wizard import PartAssemblyWizard


def part(vehicle, role, label):
    return {'nation': 'ussr', 'vehicle': vehicle, 'role': role, 'label': label,
            'model': 'vehicles/russian/%s/normal/lod0/%s.model' % (vehicle, label)}


class Sources:
    """Two vehicles: Car has a hull and its own chassis, Other has another chassis."""

    def __init__(self):
        self.parts = {
            'Car': [part('Car', 'hull', 'Hull'),
                    part('Car', 'chassis', 'Chassis_Car'),
                    part('Car', 'gun', 'Gun_Car')],
            'Other': [part('Other', 'hull', 'Hull'),
                      part('Other', 'chassis', 'Chassis_Other')],
        }

    def catalog(self, nation):
        return [{'name': name} for name in self.parts]

    def xml(self, path, packed=False):
        from tank_workshop.native import parse_xml
        return parse_xml(b'<root><chassis><Chassis_Car><hullPosition>0 0.9 0</hullPosition>'
                         b'</Chassis_Car><Chassis_Other><hullPosition>0 1.1 0</hullPosition>'
                         b'</Chassis_Other></chassis>'
                         b'<hull><turretPositions><turret>0 0.7 0</turret></turretPositions></hull>'
                         b'<turrets0><Turret_A><gunPosition>0 0.2 0.8</gunPosition>'
                         b'<guns><Gun_A/></guns></Turret_A></turrets0></root>')


def fake_import(scene, sources, part_dict, cache_root):
    node = scene.add_empty(part_dict['label'])
    node.role = part_dict['role']
    node.settings.update(source_role=part_dict['role'], source_model=part_dict['model'])
    return [node]


class ChassisDefaultTests(unittest.TestCase):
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
        self.addCleanup(wizard.pitch_timer.stop)
        self.addCleanup(wizard.turret_timer.stop)
        self.addCleanup(wizard.reject)
        return wizard

    def choose_hull(self, w, vehicle='Car'):
        hull = next(p for p in w.candidates() if p['vehicle'] == vehicle)
        w.choose(hull)
        return hull

    def test_chassis_step_pre_installs_the_hulls_own_chassis(self):
        w = self.make()
        self.choose_hull(w)
        w.next_step()
        self.assertEqual(w.current_step(), 1)
        self.assertEqual(w._chosen['chassis']['vehicle'], 'Car')
        self.assertEqual(w._chosen['chassis']['label'], 'Chassis_Car')
        roles = [i['role'] for i in w._instances]
        self.assertIn('chassis', roles)
        # The list shows the default as the current selection.
        self.assertIsNotNone(w.candidate_list.currentItem())
        self.assertEqual(w.candidate_list.currentItem().data(0x0100)['label'], 'Chassis_Car')

    def test_user_can_replace_the_default_and_it_sticks(self):
        w = self.make()
        self.choose_hull(w)
        w.next_step()
        other = next(p for p in w.candidates() if p['vehicle'] == 'Other')
        w.choose(other)
        self.assertEqual(w._chosen['chassis']['label'], 'Chassis_Other')
        # Going forward and back must not revert to the hull's own chassis.
        w.next_step()
        w.previous_step()
        self.assertEqual(w._chosen['chassis']['label'], 'Chassis_Other')
        self.assertEqual(len([i for i in w._instances if i['role'] == 'chassis']), 1)

    def test_changing_the_hull_refreshes_an_untouched_default(self):
        w = self.make()
        self.choose_hull(w, 'Car')
        w.next_step()
        self.assertEqual(w._chosen['chassis']['label'], 'Chassis_Car')
        w.previous_step()
        self.choose_hull(w, 'Other')          # the default was never touched
        w.next_step()
        self.assertEqual(w._chosen['chassis']['label'], 'Chassis_Other')
        self.assertEqual(len([i for i in w._instances if i['role'] == 'chassis']), 1)

    def test_explicit_choice_survives_a_hull_change(self):
        w = self.make()
        self.choose_hull(w, 'Car')
        w.next_step()
        w.choose(next(p for p in w.candidates() if p['vehicle'] == 'Other'))
        w.previous_step()
        self.choose_hull(w, 'Car')
        w.next_step()
        self.assertEqual(w._chosen['chassis']['label'], 'Chassis_Other')

    def test_hull_without_a_chassis_just_leaves_the_step_empty(self):
        w = self.make()
        self.choose_hull(w, 'Other')
        w.next_step()
        self.assertEqual(w._chosen['chassis']['label'], 'Chassis_Other')  # Other has one
        w.previous_step()
        hull = next(p for p in w.candidates() if p['vehicle'] == 'Car')
        w.choose(hull)
        w.next_step()
        self.assertEqual(w._chosen['chassis']['label'], 'Chassis_Car')


if __name__ == '__main__':
    unittest.main()
