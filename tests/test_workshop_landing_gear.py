import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import numpy as np

from tank_workshop.core import Material, Mesh, Node, Scene, compose, set_matrix
from tank_workshop.landing_gear import calibrate_landing_gear, prepare_landing_gear, preview_matrices, validate_landing_gear


H = np.diag([-1., 1., 1., 1.])


def rz(angle):
    a = np.radians(angle)
    result = np.eye(4)
    result[:2, :2] = [[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]
    return result


def fixture(transformed_root=False):
    scene = Scene()
    root = scene.add_empty('Airframe')
    if transformed_root:
        root.position = [4., 2., -5.]
        root.rotation = [11., 33., -9.]
    scene.settings = {'fixed_wing': {'root_id': root.uuid}, 'workflow': {'step': 'model_import'}}
    scene.materials['test'] = Material('test')
    scene._temporary = ['preserve-texture-directory']
    pivots = []
    for label, position, rotation, tokens in (
            ('main', [2., 0., 0.], [0., 23.165, 0.], ['', '4', '5']),
            ('door2', [2.1, -.16, .03], [0., 0., .092], ['2']),
            ('door3', [.78, -.13, .39], [0., 0., .871], ['3'])):
        pivot = scene.add_empty(label, root.uuid)
        pivot.position, pivot.rotation = position, rotation
        pivot.settings['rotation_pivot'] = {'axes': ['Z'], 'purpose': 'unbound'}
        pivots.append(pivot.uuid)
        for token in tokens:
            center = [1.4, -.1, .25] if token != '3' else [1., -.1, .39]
            for side, sign in [('l', 1), ('r', -1)]:
                points = np.array([[center[0] + dx, center[1] + dy, center[2] + dz]
                                   for dx, dy, dz in [(-.1, 0, 0), (.1, 0, 0), (0, -.03, .04)]], dtype=np.float32)
                points[:, 0] *= sign
                mid = side + token
                mesh = Mesh(mid, mid, points, np.zeros((3, 3), np.float32),
                            np.zeros((3, 2), np.float32), np.array([[0, 1, 2]], np.uint32), 'test')
                scene.meshes[mid] = mesh
                node = Node('vehicle#gear_' + side + token + '_part', parent=root.uuid, mesh_id=mid)
                scene.nodes[node.uuid] = node
                if side == 'l':
                    scene.reparent(node.uuid, pivot.uuid, keep_world=True)
    for side in ('l', 'r'):
        for token in ('1', '6'):
            mesh = scene.meshes[side + '5']
            node = Node('vehicle#gear_' + side + token + '_helper', parent=root.uuid, mesh_id=mesh.id)
            scene.nodes[node.uuid] = node
    front = scene.add_empty('vehicle#gear_c_front', root.uuid)
    return scene, pivots, front.uuid


def load_fixture(path):
    with zipfile.ZipFile(path) as archive:
        data = json.loads(archive.read('project.json'))
        scene = Scene()
        scene.settings = data['settings']
        for values in data['nodes']:
            node = Node(**values)
            scene.nodes[node.uuid] = node
        for values in data['materials']:
            material = Material(**values)
            scene.materials[material.name] = material
        with np.load(io.BytesIO(archive.read('geometry.npz')), allow_pickle=False) as arrays:
            for values in data['meshes']:
                key = values['id']
                scene.meshes[key] = Mesh(**values, **{attribute: arrays[key + '_' + attribute].copy()
                                        for attribute in ('positions', 'normals', 'uvs', 'indices')})
    return scene


class LandingGearTests(unittest.TestCase):
    def assert_bilateral(self, scene, fraction):
        frames = preview_matrices(scene, fraction)
        config = validate_landing_gear(scene)
        aircraft = scene.world_matrix(scene.settings['fixed_wing']['root_id'])
        reflection = aircraft @ H @ np.linalg.inv(aircraft)
        for pair in config['pairs']:
            np.testing.assert_allclose(frames[pair['target_pivot_id']],
                                       reflection @ frames[pair['source_pivot_id']] @ H, atol=1e-7)
            for left, right in pair['member_pairs']:
                np.testing.assert_allclose(frames[right], reflection @ frames[left] @ H, atol=1e-7)

    def test_detached_existing_mesh_bindings_source_preservation(self):
        source, pivots, front = fixture()
        nodes, settings = copy.deepcopy(source.nodes), copy.deepcopy(source.settings)
        result = prepare_landing_gear(source, include_unbound=False)
        self.assertEqual(source.nodes, nodes)
        self.assertEqual(source.settings, settings)
        self.assertEqual(len(result.nodes), len(source.nodes) + 3)
        self.assertEqual(result.meshes.keys(), source.meshes.keys())
        self.assertIsNot(result.meshes, source.meshes)
        self.assertIsNot(result.materials['test'], source.materials['test'])
        self.assertEqual(result._temporary, source._temporary)
        self.assertIsNot(result._temporary, source._temporary)
        for uid, original in nodes.items():
            if 'gear_r' not in original.name or any(t in original.name for t in ('gear_r1_', 'gear_r6_')):
                self.assertEqual(result.nodes[uid], original)
        self.assertEqual(result.nodes[front], nodes[front])
        for key, mesh in source.meshes.items():
            self.assertIs(result.meshes[key], mesh)
        registry = validate_landing_gear(result)
        self.assertEqual([a['deploy_degrees'] for a in registry['assemblies'] if a['side'] == 'l'], [90., 90., -90.])
        self.assertEqual({k: len(v) for k, v in registry['unbound_members'].items()}, {'l': 2, 'r': 2})
        for pair in registry['pairs']:
            self.assertTrue(pair['member_pairs'])
            for _, right in pair['member_pairs']:
                self.assertEqual(result.nodes[right].parent, pair['target_pivot_id'])

    def test_local_z_endpoint_and_no_accumulation(self):
        source, pivots, front = fixture()
        result = prepare_landing_gear(source)
        nodes = copy.deepcopy(result.nodes)
        initial = preview_matrices(result, 0)
        endpoint = preview_matrices(result, 1)
        registry = validate_landing_gear(result)
        main = registry['assemblies'][0]
        parent = result.world_matrix(result.nodes[main['pivot_id']].parent)
        expected = parent @ np.array(main['base_local_matrix']) @ rz(main['deploy_degrees'])
        np.testing.assert_allclose(endpoint[main['pivot_id']], expected, atol=1e-8)
        naive = copy.deepcopy(result.nodes[main['pivot_id']])
        naive.rotation[2] += main['deploy_degrees']
        self.assertFalse(np.allclose(endpoint[main['pivot_id']], parent @ compose(naive)))
        for fraction in (0., .35, 1.):
            self.assert_bilateral(result, fraction)
        again = preview_matrices(result, 0)
        for uid in result.nodes:
            np.testing.assert_array_equal(initial[uid], again[uid])
            np.testing.assert_allclose(initial[uid], result.world_matrix(uid), atol=1e-8)
        self.assertEqual(result.nodes, nodes)
        for assembly in registry['assemblies']:
            axis = initial[assembly['pivot_id']][:3, 2]
            np.testing.assert_allclose(endpoint[assembly['pivot_id']][:3, 2], axis, atol=1e-8)
        for side in ('l', 'r'):
            for uid in registry['unbound_members'][side]:
                np.testing.assert_array_equal(initial[uid], endpoint[uid])
        np.testing.assert_array_equal(initial[front], endpoint[front])

    def test_aircraft_frame_and_idempotence(self):
        source, _, _ = fixture(transformed_root=True)
        result = prepare_landing_gear(source)
        again = prepare_landing_gear(result)
        self.assertEqual(again.nodes, result.nodes)
        self.assertEqual(again.settings, result.settings)
        self.assertIsNot(again.nodes, result.nodes)
        self.assertIsNot(again.settings, result.settings)
        self.assert_bilateral(result, .47)
        self.assert_bilateral(result, 1.)

    def test_authorized_missing_helpers_and_wheels(self):
        source, pivots, _ = fixture()
        root = source.settings['fixed_wing']['root_id']
        for side in ('l', 'r'):
            node = Node('vehicle#wheel_' + side + '_part', parent=root, mesh_id=side + '5')
            source.nodes[node.uuid] = node
        originals = copy.deepcopy(source.nodes)
        worlds = {uid: source.world_matrix(uid).copy() for uid in source.nodes}
        result = prepare_landing_gear(source)
        registry = validate_landing_gear(result)
        self.assertEqual(registry['unbound_members'], {'l': [], 'r': []})
        self.assertEqual({side: len(ids) for side, ids in registry['added_members'].items()}, {'l': 3, 'r': 3})
        self.assertEqual(len(registry['pairs'][0]['member_pairs']), 6)
        added = set(registry['added_members']['l'])
        for uid in added:
            self.assertEqual(result.nodes[uid].parent, pivots[0])
            np.testing.assert_allclose(result.world_matrix(uid), worlds[uid], atol=1e-8)
        self.assertEqual(source.nodes, originals)
        self.assert_bilateral(result, 1.)

    def test_missing_counterpart_rejected_atomically(self):
        source, _, _ = fixture()
        uid = next(uid for uid, n in source.nodes.items() if 'gear_r2_' in n.name)
        del source.nodes[uid]
        nodes = copy.deepcopy(source.nodes)
        settings = copy.deepcopy(source.settings)
        with self.assertRaisesRegex(ValueError, 'Missing existing right'):
            prepare_landing_gear(source)
        self.assertEqual(source.nodes, nodes)
        self.assertEqual(source.settings, settings)

    def test_invalid_fraction_and_stale_registry(self):
        source, _, _ = fixture()
        prepared = prepare_landing_gear(source)
        for value in (-.01, 1.01, np.nan, np.inf, 'bad', None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                preview_matrices(prepared, value)
        for change in ('missing', 'axis', 'base', 'duplicate', 'detached', 'unbound'):
            candidate = prepare_landing_gear(prepared)
            registry = candidate.settings['fixed_wing']['landing_gear']
            assembly = registry['assemblies'][0]
            if change == 'missing':
                del candidate.nodes[assembly['members'][0]]
            elif change == 'axis':
                assembly['axis'] = 'X'
            elif change == 'base':
                assembly['base_local_matrix'][0][3] += .1
            elif change == 'duplicate':
                registry['assemblies'][1]['pivot_id'] = assembly['pivot_id']
            elif change == 'detached':
                candidate.nodes[assembly['members'][0]].parent = None
            elif change == 'unbound':
                registry['unbound_members']['l'] = ['missing-node']
            with self.subTest(change=change), self.assertRaises(ValueError):
                prepare_landing_gear(candidate)

    def test_roundtrip(self):
        source, _, _ = fixture()
        prepared = prepare_landing_gear(source)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'roundtrip.wotproj'
            prepared.save(path)
            loaded = Scene.load(path)
            self.assertEqual(validate_landing_gear(loaded), validate_landing_gear(prepared))
            self.assertEqual(len(loaded.nodes), len(prepared.nodes))
            self.assertEqual(loaded.meshes.keys(), prepared.meshes.keys())
            for key, mesh in prepared.meshes.items():
                for attribute in ('positions', 'normals', 'uvs', 'indices'):
                    np.testing.assert_array_equal(getattr(loaded.meshes[key], attribute), getattr(mesh, attribute))
            self.assert_bilateral(loaded, 1.)

    def test_manual_pose_calibration_detached_endpoints_and_roundtrip(self):
        raw, _, _ = fixture(transformed_root=True)
        scene = prepare_landing_gear(raw)
        config = scene.settings['fixed_wing']['landing_gear']
        main = config['assemblies'][0]
        pivot = scene.nodes[main['pivot_id']]
        pivot.rotation[2] = 86.920403
        pivot.position[2] += .036167044
        for a in config['assemblies'][2:]:
            scene.nodes[a['pivot_id']].rotation[0] += 17.
        self.check_manual_calibration(scene)

    def check_manual_calibration(self, scene):
        original_nodes, original_settings = copy.deepcopy(scene.nodes), copy.deepcopy(scene.settings)
        registry = scene.settings['fixed_wing']['landing_gear']
        main = next(a for a in registry['assemblies'] if a['label'] == '主支柱' and a['side'] == 'l')
        source = main['pivot_id']
        expected_local = compose(scene.nodes[source]).copy()
        original_worlds = {uid: scene.world_matrix(uid).copy() for uid in [source] + main['members']}
        calibrated = calibrate_landing_gear(scene)
        self.assertEqual(scene.nodes, original_nodes)
        self.assertEqual(scene.settings, original_settings)
        self.assertIsNot(calibrated.nodes, scene.nodes)
        self.assertIsNot(calibrated.settings, scene.settings)
        for uid in scene.meshes:
            self.assertIs(calibrated.meshes[uid], scene.meshes[uid])
        config = validate_landing_gear(calibrated)
        self.assertEqual(config['version'], 2)
        frames = preview_matrices(calibrated, 1.)
        for uid, expected in original_worlds.items():
            np.testing.assert_allclose(frames[uid], expected, atol=1e-10)
        for a in config['assemblies']:
            np.testing.assert_allclose(compose(calibrated.nodes[a['pivot_id']]), a['base_local_matrix'], atol=1e-12)
            for uid in a['members']:
                self.assertEqual(calibrated.nodes[uid], scene.nodes[uid])
            if a['label'] == '主支柱':
                self.assertEqual(a['motion_kind'], 'manual_pose')
                if a['side'] == 'l':
                    np.testing.assert_array_equal(a['deployed_local_matrix'], expected_local)
            else:
                self.assertNotIn('motion_kind', a)
                parent = calibrated.world_matrix(calibrated.nodes[a['pivot_id']].parent)
                np.testing.assert_allclose(frames[a['pivot_id']], parent @ np.array(a['base_local_matrix']) @ rz(a['deploy_degrees']), atol=1e-10)
        initial = preview_matrices(calibrated, 0.)
        mid = preview_matrices(calibrated, .43)
        for fraction in (0., .43, 1., .7, 0.):
            self.assert_bilateral(calibrated, fraction)
        for uid in initial:
            np.testing.assert_array_equal(initial[uid], preview_matrices(calibrated, 0.)[uid])
            np.testing.assert_array_equal(mid[uid], preview_matrices(calibrated, .43)[uid])
        again = calibrate_landing_gear(calibrated)
        self.assertEqual(again.nodes, calibrated.nodes)
        self.assertEqual(again.settings, calibrated.settings)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'manual.wotproj'
            calibrated.save(path)
            loaded = Scene.load(path)
            self.assertEqual(validate_landing_gear(loaded), config)
            for uid in frames:
                np.testing.assert_allclose(preview_matrices(loaded, 1.)[uid], frames[uid], atol=1e-10)
        return calibrated

    def test_calibration_rejects_no_hand_pose_and_invalid_endpoint(self):
        scene = prepare_landing_gear(fixture()[0])
        with self.assertRaisesRegex(ValueError, 'No hand-posed'):
            calibrate_landing_gear(scene)
        main = scene.settings['fixed_wing']['landing_gear']['assemblies'][0]
        scene.nodes[main['pivot_id']].rotation[2] = 86.9
        calibrated = calibrate_landing_gear(scene)
        for value in (None, np.zeros((4, 4)).tolist(), np.full((4, 4), np.nan).tolist()):
            broken = copy.deepcopy(calibrated.settings)
            calibrated.settings['fixed_wing']['landing_gear']['assemblies'][0]['deployed_local_matrix'] = value
            with self.assertRaises(ValueError):
                validate_landing_gear(calibrated)
            calibrated.settings = broken
        calibrated.settings['fixed_wing']['landing_gear']['version'] = 1
        validate_landing_gear(calibrated)  # Optional motion fields also work in v1.

    def test_rodrigues_identity_pi_and_scale_translation(self):
        from tank_workshop.landing_gear import _manual_local
        base = np.eye(4)
        for degrees in (0., .00000001, 90., 179.9999999, 180.):
            endpoint = rz(degrees)
            np.testing.assert_allclose(_manual_local(base, endpoint, .5), rz(degrees / 2), atol=1e-8)
            np.testing.assert_array_equal(_manual_local(base, endpoint, 0.), base)
            np.testing.assert_array_equal(_manual_local(base, endpoint, 1.), endpoint)
        endpoint = rz(90.)
        endpoint[:3, :3] = endpoint[:3, :3] @ np.diag([2., 3., 4.])
        endpoint[:3, 3] = [4., 6., 8.]
        middle = rz(45.)
        middle[:3, :3] = middle[:3, :3] @ np.diag([1.5, 2., 2.5])
        middle[:3, 3] = [2., 3., 4.]
        np.testing.assert_allclose(_manual_local(base, endpoint, .5), middle, atol=1e-12)

    def test_actual_saved_manual_endpoint_read_only(self):
        path = Path(__file__).resolve().parents[1] / '模组工程' / '固定翼' / 'J-5-后起落架镜像收放测试.wotproj'
        if not path.is_file():
            self.skipTest('Local manual J-5 project not present')
        scene = load_fixture(path)
        self.check_manual_calibration(scene)

    def test_actual_j5_if_available_read_only(self):
        path = Path(__file__).resolve().parents[1] / '模组工程' / '固定翼' / 'J-5-后起落架镜像收放测试.wotproj'
        if not path.is_file():
            self.skipTest('Local J-5 project not present')
        # Load in memory: avoid extraction, saving, or modifying project/assets.
        scene = load_fixture(path)
        # Saved projects may intentionally contain a hand-posed endpoint.
        existing = scene.settings.get('fixed_wing', {}).get('landing_gear')
        if existing:
            for assembly in existing['assemblies']:
                set_matrix(scene.nodes[assembly['pivot_id']], assembly['base_local_matrix'])
        original_nodes = copy.deepcopy(scene.nodes)
        prepared = prepare_landing_gear(scene)
        registry = validate_landing_gear(prepared)
        self.assertEqual(scene.nodes, original_nodes)
        self.assertEqual(len(prepared.nodes), len(scene.nodes) + (0 if existing else 3))
        self.assertEqual(prepared.meshes.keys(), scene.meshes.keys())
        self.assertEqual([a['deploy_degrees'] for a in registry['assemblies'] if a['side'] == 'l'], [90., 90., -90.])
        original_main_count = sum(n.mesh_id is not None and n.parent == registry['pairs'][0]['source_pivot_id']
                                  for n in scene.nodes.values())
        self.assertEqual(len(registry['pairs'][0]['member_pairs']), original_main_count + (0 if existing else 2))
        self.assertEqual(registry['unbound_members'], {'l': [], 'r': []})
        added_left = set(registry['added_members']['l'])
        self.assertEqual(len(added_left), 2)
        for uid, original in original_nodes.items():
            if uid in added_left:
                np.testing.assert_allclose(prepared.world_matrix(uid), scene.world_matrix(uid), atol=1e-8)
            elif not any(token in original.name for token in ('gear_r', 'wheel_r')):
                self.assertEqual(prepared.nodes[uid], original)
        self.assert_bilateral(prepared, .5)
        self.assert_bilateral(prepared, 1.)
        initial, final = preview_matrices(prepared, 0), preview_matrices(prepared, 1)
        for assembly in registry['assemblies']:
            before, after = [], []
            for uid in assembly['members']:
                p = prepared.meshes[prepared.nodes[uid].mesh_id].positions
                before.extend(p @ initial[uid][:3, :3].T + initial[uid][:3, 3])
                after.extend(p @ final[uid][:3, :3].T + final[uid][:3, 3])
            self.assertLess(np.mean(after, axis=0)[1], np.mean(before, axis=0)[1])


if __name__ == '__main__':
    unittest.main()
