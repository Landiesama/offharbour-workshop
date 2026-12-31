"""Y-up Blender navigation, exact pole cameras, and nonmutating preview matrices."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from contextlib import ExitStack
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from tank_workshop.viewport import Viewport


class ViewportNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.view = Viewport()
        self.view.resize(800, 600)
        self.addCleanup(self.view.close)

    def key(self, number, modifiers=Qt.KeyboardModifier.NoModifier):
        event = QKeyEvent(QEvent.Type.KeyPress, getattr(Qt.Key, 'Key_' + str(number)), modifiers, str(number))
        self.view.keyPressEvent(event)

    def test_axis_keys_both_keyboard_rows_and_reverse(self):
        axes = [(1, 'front', (0, 0, 1)), (3, 'right', (1, 0, 0)), (7, 'top', (0, 1, 0))]
        for keypad in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier):
            for number, name, axis in axes:
                for reverse in (False, True):
                    with self.subTest(number=number, keypad=keypad, reverse=reverse):
                        self.key(number, keypad | (Qt.KeyboardModifier.ControlModifier if reverse else Qt.KeyboardModifier.NoModifier))
                        eye, forward, right, up = self.view.camera_basis()
                        np.testing.assert_allclose((eye-self.view.center)/self.view.distance, np.array(axis)*(-1 if reverse else 1), atol=1e-14)
                        np.testing.assert_allclose(np.array([forward, right, up]) @ np.array([forward, right, up]).T, np.eye(3), atol=1e-14)
                        self.assertTrue(self.view.ortho)

    def test_exact_top_bottom_gl_lookat_has_nonparallel_up(self):
        for name, pitch, expected_up in [('top', 90, (0, 0, -1)), ('bottom', -90, (0, 0, 1))]:
            self.view.set_axis_view(name)
            self.assertEqual(self.view.pitch, pitch)
            with ExitStack() as stack:
                for function in ('glViewport', 'glMatrixMode', 'glLoadIdentity', 'glOrtho'):
                    stack.enter_context(patch('tank_workshop.viewport.'+function))
                look = stack.enter_context(patch('tank_workshop.viewport.gluLookAt'))
                self.view._camera()
            args = look.call_args.args
            np.testing.assert_allclose(args[-3:], expected_up, atol=1e-14)
            self.assertGreater(np.linalg.norm(np.cross(np.array(args[3:6])-args[:3], args[6:9])), .9)

    def test_project_ray_roundtrip_all_axes_and_projection_modes(self):
        for name in ('front', 'back', 'right', 'left', 'top', 'bottom'):
            self.view.set_axis_view(name)
            for ortho in (False, True):
                self.view.ortho = ortho
                _, _, right, up = self.view.camera_basis()
                point = self.view.center + right * .8 + up * .4
                screen = self.view._project(point)
                origin, direction = self.view._ray(*screen[:2])
                np.testing.assert_allclose(np.cross(point-origin, direction), 0, atol=1e-10)
                self.assertTrue(0 < screen[2] < 1)

    def test_orbit_15_degrees_and_projection_toggle(self):
        self.view.set_axis_view('front')
        for key, expected in [(6, (15, 0)), (8, (15, 15)), (4, (0, 15)), (2, (0, 0))]:
            self.key(key)
            self.assertEqual((self.view.yaw, self.view.pitch), expected)
        self.key(5)
        self.assertFalse(self.view.ortho)
        self.key(5, Qt.KeyboardModifier.KeypadModifier)
        self.assertTrue(self.view.ortho)

    def test_modal_numeric_transform_never_changes_camera(self):
        for mode in ('G', 'R', 'S'):
            self.view.modal_transform = {'mode': mode, 'text': '', 'axis': None}
            camera = (self.view.yaw, self.view.pitch, self.view.ortho)
            with patch.object(self.view, 'update_modal'):
                for key in (1, 2, 3, 4, 5, 6, 7, 8):
                    self.key(key, Qt.KeyboardModifier.KeypadModifier)
            self.assertEqual(self.view.modal_transform['text'], '12345678')
            self.assertEqual((self.view.yaw, self.view.pitch, self.view.ortho), camera)
        self.view.modal_transform = None

    def test_overlay_buttons_and_compact_geometry(self):
        self.view._layout_navigation()
        for name, button in self.view.navigation_buttons.items():
            self.assertLessEqual(button.geometry().bottom(), 130)
            self.assertGreaterEqual(button.geometry().left(), self.view.width()-160)
            button.click()
            if name != 'projection':
                self.assertTrue(self.view.ortho)
        self.assertFalse(self.view.ortho)

    def test_pole_picking_and_gizmo_use_shared_projection(self):
        selected = []
        self.view.picked.connect(selected.append)
        for name in ('top', 'bottom', 'front', 'back', 'right', 'left'):
            self.view.set_axis_view(name)
            _, _, right, up = self.view.camera_basis()
            positions = np.array([-right-up, right-up, up])
            self.view.set_items([{'id': 'triangle', 'matrix': np.eye(4), 'positions': positions, 'indices': np.array([[0, 1, 2]])}])
            self.view.pick_at(self.view.width()/2, self.view.height()/2)
            self.assertEqual(selected[-1], 'triangle')
            self.view.selected = {'triangle'}
            data = self.view.gizmo_data()
            _, origin, axes, size = data
            visible_axis = next(axis for axis in axes if np.linalg.norm(self.view._project(origin+axis*size)[:2]-self.view._project(origin)[:2]) > 20)
            point = self.view._project(origin+visible_axis*size*.7)
            self.assertEqual(self.view.hit_gizmo(*point[:2])[0], 'triangle')
            self.view.set_preview_transforms({'triangle': np.diag([-1., 1., 1., 1.])})
            self.view.pick_at(self.view.width()/2, self.view.height()/2)
            self.assertEqual(selected[-1], 'triangle')
            self.view.set_preview_transforms({})

    def test_preview_matrices_nonmutating_nonaccumulating_and_clear(self):
        matrix = np.eye(4)
        matrix[0, 3] = 2
        item = {'id': 'object', 'matrix': matrix}
        delta = np.diag([-1., 1., 1., 1.])
        self.view.set_items([item])
        self.view.set_preview_transforms({'object': delta})
        np.testing.assert_allclose(self.view.items[0]['matrix'], delta @ matrix)
        np.testing.assert_allclose(item['matrix'], matrix)
        self.view.set_preview_transforms({'object': delta})
        np.testing.assert_allclose(self.view.items[0]['matrix'], delta @ matrix)
        self.view.set_items([item])
        np.testing.assert_allclose(self.view.items[0]['matrix'], delta @ matrix)
        delta[0, 0] = 99
        self.assertEqual(self.view.preview_transforms['object'][0, 0], -1)
        self.view.set_preview_transforms({})
        self.assertIs(self.view.items[0], item)


if __name__ == '__main__':
    unittest.main()
