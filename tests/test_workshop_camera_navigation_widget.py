"""Clickable and draggable orientation widget behavior."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from PySide6.QtCore import Qt, QEvent, QPointF
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from tank_workshop.viewport import Viewport


class AxisNavigatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.view = Viewport()
        self.addCleanup(self.view.close)
        self.nav = self.view.axis_navigator

    def event(self, kind, position, button=Qt.MouseButton.LeftButton):
        return QMouseEvent(kind, position, position, button, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)

    def test_six_axis_handles_and_click_top(self):
        self.assertEqual({h[3] for h in self.nav.handles()}, {'right','left','top','bottom','front','back'})
        top = next(h[1] for h in self.nav.handles() if h[3] == 'top')
        self.nav.mousePressEvent(self.event(QEvent.Type.MouseButtonPress, top))
        self.nav.mouseReleaseEvent(self.event(QEvent.Type.MouseButtonRelease, top))
        self.assertEqual(self.view.pitch, 90.)
        self.assertTrue(self.view.ortho)

    def test_drag_orbits_without_snapping_or_moving_camera_center(self):
        before = (self.view.yaw, self.view.pitch)
        center = self.view.center.copy()
        self.nav.mousePressEvent(self.event(QEvent.Type.MouseButtonPress, QPointF(44,44)))
        self.nav.mouseMoveEvent(self.event(QEvent.Type.MouseMove, QPointF(64,54)))
        self.nav.mouseReleaseEvent(self.event(QEvent.Type.MouseButtonRelease, QPointF(64,54)))
        self.assertEqual((self.view.yaw,self.view.pitch), ((before[0]-12)%360, before[1]+6))
        self.assertTrue((self.view.center == center).all())

if __name__ == '__main__':
    unittest.main()
