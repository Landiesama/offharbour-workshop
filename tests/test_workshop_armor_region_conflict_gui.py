"""GUI resolution of conflicting native armor region values."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QDialog, QWidget

from tank_workshop.app import Window
from tank_workshop.armor_native_export import NativeRegionConflict


class Shim(QWidget):
    """A real QWidget so the dialog can take it as parent."""
    resolve_region_conflicts = Window.resolve_region_conflicts


class RegionConflictGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self):
        shim = Shim()
        self.addCleanup(shim.deleteLater)
        shim.scene = SimpleNamespace(settings={})
        shim.log = SimpleNamespace(lines=[], appendPlainText=lambda text: shim.log.lines.append(text))
        shim.snapshot = lambda: None
        shim.mark_dirty = lambda: None
        return shim

    def conflict(self):
        return NativeRegionConflict('hull', 'armor_1',
                                    {(100.0, 'armor'): 120, (250.0, 'armor'): 40})

    def test_cancel_changes_nothing(self):
        shim = self.make()
        with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Rejected):
            self.assertFalse(shim.resolve_region_conflicts([self.conflict()]))
        self.assertNotIn('armor_native_region_uniform', shim.scene.settings)

    def test_accept_forces_most_common_value_and_logs(self):
        shim = self.make()
        with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            self.assertTrue(shim.resolve_region_conflicts([self.conflict()]))
        self.assertEqual(shim.scene.settings['armor_native_region_uniform'], {'hull/armor_1': 100.0})
        self.assertTrue(any('统一为 100' in line for line in shim.log.lines))

    def test_existing_forced_values_are_merged_not_replaced(self):
        shim = self.make()
        shim.scene.settings['armor_native_region_uniform'] = {'turret/armor_3': 80}
        with patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            shim.resolve_region_conflicts([self.conflict()])
        self.assertEqual(shim.scene.settings['armor_native_region_uniform'],
                         {'turret/armor_3': 80, 'hull/armor_1': 100.0})

    def test_conflict_rows_expose_faces_and_values(self):
        conflict = self.conflict()
        rows = conflict.as_dicts()
        self.assertEqual([row['thickness'] for row in rows], [100.0, 250.0])
        self.assertEqual([row['faces'] for row in rows], [120, 40])
        self.assertTrue(all(row['armor_key'] == 'armor_1' for row in rows))


if __name__ == '__main__':
    unittest.main()
