"""Turret turn speed is an actual native-data field, not only a preview knob."""
from types import SimpleNamespace
from pathlib import Path
import tempfile,unittest,zipfile
import xml.etree.ElementTree as ET
from tank_workshop.turret_performance import apply_turret_rotation_speed
from tank_workshop.assembly_export import export_bound_vehicle
import test_workshop_assembly as assemblies
import test_workshop_vehicles as vehicles

class TurretPerformanceTests(unittest.TestCase):
    def test_speed_changes_only_the_primary_turret(self):
        xml=ET.fromstring('<V><hull><health>500</health></hull><turrets0><Main><rotationSpeed>30</rotationSpeed></Main><Other><rotationSpeed>20</rotationSpeed></Other></turrets0></V>')
        report=apply_turret_rotation_speed(SimpleNamespace(settings={'turret_limits':{'rotation_speed':42.75}}),xml)
        self.assertTrue(report['applied']);self.assertEqual(xml.findtext('turrets0/Main/rotationSpeed'),'42.75');self.assertEqual(xml.findtext('turrets0/Other/rotationSpeed'),'20');self.assertEqual(xml.findtext('hull/health'),'500')
    def test_no_setting_is_noop_and_bad_speed_cannot_change_xml(self):
        xml=ET.fromstring('<V><turrets0><Main/></turrets0></V>');before=ET.tostring(xml)
        self.assertFalse(apply_turret_rotation_speed(SimpleNamespace(settings={}),xml)['applied']);self.assertEqual(ET.tostring(xml),before)
        for speed in (0,-1,float('nan'),float('inf'),True,'30'):
            with self.subTest(speed=speed),self.assertRaises(ValueError):apply_turret_rotation_speed(SimpleNamespace(settings={'turret_limits':{'rotation_speed':speed}}),xml)
            self.assertEqual(ET.tostring(xml),before)
    def test_speed_is_written_in_the_real_bound_package(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sources,prefix=vehicles.VehicleTests().fixture(root/'client');scene,_,_=assemblies.AssemblyTests().scene(root,stations=1);scene.settings['turret_limits']={'rotation_speed':42.75}
            report=export_bound_vehicle(scene,sources,'uk','Host','TurnSpeed',root/'export')
            with zipfile.ZipFile(report['package']['path']) as archive:
                xml=ET.fromstring(archive.read('res/'+prefix+'TurnSpeed.xml'));self.assertEqual(float(xml.find('turrets0')[0].findtext('rotationSpeed')),42.75)
            self.assertTrue(report['turret_performance']['applied'])

    def test_bound_package_exports_project_limits_and_editor_override(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            sources,prefix=vehicles.VehicleTests().fixture(root/'client')
            scene,nodes,_=assemblies.AssemblyTests().scene(root,stations=1)
            scene.settings['turret_limits']={'yaw_min':-12.5,'yaw_max':31,'full_rotation':False}
            for name, override, expected in [('Limited', {}, '-12.5 31'),
                                             ('Edited', {'yaw_min':-8,'yaw_max':24.5}, '-8 24.5'),
                                             ('FreeTurn', {'yaw_min':-180,'yaw_max':180}, None)]:
                nodes['turret'].settings['weapon'].update(override)
                report=export_bound_vehicle(scene,sources,'uk','Host',name,root/name)
                with zipfile.ZipFile(report['package']['path']) as archive:
                    xml=ET.fromstring(archive.read('res/'+prefix+name+'.xml'))
                    self.assertEqual(xml.findtext('turrets0/*/guns/*/turretYawLimits'),expected)
                self.assertEqual(report['turret_yaw_limits']['full_rotation'],expected is None)

if __name__=='__main__':unittest.main()
