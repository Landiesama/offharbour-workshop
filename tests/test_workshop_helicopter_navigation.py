"""Helicopter projects enter aircraft controls instead of tank mobility."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from tank_workshop.app import Window
from tank_workshop.workbench import HELICOPTER_EDIT_STEPS, WorkbenchBar


class HelicopterNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = Window()
        self.window.scene.add_empty('airframe').role = 'hull'

    def tearDown(self):
        self.window.force_close = True
        self.window.close()
        self.window.deleteLater()

    def test_new_and_existing_have_aircraft_sections(self):
        for editing in (False, True):
            bar = WorkbenchBar('helicopter_external', editing=editing)
            self.assertEqual(bar.step_count, len(HELICOPTER_EDIT_STEPS))
            self.assertEqual([b.text().split('  ', 1)[-1] for b in bar._step_actions], list(HELICOPTER_EDIT_STEPS))
            self.assertIn('直升机', bar.title_label.text())
            bar.deleteLater()

    def test_legacy_z10_overrides_stale_tank_category(self):
        self.window.scene.settings.update(z10me_ground={'flight': False}, workbench_category='tank_component')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'z10.wotproj'
            self.window.scene.save(path)
            self.window.open_project(str(path))
            self.assertEqual(self.window.workbench_category, 'helicopter_external')
            self.assertEqual([b.text() for b in self.window.workbench_bar._step_actions], list(HELICOPTER_EDIT_STEPS))

    def test_aircraft_navigation_skips_tank_secondary_editor(self):
        self.window.enter_workbench('helicopter_external', editing=True)
        with patch.object(self.window, 'edit_helicopter_section') as aircraft, patch.object(self.window, 'edit_existing_project_section') as tank:
            for index in (0, 1, 2, 3, 5):
                self.window.select_workbench_step(index)
            self.assertEqual([c.args[0] for c in aircraft.call_args_list], [0, 1, 2, 3, 5])
            tank.assert_not_called()

    def test_aircraft_dialog_dispatches_real_sections(self):
        with patch('tank_workshop.helicopter_editor.run_helicopter_editor') as editor:
            for index in range(4):
                self.window.edit_helicopter_section(index)
            self.assertEqual([c.args[1] for c in editor.call_args_list], ['model', 'rotors', 'flight', 'effects'])


if __name__ == '__main__':
    unittest.main()
