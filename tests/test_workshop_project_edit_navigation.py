"""Existing projects expose real repeated-edit actions, not creation steps."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from tank_workshop.app import Window
from tank_workshop.core import Scene
from tank_workshop.workbench import PROJECT_EDIT_STEPS


class ProjectEditNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = Window()
        self.window.refresh_client_inventory = lambda: None
        self.window.scene.add_empty('Hull').role = 'hull'

    def tearDown(self):
        self.window.force_close = True
        self.window.close()

    def test_loaded_project_has_repeatable_edit_navigation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'existing.wotproj'
            self.window.scene.save(path)
            with patch.object(self.window, 'start_category_project') as create:
                self.window.open_project(str(path))
                self.assertTrue(self.window.workbench_bar.editing)
                self.assertEqual([b.text() for b in self.window.workbench_bar._step_actions], list(PROJECT_EDIT_STEPS))
                self.assertEqual(self.window.project, path)
                create.assert_not_called()

    def test_sections_can_be_revisited_in_any_order(self):
        self.window.enter_workbench('tank_component', editing=True)
        with patch.object(self.window, 'edit_existing_project_section') as edit:
            for index in (1, 2, 0, 3, 1):
                self.window.select_workbench_step(index)
            self.assertEqual([call.args[0] for call in edit.call_args_list], [1, 2, 0, 3, 1])

    def test_armor_opens_editor_without_creation_intro(self):
        self.window.enter_workbench('tank_external', editing=True)
        with patch('tank_workshop.design_workflow.run_armor_stage') as armor:
            self.window.select_workbench_step(3)
            armor.assert_called_once_with(self.window, show_intro=False)

    def test_weapon_edit_apply_save_reopen_and_undo(self):
        from PySide6.QtWidgets import QDialog
        from tank_workshop.existing_project_editor import ExistingProjectEditor, run_existing_project_editor
        from tests.test_workshop_existing_project_editor import fixture
        scene = fixture()
        self.window.scene = scene
        self.window.refresh()
        original_name = scene.settings['vehicle']['name']

        def apply(dialog):
            dialog.elev_value.setValue(38.)
            dialog.finish()
            return QDialog.DialogCode.Accepted

        with patch.object(ExistingProjectEditor, 'exec', apply):
            self.assertTrue(run_existing_project_editor(self.window, 'weapons'))
        self.assertIs(self.window.scene, scene)
        self.assertEqual(scene.settings['vehicle']['name'], original_name)
        self.assertEqual(scene.settings['gun_pitch_limits']['max_pitch'], 38.)
        self.assertTrue(self.window.dirty)
        self.assertEqual(len(self.window.history), 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'edited.wotproj'
            scene.save(path)
            reopened = Scene.load(path)
            self.assertEqual(reopened.settings['gun_pitch_limits']['max_pitch'], 38.)
        self.window.undo()
        self.assertEqual(self.window.scene.settings['gun_pitch_limits']['max_pitch'], 25.)

    def test_vehicle_section_uses_current_project_fields(self):
        self.window.enter_workbench('tank_component', editing=True)
        self.window.select_workbench_step(5)
        self.assertEqual(self.window.tabs.currentIndex(), 5)


if __name__ == '__main__':
    unittest.main()
