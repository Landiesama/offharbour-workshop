"""Continuous aircraft previews obey real angular speed and repeat in order."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
import numpy as np
from PySide6.QtWidgets import QApplication
from tank_workshop.helicopter_editor import HelicopterEditor
from tests.test_workshop_helicopter_editor import fixture


class HelicopterLoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.scene, self.main, self.tail, self.nested, self.ids = fixture()
        self.editor = HelicopterEditor(None, 'flight', scene=self.scene)
        self.editor.timer.stop()

    def tearDown(self):
        self.editor.reject()
        self.editor.deleteLater()
        self.app.processEvents()

    def test_pitch_full_loop_with_real_rate(self):
        self.assertEqual(self.editor.preview_mode.currentData(), 'pitch')
        poses = []
        for _ in range(8):
            self.editor.advance_preview(1.)
            poses.append(self.editor._pose['pitch'])
            self.assertEqual(self.editor._pose['yaw'], 0.)
            self.assertEqual(self.editor._pose['roll'], 0.)
        self.assertEqual(poses, [15., 30., 15., 0., -15., -30., -15., 0.])

    def test_roll_loop_and_live_rate_change(self):
        self.editor.set_preview_mode('roll')
        values = []
        for _ in range(4):
            self.editor.advance_preview(2.)
            values.append(self.editor._pose['roll'])
        self.assertEqual(values, [10., 0., -10., 0.])
        self.editor.fields['roll_rate_deg_s'].setValue(2.)
        self.editor.advance_preview(.25)
        self.assertAlmostEqual(self.editor._pose['roll'], .5)

    def test_yaw_continues_past_full_revolution_in_place(self):
        self.editor.fields['yaw_rate_deg_s'].setValue(40.)
        self.assertEqual(self.editor.preview_mode.currentData(), 'yaw')
        self.editor.animate.setChecked(False)
        self.editor.advance_preview(9.)
        self.assertAlmostEqual(self.editor._pose['yaw'], 0.)
        self.editor.advance_preview(1.)
        self.assertAlmostEqual(self.editor._pose['yaw'], 40.)
        center = np.append(self.editor._flight_origin, 1.)
        uid = self.ids[3]
        transform = self.editor.preview_matrices()[uid] @ np.linalg.inv(self.scene.world_matrix(uid))
        np.testing.assert_allclose(transform @ center, center, atol=1e-8)

    def test_rotor_tab_runs_by_default_and_scene_stays_untouched(self):
        self.editor.enter_section('rotors')
        self.assertTrue(self.editor.animate.isChecked())
        before = self.editor.preview_matrices()
        self.editor.advance_preview(.037)
        after = self.editor.preview_matrices()
        for uid in (self.ids[0], self.ids[2]):
            self.assertFalse(np.allclose(before[uid], after[uid]))
        self.assertNotIn('helicopter', self.scene.settings)

    def test_step_size_does_not_change_loop_timing_and_zero_limits(self):
        self.editor.advance_preview(5.25)
        expected = dict(self.editor._pose)
        self.editor.reset_pose()
        for _ in range(21):
            self.editor.advance_preview(.25)
        self.assertEqual(self.editor._pose, expected)
        self.editor.fields['pitch_limit_deg'].setValue(0.)
        self.editor.advance_preview(1000.)
        self.assertEqual(self.editor._pose['pitch'], 0.)

    def test_editing_a_rate_or_limit_selects_that_axis(self):
        self.editor.fields['roll_limit_deg'].setValue(12.)
        self.assertEqual(self.editor.preview_mode.currentData(), 'roll')
        self.editor.fields['pitch_rate_deg_s'].setValue(20.)
        self.assertEqual(self.editor.preview_mode.currentData(), 'pitch')
        self.editor.set_preview_mode('manual')
        self.assertTrue(self.editor.pose_sliders['pitch'].isEnabled())

if __name__ == '__main__':
    unittest.main()
