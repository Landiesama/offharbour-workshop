import copy
import hashlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile

import numpy as np

from tank_workshop.assembly_export import component_plan
from tank_workshop.core import Material, Mesh, Node, Scene, compose
from tank_workshop.exporter import node_export_normal_sign
from tank_workshop.j5_ground_scene import (
    MUZZLE_NODE, j5_ground_report, prepare_j5_ground_scene,
)
from tank_workshop.landing_gear import preview_matrices
from tank_workshop.weapons import inspect_rig, preview_matrices as weapon_preview


SOURCE = (Path(__file__).resolve().parents[1] / '模组工程' / '固定翼' /
          'J-5-前后起落架同步联动.wotproj')


def load_source():
    # Read archive members directly: the fixture never extracts, saves, or touches
    # original files and their textures. Geometry and metadata are enough here.
    scene = Scene()
    with zipfile.ZipFile(SOURCE) as archive:
        data = json.loads(archive.read('project.json'))
        scene.settings = data['settings']
        scene.nodes = {v['uuid']: Node(**v) for v in data['nodes']}
        scene.materials = {v['name']: Material(**v) for v in data['materials']}
        with np.load(io.BytesIO(archive.read('geometry.npz')), allow_pickle=False) as arrays:
            for values in data['meshes']:
                key = values['id']
                scene.meshes[key] = Mesh(**values, **{
                    attr: arrays[key + '_' + attr].copy()
                    for attr in ('positions', 'normals', 'uvs', 'indices')})
    return scene


def world_triangles(scene, key, matrix=None):
    mesh = scene.meshes[scene.nodes[key].mesh_id]
    frame = scene.world_matrix(key) if matrix is None else matrix
    positions = mesh.positions @ frame[:3, :3].T + frame[:3, 3]
    return positions[mesh.indices]


def sorted_triangles(triangles):
    # Preserve vertex order too: this catches accidental winding changes.
    rows = np.round(triangles.reshape(-1, 9), 9)
    return rows[np.lexsort(rows.T[::-1])]


def fixture():
    scene = Scene()
    root = scene.add_empty('Airframe')
    root.rotation = [0., 17., 0.]
    scene.settings = {'model_source': 'obj', 'fixed_wing': {
        'root_id': root.uuid, 'landing_gear': {'assemblies': [], 'front': {}}}}
    positions = np.array([[-.1, -.3, 0.], [0., -.3, 0.], [-.1, .3, 0.],
                          [0., .3, 0.], [.1, -.3, 0.], [.1, .3, 0.]], float)
    indices = np.array([[0, 1, 2], [1, 3, 2], [1, 4, 3], [4, 5, 3]], np.uint32)
    mesh = Mesh('shared', 'tire', positions,
                np.tile([0., 0., 1.], (6, 1)), np.arange(12).reshape(6, 2) / 12., indices, 'rubber')
    scene.meshes[mesh.id] = mesh
    scene.materials['rubber'] = Material('rubber')
    for side, x, z in (('r', -2., 0.), ('l', 2., 0.), ('c', 0., 3.)):
        node = Node('vehicle#wheel_' + side + '_0', parent=root.uuid,
                    position=[x, -.8, z], mesh_id=mesh.id)
        scene.nodes[node.uuid] = node
    hull_mesh = Node('body', parent=root.uuid, mesh_id=mesh.id)
    scene.nodes[hull_mesh.uuid] = hull_mesh
    muzzle = Node('marker', uuid=MUZZLE_NODE, position=[-.3, -.6, 4.], role='empty')
    scene.nodes[muzzle.uuid] = muzzle
    scene._temporary = ['texture-directory']
    worlds = {key: scene.world_matrix(key) for key in scene.nodes}
    return scene, worlds


class J5GroundSceneTests(unittest.TestCase):
    def prepare_fixture(self):
        source, worlds = fixture()
        with patch('tank_workshop.j5_ground_scene.preview_matrices', return_value=worlds) as preview:
            result = prepare_j5_ground_scene(source)
        preview.assert_called_once_with(source, 1.)
        return source, result, worlds

    def test_detached_copy_is_editable_without_changing_source(self):
        source, result, _ = self.prepare_fixture()
        self.assertNotIn('j5_ground', source.settings)
        self.assertIn('landing_gear', source.settings['fixed_wing'])
        self.assertNotIn('landing_gear', result.settings['fixed_wing'])
        self.assertEqual(source._temporary, result._temporary)
        self.assertIsNot(source._temporary, result._temporary)
        self.assertEqual(result.settings['j5_ground']['source_landing_gear'],
                         source.settings['fixed_wing']['landing_gear'])
        key = next(iter(source.meshes))
        result.meshes[key].positions[0, 0] = 123.
        self.assertNotEqual(source.meshes[key].positions[0, 0], 123.)
        result.settings['j5_ground']['source_landing_gear']['front']['x'] = True
        self.assertNotIn('x', source.settings['fixed_wing']['landing_gear']['front'])
        report = j5_ground_report(result)
        report['wheel_nodes'].clear()
        self.assertEqual(len(result.settings['j5_ground']['wheel_nodes']), 4)
        json.dumps(j5_ground_report(result))

    def test_front_subsets_conserve_world_triangles_attributes_and_material(self):
        source, result, worlds = self.prepare_fixture()
        info = j5_ground_report(result)
        front = [w for w in info['wheels'] if w['axle'] == 'front']
        original_id = info['front_split']['source_node']
        original = source.meshes[source.nodes[original_id].mesh_id]
        actual = np.concatenate([world_triangles(result, w['node']) for w in front])
        np.testing.assert_allclose(sorted_triangles(actual), sorted_triangles(
            world_triangles(source, original_id, worlds[original_id])), atol=1e-8)
        self.assertEqual(sum(w['triangle_count'] for w in front), len(original.indices))
        self.assertEqual(front[0]['node'], original_id)
        self.assertLess(front[0]['hub'][0], front[1]['hub'][0])
        for wheel in front:
            mesh = result.meshes[result.nodes[wheel['node']].mesh_id]
            self.assertEqual(mesh.material, original.material)
            for normal, uv in zip(mesh.normals, mesh.uvs):
                self.assertTrue(any(np.array_equal(normal, n) and np.array_equal(uv, t)
                                    for n, t in zip(original.normals, original.uvs)))
            self.assertLess(int(mesh.indices.max()), len(mesh.positions))
        self.assertEqual(len({result.nodes[w['node']].mesh_id for w in info['wheels']}), 4)

    def test_roles_bind_and_fixed_weapons_preserve_muzzle(self):
        source, result, worlds = self.prepare_fixture()
        info = j5_ground_report(result)
        plan = component_plan(result)
        self.assertEqual(plan['roots']['hull'], info['hull_node'])
        self.assertEqual(plan['objects']['chassis'], info['wheel_nodes'])
        self.assertEqual(inspect_rig(result)['errors'], [])
        self.assertEqual(result.nodes[info['muzzle_node']].parent, info['gun_node'])
        np.testing.assert_allclose(result.world_matrix(info['muzzle_node']), worlds[MUZZLE_NODE], atol=1e-12)
        moved = weapon_preview(result, {info['turret_node']: {'yaw': 150.},
                                       info['gun_node']: {'pitch': 80., 'recoil': 1.}})
        np.testing.assert_allclose(moved[MUZZLE_NODE], worlds[MUZZLE_NODE], atol=1e-12)
        for role in ('chassis', 'hull', 'turret', 'gun', 'muzzle'):
            self.assertEqual(sum(n.role == role for n in result.nodes.values()), 1)
        for wheel in info['wheels']:
            key = wheel['node']
            self.assertEqual(result.nodes[key].parent, info['chassis_node'])
            self.assertFalse(any(n.parent == key for n in result.nodes.values()))
            np.testing.assert_allclose(result.world_matrix(key)[:3, 3], wheel['hub'])
        for node in result.nodes.values():
            if node.uuid in source.nodes and node.uuid not in info['wheel_nodes'] and node.uuid not in (
                    info['hull_node'], MUZZLE_NODE):
                self.assertEqual(node.parent, info['hull_node'])
        self.assertFalse(info['flight'])

    def test_prepared_scene_is_idempotent_and_missing_input_rejected(self):
        _, result, _ = self.prepare_fixture()
        with patch('tank_workshop.j5_ground_scene.preview_matrices') as preview:
            again = prepare_j5_ground_scene(result)
        preview.assert_not_called()
        self.assertEqual(j5_ground_report(result), j5_ground_report(again))
        self.assertEqual(len(result.nodes), len(again.nodes))
        again.nodes[MUZZLE_NODE].position[0] = 999.
        self.assertNotEqual(again.nodes[MUZZLE_NODE].position, result.nodes[MUZZLE_NODE].position)
        with self.assertRaises(ValueError):
            prepare_j5_ground_scene(Scene())
        with self.assertRaises(ValueError):
            j5_ground_report(Scene())

    @unittest.skipUnless(SOURCE.is_file(), 'Dedicated J-5 project not present')
    def test_real_latest_project_exact_deployment_and_read_only_source(self):
        before = (SOURCE.stat().st_mtime_ns, hashlib.sha256(SOURCE.read_bytes()).hexdigest())
        source = load_source()
        nodes = copy.deepcopy(source.nodes)
        settings = copy.deepcopy(source.settings)
        arrays = {k: tuple(getattr(m, a).copy() for a in ('positions', 'normals', 'uvs', 'indices'))
                  for k, m in source.meshes.items()}
        deployed = preview_matrices(source, 1.)
        result = prepare_j5_ground_scene(source)
        info = j5_ground_report(result)
        wheel_ids = set(info['wheel_nodes'])
        source_front = info['front_split']['source_node']
        for key, node in source.nodes.items():
            if key not in wheel_ids:
                np.testing.assert_allclose(result.world_matrix(key), deployed[key], atol=1e-8)
            elif key != source_front:
                np.testing.assert_allclose(world_triangles(result, key),
                                           world_triangles(source, key, deployed[key]), atol=1e-8)
        front = [w for w in info['wheels'] if w['axle'] == 'front']
        joined = np.concatenate([world_triangles(result, w['node']) for w in front])
        np.testing.assert_allclose(sorted_triangles(joined), sorted_triangles(
            world_triangles(source, source_front, deployed[source_front])), atol=2e-8)
        self.assertEqual([w['triangle_count'] for w in front], [560, 560])
        self.assertLess(front[0]['hub'][0], 0.)
        self.assertGreater(front[1]['hub'][0], 0.)
        for w in info['wheels']:
            tri = world_triangles(result, w['node']).reshape(-1, 3)
            np.testing.assert_allclose((tri.min(0) + tri.max(0)) / 2., w['hub'], atol=1e-8)
            # Native deployed wheels are below the fuselage, with +Z frontward.
            self.assertLess(w['hub'][1], 0.)
            if w['axle'] == 'front':
                self.assertGreater(w['hub'][2], 3.)
            self.assertEqual(node_export_normal_sign(result.nodes[w['node']], result),
                             node_export_normal_sign(source.nodes[w['source_node']], source))
        np.testing.assert_allclose(info['muzzle_world'],
                                   [-.3141458641, -.62461054256, 3.96941632275], atol=1e-9)
        self.assertEqual(inspect_rig(result)['errors'], [])
        component_plan(result)
        self.assertEqual(source.nodes, nodes)
        self.assertEqual(source.settings, settings)
        for key, values in arrays.items():
            for attr, saved in zip(('positions', 'normals', 'uvs', 'indices'), values):
                np.testing.assert_array_equal(getattr(source.meshes[key], attr), saved)
        self.assertEqual(before, (SOURCE.stat().st_mtime_ns, hashlib.sha256(SOURCE.read_bytes()).hexdigest()))


if __name__ == '__main__':
    unittest.main()
