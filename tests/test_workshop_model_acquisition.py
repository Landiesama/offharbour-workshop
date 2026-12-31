"""Model acquisition boundary tests: offline fixtures, no real project writes."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from unittest.mock import patch
from xml.etree.ElementTree import fromstring

from PySide6.QtWidgets import QApplication, QDialog
from tank_workshop.part_wizard import PartAssemblyWizard, PITCH_STEP_INDEX
from tank_workshop.startup_wizard import StartupWizard


class Sources:
    def __init__(self):
        self.parts = [dict(nation='ussr', vehicle='Fixture', role=role,
                           label=role, model=role + '.model')
                      for role in ('hull', 'chassis', 'turret', 'gun')]

    def catalog(self, nation):
        return [{'name': 'Fixture'}]

    def xml(self, path, packed=False):
        return fromstring('<root/>')


def import_fixture(scene, sources, part, cache_root):
    node = scene.add_empty(part['label'])
    node.role = part['role']
    node.settings['source_role'] = part['role']
    return [node]


class ModelAcquisitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def startup(self, **kwargs):
        wizard = StartupWizard(**kwargs)
        self.addCleanup(wizard.deleteLater)
        self.addCleanup(wizard.reject)
        return wizard

    def assembly(self, **kwargs):
        importer = patch('tank_workshop.part_wizard.import_part', import_fixture)
        listing = patch('tank_workshop.part_wizard.list_vehicle_parts',
                        lambda sources, nation, vehicle: sources.parts)
        importer.start()
        listing.start()
        self.addCleanup(importer.stop)
        self.addCleanup(listing.stop)
        wizard = PartAssemblyWizard(None, Sources(), **kwargs)
        self.addCleanup(wizard.deleteLater)
        self.addCleanup(wizard.reject)
        return wizard

    def advance_models(self, wizard, skip_turret=False):
        for index in range(PITCH_STEP_INDEX - 1):
            if index == 2 and skip_turret:
                wizard.skip_checkbox.setChecked(True)
            else:
                wizard.choose(wizard.candidates()[0])
            self.assertTrue(wizard.next_step())
        self.assertEqual(wizard.current_step(), PITCH_STEP_INDEX - 1)

    def test_preset_sources_skip_duplicate_page_both_directions_and_keep_preparation(self):
        for source in ('combine', 'obj'):
            for turret in ('single', 'multi'):
                with self.subTest(source=source, turret=turret):
                    calls = []
                    prepared = {'fixture_baseline': source}
                    wizard = self.startup(source=source, prepare_base=lambda values: calls.append(values) or prepared)
                    wizard.new_button.click()
                    wizard.display_name_edit.setText('Fixture tank')
                    wizard.next_button.click()
                    self.assertIs(wizard.stack.currentWidget(), wizard.turret_page)
                    self.assertIs(wizard.prepared_base, prepared)
                    self.assertEqual(len(calls), 1)
                    self.assertEqual(wizard.result_payload()['source'], source)
                    wizard.next_button.click()
                    self.assertEqual(wizard.result(), QDialog.DialogCode.Rejected)
                    getattr(wizard, 'turret_' + turret + '_button').setChecked(True)
                    wizard.back_button.click()
                    self.assertIs(wizard.stack.currentWidget(), wizard.identity_page)
                    wizard.next_button.click()
                    self.assertIs(wizard.stack.currentWidget(), wizard.turret_page)
                    self.assertEqual(len(calls), 1)
                    wizard.next_button.click()
                    self.assertEqual(wizard.result(), QDialog.DialogCode.Accepted)
                    payload = wizard.result_payload()
                    self.assertEqual(payload['source'], source)
                    self.assertEqual(payload['turret_mode'], turret)
                    self.assertEqual(payload['vehicle']['display_name'], 'Fixture tank')
                    self.assertIs(payload['prepared_base'], prepared)

    def test_no_preset_still_requires_source_page_and_back_returns_to_it(self):
        wizard = self.startup()
        wizard.new_button.click()
        wizard.next_button.click()
        self.assertIs(wizard.stack.currentWidget(), wizard.source_page)
        wizard.next_button.click()
        self.assertIs(wizard.stack.currentWidget(), wizard.source_page)
        wizard.source_obj_button.setChecked(True)
        wizard.next_button.click()
        self.assertIs(wizard.stack.currentWidget(), wizard.turret_page)
        wizard.back_button.click()
        self.assertIs(wizard.stack.currentWidget(), wizard.source_page)

    def test_preset_does_not_change_edit_origins(self):
        for origin in ('project', 'vehicle'):
            with self.subTest(origin=origin):
                wizard = self.startup(source='obj', prepare_base=lambda values: self.fail('prepared edit'))
                wizard.edit_button.click()
                getattr(wizard, 'edit_' + origin + '_button').click()
                wizard.next_button.click()
                if origin == 'project':
                    self.assertEqual(wizard.result(), QDialog.DialogCode.Accepted)
                    self.assertIsNone(wizard.result_payload()['source'])
                else:
                    self.assertIs(wizard.stack.currentWidget(), wizard.turret_page)
                    self.assertEqual(wizard.result_payload()['source'], 'combine')
                    wizard.back_button.click()
                    self.assertIs(wizard.stack.currentWidget(), wizard.edit_page)

    def test_invalid_preset_source_is_rejected(self):
        with self.assertRaises(ValueError):
            StartupWizard(source='other')

    def test_final_model_next_accepts_without_pitch_performance_or_armor(self):
        for skip_turret in (False, True):
            with self.subTest(skip_turret=skip_turret):
                wizard = self.assembly(model_only=True)
                self.advance_models(wizard, skip_turret=skip_turret)
                wizard.choose(wizard.candidates()[0])
                gun = wizard._role_instance('gun')
                gun['position'] = [1.0, 2.0, 3.0]
                gun['rotation_deg'] = [5.0, 10.0, 15.0]
                gun['scale'] = [1.0, 1.2, 1.0]
                before = wizard.assembly_instances
                self.assertEqual(wizard.next_button.text(), '完成模型')
                with patch.object(wizard, '_enter_pitch_step', side_effect=AssertionError('pitch entered')), \
                     patch.object(wizard, '_enter_chassis_step', side_effect=AssertionError('chassis entered')), \
                     patch.object(wizard, '_enter_mobility_step', side_effect=AssertionError('mobility entered')), \
                     patch.object(wizard, '_prepare_gun_performance', side_effect=AssertionError('performance entered')):
                    wizard.next_button.click()
                self.assertEqual(wizard.result(), QDialog.DialogCode.Accepted)
                self.assertEqual(wizard.current_step(), PITCH_STEP_INDEX - 1)
                self.assertFalse(getattr(wizard, 'armor_stage_requested', False))
                self.assertEqual(wizard.pitch_limits, {})
                self.assertEqual(wizard.turret_limits, {})
                self.assertEqual(wizard._chassis_performance, {})
                self.assertEqual(wizard._mobility_performance, {})
                self.assertFalse(wizard.pitch_timer.isActive())
                self.assertFalse(wizard.turret_timer.isActive())
                self.assertEqual([p['role'] for p in wizard.selected_parts],
                                 ['hull', 'chassis', 'gun'] if skip_turret else ['hull', 'chassis', 'turret', 'gun'])
                for actual, previous in zip(wizard.assembly_instances, before):
                    for key, value in previous.items():
                        self.assertEqual(actual[key], value)
                pivots = wizard.pivot_settings
                self.assertEqual(pivots['gun']['world_position'], wizard.assembly_instances[-1]['world_position'])
                self.assertEqual(pivots['turret']['hidden'], skip_turret)

    def test_model_only_back_keeps_skipped_turret_and_completion_button(self):
        wizard = self.assembly(model_only=True)
        self.advance_models(wizard, skip_turret=True)
        self.assertEqual(wizard.next_button.text(), '完成模型')
        self.assertTrue(wizard.previous_step())
        self.assertEqual(wizard.current_step(), 2)
        self.assertTrue(wizard.skip_checkbox.isChecked())
        self.assertEqual(wizard.next_button.text(), '下一步')
        self.assertTrue(wizard.next_step())
        self.assertEqual(wizard.next_button.text(), '完成模型')
        self.assertTrue(wizard.next_step())
        self.assertEqual(wizard.result(), QDialog.DialogCode.Accepted)
        self.assertNotIn('gun', [p['role'] for p in wizard.selected_parts])
        self.assertFalse(getattr(wizard, 'armor_stage_requested', False))

    def test_existing_project_editor_keeps_full_mode_default(self):
        from tank_workshop.core import Scene
        from tank_workshop.existing_project_editor import ExistingProjectEditor
        scene = Scene()
        for role in ('hull', 'chassis', 'turret', 'gun'):
            node = scene.add_empty(role)
            node.role = role
        editor = ExistingProjectEditor(None, scene=scene)
        self.addCleanup(editor.deleteLater)
        self.addCleanup(editor.reject)
        self.assertFalse(editor.model_only)
        editor.enter_stage(PITCH_STEP_INDEX - 1)
        self.assertEqual(editor.next_button.text(), '下一步')
        self.assertTrue(editor.next_step())
        self.assertEqual(editor.current_step(), PITCH_STEP_INDEX)

    def test_default_full_wizard_still_advances_to_pitch(self):
        wizard = self.assembly()
        self.assertFalse(wizard.model_only)
        self.advance_models(wizard)
        wizard.choose(wizard.candidates()[0])
        self.assertEqual(wizard.next_button.text(), '下一步')
        self.assertTrue(wizard.next_step())
        self.assertEqual(wizard.current_step(), PITCH_STEP_INDEX)
        self.assertEqual(wizard.result(), QDialog.DialogCode.Rejected)


if __name__ == '__main__':
    unittest.main()
