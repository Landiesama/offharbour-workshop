import os
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from tank_workshop.armor_editor import ArmorEditorDialog
from tank_workshop.assembly_export import export_bound_vehicle
from tank_workshop.core import Scene
import test_workshop_assembly as assembly
import test_workshop_native_assembly as native
import test_workshop_vehicles as vehicles


class VehicleHealthTests(unittest.TestCase):
    def test_dialog_accept_cancel_and_reopen(self):
        app = QApplication.instance() or QApplication([])
        scene = Scene()
        dialog = ArmorEditorDialog(None, scene, health_defaults={'hull': 900, 'turret': 350})
        self.assertFalse(dialog.health_override.isChecked())
        dialog.health_override.setChecked(True)
        dialog.hull_health.setValue(1200)
        self.assertIn('1550 HP', dialog.total_health.text())
        dialog.reject()
        self.assertNotIn('vehicle_health', scene.settings)
        dialog.accept()
        self.assertEqual(scene.settings['vehicle_health'], {'hull': 1200, 'turret': 350})
        reopened = ArmorEditorDialog(None, scene)
        self.assertTrue(reopened.health_override.isChecked())
        self.assertEqual(reopened.turret_health.value(), 350)
        reopened.health_override.setChecked(False)
        reopened.accept()
        self.assertNotIn('vehicle_health', scene.settings)

    def check_package(self, report, prefix, name):
        with ZipFile(report['package']['path']) as z:
            vehicle = ET.fromstring(z.read('res/' + prefix + name + '.xml'))
        self.assertEqual(vehicle.findtext('hull/maxHealth'), '1200')
        self.assertTrue(vehicle.findall('turrets0/*'))
        for turret in vehicle.findall('turrets0/*'):
            self.assertEqual(turret.findtext('maxHealth'), '350')

    def test_bound_package_overrides_legacy_hull_health(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sources, prefix = vehicles.VehicleTests().fixture(root / 'client')
            scene, _, _ = assembly.AssemblyTests().scene(root, stations=1)
            scene.settings['vehicle_health'] = {'hull': 1200, 'turret': 350}
            report = export_bound_vehicle(scene, sources, 'uk', 'Host', 'HealthTest', root / 'out', health=999)
            self.check_package(report, prefix, 'HealthTest')

    def test_native_package_writes_both_components(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fixture = native.NativeAssemblyTests()
            sources, scene, prefix = fixture.fixture(root)
            scene.settings['vehicle_health'] = {'hull': 1200, 'turret': 350}
            self.check_package(fixture.export(sources, scene, root / 'out'), prefix, 'NewTank')
