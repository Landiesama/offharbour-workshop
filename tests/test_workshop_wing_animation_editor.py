"""Focused fixed-wing UI playback, helper composition and shutdown contracts."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from copy import deepcopy
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea
from tank_workshop.core import Node, compose
from tank_workshop.fixed_wing_roll_editor import RollPivotDialog, run_roll_pivot_editor
from tests.test_workshop_fixed_wing_roll import Host, fixture


def animation_fixture():
    scene, body = fixture()
    root = scene.nodes[body].parent
    surfaces = {}
    for name, axis, channel, sign in (
            ('vehicle#aileron_l_test', 'X', 'roll', 1.),
            ('vehicle#aileron_r_test', 'X', 'roll', -1.),
            ('vehicle#elevator0_test', 'X', 'pitch', 1.),
            ('vehicle#elevator1_test', 'X', 'pitch', 1.),
            ('vehicle#rudder_test', 'Y', 'yaw', -1.)):
        pivot = scene.add_empty(name + ' hinge')
        pivot.parent = root; pivot.position = [len(surfaces) + 1., .5, -2.]
        pivot.rotation = [0., 0., 15.]
        pivot.settings['rotation_pivot'] = {'axes': [axis]}
        panel = Node(name, parent=pivot.uuid, mesh_id=scene.nodes[body].mesh_id,
                     position=[.5, 0., .1])
        scene.nodes[panel.uuid] = panel
        surfaces[panel.uuid] = dict(pivot=pivot.uuid, channel=channel, axis=axis, sign=sign)
    hinge = scene.add_empty('airbrake hinge')
    hinge.parent = root; hinge.position = [-2., 1., -3.]
    brake = Node('airbrake panel', parent=hinge.uuid, mesh_id=scene.nodes[body].mesh_id,
                 position=[.5, 0., 0.])
    scene.nodes[brake.uuid] = brake
    opened = deepcopy(hinge); opened.rotation = [0., 60., 0.]
    scene.settings['fixed_wing']['airbrake_animation'] = {
        'version': 2, 'tracks': [dict(node_id=hinge.uuid, parent_id=root,
                                    closed_local=compose(hinge).tolist(),
                                    open_local=compose(opened).tolist())]}
    return scene, body, surfaces, hinge.uuid, brake.uuid


class WingAnimationEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        scene, self.body, self.surfaces, self.brake_pivot, self.brake = animation_fixture()
        self.host = Host(scene)
        self.dialog = RollPivotDialog(self.host)

    def tearDown(self):
        self.dialog.reject(); self.dialog.deleteLater()
        self.host.deleteLater(); self.app.processEvents()

    def select_axis(self, axis):
        self.dialog.animation_mode.setCurrentIndex(self.dialog.animation_mode.findData(axis))

    def rendered_world(self, uid):
        return self.dialog.viewport.preview_transforms[uid] @ self.dialog.base_world[uid]

    def test_original_roll_controls_and_closed_airbrake_are_available(self):
        self.assertEqual(self.dialog.animation_axis, 'roll')
        self.assertEqual([self.dialog.animation_mode.itemData(i) for i in range(3)],
                         ['roll', 'pitch', 'yaw'])
        self.assertTrue(self.dialog.auto_button.isCheckable())
        self.assertIsInstance(self.dialog.side_scroll, QScrollArea)
        self.assertEqual(self.dialog.angle, 0.)
        self.assertEqual(self.dialog.airbrake_fraction, 0.)
        self.assertFalse(self.dialog.timer.isActive())
        self.assertFalse(self.dialog.airbrake_timer.isActive())
        for uid in self.dialog.base_world:
            np.testing.assert_allclose(self.rendered_world(uid), self.dialog.base_world[uid], atol=1e-12)
        self.dialog.auto_button.setChecked(True)
        self.dialog.zero_button.click()
        self.assertFalse(self.dialog.timer.isActive())
        self.assertEqual(self.dialog.angle, 0.)

    def test_percent_slider_and_fraction_api_have_distinct_units(self):
        self.dialog.set_airbrake_fraction(1)
        self.assertEqual(self.dialog.airbrake_fraction, 1.)
        self.assertEqual(self.dialog.airbrake_slider.value(), 100)
        self.dialog.airbrake_slider.setValue(1)
        self.assertEqual(self.dialog.airbrake_fraction, .01)
        self.dialog.set_airbrake_fraction(.375)
        self.assertEqual(self.dialog.airbrake_fraction, .375)
        self.assertEqual(self.dialog.airbrake_slider.value(), 38)
        self.dialog.set_airbrake_fraction(2.)
        self.assertEqual(self.dialog.airbrake_fraction, 1.)
        self.dialog.set_airbrake_fraction(-.5)
        self.assertEqual(self.dialog.airbrake_fraction, 0.)

    def test_axis_signs_pivot_and_normalized_surface_commands(self):
        vectors = {'roll': ([1., 0., 0.], [0., -1., 0.]),
                   'pitch': ([0., 0., 1.], [0., 1., 0.]),
                   'yaw': ([0., 0., 1.], [1., 0., 0.])}
        with patch('tank_workshop.fixed_wing_roll_editor.surface_preview_worlds', return_value={}) as helper:
            for axis, (before, after) in vectors.items():
                with self.subTest(axis=axis):
                    self.select_axis(axis)
                    pivot = np.asarray(self.dialog.pivot)
                    self.dialog.set_angle(90.)
                    matrix = self.dialog.attitude_matrix()
                    np.testing.assert_allclose((matrix @ np.r_[pivot, 1.])[:3], pivot, atol=1e-12)
                    np.testing.assert_allclose((matrix @ np.r_[pivot + before, 1.])[:3], pivot + after, atol=1e-12)
                    commands = dict(roll=0., pitch=0., yaw=0.); commands[axis] = 1.
                    helper.assert_called_with(self.host.scene, **commands)
                    self.dialog.set_angle(-50.)
                    commands[axis] = -1.; helper.assert_called_with(self.host.scene, **commands)
                    self.dialog.set_angle(0.)
                    helper.assert_called_with(self.host.scene, roll=0., pitch=0., yaw=0.)

    def test_bound_surfaces_follow_selected_axis_and_return_to_rest(self):
        for axis in ('roll', 'pitch', 'yaw'):
            with self.subTest(axis=axis):
                self.select_axis(axis); self.dialog.set_angle(15.)
                attitude_inverse = np.linalg.inv(self.dialog.attitude_matrix())
                for panel, binding in self.surfaces.items():
                    pivot = binding['pivot']
                    degrees = 12. * binding['sign'] if binding['channel'] == axis else 0.
                    rotation = [0., 0., 0.]; rotation['XYZ'.index(binding['axis'])] = degrees
                    expected_pivot = self.dialog.base_world[pivot] @ compose(Node('rotation', rotation=rotation))
                    expected_panel = expected_pivot @ compose(self.host.scene.nodes[panel])
                    np.testing.assert_allclose(attitude_inverse @ self.rendered_world(pivot), expected_pivot, atol=1e-12)
                    np.testing.assert_allclose(attitude_inverse @ self.rendered_world(panel), expected_panel, atol=1e-12)
                self.dialog.set_angle(0.)
                for panel in self.surfaces:
                    np.testing.assert_allclose(self.rendered_world(panel), self.dialog.base_world[panel], atol=1e-12)

    def test_absolute_world_overrides_precede_attitude_and_inverse_base(self):
        panel = next(iter(self.surfaces)); pivot = self.surfaces[panel]['pivot']
        deployed = {uid: world.copy() for uid, world in self.dialog.base_world.items()}
        deployed[self.body][1, 3] -= 4.
        surface_worlds = {pivot: compose(Node('surface pivot', position=[1., 3., -2.], rotation=[20., 5., 0.])),
                          panel: compose(Node('surface', position=[2., 4., -1.], rotation=[20., 0., 15.]))}
        brake_worlds = {self.brake_pivot: compose(Node('brake pivot', position=[-3., 2., 1.], rotation=[0., 40., 5.])),
                        self.brake: compose(Node('brake', position=[-2., 2., 1.], rotation=[0., 40., 5.]))}
        self.dialog.deployed_world = deployed
        with patch('tank_workshop.fixed_wing_roll_editor.surface_preview_worlds', return_value=surface_worlds), \
             patch('tank_workshop.fixed_wing_roll_editor.airbrake_preview_worlds', return_value=brake_worlds) as brake_helper:
            self.select_axis('yaw'); self.dialog.set_airbrake_fraction(.35); self.dialog.set_angle(25.)
            brake_helper.assert_called_with(self.host.scene, .35)
            worlds = dict(deployed); worlds.update(surface_worlds); worlds.update(brake_worlds)
            attitude = self.dialog.attitude_matrix()
            for uid, world in worlds.items():
                expected = attitude @ world @ np.linalg.inv(self.dialog.base_world[uid])
                np.testing.assert_allclose(self.dialog.viewport.preview_transforms[uid], expected, atol=1e-12)
                np.testing.assert_allclose(self.rendered_world(uid), attitude @ world, atol=1e-12)

    def test_airbrake_and_attitude_playback_pause_independently(self):
        self.dialog.auto_button.setChecked(True); self.dialog.airbrake_button.setChecked(True)
        self.dialog.airbrake_slider.setValue(50)
        self.assertTrue(self.dialog.timer.isActive())
        self.assertFalse(self.dialog.airbrake_timer.isActive())
        self.dialog.airbrake_button.setChecked(True)
        self.dialog.slider.setValue(2500)
        self.assertFalse(self.dialog.timer.isActive())
        self.assertTrue(self.dialog.airbrake_timer.isActive())
        self.dialog.airbrake_close_button.click()
        self.assertEqual(self.dialog.airbrake_fraction, 0.)
        self.assertFalse(self.dialog.airbrake_timer.isActive())

    def test_open_hold_close_resumes_current_fraction_and_closing_leg(self):
        self.dialog.set_airbrake_fraction(.4)
        self.dialog.airbrake_button.setChecked(True)
        self.assertAlmostEqual(self.dialog.airbrake_phase, .4)
        with patch.object(self.dialog, 'airbrake_clock') as clock:
            clock.elapsed.return_value = 200; self.dialog.animate_airbrake()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .6)
            self.dialog.airbrake_button.setChecked(False); self.dialog.airbrake_button.setChecked(True)
            self.assertAlmostEqual(self.dialog.airbrake_phase, .6)
            clock.elapsed.return_value = 600; self.dialog.animate_airbrake()
            self.assertEqual(self.dialog.airbrake_fraction, 1.)
            clock.elapsed.return_value = 1800; self.dialog.animate_airbrake()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .6)
            self.dialog.airbrake_button.setChecked(False); self.dialog.airbrake_button.setChecked(True)
            self.assertAlmostEqual(self.dialog.airbrake_phase, 2.4)
            clock.elapsed.return_value = 200; self.dialog.animate_airbrake()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .4)
            clock.elapsed.return_value = 600; self.dialog.animate_airbrake()
        self.assertEqual(self.dialog.airbrake_fraction, 0.)
        self.assertEqual(self.dialog.airbrake_position, 0.)
        self.assertFalse(self.dialog.airbrake_timer.isActive())
        self.assertFalse(self.dialog.airbrake_button.isChecked())

    def test_ctrl_button_and_keyboard_animate_while_held_then_close(self):
        self.dialog.auto_button.setChecked(True)
        self.dialog.airbrake_button.setChecked(True)
        with patch.object(self.dialog, 'airbrake_clock') as clock:
            QTest.mousePress(self.dialog.airbrake_ctrl, Qt.MouseButton.LeftButton)
            self.assertEqual(self.dialog.airbrake_fraction, 0.)
            self.assertTrue(self.dialog.airbrake_timer.isActive())
            self.assertFalse(self.dialog.airbrake_button.isChecked())
            self.assertTrue(self.dialog.timer.isActive())
            clock.elapsed.return_value = 500; self.dialog.animate_airbrake()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .5)
            clock.elapsed.return_value = 1000; self.dialog.animate_airbrake()
            self.assertEqual(self.dialog.airbrake_fraction, 1.)
            self.assertFalse(self.dialog.airbrake_timer.isActive())
            QTest.mouseRelease(self.dialog.airbrake_ctrl, Qt.MouseButton.LeftButton)
            self.assertEqual(self.dialog.airbrake_fraction, 1.)
            self.assertTrue(self.dialog.airbrake_timer.isActive())
            clock.elapsed.return_value = 250; self.dialog.animate_airbrake()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .75)
            clock.elapsed.return_value = 1000; self.dialog.animate_airbrake()
            self.assertEqual(self.dialog.airbrake_fraction, 0.)
            self.assertFalse(self.dialog.airbrake_timer.isActive())
            QTest.keyPress(self.dialog, Qt.Key.Key_Control)
            clock.elapsed.return_value = 400; self.dialog.animate_airbrake()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .4)
            QTest.keyRelease(self.dialog, Qt.Key.Key_Control)
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .4)
            clock.elapsed.return_value = 200; self.dialog.animate_airbrake()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .2)
            clock.elapsed.return_value = 400; self.dialog.animate_airbrake()
            self.assertEqual(self.dialog.airbrake_fraction, 0.)
        self.assertFalse(self.dialog.airbrake_timer.isActive())
        self.assertTrue(self.dialog.timer.isActive())

    def test_ctrl_reverses_from_current_fraction_without_jumping(self):
        self.dialog.set_airbrake_fraction(.3, pause=True)
        with patch.object(self.dialog, 'airbrake_clock') as clock:
            self.dialog.begin_ctrl_preview()
            clock.elapsed.return_value = 300; self.dialog.animate_airbrake()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .6)
            self.dialog.end_ctrl_preview()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .6)
            clock.elapsed.return_value = 200; self.dialog.animate_airbrake()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .4)
            self.dialog.begin_ctrl_preview()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .4)
            clock.elapsed.return_value = 300; self.dialog.animate_airbrake()
            self.assertAlmostEqual(self.dialog.airbrake_fraction, .7)
            clock.elapsed.return_value = 700; self.dialog.animate_airbrake()
            self.assertEqual(self.dialog.airbrake_fraction, 1.)
        self.assertFalse(self.dialog.airbrake_timer.isActive())
        self.assertTrue(self.dialog._ctrl_preview_active)

    def test_manual_slider_pauses_ctrl_target_and_cycle_resumes_fraction(self):
        self.dialog.begin_ctrl_preview()
        self.assertEqual(self.dialog.airbrake_target, 1.)
        self.dialog.airbrake_slider.setValue(65)
        self.assertEqual(self.dialog.airbrake_fraction, .65)
        self.assertFalse(self.dialog.airbrake_timer.isActive())
        self.assertIsNone(self.dialog.airbrake_target)
        self.dialog.airbrake_button.setChecked(True)
        self.assertTrue(self.dialog.airbrake_timer.isActive())
        self.assertIsNone(self.dialog.airbrake_target)
        self.assertEqual(self.dialog.airbrake_phase, .65)

    def test_stop_save_and_close_cancel_ctrl_without_starting_return_timer(self):
        for stop in (self.dialog.stop_previews, self.dialog.save_action.trigger,
                     self.dialog.save_project, self.dialog.reject, self.dialog.close):
            with self.subTest(stop=stop):
                self.dialog.set_airbrake_fraction(.4, pause=True)
                self.dialog.auto_button.setChecked(True); self.dialog.begin_ctrl_preview()
                self.assertTrue(self.dialog.airbrake_timer.isActive())
                with patch.object(self.dialog.airbrake_timer, 'start') as start:
                    stop(); self.dialog.end_ctrl_preview()
                    start.assert_not_called()
                self.assertFalse(self.dialog.timer.isActive())
                self.assertFalse(self.dialog.airbrake_timer.isActive())
                self.assertIsNone(self.dialog.airbrake_target)
                self.assertFalse(self.dialog._ctrl_preview_active)

    def test_pitch_and_yaw_auto_presets_are_bounded_and_directional(self):
        self.dialog.speed_spin.setValue(25.)
        for axis, direction, peak in (('pitch', 0, 25.), ('yaw', 1, -25.)):
            with self.subTest(axis=axis):
                self.select_axis(axis); self.dialog.direction.setCurrentIndex(direction)
                self.dialog.auto_button.setChecked(True)
                with patch.object(self.dialog, 'clock') as clock:
                    clock.elapsed.return_value = 1000; self.dialog.animate()
                    self.assertAlmostEqual(self.dialog.angle, peak)
                    clock.elapsed.return_value = 3000; self.dialog.animate()
                    self.assertAlmostEqual(self.dialog.angle, -peak)
                self.dialog.pause()

    def test_save_action_guard_and_close_stop_both_timers(self):
        for stop in (self.dialog.save_action.trigger, self.dialog.save_project,
                     self.dialog.reject, self.dialog.close):
            with self.subTest(stop=stop):
                self.dialog.auto_button.setChecked(True); self.dialog.airbrake_button.setChecked(True)
                stop()
                self.assertFalse(self.dialog.timer.isActive())
                self.assertFalse(self.dialog.airbrake_timer.isActive())
                self.assertFalse(self.dialog.auto_button.isChecked())
                self.assertFalse(self.dialog.airbrake_button.isChecked())
        with patch.object(self.host, 'guard', return_value=False):
            self.dialog.auto_button.setChecked(True); self.dialog.airbrake_button.setChecked(True)
            self.assertFalse(self.dialog.guarded_save())
            self.assertFalse(self.dialog.timer.isActive())
            self.assertFalse(self.dialog.airbrake_timer.isActive())

    def test_auto_play_entry_and_finally_stop_both_timers(self):
        def execute():
            self.assertTrue(self.dialog.timer.isActive())
            self.dialog.airbrake_button.setChecked(True)
            return 42
        with patch('tank_workshop.fixed_wing_roll_editor.RollPivotDialog', return_value=self.dialog), \
             patch.object(self.dialog, 'exec', side_effect=execute):
            self.assertEqual(run_roll_pivot_editor(self.host, auto_play=True), 42)
        self.assertFalse(self.dialog.timer.isActive())
        self.assertFalse(self.dialog.airbrake_timer.isActive())

    def test_preview_and_airbrake_focus_leave_project_unchanged(self):
        nodes = deepcopy(self.host.scene.nodes); settings = deepcopy(self.host.scene.settings)
        vertices = {uid: mesh.positions.copy() for uid, mesh in self.host.scene.meshes.items()}
        for axis in ('roll', 'pitch', 'yaw'):
            self.select_axis(axis); self.dialog.set_angle(25.); self.dialog.set_airbrake_fraction(.5)
        with patch.object(self.dialog.viewport, 'frame_all') as frame:
            self.dialog.airbrake_focus_button.click()
            self.assertEqual(self.dialog.viewport.yaw, 145.)
            self.assertEqual(self.dialog.viewport.pitch, -12.)
            self.assertEqual([item['id'] for item in frame.call_args.kwargs['items']], [self.brake])
        self.assertEqual(self.host.scene.nodes, nodes)
        self.assertEqual(self.host.scene.settings, settings)
        self.assertEqual(self.host.history, [])
        for uid, positions in vertices.items():
            np.testing.assert_array_equal(self.host.scene.meshes[uid].positions, positions)


if __name__ == '__main__':
    unittest.main()
