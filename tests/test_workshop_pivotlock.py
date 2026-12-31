"""Pivot editing must preserve neutral meshes/TRS and lock picking to its marker."""
import copy
import json
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication

from tank_workshop.core import Mesh
from tank_workshop.part_wizard import PartAssemblyWizard, pitch_rotation, yaw_rotation, gun_pitch_limits, turret_yaw_limits
from tank_workshop.viewport import Viewport
from test_workshop_turret_stage import Sources


def mesh_import(scene, sources, part, cache_root):
    result = []
    # Multiple mesh nodes exercise instance #suffix selection and geometry identity.
    for index in range(2):
        node = scene.add_empty(part['label'] + str(index))
        node.role = part['role']
        node.settings.update(source_role=part['role'], source_model=part['model'])
        key = node.uuid
        scene.meshes[key] = Mesh(key, key, np.array([[0., 0., 0.], [1., 0., 0.], [0., 0., 2.]]),
                                 np.array([[0., 1., 0.]] * 3), np.zeros((3, 2)),
                                 np.array([[0, 1, 2]], dtype=np.uint32))
        node.mesh_id = key
        result.append(node)
    return result


class PivotLockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, turret=True, stage=5):
        patches = [patch('tank_workshop.part_wizard.import_part', mesh_import),
                   patch('tank_workshop.part_wizard.list_vehicle_parts', lambda s, n, v: s.parts[v])]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        w = PartAssemblyWizard(None, Sources(), 'ussr')
        self.addCleanup(w.reject)
        w.choose(w.candidates()[0]); w.next_step()
        w.choose(w.candidates()[0]); w.next_step()
        if turret:
            w.choose(w.candidates()[0])
        else:
            w.skip_checkbox.setChecked(True)
        w.next_step()
        w.choose(w.candidates()[0])
        self.neutral_trs = self.trs(w)
        w.next_step()
        if stage == 6:
            w.next_step()
        return w

    @staticmethod
    def trs(w):
        return [(i['instance_id'], i['role'], copy.deepcopy(i['position']),
                 copy.deepcopy(i['rotation_deg']), copy.deepcopy(i['scale'])) for i in w._instances]

    @staticmethod
    def matrices(w):
        return {i['id']: i['matrix'].copy() for i in w.preview_viewport.items if not i.get('pivot_marker')}

    def test_locked_selection_only_highlighted_empty_and_background_keeps_marker(self):
        for stage in (5, 6):
            with self.subTest(stage=stage):
                w = self.make(stage=stage)
                viewport = w.preview_viewport
                marker = w.pivot_marker_id()
                expected = 'pivot:gun:' if stage == 5 else 'pivot:turret:'
                self.assertTrue(marker.startswith(expected))
                item = next(i for i in viewport.items if i['id'] == marker)
                self.assertTrue(item['empty']); self.assertTrue(item['visible'])
                self.assertEqual(item['pivot_axes'], ['X' if stage == 5 else 'Y'])
                self.assertEqual(viewport.active, marker)
                self.assertEqual(viewport.selected, {marker})
                self.assertEqual(viewport.selectable_ids, {marker})
                for model in viewport.items:
                    if model['id'] == marker:
                        continue
                    self.assertTrue(model['visible'])
                    self.assertFalse(model['empty'])
                    self.assertFalse(viewport.is_selectable(model['id']))
                    w._on_picked(model['id'])
                    self.assertFalse(w.select_instance(model['id']))
                    self.assertEqual(viewport.selected, {marker})
                w._on_selection_cleared()
                self.assertEqual(viewport.selected, {marker})
                self.assertEqual(viewport.active, marker)
                self.assertIsNone(w.selected_instance())
                w.reject()

    def test_pitch_numeric_edit_preserves_mesh_ids_buffers_nodes_and_neutral_matrices(self):
        w = self.make()
        before = self.matrices(w)
        meshes = {key: (id(mesh), id(mesh.positions), mesh.positions.copy()) for key, mesh in w._scene.meshes.items()}
        nodes = {key: (n.mesh_id, n.position[:], n.rotation[:], n.scale[:]) for key, n in w._scene.nodes.items()}
        pivot = w.pivot_settings['gun']['world_position']
        w.pivot_spins[1].setValue(pivot[1] + .25)
        self.assertEqual(self.trs(w), self.neutral_trs)
        for key, matrix in before.items():
            np.testing.assert_allclose(self.matrices(w)[key], matrix, atol=1e-12)
        self.assertEqual(nodes, {key: (n.mesh_id, n.position, n.rotation, n.scale) for key, n in w._scene.nodes.items()})
        self.assertEqual(set(meshes), set(w._scene.meshes))
        for key, (mesh_id, buffer_id, positions) in meshes.items():
            self.assertEqual(id(w._scene.meshes[key]), mesh_id)
            self.assertEqual(id(w._scene.meshes[key].positions), buffer_id)
            np.testing.assert_array_equal(w._scene.meshes[key].positions, positions)
        self.assertAlmostEqual(w.pivot_settings['gun']['world_position'][1], pivot[1] + .25, places=5)
        self.assertFalse(w.pitch_timer.isActive())
        w.pivot_spins[1].editingFinished.emit()
        self.assertTrue(w.pitch_timer.isActive())
        w.set_pitch_preview(13.)
        for item in w.preview_viewport.items:
            if item.get('role') == 'gun':
                np.testing.assert_allclose(item['matrix'], pitch_rotation(w._pivot_position('gun'), 13.) @ before[item['id']], atol=1e-12)
        w.set_pitch_preview(0)
        for key, matrix in before.items():
            np.testing.assert_allclose(self.matrices(w)[key], matrix, atol=1e-12)

    def test_modal_G_cancel_and_undo_restore_only_pivot_and_sweep(self):
        w = self.make()
        pivot = w.pivot_settings
        original = self.matrices(w)
        stage_one_undo = len(w._undo_stack)
        w.set_pitch_preview(11)
        self.assertTrue(w._begin_transform('G'))
        self.assertEqual(w._pitch_deg, 0)
        self.assertFalse(w.pitch_timer.isActive())
        for key, matrix in original.items():
            np.testing.assert_allclose(self.matrices(w)[key], matrix, atol=1e-12)
        w._apply_transform({'mode': 'G', 'translation': [.2, .3, -.4]})
        self.assertEqual(self.trs(w), self.neutral_trs)
        self.assertNotEqual(w.pivot_settings, pivot)
        w.preview_viewport.finish_transform(False)
        self.assertEqual(w.pivot_settings, pivot)
        self.assertEqual(w._pitch_deg, 11)
        self.assertTrue(w.pitch_timer.isActive())
        self.assertFalse(w.undo())
        self.assertEqual(len(w._undo_stack), stage_one_undo)
        self.assertTrue(w._begin_transform('G'))
        w._apply_transform({'mode': 'G', 'translation': [0, .5, 0]})
        w.preview_viewport.finish_transform(True)
        self.assertTrue(w.undo())
        self.assertEqual(w.pivot_settings, pivot)
        self.assertFalse(w.undo())
        self.assertEqual(self.trs(w), self.neutral_trs)

    def test_turret_and_hidden_yaw_formula_carries_all_guns_without_TRS_changes(self):
        for turret in (False, True):
            with self.subTest(turret=turret):
                w = self.make(turret=turret, stage=6)
                gun = w._role_instance('gun')
                clone = w._add_instance('gun', gun['part'], position=[.8, .1, -.2], rotation_deg=[4, 5, 6], scale=[.8, 1.1, 1.2])
                w._import_instance(clone); w._update_viewport(reframe=False)
                before = self.matrices(w)
                trs = self.trs(w)
                setting = w.pivot_settings['turret']
                self.assertEqual(setting['hidden'], not turret)
                if not turret:
                    self.assertIsNone(setting['instance_id'])
                    self.assertEqual(w.pivot_marker_id(), 'pivot:turret:hidden')
                    np.testing.assert_allclose(setting['world_position'], w._offsets['turret'])
                    self.assertFalse(np.allclose(setting['world_position'], w._instance_world_position(gun)))
                w.set_yaw_preview(-10)
                w.turret_pivot_spins[0].setValue(setting['world_position'][0] + .3)
                self.assertEqual(w._yaw_deg, 0)
                self.assertFalse(w.turret_timer.isActive())
                for key, matrix in before.items():
                    np.testing.assert_allclose(self.matrices(w)[key], matrix, atol=1e-12)
                w.turret_pivot_spins[0].editingFinished.emit()
                self.assertTrue(w.turret_timer.isActive())
                self.assertEqual(w._yaw_deg, -10)
                for item in w.preview_viewport.items:
                    if item.get('pivot_marker'):
                        continue
                    expected = yaw_rotation(w._pivot_position('turret'), -10) @ before[item['id']] if item['role'] in ('gun', 'turret') else before[item['id']]
                    np.testing.assert_allclose(item['matrix'], expected, atol=1e-12)
                self.assertEqual(self.trs(w), trs)
                w.reject()

    def test_navigation_preserves_pivots_limits_and_finish_returns_neutral_TRS(self):
        w = self.make()
        w.elev_slider.setValue(145); w.depress_slider.setValue(35)
        w.pivot_spins[0].setValue(.4); w.pivot_spins[0].editingFinished.emit()
        w.previous_step(); w.next_step()
        self.assertEqual(w.pitch_limits, {'max_pitch': 14.5, 'min_pitch': -3.5})
        self.assertAlmostEqual(w.pivot_settings['gun']['world_position'][0], .4)
        w.next_step()
        w.left_slider.setValue(120); w.right_slider.setValue(310)
        self.assertEqual((w.yaw_slider.minimum(), w.yaw_slider.maximum()), (-120, 310))
        w.yaw_slider.setValue(-100)
        self.assertEqual(w._yaw_deg, -10)
        self.assertEqual(w.yaw_slider.value(), -100)
        w.turret_pivot_spins[2].setValue(.7); w.turret_pivot_spins[2].editingFinished.emit()
        pivots = w.pivot_settings
        json.dumps(pivots)
        w.previous_step(); w.next_step()
        self.assertEqual(w.pivot_settings, pivots)
        self.assertEqual(w.turret_limits, {'full_rotation': False, 'yaw_min': -12., 'yaw_max': 31., 'rotation_speed': 30.0})
        w._pending_candidate = w._chosen['gun']; w._candidate_timer.start()
        self.assertTrue(w.finish())
        self.assertFalse(w._candidate_timer.isActive())
        self.assertFalse(w.pitch_timer.isActive()); self.assertFalse(w.turret_timer.isActive())
        self.assertIsNone(w._pending_candidate)
        self.assertEqual(self.trs(w), self.neutral_trs)
        for inst in w.assembly_instances:
            if inst['role'] in ('gun', 'turret'):
                self.assertEqual(inst['pivot_world_position'], pivots[inst['role']]['world_position'])
        self.assertEqual(w._pitch_deg, 0); self.assertEqual(w._yaw_deg, 0)

    def test_animation_ticks_do_not_import_frame_or_scan_bounds_even_when_angle_zero(self):
        w = self.make(stage=6)
        identities = [(id(item), id(item.get('positions'))) for item in w.preview_viewport.items]
        with patch.object(w, '_update_viewport', side_effect=AssertionError('rebuild')), \
             patch.object(w, '_import_instance', side_effect=AssertionError('import')), \
             patch.object(w.preview_viewport, 'frame_all', side_effect=AssertionError('bounds scan')):
            w.set_yaw_preview(12)
            w.set_yaw_preview(0)
            for _ in range(8):
                w._advance_turret()
        self.assertEqual(identities, [(id(item), id(item.get('positions'))) for item in w.preview_viewport.items])

    def test_viewport_optin_filters_geometry_and_background_without_affecting_default(self):
        v = Viewport()
        self.addCleanup(v.close)
        self.assertFalse(v.selection_locked)
        self.assertIsNone(v.selectable_ids)
        self.assertTrue(v.is_selectable('model'))
        v.selection_locked = True; v.selectable_ids = {'pivot:gun:g'}
        v.items = [{'id': 'model', 'matrix': np.eye(4), 'visible': True, 'empty': False},
                   {'id': 'pivot:gun:g', 'matrix': np.eye(4), 'empty': True, 'pivot_axes': ['X']}]
        picked = []; cleared = []
        v.picked.connect(picked.append); v.selection_cleared.connect(lambda: cleared.append(True))
        with patch.object(v, 'makeCurrent'), patch.object(v, 'doneCurrent'), patch.object(v, '_camera'), \
             patch('tank_workshop.viewport.glGetDoublev', return_value=np.eye(4)), \
             patch('tank_workshop.viewport.glGetIntegerv', return_value=[0, 0, 640, 480]), \
             patch('OpenGL.GLU.gluUnProject', side_effect=lambda x, y, z, *a: [x, y, z]), \
             patch('tank_workshop.viewport.gluProject', side_effect=lambda x, y, z, *a: [x, v.height()-y, .5]):
            # The model has no positions/indices on purpose: locked picking must skip it before mesh access.
            v.pick_at(999, 999)
            self.assertEqual(cleared, [])
            v.pick_at(0, 0)
            self.assertEqual(picked, ['pivot:gun:g'])
            v.selection_locked = False; v.items = []
            v.pick_at(999, 999)
            self.assertEqual(cleared, [True])
        self.assertTrue(v.is_selectable('model'))

    def test_reject_cancels_candidate_import(self):
        w = self.make()
        w._pending_candidate = w._chosen['gun']; w._candidate_timer.start()
        w.reject()
        self.assertFalse(w._candidate_timer.isActive())
        self.assertIsNone(w._pending_candidate)
        with patch.object(w, 'choose', side_effect=AssertionError('post-close import')):
            w._flush_candidate()


if __name__ == '__main__':
    unittest.main()
