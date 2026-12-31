"""Full wizard -> project -> scene-bound package gun-performance regression."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from copy import deepcopy
from pathlib import Path
import tempfile,unittest,zipfile
import xml.etree.ElementTree as ET
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from tank_workshop.core import Scene
from tank_workshop.assembly_export import export_bound_vehicle
from tank_workshop.gun_performance_panel import DEFAULTS
import test_workshop_assembly as assembly_fixtures
import test_workshop_vehicles as vehicle_fixtures
import test_workshop_pitch_stage as wizard_fixtures
from test_workshop_gun_performance import Sources as GunSources
from tank_workshop.part_wizard import PartAssemblyWizard
from tank_workshop.vehicles import serialize_xml


class GunPerformanceIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def wizard(self):
        import tank_workshop.part_wizard as module
        self.lister=patch.object(module,'list_vehicle_parts',lambda sources,nation,vehicle:sources.parts[vehicle]);self.lister.start();self.addCleanup(self.lister.stop)
        self.importer=patch.object(module,'import_part',wizard_fixtures.fake_import);self.importer.start();self.addCleanup(self.importer.stop)
        w=PartAssemblyWizard(None,wizard_fixtures.Sources(),'ussr');self.addCleanup(w.reject)
        w.choose(w.candidates()[0]);w.next_step();w.next_step();w.skip_checkbox.setChecked(True);w.next_step();w.choose(w.candidates()[0]);w.next_step()
        return w

    def test_panel_edits_survive_locked_stage_navigation(self):
        w=self.wizard();panel=w.gun_performance_panel
        self.assertTrue(panel.isVisibleTo(w));panel.reload_time_spin.setValue(12.34)
        panel.shell_controls[0]['damage'].setValue(321)
        values=w.gun_performance
        self.assertEqual(values['reload_time'],12.34)
        neutral=[(i['instance_id'],list(i['position']),list(i['rotation_deg']),list(i['scale'])) for i in w._instances]
        w.next_step();self.assertFalse(panel.isVisibleTo(w));self.assertEqual(w.gun_performance,values)
        w.previous_step();self.assertEqual(w.gun_performance,values)
        self.assertEqual(neutral,[(i['instance_id'],i['position'],i['rotation_deg'],i['scale']) for i in w._instances])
        self.assertTrue(w.preview_viewport.selection_locked)
        w.previous_step();self.assertFalse(panel.isVisibleTo(w))

    def test_panel_roundtrip_project_then_each_loading_mode_in_real_package(self):
        for mode in ('single','clip','autoreload'):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as folder:
                root=Path(folder);source,prefix=vehicle_fixtures.VehicleTests().fixture(root/'client')
                extra=GunSources();guns=ET.Element('root');ids=ET.SubElement(guns,'ids');ET.SubElement(ids,'Gun_Host').text='3';shared=ET.SubElement(guns,'shared')
                old=deepcopy(extra.guns.find('shared/Old'));old.tag='Gun_Host';shared.append(old)
                loose=root/'client/res_mods/2.3.1.2'/prefix/'components';loose.mkdir(parents=True)
                (loose/'guns.xml').write_bytes(serialize_xml(guns));(loose/'shells.xml').write_bytes(serialize_xml(extra.shells))
                originals=serialize_xml(guns),serialize_xml(extra.shells)
                scene,_,_=assembly_fixtures.AssemblyTests().scene(root,stations=1)
                values=deepcopy(DEFAULTS);values.update(mode=mode,reload_time=33.5,clip_size=3,max_ammo=77,burst_interval=2.25,reload_times=[18,15,12])
                values['shells'][0].update(type='AP',damage=321,penetration=231.5,penetration_500m=201.5)
                values['shells'][1].update(type='HEAT',damage=322,penetration=232.5,penetration_500m=232.5)
                values['shells'][2].update(type='HE',damage=451,penetration=73,penetration_500m=73,explosion_radius=4.2)
                scene.settings['gun_performance']=values
                project=root/'performance.wotproj';scene.save(project);again=Scene.load(project);self.assertEqual(again.settings['gun_performance'],values)
                report=export_bound_vehicle(again,source,'uk','Host','GunPerfPackage',root/'export')
                self.assertTrue(report['gun_performance']['native_data_written'])
                self.assertFalse(report['gun_performance']['game_tested'])
                with zipfile.ZipFile(report['package']['path']) as archive:
                    self.assertIsNone(archive.testzip());vehicle=ET.fromstring(archive.read('res/'+prefix+'GunPerfPackage.xml'));gun=vehicle.find('turrets0')[0].find('guns')[0]
                    self.assertEqual(gun.tag,'Gun_GunPerfPackage_Main');self.assertEqual(float(gun.findtext('reloadTime')),33.5)
                    self.assertEqual(gun.findtext('maxAmmo'),'77')
                    if mode=='single':self.assertIsNone(gun.find('clip'));self.assertIsNone(gun.find('autoreload'))
                    else:
                        self.assertEqual(gun.findtext('clip/count'),'3');self.assertAlmostEqual(float(gun.findtext('clip/rate')),60/2.25)
                        if mode=='autoreload':self.assertEqual(gun.findtext('autoreload/reloadTime'),'18 15 12')
                        else:self.assertIsNone(gun.find('autoreload'))
                    shells=ET.fromstring(archive.read('res/'+prefix+'components/shells.xml'));shots=gun.findall('shots/*');self.assertEqual(len(shots),3)
                    self.assertEqual([shells.findtext(s.tag+'/kind') for s in shots],['ARMOR_PIERCING','HOLLOW_CHARGE','HIGH_EXPLOSIVE'])
                    self.assertEqual([float(shells.findtext(s.tag+'/damage/armor')) for s in shots],[321,322,451])
                    self.assertEqual([float(v) for v in shots[0].findtext('piercingPower').split()],[231.5,201.5])
                    ids=[shells.findtext(s.tag+'/id') for s in shots];self.assertEqual(len(set(ids)),3)
                self.assertEqual(((loose/'guns.xml').read_bytes(),(loose/'shells.xml').read_bytes()),originals)

    def test_invalid_performance_blocks_before_any_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source,_=vehicle_fixtures.VehicleTests().fixture(root/'client');scene,_,_=assembly_fixtures.AssemblyTests().scene(root,stations=1)
            values=deepcopy(DEFAULTS);values['mode']='autoreload';values['reload_times']=[8,9];scene.settings['gun_performance']=values
            target=root/'invalid'
            with self.assertRaises(ValueError):export_bound_vehicle(scene,source,'uk','Host','InvalidPerformance',target)
            self.assertFalse(target.exists())

if __name__=='__main__':unittest.main()
