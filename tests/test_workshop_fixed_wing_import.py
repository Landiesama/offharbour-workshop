"""Fixed-wing first stage: actual grouped geometry, atomic import and project identity."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from tank_workshop.app import Window
from tank_workshop.core import Scene
from tank_workshop.fixed_wing import import_fixed_wing_model

class FixedWingImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.folder=Path(self.temp.name)
        self.obj=self.folder/'J-5.obj'
        self.obj.write_text('o Wing\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\no Body\nf 3 2 1\n')
        self.inventory=patch.object(Window,'refresh_client_inventory');self.inventory.start()
        self.window=Window()

    def tearDown(self):
        self.window.force_close=True;self.window.close();self.window.deleteLater()
        self.app.processEvents();self.inventory.stop();self.temp.cleanup()

    def test_grouped_import_is_model_only_and_keeps_source(self):
        before=self.obj.read_bytes()
        scene=import_fixed_wing_model(self.obj,'J-5')
        self.assertEqual(len(scene.meshes),2)
        self.assertEqual(scene.settings['workbench_category'],'fixed_wing_external')
        self.assertEqual(scene.settings['workflow']['step'],'model_import')
        self.assertNotIn('helicopter',scene.settings)
        self.assertNotIn('gun_performance',scene.settings)
        root=scene.settings['fixed_wing']['root_id']
        self.assertTrue(all(node.parent==root for node in scene.nodes.values() if node.mesh_id))
        self.assertEqual(before,self.obj.read_bytes())

    def test_directory_input_resolves_single_model(self):
        scene=import_fixed_wing_model(self.folder)
        self.assertEqual(Path(scene.settings['external_model_import']['path']),self.obj)

    def test_failed_or_canceled_import_keeps_existing_scene(self):
        self.window.scene.add_empty('Existing')
        original=self.window.scene
        bad=self.folder/'broken.obj';bad.write_text('o No faces\n')
        with self.assertRaises(ValueError):
            self.window.start_fixed_wing_external(bad,'Broken')
        self.assertIs(self.window.scene,original)
        with patch('tank_workshop.app.QFileDialog.getOpenFileName',return_value=('','')):
            self.assertFalse(self.window.choose_aircraft_type('fixed_wing'))
        self.assertIs(self.window.scene,original)

    def test_save_reopen_does_not_inherit_tank_identity_or_editor(self):
        self.assertTrue(self.window.start_fixed_wing_external(self.obj,'J-5'))
        self.assertEqual(self.window.workbench_category,'fixed_wing_external')
        self.assertEqual([b.text() for b in self.window.workbench_bar._step_actions],['机体模型','起落架收放','滚转原点与预览'])
        self.assertFalse(self.window.workbench_bar.export_button.isEnabled())
        self.assertTrue(self.window.dock_right.isHidden())
        with patch.object(self.window,'edit_existing_project_section') as tank,patch.object(self.window,'edit_helicopter_section') as rotor,patch.object(self.window,'open_fixed_wing_gear_test') as gear:
            self.window.select_workbench_step(0)
            self.window.next_workbench_step()
        tank.assert_not_called();rotor.assert_not_called();gear.assert_not_called()
        with patch('tank_workshop.app.QFileDialog.getSaveFileName',return_value=(str(self.folder/'J-5.wotproj'),'')):
            self.assertTrue(self.window.save())
        scene=Scene.load(self.folder/'J-5.wotproj')
        self.assertEqual(scene.settings['vehicle']['display_name'],'J-5')
        self.assertNotIn('client',scene.settings)
        self.window.open_project(str(self.folder/'J-5.wotproj'))
        self.assertEqual(self.window.workbench_category,'fixed_wing_external')
        self.assertFalse(self.window.workbench_bar.export_button.isEnabled())

    def test_fixed_wing_home_selection_resumes_existing_model(self):
        self.window.start_fixed_wing_external(self.obj,'J-5')
        original=self.window.scene
        self.window.enter_home()
        with patch.object(self.window,'start_fixed_wing_external') as create:
            self.window.choose_aircraft_type('fixed_wing')
        create.assert_not_called();self.assertIs(self.window.scene,original)

if __name__=='__main__':unittest.main()
