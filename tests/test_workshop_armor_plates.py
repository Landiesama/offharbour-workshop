"""Planar collision plate grouping, cached outlines and editor transactions."""
import copy
import json
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication
from tank_workshop.armor_editor import (
    ArmorEditorDialog, PLATE_PURPLE, SPECIAL_MODULE_COLOR,
    armor_color, build_plate_metadata, normalize_surfaces,
    plate_boundary_indices, plate_color, hit_surface_color, ray_pick,
)
from tank_workshop.core import Scene
from tank_workshop.hit_categories import classify_hit_surface, hit_behavior


def quad(sid='native-body', **updates):
    result = dict(id=sid, name='Hull / s_armor_1',
                  positions=[[0., 0., 0.], [1., 0., 0.], [1., 1., 0.], [0., 1., 0.]],
                  indices=[[0, 1, 2], [0, 2, 3]], material_ids=[7, 7],
                  thickness=[80., 80.], armor_types=['armor', 'armor'],
                  matrix=np.eye(4), provenance='havok', source='collision.hkx',
                  role='hull', shape_name='s_armor_1', body_item=123, body_ordinal=2,
                  instance_id='hull-instance', native_metadata={'keep': [1, 2]})
    result.update(updates)
    return result


class PlateGeometryTests(unittest.TestCase):
    def test_quad_is_one_plate_four_edges_no_diagonal(self):
        s = normalize_surfaces([quad()])[0]
        self.assertEqual(s['plate_ids'], ['native-body:plate-0'] * 2)
        edges, owners = plate_boundary_indices(s)
        self.assertEqual(set(map(tuple, edges)), {(0, 1), (1, 2), (2, 3), (0, 3)})
        self.assertEqual(len(owners), 4)
        self.assertTrue(all(value == ('native-body:plate-0',) for value in owners))

    def test_native_compressed_section_seams_use_shared_collision_coordinates(self):
        original_positions = [[0, 0, 0], [1, 0, 0], [1, 1, 0],
                              [0, 0, 0], [1, 1, 0], [0, 1, 0]]
        s = normalize_surfaces([quad(positions=original_positions, indices=[[0, 1, 2], [3, 4, 5]])])[0]
        self.assertEqual(len(set(s['plate_ids'])), 1)
        edges, _ = plate_boundary_indices(s)
        self.assertEqual(len(edges), 4)
        np.testing.assert_allclose(s['positions'], original_positions)
        np.testing.assert_array_equal(s['indices'], [[0, 1, 2], [3, 4, 5]])

    def test_fold_and_disconnected_faces_are_separate_within_same_body(self):
        folded = quad(positions=[[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 1]])
        self.assertEqual(len(set(normalize_surfaces([folded])[0]['plate_ids'])), 2)
        disconnected = quad(positions=[[0, 0, 0], [1, 0, 0], [0, 1, 0],
                                       [2, 0, 0], [3, 0, 0], [2, 1, 0]],
                            indices=[[0, 1, 2], [3, 4, 5]])
        self.assertEqual(len(set(normalize_surfaces([disconnected])[0]['plate_ids'])), 2)

    def test_material_type_and_thickness_boundaries_remain_outlined(self):
        for changes in ({'material_ids': [7, 8]}, {'armor_types': ['armor', 'spaced']},
                        {'thickness': [80, 81]}):
            with self.subTest(changes=changes):
                s = normalize_surfaces([quad(**changes)])[0]
                self.assertEqual(len(set(s['plate_ids'])), 2)
                edges, _ = plate_boundary_indices(s)
                self.assertEqual(len(edges), 5)
                self.assertIn((0, 2), set(map(tuple, edges)))

    def test_plane_tolerance_uses_world_transform_and_scale(self):
        positions = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0.00005]]
        local = normalize_surfaces([quad(positions=positions)])[0]
        self.assertEqual(len(set(local['plate_ids'])), 1)
        matrix = np.diag([2., 3., 10., 1.]); matrix[:3, 3] = [30, -5, 8]
        scaled = normalize_surfaces([quad(positions=positions, matrix=matrix)])[0]
        self.assertEqual(len(set(scaled['plate_ids'])), 2)

    def test_angle_threshold_applies_even_when_plane_distances_are_small(self):
        # Tiny geometry keeps plane distances below 1e-4 while the fold is 90 degrees.
        s = normalize_surfaces([quad(positions=[[0, 0, 0], [1e-5, 0, 0],
                                                [1e-5, 1e-5, 0], [1e-5, 1e-5, 1e-5]])])[0]
        self.assertEqual(len(set(s['plate_ids'])), 2)

    def test_native_body_identity_does_not_merge_coplanar_surfaces(self):
        surfaces = normalize_surfaces([quad('body-a'), quad('body-b')])
        self.assertTrue(set(surfaces[0]['plate_ids']).isdisjoint(surfaces[1]['plate_ids']))
        self.assertEqual(surfaces[0]['body_item'], 123)
        self.assertEqual(surfaces[0]['native_metadata'], {'keep': [1, 2]})

    def test_uniform_fill_has_green_thin_purple_thick_and_gray_unknown(self):
        self.assertEqual(plate_color(0), (0., 1., 0.))
        self.assertEqual(plate_color(500), PLATE_PURPLE)
        self.assertEqual(plate_color(2000), PLATE_PURPLE)
        self.assertGreater(PLATE_PURPLE[2], PLATE_PURPLE[0])
        self.assertGreater(PLATE_PURPLE[0], PLATE_PURPLE[1])
        for unknown in (None, -1, float('nan'), float('inf'), 'unknown'):
            self.assertEqual(plate_color(unknown), armor_color(None))
        # Historical absolute-color API remains available to other callers.
        self.assertEqual(armor_color(500), (1., 0., 1.))

    def test_external_module_alias_keeps_existing_native_classification(self):
        self.assertEqual(hit_behavior('外部模块'), hit_behavior('special_module'))
        self.assertEqual(normalize_surfaces([quad(armor_types=['外部模块'] * 2)])[0]['armor_types'],
                         ['special_module'] * 2)
        native = quad(role='gun', shape_name='s_gun', armor_types=['armor'] * 2)
        self.assertEqual(classify_hit_surface(native)['category'], 'special_module')
        native['shape_name'] = 's_armor_1'
        self.assertEqual(classify_hit_surface(native)['category'], 'armor')


class PlateEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_plate_picking_ctrl_toggle_and_triangle_mode(self):
        d = ArmorEditorDialog(None, Scene(), [quad(), quad('other')])
        d.toggle_mode()
        self.assertEqual(d.selection_mode_combo.currentText(), '按装甲板')
        hit = ray_pick(d.surfaces, [.75, .25, 5], [0, 0, -1])
        d.select_face(hit[:2])
        self.assertEqual(d.selected_faces, {('native-body', 0), ('native-body', 1)})
        d.select_face(('other', 0), True)
        self.assertEqual(len(d.selected_faces), 4)
        d.select_face(('native-body', 1), True)
        self.assertEqual(d.selected_faces, {('other', 0), ('other', 1)})
        d.selection_mode_combo.setCurrentIndex(1)
        d.select_face(('native-body', 1))
        self.assertEqual(d.selected_faces, {('native-body', 1)})
        self.assertEqual(d.selection_mode_combo.currentText(), '按三角面')
        self.assertEqual(len(d.viewport._plate_buffers['native-body']['selected']), 3)
        d.thickness_spin.setValue(125); d.apply_selected()
        self.assertEqual(d.surfaces[0]['thickness'], [80., 125.])
        self.assertEqual(d.overrides['native-body'], {'1': {'thickness': 125., 'armor_type': 'armor'}})
        d.close()

    def test_three_categories_have_distinct_fills_and_keep_all_outlines(self):
        d = ArmorEditorDialog(None, Scene(), [quad(), quad('spaced', armor_types=['spaced'] * 2),
                                               quad('module', armor_types=['special_module'] * 2)])
        for s in d.surfaces:
            np.testing.assert_allclose(d.viewport._face_buffers[s['id']][1][0], hit_surface_color(80,s['armor_types'][0]))
            cache = d.viewport._plate_buffers[s['id']]
            self.assertEqual(len(cache['edges']), 4)
            self.assertEqual(sum(value.size for value in cache['by_kind'].values()), 8)
        np.testing.assert_allclose(d.viewport._face_buffers['module'][1][0], SPECIAL_MODULE_COLOR)
        self.assertFalse(np.allclose(plate_color(80), SPECIAL_MODULE_COLOR))
        d.close()

    def test_outline_cache_built_once_per_load_not_edit_or_draw(self):
        import tank_workshop.armor_editor as editor
        with patch.object(editor, 'plate_boundary_indices', wraps=plate_boundary_indices) as boundary:
            d = ArmorEditorDialog(None, Scene(), [quad()])
            self.assertEqual(boundary.call_count, 1)
            edges = d.viewport._plate_buffers['native-body']['edges']
            d.select_face(('native-body', 0)); d.thickness_spin.setValue(500); d.apply_selected()
            self.assertIs(d.viewport._plate_buffers['native-body']['edges'], edges)
            with patch.object(editor, 'gl') as gl:
                d.viewport._draw(d.surfaces[0]); d.viewport._draw(d.surfaces[0])
                self.assertFalse(gl.glBegin.called)
                self.assertTrue(gl.glDrawElements.called)
            self.assertEqual(boundary.call_count, 1)
            d.close()

    def test_plate_edit_saves_each_triangle_and_preserves_all_native_metadata(self):
        scene = Scene(); scene.settings = {'unrelated': {'keep': True}}
        original = quad()
        d = ArmorEditorDialog(None, scene, [original])
        plate_ids = list(d.surfaces[0]['plate_ids'])
        d.select_face(('native-body', 0)); d.thickness_spin.setValue(500)
        d.armor_type_combo.setCurrentIndex(d.armor_type_combo.findData('spaced'))
        d.apply_selected()
        self.assertEqual(d.surfaces[0]['plate_ids'], plate_ids)
        self.assertEqual(d.surfaces[0]['thickness'], [500., 500.])
        self.assertTrue(all(not item['vehicle_hp_damage'] for item in d.surfaces[0]['face_behaviors']))
        d.accept()
        saved = json.loads(json.dumps(scene.settings, allow_nan=False))
        s = saved['armor_surfaces'][0]
        self.assertEqual(s['plate_ids'], plate_ids)
        for key in ('body_item', 'body_ordinal', 'instance_id', 'native_metadata', 'material_ids', 'shape_name'):
            self.assertEqual(s[key], original[key])
        self.assertEqual(saved['armor_design']['overrides']['native-body'], {
            '0': {'thickness': 500., 'armor_type': 'spaced'},
            '1': {'thickness': 500., 'armor_type': 'spaced'}})
        self.assertEqual(saved['unrelated'], {'keep': True})
        scene.settings = saved
        again = ArmorEditorDialog(None, scene)
        self.assertFalse(again.dirty)
        self.assertEqual(again.surfaces[0]['plate_ids'], plate_ids)
        again.close()

    def test_adjacent_original_plates_do_not_merge_after_edit(self):
        d = ArmorEditorDialog(None, Scene(), [quad(thickness=[50., 80.])])
        ids = list(d.surfaces[0]['plate_ids'])
        for face in (0, 1):
            d.select_face(('native-body', face)); d.thickness_spin.setValue(100); d.apply_selected()
        self.assertEqual(d.surfaces[0]['plate_ids'], ids)
        self.assertEqual(len(d.viewport._plate_buffers['native-body']['edges']), 5)
        d.select_face(('native-body', 0))
        self.assertEqual(d.selected_faces, {('native-body', 0)})
        d.close()

    def test_labels_save_gate_and_cancel_are_transactional(self):
        scene = Scene(); before = copy.deepcopy(scene.settings)
        d = ArmorEditorDialog(None, scene, [quad()])
        self.assertEqual([d.armor_type_combo.itemText(i) for i in range(3)],
                         ['装甲（扣血）', '间隙装甲（不扣血）', '外部模块（不扣血）'])
        self.assertEqual([d.armor_type_combo.itemData(i) for i in range(3)],
                         ['armor', 'spaced', 'special_module'])
        d.toggle_mode()
        d.select_face(('native-body', 0))
        for label in ('实例:', '来源:', '板id:', '厚度:', '类型:'):
            self.assertIn(label, d.selection_label.text())
        self.assertIn('工程保存未导出', d.save_status_label.text())
        d.thickness_spin.setValue(250); d.apply_selected(); d.reject()
        self.assertEqual(scene.settings, before)


if __name__ == '__main__':
    unittest.main()
