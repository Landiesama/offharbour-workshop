"""No game, desktop, or H: access is needed: capture and window APIs are mocked."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image
from PySide6.QtWidgets import QApplication
from tank_workshop.game_render_view import (
    CaptureDescriptor, GameRenderDialog, WindowsClientCapture,
    capture_descriptor, expected_binary, matches_binary, validate_rect,
)


class CapturePolicyTests(unittest.TestCase):
    def test_windows_paths_are_case_and_separator_insensitive(self):
        root = 'H:/WOT_DEV'
        self.assertTrue(matches_binary(r'h:\wot_dev\WIN64\WorldOfTanks.EXE', root))
        self.assertTrue(matches_binary('H:/WOT_DEV/win64/../win64/WorldOfTanks.exe', root))
        self.assertFalse(matches_binary('C:/other/WorldOfTanks.exe', root))
        self.assertFalse(matches_binary('H:/WOT_DEV/win64/WorldOfTanks.exe.old', root))
        self.assertFalse(matches_binary('', root))
        self.assertEqual(expected_binary(root), r'h:\wot_dev\win64\worldoftanks.exe')
        self.assertEqual(expected_binary(''), r'win64\worldoftanks.exe')

    def test_rectangles_allow_negative_monitor_coordinates(self):
        self.assertEqual(validate_rect((-1900, -20, -20, 900)), (-1900, -20, -20, 900))
        for rect in (None, (), (0, 0, 0, 20), (0, 0, 20, 0), (2, 3, 1, 4),
                     (0, 0, float('nan'), 20), (False, 0, 20, 20)):
            self.assertIsNone(validate_rect(rect))

    def describe(self, **kwargs):
        values = dict(hwnd=123, rect=(10, 20, 310, 220),
                      image_path='H:/WOT_DEV/win64/WorldOfTanks.exe', client_root='H:/WOT_DEV')
        values.update(kwargs)
        return capture_descriptor(**values)

    def test_status_policy_and_unknown_scene(self):
        for kwargs, status in (({'hwnd': 0}, 'no_hwnd'),
                ({'image_path': 'C:/WorldOfTanks.exe'}, 'wrong_binary'),
                ({'minimized': True}, 'minimized'), ({'visible': False}, 'hidden'),
                ({'rect': (0, 0, 0, 0)}, 'invalid_rect'),
                ({}, 'possibly_occluded'), ({'foreground': True}, 'visible')):
            with self.subTest(status=status):
                desc = self.describe(**kwargs)
                self.assertEqual(desc.status, status)
                self.assertEqual(desc.scene, 'unknown')
                if status not in ('visible', 'possibly_occluded'):
                    self.assertIsNone(desc.rect)
        self.assertIn('遮挡', self.describe().message)

    def test_capture_only_valid_client_bbox(self):
        backend = WindowsClientCapture.__new__(WindowsClientCapture)
        with patch('tank_workshop.game_render_view.ImageGrab.grab') as grab:
            for desc in (CaptureDescriptor(), self.describe(minimized=True),
                         self.describe(rect=(0, 0, 0, 0))):
                self.assertIsNone(backend.capture(desc))
            grab.assert_not_called()
            desc = self.describe()
            backend.capture(desc)
            grab.assert_called_once_with(bbox=(10, 20, 310, 220), all_screens=True)

    def test_non_windows_import_and_description(self):
        with patch('tank_workshop.game_render_view.sys.platform', 'linux'):
            backend = WindowsClientCapture()
            self.assertEqual(backend.describe().status, 'unsupported')
            self.assertFalse(backend.foreground(123))


class GameRenderDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.backend_patch = patch('tank_workshop.game_render_view.WindowsClientCapture')
        self.backend = self.backend_patch.start().return_value
        self.addCleanup(self.backend_patch.stop)
        self.backend.describe.return_value = capture_descriptor(
            123, (10, 20, 50, 50), image_path='H:/WOT_DEV/win64/WorldOfTanks.exe',
            client_root='H:/WOT_DEV')
        self.backend.capture.return_value = Image.new('RGB', (40, 30), 'red')
        self.dialog = GameRenderDialog(mode='battle', client_root='H:/WOT_DEV')
        self.addCleanup(self.dialog.close)

    def test_mock_capture_and_expected_scene_only(self):
        self.dialog.refresh()
        self.assertEqual(self.dialog.last_frame.size, (40, 30))
        self.assertFalse(self.dialog.frame_label.pixmap().isNull())
        self.assertEqual(self.dialog.mode_combo.currentData(), 'battle')
        self.assertIn('unknown', self.dialog.scene_label.text())
        self.dialog.mode_combo.setCurrentIndex(0)
        self.assertIn('unknown', self.dialog.scene_label.text())
        self.assertEqual(self.dialog.timer.interval(), 200)

    def test_pause_hide_accept_reject_stop_timer(self):
        self.dialog.show()
        self.assertTrue(self.dialog.timer.isActive())
        self.dialog.pause_box.setChecked(True)
        self.assertFalse(self.dialog.timer.isActive())
        self.dialog.refresh()
        self.backend.capture.assert_not_called()
        self.dialog.pause_box.setChecked(False)
        self.assertTrue(self.dialog.timer.isActive())
        self.dialog.hide()
        self.assertFalse(self.dialog.timer.isActive())
        for action in (self.dialog.accept, self.dialog.reject):
            self.dialog.show()
            action()
            self.assertFalse(self.dialog.timer.isActive())

    def test_minimized_clears_stale_capture(self):
        self.dialog.refresh()
        self.backend.describe.return_value = capture_descriptor(
            123, minimized=True, image_path='H:/WOT_DEV/win64/WorldOfTanks.exe',
            client_root='H:/WOT_DEV')
        self.backend.capture.return_value = None
        self.dialog.refresh()
        self.assertIsNone(self.dialog.last_frame)
        self.assertIn('最小化', self.dialog.status_label.text())

    def test_png_is_saved_only_by_user_action(self):
        self.dialog.refresh()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'capture.png'
            with patch('tank_workshop.game_render_view.QFileDialog.getSaveFileName',
                       return_value=(str(path), 'PNG (*.png)')):
                self.assertFalse(path.exists())
                self.dialog.save_png()
            with Image.open(path) as image:
                self.assertEqual(image.size, (40, 30))
                self.assertEqual(image.format, 'PNG')

    def test_capture_error_is_reported(self):
        self.backend.capture.side_effect = OSError('mock capture failure')
        self.dialog.refresh()
        self.assertIsNone(self.dialog.last_frame)
        self.assertIn('mock capture failure', self.dialog.status_label.text())


if __name__ == '__main__':
    unittest.main()
