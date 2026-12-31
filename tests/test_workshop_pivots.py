import copy,tempfile,unittest
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop.core import Scene,compose,Node
from tank_workshop.pivots import create_axis_empty,bind_rotation_pivot,mapping_report
from tank_workshop.weapons import preview_matrices
from tank_workshop.assembly_export import component_plan,export_bound_vehicle
import test_workshop_assembly as assembly_fixture
import test_workshop_vehicles as vehicle_fixture

class PivotTests(unittest.TestCase):
    def test_axis_variants_and_project_roundtrip(self):
        s=Scene()
        for axes in ('X','Y','Z','XYZ'):
            p=create_axis_empty(s,axes,[1,2,3]);self.assertEqual(p.settings['rotation_pivot']['axes'],list(axes))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'pivots.wotproj';s.save(path);loaded=Scene.load(path)
            self.assertEqual([n.settings for n in s.nodes.values()],[n.settings for n in loaded.nodes.values()])
    def test_fresh_binding_preserves_world_and_transfers_parent(self):
        s=Scene();turret=s.add_empty('turret');turret.role='turret';turret.position=[2,1,3]
        mesh=s.add_empty('barrel');mesh.role='mesh';mesh.position=[1,2,5];s.reparent(mesh.uuid,turret.uuid,True)
        pivot=create_axis_empty(s,'X',[1,2,4]);before=s.world_matrix(mesh.uuid).copy()
        bind_rotation_pivot(s,[mesh.uuid,pivot.uuid],pivot.uuid,'gun')
        self.assertEqual(pivot.role,'gun');self.assertEqual(pivot.parent,turret.uuid)
        self.assertTrue(np.allclose(s.world_matrix(mesh.uuid),before));self.assertEqual(mesh.parent,pivot.uuid)
    def test_existing_gun_pivot_migrates_mesh_muzzle_and_settings(self):
        with tempfile.TemporaryDirectory() as d:
            s,roots,built=assembly_fixture.AssemblyTests().scene(Path(d),stations=1)
            turret,old,muzzle=built[0];old.settings['weapon']={'reload':12,'control':'main'}
            barrel=next(n for n in s.nodes.values() if n.parent==old.uuid and n.mesh_id)
            before={uid:s.world_matrix(uid).copy() for uid in s.nodes}
            pivot=create_axis_empty(s,'X',[.4,2.2,.7])
            report=bind_rotation_pivot(s,[barrel.uuid,pivot.uuid],pivot.uuid,'gun')
            self.assertEqual(report['replaced'],old.uuid);self.assertEqual(old.role,'empty')
            self.assertEqual(muzzle.parent,pivot.uuid);self.assertEqual(pivot.parent,turret.uuid)
            self.assertEqual(pivot.settings['weapon']['reload'],12)
            for uid,matrix in before.items():self.assertTrue(np.allclose(s.world_matrix(uid),matrix),uid)
            self.assertEqual(component_plan(s)['barrels'][0]['gun'],pivot.uuid)
            preview=preview_matrices(s,{pivot.uuid:{'pitch':10}})
            rotation=compose(Node('expected',rotation=[-10,0,0]));origin=s.world_matrix(pivot.uuid)[:3,3]
            delta=np.eye(4);delta[:3,:3]=rotation[:3,:3];delta[:3,3]=origin-rotation[:3,:3]@origin
            self.assertTrue(np.allclose(preview[barrel.uuid],delta@before[barrel.uuid]))
            self.assertTrue(np.allclose(preview[muzzle.uuid],delta@before[muzzle.uuid]))
    def test_turret_replacement_preserves_gun_chain(self):
        with tempfile.TemporaryDirectory() as d:
            s,roots,built=assembly_fixture.AssemblyTests().scene(Path(d),stations=1)
            old,gun,muzzle=built[0];part=next(n for n in s.nodes.values() if n.parent==old.uuid and n.mesh_id)
            pivot=create_axis_empty(s,'Y',[.2,1.8,-.4]);before=s.world_matrix(muzzle.uuid).copy()
            bind_rotation_pivot(s,[part.uuid,pivot.uuid],pivot.uuid,'turret')
            self.assertEqual(gun.parent,pivot.uuid);self.assertEqual(old.role,'empty')
            self.assertEqual(component_plan(s)['main_turret'],pivot.uuid)
            self.assertTrue(np.allclose(s.world_matrix(muzzle.uuid),before))
    def test_wrong_axis_and_cycle_are_atomic(self):
        s=Scene();part=s.add_empty('part');pivot=create_axis_empty(s,'Z')
        before=copy.deepcopy(s.nodes)
        with self.assertRaisesRegex(ValueError,'X 轴'):bind_rotation_pivot(s,[part.uuid,pivot.uuid],pivot.uuid,'gun')
        self.assertEqual(s.nodes,before)
        pivot.settings['rotation_pivot']['axes']=['X'];s.reparent(pivot.uuid,part.uuid,True)
        with self.assertRaisesRegex(ValueError,'子级'):bind_rotation_pivot(s,[part.uuid,pivot.uuid],pivot.uuid,'gun')
    def test_unmapped_orientation_and_custom_axis_are_reported(self):
        s=Scene();parent=s.add_empty('parent');parent.rotation=[0,20,0]
        p=create_axis_empty(s,'Y');p.role='turret';s.reparent(p.uuid,parent.uuid,False)
        self.assertTrue(mapping_report(s)['errors'])
        parent.rotation=[0,0,0];self.assertFalse(mapping_report(s)['errors'])
        p.role='empty';p.settings['rotation_pivot'].update(bound=True,purpose='custom')
        self.assertTrue(mapping_report(s)['errors'])
    def test_main_selection_uses_control_not_insertion_order(self):
        with tempfile.TemporaryDirectory() as d:
            s,roots,built=assembly_fixture.AssemblyTests().scene(Path(d),stations=2)
            built[0][0].settings['weapon']['control']='independent';built[1][0].settings['weapon']['control']='main'
            p=component_plan(s);self.assertEqual(p['main_turret'],built[1][0].uuid)
            self.assertEqual(p['barrels'][0]['gun'],built[1][1].uuid)
    def test_exported_nonzero_pivots_bind_gun_node_and_preserve_textures(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);s,roots,built=assembly_fixture.AssemblyTests().scene(root,stations=1)
            turret,old,muzzle=built[0];barrel=next(n for n in s.nodes.values() if n.parent==old.uuid and n.mesh_id)
            pivot=create_axis_empty(s,'X',[.3,2.2,.7]);bind_rotation_pivot(s,[barrel.uuid,pivot.uuid],pivot.uuid,'gun')
            sources,prefix=vehicle_fixture.VehicleTests().fixture(root)
            report=export_bound_vehicle(s,sources,'uk','Host','PivotBound',root/'bound');res=root/'bound'/'staging'/'res'
            vehicle=ET.parse(res/(prefix+'PivotBound.xml')).getroot();gun_position=np.fromstring(vehicle.find('turrets0')[0].findtext('gunPosition'),sep=' ')
            self.assertTrue(np.allclose(gun_position,s.world_matrix(pivot.uuid)[:3,3]-s.world_matrix(turret.uuid)[:3,3]))
            gun_visual=ET.parse(res/report['models']['gun'].replace('.model','.visual_processed')).getroot()
            self.assertTrue(all(r.findtext('node')=='Gun' for r in gun_visual.findall('renderSet')))
            gun_node=next(n for n in gun_visual.iter('node') if n.findtext('identifier')=='Gun')
            fire=gun_node.find('node');self.assertEqual(fire.findtext('identifier'),'HP_gunFire')
            self.assertTrue(np.allclose(np.fromstring(fire.findtext('transform/row3'),sep=' '),s.world_matrix(muzzle.uuid)[:3,3]-s.world_matrix(pivot.uuid)[:3,3]))
            chassis=ET.parse(res/report['models']['chassis'].replace('.model','.visual_processed')).getroot()
            v=next(n for n in chassis.iter('node') if n.findtext('identifier')=='V')
            self.assertTrue(np.allclose(np.fromstring(v.findtext('transform/row3'),sep=' '),s.world_matrix(roots['hull'].uuid)[:3,3]))
            self.assertIsNone(vehicle.find('turrets0')[0].find('multiGun'))
            self.assertIsNone(vehicle.find('turrets0')[0].find('guns')[0].find('multiGunEffects'))
            for model in report['models'].values():
                visual=ET.parse(res/model.replace('.model','.visual_processed')).getroot()
                from tank_workshop.native import read_sections
                import struct
                sections=read_sections((res/model.replace('.model','.primitives_processed')).read_bytes())
                expected=0
                for key,raw in sections.items():
                    if key.endswith('vertices'):expected+=struct.unpack_from('<I',raw,132)[0]*32
                    else:expected+=struct.unpack_from('<I',raw,64)[0]*(4 if raw.startswith(b'list32') else 2)
                self.assertEqual(int(visual.findtext('geometrySize')),expected)
                for material in visual.iter('material'):
                    self.assertEqual(len(material.findall('fx')),1)
                    textures=material.findall('property/Texture');self.assertEqual(len(textures),4)
                    for texture in textures:self.assertTrue((res/texture.text).is_file())
            self.assertEqual(report['pivot_mapping']['main_gun'],pivot.uuid);self.assertFalse(report['game_tested'])

if __name__=='__main__':unittest.main()
