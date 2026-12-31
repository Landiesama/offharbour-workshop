"""Roll geometry, deployment composition, and settings-only editor transactions."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from copy import deepcopy
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication, QWidget
from tank_workshop.core import Scene, Node, Mesh, uid
from tank_workshop.fixed_wing_roll import (default_config, geometric_center,
    deployed_preview_matrices, preview_matrices, roll_matrix, validate_config)
from tank_workshop.fixed_wing_roll_editor import RollPivotDialog


def fixture():
    scene = Scene(); root = scene.add_empty('J5')
    root.position = [8., 3., -2.]; root.rotation = [0., 0., 45.]
    scene.settings = {'fixed_wing': {'root_id': root.uuid}, 'unrelated': {'keep': True}}
    positions = np.array([[0., 0., 0.], [4., 0., 0.], [0., 2., 6.]])
    mesh = Mesh(uid(), 'body', positions, np.tile([0., 1., 0.], (3, 1)),
                np.zeros((3, 2)), np.array([[0, 1, 2]], dtype=np.uint32))
    scene.meshes[mesh.id] = mesh
    node = Node('body', parent=root.uuid, mesh_id=mesh.id); scene.nodes[node.uuid] = node
    return scene, node.uuid


class Host(QWidget):
    def __init__(self, scene):
        super().__init__(); self.scene = scene; self.history = []; self.dirty = False; self.saves = 0
    def snapshot(self):
        self.history.append(deepcopy(self.scene.settings))
    def mark_dirty(self):
        self.dirty = True
    def save(self):
        self.saves += 1; return True
    def guard(self, function):
        return function()


class RollHelperTests(unittest.TestCase):
    def test_vertex_aabb_excludes_hidden_ancestors_empties_and_internal_helpers(self):
        scene, body = fixture(); world = scene.world_matrix(body)
        p = scene.meshes[scene.nodes[body].mesh_id].positions @ world[:3, :3].T + world[:3, 3]
        expected = (p.min(0) + p.max(0)) / 2
        empty = scene.add_empty('far empty'); empty.position = [10000.] * 3
        hidden = scene.add_empty('hidden'); hidden.visible = False
        clone = deepcopy(scene.nodes[body]); clone.uuid = uid(); clone.parent = hidden.uuid
        clone.position = [5000.] * 3; scene.nodes[clone.uuid] = clone
        internal = deepcopy(clone); internal.uuid = uid(); internal.parent = None
        internal.settings['j5_internal_component_face'] = True; scene.nodes[internal.uuid] = internal
        tiny_mesh = deepcopy(scene.meshes[scene.nodes[body].mesh_id]); tiny_mesh.id = uid()
        tiny_mesh.positions = tiny_mesh.positions * 1e-6; scene.meshes[tiny_mesh.id] = tiny_mesh
        tiny = Node('tiny helper', mesh_id=tiny_mesh.id, position=[-5000.] * 3); scene.nodes[tiny.uuid] = tiny
        np.testing.assert_allclose(geometric_center(scene), expected)
        self.assertNotEqual(default_config(scene)['pivot'], [0., 0., 0.])
        self.assertNotIn('roll_pivot', scene.settings['fixed_wing'])

    def test_positive_right_roll_fixes_pivot_and_preserves_rigidity(self):
        pivot = np.array([12., 6., -3.]); matrix = roll_matrix(pivot, 90.)
        np.testing.assert_allclose((matrix @ np.r_[pivot, 1])[:3], pivot)
        np.testing.assert_allclose((matrix @ np.r_[pivot + [1, 0, 0], 1])[:3], pivot + [0, -1, 0])
        np.testing.assert_allclose(roll_matrix(pivot, 720.), np.eye(4), atol=1e-12)
        np.testing.assert_allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3), atol=1e-12)

    def test_world_preview_does_not_mutate_geometry_or_settings(self):
        scene, body = fixture(); nodes = deepcopy(scene.nodes); settings = deepcopy(scene.settings)
        vertices = scene.meshes[scene.nodes[body].mesh_id].positions.copy()
        for angle in (-720., 0., 90., 720.):
            worlds = preview_matrices(scene, [1., 2., 3.], angle)
            np.testing.assert_allclose(worlds[body], roll_matrix([1., 2., 3.], angle) @ scene.world_matrix(body))
        self.assertEqual(scene.nodes, nodes); self.assertEqual(scene.settings, settings)
        np.testing.assert_array_equal(vertices, scene.meshes[scene.nodes[body].mesh_id].positions)

    def test_active_gear_defaults_deployed_but_baked_ground_uses_current_pose(self):
        scene, body = fixture(); scene.settings['fixed_wing']['landing_gear'] = {'active': True}
        deployed = {key: scene.world_matrix(key) for key in scene.nodes}; deployed[body][1, 3] -= 4.
        with patch('tank_workshop.landing_gear.preview_matrices', return_value=deployed) as gear:
            worlds = preview_matrices(scene, [0., 0., 0.], 45.)
            gear.assert_called_once_with(scene, 1.)
            np.testing.assert_allclose(worlds[body], roll_matrix([0., 0., 0.], 45.) @ deployed[body])
            scene.settings['j5_ground'] = {'version': 1}
            deployed_preview_matrices(scene); gear.assert_called_once()

    def test_empty_scene_and_invalid_values_are_explicit(self):
        with self.assertRaises(ValueError): default_config(Scene())
        for pivot, angle in (([0, 0], 1), ([0, float('nan'), 0], 1), ([0, 0, 0], float('inf'))):
            with self.assertRaises(ValueError): roll_matrix(pivot, angle)
        for config in ({'version': 2}, {'version': 1, 'pivot': [0, 0, 0], 'roll_rate': -1}):
            with self.assertRaises(ValueError): validate_config(config)


class RollEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
    def setUp(self):
        scene, self.body = fixture(); self.host = Host(scene); self.dialog = RollPivotDialog(self.host)
    def tearDown(self):
        self.dialog.reject(); self.dialog.deleteLater(); self.host.deleteLater(); self.app.processEvents()

    def test_live_xyz_edits_keep_animation_and_model_unchanged(self):
        nodes = deepcopy(self.host.scene.nodes); settings = deepcopy(self.host.scene.settings)
        self.dialog.auto_button.setChecked(True)
        self.dialog.x_spin.setValue(18.123456)
        self.assertTrue(self.dialog.timer.isActive())
        with patch.object(self.dialog, 'clock') as clock:
            clock.elapsed.return_value = 1500
            self.dialog.animate()
        self.assertAlmostEqual(self.dialog.angle, 90.)
        self.dialog.slider.setValue(-4500)
        self.assertFalse(self.dialog.timer.isActive()); self.assertEqual(self.dialog.angle, -45.)
        self.assertEqual(self.host.scene.nodes, nodes); self.assertEqual(self.host.scene.settings, settings)
        markers = {item['id']: item for item in self.dialog.viewport.items if item.get('empty')}
        np.testing.assert_allclose(markers['__roll_pivot__']['matrix'][:3, 3], self.dialog.pivot)
        self.assertEqual(markers['__roll_axis__']['pivot_axes'], ['Z'])

    def test_apply_and_save_are_settings_only_and_snapshot_once(self):
        nodes = deepcopy(self.host.scene.nodes); settings = deepcopy(self.host.scene.settings)
        self.dialog.set_angle(137.)
        self.dialog.x_spin.setValue(9.25)
        self.assertTrue(self.dialog.apply_config()); self.assertTrue(self.host.dirty)
        self.assertEqual(len(self.host.history), 1); self.assertFalse(self.dialog.apply_config())
        config = self.host.scene.settings['fixed_wing'].pop('roll_pivot')
        self.assertEqual(self.host.scene.settings, settings)
        self.host.scene.settings['fixed_wing']['roll_pivot'] = config
        self.assertEqual(config, self.dialog.current_config()); self.assertEqual(self.host.scene.nodes, nodes)
        self.dialog.auto_button.setChecked(True); self.assertTrue(self.dialog.save_project())
        self.assertFalse(self.dialog.timer.isActive()); self.assertEqual(self.host.saves, 1)
        self.assertEqual(len(self.host.history), 1)

    def test_direction_speed_reset_and_reopen_configuration(self):
        self.dialog.speed_spin.setValue(120.); self.dialog.direction.setCurrentIndex(1)
        self.dialog.auto_button.setChecked(True)
        with patch.object(self.dialog, 'clock') as clock:
            clock.elapsed.return_value = 1000; self.dialog.animate()
        self.assertAlmostEqual(self.dialog.angle, -120.)
        self.dialog.x_spin.setValue(0.); self.dialog.reset_center()
        np.testing.assert_allclose(self.dialog.pivot, geometric_center(self.host.scene), atol=5e-7)
        self.dialog.apply_config()
        again = RollPivotDialog(self.host)
        try:
            self.assertEqual(again.current_config(), self.dialog.current_config())
            self.assertFalse(again.apply_button.isEnabled())
        finally:
            again.reject(); again.deleteLater()

    def test_ctrl_s_action_stops_playback_and_saves(self):
        self.dialog.auto_button.setChecked(True)
        self.dialog.save_action.trigger()
        self.assertEqual(self.host.saves, 1); self.assertFalse(self.dialog.timer.isActive())
        self.assertEqual(str(self.dialog.save_action.shortcut().toString()), 'Ctrl+S')
        self.dialog.reject(); self.assertFalse(self.dialog.timer.isActive())


if __name__ == '__main__':
    unittest.main()
