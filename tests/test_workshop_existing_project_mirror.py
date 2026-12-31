"""Tank secondary-editor mirror adapter integration, without a GL surface."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from copy import deepcopy
from unittest.mock import patch
import numpy as np
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication
from tank_workshop.existing_project_editor import ExistingProjectEditor
from tank_workshop.part_wizard import instance_item_id
from test_workshop_existing_project_editor import fixture


class ExistingProjectMirrorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, native=False):
        scene = fixture(native=native)
        editor = ExistingProjectEditor(None, None, 'model', scene=scene)
        self.addCleanup(editor.deleteLater)
        self.addCleanup(editor.reject)
        return editor, scene

    def open_mesh(self, editor, role='gun'):
        instance = editor._role_instance(role)
        iid = instance['instance_id']
        # Index zero aliases the whole-instance selection ID in this wizard.
        # Put the group first so this test explicitly selects a #index mesh.
        editor._instance_nodes[iid].sort(key=lambda node: bool(node.mesh_id))
        editor._update_viewport(reframe=False)
        index, node = next((i, n) for i, n in enumerate(editor._instance_nodes[iid]) if n.mesh_id)
        render_id = instance_item_id(iid, index)
        editor.preview_viewport.selected = {render_id}
        editor.preview_viewport.active = render_id
        self.assertTrue(editor.open_mirror_sidebar())
        sidebar = editor.mirror_sidebar
        sidebar.pivot.setCurrentIndex(sidebar.pivot.findData('world'))
        self.assertTrue(sidebar.update_preview(), sidebar.error.text())
        return sidebar, node.uuid, render_id

    def assert_worlds(self, scene, expected):
        for uid in expected.nodes:
            np.testing.assert_allclose(scene.world_matrix(uid), expected.world_matrix(uid), atol=1e-9)
            self.assertEqual(scene.nodes[uid].parent, expected.nodes[uid].parent)

    def test_synthetic_selection_stable_source_and_preview_mapping(self):
        editor, scene = self.make()
        before = deepcopy(scene)
        sidebar, uid, render_id = self.open_mesh(editor)
        source = editor._mirror_source
        self.assertEqual(sidebar._ids, [uid])
        self.assertEqual(editor._mirror_active(), uid)
        self.assertEqual(editor._mirror_id_map()[uid], [render_id])
        self.assertTrue(sidebar.update_preview())
        self.assertIs(editor._mirror_source, source)
        self.assertEqual(set(editor.preview_viewport.preview_transforms), {render_id})
        expected = np.diag([-1., 1., 1., 1.]) @ before.world_matrix(uid)
        np.testing.assert_allclose(sidebar._candidate.world_matrix(uid), expected, atol=1e-9)
        self.assert_worlds(editor.build_candidate(), before)
        sidebar.cancel()
        self.assertEqual(editor.preview_viewport.preview_transforms, {})
        self.assert_worlds(scene, before)

    def test_apply_survives_rebuild_commit_and_reopen(self):
        editor, scene = self.make()
        sidebar, uid, render_id = self.open_mesh(editor)
        expected = deepcopy(sidebar._candidate)
        self.assertTrue(sidebar.apply())
        self.assertTrue(editor._mirror_edited)
        self.assertEqual(editor.preview_viewport.preview_transforms, {})
        editor._rebuild_preview()
        self.assert_worlds(editor.build_candidate(), expected)
        item = next(i for i in editor.preview_viewport.items if i['id'] == render_id)
        np.testing.assert_allclose(item['matrix'], expected.world_matrix(uid), atol=1e-9)
        self.assertIs(editor.commit(), scene)
        self.assert_worlds(scene, expected)
        reopened = ExistingProjectEditor(None, None, 'model', scene=scene)
        self.addCleanup(reopened.deleteLater)
        self.addCleanup(reopened.reject)
        self.assert_worlds(reopened.build_candidate(), expected)

    def test_mirror_converts_native_export_and_undo_restores_reference(self):
        editor, scene = self.make(native=True)
        before = deepcopy(scene)
        sidebar, uid, _ = self.open_mesh(editor)
        self.assertTrue(sidebar.apply())
        candidate = editor.build_candidate()
        self.assertNotIn('native_parts', candidate.settings)
        self.assertEqual(candidate.settings['existing_editor_native_origin'], before.settings['native_parts'])
        self.assertEqual(candidate.settings['native_pitch_policy'], 'custom')
        self.assertTrue(candidate.settings['assembly_instances'])
        self.assertLess(np.linalg.det(candidate.world_matrix(uid)[:3, :3]), 0)
        self.assertTrue(editor.undo())
        self.assertFalse(editor._mirror_edited)
        self.assert_worlds(editor.build_candidate(), before)
        self.assertEqual(editor.build_candidate().settings['native_parts'], before.settings['native_parts'])
        sidebar, uid, _ = self.open_mesh(editor)
        self.assertTrue(sidebar.apply())
        editor.commit()
        self.assertNotIn('native_parts', scene.settings)
        self.assertEqual(scene.settings['existing_editor_native_origin'], before.settings['native_parts'])

    def test_instance_selection_and_context_menu_open_real_nodes(self):
        editor, _ = self.make()
        instance = editor._role_instance('gun')
        editor.select_instance(instance['instance_id'])
        expected = {n.uuid for n in editor._instance_nodes[instance['instance_id']]}
        self.assertEqual(set(editor._mirror_selection()), expected)
        with patch('tank_workshop.existing_project_editor.QMenu') as menu_type:
            editor._mirror_context_menu(QPoint(10, 20))
            menu_type.return_value.addAction.assert_called_once_with('镜像')
            menu_type.return_value.addAction.return_value.triggered.connect.assert_called_once_with(editor.open_mirror_sidebar)
        editor.preview_viewport.mirror_requested.emit()
        self.assertEqual(set(editor.mirror_sidebar._ids), expected)

    def test_stage_switch_and_dialog_cancel_clear_preview(self):
        editor, scene = self.make()
        before = deepcopy(scene)
        self.open_mesh(editor)
        editor.enter_stage('weapons')
        self.assertEqual(editor.preview_viewport.preview_transforms, {})
        self.assertTrue(editor.mirror_sidebar.isHidden())
        editor.enter_stage('model')
        self.open_mesh(editor)
        editor.reject()
        self.assertEqual(editor.preview_viewport.preview_transforms, {})
        self.assert_worlds(scene, before)

    def test_parent_reflection_updates_descendants_in_other_instances(self):
        editor, scene = self.make()
        root = next(n for n in scene.nodes.values() if n.parent is None)
        render_id = editor._mirror_id_map()[root.uuid][0]
        editor.preview_viewport.selected = {render_id}
        editor.preview_viewport.active = render_id
        self.assertTrue(editor.open_mirror_sidebar())
        sidebar = editor.mirror_sidebar
        sidebar.pivot.setCurrentIndex(sidebar.pivot.findData('world'))
        sidebar.axes['Z'].setChecked(True)
        self.assertTrue(sidebar.update_preview(), sidebar.error.text())
        expected = deepcopy(sidebar._candidate)
        self.assertEqual(len(editor.preview_viewport.preview_transforms), len(scene.nodes))
        self.assertTrue(sidebar.apply())
        self.assert_worlds(editor.build_candidate(), expected)
        editor.commit()
        self.assert_worlds(scene, expected)

    def test_instance_move_after_mirror_preserves_mirror_through_undo(self):
        editor, _ = self.make()
        sidebar, uid, _ = self.open_mesh(editor)
        self.assertTrue(sidebar.apply())
        mirrored = editor.build_candidate()
        instance = next(i for i in editor._instances if uid in editor._locals[i['instance_id']])
        editor._push_undo('Move after mirror')
        instance['position'][0] += 4.
        moved = editor.build_candidate()
        expected = mirrored.world_matrix(uid).copy()
        expected[0, 3] += 4.
        np.testing.assert_allclose(moved.world_matrix(uid), expected, atol=1e-9)
        self.assertTrue(editor.undo())
        self.assertTrue(editor._mirror_edited)
        self.assert_worlds(editor.build_candidate(), mirrored)
        self.assertTrue(editor.undo())
        self.assertFalse(editor._mirror_edited)
        self.assert_worlds(editor.build_candidate(), editor._baseline)

    def test_finish_applies_pending_mirror_before_acceptance(self):
        editor, _ = self.make()
        sidebar, _, _ = self.open_mesh(editor)
        expected = deepcopy(sidebar._candidate)
        self.assertTrue(editor.finish())
        self.assert_worlds(editor.build_candidate(), expected)


if __name__ == '__main__':
    unittest.main()
