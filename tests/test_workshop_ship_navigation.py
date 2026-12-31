"""Ship home, routing and save/reopen regressions in the real desktop shell."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
from tank_workshop.app import Window
from tank_workshop.core import Scene
from tank_workshop.workbench import WorkbenchCard,SHIP_EDIT_STEPS


class ShipNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.inventory=patch.object(Window,'refresh_client_inventory')
        self.inventory.start()
        self.w=Window()
        self.temp=tempfile.TemporaryDirectory()
        self.obj=Path(self.temp.name)/'Hull.obj'
        self.obj.write_text('o Hull\nv -1 0 -2\nv 1 0 -2\nv 0 1 2\nf 1 2 3\n',encoding='utf-8')

    def tearDown(self):
        self.w.force_close=True
        self.w.close();self.w.deleteLater();self.app.processEvents()
        self.temp.cleanup();self.inventory.stop()

    def start(self):
        self.assertTrue(self.w.start_ship_external(str(self.obj),'测试船'))

    def test_third_card_is_enabled_ship(self):
        cards=self.w._home_page.findChildren(WorkbenchCard)
        self.assertEqual([c.key for c in cards],['tank','helicopter_external','ship_external'])
        self.assertTrue(cards[2].button.isEnabled())

    def test_home_ship_click_acquires_and_enters_six_steps(self):
        with patch('tank_workshop.app.QFileDialog.getOpenFileName',return_value=(str(self.obj),'')),patch('tank_workshop.app.QInputDialog.getText',return_value=('测试船',True)):
            self.w._home_page.workbench_selected.emit('ship_external')
        self.assertEqual(self.w.workbench_category,'ship_external')
        self.assertIn('船舶工坊',self.w.windowTitle())
        self.assertEqual([b.text() for b in self.w.workbench_bar._step_actions],list(SHIP_EDIT_STEPS))
        self.assertIsNone(self.w.project)
        self.assertTrue(self.w.dirty)
        self.assertTrue(self.w.scene.meshes)

    def test_cancel_import_keeps_existing_scene_and_history(self):
        original=self.w.scene
        original.add_empty('Retained')
        self.w.history=[('retained',)]
        with patch('tank_workshop.app.QFileDialog.getOpenFileName',return_value=('','')):
            self.assertFalse(self.w.start_ship_external())
        self.assertIs(self.w.scene,original)
        self.assertEqual(self.w.history,[('retained',)])

    def test_unsaved_switch_can_be_cancelled(self):
        self.w.dirty=True
        with patch('tank_workshop.app.QMessageBox.question',return_value=QMessageBox.StandardButton.No),patch.object(self.w,'start_ship_external') as create:
            self.assertFalse(self.w.choose_workbench('ship_external'))
        create.assert_not_called()

    def test_saved_ship_routes_back_to_ship_and_preserves_identity(self):
        self.start()
        expected=dict(self.w.scene.settings['vehicle'])
        self.w.vehicle['display_name'].setText('stale tank field')
        path=Path(self.temp.name)/'ship.wotproj'
        self.w.project=path
        self.assertTrue(self.w.save())
        self.assertEqual(Scene.load(path).settings['vehicle'],expected)
        self.w.enter_home()
        self.w.open_project(str(path))
        self.assertEqual(self.w.workbench_category,'ship_external')
        self.assertEqual(self.w.scene.settings['vehicle'],expected)
        self.assertIn('船舶工坊',self.w.windowTitle())

    def test_ship_step_routes_and_no_automatic_native_lookup(self):
        self.start()
        with patch('tank_workshop.ship_editor.run_ship_editor',return_value=False) as edit:
            for step in (0,1,2,4):self.w.select_workbench_step(step)
        self.assertEqual([c.args[1] for c in edit.call_args_list],['model','water','weapons','modules'])
        with patch('tank_workshop.design_workflow.run_armor_stage',return_value=False) as armor:
            self.w.select_workbench_step(3)
        armor.assert_called_once_with(self.w,show_intro=False,load_native=False)
        with patch.object(self.w,'review_ship',return_value=False) as review:
            self.w.select_workbench_step(5)
            self.w.review_current_workbench()
        self.assertEqual(review.call_count,2)

    def test_ship_armor_stage_skips_client_load_and_preserves_scene(self):
        from copy import deepcopy
        from types import SimpleNamespace
        from unittest.mock import Mock
        from tank_workshop.design_workflow import run_armor_stage
        self.start()
        before=deepcopy(self.w.scene.settings)
        class Signal:
            def connect(self, callback):pass
        editor=SimpleNamespace(native_load_requested=Signal(),obj_import_requested=Signal(),exec=lambda:0)
        with patch('tank_workshop.design_workflow._load_native') as load,patch('tank_workshop.design_workflow._editor',return_value=editor),patch.object(self.w,'wizard_sources') as sources:
            self.assertFalse(run_armor_stage(self.w,show_intro=False,load_native=False))
        load.assert_not_called();sources.assert_not_called()
        self.assertEqual(self.w.scene.settings,before)

    def test_existing_ship_resumes_without_reimport(self):
        self.start();scene=self.w.scene
        self.w.enter_home()
        with patch.object(self.w,'start_ship_external') as create:
            self.assertTrue(self.w.choose_workbench('ship_external'))
        self.assertIs(self.w.scene,scene)
        create.assert_not_called()

    def test_generic_tap_button_routes_to_ship_design_export(self):
        self.start()
        with patch.object(self.w,'export_ship_design',return_value='ship.zip') as export:
            self.assertEqual(self.w.export_tap(),'ship.zip')
        export.assert_called_once_with()


if __name__=='__main__':unittest.main()
