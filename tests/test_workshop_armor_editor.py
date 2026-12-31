"""CPU picking/color plus Qt widget transaction tests; no GL rendering required."""
import copy
import json
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
import numpy as np
from PySide6.QtWidgets import QApplication, QDialog
from tank_workshop.armor_editor import ArmorEditorDialog, armor_color, plate_color, hit_surface_color, normalize_surfaces, ray_pick
from tank_workshop.core import Scene


def surface(sid='hull', z=0., **kwargs):
    result = dict(id=sid, name='Hull', positions=np.array([[-1., -1., z], [1., -1., z], [0., 1., z]]),
                  indices=np.array([[0, 1, 2]]), material_ids=[7], thickness=[None],
                  armor_types=['armor'], matrix=np.eye(4), provenance='havok', source='native.hkx')
    result.update(kwargs)
    return result


class ArmorPureTests(unittest.TestCase):
    def test_color_absolute_stops_clamp_and_unknown(self):
        self.assertEqual(armor_color(0), (0., 1., 0.))
        self.assertEqual(armor_color(150), (1., 1., 0.))
        self.assertEqual(armor_color(225), (1., .5, 0.))
        self.assertEqual(armor_color(300), (1., 0., 0.))
        self.assertEqual(armor_color(500), (1., 0., 1.))
        self.assertEqual(armor_color(2000), armor_color(500))
        self.assertNotEqual(armor_color(None), armor_color(0))
        for unknown in [float('nan'), float('inf'), -1, 'unknown']:
            self.assertEqual(armor_color(unknown), armor_color(None))
        colors = np.array([armor_color(i) for i in range(501)])
        self.assertTrue(np.all(np.diff(colors[:151, 0]) >= 0))
        self.assertTrue(np.all(np.diff(colors[150:301, 1]) <= 0))
        self.assertTrue(np.all(np.diff(colors[300:, 2]) >= 0))

    def test_relative_range_uses_actual_vehicle_extremes(self):
        from tank_workshop.armor_editor import armor_color_range,relative_armor_color
        low,high=armor_color_range([surface(thickness=[20]),surface('thick',thickness=[270])])
        self.assertEqual((low,high),(20.,270.))
        self.assertEqual(relative_armor_color(20,low,high),(0.,1.,0.))
        self.assertEqual(relative_armor_color(270,low,high),(1.,0.,1.))
        self.assertEqual(relative_armor_color(None,low,high),armor_color(None))

    def test_nearest_surface_not_first_in_list(self):
        surfaces = [surface('back', z=-2), surface('front', z=1)]
        self.assertEqual(ray_pick(surfaces, [0, 0, 5], [0, 0, -10]), ('front', 0, 4.))
        self.assertEqual(ray_pick(list(reversed(surfaces)), [0, 0, 5], [0, 0, -1]), ('front', 0, 4.))

    def test_transformed_scaled_depth(self):
        matrix = np.diag([2., 3., .5, 1.]); matrix[:3, 3] = [4., 0., 2.]
        surfaces = [surface('transformed', matrix4x4=matrix)]
        surfaces[0].pop('matrix')
        self.assertEqual(ray_pick(surfaces, [4, 0, 10], [0, 0, -1]), ('transformed', 0, 8.))
        self.assertIsNone(ray_pick(surfaces, [0, 0, 10], [0, 0, -1]))

    def test_hidden_backface_degenerate_and_misses(self):
        surfaces = [surface('hidden', 2, visible=False), surface('visible')]
        self.assertEqual(ray_pick(surfaces, [0, 0, 5], [0, 0, -1]), ('visible', 0, 5.))
        self.assertEqual(ray_pick(surfaces, [0, 0, -5], [0, 0, 1]), ('visible', 0, 5.))
        self.assertIsNone(ray_pick(surfaces, [0, 0, 5], [0, 0, 1]))
        self.assertIsNone(ray_pick(surfaces, [0, 0, 5], [0, 0, 0]))
        self.assertIsNone(ray_pick([surface(indices=[[0, 0, 0]])], [0, 0, 5], [0, 0, -1]))

    def test_nearest_triangle_within_surface(self):
        s = surface(positions=[[-1,-1,0],[1,-1,0],[0,1,0],[-1,-1,2],[1,-1,2],[0,1,2]], indices=[[0,1,2],[3,4,5]])
        self.assertEqual(ray_pick([s], [0, 0, 5], [0, 0, -1]), ('hull', 1, 3.))

    def test_normalize_validation_and_no_invented_provenance(self):
        s = surface(); del s['provenance']; del s['thickness']; del s['armor_types']
        values = normalize_surfaces([s])
        self.assertEqual(values[0]['provenance'], 'unknown')
        self.assertEqual(values[0]['thickness'], [None])
        self.assertEqual(values[0]['material_ids'], [7])
        for bad in [surface(indices=[[0, 1, 8]]), surface(thickness=[-1]), surface(material_ids=[]), surface(indices=[[0., 1., 1.5]])]:
            with self.assertRaises(ValueError):
                normalize_surfaces([bad])
        with self.assertRaises(ValueError):
            normalize_surfaces([surface(), surface()])


class ArmorDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_apply_multiselect_cancel_is_transactional(self):
        scene = Scene(); scene.settings = {'keep': {'value': 1}, 'workflow_stage': 'assembly'}
        before = copy.deepcopy(scene.settings)
        original = [surface(), surface('turret', z=2)]
        dialog = ArmorEditorDialog(None, scene, original)
        self.assertFalse(dialog.has_changes())
        dialog.select_face(('hull', 0)); dialog.select_face(('turret', 0), True)
        dialog.thickness_spin.setValue(175.5); dialog.armor_type_combo.setCurrentIndex(1)
        dialog.apply_selected()
        self.assertTrue(dialog.dirty)
        self.assertTrue(all(s['thickness'] == [175.5] for s in dialog.surfaces))
        self.assertEqual(original[0]['thickness'], [None])
        self.assertEqual(dialog.surfaces[0]['material_ids'], [7])
        np.testing.assert_allclose(dialog.viewport._face_buffers['hull'][1][0], hit_surface_color(175.5,'spaced'))
        self.assertEqual(scene.settings, before)
        dialog.reject()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)
        self.assertEqual(scene.settings, before)

    def test_save_json_roundtrip_and_original_material(self):
        scene = Scene(); scene.settings['keep'] = 17
        dialog = ArmorEditorDialog(None, scene, [surface()])
        dialog.select_face(('hull', 0)); dialog.thickness_spin.setValue(2000)
        dialog.armor_type_combo.setCurrentIndex(1); dialog.apply_selected(); dialog.accept()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        saved = json.loads(json.dumps(scene.settings, allow_nan=False))
        self.assertEqual(saved['workflow_stage'], 'armor')
        self.assertEqual(saved['keep'], 17)
        self.assertEqual(saved['armor_surfaces'][0]['material_ids'], [7])
        self.assertEqual(saved['armor_surfaces'][0]['positions'][0], [-1., -1., 0.])
        self.assertEqual(saved['armor_design']['overrides']['hull']['0'], {'thickness': 2000., 'armor_type': 'spaced'})
        scene.settings = saved
        reopened = ArmorEditorDialog(None, scene)
        self.assertEqual(reopened.surfaces[0]['thickness'], [2000.])
        self.assertEqual(reopened.surfaces[0]['armor_types'], ['spaced'])
        self.assertFalse(reopened.has_changes())
        reopened.select_face(('hull', 0)); reopened.thickness_spin.setValue(100); reopened.apply_selected()
        reopened.reset_draft()
        self.assertEqual(reopened.surfaces[0]['thickness'], [2000.])
        self.assertFalse(reopened.has_changes())

    def test_loader_signals_empty_no_appearance_fallback(self):
        scene = Scene(); scene.add_empty('Visible appearance is not Havok')
        dialog = ArmorEditorDialog(None, scene)
        self.assertEqual(dialog.surfaces, [])
        self.assertIn('无碰撞几何', dialog.status_label.text())
        received = []
        dialog.native_load_requested.connect(lambda: received.append('native'))
        dialog.obj_import_requested.connect(lambda: received.append('obj'))
        dialog.native_button.click(); dialog.obj_button.click()
        self.assertEqual(received, ['native', 'obj'])
        dialog.set_surfaces([surface(provenance='collision_obj')])
        self.assertEqual(scene.settings, {})
        self.assertFalse(dialog.apply_button.isEnabled())
        dialog.select_face(('hull', 0)); dialog.select_face(('hull', 0), True)
        self.assertEqual(dialog.selected_faces, set())
        dialog.select_face(('missing', 0))
        self.assertEqual(dialog.selected_faces, set())

    def test_many_surfaces_have_compact_summary_and_full_tooltip(self):
        surfaces = [surface(f'body-{i}', name=f'Collision body {i}',
                            provenance='havok' if i < 30 else 'collision_obj',
                            source=f'very/long/native/collision/path/body-{i}.hkx',
                            thickness=[100 if i < 10 else None]) for i in range(37)]
        dialog = ArmorEditorDialog(None, Scene(), surfaces)
        text = dialog.status_label.text()
        self.assertLessEqual(len(text.splitlines()), 10)
        self.assertIn('碰撞体 37 · 三角面 37', text)
        self.assertIn('Havok 30 / OBJ 7 / 其他 0', text)
        self.assertIn('厚度已知 10 / 未知 27', text)
        self.assertEqual(len(dialog.status_label.toolTip().splitlines()), 37)
        self.assertIn('body-36.hkx', dialog.status_label.toolTip())
        self.assertNotIn('body-36.hkx', text)
        dialog.select_face(('body-36', 0)); dialog.thickness_spin.setValue(75); dialog.apply_selected()
        self.assertIn('厚度已知 11 / 未知 26', dialog.status_label.text())

    def test_reset_clears_stale_selection_and_restores_summary(self):
        dialog = ArmorEditorDialog(None, Scene(), [surface()])
        dialog.toggle_mode()
        dialog.select_face(('hull', 0)); dialog.thickness_spin.setValue(120); dialog.apply_selected()
        # Even a stale reference introduced while replacing geometry is discarded.
        dialog.selected_faces.add(('old-body', 999))
        dialog._active_face = ('old-body', 999)
        dialog.reset_draft()
        self.assertEqual(dialog.selected_faces, set())
        self.assertIs(dialog.viewport.face_selection, dialog.selected_faces)
        self.assertIsNone(dialog._active_face)
        self.assertFalse(dialog.apply_button.isEnabled())
        self.assertEqual(dialog.selection_label.text(), '尚未选面')
        self.assertIn('厚度已知 0 / 未知 1', dialog.status_label.text())
        self.assertFalse(dialog.has_changes())
        dialog.select_face(('hull', 0))
        self.assertEqual(dialog.selected_faces, {('hull', 0)})

    def test_camera_ray_without_gl_context(self):
        dialog = ArmorEditorDialog(None, Scene(), [surface()])
        viewport = dialog.viewport
        viewport.center = np.zeros(3); viewport.yaw = 0; viewport.pitch = 0; viewport.distance = 5
        origin, direction = viewport.screen_ray(viewport.width()/2, viewport.height()/2)
        np.testing.assert_allclose(origin, [0, 0, 5])
        np.testing.assert_allclose(direction, [0, 0, -1])
        self.assertEqual(ray_pick(dialog.surfaces, origin, direction), ('hull', 0, 5.))
        viewport.ortho = True
        origin, direction = viewport.screen_ray(viewport.width()/2, viewport.height()/2)
        np.testing.assert_allclose(origin, [0, 0, 5])
        np.testing.assert_allclose(direction, [0, 0, -1])


if __name__ == '__main__':
    unittest.main()
