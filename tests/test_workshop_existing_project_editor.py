"""Focused transactional tests for secondary editing (no GL/client required)."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from copy import deepcopy
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication
from tank_workshop.core import Scene, Node, Mesh
from tank_workshop.existing_project_editor import ExistingProjectEditor


def fixture(native=False, tagged=False):
    scene = Scene()
    scene.settings = {'vehicle': {'name': 'My tank', 'nation': 'ussr'}, 'other': {'keep': [1, 2]},
                      'gun_pitch_limits': {'min_pitch': -12., 'max_pitch': 25.},
                      'turret_limits': {'full_rotation': False, 'yaw_min': -55., 'yaw_max': 65., 'rotation_speed': 42.125},
                      'chassis_performance': {'version': 1, 'rotation_speed': 47.125},
                      'mobility_performance': {'version': 1, 'forward': 71.5, 'backward': 29., 'power_factor': 1.4,
                                               'mass_factor': 1.2, 'terrain_factor': .8, 'brake_factor': 1.1, 'climb_angle': 28.}}
    root = scene.add_empty('external root'); root.position = [2., 3., 4.]; root.rotation = [0., 35., 0.]
    for index, role in enumerate(('hull', 'chassis', 'turret', 'gun')):
        group = scene.add_empty(role, root.uuid); group.role = role; group.position = [0., index * .4, 0.]
        mesh = Mesh(role, role, np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]], dtype=np.float32),
                    np.zeros((3, 3)), np.zeros((3, 2)), np.array([[0, 1, 2]], dtype=np.uint32))
        scene.meshes[role] = mesh
        node = Node(role + ' mesh', parent=group.uuid, role=role, mesh_id=role,
                    position=[.3, 0., .5], rotation=[5., 0., 7.], scale=[1., 2., 1.])
        node.settings['custom_setting'] = {'keep': True}
        scene.nodes[node.uuid] = node
        part = {'role': role, 'label': role, 'nation': 'ussr', 'vehicle': 'fixture', 'model': role + '.model'}
        if tagged:
            node.settings['instance_id'] = role + '-1'
            scene.settings.setdefault('assembly_instances', []).append(
                {'instance_id': role + '-1', 'role': role, 'part': part,
                 'position': [9., 8., 7.], 'world_position': [1., 2., 3.],
                 'rotation_deg': [0., 10., 0.], 'scale': [1., 1., 1.]})
        if native:
            scene.settings.setdefault('native_parts', []).append(part)
    scene.settings['wizard_pivots'] = {role: {'world_position': [3., 4., 5.], 'axis': axis}
                                        for role, axis in [('gun', 'X'), ('turret', 'Y')]}
    return scene


class ExistingEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, scene=None, stage='model'):
        editor = ExistingProjectEditor(None, None, stage, scene=scene or fixture())
        self.addCleanup(editor.deleteLater)
        self.addCleanup(editor.reject)
        return editor

    def assert_world_equal(self, a, b):
        self.assertEqual(set(a.nodes), set(b.nodes))
        for uid in a.nodes:
            np.testing.assert_allclose(a.world_matrix(uid), b.world_matrix(uid), atol=1e-10)

    def test_external_current_geometry_preview_and_cancel(self):
        scene = fixture()
        before = deepcopy(scene)
        editor = self.make(scene)
        node_items = [i for i in editor.preview_viewport.items if not i.get('pivot_marker')]
        self.assertEqual(len(node_items), len(scene.nodes))
        for instance in editor._instances:
            for index, node in enumerate(editor._instance_nodes[instance['instance_id']]):
                from tank_workshop.part_wizard import instance_item_id
                item = next(i for i in node_items if i['id'] == instance_item_id(instance['instance_id'], index))
                np.testing.assert_allclose(item['matrix'], scene.world_matrix(node.uuid), atol=1e-10)
        editor._instances[0]['position'][0] += 9
        editor.reject()
        self.assert_world_equal(scene, before)
        self.assertEqual(scene.settings, before.settings)

    def test_noop_native_and_assembly_preserve_world_and_settings(self):
        for native, tagged in [(True, False), (False, True)]:
            with self.subTest(native=native, tagged=tagged):
                scene = fixture(native, tagged)
                editor = self.make(scene)
                candidate = editor.build_candidate()
                self.assert_world_equal(scene, candidate)
                for key, value in scene.settings.items():
                    if key != 'assembly_instances':
                        self.assertEqual(candidate.settings[key], value)
                for uid, node in scene.nodes.items():
                    self.assertEqual(candidate.nodes[uid].parent, node.parent)

    def test_direct_stages_hydrate_limits_speed_and_mobility(self):
        scene = fixture(native=True)
        editor = self.make(scene, 'weapons')
        self.assertEqual(editor.elev_value.value(), 25.)
        self.assertEqual(editor.depress_value.value(), 12.)
        self.assertEqual(editor._pivot_position('gun'), [3., 4., 5.])
        editor.enter_stage('yaw')
        self.assertEqual(editor.turret_speed_input.value(), 42.125)
        self.assertEqual(editor.left_value.value(), 55.)
        editor.enter_stage('mobility')
        self.assertEqual(editor.chassis_speed_input.value(), 47.125)
        editor.enter_stage('speed')
        self.assertEqual(editor.mobility_forward.value(), 71.5)
        self.assertEqual(editor.mobility_inputs['power_factor'].value(), 1.4)
        editor.enter_stage('model')
        editor.enter_stage('speed')
        self.assertEqual(editor.mobility_forward.value(), 71.5)
        candidate = editor.build_candidate()
        self.assertIn('native_parts', candidate.settings)
        self.assert_world_equal(scene, candidate)

    def test_move_preserves_node_locals_and_reopen(self):
        scene = fixture(tagged=True)
        editor = self.make(scene)
        inst = editor._role_instance('gun')
        ids = [n.uuid for n in editor._instance_nodes[inst['instance_id']]]
        inst['position'][0] += 7.
        editor.commit()
        for uid in ids:
            expected = editor._baseline.world_matrix(uid).copy(); expected[0, 3] += 7.
            np.testing.assert_allclose(scene.world_matrix(uid), expected, atol=1e-10)
        reopened = self.make(scene)
        self.assert_world_equal(scene, reopened.build_candidate())
        self.assertEqual(scene.settings['vehicle']['name'], 'My tank')
        self.assertEqual(scene.settings['other'], {'keep': [1, 2]})

    def test_invalid_transform_is_transactional(self):
        scene = fixture(); before = deepcopy(scene)
        editor = self.make(scene)
        editor._instances[0]['scale'] = [0., 1., 1.]
        with self.assertRaises(ValueError):
            editor.commit()
        self.assert_world_equal(scene, before)
        self.assertEqual(scene.settings, before.settings)

    def test_pivot_commit_preserves_meshes_converts_native_with_provenance(self):
        scene = fixture(native=True); before = deepcopy(scene)
        editor = self.make(scene, 'weapons')
        editor._set_pivot_position([7., 8., 9.])
        candidate = editor.build_candidate()
        self.assertNotIn('native_parts', candidate.settings)
        self.assertEqual(candidate.settings['existing_editor_native_origin'], before.settings['native_parts'])
        for uid, node in before.nodes.items():
            if node.mesh_id:
                np.testing.assert_allclose(candidate.world_matrix(uid), before.world_matrix(uid), atol=1e-10)
        self.assertEqual(candidate.settings['wizard_pivots']['gun']['world_position'], [7., 8., 9.])

    def test_external_duplicate_uses_current_geometry(self):
        editor = self.make()
        editor.select_instance(editor._role_instance('gun')['instance_id'])
        duplicate = editor.duplicate_selected()
        self.assertTrue(editor._instance_nodes[duplicate['instance_id']])
        candidate = editor.build_candidate()
        self.assertGreater(len(candidate.nodes), len(editor._baseline.nodes))


if __name__ == '__main__':
    unittest.main()
