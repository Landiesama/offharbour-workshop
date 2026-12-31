"""Read-only assembly collision placement and source cache regressions."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop.core import Scene, Node
from tank_workshop.havok_mesh import load_vehicle_havok_surfaces, _part_armor


PART = dict(nation='ussr', vehicle='Tank', role='hull', label='Hull',
            model='vehicles/russian/Tank/normal/lod0/Hull.model')


class Sources:
    def __init__(self):
        self.calls = []

    def xml(self, path, *args):
        self.calls.append(path)
        if path.endswith('guns.xml'):
            return ET.fromstring('<root><shared><Gun><armor><armor_1>42<vehicleDamageFactor>0</vehicleDamageFactor></armor_1></armor></Gun></shared></root>')
        return ET.fromstring('''<root>
          <hull><armor><armor_1>120<vehicleDamageFactor>0</vehicleDamageFactor><chanceToHitByProjectile>1</chanceToHitByProjectile></armor_1></armor></hull>
          <chassis><Tracks><armor><armor_1>20<vehicleDamageFactor>0</vehicleDamageFactor></armor_1></armor></Tracks></chassis>
          <turrets0><Turret><armor><armor_1>250</armor_1></armor></Turret></turrets0>
        </root>''')


def collision(sources, model):
    body = np.eye(4)
    body[:3, 3] = [0, 2, 0]
    return dict(meshes=[dict(positions=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[1.,1.,0.]]),
                            indices=np.array([[0,1,2],[1,3,2]], dtype=np.uint32),
                            body_item=7, body_ordinal=2, body_material_id=9,
                            shape_name='s_armor_1', armor_key='armor_1', body_matrix=body.tolist())],
                source=model.replace('/normal/lod0/', '/collision_client/').replace('.model', '.havok'),
                model=model, errors=[], sha256='native-sha256', geometry_decoded=True, writer_available=False)


def add(scene, part=PART, iid=None, x=0, scale=1, parent=None, mesh=True, **settings):
    st = dict(source_part=dict(part), **settings)
    if iid is not None: st['instance_id'] = iid
    node = Node('material', position=[x,0,0], scale=[scale]*3, parent=parent,
                mesh_id='visual' if mesh else None, settings=st)
    scene.nodes[node.uuid] = node
    return node


class ArmorAssemblyTests(unittest.TestCase):
    @patch('tank_workshop.havok_mesh.read_collision_model', side_effect=collision)
    def test_instance_world_body_thickness_cache_and_scene_unchanged(self, read):
        scene = Scene(); sources = Sources()
        a = add(scene, iid='one', x=5)
        b = add(scene, iid='three', x=20, scale=3)
        scene.settings['assembly_instances'] = [dict(part=PART, instance_id='one', scale=[9]*3),
                                                 dict(part=PART, instance_id='three', scale=[9]*3)]
        scene.settings['native_parts'] = [PART]
        before = deepcopy(scene.__dict__)
        surfaces, report = load_vehicle_havok_surfaces(scene, sources)
        self.assertEqual(len(surfaces), 2)
        self.assertEqual(read.call_count, 1)
        self.assertEqual(len(sources.calls), 1)
        self.assertEqual((report['source_count'], report['instance_count'], report['cache_hits']), (1,2,1))
        self.assertEqual(report['armor_cache_hits'], 1)
        self.assertEqual(report['missing_parts'], [])
        self.assertFalse(report['writer_available'])
        self.assertEqual(len({s['id'] for s in surfaces}), 2)
        for surface, node in zip(surfaces, (a,b)):
            body = np.eye(4); body[:3,3] = [0,2,0]
            expected = scene.world_matrix(node.uuid) @ body
            np.testing.assert_allclose(surface['matrix'], expected)
            points = np.c_[surface['positions'], np.ones(4)]
            np.testing.assert_allclose((np.asarray(surface['matrix']) @ points.T).T,
                                       (expected @ points.T).T)
            self.assertEqual(surface['thickness'], [120.,120.])
            self.assertEqual(surface['armor_properties']['vehicleDamageFactor'], '0')
            self.assertEqual(surface['armor_types'], ['armor','armor'])
            self.assertEqual(surface['material_ids'], [9,9])
        self.assertTrue(all(d['sha256'] == 'native-sha256' for d in report['details']))
        self.assertEqual(scene.__dict__, before)

    @patch('tank_workshop.havok_mesh.read_collision_model', side_effect=collision)
    def test_four_material_chassis_submeshes_are_one_collision(self, read):
        scene = Scene()
        part = dict(PART, role='chassis', label='Tracks')
        for i in range(4): add(scene, part, iid='tracks', x=12, scale=3)
        surfaces, report = load_vehicle_havok_surfaces(scene, Sources())
        self.assertEqual((len(surfaces), report['instance_count'], read.call_count), (1,1,1))
        self.assertEqual(len(report['details'][0]['nodes']), 4)
        self.assertEqual(surfaces[0]['thickness'], [20.,20.])

    @patch('tank_workshop.havok_mesh.read_collision_model', side_effect=collision)
    def test_five_hull_copies_remain_five(self, read):
        scene = Scene()
        for i in range(5): add(scene, iid='hull-' + str(i), x=5*i)
        surfaces, report = load_vehicle_havok_surfaces(scene, Sources())
        self.assertEqual(len(surfaces), 5)
        self.assertEqual(report['instance_count'], 5)
        self.assertEqual(read.call_count, 1)
        self.assertEqual(len({s['matrix'][0][3] for s in surfaces}), 5)

    @patch('tank_workshop.havok_mesh.read_collision_model', side_effect=collision)
    def test_no_id_groups_by_component_and_rejects_split_materials(self, read):
        scene = Scene()
        root = scene.add_empty('component')
        for i in range(4): add(scene, parent=root.uuid)
        surfaces, report = load_vehicle_havok_surfaces(scene, Sources())
        self.assertEqual((len(surfaces), report['instance_count']), (1,1))
        list(scene.nodes.values())[-1].position[0] = 4
        scene.settings['native_parts'] = [PART]
        surfaces, report = load_vehicle_havok_surfaces(scene, Sources())
        self.assertEqual(surfaces, [])
        self.assertEqual(report['source_count'], 1)
        self.assertIn('unsupported ambiguity', report['missing_parts'][0]['error'])
        self.assertEqual(read.call_count, 1)

    @patch('tank_workshop.havok_mesh.read_collision_model', side_effect=collision)
    def test_separate_component_roots_do_not_merge(self, read):
        scene = Scene()
        for i in range(2):
            root = scene.add_empty('component')
            for material in range(2): add(scene, parent=root.uuid, x=i*10)
        surfaces, report = load_vehicle_havok_surfaces(scene, Sources())
        self.assertEqual((len(surfaces), report['instance_count']), (2,2))

    @patch('tank_workshop.havok_mesh.read_collision_model', side_effect=collision)
    def test_assembly_only_and_legacy_mount_fallback(self, read):
        scene = Scene()
        scene.settings['assembly_instances'] = [dict(part=PART, instance_id='metadata', world_position=[7,8,9],
                                                      rotation_deg=[0,90,0], scale=[3]*3)]
        surfaces, report = load_vehicle_havok_surfaces(scene, Sources())
        self.assertEqual(report['details'][0]['transform_source'], 'assembly_instances')
        matrix = np.asarray(surfaces[0]['matrix'])
        np.testing.assert_allclose(matrix[:3,3], [7,14,9])
        scene.settings = dict(native_parts={'hull':PART}, native_mounts={'hull':[1,2,3]})
        surfaces, report = load_vehicle_havok_surfaces(scene, Sources())
        np.testing.assert_allclose(np.asarray(surfaces[0]['matrix'])[:3,3], [1,4,3])
        self.assertEqual(report['instance_count'], 1)

    @patch('tank_workshop.havok_mesh.read_collision_model', side_effect=collision)
    def test_semantic_empty_excluded_native_ref_and_proxy_fallback(self, read):
        scene = Scene()
        empty = add(scene, iid='empty', mesh=False, x=99)
        empty.role = 'empty'
        real = add(scene, iid='real', x=5)
        real.settings['native_part_ref'] = real.settings.pop('source_part')
        surfaces, report = load_vehicle_havok_surfaces(scene, Sources())
        self.assertEqual(report['instance_count'], 1)
        self.assertEqual(surfaces[0]['matrix'][0][3], 5)
        scene.nodes.pop(real.uuid)
        proxy = add(scene, mesh=False, x=7, native_preview_type='bounding_box')
        proxy.role = 'hull'
        surfaces, report = load_vehicle_havok_surfaces(scene, Sources())
        self.assertEqual(surfaces[0]['matrix'][0][3], 7)

    @patch('tank_workshop.havok_mesh.read_collision_model', side_effect=FileNotFoundError('missing native collision'))
    def test_source_failure_details_and_failure_cache(self, read):
        scene = Scene()
        add(scene, iid='a'); add(scene, iid='b', x=5)
        surfaces, report = load_vehicle_havok_surfaces(scene, Sources())
        self.assertEqual(surfaces, [])
        self.assertEqual(read.call_count, 1)
        self.assertEqual(len(report['missing_parts']), 2)
        self.assertTrue(all('missing native collision' in d['error'] for d in report['details']))

    def test_all_native_roles_properties_and_shared_xml_cache(self):
        sources = Sources(); cache = {}
        self.assertEqual(_part_armor(sources, PART, cache)['armor_1']['thickness'], 120)
        self.assertEqual(_part_armor(sources, dict(PART, role='turret', label='Turret'), cache)['armor_1']['thickness'], 250)
        self.assertEqual(_part_armor(sources, dict(PART, role='chassis', label='Tracks'), cache)['armor_1']['thickness'], 20)
        self.assertEqual(_part_armor(sources, dict(PART, role='gun', label='Gun'), cache)['armor_1']['thickness'], 42)
        self.assertEqual(len(sources.calls), 2)


if __name__ == '__main__': unittest.main()
