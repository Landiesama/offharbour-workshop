"""Four-step part wizard: step order, casemate skip, mount math, preview items."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

import numpy as np
from PySide6.QtWidgets import QApplication

from tank_workshop.core import Scene
from tank_workshop.hidden_turret import attach_hidden_turret
from tank_workshop.part_wizard import PartAssemblyWizard, assembly_offsets, chassis_hull_position

HULL_XML = (b'<root><chassis><Chassis_A><hullPosition>0 0.9 0</hullPosition></Chassis_A></chassis>'
            b'<hull><turretPositions><turret>0 0.715476 0.6685</turret></turretPositions></hull>'
            b'<turrets0><Turret_A><gunPosition>0 0.20942 0.8174</gunPosition></Turret_A></turrets0></root>')


class Sources:
    """Minimal source layer: catalog plus part listing per vehicle."""

    def __init__(self):
        self.parts = {
            'Hull_Car': [
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'hull', 'label': 'Hull',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Hull.model'},
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'chassis', 'label': 'Chassis_A',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Chassis.model'},
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'turret', 'label': 'Turret_A',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Turret_01.model'},
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'gun', 'label': 'Gun_A',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Gun_01.model'}],
        }
        self.imported = []

    def catalog(self, nation):
        return [{'name': name} for name in self.parts]

    def xml(self, path, packed=False):
        from tank_workshop.native import parse_xml
        if 'Missing' in str(path):
            raise FileNotFoundError(path)
        return parse_xml(HULL_XML)


def fake_import(scene, sources, part, cache_root):
    """Stand-in for the native importer so tests stay fast and offline."""
    node = scene.add_empty(part['label'])
    node.role = part['role']
    node.settings['source_role'] = part['role']
    node.settings['source_model'] = part['model']
    sources.imported.append(part['model'])
    return [node]


class OffsetsTests(unittest.TestCase):
    def test_offsets_chain_through_chassis_hull_turret_gun(self):
        s = Sources()
        chosen = {'chassis': s.parts['Hull_Car'][1], 'hull': s.parts['Hull_Car'][0],
                  'turret': s.parts['Hull_Car'][2], 'gun': s.parts['Hull_Car'][3]}
        offsets = assembly_offsets(s, chosen)
        self.assertEqual(offsets['chassis'], [0.0, 0.0, 0.0])
        self.assertEqual(offsets['hull'], [0.0, 0.9, 0.0])
        np.testing.assert_allclose(offsets['turret'], [0.0, 0.9 + 0.715476, 0.6685], atol=1e-9)
        np.testing.assert_allclose(offsets['gun'],
                                   [0.0, 0.9 + 0.715476 + 0.20942, 0.6685 + 0.8174], atol=1e-9)
        self.assertFalse(offsets['hidden_turret'])

    def test_missing_turret_keeps_gun_at_ring(self):
        s = Sources()
        chosen = {'chassis': s.parts['Hull_Car'][1], 'hull': s.parts['Hull_Car'][0],
                  'turret': None, 'gun': s.parts['Hull_Car'][3]}
        offsets = assembly_offsets(s, chosen)
        self.assertTrue(offsets['hidden_turret'])
        np.testing.assert_allclose(offsets['turret'], [0.0, 0.9 + 0.715476, 0.6685], atol=1e-9)
        np.testing.assert_allclose(offsets['gun'],
                                   [0.0, 0.9 + 0.715476 + 0.20942, 0.6685 + 0.8174], atol=1e-9)

    def test_chassis_hull_position_from_source(self):
        s = Sources()
        self.assertEqual(chassis_hull_position(s, s.parts['Hull_Car'][1]), [0.0, 0.9, 0.0])
        self.assertEqual(chassis_hull_position(s, {'nation': 'ussr', 'vehicle': 'Missing'}), [0.0, 0.0, 0.0])


class WizardTests(unittest.TestCase):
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
        return wizard

    def test_step_order_and_role_filtering(self):
        w = self.make()
        import tank_workshop.part_wizard as module
        self.assertEqual([s[0] for s in module.STEPS], ['hull', 'chassis', 'turret', 'gun'])
        self.assertEqual([p['role'] for p in w.candidates()], ['hull'])
        w.choose(w.candidates()[0])
        w.next_step()
        self.assertEqual([p['role'] for p in w.candidates()], ['chassis'])
        w.choose(w.candidates()[0])
        w.next_step()
        self.assertEqual(w.current_step(), 2)
        self.assertTrue(w.skip_checkbox.isVisibleTo(w))
        w.skip_checkbox.setChecked(True)
        w.next_step()
        self.assertEqual([p['role'] for p in w.candidates()], ['gun'])

    def test_copied_barrels_open_configuration_and_keep_identity(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QDialog
        from tank_workshop.barrel_dialog import BarrelSettingsDialog
        w = self.make()
        for _ in range(3):
            w.choose(w.candidates()[0]); self.assertTrue(w.next_step())
        w.choose(w.candidates()[0])
        w.select_instance(w._role_instance('gun')['instance_id'])
        self.assertIsNotNone(w.duplicate_selected())
        self.assertIsNotNone(w.duplicate_selected())
        self.assertTrue(w.next_step())
        def accept_dialog(dialog):
            for index, (_, _, damage) in enumerate(dialog.fields.values()):
                damage.setValue(400 + 50 * index)
            return QDialog.DialogCode.Accepted
        with patch.object(BarrelSettingsDialog, 'exec', accept_dialog):
            self.assertTrue(w.next_step())
        guns = [item for item in w.assembly_instances if item['role'] == 'gun']
        self.assertEqual(len({item['instance_id'] for item in guns}), 3)
        self.assertEqual([item['barrel_settings']['damage'] for item in guns], [400, 450, 500])
        w.reject()

    def test_hull_required_before_next(self):
        w = self.make()
        self.assertFalse(w.next_step())
        self.assertEqual(w.current_step(), 0)

    def test_skip_turret_still_offers_gun_and_finishes(self):
        w = self.make()
        hull = w.candidates()[0]
        w.choose(hull); w.next_step()
        w.choose(w.candidates()[0]); w.next_step()
        w.skip_checkbox.setChecked(True)
        self.assertTrue(w.next_step())
        self.assertEqual(w.current_step(), 3)
        self.assertEqual([p['role'] for p in w.candidates()], ['gun'])
        w.choose(w.candidates()[0])
        self.assertTrue(w.finish())
        roles = [p['role'] for p in w.selected_parts]
        self.assertIn('gun', roles)
        self.assertNotIn('turret', roles)
        self.assertTrue(w._offsets['hidden_turret'])

    def test_preview_grows_and_hides_turret_mesh(self):
        w = self.make()
        w.choose(w.candidates()[0])
        first = len(w.preview_viewport.items)
        self.assertGreater(first, 0)
        w.next_step(); w.choose(w.candidates()[0])
        self.assertGreater(len(w.preview_viewport.items), first)
        w.next_step(); w.skip_checkbox.setChecked(True); w.next_step()
        w.choose(w.candidates()[0])
        sources = [n.settings.get('source_model', '') for n in w._scene.nodes.values()]
        self.assertTrue(any('Gun_01.model' in s for s in sources))
        self.assertFalse(any('Turret_01.model' in s for s in sources))
        w.reset_camera()

    def test_cancel_leaves_no_files(self):
        w = self.make()
        before = set(str(p) for p in (w._cache_root.parent).glob('*'))
        w.reject()
        after = set(str(p) for p in (w._cache_root.parent).glob('*'))
        self.assertEqual(before, after)


class HiddenTurretIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_hidden_turret_node_carries_gun_at_ring(self):
        scene = Scene()
        hull = scene.add_empty('Hull')
        gun = scene.add_empty('Gun_01')
        scene.reparent(gun.uuid, hull.uuid, keep_world=False)
        gun.position = [0.0, 0.20942, 0.8174]
        turret = attach_hidden_turret(scene, [gun], [0.0, 0.715476, 0.6685])
        world = scene.world_matrix(gun.uuid)
        self.assertAlmostEqual(world[1, 3], 0.715476 + 0.20942, places=6)
        self.assertTrue(turret.settings['hidden_turret'])


if __name__ == '__main__':
    unittest.main()
