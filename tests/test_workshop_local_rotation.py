"""Real keyboard events rotate around captured world or local object axes."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from tank_workshop.app import Window
from tank_workshop.core import Scene, compose


class WorkbenchLocalRotationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        inventory = patch.object(Window, 'refresh_client_inventory')
        inventory.start()
        self.addCleanup(inventory.stop)
        self.window = Window()
        self.addCleanup(self.close_window)
        self.viewport = self.window.viewport
        self.payloads = []
        self.viewport.transform_updated.connect(self.capture_payload)
        begin = patch.object(self.viewport, 'begin_transform', side_effect=self.begin_transform)
        begin.start()
        self.addCleanup(begin.stop)
        self.window.scene = Scene()
        self.node = self.window.scene.add_empty('Rotated root')
        self.node.rotation = [0., 23.165, 0.]
        self.select(self.node.uuid)

    def close_window(self):
        self.window.force_close = True
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def capture_payload(self, payload):
        self.payloads.append({key: value.copy() if isinstance(value, np.ndarray) else value
                              for key, value in payload.items()})

    def select(self, *uids):
        self.window.refresh()
        for index, uid in enumerate(uids):
            self.window.pick(uid, extend=index > 0)
        self.viewport.active = uids[-1]

    def begin_transform(self, mode, pivot):
        axes = self.window.scene.world_matrix(self.viewport.active)[:3, :3].T.copy()
        axes /= np.linalg.norm(axes, axis=1)[:, None]
        self.viewport.modal_transform = {
            'mode': mode, 'axis': None, 'space': 'world', 'local_axes': axes,
            'start': np.array([20., 0.]), 'cursor': np.array([20., 0.]),
            'origin': np.zeros(2), 'basis': np.array([[32., 0.], [0., 32.], [20., 20.]]),
            'right': np.array([1., 0., 0.]), 'down': np.array([0., 1., 0.]),
            'view': np.array([0., 0., 1.]), 'text': '',
        }
        self.viewport.update_modal()

    def key(self, key, modifiers=Qt.KeyboardModifier.NoModifier):
        QTest.keyClick(self.viewport, key, modifiers)

    def text(self, value):
        QTest.keyClicks(self.viewport, value)

    @staticmethod
    def rz(degrees):
        angle = np.radians(degrees)
        c, s = np.cos(angle), np.sin(angle)
        return np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])

    def assert_matrix(self, actual, expected):
        np.testing.assert_allclose(actual, expected, atol=1e-7)

    def test_repeated_axis_toggles_and_new_axis_resets_world(self):
        self.assertTrue(self.viewport.allow_local_rotation)
        base = self.window.scene.world_matrix(self.node.uuid)
        self.key(Qt.Key.Key_R)
        self.key(Qt.Key.Key_Z)
        self.assertEqual(self.payloads[-1]['space'], 'world')
        self.assert_matrix(self.payloads[-1]['vector'], [0., 0., 1.])
        self.assertIn('世界', self.window.statusBar().currentMessage())
        self.key(Qt.Key.Key_Z)
        self.assertEqual(self.payloads[-1]['space'], 'local')
        self.assert_matrix(self.payloads[-1]['vector'], base[:3, 2])
        self.assertIn('本地', self.window.statusBar().currentMessage())
        self.key(Qt.Key.Key_Z)
        self.assertEqual(self.payloads[-1]['space'], 'world')
        self.assert_matrix(self.payloads[-1]['vector'], [0., 0., 1.])
        self.key(Qt.Key.Key_Z)
        self.key(Qt.Key.Key_X)
        self.assertEqual(self.payloads[-1]['space'], 'world')
        self.assert_matrix(self.payloads[-1]['vector'], [1., 0., 0.])
        self.key(Qt.Key.Key_Escape)
        self.key(Qt.Key.Key_G)
        self.key(Qt.Key.Key_Z)
        self.key(Qt.Key.Key_Z)
        self.assertEqual(self.viewport.modal_transform['space'], 'world')
        self.text('2')
        self.assert_matrix(self.payloads[-1]['translation'], [0., 0., 2.])
        self.key(Qt.Key.Key_Escape)

    def test_numeric_world_and_local_rotation_of_root_and_parented_node(self):
        for parented in (False, True):
            for local in (False, True):
                with self.subTest(parented=parented, local=local):
                    self.window.scene = Scene()
                    parent = self.window.scene.add_empty('Parent') if parented else None
                    if parent:
                        parent.rotation = [0., 23.165, 0.]
                    node = self.window.scene.add_empty('Part', parent.uuid if parent else None)
                    node.rotation = [13., 0., -7.] if parented else [0., 23.165, 0.]
                    self.select(node.uuid)
                    base = self.window.scene.world_matrix(node.uuid).copy()
                    self.key(Qt.Key.Key_R)
                    self.key(Qt.Key.Key_Z)
                    if local:
                        self.key(Qt.Key.Key_Z)
                    self.text('90')
                    self.key(Qt.Key.Key_Return)
                    expected = base.copy()
                    expected[:3, :3] = (base[:3, :3] @ self.rz(90) if local
                                       else self.rz(90) @ base[:3, :3])
                    self.assert_matrix(self.window.scene.world_matrix(node.uuid), expected)
                    self.assertIsNone(self.window.transform_session)
                    self.assertIsNone(self.viewport.modal_transform)

    def test_negative_numeric_backspace_and_cancel_restore_base(self):
        self.window.dirty = False
        base = self.window.scene.world_matrix(self.node.uuid).copy()
        self.key(Qt.Key.Key_R)
        self.key(Qt.Key.Key_Z)
        self.key(Qt.Key.Key_Z)
        self.text('-94')
        self.key(Qt.Key.Key_Backspace)
        self.text('0')
        self.assertEqual(self.payloads[-1]['degrees'], -90.)
        self.assert_matrix(self.window.scene.world_matrix(self.node.uuid)[:3, :3],
                           base[:3, :3] @ self.rz(-90))
        self.key(Qt.Key.Key_Escape)
        self.assert_matrix(self.window.scene.world_matrix(self.node.uuid), base)
        self.assertEqual(len(self.window.history), 0)
        self.assertFalse(self.window.dirty)
        self.assertIsNone(self.window.transform_session)

    def test_confirm_creates_one_history_entry_with_shortcut_undo_redo(self):
        base = self.window.scene.world_matrix(self.node.uuid).copy()
        self.key(Qt.Key.Key_R)
        self.key(Qt.Key.Key_Z)
        self.key(Qt.Key.Key_Z)
        self.text('90')
        self.assertEqual(len(self.window.history), 0)
        self.key(Qt.Key.Key_Return)
        result = self.window.scene.world_matrix(self.node.uuid).copy()
        self.assertEqual(len(self.window.history), 1)
        # Window-scoped shortcuts require a visible, active window.
        self.window.show()
        self.app.setActiveWindow(self.window)
        self.viewport.setFocus()
        self.app.processEvents()
        self.key(Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assert_matrix(self.window.scene.world_matrix(self.node.uuid), base)
        self.assertEqual(len(self.window.history), 0)
        self.assertEqual(len(self.window.future), 1)
        self.key(Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        self.assert_matrix(self.window.scene.world_matrix(self.node.uuid), result)
        self.assertEqual(len(self.window.history), 1)
        self.assertEqual(len(self.window.future), 0)

    def test_selected_parent_and_child_transform_once_preserving_child_local(self):
        child = self.window.scene.add_empty('Child', self.node.uuid)
        child.position = [2., 1., 3.]
        child.rotation = [11., 5., -8.]
        self.select(child.uuid, self.node.uuid)
        child_local = compose(child).copy()
        worlds = {uid: self.window.scene.world_matrix(uid).copy()
                  for uid in (self.node.uuid, child.uuid)}
        self.key(Qt.Key.Key_R)
        self.assertEqual(set(self.window.transform_session['worlds']), {self.node.uuid})
        pivot = self.window.transform_session['pivot'].copy()
        self.key(Qt.Key.Key_Z)
        self.key(Qt.Key.Key_Z)
        self.text('90')
        self.key(Qt.Key.Key_Return)
        rotation = worlds[self.node.uuid][:3, :3]
        delta = np.eye(4)
        delta[:3, :3] = rotation @ self.rz(90) @ rotation.T
        delta[:3, 3] = pivot - delta[:3, :3] @ pivot
        for uid, world in worlds.items():
            self.assert_matrix(self.window.scene.world_matrix(uid), delta @ world)
        self.assert_matrix(compose(self.window.scene.nodes[child.uuid]), child_local)
        self.assertEqual(len(self.window.history), 1)

    def test_scaled_axes_are_normalized_and_captured_before_preview(self):
        self.node.scale = [2., 3., 4.]
        self.select(self.node.uuid)
        base = self.window.scene.world_matrix(self.node.uuid).copy()
        axes = base[:3, :3].T / np.linalg.norm(base[:3, :3], axis=0)[:, None]
        self.key(Qt.Key.Key_R)
        captured = self.viewport.modal_transform['local_axes'].copy()
        self.assert_matrix(captured, axes)
        self.assert_matrix(np.linalg.norm(captured, axis=1), np.ones(3))
        self.key(Qt.Key.Key_Z)
        self.text('30')
        self.key(Qt.Key.Key_Z)
        self.assert_matrix(self.payloads[-1]['vector'], axes[2])
        self.assert_matrix(self.viewport.modal_transform['local_axes'], captured)
        unit_rotation = base[:3, :3] / np.array([2., 3., 4.])
        expected = unit_rotation @ self.rz(30) @ np.diag([2., 3., 4.])
        self.assert_matrix(self.window.scene.world_matrix(self.node.uuid)[:3, :3], expected)
        self.key(Qt.Key.Key_Return)


if __name__ == '__main__':
    unittest.main()
