import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QMessageBox


class ModManagerDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_uncheck_b_preview_and_apply(self):
        from tank_workshop.mod_manager_dialog import ModManagerDialog
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);package=root/'A+B+C.wotmod'
            rows=[{'path':str(package),'components':['A','B','C'],'manageable':True}]
            plan={'output':str(root/'A+C.wotmod'),'removed':['B'],'warnings':[]}
            with patch('tank_workshop.mod_manager_dialog.mod_manager.list_managed_packages',return_value=rows), \
                 patch('tank_workshop.mod_manager_dialog.mod_manager.prepare_removal',return_value=plan) as prepare, \
                 patch('tank_workshop.mod_manager_dialog.QMessageBox.question',return_value=QMessageBox.StandardButton.Yes), \
                 patch('tank_workshop.mod_manager_dialog.mod_manager.apply_removal',return_value={'package':str(root/'A+C.wotmod')}) as apply:
                dialog=ModManagerDialog(root)
                dialog.components.item(1).setCheckState(Qt.CheckState.Unchecked)
                self.assertFalse(dialog.apply_button.isEnabled())
                dialog.preview()
                self.assertEqual(prepare.call_args.args[1],['A','C'])
                self.assertTrue(dialog.apply_button.isEnabled())
                dialog.apply()
                apply.assert_called_once_with(plan,root.resolve())
                self.assertTrue(dialog.changed)
                dialog.done(0)

    def test_missing_source_disables_rebuild(self):
        from tank_workshop.mod_manager_dialog import ModManagerDialog
        with tempfile.TemporaryDirectory() as directory:
            rows=[{'path':str(Path(directory)/'A+B.wotmod'),'components':['A','B'],
                   'manageable':False,'reason':'缺少原始拆分来源'}]
            with patch('tank_workshop.mod_manager_dialog.mod_manager.list_managed_packages',return_value=rows):
                dialog=ModManagerDialog(directory)
                self.assertFalse(dialog.preview_button.isEnabled())
                self.assertIn('拆分来源',dialog.status.text())
                dialog.done(0)


if __name__=='__main__':unittest.main()
