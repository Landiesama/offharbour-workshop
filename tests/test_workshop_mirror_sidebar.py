"""Mirror operator preview cancellation, transactions, and editor persistence."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from copy import deepcopy
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from tank_workshop.app import Window
from tank_workshop.helicopter_editor import HelicopterEditor
from tests.test_workshop_helicopter_editor import fixture


class MirrorSidebarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.inventory = patch.object(Window, 'refresh_client_inventory')
        self.inventory.start()
        self.window = Window()
        self.scene, self.main, self.tail, self.nested, self.ids = fixture()
        self.window.scene = self.scene
        self.window.refresh()
        self.select(self.main)
        self.sidebar = self.window.mirror_sidebar

    def tearDown(self):
        self.sidebar.cancel()
        self.window.force_close = True
        self.window.close(); self.window.deleteLater()
        self.app.processEvents()
        self.inventory.stop()

    def select(self, uid):
        self.window.tree.clearSelection()
        for item in self.window.tree.findItems('', Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive, 0):
            if item.data(0, Qt.ItemDataRole.UserRole) == uid:
                item.setSelected(True)
        self.window.selection()

    def test_preview_cancel_and_one_snapshot_apply_undo(self):
        before = {uid:self.scene.world_matrix(uid).copy() for uid in self.scene.nodes}
        self.assertTrue(self.sidebar.open_for_selection())
        self.sidebar.pivot.setCurrentIndex(self.sidebar.pivot.findData('world'))
        self.sidebar.axes['Y'].setChecked(True)
        self.sidebar.axes['Z'].setChecked(True)
        self.assertTrue(self.window.viewport.preview_transforms)
        for uid in before:
            np.testing.assert_allclose(self.scene.world_matrix(uid), before[uid])
        self.sidebar.cancel()
        self.assertFalse(self.window.viewport.preview_transforms)
        self.assertEqual(self.window.history, [])
        self.sidebar.open_for_selection()
        self.assertTrue(self.sidebar.apply(), self.sidebar.error.text())
        self.assertEqual(len(self.window.history), 1)
        np.testing.assert_allclose(self.scene.world_matrix(self.main)[:3,3], -before[self.main][:3,3])
        self.window.undo()
        for uid in before:
            np.testing.assert_allclose(self.scene.world_matrix(uid), before[uid])

    def test_changed_or_switched_scene_is_rejected_without_snapshot(self):
        self.sidebar.open_for_selection()
        self.scene.nodes[self.main].position[0] += 1.
        self.assertFalse(self.sidebar.apply())
        self.assertEqual(self.window.history, [])
        self.assertIn('修改', self.sidebar.error.text())
        self.sidebar.open_for_selection()
        self.window.scene = deepcopy(self.scene)
        self.assertFalse(self.sidebar.apply())
        self.assertIn('切换', self.sidebar.error.text())

    def test_empty_axis_selection_disables_apply(self):
        self.sidebar.open_for_selection()
        for box in self.sidebar.axes.values():
            box.setChecked(False)
        self.assertFalse(self.sidebar.apply_button.isEnabled())
        self.assertFalse(self.sidebar.apply())
        self.assertFalse(self.window.viewport.preview_transforms)

    def test_helicopter_stages_mirror_until_outer_apply(self):
        dialog = HelicopterEditor(self.window, 'model')
        dialog.timer.stop()
        for item in dialog.tree.findItems('', Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive, 0):
            if item.data(0, Qt.ItemDataRole.UserRole) == self.main:
                item.setSelected(True)
        panel = dialog.mirror_sidebar
        self.assertTrue(panel.open_for_selection())
        self.assertFalse(dialog.apply())
        before = self.scene.world_matrix(self.ids[0]).copy()
        self.assertTrue(panel.apply(), panel.error.text())
        np.testing.assert_allclose(self.scene.world_matrix(self.ids[0]), before)
        self.assertFalse(np.allclose(dialog.scene.world_matrix(self.ids[0]), before))
        self.assertTrue(dialog.apply(), dialog.status.text())
        self.assertFalse(np.allclose(self.scene.world_matrix(self.ids[0]), before))
        self.window.undo()
        np.testing.assert_allclose(self.scene.world_matrix(self.ids[0]), before)
        dialog.deleteLater()

if __name__ == '__main__':
    unittest.main()
