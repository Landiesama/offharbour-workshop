"""Opt-in held throttle ramp, raw Ctrl edges, and reset regressions."""
import types
import unittest
from tests.test_workshop_j5_hud import load


class HoldThrottleTests(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        self.mod.THROTTLE_HOLD_RAMP_ENABLED = True
        self.state = types.SimpleNamespace(_j5Throttle=0.)

    def update(self, up=True, down=False, dt=.1, airborne=False, ready=True):
        return self.mod.update_controls(self.state, up, down, dt, airborne, ready)

    def hold(self, duration, cadence):
        state = types.SimpleNamespace(_j5Throttle=0.)
        elapsed = 0.
        while elapsed < duration - 1.e-12:
            dt = min(cadence, duration - elapsed)
            self.mod.update_controls(state, True, False, dt)
            elapsed += dt
        return state._j5Throttle

    def test_default_flag_and_stateless_legacy_rate_remain_unchanged(self):
        self.assertFalse(load().THROTTLE_HOLD_RAMP_ENABLED)
        self.assertAlmostEqual(self.mod.advance(0., True, False, .1), .01)
        self.assertAlmostEqual(self.mod.advance(0., True, False, 2.), .01)

    def test_initial_rate_and_exact_acceleration_integral(self):
        self.assertAlmostEqual(self.update(dt=.1), .006)
        self.assertAlmostEqual(self.update(dt=.1), .014)
        self.assertAlmostEqual(self.mod.throttle_hold_integral(1.5), .30)
        self.assertAlmostEqual(self.mod.throttle_hold_integral(2.), .475)

    def test_ramp_cap_at_one_point_five_seconds_and_crossing_frame(self):
        self.assertAlmostEqual(self.update(dt=1.4), .266)
        self.assertAlmostEqual(self.update(dt=.2), .335)
        self.assertAlmostEqual(self.update(dt=.2), .405)
        self.assertAlmostEqual(self.state._j5ThrottleHoldElapsed, 1.8)

    def test_cadence_independent_and_full_in_three_point_five_seconds(self):
        for cadence in (1./240., 1./60., 1./30., .1, .37, 1.7, 3.5):
            with self.subTest(cadence=cadence):
                self.assertAlmostEqual(self.hold(1.5, cadence), .30)
                self.assertAlmostEqual(self.hold(3.4, cadence), .965)
                self.assertAlmostEqual(self.hold(3.5, cadence), 1.)
                self.assertEqual(self.hold(4., cadence), 1.)

    def test_release_both_and_disconnected_reset_elapsed(self):
        for up, down, ready in ((False, False, True), (True, True, True),
                                (True, False, False), (False, True, False)):
            with self.subTest(up=up, down=down, ready=ready):
                self.state = types.SimpleNamespace(_j5Throttle=0.)
                before = self.update(dt=1.)
                self.assertEqual(self.update(up, down, dt=.5, ready=ready), before)
                self.assertEqual(self.state._j5ThrottleHoldElapsed, 0.)
                self.assertEqual(self.state._j5ThrottleHoldDirection, 0)
                self.assertAlmostEqual(self.update(dt=.1) - before, .006)

    def test_reversing_direction_restarts_ramp_and_ground_reverse_remains(self):
        self.update(dt=1.)
        before = self.state._j5Throttle
        self.assertAlmostEqual(self.update(False, True) - before, -.006)
        self.assertAlmostEqual(self.state._j5ThrottleHoldElapsed, .1)
        before = self.state._j5Throttle
        self.assertAlmostEqual(self.update(True, False) - before, .006)
        self.state = types.SimpleNamespace(_j5Throttle=0.)
        self.assertEqual(self.update(False, True, dt=1.), -.1)

    def test_ctrl_reaches_zero_without_automatic_airbrake(self):
        self.state._j5Throttle = .02
        self.assertEqual(self.update(False, True, dt=1., airborne=True), 0.)
        self.assertFalse(self.state._j5AirBrake)
        for _ in range(5):
            self.assertEqual(self.update(False, True, airborne=True), 0.)
            self.assertFalse(self.state._j5AirBrake)
        self.update(False, False, airborne=True)
        self.update(False, True, airborne=True)
        self.assertTrue(self.state._j5AirBrake)

    def test_fresh_ctrl_at_zero_and_mixed_raw_edges(self):
        self.update(False, True, airborne=True)
        self.assertTrue(self.state._j5AirBrake)
        self.update(True, True, airborne=True)
        self.assertFalse(self.state._j5AirBrake)
        self.assertEqual(self.state._j5ThrottleHoldElapsed, 0.)
        self.update(False, True, airborne=True)
        self.assertFalse(self.state._j5AirBrake)
        self.update(False, False, airborne=True)
        self.update(False, True, airborne=True, ready=False)
        self.update(False, True, airborne=True)
        self.assertFalse(self.state._j5AirBrake)

    def test_installed_wrapper_resets_on_disconnect_and_inactive_vehicle(self):
        from tests import test_workshop_j5_throttle as fixture
        harness = fixture.ThrottleTests('runTest')
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        harness.mod.THROTTLE_HOLD_RAMP_ENABLED = True
        harness.down.add(harness.keys.KEY_SPACE)
        harness.drive._step(harness.state, 1.)
        self.assertAlmostEqual(harness.state._j5Throttle, .15)
        harness.avatar.inputHandler.isDetached = True
        harness.drive._step(harness.state, .5)
        self.assertAlmostEqual(harness.state._j5Throttle, .15)
        self.assertEqual(harness.state._j5ThrottleHoldElapsed, 0.)
        harness.avatar.inputHandler.isDetached = False
        harness.drive._step(harness.state, .1)
        self.assertAlmostEqual(harness.state._j5Throttle, .156)
        harness.drive._isAlive = lambda vehicle: False
        harness.drive._step(harness.state, .1)
        self.assertEqual(harness.state._j5Throttle, 0.)
        self.assertEqual(harness.state._j5ThrottleHoldElapsed, 0.)
        self.assertEqual(harness.state._j5ThrottleHoldDirection, 0)

    def test_negative_and_nonfinite_dt_do_not_advance_hold(self):
        for dt in (-1., float('nan'), float('inf'), None):
            self.assertEqual(self.update(dt=dt), 0.)
            self.assertEqual(self.state._j5ThrottleHoldElapsed, 0.)


if __name__ == '__main__':
    unittest.main()
