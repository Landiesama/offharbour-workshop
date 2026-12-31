"""The chassis turn-speed setting survives project save and package generation."""
from types import SimpleNamespace
from pathlib import Path
import tempfile,unittest,zipfile
import xml.etree.ElementTree as ET
from tank_workshop.chassis_performance import apply_chassis_performance
from tank_workshop.assembly_export import export_bound_vehicle
from tank_workshop.core import Scene
import test_workshop_assembly as assembly
import test_workshop_vehicles as vehicles

class ChassisPerformanceTests(unittest.TestCase):
    def test_main_chassis_only_and_no_setting_noop(self):
        vehicle=ET.fromstring('<Tank><chassis><Main><rotationSpeed>20</rotationSpeed><hullPosition>0 1 0</hullPosition></Main><Other><rotationSpeed>15</rotationSpeed></Other></chassis></Tank>')
        raw=ET.tostring(vehicle)
        self.assertFalse(apply_chassis_performance(SimpleNamespace(settings={}),vehicle)['applied']);self.assertEqual(ET.tostring(vehicle),raw)
        result=apply_chassis_performance(SimpleNamespace(settings={'chassis_performance':{'version':1,'rotation_speed':38.125}}),vehicle)
        self.assertTrue(result['applied']);self.assertEqual(vehicle.findtext('chassis/Main/rotationSpeed'),'38.125');self.assertEqual(vehicle.findtext('chassis/Other/rotationSpeed'),'15');self.assertEqual(vehicle.findtext('chassis/Main/hullPosition'),'0 1 0')
    def test_invalid_speed_does_not_mutate_and_export_preflight_creates_nothing(self):
        vehicle=ET.fromstring('<V><chassis><Main/></chassis></V>');before=ET.tostring(vehicle)
        for number in (-1,0,True,float('nan'),float('inf'),'30'):
            with self.subTest(number=number),self.assertRaises(ValueError):apply_chassis_performance(SimpleNamespace(settings={'chassis_performance':{'version':1,'rotation_speed':number}}),vehicle)
            self.assertEqual(ET.tostring(vehicle),before)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source,_=vehicles.VehicleTests().fixture(root/'client');scene,_,_=assembly.AssemblyTests().scene(root,stations=1);scene.settings['chassis_performance']={'version':1,'rotation_speed':0}
            with self.assertRaises(ValueError):export_bound_vehicle(scene,source,'uk','Host','InvalidTurn',root/'invalid')
            self.assertFalse((root/'invalid').exists())
    def test_project_and_real_package_contain_the_chosen_turn_speed(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source,prefix=vehicles.VehicleTests().fixture(root/'client');scene,_,_=assembly.AssemblyTests().scene(root,stations=1)
            scene.settings['chassis_performance']={'version':1,'rotation_speed':38.125};project=root/'turn.wotproj';scene.save(project);scene=Scene.load(project)
            result=export_bound_vehicle(scene,source,'uk','Host','TurnProof',root/'export')
            with zipfile.ZipFile(result['package']['path']) as archive:
                vehicle=ET.fromstring(archive.read('res/'+prefix+'TurnProof.xml'));self.assertEqual(float(vehicle.find('chassis')[0].findtext('rotationSpeed')),38.125)
            self.assertTrue(result['chassis_performance']['applied']);self.assertFalse(result['chassis_performance']['game_tested'])

if __name__=='__main__':unittest.main()
