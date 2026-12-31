"""Real Qt shortcuts remain active while legacy menus are hidden."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QVBoxLayout
from tank_workshop.app import Window

class WorkbenchUndoShortcutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.inventory=patch.object(Window,'refresh_client_inventory');self.inventory.start()
        self.window=Window()
        self.uid=self.window.scene.add_empty('Part').uuid
        self.window.refresh()
        self.window.enter_workbench('tank',editing=True)
        self.window.show()
        self.focus(self.window.viewport)

    def tearDown(self):
        self.window.force_close=True;self.window.close();self.window.deleteLater()
        self.app.processEvents();self.inventory.stop()

    def focus(self,widget):
        self.app.setActiveWindow(widget.window())
        widget.setFocus();self.app.processEvents()

    def edit(self):
        self.window.snapshot()
        self.window.scene.nodes[self.uid].position=[2.,0.,0.]
        self.window.refresh()

    def key(self,widget,key,mods=Qt.KeyboardModifier.ControlModifier):
        self.focus(widget);QTest.keyClick(widget,key,mods);self.app.processEvents()

    def position(self):
        return self.window.scene.nodes[self.uid].position[0]

    def test_ctrl_z_and_ctrl_y_in_viewport_with_hidden_menus(self):
        self.edit();self.assertTrue(self.window.menuBar().isHidden())
        self.key(self.window.viewport,Qt.Key.Key_Z)
        self.assertEqual(self.position(),0.)
        self.key(self.window.viewport,Qt.Key.Key_Y)
        self.assertEqual(self.position(),2.)

    def test_tree_focus_and_shift_z_redo(self):
        self.edit()
        self.key(self.window.tree,Qt.Key.Key_Z)
        self.assertEqual(self.position(),0.)
        self.key(self.window.tree,Qt.Key.Key_Z,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(self.position(),2.)

    def test_shortcuts_work_in_each_vehicle_workbench(self):
        for category in ('tank','helicopter_external','fixed_wing_external','ship_external'):
            self.window.enter_workbench(category,editing=True)
            self.window.history=[];self.window.future=[]
            self.window.scene.nodes[self.uid].position=[0.,0.,0.]
            self.edit()
            self.key(self.window.viewport,Qt.Key.Key_Z)
            self.assertEqual(self.position(),0.,category)
            self.key(self.window.viewport,Qt.Key.Key_Y)
            self.assertEqual(self.position(),2.,category)

    def test_visible_undo_redo_buttons(self):
        self.edit()
        self.window.workbench_bar.undo_button.click()
        self.assertEqual(self.position(),0.)
        self.window.workbench_bar.redo_button.click()
        self.assertEqual(self.position(),2.)

    def test_text_editor_keeps_local_undo(self):
        self.edit()
        field=self.window.name
        field.setText('');self.focus(field);QTest.keyClicks(field,'draft')
        self.key(field,Qt.Key.Key_Z)
        self.assertEqual(field.text(),'')
        self.assertEqual(self.position(),2.)
        self.assertEqual(len(self.window.history),1)

    def test_modal_dialog_does_not_undo_parent_scene(self):
        self.edit()
        dialog=QDialog(self.window);dialog.setModal(True)
        field=QLineEdit(dialog);layout=QVBoxLayout(dialog);layout.addWidget(field)
        dialog.show();self.focus(field);QTest.keyClicks(field,'draft')
        self.key(field,Qt.Key.Key_Z)
        self.assertEqual(field.text(),'')
        self.assertEqual(self.position(),2.)
        self.assertEqual(len(self.window.history),1)
        dialog.reject();dialog.deleteLater()

    def test_undo_cancels_unconfirmed_transform_before_history(self):
        self.edit();self.window.pick(self.uid)
        with patch.object(self.window.viewport,'begin_transform',
                side_effect=lambda *_: setattr(self.window.viewport,'modal_transform',{'mode':'G'})):
            self.window.begin_keyboard_transform('G')
        self.window.update_keyboard_transform(dict(mode='G',translation=[3.,0.,0.],axis=0,text='3'))
        self.assertEqual(self.position(),5.)
        with patch.object(self.window.viewport,'update_modal'):
            self.key(self.window.viewport,Qt.Key.Key_Z)
        self.assertIsNone(self.window.viewport.modal_transform)
        self.assertIsNone(self.window.transform_session)
        self.assertEqual(self.position(),2.)
        self.assertEqual(len(self.window.history),1)
        self.key(self.window.viewport,Qt.Key.Key_Z)
        self.assertEqual(self.position(),0.)

    def test_ctrl_s_saves_to_disk_from_viewport_and_tree(self):
        import tempfile
        from pathlib import Path
        from tank_workshop.core import Scene
        with tempfile.TemporaryDirectory() as folder:
            self.window.project=Path(folder)/'shortcut-save.wotproj'
            for widget in (self.window.viewport,self.window.tree,self.window.name):
                self.edit()
                self.key(widget,Qt.Key.Key_S)
                self.assertTrue(self.window.project.is_file())
                self.assertEqual(Scene.load(self.window.project).nodes[self.uid].position[0],2.)
                self.assertFalse(self.window.dirty)

    def test_ctrl_shift_s_invokes_save_as(self):
        with patch.object(self.window,'save') as save:
            self.key(self.window.viewport,Qt.Key.Key_S,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
        save.assert_called_once_with(True)

    def test_undo_after_save_marks_project_dirty(self):
        self.edit();self.window.dirty=False
        self.key(self.window.viewport,Qt.Key.Key_Z)
        self.assertTrue(self.window.dirty)
        self.window.dirty=False
        self.key(self.window.viewport,Qt.Key.Key_Y)
        self.assertTrue(self.window.dirty)

if __name__=='__main__':unittest.main()
