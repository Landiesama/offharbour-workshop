import unittest
from copy import deepcopy
from types import SimpleNamespace
import xml.etree.ElementTree as ET
from unittest.mock import patch

from tank_workshop.internal_modules import apply_module_health, module_health
from tank_workshop.native import parse_xml


class Sources:
    def __init__(self):
        self.tables = {
            'engines': ET.fromstring('<root><ids><E>1</E></ids><shared><E><power>1200</power><weight>700</weight><maxHealth>360</maxHealth><maxRegenHealth>180</maxRegenHealth><repairCost>10</repairCost></E></shared></root>'),
            'fuelTanks': ET.fromstring('<root><ids><F>2</F></ids><shared><F><weight>300</weight><maxHealth>200</maxHealth><maxRegenHealth>80</maxRegenHealth><repairCost>1</repairCost></F></shared></root>')}
    def xml(self, path, *args):
        if path.endswith('components/engines.xml'): return deepcopy(self.tables['engines'])
        if path.endswith('components/fuelTanks.xml'): return deepcopy(self.tables['fuelTanks'])
        raise FileNotFoundError(path)


def vehicle():
    return ET.fromstring('<Tank><hull><ammoBayHealth><maxHealth>210</maxHealth><maxRegenHealth>140</maxRegenHealth><repairCost>1</repairCost></ammoBayHealth></hull><engines><E>shared</E></engines><fuelTanks><F>shared</F></fuelTanks><physics><detailed><engines><E><smplEnginePower>1</smplEnginePower></E></engines></detailed></physics></Tank>')


class ModuleDurabilityTests(unittest.TestCase):
    def test_reads_exact_ammo_engine_and_fuel_values(self):
        self.assertEqual(module_health(Sources(), 'uk', vehicle()),
                         {'ammoBay': (210, 140), 'engine': (360, 180), 'fuelTank': (200, 80)})

    @patch('tank_workshop.id_inventory.scan_installed_ids', return_value={'errors': [], 'records': [], 'occupied': {'uk': {}}})
    def test_private_components_preserve_shared_records_and_physics_key(self, inventory):
        sources = Sources(); target = vehicle()
        files = {}
        scene = SimpleNamespace(settings={'internal_module_health': {'health': {
            'ammoBay': [300, 150], 'engine': [400, 200], 'fuelTank': [250, 100]}}})
        changes = apply_module_health(scene, sources, 'uk', target, files)
        self.assertEqual(len(changes), 3)
        self.assertEqual(target.findtext('hull/ammoBayHealth/maxHealth'), '300')
        engine, = target.findall('engines/*'); fuel, = target.findall('fuelTanks/*')
        self.assertEqual((engine.tag, engine.text), ('Engine_Tank', 'shared'))
        self.assertEqual((fuel.tag, fuel.text), ('FuelTank_Tank', 'shared'))
        self.assertIsNotNone(target.find('physics/detailed/engines/Engine_Tank'))
        self.assertEqual(target.findtext('physics/detailed/engines/Engine_Tank/smplEnginePower'), '1')
        eng_table = parse_xml(files['scripts/item_defs/vehicles/uk/components/engines.xml'], item_defs=True)
        self.assertEqual(eng_table.findtext('shared/E/maxHealth'), '360')
        self.assertEqual(eng_table.findtext('shared/Engine_Tank/maxHealth'), '400')
        self.assertEqual(eng_table.findtext('shared/Engine_Tank/power'), '1200')
        fuel_table = parse_xml(files['scripts/item_defs/vehicles/uk/components/fuelTanks.xml'], item_defs=True)
        self.assertEqual(fuel_table.findtext('shared/F/maxHealth'), '200')
        self.assertEqual(fuel_table.findtext('shared/FuelTank_Tank/maxHealth'), '250')
        self.assertEqual(inventory.call_count, 1)

    def test_dialog_exposes_health_and_crew_coordinates(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from tank_workshop.internal_modules_dialog import InternalModulesDialog, marker_mesh
        import numpy as np
        app = QApplication.instance() or QApplication([])
        crew = [ET.fromstring(f'<{role}/>') for role in ('driver', 'commander', 'loader', 'loader')]
        ref = marker_mesh('hull', 'hull', np.eye(4), [0, 0, 0])
        ref['collision'] = False
        frame = np.eye(4); frame[0, 3] = 3
        dialog = InternalModulesDialog(None, {'ammoBay': (210, 140), 'engine': (360, 180)}, crew,
                                       {'crew_positions': {'driver1': [0., 0., 0.]}},
                                       references=[ref], frame=frame)
        try:
            self.assertEqual(dialog.findChild(type(dialog.fields['ammoBay'][0]), 'ammoBay_max_health').value(), 210)
            self.assertEqual(len(dialog.crew_positions), 4)
            self.assertEqual({key: item['viewport_label'] for key, item in dialog._marker_items.items()},
                             {'module:ammoBay': '弹药架', 'module:engine': '发动机', 'module:fuelTank': '油箱',
                              'crew:driver1': '驾驶员', 'crew:commander1': '车长',
                              'crew:loader1': '装填手 1', 'crew:loader2': '装填手 2'})
            self.assertEqual(dialog.preview.items[0]['reference_opacity'], .20)
            self.assertNotIn('reference_opacity', ref)
            self.assertFalse(dialog.preview.is_selectable('hull'))
            self.assertTrue(dialog.preview.is_selectable('module:ammoBay'))
            self.assertNotEqual(dialog._marker_items['module:ammoBay']['color'],
                                dialog._marker_items['module:engine']['color'])
            dialog.preview.picked.emit('crew:driver1')
            self.assertEqual(dialog.preview.active, 'crew:driver1')
            dialog.preview.translated.emit('crew:driver1', [4.25, 0., 0.])
            dialog.crew_positions['driver1'][1].setValue(.5)
            np.testing.assert_allclose(dialog._marker_items['crew:driver1']['matrix'][:3,3], [4.25,.5,0.])
            values = dialog.values()
            self.assertEqual(values['crew_positions']['driver1'], [1.25, .5, 0.0])
            self.assertEqual(values['health'], {})
        finally:
            dialog.deleteLater()
            app.processEvents()

    def test_no_changes_is_noop_and_rejects_invalid_health(self):
        sources = Sources(); target = vehicle(); files = {}
        scene = SimpleNamespace(settings={'internal_module_health': {'health': {'engine': [360, 180]}}})
        self.assertEqual(apply_module_health(scene, sources, 'uk', target, files), [])
        self.assertEqual(files, {})
        scene.settings['internal_module_health']['health'] = {'ammoBay': [120, 140]}
        with self.assertRaises(ValueError): apply_module_health(scene, sources, 'uk', target, files)
