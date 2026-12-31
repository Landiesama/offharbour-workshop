"""Offscreen QTest coverage in private processes; never open a client or project."""
import os
from pathlib import Path
import subprocess
import sys
import textwrap
import unittest


_GUI_SETUP = '''
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QLineEdit, QPushButton,
    QRadioButton, QStackedWidget,
)
from tank_workshop.startup_wizard import StartupWizard
from tank_workshop.vehicle_setup import (
    CLASS_OPTIONS, NATION_OPTIONS, resource_name_from_display, validate_vehicle_settings,
)
app = QApplication.instance() or QApplication([])
# Paths and actual file/client selection are the caller's work after acceptance.
def forbidden_dialog(*args, **kwargs):
    raise AssertionError('wizard attempted to open a file dialog')
file_dialog_patch = patch.object(QFileDialog, 'getOpenFileName', forbidden_dialog)
file_dialog_patch.start()

def show(prepare_base=None):
    dialog = StartupWizard(prepare_base=prepare_base)
    dialog.show()
    app.processEvents()
    return dialog

def click(dialog, name):
    button = dialog.findChild(QPushButton, name) or dialog.findChild(QRadioButton, name)
    assert button is not None, name
    assert button.isVisible(), name
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    app.processEvents()

def page(dialog, expected):
    assert dialog.stack.currentWidget().objectName() == 'startup_page_' + expected, (
        dialog.stack.currentWidget().objectName(), expected
    )

def advance_identity(dialog):
    click(dialog, 'startup_new')
    page(dialog, 'identity')
    dialog.display_name_edit.setText('中文试验坦克')
    click(dialog, 'startup_next')
    page(dialog, 'source')
'''


class StartupWizardTests(unittest.TestCase):
    def run_gui(self, assertions):
        root = Path(__file__).resolve().parents[1]
        code = textwrap.dedent(_GUI_SETUP) + '\n' + textwrap.dedent(assertions)
        env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
        result = subprocess.run(
            [sys.executable, '-c', code], cwd=root, env=env,
            capture_output=True, text=True, timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_start_screen_is_only_two_big_buttons_and_accept_is_guarded(self):
        self.run_gui('''
            dialog = show()
            assert dialog.objectName() == 'startup_wizard'
            assert isinstance(dialog.findChild(QStackedWidget, 'startup_stack'), QStackedWidget)
            page(dialog, 'start')
            assert dialog.mode is None
            assert not dialog.navigation.isVisible()
            assert not dialog.error_label.isVisible()
            visible = [w for w in dialog.findChildren(QPushButton) if w.isVisible()]
            assert {w.text() for w in visible} == {'开始制作新坦克！', '修改已有坦克！'}
            assert all(w.height() >= 80 for w in visible)
            assert not any(w.isVisible() for w in dialog.findChildren(QLineEdit))
            assert not dialog.findChildren(QFileDialog)
            dialog.accept()
            assert dialog.isVisible()
            click(dialog, 'startup_new')
            page(dialog, 'identity')
            assert dialog.mode == 'new'
            dialog.accept()
            assert dialog.isVisible()
            page(dialog, 'identity')
            dialog.reject()
        ''')

    def test_identity_has_exactly_four_fields_and_level_eleven(self):
        self.run_gui('''
            dialog = show()
            click(dialog, 'startup_new')
            assert set(dialog.fields) == {'display_name', 'level', 'nation', 'class'}
            assert all(widget.isVisible() for widget in dialog.fields.values())
            assert len([w for w in dialog.identity_page.findChildren(QLineEdit)
                        if w.isVisible() and w.parent() is dialog.identity_page]) == 1
            assert dialog.level_spin.minimum() == 1
            assert dialog.level_spin.maximum() == 11
            assert [dialog.nation_combo.itemText(i) for i in range(dialog.nation_combo.count())] == [label for _, label in NATION_OPTIONS]
            assert [dialog.class_combo.itemText(i) for i in range(dialog.class_combo.count())] == [label for _, label in CLASS_OPTIONS]
            hidden_before = {key: dialog.values()[key] for key in ('price', 'health')}
            dialog.display_name_edit.setText('EBR155')
            assert dialog.values()['name'] == 'EBR155'
            dialog.display_name_edit.setText('  十一级试验车  ')
            dialog.level_spin.lineEdit().selectAll()
            QTest.keyClicks(dialog.level_spin.lineEdit(), '11')
            dialog.nation_combo.setText('china')
            dialog.class_combo.setText('SPG')
            click(dialog, 'startup_next')
            page(dialog, 'source')
            values = dialog.result_payload()['vehicle']
            assert values['display_name'] == '十一级试验车'
            assert values['name'] == resource_name_from_display(values['display_name'])
            assert values['level'] == '11'
            assert values['nation'] == 'china'
            assert values['class'] == 'SPG'
            assert {key: values[key] for key in hidden_before} == hidden_before
            assert validate_vehicle_settings(values) == []
            assert dialog.prepared_base is None
            assert dialog.result_payload()['prepared_base'] is None
            dialog.reject()
        ''')

    def test_every_new_model_and_turret_path_accepts_without_opening_files(self):
        self.run_gui('''
            for source in ('obj', 'combine'):
                for turret in ('single', 'multi'):
                    dialog = show()
                    advance_identity(dialog)
                    click(dialog, 'startup_source_' + source)
                    click(dialog, 'startup_next')
                    page(dialog, 'turret')
                    assert dialog.next_button.text() == '进入编辑器'
                    click(dialog, 'startup_turret_' + turret)
                    click(dialog, 'startup_next')
                    assert dialog.result() == QDialog.DialogCode.Accepted
                    assert not dialog.isVisible()
                    payload = dialog.result_payload()
                    assert set(payload) == {'mode', 'vehicle', 'source', 'turret_mode', 'prepared_base'}
                    assert payload['mode'] == 'new'
                    assert payload['source'] == source
                    assert payload['turret_mode'] == turret
                    assert payload['prepared_base'] is None
                    assert payload['vehicle']['display_name'] == '中文试验坦克'
                    assert not dialog.findChildren(QFileDialog)
        ''')

    def test_validation_and_missing_choices_remain_on_current_page(self):
        self.run_gui('''
            calls = []
            dialog = show(lambda values: calls.append(values) or {'ready': True})
            click(dialog, 'startup_new')
            dialog.display_name_edit.setText('  ')
            click(dialog, 'startup_next')
            page(dialog, 'identity')
            assert '名称' in dialog.error_label.text()
            assert not calls
            dialog.display_name_edit.setText('有效名称')
            dialog.nation_combo.setCurrentIndex(-1)
            click(dialog, 'startup_next')
            page(dialog, 'identity')
            assert '国家' in dialog.error_label.text()
            assert not calls
            dialog.nation_combo.setText('uk')
            dialog.class_combo.setCurrentIndex(-1)
            click(dialog, 'startup_next')
            page(dialog, 'identity')
            assert '类别' in dialog.error_label.text()
            assert not calls
            dialog.class_combo.setText('AT-SPG')
            click(dialog, 'startup_next')
            assert len(calls) == 1
            page(dialog, 'source')
            click(dialog, 'startup_next')
            page(dialog, 'source')
            assert '模型来源' in dialog.error_label.text()
            click(dialog, 'startup_source_combine')
            click(dialog, 'startup_next')
            page(dialog, 'turret')
            click(dialog, 'startup_next')
            page(dialog, 'turret')
            assert '炮塔' in dialog.error_label.text()
            assert dialog.isVisible()
            dialog.reject()
        ''')

    def test_callback_error_retry_and_invalid_return_are_visible_chinese_errors(self):
        self.run_gui('''
            calls = []
            def prepare(values):
                calls.append(values)
                if len(calls) == 1:
                    raise RuntimeError('基础文件缺失')
                if len(calls) == 2:
                    return None
                return {'baseline': 'real callback result'}
            dialog = show(prepare)
            click(dialog, 'startup_new')
            for expected in ('基础文件缺失', '字典'):
                click(dialog, 'startup_next')
                page(dialog, 'identity')
                assert '准备基础坦克失败' in dialog.error_label.text()
                assert expected in dialog.error_label.text()
                assert dialog.prepared_base is None
                assert dialog.next_button.isEnabled()
            click(dialog, 'startup_next')
            page(dialog, 'source')
            assert dialog.prepared_base == {'baseline': 'real callback result'}
            assert len(calls) == 3
            assert not dialog.error_label.isVisible()
            dialog.reject()
        ''')

    def test_preparation_is_cached_and_only_identity_changes_prepare_again(self):
        self.run_gui('''
            calls = []
            def prepare(values):
                calls.append(values.copy())
                values['display_name'] = 'callback cannot mutate form'
                return {'sequence': len(calls), 'asset': 'validated by caller'}
            dialog = show(prepare)
            advance_identity(dialog)
            original_name = dialog.values()['name']
            assert calls[0]['display_name'] == '中文试验坦克'
            assert dialog.prepared_base['sequence'] == 1
            click(dialog, 'startup_source_obj')
            click(dialog, 'startup_next')
            click(dialog, 'startup_turret_multi')
            click(dialog, 'startup_back')
            page(dialog, 'source')
            assert dialog.source_obj_button.isChecked()
            click(dialog, 'startup_source_combine')
            click(dialog, 'startup_back')
            page(dialog, 'identity')
            assert dialog.display_name_edit.text() == '中文试验坦克'
            click(dialog, 'startup_next')
            assert len(calls) == 1
            assert dialog.source_combine_button.isChecked()
            click(dialog, 'startup_next')
            assert dialog.turret_multi_button.isChecked()
            click(dialog, 'startup_back')
            click(dialog, 'startup_back')
            dialog.level_spin.setValue(11)
            assert dialog.prepared_base is None
            click(dialog, 'startup_next')
            assert len(calls) == 2
            assert calls[-1]['level'] == '11'
            assert dialog.prepared_base['sequence'] == 2
            click(dialog, 'startup_back')
            click(dialog, 'startup_next')
            assert len(calls) == 2
            click(dialog, 'startup_back')
            dialog.level_spin.setValue(1)
            click(dialog, 'startup_next')
            assert len(calls) == 2
            assert dialog.prepared_base['sequence'] == 1
            assert dialog.values()['name'] == original_name
            click(dialog, 'startup_next')
            click(dialog, 'startup_next')
            assert dialog.result() == QDialog.DialogCode.Accepted
            assert dialog.result_payload()['prepared_base'] == {'sequence': 1, 'asset': 'validated by caller'}
            payload = dialog.result_payload()
            payload['vehicle']['display_name'] = 'external mutation'
            assert dialog.values()['display_name'] == '中文试验坦克'
        ''')

    def test_edit_project_accepts_directly_without_model_turret_or_callback(self):
        self.run_gui('''
            def prepare(values):
                raise AssertionError('edit must not prepare a new vehicle')
            dialog = show(prepare)
            click(dialog, 'startup_edit')
            page(dialog, 'edit')
            assert not dialog.display_name_edit.isVisible()
            click(dialog, 'startup_next')
            page(dialog, 'edit')
            assert '来源' in dialog.error_label.text()
            click(dialog, 'startup_edit_project')
            click(dialog, 'startup_next')
            assert dialog.result() == QDialog.DialogCode.Accepted
            assert not dialog.isVisible()
            page(dialog, 'edit')
            assert dialog.result_payload() == {
                'mode': 'edit_project', 'vehicle': None, 'source': None,
                'turret_mode': None, 'prepared_base': None,
            }
        ''')

    def test_edit_vehicle_skips_source_and_returns_combine_with_either_turret(self):
        self.run_gui('''
            def prepare(values):
                raise AssertionError('edit must not prepare a new vehicle')
            for turret in ('single', 'multi'):
                dialog = show(prepare)
                click(dialog, 'startup_edit')
                click(dialog, 'startup_edit_vehicle')
                assert dialog.mode == 'edit_vehicle'
                click(dialog, 'startup_next')
                page(dialog, 'turret')
                assert not dialog.source_obj_button.isVisible()
                assert dialog.result_payload()['source'] == 'combine'
                click(dialog, 'startup_next')
                page(dialog, 'turret')
                assert '炮塔' in dialog.error_label.text()
                click(dialog, 'startup_turret_' + turret)
                click(dialog, 'startup_back')
                page(dialog, 'edit')
                assert dialog.edit_vehicle_button.isChecked()
                click(dialog, 'startup_next')
                page(dialog, 'turret')
                assert dialog.turret_group.checkedButton().property('choice') == turret
                click(dialog, 'startup_next')
                assert dialog.result() == QDialog.DialogCode.Accepted
                assert dialog.result_payload() == {
                    'mode': 'edit_vehicle', 'vehicle': None, 'source': 'combine',
                    'turret_mode': turret, 'prepared_base': None,
                }
        ''')

    def test_edit_project_ignores_choices_retained_from_new_branch(self):
        self.run_gui('''
            dialog = show()
            advance_identity(dialog)
            click(dialog, 'startup_source_obj')
            click(dialog, 'startup_next')
            click(dialog, 'startup_turret_multi')
            for _ in range(3):
                click(dialog, 'startup_back')
            page(dialog, 'start')
            click(dialog, 'startup_edit')
            click(dialog, 'startup_edit_project')
            click(dialog, 'startup_next')
            assert dialog.result() == QDialog.DialogCode.Accepted
            assert dialog.result_payload()['source'] is None
            assert dialog.result_payload()['turret_mode'] is None
        ''')

    def test_back_to_start_preserves_both_branch_choices(self):
        self.run_gui('''
            calls = []
            dialog = show(lambda values: calls.append(values) or {'ready': True})
            advance_identity(dialog)
            click(dialog, 'startup_source_obj')
            click(dialog, 'startup_back')
            click(dialog, 'startup_back')
            page(dialog, 'start')
            assert not dialog.navigation.isVisible()
            click(dialog, 'startup_edit')
            click(dialog, 'startup_edit_vehicle')
            click(dialog, 'startup_next')
            page(dialog, 'turret')
            assert dialog.result_payload()['source'] == 'combine'
            click(dialog, 'startup_back')
            click(dialog, 'startup_back')
            page(dialog, 'start')
            click(dialog, 'startup_new')
            page(dialog, 'identity')
            assert dialog.display_name_edit.text() == '中文试验坦克'
            click(dialog, 'startup_next')
            assert len(calls) == 1
            assert dialog.source_obj_button.isChecked()
            click(dialog, 'startup_back')
            click(dialog, 'startup_back')
            click(dialog, 'startup_edit')
            assert dialog.edit_vehicle_button.isChecked()
            assert dialog.mode == 'edit_vehicle'
            dialog.reject()
        ''')

    def test_cancel_close_and_escape_never_prepare_or_accept(self):
        self.run_gui('''
            calls = []
            def prepare(values):
                calls.append(values)
                return {'ready': True}
            for exit_method in ('cancel', 'close', 'escape'):
                dialog = show(prepare)
                click(dialog, 'startup_new')
                if exit_method == 'cancel':
                    click(dialog, 'startup_cancel')
                elif exit_method == 'close':
                    dialog.close()
                    app.processEvents()
                else:
                    QTest.keyClick(dialog, Qt.Key.Key_Escape)
                    app.processEvents()
                assert dialog.result() == QDialog.DialogCode.Rejected
                assert not dialog.isVisible()
            assert not calls
            dialog = show(prepare)
            advance_identity(dialog)
            click(dialog, 'startup_source_obj')
            click(dialog, 'startup_next')
            click(dialog, 'startup_turret_single')
            click(dialog, 'startup_cancel')
            assert dialog.result() == QDialog.DialogCode.Rejected
            assert not dialog.isVisible()
            assert len(calls) == 1
        ''')

    def test_noncallable_preparer_is_rejected_and_empty_dictionary_is_not_faked(self):
        self.run_gui('''
            try:
                StartupWizard(prepare_base={})
            except TypeError as exc:
                assert '可调用' in str(exc)
            else:
                raise AssertionError('accepted a non-callable preparer')
            dialog = show(lambda values: {})
            advance_identity(dialog)
            assert dialog.prepared_base == {}
            assert dialog.result_payload()['prepared_base'] == {}
            dialog.reject()
        ''')


if __name__ == '__main__':
    unittest.main()
