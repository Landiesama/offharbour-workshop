"""Deterministic offscreen inventory tests; no client or deployment."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import QApplication, QDialog
from tank_workshop.id_inventory_dialog import IDInventoryDialog, scan_package_paths, show_id_inventory

MODULE = 'tank_workshop.id_inventory_dialog'


def report():
    return dict(records=[
        dict(nation='ussr', kind='guns', id=40, name='GunA', origin='base.pkg', source_type='base', effective=False),
        dict(nation='ussr', kind='guns', id=41, name='GunA', origin='new.wotmod', source_type='mod', effective=True),
        dict(nation='usa', kind='vehicle', id=12, name='TankB', origin='loose/path', source_type='loose', effective=True),
        dict(nation='ussr', kind='guns', id=41, name='GunB', origin='extension/path', source_type='extension', effective=True),
    ], occupied={'ussr': {'guns': [40, 41]}}, conflicts=[
        dict(type='shadowed_name_id', severity='warning', nation='ussr', kind='guns', name='GunA', ids=[40, 41], records=[{'origin': 'base.pkg'}]),
        dict(type='id_collision', severity='error', nation='ussr', kind='guns', names=['GunA', 'GunB'], id=41, records=[{'origin': 'new.wotmod'}]),
    ], errors=[], counts={'records': 4})


class IDInventoryDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.sources = SimpleNamespace(mods=[])
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.close()
            dialog.deleteLater()
        self.app.processEvents()
        self.assertIsNone(QApplication.overrideCursor())

    def dialog(self, **kwargs):
        dialog = IDInventoryDialog(None, self.sources, **kwargs)
        self.dialogs.append(dialog)
        return dialog

    def test_injected_report_filters_all_fields_and_preserves_shadow_json(self):
        with patch(MODULE + '.scan_installed_ids') as scanner:
            dialog = self.dialog(report=report())
        scanner.assert_not_called()
        self.assertTrue(dialog.isModal())
        self.assertEqual(dialog.records_tree.topLevelItemCount(), 4)
        self.assertEqual(dialog.conflicts_tree.topLevelItemCount(), 2)
        for query in ('ussr guns 40 GunA base.pkg', 'usa vehicle 12 tankb loose'):
            dialog.filter_edit.setText(query)
            visible = [dialog.records_tree.topLevelItem(i) for i in range(4)
                       if not dialog.records_tree.topLevelItem(i).isHidden()]
            self.assertEqual(len(visible), 1)
        payload = json.loads(dialog.json_text())
        self.assertEqual(len(payload['records']), 4)
        self.assertEqual(payload['occupied']['ussr']['guns'], [40, 41])
        self.assertIn('扫描原包: 1', dialog.counts_label.text())
        self.assertIn('wotmod: 1', dialog.counts_label.text())
        self.assertIn('松散: 1', dialog.counts_label.text())
        self.assertIn('extension: 1', dialog.counts_label.text())
        self.assertIn('IDs 记录数: 4', dialog.counts_label.text())
        self.assertIn('40; 41', '\n'.join(dialog.conflicts_tree.topLevelItem(i).text(4) for i in range(2)))

    def test_scan_rescan_nation_current_thread_wait_cursor_and_error_cleanup(self):
        def scan(sources, nations):
            self.assertIs(sources, self.sources)
            self.assertEqual(nations, ['ussr'])
            self.assertEqual(QThread.currentThread(), self.app.thread())
            self.assertEqual(QApplication.overrideCursor().shape(), Qt.CursorShape.WaitCursor)
            return report()
        with patch(MODULE + '.scan_installed_ids', side_effect=scan) as scanner:
            dialog = self.dialog(nation='ussr')
            dialog.rescan_button.click()
            self.assertEqual(scanner.call_count, 2)
        with patch(MODULE + '.scan_installed_ids', side_effect=ValueError('fixture broken')):
            dialog.rescan()
        self.assertTrue(dialog.rescan_button.isEnabled())
        self.assertEqual(dialog.errors_tree.topLevelItemCount(), 1)
        self.assertIn('fixture broken', dialog.errors_tree.topLevelItem(0).text(1))
        with patch(MODULE + '.scan_installed_ids', return_value=report()) as scanner:
            self.dialog()
        scanner.assert_called_once_with(self.sources, None)

    def test_copy_save_cancel_and_save_error(self):
        dialog = self.dialog(report=SimpleNamespace(**report()))
        dialog.copy_button.click()
        self.assertEqual(json.loads(self.app.clipboard().text()), json.loads(dialog.json_text()))
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / '清单.json'
            with patch(MODULE + '.QFileDialog.getSaveFileName', return_value=(str(target), 'JSON (*.json)')):
                dialog.save_button.click()
            self.assertEqual(json.loads(target.read_text(encoding='utf-8')), json.loads(dialog.json_text()))
            with patch(MODULE + '.QFileDialog.getSaveFileName', return_value=('', '')):
                dialog.save_json()
            with patch(MODULE + '.QFileDialog.getSaveFileName', return_value=(str(Path(directory) / 'missing' / 'report.json'), '')):
                dialog.save_json()
            self.assertIn('保存失败', dialog.status_label.text())

    def test_package_paths_separate_from_id_conflicts_and_bad_archives(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ('newIS7.wotmod', 'TAP1.7.wotmod', 'broken.wotmod')]
            member = 'res/scripts/item_defs/vehicles/ussr/components/guns.xml'
            for index, path in enumerate(paths[:2]):
                with zipfile.ZipFile(path, 'w') as archive:
                    archive.writestr(member if index == 0 else member.upper(), 'not parsed')
                    archive.writestr('meta.xml', 'metadata')
                    archive.writestr('res/directory/', '')
                    archive.writestr('readme.txt', '')
            paths[2].write_text('bad zip', encoding='utf-8')
            self.sources.mods = paths + [paths[0]]
            result = scan_package_paths(self.sources)
            self.assertEqual(result['counts'], {'packages': 2, 'members': 1, 'conflicts': 1})
            self.assertEqual(len(result['errors']), 1)
            self.assertEqual(result['conflicts'][0]['origins'], [str(p) for p in paths[:2]])
            data = report()
            data['conflicts'] = []
            dialog = self.dialog(report=data)
            self.assertEqual(dialog.conflicts_tree.topLevelItemCount(), 0)
            self.assertEqual(dialog.paths_tree.topLevelItemCount(), 1)
            self.assertEqual(len(json.loads(dialog.json_text())['package_paths']['errors']), 1)

    def test_public_show_returns_exec_result(self):
        with patch(MODULE + '.IDInventoryDialog') as dialog_class:
            dialog_class.return_value.exec.return_value = QDialog.DialogCode.Accepted
            self.assertEqual(show_id_inventory(None, self.sources, 'ussr'), QDialog.DialogCode.Accepted)
        dialog_class.assert_called_once_with(None, self.sources, 'ussr')


if __name__ == '__main__':
    unittest.main()
