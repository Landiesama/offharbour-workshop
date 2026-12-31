"""Two vehicle workbenches; tank acquisition routes share downstream editors."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
from tank_workshop.app import Window
from tank_workshop.core import Scene
from tank_workshop.vehicle_setup import default_vehicle_settings
from tank_workshop.workbench import (WORKBENCHES, PROJECT_EDIT_STEPS, WorkbenchCard,
                                     WorkbenchBar)


class UnifiedWorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.inventory = patch.object(Window, 'refresh_client_inventory')
        self.inventory.start()
        self.window = Window()

    def tearDown(self):
        self.window.force_close = True
        self.window.close(); self.window.deleteLater()
        self.app.processEvents()
        self.inventory.stop()

    def test_home_has_tank_aircraft_then_ship(self):
        cards = self.window._home_page.findChildren(WorkbenchCard)
        self.assertEqual([card.key for card in cards], ['tank', 'helicopter_external', 'ship_external'])
        self.assertEqual([spec['title'] for spec in WORKBENCHES.values()], ['坦克工坊','飞机工坊','船舶工坊'])

    def test_tank_card_opens_second_level_without_creating_scene(self):
        original = self.window.scene
        with patch.object(self.window, 'start_linear_workflow') as start:
            self.window._home_page.workbench_selected.emit('tank')
        self.assertIs(self.window._central_stack.currentWidget(), self.window._tank_source_page)
        self.assertIs(self.window.scene, original)
        self.assertEqual(set(self.window._tank_source_page.cards), {'combine', 'obj'})
        start.assert_not_called()

    def test_cancel_keeps_current_project_and_source_menu(self):
        self.window.scene.add_empty('preserved')
        original = self.window.scene
        self.window.show_tank_sources()
        with patch.object(self.window, 'start_linear_workflow', return_value=False) as start:
            self.assertFalse(self.window.start_tank_project('obj'))
        start.assert_called_once_with(source='obj', model_only=True)
        self.assertIs(self.window.scene, original)
        self.assertIs(self.window._central_stack.currentWidget(), self.window._tank_source_page)

    def test_unsaved_edit_decline_does_not_start_acquisition(self):
        self.window.dirty = True
        with patch('tank_workshop.app.QMessageBox.question', return_value=QMessageBox.StandardButton.No), \
                patch.object(self.window, 'start_linear_workflow') as start:
            self.assertFalse(self.window.start_tank_project('combine'))
        start.assert_not_called()

    def test_both_sources_create_real_scenes_then_use_same_editor(self):
        with tempfile.TemporaryDirectory() as directory:
            obj = Path(directory) / 'model.obj'
            obj.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n', encoding='utf-8')
            sources = SimpleNamespace(root=Path(directory), version='test')
            for source in ('obj', 'combine'):
                payload = dict(mode='new', source=source, turret_mode='single', model_only=True,
                    vehicle=default_vehicle_settings('Unified'),
                    prepared_base={'status':'prepared','host':'TEST_HOST','note':'test'})
                def acquire(**kwargs):
                    self.assertEqual(kwargs, dict(source=source, model_only=True))
                    with patch.object(self.window, 'wizard_sources', return_value=sources), \
                            patch('tank_workshop.component_library.import_part',
                                  side_effect=lambda scene, *_: scene.import_obj(obj)):
                        return self.window.apply_startup_payload(payload, obj_path=obj,
                            parts=[{'role':'hull'}] if source=='combine' else None)
                with patch.object(self.window, 'start_linear_workflow', side_effect=acquire), \
                        patch('tank_workshop.app.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes), \
                        patch('tank_workshop.existing_project_editor.run_existing_project_editor') as editor:
                    self.assertTrue(self.window.start_tank_project(source))
                    editor.assert_called_once_with(self.window, 'model')
                    editor.reset_mock()
                    self.window.select_workbench_step(1)
                    self.window.select_workbench_step(2)
                    self.assertEqual([call.args[1] for call in editor.call_args_list], ['weapons','mobility'])
                self.assertTrue(self.window.scene.meshes)
                self.assertEqual(self.window.workbench_category, 'tank')
                self.assertEqual(self.window.scene.settings['model_source'], source)
                self.assertEqual([button.text() for button in self.window.workbench_bar._step_actions], list(PROJECT_EDIT_STEPS))

    def test_old_tank_categories_load_into_same_workbench(self):
        with tempfile.TemporaryDirectory() as directory:
            for legacy, source in [('tank_component','combine'),('tank_external','obj')]:
                scene = Scene(); scene.add_empty('legacy hull').role='hull'
                scene.settings['workbench_category'] = legacy
                path = Path(directory) / (legacy+'.wotproj'); scene.save(path)
                self.window.open_project(str(path))
                self.assertEqual(self.window.workbench_category, 'tank')
                self.assertEqual(self.window.scene.settings['workbench_category'], 'tank')
                self.assertEqual(self.window.scene.settings['model_source'], source)
                self.assertEqual(self.window.project, path)

    def test_bar_aliases_have_identical_tank_steps(self):
        for category in ('tank','tank_component','tank_external'):
            bar = WorkbenchBar(category, editing=True)
            self.assertEqual([button.text() for button in bar._step_actions], list(PROJECT_EDIT_STEPS))
            self.assertEqual(bar.key, 'tank')
            bar.deleteLater()

    def test_aircraft_cancel_preserves_existing_tank(self):
        self.window.scene.add_empty('tank hull').role = 'hull'
        self.window.scene.settings['workbench_category'] = 'tank'
        original = self.window.scene
        self.window.enter_home()
        with patch.object(self.window, 'start_helicopter_external', return_value=False), \
                patch.object(self.window, 'enter_workbench') as enter:
            self.assertFalse(self.window.choose_aircraft_type('helicopter'))
        enter.assert_not_called()
        self.assertIs(self.window.scene, original)
        self.assertEqual(original.settings['workbench_category'], 'tank')

    def test_existing_aircraft_resumes_without_recreation(self):
        self.window.scene.add_empty('airframe')
        self.window.scene.settings['helicopter'] = {}
        with patch.object(self.window, 'start_helicopter_external') as create:
            self.window.choose_aircraft_type('helicopter')
        create.assert_not_called()
        self.assertEqual(self.window.workbench_category, 'helicopter_external')

    def test_fixed_wing_enabled_and_multiturret_still_reserved(self):
        original = self.window.scene
        self.window.choose_workbench('helicopter_external')
        self.assertIs(self.window._central_stack.currentWidget(), self.window._aircraft_type_page)
        self.assertEqual(set(self.window._aircraft_type_page.cards), {'helicopter', 'fixed_wing'})
        fixed = self.window._aircraft_type_page.cards['fixed_wing'].button
        self.assertTrue(fixed.isEnabled())
        self.assertTrue(self.window._aircraft_type_page.cards['helicopter'].button.isEnabled())
        with patch.object(self.window, 'start_fixed_wing_external', return_value=False) as create:
            fixed.click()
        create.assert_called_once_with()
        self.assertIs(self.window.scene, original)
        self.window.show_tank_sources()
        multi = self.window._tank_source_page.multiturret_button
        self.assertFalse(multi.isEnabled())
        self.assertIn('多炮塔', multi.text())
        multi.click()
        self.assertIs(self.window.scene, original)

    def test_declining_home_open_preserves_unsaved_scene_and_history(self):
        self.window.scene.add_empty('unsaved hull')
        self.window.dirty = True
        self.window.history.append(('retained undo',))
        original = self.window.scene
        with patch('tank_workshop.app.QFileDialog.getOpenFileName', return_value=('chosen.wotproj','')), \
                patch('tank_workshop.app.QMessageBox.question', return_value=QMessageBox.StandardButton.No), \
                patch.object(self.window, 'open_project') as open_project:
            self.assertFalse(self.window.open_project_from_home())
        open_project.assert_not_called()
        self.assertIs(self.window.scene, original)
        self.assertTrue(self.window.dirty)
        self.assertEqual(self.window.history, [('retained undo',)])

    def test_new_shortcut_also_opens_model_source_menu(self):
        with patch.object(self.window, 'start_linear_workflow') as start:
            self.assertTrue(self.window.new())
        self.assertIs(self.window._central_stack.currentWidget(), self.window._tank_source_page)
        start.assert_not_called()

if __name__ == '__main__':
    unittest.main()
