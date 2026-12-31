import tempfile,unittest
from pathlib import Path
import xml.etree.ElementTree as ET
from tank_workshop.core import Scene
from tank_workshop.assembly_export import component_plan,export_bound_vehicle
from tank_workshop.native import import_static_model
import test_workshop_vehicles as fixtures


def only_model(report, role):
    """Find the single exported model of one role, dropping its extension."""
    return str(Path(report['models'][role]).with_suffix(''))

class AssemblyTests(unittest.TestCase):
    def scene(self,root,stations=2):
        obj=root/'part.obj';obj.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
        s=Scene();roots={}
        for role,position in [('chassis',[0,0,0]),('hull',[0,1,0])]:
            holder=s.add_empty(role);holder.role=role;holder.position=position;roots[role]=holder
            part=s.import_obj(obj)[0];part.name=role+'_mesh';s.reparent(part.uuid,holder.uuid,False)
        built=[]
        for index in range(stations):
            station=s.add_empty('turret%d'%index);station.role='turret';station.position=[index*3,2,0]
            station.settings['weapon']={'control':'main' if index==0 else 'independent'}
            part=s.import_obj(obj)[0];part.name='turret%d_mesh'%index;s.reparent(part.uuid,station.uuid,False)
            gun=s.add_empty('gun%d'%index);gun.role='gun';gun.position=[0,0,1];s.reparent(gun.uuid,station.uuid,False)
            barrel=s.import_obj(obj)[0];barrel.name='gun%d_mesh'%index;s.reparent(barrel.uuid,gun.uuid,False)
            muzzle=s.add_empty('muzzle%d'%index);muzzle.role='muzzle';muzzle.position=[0,0,2];s.reparent(muzzle.uuid,gun.uuid,False)
            built.append((station,gun,muzzle))
            if index==0:roots['turret']=station
        return s,roots,built
    def test_gun_normal_override_changes_only_normal_bytes(self):
        from tank_workshop.native import read_sections
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source,_=fixtures.VehicleTests().fixture(root);scene,_,_=self.scene(root)
            outputs=[]
            for sign,folder in ((1,'keep'),(-1,'flip'),(None,'default')):
                if sign is None:
                    scene.settings.pop('gun_export_normal_sign',None)
                else:
                    scene.settings['gun_export_normal_sign']=sign
                out=root/folder
                report=export_bound_vehicle(scene,source,'uk','Host','NormalTest',out)
                outputs.append({role:read_sections((out/'staging'/'res'/model).with_suffix('.primitives_processed').read_bytes())
                                for role,model in report['models'].items()})
            keep,flip,default=outputs
            self.assertEqual(default,flip)
            for role in ('chassis','turret'):
                self.assertEqual(keep[role],flip[role])
            for role,section in (('gun','vertices'),('hull','vertices')):
                self.assertEqual(keep[role].keys(),flip[role].keys())
                for key,old in keep[role].items():
                    new=flip[role][key]
                    if key!=section:
                        self.assertEqual(old,new);continue
                    changed={idx for idx,(a,b) in enumerate(zip(old,new)) if a!=b}
                    self.assertTrue(changed)
                    self.assertTrue(all(idx>=136 and (idx-136)%32 in (12,13,14) for idx in changed))

    def test_selected_gun_effects_replace_host_for_main_and_secondary(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source,prefix=fixtures.VehicleTests().fixture(root);scene,_,built=self.scene(root)
            for index,(_,holder,_) in enumerate(built):
                mesh=next(n for n in scene.nodes.values() if n.mesh_id and n.parent==holder.uuid)
                mesh.settings['source_part']=dict(role='gun',nation='uk',vehicle='Donor',
                                                label=f'Gun{index}',model=f'gun{index}.model')
            donor=ET.fromstring('<root><turrets0><Turret><guns>'
                                '<Gun0><models><undamaged>gun0.model</undamaged></models><effects>shot_large</effects></Gun0>'
                                '<Gun1><models><undamaged>gun1.model</undamaged></models><effects>shot_huge</effects></Gun1>'
                                '</guns></Turret></turrets0></root>')
            read=source.xml
            with patch.object(source,'xml',side_effect=lambda path,*a,**kw:donor if path.endswith('/Donor.xml') else read(path,*a,**kw)):
                report=export_bound_vehicle(scene,source,'uk','Host','Effects',root/'export')
            xml=ET.parse(root/'export'/'staging'/'res'/(prefix+'Effects.xml')).getroot()
            gun=xml.find('turrets0')[0].find('guns')[0]
            self.assertEqual(gun.findtext('effects'),'shot_large')
            self.assertEqual(report['multiGunEffects'],['shot_large','shot_huge'])

    def test_gun_pitch_limits_are_written_to_exported_vehicle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root)
            scene,_,_=self.scene(root,stations=1)
            scene.settings['gun_pitch_limits']={'min_pitch':-7.5,'max_pitch':14.0}
            report=export_bound_vehicle(scene,source,'uk','Host','PitchBound',root/'pitch')
            xml=ET.parse(root/'pitch'/'staging'/'res'/(prefix+'PitchBound.xml')).getroot()
            gun=xml.find('turrets0')[0].find('guns')[0]
            self.assertEqual([float(v) for v in gun.findtext('pitchLimits/minPitch').split()],[0,-14,1,-14])
            self.assertEqual([float(v) for v in gun.findtext('pitchLimits/maxPitch').split()],[0,7.5,1,7.5])
            self.assertEqual(report['pitch_limits'],{'min_pitch':-7.5,'max_pitch':14.0,
                                                     'wot_min_pitch':-14.0,'wot_max_pitch':7.5,
                                                     'written':True})
    def three_barrel_scene(self,root):
        scene,roots,built=self.scene(root,stations=1)
        from tank_workshop.multibarrel import create_barrel_groups
        _,gun,_=built[0]
        groups={'turret':roots['turret'],'gun':gun}
        mesh=next(n for n in scene.nodes.values() if n.parent==gun.uuid and n.mesh_id)
        meshes=[mesh]+[scene.import_obj(root/'part.obj')[0] for _ in range(2)]
        instances=[]
        for index,node in enumerate(meshes):
            uid=f'gun-{index}'
            node.settings['instance_id']=uid
            if index:node.position=[index,2,1]
            instances.append({'instance_id':uid,'position':[index,2,1],
                              'barrel_settings':{'min_pitch':-5-index,'max_pitch':20+index,'damage':400+index*50}})
        gun_groups=create_barrel_groups(scene,groups,instances,meshes)
        for node in meshes:
            scene.reparent(node.uuid,gun_groups[node.settings['instance_id']].uuid,True)
        self.assertEqual([g.parent for g in gun_groups.values()],[roots['turret'].uuid]*3)
        return scene

    def test_single_turret_three_barrels_export_together(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root)
            scene=self.three_barrel_scene(root)
            report=export_bound_vehicle(scene,source,'uk','Host','Triple',root/'out')
            self.assertEqual([b['settings']['damage'] for b in report['barrels']],[400,450,500])
            self.assertFalse(report['barrel_runtime']['independent_damage'])
            import json
            from zipfile import ZipFile
            with ZipFile(report['package']['path']) as archive:
                config=json.loads(archive.read('res/'+report['barrel_runtime']['config']))
            self.assertEqual((config['schema'],config['nation'],config['vehicle']),(1,'uk','Triple'))
            self.assertEqual([b['id'] for b in config['barrels']],['gun-0','gun-1','gun-2'])
            self.assertTrue(all('pivot_parent' not in b for b in config['barrels']))
            self.assertEqual([b['damage'] for b in config['barrels']],[400,450,500])
            self.assertEqual([b['max_pitch'] for b in config['barrels']],[20,21,22])
            self.assertEqual(config['barrels'][2]['pivot_turret_local'],[2,0,1])
            res=root/'out'/'staging'/'res'
            gun_visual=ET.parse((res/report['models']['gun']).with_suffix('.visual_processed')).getroot()
            self.assertEqual(len(gun_visual.findall('renderSet/geometry/primitiveGroup')),3)
            self.assertEqual([rs.findtext('node') for rs in gun_visual.findall('renderSet')],
                             ['Gun','HP_gunJoint_2','HP_gunJoint_3'])
            main_visual=gun_visual.find('node/node')
            third=next(n for n in main_visual.findall('node') if n.findtext('identifier')=='HP_gunJoint_3')
            self.assertEqual(third.findtext('node/identifier'),'HP_gunFire_3')
            imported=Scene()
            parts=import_static_model(imported,res/report['models']['gun'])
            self.assertEqual(len(parts),3)
            self.assertEqual([round(float(imported.meshes[n.mesh_id].positions[:,0].min())) for n in parts],[0,1,2])
            data=ET.parse(res/(prefix+'Triple.xml')).getroot()
            self.assertEqual(len(data.findall('turrets0/*/multiGun/gun')),3)

    def test_turret_mounted_side_barrels_require_explicit_scene_opt_in(self):
        import json
        import numpy as np
        from tank_workshop.native import read_sections,decode_static
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root)
            scene=self.three_barrel_scene(root)
            plan=component_plan(scene)
            baseline=None
            for index,setting in enumerate((None,False,1,'true',True)):
                with self.subTest(setting=setting):
                    if setting is None:scene.settings.pop('multibarrel_turret_pivots',None)
                    else:scene.settings['multibarrel_turret_pivots']=setting
                    report=export_bound_vehicle(scene,source,'uk','Host','Pivot',root/f'out{index}')
                    res=root/f'out{index}'/'staging'/'res'
                    config=json.loads((res/report['barrel_runtime']['config']).read_text())
                    model_bytes={role:tuple((res/model).with_suffix(ext).read_bytes()
                                            for ext in ('.model','.visual_processed','.primitives_processed'))
                                 for role,model in report['models'].items()}
                    vehicle=(res/(prefix+'Pivot.xml')).read_bytes()
                    if setting is not True:
                        self.assertEqual(report['barrel_runtime']['visual_pitch'],'shared')
                        self.assertTrue(all('pivot_parent' not in b for b in config['barrels']))
                        current=(model_bytes,config,vehicle)
                        if baseline is None:baseline=current
                        else:self.assertEqual(current,baseline)
                        continue
                    self.assertEqual(report['barrel_runtime']['visual_pitch'],'turret_pivots')
                    self.assertFalse(report['barrel_runtime']['independent_pitch'])
                    self.assertFalse(report['barrel_runtime']['independent_damage'])
                    self.assertEqual([b['index'] for b in config['barrels']],[0,1,2])
                    self.assertEqual([b['pivot_node'] for b in config['barrels']],
                                     ['Gun','HP_gunJoint_2','HP_gunJoint_3'])
                    self.assertEqual([b.get('pivot_parent') for b in config['barrels']],
                                     [None,'turret','turret'])
                    self.assertEqual(vehicle,baseline[2])
                    for role in ('chassis','hull'):self.assertEqual(model_bytes[role],baseline[0][role])
                    turret_visual=ET.fromstring(model_bytes['turret'][1])
                    gun_visual=ET.fromstring(model_bytes['gun'][1])
                    self.assertEqual([rs.findtext('node') for rs in turret_visual.findall('renderSet')],
                                     ['Scene Root','HP_gunJoint_2','HP_gunJoint_3'])
                    self.assertEqual([rs.findtext('node') for rs in gun_visual.findall('renderSet')],['Gun'])
                    self.assertEqual([n.findtext('identifier') for n in gun_visual.iter('node')
                                      if n.find('identifier') is not None],
                                     ['Scene Root','Gun','HP_gunFire'])
                    turret_sections=read_sections(model_bytes['turret'][2])
                    self.assertEqual(set(turret_sections),{'vertices','indices','barrel2.vertices','barrel2.indices',
                                                          'barrel3.vertices','barrel3.indices'})
                    for barrel,record in zip(plan['barrels'][1:],config['barrels'][1:]):
                        holder=next(n for n in turret_visual.findall('node/node')
                                    if n.findtext('identifier')==barrel['joint'])
                        np.testing.assert_allclose([float(v) for v in holder.findtext('transform/row3').split()],
                                                   record['pivot_turret_local'])
                        self.assertEqual(holder.findtext('node/identifier'),record['muzzle_node'])
                        np.testing.assert_allclose([float(v) for v in holder.findtext('node/transform/row3').split()],
                                                   record['muzzle_pivot_local'])
                        section=f'barrel{barrel["index"]+1}.'
                        positions,*_=decode_static(turret_sections[section+'vertices'],turret_sections[section+'indices'])
                        uid=plan['objects']['gun'][barrel['gun']][0]
                        mesh=scene.meshes[scene.nodes[uid].mesh_id];matrix=scene.world_matrix(uid)
                        expected=mesh.positions@matrix[:3,:3].T+matrix[:3,3]-plan['origins'][barrel['gun']]
                        np.testing.assert_allclose(positions,expected,atol=1e-6)
                    imported=Scene();parts=import_static_model(imported,res/report['models']['turret'])
                    self.assertEqual(len(parts),3)
                    self.assertEqual([round(float(imported.meshes[n.mesh_id].positions[:,0].min())) for n in parts],[0,1,2])
                    self.assertEqual(len(import_static_model(Scene(),res/report['models']['gun'])),1)

    def test_turret_pivot_opt_in_preserves_single_gun_and_separate_stations(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,_=fixtures.VehicleTests().fixture(root)
            for stations in (1,2):
                with self.subTest(stations=stations):
                    scene,_,_=self.scene(root,stations=stations)
                    outputs=[]
                    for index,enabled in enumerate((False,True)):
                        scene.settings['multibarrel_turret_pivots']=enabled
                        out=root/f'out{stations}_{index}'
                        report=export_bound_vehicle(scene,source,'uk','Host','Separate',out)
                        res=out/'staging'/'res'
                        outputs.append({role:tuple((res/model).with_suffix(ext).read_bytes()
                                                   for ext in ('.model','.visual_processed','.primitives_processed'))
                                        for role,model in report['models'].items()})
                        self.assertNotIn('barrel_runtime',report)
                    self.assertEqual(outputs[0],outputs[1])

    def test_two_stations_write_multigun(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root);scene,roots,built=self.scene(root)
            report=export_bound_vehicle(scene,source,'uk','Host','BoundTest',root/'bound');res=root/'bound'/'staging'/'res'
            xml=ET.parse(res/(prefix+'BoundTest.xml')).getroot()
            entries=xml.find('turrets0')[0].findall('multiGun/gun')
            self.assertEqual([e.findtext('gunNode') for e in entries],['HP_gunJoint','HP_gunJoint_2'])
            self.assertEqual([e.findtext('gunFire') for e in entries],['HP_gunFire','HP_gunFire_2'])
            self.assertEqual(entries[0].findtext('position').split(),['0','0','3'])
            self.assertAlmostEqual(float(entries[1].findtext('position').split()[0]),3)
            effects=xml.find('turrets0')[0].find('guns')[0].findtext('multiGunEffects').split()
            self.assertEqual(len(effects),2)
            self.assertEqual(xml.findtext('hull/turretPositions/turret'),'0 1 0')
            self.assertTrue(all(Path(res/p).is_file() for p in report['models'].values()))
            self.assertFalse(report['game_tested'])
            for index,item in enumerate(report['barrels']):
                self.assertEqual(item['gunNode'],'HP_gunJoint' if index==0 else 'HP_gunJoint_2')
    def test_hull_visual_carries_extra_joints(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root);scene,roots,built=self.scene(root)
            report=export_bound_vehicle(scene,source,'uk','Host','Joints',root/'b');res=root/'b'/'staging'/'res'
            visual=ET.parse(res/(report['models']['hull'].replace('.model','.visual_processed'))).getroot()
            names=[n.findtext('identifier') for n in visual.iter('node')]
            for expected in ('HP_turretJoint','HP_gunJoint_2','HP_gunFire_2'):self.assertIn(expected,names)
            q=Scene();nodes=import_static_model(q,res/report['models']['hull'])
            self.assertEqual(len(nodes),3)
            self.assertEqual(sum(len(q.meshes[n.mesh_id].indices) for n in nodes),3)
    def test_tracks_write_identifiers_and_block(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,prefix=fixtures.VehicleTests().fixture(root)
            scene,roots,built=self.scene(root,stations=1)
            chassis=next(n for n in scene.nodes.values() if n.role=='chassis')
            for side in ('left','right'):
                part=scene.import_obj(root/'part.obj')[0];part.name='track_'+side;part.role='track_'+side
                scene.reparent(part.uuid,chassis.uuid,False)
                part.settings['track']={'mode':'uv_scroll','uv_speed':1.35}
            report=export_bound_vehicle(scene,source,'uk','Host','Tracked',root/'t');res=root/'t'/'staging'/'res'
            xml=ET.parse(res/(prefix+'Tracked.xml')).getroot();tracks=xml.find('tracks')
            self.assertIsNotNone(tracks)
            self.assertEqual(tracks.findtext('trackPair/leftMaterial'),'track_mat_L_skinned')
            self.assertEqual(tracks.findtext('trackPair/rightMaterial'),'track_mat_R_skinned')
            self.assertEqual(float(tracks.findtext('trackPair/textureScale')),1.35)
            self.assertEqual(report['tracks']['alphaReference'],64)
            visual=ET.parse(res/(report['models']['chassis'].replace('.model','.visual_processed'))).getroot()
            identifiers={m.findtext('identifier') for m in visual.iter('material')}
            self.assertIn('track_mat_L_skinned',identifiers);self.assertIn('track_mat_R_skinned',identifiers)
            fx={m.findtext('fx') for m in visual.iter('material') if m.findtext('identifier','').startswith('track_mat')}
            self.assertEqual(fx,{'shaders/std_effects/PBS_tank_uvtransform_skinned.fx'})
    def test_materials_share_one_section_pair_with_group_per_material(self):
        import struct
        from tank_workshop.native import read_sections
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source,_=fixtures.VehicleTests().fixture(root)
            scene,_,_=self.scene(root,stations=2)
            report=export_bound_vehicle(scene,source,'uk','Host','Grouped',root/'grouped')
            res=root/'grouped'/'staging'/'res'
            raw=(res/only_model(report,'hull')).with_suffix('.primitives_processed').read_bytes()
            sections=read_sections(raw)
            table_start = len(raw) - 4 - struct.unpack_from('<I', raw, len(raw) - 4)[0]
            self.assertEqual(len(sections['indices']) % 4, 2)
            self.assertEqual(table_start, 4 + sum((len(data) + 3) & ~3 for data in sections.values()))
            self.assertEqual(set(sections),{'vertices','indices'})
            indices=sections['indices']
            count,groups=struct.unpack_from('<II',indices,64)
            self.assertEqual(count%3,0)
            visual=ET.parse((res/only_model(report,'hull')).with_suffix('.visual_processed')).getroot()
            geometry=visual.find('renderSet/geometry')
            self.assertEqual(geometry.findtext('vertices'),'vertices')
            self.assertEqual(geometry.findtext('primitive'),'indices')
            self.assertEqual(len(visual.findall('renderSet')),1)
            self.assertEqual(groups,len(geometry.findall('primitiveGroup')))
            self.assertEqual([g.text for g in geometry.findall('primitiveGroup')],
                             [str(i) for i in range(groups)])
            self.assertGreater(groups,1)
            from tank_workshop.native import decode_static
            _, _, _, triangles, table = decode_static(sections['vertices'], indices)
            for first, length, vertex_base, vertex_count in table:
                group = triangles[first//3:first//3+length]
                self.assertGreaterEqual(int(group.min()), vertex_base)
                self.assertLess(int(group.max()), vertex_base + vertex_count)

    def test_unassigned_part_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);scene,roots,built=self.scene(root,stations=1)
            next(n for n in scene.nodes.values() if n.role=='gun').parent=None
            with self.assertRaisesRegex(ValueError,'没有关联火炮'):component_plan(scene)
if __name__=='__main__':unittest.main()
