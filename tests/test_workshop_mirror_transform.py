"""Object mirrors preserve scene identity and reject lossy shear atomically."""
from copy import deepcopy
from itertools import combinations
from pathlib import Path
import tempfile
import unittest

import numpy as np

from tank_workshop.core import Material, Mesh, Scene, compose
from tank_workshop.mirror_transform import build_mirror_candidate, mirror_preview_transforms


class MirrorTransformTests(unittest.TestCase):
    def scene(self):
        scene = Scene()
        scene.settings = {'helicopter': {'enabled': True}, 'custom': [1, 2]}
        mesh = Mesh('mesh', 'triangle', np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]),
                    np.array([[0., 0., 1.]] * 3), np.zeros((3, 2)),
                    np.array([[0, 1, 2]], dtype=np.uint32), 'paint')
        scene.meshes[mesh.id] = mesh
        scene.materials['paint'] = Material('paint', properties={'roughness': .4})
        node = scene.add_empty('body')
        node.mesh_id = mesh.id
        node.position = [3., 4., 5.]
        node.rotation = [21., -32., 43.]
        node.scale = [-2., 3., 4.]
        return scene, node

    def assertMatrix(self, left, right):
        np.testing.assert_allclose(left, right, atol=1e-8, rtol=1e-8)

    def test_all_axis_subsets_world_and_negative_scale(self):
        for count in (1, 2, 3):
            for axes in combinations('XYZ', count):
                with self.subTest(axes=axes):
                    scene, node = self.scene()
                    before = scene.world_matrix(node.uuid)
                    candidate = build_mirror_candidate(scene, [node.uuid], axes, pivot='world')
                    reflection = np.diag([-1. if a in axes else 1. for a in 'XYZ'] + [1.])
                    self.assertMatrix(candidate.world_matrix(node.uuid), reflection @ before)
                    self.assertMatrix(scene.world_matrix(node.uuid), before)
                    self.assertEqual(candidate.settings, scene.settings)
                    self.assertEqual(candidate.nodes.keys(), scene.nodes.keys())

    def test_parent_and_child_selection_uses_root_median_and_reflects_once(self):
        scene, root = self.scene()
        root.rotation = [0., 0., 0.]
        root.scale = [1., 1., 1.]
        child = scene.add_empty('child', root.uuid)
        child.position = [8., 2., 1.]
        child.mesh_id = 'mesh'
        other = scene.add_empty('other')
        other.position = [7., 8., 9.]
        candidate = build_mirror_candidate(scene, [root.uuid, child.uuid, other.uuid, child.uuid], 'X')
        reflection = np.diag([-1., 1., 1., 1.])
        reflection[0, 3] = 10.  # mean of root x=3 and other x=7; child ignored
        for node in (root, child, other):
            self.assertMatrix(candidate.world_matrix(node.uuid), reflection @ scene.world_matrix(node.uuid))
        self.assertMatrix(compose(candidate.nodes[child.uuid]), compose(child))
        deltas = mirror_preview_transforms(scene, candidate)
        self.assertEqual(set(deltas), {root.uuid, child.uuid, other.uuid})
        for uid, delta in deltas.items():
            self.assertMatrix(delta @ scene.world_matrix(uid), candidate.world_matrix(uid))

    def test_empty_group_mirrors_subtree_and_omits_unaffected_sibling(self):
        scene, node = self.scene()
        group = scene.add_empty('pivot group')
        group.position = [2., 1., 3.]
        group.rotation = [0., 35., 0.]
        node.parent = group.uuid
        sibling = scene.add_empty('unselected')
        candidate = build_mirror_candidate(scene, [group.uuid], 'YZ', pivot='world')
        reflection = np.diag([1., -1., -1., 1.])
        self.assertMatrix(candidate.world_matrix(node.uuid), reflection @ scene.world_matrix(node.uuid))
        self.assertMatrix(compose(candidate.nodes[node.uuid]), compose(node))
        self.assertEqual(set(mirror_preview_transforms(scene, candidate)), {group.uuid, node.uuid})
        self.assertMatrix(candidate.world_matrix(sibling.uuid), scene.world_matrix(sibling.uuid))

    def test_child_under_rotated_uniform_parent_accepts_world_reflection(self):
        scene, node = self.scene()
        parent = scene.add_empty('parent')
        parent.position = [10., -2., 7.]
        parent.rotation = [31., 42., 13.]
        parent.scale = [2., 2., 2.]
        node.parent = parent.uuid
        candidate = build_mirror_candidate(scene, [node.uuid], 'X', pivot='world')
        self.assertMatrix(candidate.world_matrix(node.uuid),
                          np.diag([-1., 1., 1., 1.]) @ scene.world_matrix(node.uuid))
        self.assertMatrix(candidate.world_matrix(parent.uuid), scene.world_matrix(parent.uuid))

    def test_active_original_world_origin_and_single_median(self):
        scene, node = self.scene()
        active = scene.add_empty('active')
        active.position = [10., 20., 30.]
        candidate = build_mirror_candidate(scene, [node.uuid, active.uuid], 'XYZ', pivot='active', active_id=active.uuid)
        self.assertMatrix(candidate.world_matrix(active.uuid)[:3, 3], active.position)
        self.assertMatrix(candidate.world_matrix(node.uuid)[:3, 3], [17., 36., 55.])
        candidate = build_mirror_candidate(scene, [node.uuid], 'XYZ')
        self.assertMatrix(candidate.world_matrix(node.uuid)[:3, 3], node.position)

    def test_local_uses_orthogonal_active_world_orientation(self):
        scene, node = self.scene()
        active = scene.add_empty('active')
        active.rotation = [0., 0., 90.]
        active.scale = [-2., 3., 4.]
        candidate = build_mirror_candidate(scene, [node.uuid], 'X', pivot='world', active_id=active.uuid, space='local')
        reflection = np.diag([1., -1., 1., 1.])
        self.assertMatrix(candidate.world_matrix(node.uuid), reflection @ scene.world_matrix(node.uuid))

    def test_atomic_shear_rejection_after_another_root_was_processed(self):
        scene, first = self.scene()
        parent = scene.add_empty('nonuniform parent')
        parent.scale = [2., 1., 1.]
        parent.rotation = [0., 0., 30.]
        child = scene.add_empty('child', parent.uuid)
        child.mesh_id = 'mesh'
        original = deepcopy(scene)
        with self.assertRaisesRegex(ValueError, '剪切.*父级缩放'):
            build_mirror_candidate(scene, [first.uuid, child.uuid], 'X', pivot='world')
        self.assertEqual(scene.nodes, original.nodes)
        self.assertEqual(scene.settings, original.settings)
        for uid in scene.nodes:
            self.assertMatrix(scene.world_matrix(uid), original.world_matrix(uid))

    def test_double_reflection_restores_world_matrices(self):
        scene, node = self.scene()
        child = scene.add_empty('child', node.uuid)
        child.position = [2., 3., 4.]
        for pivot in ('world', 'median', 'active'):
            for axes in ('X', 'XY', 'XYZ'):
                with self.subTest(pivot=pivot, axes=axes):
                    once = build_mirror_candidate(scene, [node.uuid], axes, pivot=pivot, active_id=child.uuid)
                    twice = build_mirror_candidate(once, [node.uuid], axes, pivot=pivot, active_id=child.uuid)
                    for uid in scene.nodes:
                        self.assertMatrix(twice.world_matrix(uid), scene.world_matrix(uid))

    def test_detached_mesh_material_settings_and_source_unchanged(self):
        scene, node = self.scene()
        candidate = build_mirror_candidate(scene, [node.uuid], 'X')
        candidate.meshes['mesh'].positions[0, 0] = 90.
        candidate.materials['paint'].properties['roughness'] = 1.
        candidate.settings['custom'].append(3)
        candidate.nodes[node.uuid].settings['new'] = 1
        self.assertEqual(scene.meshes['mesh'].positions[0, 0], 0.)
        self.assertEqual(scene.materials['paint'].properties['roughness'], .4)
        self.assertEqual(scene.settings['custom'], [1, 2])
        self.assertEqual(node.settings, {})

    def test_save_reload_preserves_reflected_geometry_and_metadata(self):
        scene, node = self.scene()
        candidate = build_mirror_candidate(scene, [node.uuid], 'XYZ', pivot='world')
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'mirror.tankproj'
            candidate.save(path)
            loaded = Scene.load(path)
            self.assertEqual(loaded.nodes.keys(), scene.nodes.keys())
            self.assertEqual(loaded.settings, scene.settings)
            self.assertMatrix(loaded.world_matrix(node.uuid), candidate.world_matrix(node.uuid))
            self.assertMatrix(loaded.meshes['mesh'].positions, scene.meshes['mesh'].positions)

    def test_native_provenance_conversion_only_for_geometry_change(self):
        scene, node = self.scene()
        scene.settings.update(native_parts=[{'role': 'hull'}], native_reference={'model': 'source'})
        node.settings['native_reference'] = {'part': 'hull'}
        original = deepcopy(scene.settings)
        empty = scene.add_empty('empty')
        unchanged = build_mirror_candidate(scene, [empty.uuid], 'X')
        self.assertEqual(unchanged.settings, original)
        candidate = build_mirror_candidate(scene, [node.uuid], 'X')
        self.assertNotIn('native_parts', candidate.settings)
        self.assertNotIn('native_reference', candidate.settings)
        self.assertEqual(candidate.settings['mirror_native_origin']['native_parts'], original['native_parts'])
        self.assertEqual(candidate.nodes[node.uuid].settings['mirror_native_origin']['native_reference'], {'part': 'hull'})
        self.assertEqual(candidate.settings['helicopter'], original['helicopter'])
        self.assertEqual(scene.settings, original)
        self.assertIn('native_reference', node.settings)

    def test_no_axes_or_selection_is_detached_noop(self):
        scene, node = self.scene()
        for ids, axes in (([node.uuid], []), ([], 'X')):
            candidate = build_mirror_candidate(scene, ids, axes)
            self.assertIsNot(candidate, scene)
            self.assertEqual(candidate.nodes, scene.nodes)
            self.assertEqual(candidate.settings, scene.settings)
            self.assertEqual(mirror_preview_transforms(scene, candidate), {})

    def test_invalid_axes_nodes_pivots_spaces_and_nonfinite(self):
        scene, node = self.scene()
        for ids, axes, kwargs in (([node.uuid], ['W'], {}), (['missing'], 'X', {}),
                                 ([node.uuid], 'X', {'pivot': 'bad'}),
                                 ([node.uuid], 'X', {'space': 'bad'}),
                                 ([node.uuid], 'X', {'pivot': 'active'}),
                                 ([node.uuid], 'X', {'space': 'local'})):
            with self.subTest(ids=ids, axes=axes, kwargs=kwargs), self.assertRaises(ValueError):
                build_mirror_candidate(scene, ids, axes, **kwargs)
        node.position[0] = float('nan')
        with self.assertRaisesRegex(ValueError, '非有限'):
            build_mirror_candidate(scene, [node.uuid], 'X')


if __name__ == '__main__':
    unittest.main()
