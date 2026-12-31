"""Signed full-turn HUD angle regressions; flight integration stays untouched."""
import math
import types
import unittest
from tests.test_workshop_j5_hud import load


class HudAngleWrapTests(unittest.TestCase):
    def setUp(self):
        self.mod = load()

    def test_half_turn_then_sign_flip_both_directions(self):
        for raw, expected in ((179.,179.), (180.,180.), (181.,-179.), (270.,-90.),
                              (-179.,-179.), (-180.,-180.), (-181.,179.), (-270.,90.)):
            with self.subTest(raw=raw):
                self.assertEqual(self.mod.hud_wrap_degrees(raw), expected)
        self.assertAlmostEqual(self.mod.hud_wrap_degrees(180.001), -179.999)
        self.assertAlmostEqual(self.mod.hud_wrap_degrees(-180.001), 179.999)

    def test_full_turns_zero_and_multiple_turns_repeat(self):
        for raw in (0., -0., 360., -360., 720., -720., 3600., -3600.):
            value = self.mod.hud_wrap_degrees(raw)
            self.assertEqual(value, 0.)
            self.assertEqual(math.copysign(1., value), 1.)
        for raw, expected in ((359.,-1.), (361.,1.), (-359.,1.), (-361.,-1.),
                              (540.,180.), (-540.,-180.), (721.5,1.5), (-721.5,-1.5)):
            self.assertEqual(self.mod.hud_wrap_degrees(raw), expected)

    def test_arbitrary_turn_counts_preserve_phase(self):
        for base in (-179.5, -90., -1.25, 0., 1.25, 90., 179.5):
            for turns in range(-20, 21):
                self.assertAlmostEqual(self.mod.hud_wrap_degrees(base + 360.*turns), base)

    def test_pitch_horizon_and_ladder_use_wrapped_angle(self):
        for raw, phase in ((360.,0.), (720.,0.), (370.,10.), (350.,-10.),
                           (-370.,-10.), (-350.,10.), (181.,-179.)):
            self.assertEqual(self.mod.hud_pitch_offset(raw), self.mod.hud_pitch_offset(phase))
            self.assertEqual(self.mod.hud_ladder_rows(raw), self.mod.hud_ladder_rows(phase))
        self.assertGreater(self.mod.hud_pitch_offset(181.), 0.)
        self.assertLess(self.mod.hud_pitch_offset(180.), 0.)
        self.assertEqual(self.mod.hud_pitch_offset(360.), 0.)

    def test_roll_index_flips_and_recentres_after_full_turn(self):
        self.assertGreater(self.mod.hud_bank_x(180.), 0.)
        self.assertLess(self.mod.hud_bank_x(181.), 0.)
        for raw, phase in ((360.,0.), (720.,0.), (370.,10.), (350.,-10.),
                           (-370.,-10.), (-350.,10.)):
            self.assertAlmostEqual(self.mod.hud_bank_x(raw), self.mod.hud_bank_x(phase))

    def test_snapshot_and_layout_leave_flight_state_unmodified(self):
        state = types.SimpleNamespace(_j5PitchDegrees=361.5, _j5RollDegrees=-721.5)
        before = vars(state).copy()
        data = self.mod.hud_snapshot(state)
        self.assertEqual(data['pitch_degrees'], 1.5)
        self.assertEqual(data['roll_degrees'], -1.5)
        self.assertIn('PITCH +1.5  ROLL -1.5', [r['text'] for r in self.mod.hud_layout(data)])
        self.assertEqual(vars(state), before)

    def test_direct_layout_wraps_both_axes_and_preserves_other_elements(self):
        data = dict(speed_kmh=163., altitude_m=120., pitch_degrees=10., roll_degrees=-20.)
        reference = self.mod.hud_layout(data)
        for turns in (-7, -1, 1, 7):
            moved = dict(data, pitch_degrees=10.+360.*turns, roll_degrees=-20.+360.*turns)
            self.assertEqual(self.mod.hud_layout(moved), reference)
        for raw, label in ((181.,'-179.0'), (270.,'-90.0'), (360.,'+0.0'), (721.,'+1.0')):
            texts = [r['text'] for r in self.mod.hud_layout(dict(data, pitch_degrees=raw, roll_degrees=raw))]
            self.assertIn('PITCH %s  ROLL %s' % (label, label), texts)

    def test_invalid_values_and_rounded_negative_zero(self):
        for raw in (None, 'bad', float('nan'), float('inf'), -float('inf')):
            self.assertEqual(self.mod.hud_wrap_degrees(raw), 0.)
            self.assertEqual(self.mod.hud_angle_label(raw), '+0.0')
        for raw in (-.01, 359.99, -360.01):
            self.assertEqual(self.mod.hud_angle_label(raw), '+0.0')
        for raw in (1.e300, -1.e300):
            angle = self.mod.hud_wrap_degrees(raw)
            self.assertTrue(math.isfinite(angle) and -180. <= angle <= 180.)


if __name__ == '__main__':
    unittest.main()
