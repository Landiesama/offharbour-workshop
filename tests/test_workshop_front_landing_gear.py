import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import numpy as np

from tank_workshop.core import Mesh, Node, Scene, compose, set_matrix
from tank_workshop.front_landing_gear import (
    front_preview_matrices, prepare_front_gear, validate_front_gear,
)
from tank_workshop.landing_gear import assembly_progress, sequence_duration


H = np.diag([-1., 1., 1., 1.])
PROJECTS = Path(__file__).resolve().parents[1] / '模组工程' / '固定翼'
SOURCE = PROJECTS / 'J-5-外侧舱盖120度联动.wotproj'
OLD_CLOSED = PROJECTS / 'J-5-后起落架手动姿态校准.wotproj'


def load_fixture(path):
    """Read project geometry without extracting textures or changing the project."""
    with zipfile.ZipFile(path) as archive:
        data = json.loads(archive.read('project.json'))
        scene = Scene()
        scene.settings = data['settings']
        for values in data['nodes']:
            node = Node(**values)
            scene.nodes[node.uuid] = node
        with np.load(io.BytesIO(archive.read('geometry.npz')), allow_pickle=False) as arrays:
            for values in data['meshes']:
                key = values['id']
                scene.meshes[key] = Mesh(**values, **{
                    attribute: arrays[key + '_' + attribute].copy()
                    for attribute in ('positions', 'normals', 'uvs', 'indices')})
    return scene


def fixture(transformed=False):
    scene = Scene()
    root = scene.add_empty('Airframe')
    if transformed:
        root.position, root.rotation = [4., 2., -5.], [11., 33., -9.]
    scene.settings = {'fixed_wing': {'root_id': root.uuid, 'landing_gear': {
        'assemblies': [], 'sequence': {'door_open_before_main': .6,
                                     'motion_seconds': 4., 'easing': 'smoothstep'}}}}
    scene._temporary = ['keep-textures']
    geometry = Mesh('mesh', 'mesh', np.zeros((3, 3), np.float32),
                    np.zeros((3, 3), np.float32), np.zeros((3, 2), np.float32),
                    np.array([[0, 1, 2]], np.uint32))
    scene.meshes['mesh'] = geometry
    main = scene.add_empty('User main')
    door = scene.add_empty('User door')
    main.position, main.rotation = [.007, -.48, 3.], [0., 0., 0.]
    door.position, door.rotation = [.16, -.52, 3.5], [-11.191, 0., 0.]
    for pivot, axis in ((main, 'X'), (door, 'Z')):
        set_matrix(pivot, scene.world_matrix(root.uuid) @ compose(pivot))
        pivot.settings['rotation_pivot'] = {'axes': [axis], 'purpose': 'unbound'}
    members = {}
    for name, parent in [('gear_c_28_0', main.uuid), ('wheel_c_29_0', main.uuid),
                         ('gear_c1_25_0', door.uuid), ('gear_c2_23_0', root.uuid),
                         ('gear_c3_27_0', root.uuid)]:
        node = Node(name, parent=root.uuid, mesh_id='mesh')
        scene.nodes[node.uuid] = node
        scene.reparent(node.uuid, parent, keep_world=True)
        members[name] = node.uuid
    # Capture arbitrary actual manual endpoints, including translations. They
    # must be interpolated, not reconstructed from a nominal 90 degree angle.
    main.rotation[0] += 92.354
    main.position[1] += .017
    door.rotation[2] += 87.062
    return scene, main.uuid, door.uuid, members


class FrontLandingGearTests(unittest.TestCase):
    def test_detached_source_and_existing_right_reused(self):
        source, main, door, members = fixture()
        nodes, settings = copy.deepcopy(source.nodes), copy.deepcopy(source.settings)
        result = prepare_front_gear(source)
        self.assertEqual(source.nodes, nodes)
        self.assertEqual(source.settings, settings)
        self.assertEqual(len(result.nodes), len(source.nodes) + 1)
        self.assertEqual(result.meshes.keys(), source.meshes.keys())
        self.assertIs(result.meshes['mesh'], source.meshes['mesh'])
        self.assertIsNot(result.meshes, source.meshes)
        self.assertEqual(result._temporary, source._temporary)
        self.assertIsNot(result._temporary, source._temporary)
        config = validate_front_gear(result, result.settings['fixed_wing']['landing_gear']['front'])
        self.assertEqual(len(config['assemblies']), 3)
        self.assertEqual(config['pairs'][0]['member_pairs'], [[members['gear_c1_25_0'], members['gear_c2_23_0']]])
        self.assertEqual(result.nodes[members['gear_c3_27_0']], source.nodes[members['gear_c3_27_0']])
        for name in ('gear_c_28_0', 'wheel_c_29_0', 'gear_c1_25_0'):
            self.assertEqual(result.nodes[members[name]], source.nodes[members[name]])
        self.assertEqual(config['added_members'], [])

    def test_exact_manual_endpoints_and_closed_import_rest(self):
        for transformed in (False, True):
            with self.subTest(transformed=transformed):
                source, main, door, members = fixture(transformed)
                endpoint = {uid: source.world_matrix(uid).copy() for uid in source.nodes}
                result = prepare_front_gear(source)
                config = result.settings['fixed_wing']['landing_gear']['front']
                closed, opened = front_preview_matrices(result, 0), front_preview_matrices(result, 1)
                root = result.settings['fixed_wing']['root_id']
                rest = result.world_matrix(root)
                mirror = rest @ H @ np.linalg.inv(rest)
                for uid in (main, door, members['gear_c_28_0'], members['wheel_c_29_0'], members['gear_c1_25_0']):
                    np.testing.assert_allclose(opened[uid], endpoint[uid], atol=1e-8)
                for a in config['assemblies']:
                    for uid in a['members']:
                        np.testing.assert_allclose(closed[uid], rest, atol=1e-8)
                right = config['pairs'][0]['target_pivot_id']
                np.testing.assert_allclose(opened[right], mirror @ endpoint[door] @ H, atol=1e-8)
                expected_right = opened[right] @ np.linalg.inv(closed[right]) @ rest
                np.testing.assert_allclose(opened[members['gear_c2_23_0']], expected_right, atol=1e-8)
                for t in (0., .2, .5, .9, 1.):
                    frames = front_preview_matrices(result, t)
                    np.testing.assert_allclose(frames[right], mirror @ frames[door] @ H, atol=1e-8)

    def test_no_main_motion_until_door_sixty_percent_and_shared_finish(self):
        source, main, door, _ = fixture()
        result = prepare_front_gear(source)
        registry = result.settings['fixed_wing']['landing_gear']
        low, high = 0., 1.
        for _ in range(60):
            middle = (low + high) / 2
            if assembly_progress(registry, {'label': '前舱盖'}, middle) < .6:
                low = middle
            else:
                high = middle
        threshold = (low + high) / 2
        base = front_preview_matrices(result, 0)
        for fraction in (0., threshold / 2, threshold):
            frames = front_preview_matrices(result, fraction)
            np.testing.assert_allclose(frames[main], base[main], atol=1e-12)
        self.assertFalse(np.allclose(front_preview_matrices(result, threshold + .05)[main], base[main]))
        self.assertFalse(np.allclose(front_preview_matrices(result, threshold)[door], base[door]))
        self.assertAlmostEqual(sequence_duration(registry), 6.2682756914, places=7)
        self.assertEqual(assembly_progress(registry, {'label': '主支柱'}, 1.), 1.)
        frames = front_preview_matrices(result, 1)
        np.testing.assert_allclose(frames[main], source.world_matrix(main), atol=1e-8)

    def test_idempotence_reverse_scrub_and_serialized_registry(self):
        source, _, _, _ = fixture()
        result = prepare_front_gear(source)
        again = prepare_front_gear(result)
        self.assertEqual(again.nodes, result.nodes)
        self.assertEqual(again.settings, result.settings)
        self.assertIsNot(again.nodes, result.nodes)
        nodes = copy.deepcopy(result.nodes)
        snapshots = {t: front_preview_matrices(result, t) for t in (0., .17, .61, 1.)}
        result.settings = json.loads(json.dumps(result.settings))
        for t in (1., .61, .17, 0., .61, 1., 0.):
            frames = front_preview_matrices(result, t)
            for uid, matrix in frames.items():
                np.testing.assert_array_equal(matrix, snapshots[t][uid])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'front-roundtrip.wotproj'
            result.save(path)
            restored = load_fixture(path)
            validated = prepare_front_gear(restored)
            self.assertEqual(validated.nodes, restored.nodes)
            self.assertEqual(validated.settings, result.settings)
            for t, expected in snapshots.items():
                frames = front_preview_matrices(validated, t)
                for uid, matrix in expected.items():
                    np.testing.assert_array_equal(frames[uid], matrix)
        self.assertEqual(result.nodes, nodes)

    def test_zero_bindings_is_detached_noop_partial_and_ambiguous_rejected(self):
        source, main, door, _ = fixture()
        for uid in (main, door):
            del source.nodes[uid].settings['rotation_pivot']
        result = prepare_front_gear(source)
        self.assertEqual(result.nodes, source.nodes)
        self.assertEqual(result.settings, source.settings)
        self.assertIsNot(result.nodes, source.nodes)
        self.assertEqual(front_preview_matrices(result, .5), {})
        for broken in ('partial', 'axis', 'counterpart', 'foreign_member'):
            with self.subTest(broken=broken):
                source, main, door, members = fixture()
                if broken == 'partial':
                    del source.nodes[door].settings['rotation_pivot']
                elif broken == 'axis':
                    source.nodes[main].settings['rotation_pivot']['axes'] = ['Z']
                elif broken == 'counterpart':
                    del source.nodes[members['gear_c2_23_0']]
                else:
                    source.nodes[members['gear_c3_27_0']].parent = main
                with self.assertRaises(ValueError):
                    prepare_front_gear(source)

    def test_reject_invalid_front_registry_and_fractions(self):
        source, _, _, _ = fixture()
        result = prepare_front_gear(source)
        for issue in ('base', 'endpoint', 'axis', 'side', 'role', 'angle', 'member', 'pair', 'source', 'mirror', 'added', 'scale'):
            with self.subTest(issue=issue):
                candidate = copy.deepcopy(result)
                front = candidate.settings['fixed_wing']['landing_gear']['front']
                a = front['assemblies'][0]
                if issue == 'base':
                    a['base_local_matrix'][0][3] += .1
                elif issue == 'endpoint':
                    a['deployed_local_matrix'][0][0] = float('nan')
                elif issue == 'axis':
                    a['axis'] = 'Z'
                elif issue == 'side':
                    a['side'] = 'r'
                elif issue == 'role':
                    a['timing_role'] = 'door'
                elif issue == 'angle':
                    a['deploy_degrees'] = float('inf')
                elif issue == 'member':
                    a['members'][0] = 'missing'
                elif issue == 'pair':
                    front['pairs'][0]['member_pairs'] = []
                elif issue == 'source':
                    a['source_pivot_id'] = 'missing'
                elif issue == 'mirror':
                    front['assemblies'][2]['deployed_local_matrix'][0][3] += .1
                elif issue == 'added':
                    front['added_members'] = ['invented']
                else:
                    a['deployed_local_matrix'][0][0] *= -1
                    a['deployed_local_matrix'][1][0] *= -1
                    a['deployed_local_matrix'][2][0] *= -1
                with self.assertRaises(ValueError):
                    validate_front_gear(candidate, front)
                with self.assertRaises(ValueError):
                    prepare_front_gear(candidate)
        for fraction in (-.1, 1.1, float('nan'), float('inf'), None, 'bad'):
            with self.subTest(fraction=fraction), self.assertRaises(ValueError):
                front_preview_matrices(result, fraction)

    @unittest.skipUnless(SOURCE.exists(), 'Local hand-posed J-5 project is absent')
    def test_actual_latest_source_readonly_exact_endpoints_and_counts(self):
        stat_before = SOURCE.stat()
        source = load_fixture(SOURCE)
        # This regression targets the user's actual two manually opened pivots.
        main, door = '16a3a3e9683044cf8d90a33e942d5894', '98b7a89ab4164b8aaea6ae65b969ae8a'
        if main not in source.nodes or door not in source.nodes:
            self.skipTest('Local source predates manual front bindings')
        nodes, settings = copy.deepcopy(source.nodes), copy.deepcopy(source.settings)
        endpoint = {uid: source.world_matrix(uid).copy() for uid in source.nodes}
        result = prepare_front_gear(source)
        front = result.settings['fixed_wing']['landing_gear']['front']
        self.assertEqual(len(source.nodes), 69)
        self.assertEqual(len(result.nodes), 70)
        self.assertEqual(len(result.meshes), 60)
        self.assertEqual(sum(bool(n.mesh_id) for n in result.nodes.values()), 60)
        self.assertEqual(source.nodes, nodes)
        self.assertEqual(source.settings, settings)
        for key in source.meshes:
            self.assertIs(result.meshes[key], source.meshes[key])
        opened = front_preview_matrices(result, 1.)
        for a in front['assemblies']:
            if a['side'] == 'r':
                continue
            for uid in [a['pivot_id']] + a['members']:
                np.testing.assert_allclose(opened[uid], endpoint[uid], atol=1e-8)
        self.assertEqual(front['pairs'][0]['member_pairs'], [[
            '3bf963296c0e4301bd70aa82e421d787', '04027c3e0dcf4209be5c82eae0deb0ac']])
        for uid, node in source.nodes.items():
            if any(part in node.name for part in ('gear_c3_', 'gear_c4_', 'gear_c5_')):
                self.assertEqual(result.nodes[uid], node)
                np.testing.assert_array_equal(result.world_matrix(uid), endpoint[uid])
        if OLD_CLOSED.exists():
            old = load_fixture(OLD_CLOSED)
            closed = front_preview_matrices(result, 0.)
            for a in front['assemblies']:
                for uid in a['members']:
                    np.testing.assert_allclose(closed[uid], old.world_matrix(uid), atol=1e-8)
        self.assertEqual(SOURCE.stat().st_mtime_ns, stat_before.st_mtime_ns)
        self.assertEqual(SOURCE.stat().st_size, stat_before.st_size)


if __name__ == '__main__':
    unittest.main()
