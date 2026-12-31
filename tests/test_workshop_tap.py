import unittest,tempfile,subprocess
from pathlib import Path
from tank_workshop.core import Scene
from tank_workshop.tap import export_tap,needs_mechanisms,PY27,PY2_MAGIC
import test_workshop_vehicles as fixtures

class TapTests(unittest.TestCase):
    def rig(self,count=2):
        s=Scene()
        for i in range(count):
            t=s.add_empty('turret%d'%i);t.role='turret';t.settings['weapon']={'control':'main' if i==0 else 'independent'}
            g=s.add_empty('gun%d'%i);g.role='gun';s.reparent(g.uuid,t.uuid,False)
            m=s.add_empty('muzzle%d'%i);m.role='muzzle';s.reparent(m.uuid,g.uuid,False)
        return s
    def test_single_turret_is_wotmod_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root)
            result=export_tap(self.rig(1),source,'uk','Host','SingleTap',root/'tap',bind=False)
            self.assertEqual(result['mode'],'wotmod_only');self.assertFalse(result['pyc'])
            self.assertTrue(Path(result['wotmod']['path']).is_file());self.assertFalse(result['game_tested'])
            self.assertEqual(result['hidden_registration']['tag'],'secret')
            self.assertEqual({p['filename'] for p in result['prerequisites']},{'nosecrettanks.wotmod','offline_limiter_remover.wotmod'})
            import zipfile,xml.etree.ElementTree as ET
            with zipfile.ZipFile(result['wotmod']['path']) as archive:
                listing=ET.fromstring(archive.read('res/'+prefix+'list.xml'))
                self.assertIn('secret',listing.findtext('SingleTap/tags').split())
                self.assertFalse(any(p.endswith(('.py','.pyc')) for p in archive.namelist()))
            self.assertFalse((root/'tap'/'res_mods').exists())
    def test_multi_turret_exports_data_without_generated_programs(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root)
            with patch('tank_workshop.tap.compile_py2',side_effect=AssertionError('no scripts')):
                result=export_tap(self.rig(2),source,'uk','Host','MultiTap',root/'tap',bind=False)
            self.assertEqual(result['mode'],'wotmod_only')
            self.assertIn('multi_turret:2',result['unsupported_mechanisms'])
            self.assertFalse(result['runtime_mechanisms'])
            self.assertEqual(result['pyc'],[]);self.assertIsNone(result['res_mods'])
            self.assertFalse(list((root/'tap').rglob('*.pyc')))
            self.assertFalse(list((root/'tap').rglob('*.py')))
    def test_invalid_binding_does_not_silently_clone_host(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root)
            with self.assertRaisesRegex(ValueError,'chassis'):
                export_tap(self.rig(1),source,'uk','Host','NoFallback',root/'tap')
            self.assertFalse((root/'tap').exists())
    def test_track_mode_forces_mechanisms(self):
        s=self.rig(1)
        self.assertEqual(needs_mechanisms(s),[])
        next(iter(s.nodes.values())).settings['track']={'mode':'uv_scroll'}
        self.assertEqual(needs_mechanisms(s),[])
        next(iter(s.nodes.values())).settings['track']={'mode':'physical'}
        self.assertIn('track:physical',needs_mechanisms(s))
    def test_scene_binding_provider_when_meshes_exist(self):
        import test_workshop_assembly as rig_fixture
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root)
            scene,roots,built=rig_fixture.AssemblyTests().scene(root,stations=2)
            result=export_tap(scene,source,'uk','Host','BoundTap',root/'tap')
            self.assertEqual(result['provider'],'scene_bound')
            self.assertEqual(result['mode'],'wotmod_only')
            self.assertEqual(len(result['barrels']),2)
            self.assertTrue(Path(result['wotmod']['path']).is_file())
            import zipfile
            with zipfile.ZipFile(result['wotmod']['path']) as z:
                names=z.namelist()
                self.assertTrue(any(n.endswith('Turret_01.model') for n in names))
                self.assertTrue(any(n.endswith('Gun_01.model') for n in names))
    def test_same_turret_barrel_config_survives_final_delivery(self):
        import json
        import zipfile
        import xml.etree.ElementTree as ET
        import test_workshop_assembly as rig_fixture
        from tank_workshop.offhangar_multibarrel import make_loader
        from types import SimpleNamespace as NS
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root)
            scene,_,built=rig_fixture.AssemblyTests().scene(root,stations=1)
            turret,main,_=built[0]
            guns=[main]
            for index in (1,2):
                gun=scene.add_empty(f'副炮 {index}');gun.role='gun';gun.position=[index,0,1]
                gun.settings['weapon']={'control':'independent'}
                scene.reparent(gun.uuid,turret.uuid,False)
                part=scene.import_obj(root/'part.obj')[0];scene.reparent(part.uuid,gun.uuid,False)
                muzzle=scene.add_empty(f'炮口 {index}');muzzle.role='muzzle';muzzle.position=[0,0,2]
                scene.reparent(muzzle.uuid,gun.uuid,False);guns.append(gun)
            for index,gun in enumerate(guns):
                gun.settings['barrel_settings']={'min_pitch':-10+index*3,'max_pitch':30-index*10,'damage':400+index*50}
            result=export_tap(scene,source,'uk','Host','TripleTap',root/'tap')
            self.assertFalse(result['pyc'])
            runtime=result['barrel_runtime']
            self.assertEqual(runtime['required_offhangar_version'],'5.24')
            with zipfile.ZipFile(result['wotmod']['path']) as archive:
                self.assertIsNone(archive.testzip())
                self.assertFalse(any(n.endswith(('.py','.pyc')) for n in archive.namelist()))
                load=make_loader(NS(openSection=lambda path: NS(asBinary=archive.read('res/'+path))))
                config=load(NS(type=NS(name='uk:TripleTap')))
                self.assertEqual(config,json.loads(archive.read('res/'+runtime['config'])))
                vehicle=ET.fromstring(archive.read('res/'+prefix+'TripleTap.xml'))
            self.assertIsNone(vehicle.find('turrets0/*/guns/*/multiGunEffects'))
            self.assertTrue(vehicle.findtext('turrets0/*/guns/*/effects'))
            barrels=config['barrels']
            self.assertEqual([b['damage'] for b in barrels],[400,450,500])
            self.assertEqual([b['max_pitch'] for b in barrels],[30,20,10])
            self.assertEqual([b['muzzle_node'] for b in barrels],
                             [b.findtext('gunFire') for b in vehicle.findall('turrets0/*/multiGun/gun')])

if __name__=='__main__':unittest.main()
