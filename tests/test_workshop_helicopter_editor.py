"""Focused offscreen helicopter transaction, binding and actual matrix tests."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from copy import deepcopy
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
from tank_workshop.core import Scene, Mesh, Node
from tank_workshop.helicopter_editor import HelicopterEditor, rotor_angle


def fixture():
    scene = Scene()
    scene.settings = {'vehicle': {'name': 'aircraft'}, 'unknown': {'preserve': [1, 2]}}
    body = scene.add_empty('Aircraft')
    body.position = [3., 2., 1.]
    body.rotation = [0., 18., 0.]
    main = scene.add_empty('Legacy main', body.uuid)
    main.position = [0., 4., 0.]
    main.settings['rotation_pivot'] = {'purpose': 'custom', 'axes': ['Y'], 'custom': 'keep'}
    nested = scene.add_empty('Blade subgroup', main.uuid)
    tail = scene.add_empty('Legacy tail', body.uuid)
    tail.position = [0., 1., -5.]
    tail.settings['rotation_pivot'] = {'purpose': 'custom', 'axes': ['Z']}
    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]], dtype=np.float32)
    mesh = Mesh('triangle', 'Triangle', vertices, np.ones((3, 3)), np.zeros((3, 2)), np.array([[0, 1, 2]], dtype=np.uint32))
    scene.meshes[mesh.id] = mesh
    ids = []
    for name, parent in [('Blade A', nested.uuid), ('Blade B', main.uuid), ('Tail blade', tail.uuid), ('Body', body.uuid)]:
        node = Node(name, parent=parent, mesh_id=mesh.id, position=[1., 0., 0.])
        scene.nodes[node.uuid] = node
        ids.append(node.uuid)
    return scene, main.uuid, tail.uuid, nested.uuid, ids


class Host(QWidget):
    def __init__(self, scene):
        super().__init__()
        self.scene = scene
        self.project = Path('unchanged.wotproj')
        self.history = []
        self.dirty = False
        self.refresh_count = 0

    def snapshot(self):
        self.history.append(deepcopy(self.scene))

    def mark_dirty(self):
        self.dirty = True

    def refresh(self):
        self.refresh_count += 1


class HelicopterEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.scene, self.main, self.tail, self.nested, self.ids = fixture()
        self.host = Host(self.scene)
        self.dialog = HelicopterEditor(self.host)
        self.dialog.timer.stop()

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()
        self.host.close()
        self.app.processEvents()

    def members(self, key):
        return {i.data(Qt.ItemDataRole.UserRole) for i in self.dialog.rotor_fields[key]['members'].selectedItems()}

    def select_members(self, key, ids):
        listing = self.dialog.rotor_fields[key]['members']
        for row in range(listing.count()):
            item = listing.item(row)
            item.setSelected(item.data(Qt.ItemDataRole.UserRole) in ids)

    def test_legacy_descendants_actual_viewport_and_sections(self):
        self.assertEqual(self.members('main_rotor'), set(self.ids[:2]))
        self.assertEqual(self.members('tail_rotor'), {self.ids[2]})
        self.assertEqual(self.dialog.rotor_fields['tail_rotor']['axis'].currentText(), 'Z')
        self.assertEqual({i['id'] for i in self.dialog.preview.items}, set(self.scene.nodes))
        for section, index in [('model', 0), ('rotors', 1), ('flight', 2), ('effects', 3)]:
            self.dialog.enter_section(section)
            self.assertEqual(self.dialog.tabs.currentIndex(), index)

    def test_cancel_is_detached_even_after_transform_pivot_and_pose(self):
        original = self.scene.world_matrix(self.ids[0]).copy()
        self.dialog._pick(self.ids[0])
        self.dialog.transform_fields['position'][0].setValue(55)
        self.dialog.rotor_fields['main_rotor']['pivot'][1].setValue(22)
        self.dialog.pose_sliders['yaw'].setValue(900)
        self.dialog.advance_preview(1.)
        self.dialog.reject()
        np.testing.assert_allclose(self.scene.world_matrix(self.ids[0]), original)
        self.assertNotIn('helicopter', self.scene.settings)
        self.assertEqual(self.host.history, [])
        self.assertFalse(self.host.dirty)

    def test_apply_keeps_identity_unknowns_hierarchy_worlds_and_snapshot(self):
        before = {uid: self.scene.world_matrix(uid).copy() for uid in self.ids}
        self.dialog.rotor_fields['main_rotor']['pivot'][0].setValue(11.)
        self.dialog.fields['yaw_rate_deg_s'].setValue(45)
        self.dialog.downwash_enabled.setChecked(False)
        self.assertTrue(self.dialog.apply(), self.dialog.status.text())
        self.assertIs(self.host.scene, self.scene)
        self.assertEqual(self.host.project, Path('unchanged.wotproj'))
        self.assertEqual(len(self.host.history), 1)
        self.assertNotIn('helicopter', self.host.history[0].settings)
        self.assertEqual(self.scene.nodes[self.ids[0]].parent, self.nested)
        for uid in self.ids:
            np.testing.assert_allclose(self.scene.world_matrix(uid), before[uid], atol=1e-6)
        self.assertEqual(self.scene.settings['unknown'], {'preserve': [1, 2]})
        self.assertEqual(self.scene.nodes[self.main].settings['rotation_pivot']['custom'], 'keep')
        self.assertEqual(self.scene.settings['helicopter']['flight']['yaw_rate_deg_s'], 45)
        self.assertFalse(self.scene.settings['helicopter']['downwash']['enabled'])

    def test_overlap_does_not_publish_or_snapshot(self):
        self.select_members('tail_rotor', {self.ids[0]})
        self.assertFalse(self.dialog.apply())
        self.assertEqual(len(self.host.history), 0)
        self.assertFalse(self.dialog.committed)

    def test_binding_replacement_preserves_geometry_world_and_unrelated_hierarchy(self):
        self.select_members('main_rotor', {self.ids[1], self.ids[3]})
        before = {uid: self.scene.world_matrix(uid) for uid in self.ids}
        candidate = self.dialog.build_candidate()
        self.assertEqual(candidate.nodes[self.ids[3]].parent, self.main)
        self.assertNotEqual(candidate.nodes[self.ids[0]].parent, self.nested)
        for uid in self.ids:
            np.testing.assert_allclose(candidate.world_matrix(uid), before[uid], atol=1e-6)
        self.assertEqual(self.scene.nodes[self.ids[3]].parent, self.scene.nodes[self.main].parent)

    def test_new_groups_for_unbound_multi_selection(self):
        for uid in (self.main, self.tail):
            self.dialog.scene.nodes[uid].settings.pop('rotation_pivot')
        self.dialog.config['main_rotor']['node_id'] = None
        self.dialog.config['tail_rotor']['node_id'] = None
        candidate = self.dialog.build_candidate()
        config = candidate.settings['helicopter']
        self.assertNotEqual(config['main_rotor']['node_id'], config['tail_rotor']['node_id'])
        self.assertIn(config['main_rotor']['node_id'], candidate.nodes)
        self.assertEqual(candidate.nodes[self.ids[0]].parent, config['main_rotor']['node_id'])

    def test_signed_axes_animation_and_bounded_rate_driven_attitude(self):
        self.dialog.fields['start_delay_s'].setValue(0)
        self.dialog.fields['spinup_s'].setValue(1)
        before = self.dialog.scene.world_matrix(self.ids[0]).copy()
        self.dialog.animate.setChecked(True)
        self.dialog.advance_preview(.2)
        self.assertFalse(np.allclose(self.dialog.preview_matrices()[self.ids[0]], before))
        np.testing.assert_allclose(self.dialog.scene.world_matrix(self.ids[0]), before)
        self.dialog.pose_sliders['yaw'].setValue(900)
        self.dialog.pose_sliders['pitch'].setValue(300)
        self.dialog.pose_sliders['roll'].setValue(100)
        self.dialog.advance_preview(1.)
        self.assertEqual(self.dialog._pose, {'yaw': 30., 'pitch': 15., 'roll': 5.})
        self.dialog.fields['pitch_limit_deg'].setValue(8)
        self.dialog.fields['roll_limit_deg'].setValue(3)
        self.assertEqual(self.dialog.pose_sliders['pitch'].maximum(), 80)
        self.assertEqual(self.dialog.pose_sliders['roll'].maximum(), 30)
        self.dialog.advance_preview(100)
        self.assertEqual(self.dialog._pose, {'yaw': 90., 'pitch': 8., 'roll': 3.})
        self.assertAlmostEqual(rotor_angle(1, -2, 2), -180)
        self.assertAlmostEqual(rotor_angle(3, 2, 2), 1440)

    def test_stale_project_rejected_before_snapshot(self):
        self.host.scene = Scene()
        self.assertFalse(self.dialog.apply())
        self.assertEqual(self.host.history, [])
        self.assertFalse(self.dialog.committed)
        self.assertNotIn('helicopter', self.scene.settings)

    def test_main_tail_preview_rotates_around_distinct_authored_axes(self):
        self.dialog.fields['start_delay_s'].setValue(0)
        self.dialog.fields['spinup_s'].setValue(1)
        self.dialog.animate.setChecked(True)
        self.dialog.advance_preview(.125)
        matrices = self.dialog.preview_matrices()
        for key, uid, mesh_id, axis in [('main_rotor', self.main, self.ids[0], 1),
                                       ('tail_rotor', self.tail, self.ids[2], 2)]:
            pivot = self.dialog.scene.world_matrix(uid)
            local = np.linalg.inv(pivot) @ matrices[mesh_id]
            original = np.linalg.inv(pivot) @ self.dialog.scene.world_matrix(mesh_id)
            np.testing.assert_allclose(local[axis], original[axis], atol=1e-8)
            self.assertFalse(np.allclose(local, original))
        config = self.dialog._values()
        self.assertGreater(config['main_rotor']['speed_rps'], 0)
        self.assertLess(config['tail_rotor']['speed_rps'], 0)

    def test_import_cancel_and_save_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory)/'new.obj'
            obj.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
            with patch('tank_workshop.helicopter_editor.QFileDialog.getOpenFileName', return_value=(str(obj), '')):
                self.dialog.import_model()
            self.assertEqual(len(self.dialog.scene.nodes), len(self.scene.nodes)+1)
            self.assertTrue(self.dialog.apply(), self.dialog.status.text())
            path = Path(directory)/'aircraft.wotproj'
            self.scene.save(path)
            loaded = Scene.load(path)
            self.assertEqual(loaded.settings['helicopter'], self.scene.settings['helicopter'])


if __name__ == '__main__':
    unittest.main()
