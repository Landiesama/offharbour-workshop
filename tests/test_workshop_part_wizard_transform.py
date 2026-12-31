"""Wizard preview transforms: G/R, axis constraint, Shift+D duplicate along axis."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tank_workshop.part_wizard import PartAssemblyWizard


class Sources:
    def __init__(self):
        self.parts = {
            'Hull_Car': [
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'hull', 'label': 'Hull',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Hull.model'},
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'chassis', 'label': 'Chassis_A',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Chassis.model'},
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'turret', 'label': 'Turret_A',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Turret_01.model'},
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'gun', 'label': 'Gun_A',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Gun_01.model'}],
        }

    def catalog(self, nation):
        return [{'name': name} for name in self.parts]

    def xml(self, path, packed=False):
        from tank_workshop.native import parse_xml
        return parse_xml(b'<root><chassis><Chassis_A><hullPosition>0 0.9 0</hullPosition></Chassis_A>'
                         b'</chassis><hull><turretPositions><turret>0 0.715476 0.6685</turret>'
                         b'</turretPositions></hull><turrets0><Turret_A><gunPosition>0 0.20942 0.8174'
                         b'</gunPosition></Turret_A></turrets0></root>')


def fake_import(scene, sources, part, cache_root):
    node = scene.add_empty(part['label'])
    node.role = part['role']
    node.settings['source_role'] = part['role']
    node.settings['source_model'] = part['model']
    return [node]


class TransformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self):
        import numpy as np
        import tank_workshop.part_wizard as module
        self.addCleanup(setattr, module, 'import_part', module.import_part)
        module.import_part = fake_import
        self.addCleanup(setattr, module, 'list_vehicle_parts', module.list_vehicle_parts)
        module.list_vehicle_parts = lambda sources, nation, vehicle: sources.parts[vehicle]
        wizard = PartAssemblyWizard(None, Sources(), 'ussr')
        # Offscreen runs have no GL context, so stand in for the viewport modal the
        # same way the real one behaves: it records mode/axis/text and reports a
        # payload through the wizard's own handler.
        viewport = wizard.preview_viewport
        def begin(mode, pivot):
            viewport.modal_transform = {'mode': mode, 'axis': None, 'text': '',
                                        'start': np.array([0.0, 0.0]), 'cursor': np.array([0.0, 0.0]),
                                        'origin': np.array(pivot, dtype=float),
                                        'basis': np.eye(3), 'right': np.array([1.0, 0.0, 0.0]),
                                        'down': np.array([0.0, 1.0, 0.0])}
        def update():
            state = viewport.modal_transform
            if state is None:
                return
            text = state['text']
            if state['mode'] == 'S':
                factor = float(text) if text else 1.0
                wizard._apply_transform({'mode': 'S', 'factor': factor, 'text': text})
            elif state['mode'] == 'G':
                amount = float(text) if text else 0.0
                axis = state['axis']
                vector = [0.0, 0.0, 0.0]
                vector[1 if axis is None else int(axis)] = amount
                wizard._apply_transform({'mode': 'G', 'axis': axis, 'translation': vector, 'text': text})
            else:
                degrees = float(text) if text else 0.0
                wizard._apply_transform({'mode': 'R', 'axis': state['axis'], 'vector': [0, 1, 0],
                                         'degrees': degrees, 'text': text})
        def finish(confirm):
            state = viewport.modal_transform
            viewport.modal_transform = None
            wizard._finish_transform(confirm)
        viewport.begin_transform = begin
        viewport.update_modal = update
        viewport.finish_transform = finish
        # The viewport's own key handler drives Esc/Enter consistently offscreen.
        wizard.choose(wizard.candidates()[0])
        wizard._on_picked(wizard._instances[0]['instance_id'])
        return wizard

    def test_g_then_x_moves_only_that_axis(self):
        w = self.make()
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_G)
        self.assertIsNotNone(w.preview_viewport.modal_transform)
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_X)
        w.preview_viewport.modal_transform['text'] = '2.5'
        w.preview_viewport.update_modal()
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Return)
        instance = w._instances[0]
        self.assertAlmostEqual(instance['position'][0], 2.5, places=6)
        self.assertAlmostEqual(instance['position'][1], 0.0, places=6)
        self.assertAlmostEqual(instance['position'][2], 0.0, places=6)

    def test_r_rotates_selected_instance(self):
        w = self.make()
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_R)
        self.assertEqual(w.preview_viewport.modal_transform['mode'], 'R')
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Y)
        w.preview_viewport.modal_transform['text'] = '30'
        w.preview_viewport.update_modal()
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Return)
        self.assertAlmostEqual(w._instances[0]['rotation_deg'][1], 30.0, places=6)

    def test_escape_cancels_the_pending_move(self):
        w = self.make()
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_G)
        w.preview_viewport.modal_transform['text'] = '9'
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Escape)
        self.assertEqual(w._instances[0]['position'], [0.0, 0.0, 0.0])

    def test_shift_d_duplicates_and_starts_move_for_axis_copy(self):
        w = self.make()
        w._duplicate_shortcut.activated.emit()
        self.assertEqual(len(w._instances), 2)
        clone = w._instances[1]
        self.assertEqual(clone['part'], w._instances[0]['part'])
        self.assertEqual(clone['position'], w._instances[0]['position'])
        # Directly after Shift+D the viewport is in a move modal, so X/Y/Z works.
        self.assertIsNotNone(w.preview_viewport.modal_transform)
        self.assertEqual(w.preview_viewport.modal_transform['mode'], 'G')
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Z)
        self.assertEqual(w.preview_viewport.modal_transform['axis'], 2)
        w.preview_viewport.modal_transform['text'] = '1.5'
        w.preview_viewport.update_modal()
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Return)
        self.assertAlmostEqual(w._instances[1]['position'][2], 1.5, places=6)
        self.assertEqual(w._instances[0]['position'], [0.0, 0.0, 0.0])

    def test_stack_ten_hulls(self):
        w = self.make()
        for _ in range(9):
            w._on_picked(w._instances[0]['instance_id'])
            w._duplicate_shortcut.activated.emit()
            QTest.keyClick(w.preview_viewport, Qt.Key.Key_Escape)
        self.assertEqual(len([i for i in w._instances if i['role'] == 'hull']), 10)
        self.assertTrue(w.finish())
        self.assertEqual([p['role'] for p in w.selected_parts], ['hull'])

    def test_duplicate_without_selection_is_refused(self):
        w = self.make()
        w._on_picked('missing')
        self.assertIsNone(w.duplicate_selected())

    # ---- S scale -----------------------------------------------------------
    def _press_s_and_type(self, w, text):
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_S)
        self.assertIsNotNone(w.preview_viewport.modal_transform)
        self.assertEqual(w.preview_viewport.modal_transform['mode'], 'S')
        QTest.keyClicks(w.preview_viewport, text)

    def test_s_typed_factor_scales_only_the_selection(self):
        w = self.make()
        clone = w.duplicate_selected()
        w._on_picked(w._instances[0]['instance_id'])
        self._press_s_and_type(w, '2')
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Return)
        self.assertEqual(w._instances[0]['scale'], [2.0, 2.0, 2.0])
        self.assertEqual(clone['scale'], [1.0, 1.0, 1.0])

    def test_escape_rolls_back_scale(self):
        w = self.make()
        self._press_s_and_type(w, '2')
        self.assertEqual(w._instances[0]['scale'], [2.0, 2.0, 2.0])
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Escape)
        self.assertEqual(w._instances[0]['scale'], [1.0, 1.0, 1.0])

    def test_duplicate_keeps_scale(self):
        w = self.make()
        self._press_s_and_type(w, '2')
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Return)
        clone = w.duplicate_selected()
        self.assertIsNotNone(clone)
        self.assertEqual(clone['scale'], [2.0, 2.0, 2.0])
        self.assertEqual(clone['position'], w._instances[0]['position'])

    def test_preview_matrix_carries_scale(self):
        w = self.make()
        self._press_s_and_type(w, '2')
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Return)
        instance = w._instances[0]
        matrix = np.asarray(w._instance_matrix(instance), dtype=float)
        self.assertAlmostEqual(float(np.linalg.norm(matrix[:3, :3] @ np.array([1.0, 0.0, 0.0]))),
                               2.0, places=6)
        items = {item['id']: item for item in w.preview_viewport.items}
        viewport_matrix = np.asarray(items[instance['instance_id']]['matrix'], dtype=float)
        self.assertAlmostEqual(float(np.linalg.norm(viewport_matrix[:3, :3] @ np.array([0.0, 1.0, 0.0]))),
                               2.0, places=6)

    def test_viewport_s_is_opt_in(self):
        from tank_workshop.viewport import Viewport
        viewport = Viewport()
        seen = []
        viewport.transform_requested.connect(seen.append)
        QTest.keyClick(viewport, Qt.Key.Key_S)
        self.assertEqual(seen, [])
        viewport.allow_scale = True
        QTest.keyClick(viewport, Qt.Key.Key_S)
        self.assertEqual(seen, ['S'])

    def test_viewport_s_payload_factor(self):
        from tank_workshop.viewport import Viewport
        viewport = Viewport()
        seen = []
        viewport.transform_updated.connect(seen.append)
        viewport.modal_transform = {'mode': 'S', 'axis': None, 'text': '',
                                    'start': np.zeros(2), 'cursor': np.array([200.0, 0.0]),
                                    'origin': np.zeros(2), 'basis': np.eye(3),
                                    'right': np.array([1.0, 0.0, 0.0]),
                                    'down': np.array([0.0, 1.0, 0.0]),
                                    'view': np.array([0.0, 0.0, 1.0])}
        viewport.update_modal()
        self.assertEqual(seen[-1]['mode'], 'S')
        self.assertAlmostEqual(seen[-1]['factor'], 2.0, places=6)
        viewport.modal_transform['text'] = '0.5'
        viewport.update_modal()
        self.assertAlmostEqual(seen[-1]['factor'], 0.5, places=6)

    def test_main_editor_ignores_scale_payload(self):
        from types import SimpleNamespace
        from tank_workshop.app import Window
        # The guard returns before transform_session or payload['vector'] is read,
        # so the main editor cannot treat S as a rotation.
        self.assertIsNone(Window.update_keyboard_transform(
            SimpleNamespace(transform_session=None), {'mode': 'S', 'factor': 2.0}))

    # ---- X delete / Ctrl+Z undo -------------------------------------------
    def test_x_deletes_representative_and_ctrl_z_brings_it_back(self):
        w = self.make()
        instance_id = w._instances[0]['instance_id']
        part = dict(w._chosen['hull'])
        w.select_instance(instance_id)
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_X)
        self.assertEqual(w._instances, [])
        self.assertIsNone(w._chosen['hull'])
        self.assertIsNone(w.selected_instance())
        self.assertEqual(w.preview_viewport.items, [])
        self.assertIn('已删除车体', w.status_label.text())
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual([i['instance_id'] for i in w._instances], [instance_id])
        self.assertEqual(w._chosen['hull'], part)
        self.assertIn('已撤回', w.status_label.text())

    def test_deleting_the_duplicate_keeps_the_representative(self):
        w = self.make()
        representative = w._instances[0]['instance_id']
        clone = w.duplicate_selected()
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_X)
        self.assertEqual([i['instance_id'] for i in w._instances], [representative])
        self.assertIsNotNone(w._chosen['hull'])
        self.assertEqual(w._instances[0]['part'], w._chosen['hull'])
        self.assertIsNone(w._instance(clone['instance_id']))

    def test_delete_middle_of_ten_keeps_the_other_instance_ids(self):
        w = self.make()
        for _ in range(9):
            w.select_instance(w._instances[0]['instance_id'])
            w.duplicate_selected()
        self.assertEqual(len(w._instances), 10)
        ids = [i['instance_id'] for i in w._instances]
        w.select_instance(ids[4])
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Delete)
        self.assertEqual(len(w._instances), 9)
        self.assertEqual([i['instance_id'] for i in w._instances], ids[:4] + ids[5:])
        self.assertIsNotNone(w._chosen['hull'])

    def test_x_inside_the_modal_stays_an_axis_constraint(self):
        w = self.make()
        count = len(w._instances)
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_G)
        self.assertIsNotNone(w.preview_viewport.modal_transform)
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_X)
        self.assertEqual(len(w._instances), count)
        self.assertEqual(w.preview_viewport.modal_transform['axis'], 0)

    def test_undo_with_empty_stack_reports_instead_of_raising(self):
        w = self.make()
        w._undo_stack.clear()
        self.assertFalse(w.undo())
        self.assertIn('没有可撤回的操作', w.status_label.text())

    def test_two_ctrl_z_steps_roll_back_in_order(self):
        w = self.make()
        w._undo_stack.clear()
        base = [i['instance_id'] for i in w._instances]
        clone = w.duplicate_selected()
        clone_id = clone['instance_id']
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_X)
        self.assertEqual([i['instance_id'] for i in w._instances], base)
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual([i['instance_id'] for i in w._instances], base + [clone_id])
        self.assertIn('已撤回：删除车体', w.status_label.text())
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual([i['instance_id'] for i in w._instances], base)
        self.assertIn('已撤回：复制车体', w.status_label.text())

    def test_ctrl_z_during_a_modal_finishes_it_and_undoes_one_step(self):
        w = self.make()
        w._undo_stack.clear()
        base = [i['instance_id'] for i in w._instances]
        clone = w.duplicate_selected()
        w.select_instance(clone['instance_id'])
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_G)
        self.assertIsNotNone(w.preview_viewport.modal_transform)
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertIsNone(w.preview_viewport.modal_transform)
        self.assertEqual(len(w._instances), 2)                 # the transform was undone
        QTest.keyClick(w.preview_viewport, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual([i['instance_id'] for i in w._instances], base)  # then the duplicate

    def test_shortcut_hint_mentions_delete_and_undo(self):
        from tank_workshop.part_wizard import SHORTCUT_HINT
        w = self.make()
        for text in (SHORTCUT_HINT, w.shortcut_hint.text()):
            self.assertIn('X 删除', text)
            self.assertIn('Ctrl+Z 撤回', text)


if __name__ == '__main__':
    unittest.main()
