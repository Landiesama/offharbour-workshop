"""Settings unit tests; GUI assertions run in a private QApplication process."""
import os
from pathlib import Path
import re
import subprocess
import sys
import textwrap
import unittest
from datetime import datetime

from tank_workshop.vehicle_setup import (
    CLASSES, CLASS_OPTIONS, INTERNAL_NAME_PATTERN, NATIONS, NATION_OPTIONS,
    default_vehicle_settings, filename_stem_from_display, resource_name_from_display,
    validate_vehicle_settings,
)


class VehicleSettingsTests(unittest.TestCase):
    def test_defaults_have_all_app_fields_and_ascii_resource_name(self):
        values = default_vehicle_settings('EBR155', now=datetime(2026, 11, 13, 12, 30, 45))
        self.assertEqual(set(values), {'name', 'display_name', 'nation', 'class', 'level', 'price', 'health'})
        self.assertTrue(all(isinstance(value, str) for value in values.values()))
        self.assertEqual(values['name'], 'EBR155')
        self.assertEqual(values['display_name'], values['name'])
        self.assertRegex(values['name'], '^' + INTERNAL_NAME_PATTERN + '$')
        self.assertEqual(validate_vehicle_settings(values), [])
        values['nation'] = 'changed'
        self.assertEqual(default_vehicle_settings()['nation'], 'ussr')

    def test_resource_name_matches_tank_name_and_is_stable(self):
        self.assertEqual(resource_name_from_display('EBR155'), 'EBR155')
        self.assertEqual(resource_name_from_display('EBR 155'), 'EBR155')
        self.assertEqual(resource_name_from_display('155 EBR'), 'Tank_155EBR')
        self.assertEqual(resource_name_from_display('中国坦克'), resource_name_from_display('中国坦克'))
        self.assertRegex(resource_name_from_display('中国坦克'), '^Tank_[0-9a-f]{8}$')

    def test_project_and_export_filename_stem_matches_display_name(self):
        self.assertEqual(filename_stem_from_display('EBR155'), 'EBR155')
        self.assertEqual(filename_stem_from_display('EBR/155'), 'EBR_155')
        self.assertEqual(filename_stem_from_display('CON'), 'CON_')
        with self.assertRaises(ValueError):
            filename_stem_from_display(' . ')

    def test_all_nations(self):
        self.assertEqual(NATIONS, ('ussr', 'germany', 'usa', 'china', 'france', 'uk', 'japan', 'czech', 'sweden', 'poland', 'italy'))
        self.assertEqual(len(NATION_OPTIONS), 11)
        for nation in NATIONS:
            with self.subTest(nation=nation):
                values = default_vehicle_settings()
                values['nation'] = nation
                self.assertEqual(validate_vehicle_settings(values), [])

    def test_all_classes(self):
        self.assertEqual(CLASSES, ('lightTank', 'mediumTank', 'heavyTank', 'AT-SPG', 'SPG'))
        self.assertEqual(len(CLASS_OPTIONS), 5)
        for code in CLASSES:
            with self.subTest(code=code):
                values = default_vehicle_settings()
                values['class'] = code
                self.assertEqual(validate_vehicle_settings(values), [])

    def test_level_boundaries(self):
        for level in (1, '1', 11, '11'):
            with self.subTest(level=level):
                values = default_vehicle_settings()
                values['level'] = level
                self.assertEqual(validate_vehicle_settings(values), [])

    def test_invalid_levels(self):
        for level in (0, '0', 12, '12', -1, 1.5, '1.0', '', 'abc', True, '１１'):
            with self.subTest(level=level):
                values = default_vehicle_settings()
                values['level'] = level
                self.assertTrue(any('等级' in error for error in validate_vehicle_settings(values)))

    def test_enums_reject_labels_unknown_and_wrong_case(self):
        for field, invalid_values in [('nation', ('英国', 'UK', '', None, 'unknown')), ('class', ('轻型坦克', 'lighttank', '', None, 'unknown'))]:
            for invalid in invalid_values:
                with self.subTest(field=field, invalid=invalid):
                    values = default_vehicle_settings()
                    values[field] = invalid
                    self.assertTrue(validate_vehicle_settings(values))

    def test_display_name_allows_chinese(self):
        values = default_vehicle_settings('红星试验坦克 11号')
        self.assertEqual(validate_vehicle_settings(values), [])
        self.assertEqual(values['display_name'], '红星试验坦克 11号')

    def test_empty_display_names(self):
        for name in ('', ' ', '\t\n'):
            with self.subTest(name=name):
                values = default_vehicle_settings(name)
                self.assertTrue(any('坦克名称' in error for error in validate_vehicle_settings(values)))

    def test_valid_resource_names(self):
        for name in ('A', 'Tank_01', 'A' * 64):
            with self.subTest(name=name):
                values = default_vehicle_settings()
                values['name'] = name
                self.assertEqual(validate_vehicle_settings(values), [])

    def test_invalid_resource_names(self):
        for name in ('', '中文', '1Tank', '_Tank', 'Tank-Test', 'Tank Test', '../Tank', 'Tank\n', 'A' * 65, 'Ｔank'):
            with self.subTest(name=name):
                values = default_vehicle_settings()
                values['name'] = name
                self.assertTrue(any('内部资源名' in error for error in validate_vehicle_settings(values)))

    def test_price_and_health(self):
        for field, invalid in (('price', '-1'), ('price', 'abc'), ('health', '0'), ('health', 'NaN')):
            with self.subTest(field=field, invalid=invalid):
                values = default_vehicle_settings()
                values[field] = invalid
                self.assertTrue(validate_vehicle_settings(values))
        values = default_vehicle_settings()
        values['price'] = '0'
        self.assertEqual(validate_vehicle_settings(values), [])

    def test_validation_is_pure(self):
        values = default_vehicle_settings()
        before = values.copy()
        validate_vehicle_settings(values)
        self.assertEqual(values, before)
        self.assertTrue(validate_vehicle_settings({}))


class VehicleDialogTests(unittest.TestCase):
    def test_widgets_and_dialog_in_isolated_qapplication(self):
        # A separate process neither creates nor destroys the suite's global QApp.
        code = textwrap.dedent('''
            from PySide6.QtCore import Qt
            from PySide6.QtTest import QTest
            from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QSpinBox
            from tank_workshop.vehicle_setup import *
            app = QApplication.instance() or QApplication([])
            fields = make_vehicle_fields()
            assert isinstance(fields['nation'], QComboBox)
            assert isinstance(fields['class'], QComboBox)
            assert isinstance(fields['level'], QSpinBox)
            for key, options in [('nation', NATION_OPTIONS), ('class', CLASS_OPTIONS)]:
                combo = fields[key]
                assert combo.count() == len(options)
                assert not combo.isEditable()
                for index, (value, label) in enumerate(options):
                    combo.setCurrentIndex(index)
                    assert combo.currentText() == label
                    assert combo.text() == value
                    combo.setText(value)
                    assert combo.text() == value
                try:
                    combo.setText('unknown')
                except ValueError:
                    pass
                else:
                    raise AssertionError('unknown enum accepted')
            for level in ('1', '11'):
                fields['level'].setText(level)
                assert fields['level'].text() == level
            for level in ('0', '12'):
                try:
                    fields['level'].setText(level)
                except ValueError:
                    pass
                else:
                    raise AssertionError('out-of-range level accepted')
            dialog = NewVehicleDialog(settings={'nation': 'uk', 'class': 'lightTank', 'level': '11'})
            dialog.show()
            app.processEvents()
            assert dialog.objectName() == 'new_vehicle_dialog'
            for key, widget in dialog.fields.items():
                assert widget.objectName() == 'vehicle_' + key
            assert '老客户端不保证支持 11' in dialog.compatibility_label.text()
            dialog.display_name_edit.setText('')
            QTest.mouseClick(dialog.findChild(type(dialog.buttons.button(dialog.buttons.StandardButton.Ok)), 'vehicle_create'), Qt.MouseButton.LeftButton)
            assert dialog.isVisible()
            assert dialog.error_label.text()
            dialog.display_name_edit.setText('英国轻型试验车')
            dialog.name_edit.setText('中文资源名')
            dialog.accept()
            assert dialog.isVisible()
            assert 'ASCII' in dialog.error_label.text()
            dialog.name_edit.setText('Workshop_TestTank')
            assert dialog.values() == {'display_name': '英国轻型试验车', 'name': 'Workshop_TestTank', 'nation': 'uk', 'class': 'lightTank', 'level': '11', 'price': '1000', 'health': '1000'}
            dialog.accept()
            assert dialog.result() == QDialog.DialogCode.Accepted
            assert not dialog.isVisible()
            assert dialog.error_label.text() == ''
            cancel = NewVehicleDialog()
            cancel.show()
            cancel.buttons.rejected.emit()
            assert cancel.result() == QDialog.DialogCode.Rejected
            assert not cancel.isVisible()
            print('isolated Qt GUI assertions passed')
        ''')
        env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, '-c', code], cwd=root, env=env,
                                capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('isolated Qt GUI assertions passed', result.stdout)


if __name__ == '__main__':
    unittest.main()
