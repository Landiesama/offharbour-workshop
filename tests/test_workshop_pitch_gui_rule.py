"""GUI writes pitch with WoT's down-positive convention (Gustav archive rule)."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QLabel

from tank_workshop.app import Window


class Shim:
    """Borrow the Window methods without building the whole Qt window."""
    pitch_values = Window.pitch_values
    set_pitch_values = Window.set_pitch_values
    update_pitch_write_label = Window.update_pitch_write_label


class PitchGuiRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def window(self):
        window = Shim()
        window.weapon = {'pitch_min': QDoubleSpinBox(), 'pitch_max': QDoubleSpinBox()}
        for box in window.weapon.values():
            box.setRange(0, 90)
        window.pitch_write_label = QLabel()
        return window

    def test_positive_magnitudes_become_mirrored_xml_values(self):
        window = self.window()
        window.set_pitch_values(-8.0, 51.1)
        self.assertEqual(window.weapon['pitch_min'].value(), 8.0)
        self.assertEqual(window.weapon['pitch_max'].value(), 51.1)
        self.assertEqual(window.pitch_values(), (-8.0, 51.1))
        window.update_pitch_write_label()
        text = window.pitch_write_label.text()
        self.assertIn('minPitch = -51.1', text)
        self.assertIn('maxPitch = 8', text)
        self.assertIn('仰角 51.1', text)

    def test_gustav_style_depression_label(self):
        window = self.window()
        window.set_pitch_values(-15.0, 45.0)
        window.update_pitch_write_label()
        text = window.pitch_write_label.text()
        self.assertIn('maxPitch = 15', text)
        self.assertIn('minPitch = -45', text)
        self.assertIn('俯角 15', text)

    def test_spin_boxes_hold_magnitudes_only(self):
        window = self.window()
        window.set_pitch_values(6.0, -3.0)
        self.assertEqual(window.weapon['pitch_min'].value(), 0.0)
        self.assertEqual(window.weapon['pitch_max'].value(), 0.0)
        self.assertEqual(window.pitch_values(), (0.0, 0.0))


if __name__ == '__main__':
    unittest.main()
