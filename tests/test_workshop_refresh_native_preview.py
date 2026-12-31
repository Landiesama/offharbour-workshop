"""Atomic in-memory proxy refresh tests; no game resources or GUI required."""
from copy import deepcopy
import pickle
import unittest
from unittest.mock import patch

import numpy as np

from tank_workshop.core import Material, Mesh, Node, Scene
from tank_workshop.native_preview import PROXY_NOTE
from tank_workshop.refresh_native_preview import refresh_native_preview


def part(role):
    return dict(nation='ussr', vehicle='TestTank', role=role,
                label=role.title(), model='vehicles/' + role + '.model')


def add_mesh(scene, name, material='native'):
    mesh = Mesh(name, name, np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]),
                np.ones((3, 3)), np.zeros((3, 2)), np.array([[0, 1, 2]]), material)
    scene.meshes[name] = mesh
    scene.materials.setdefault(material, Material(material))
    return mesh


class RefreshNativePreviewTests(unittest.TestCase):
    def setUp(self):
        self.scene = Scene()
        self.parts = [part(role) for role in ('chassis', 'hull', 'turret', 'gun')]
        self.scene.settings = dict(native_parts=deepcopy(self.parts), other={'keep': True},
                                   native_preview_notes=['TestTank / Chassis：old',
                                                         'TestTank / Gun：old', 'keep note'])
        parent = self.scene.add_empty('user group')
        parent.rotation = [0, 30, 0]
        self.proxies = []
        for role in ('chassis', 'gun'):
            mesh = add_mesh(self.scene, 'old-' + role, 'oldmat-' + role)
            node = Node(role + ' proxy [' + PROXY_NOTE + ']', parent=parent.uuid,
                        position=[4.5, 8.25, -3.5], rotation=[12, 23, 34], scale=[2, 3, 4],
                        role=role, mesh_id=mesh.id,
                        settings={'native_preview_proxy': True, 'native_preview_note': PROXY_NOTE,
                                  'native_part_ref': part(role), 'user_edit': ['preserve']})
            self.scene.nodes[node.uuid] = node
            self.proxies.append(node)
        self.old = []
        for role in ('hull', 'turret'):
            mesh = add_mesh(self.scene, 'old-' + role)
            node = Node('old' + role, mesh_id=mesh.id, settings={'source_part': part(role)})
            self.scene.nodes[node.uuid] = node
            self.old.append(node)

    def build(self, temporary, sources, parts, cache):
        self.assertIsNot(temporary, self.scene)
        self.assertEqual(parts, self.parts)
        nodes = []
        for ref in parts:
            mesh = add_mesh(temporary, 'built-' + ref['role'])
            node = Node('real-' + ref['role'], mesh_id=mesh.id, position=[100, 200, 300],
                        role=ref['role'], settings={'source_part': deepcopy(ref)})
            temporary.nodes[node.uuid] = node
            nodes.append(node)
        temporary.materials['unused'] = Material('unused')
        return dict(nodes=nodes, preview_notes=[], mounts={})

    def refresh(self, builder=None):
        with patch('tank_workshop.refresh_native_preview.build_native_preview', side_effect=builder or self.build):
            return refresh_native_preview(self.scene, object(), 'cache')

    def test_transform_identity_materials_and_only_proxy_parts(self):
        before = deepcopy(self.proxies)
        matrices = [self.scene.world_matrix(node.uuid) for node in before]
        old_material = self.scene.materials['native']
        result = self.refresh()
        self.assertEqual((result['replaced'], result['replaced_nodes'], result['triangles'],
                          result['pending_proxies']), (2, 2, 2, 0))
        for original, matrix in zip(before, matrices):
            group = self.scene.nodes[original.uuid]
            self.assertIsNone(group.mesh_id)
            self.assertNotIn('proxy', group.name.lower())
            self.assertNotIn(PROXY_NOTE, group.name)
            self.assertNotIn('native_preview_proxy', group.settings)
            for field in ('parent', 'position', 'rotation', 'scale', 'role', 'visible'):
                self.assertEqual(getattr(group, field), getattr(original, field))
            self.assertEqual(group.settings['user_edit'], ['preserve'])
            children = [n for n in self.scene.nodes.values() if n.parent == group.uuid]
            self.assertEqual(len(children), 1)
            child = children[0]
            self.assertEqual((child.position, child.rotation, child.scale), ([0, 0, 0], [0, 0, 0], [1, 1, 1]))
            np.testing.assert_allclose(self.scene.world_matrix(child.uuid), matrix)
            self.assertNotIn(original.mesh_id, self.scene.meshes)
            self.assertNotEqual(self.scene.meshes[child.mesh_id].material, 'native')
        for node in self.old:
            self.assertIs(self.scene.nodes[node.uuid], node)
        self.assertIs(self.scene.materials['native'], old_material)
        self.assertNotIn('unused', self.scene.materials)
        self.assertEqual(self.scene.settings['native_preview_notes'], ['keep note'])
        self.assertEqual(self.scene.settings['native_parts'], self.parts)
        self.assertEqual(len(self.scene.meshes), 4)
        # A second invocation is a no-op and never builds all parts again.
        with patch('tank_workshop.refresh_native_preview.build_native_preview') as build:
            self.assertEqual(refresh_native_preview(self.scene, None, 'cache')['replaced'], 0)
            build.assert_not_called()

    def test_shared_proxy_mesh_is_retained_and_existing_children_survive(self):
        proxy = self.proxies[0]
        sharing = Node('shared mesh', mesh_id=proxy.mesh_id)
        child = Node('user child', parent=proxy.uuid, position=[9, 8, 7])
        self.scene.nodes[sharing.uuid], self.scene.nodes[child.uuid] = sharing, child
        self.refresh()
        self.assertIn(proxy.mesh_id, self.scene.meshes)
        self.assertIs(self.scene.nodes[child.uuid], child)
        self.assertEqual(child.position, [9, 8, 7])

    def test_still_proxy_preserves_original_and_reports_reason(self):
        original = self.proxies[1]
        def builder(*args):
            result = self.build(*args)
            for node in result['nodes']:
                if node.role == 'gun':
                    node.settings['native_preview_proxy'] = True
            result['preview_notes'] = ['TestTank / Gun：decoder pending']
            return result
        result = self.refresh(builder)
        self.assertEqual((result['replaced'], result['pending_proxies']), (1, 1))
        self.assertIs(self.scene.nodes[original.uuid], original)
        self.assertIn(original.mesh_id, self.scene.meshes)
        self.assertEqual(result['pending_details'][0]['uuid'], original.uuid)
        self.assertIn('TestTank / Gun：old', result['preview_notes'])
        self.assertIn('TestTank / Gun：decoder pending', result['preview_notes'])
        self.assertNotIn('TestTank / Chassis：old', result['preview_notes'])
        retried = self.refresh()
        self.assertEqual((retried['replaced'], retried['pending_proxies']), (1, 0))
        self.assertEqual(retried['preview_notes'], ['keep note'])

    def test_decoder_failure_is_atomic_even_after_temporary_mutation(self):
        before = pickle.dumps(self.scene)
        dictionaries = (self.scene.nodes, self.scene.meshes, self.scene.materials, self.scene.settings)
        def broken(temporary, sources, parts, cache):
            self.build(temporary, sources, parts, cache)
            parts[0]['model'] = 'mutated'
            raise ValueError('decoder failed')
        with self.assertRaisesRegex(ValueError, 'decoder failed'):
            self.refresh(broken)
        self.assertEqual(pickle.dumps(self.scene), before)
        for actual, original in zip((self.scene.nodes, self.scene.meshes, self.scene.materials, self.scene.settings), dictionaries):
            self.assertIs(actual, original)

    def test_commit_preparation_failure_is_atomic_after_first_replacement(self):
        before = pickle.dumps(self.scene)
        def broken(*args):
            result = self.build(*args)
            args[0].meshes['built-gun'].material = 'missing material'
            return result
        with self.assertRaisesRegex(ValueError, '材质缺失'):
            self.refresh(broken)
        self.assertEqual(pickle.dumps(self.scene), before)

    def test_missing_match_stays_pending(self):
        self.proxies[1].settings['native_part_ref']['model'] = 'other.model'
        result = self.refresh()
        self.assertEqual((result['replaced'], result['pending_proxies']), (1, 1))
        self.assertIs(self.scene.nodes[self.proxies[1].uuid], self.proxies[1])


if __name__ == '__main__':
    unittest.main()
