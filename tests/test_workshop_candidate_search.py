"""Search box filtering the part candidate list."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from tank_workshop.part_wizard import PITCH_STEP_INDEX, PartAssemblyWizard


def part(vehicle, role, label, nation='ussr'):
    return {'nation': nation, 'vehicle': vehicle, 'role': role, 'label': label,
            'model': 'vehicles/russian/%s/normal/lod0/%s.model' % (vehicle, label)}


class Sources:
    def __init__(self):
        self.parts = {
            'Alpha': [part('Alpha', 'hull', 'Hull'), part('Alpha', 'chassis', 'Chassis_A'),
                      part('Alpha', 'gun', 'Gun_A')],
            'Bravo': [part('Bravo', 'hull', 'Hull'), part('Bravo', 'chassis', 'Chassis_B'),
                      part('Bravo', 'gun', 'Gun_B')],
            'Charlie': [part('Charlie', 'hull', 'Hull'), part('Charlie', 'chassis', 'Chassis_C'),
                        part('Charlie', 'gun', 'Gun_C')],
        }

    def catalog(self, nation):
        return [{'name': name} for name in self.parts]

    def xml(self, path, packed=False):
        from tank_workshop.native import parse_xml
        return parse_xml(b'<root><chassis><Chassis_A><hullPosition>0 0.9 0</hullPosition>'
                         b'</Chassis_A></chassis><hull><turretPositions><turret>0 0.7 0</turret>'
                         b'</turretPositions></hull><turrets0><Turret_A><gunPosition>0 0.2 0.8'
                         b'</gunPosition><guns><Gun_A/></guns></Turret_A></turrets0></root>')


def fake_import(scene, sources, part_dict, cache_root):
    node = scene.add_empty(part_dict['label'])
    node.role = part_dict['role']
    node.settings.update(source_role=part_dict['role'], source_model=part_dict['model'])
    return [node]


class SearchTests(unittest.TestCase):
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

    def test_typing_filters_by_vehicle_and_clearing_restores(self):
        w = self.make()
        self.assertEqual(len(w.visible_candidates()), 3)
        w.search_box.setText('bra')
        self.assertEqual([i.data(Qt.ItemDataRole.UserRole)['vehicle'] for i in w.visible_candidates()],
                         ['Bravo'])
        self.assertEqual(w.search_status.text(), '1 / 3')
        w.search_box.clear()
        self.assertEqual(len(w.visible_candidates()), 3)
        self.assertEqual(w.search_status.text(), '3 / 3')

    def test_filter_is_case_insensitive_and_matches_labels(self):
        w = self.make()
        w.search_box.setText('CHARLIE')
        self.assertEqual(len(w.visible_candidates()), 1)
        w.search_box.setText('hull')
        self.assertEqual(len(w.visible_candidates()), 3)
        w.search_box.setText('nothing-like-this')
        self.assertEqual(w.visible_candidates(), [])
        self.assertEqual(w.search_status.text(), '0 / 3')

    def test_enter_picks_the_first_visible_match(self):
        w = self.make()
        w.search_box.setText('charl')
        w.search_box.returnPressed.emit()
        self.assertIsNotNone(w._chosen['hull'])
        self.assertEqual(w._chosen['hull']['vehicle'], 'Charlie')
        self.assertEqual([i['role'] for i in w._instances], ['hull'])

    def test_filter_resets_on_the_next_step(self):
        w = self.make()
        w.search_box.setText('alpha')
        w.choose(next(i.data(Qt.ItemDataRole.UserRole) for i in w.visible_candidates()))
        w.next_step()
        self.assertEqual(w.search_box.text(), '')
        self.assertEqual(len(w.visible_candidates()), 3)
        self.assertEqual(w._chosen['chassis']['vehicle'], 'Alpha')   # default chassis kept

    def test_search_hides_during_the_locked_stages(self):
        w = self.make()
        w.choose(next(p for p in w.candidates() if p['vehicle'] == 'Alpha'))
        w.next_step()
        w.next_step()                       # skip turret step content
        w.skip_checkbox.setChecked(True)
        w.next_step()
        w.choose(next(p for p in w.candidates() if p['vehicle'] == 'Alpha'))
        w.next_step()
        self.assertEqual(w.current_step(), PITCH_STEP_INDEX)
        self.assertFalse(w.search_row.isVisibleTo(w))
        w.previous_step()
        self.assertTrue(w.search_row.isVisibleTo(w))


if __name__ == '__main__':
    unittest.main()
