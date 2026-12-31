"""Exact control easing and full-flight regressions using production defaults."""
import math
from pathlib import Path
import unittest
from unittest.mock import patch

from tests import test_workshop_j5_pitch as harness


class EasingTests(unittest.TestCase):
    def setUp(self):
        self.h = harness.PitchTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        # The legacy fixture disables easing. Reload instead of setting constants
        # back by hand, so these tests exercise the actual production defaults.
        self.mod = self.h.load('_j5_easing_tested', Path(self.h.mod.__file__))
        self.assertEqual(self.mod.CONTROL_RISE_SECONDS, .18)
        self.assertEqual(self.mod.CONTROL_RELEASE_SECONDS, .12)
        self.h.mod = self.mod
        # Keep speed fixed to isolate control integration from drag and gravity.
        speed_patch = patch.object(self.mod, 'airspeed_step', side_effect=lambda speed, *args: speed)
        speed_patch.start()
        self.addCleanup(speed_patch.stop)

    def flight(self):
        self.h.state.yaw = 0.
        return self.h.fly(altitude=10000., speed=150.)

    def step(self, flight, axis, target, dt):
        flight.step(self.h.drive, self.h.state, self.h.vehicle, dt,
                    axis == 'pitch' and target > 0., axis == 'pitch' and target < 0.,
                    axis == 'roll' and target < 0., axis == 'roll' and target > 0.)

    def run_segment(self, flight, axis, target, duration, dt):
        count = int(round(duration / dt))
        self.assertAlmostEqual(count * dt, duration)
        for _ in range(count):
            self.step(flight, axis, target, dt)

    def assertOrientation(self, actual, expected):
        for axis in ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.)):
            for a, b in zip(self.mod.q_rotate(actual, axis), self.mod.q_rotate(expected, axis)):
                self.assertAlmostEqual(a, b, places=11)

    @staticmethod
    def exact(current, target, duration, tau):
        decay = math.exp(-duration / tau)
        return (target + (current - target) * decay,
                target * duration + (current - target) * tau * (1. - decay))

    def test_endpoint_and_interval_mean_match_independent_exponential_integral(self):
        for current, target, dt in ((0., 1., .02), (.7, 0., .05), (.8, -1., .01),
                                    (-.4, 1., .05), (-.9, 0., .02)):
            with self.subTest(current=current, target=target, dt=dt):
                tau = .12 if target == 0. else .18
                endpoint, integral = self.exact(current, target, dt, tau)
                actual_endpoint, mean = self.mod.eased_control(current, target, dt)
                self.assertAlmostEqual(actual_endpoint, endpoint, places=14)
                self.assertAlmostEqual(mean * dt, integral, places=14)
                self.assertGreater(abs(actual_endpoint - mean), 1.e-4)

    def test_endpoint_and_mean_integral_are_equivalent_across_frame_rates(self):
        schedule = ((1., .3), (0., .2), (-1., .4), (1., .1), (0., .3))
        expected_endpoint, expected_integral = 0., 0.
        for target, duration in schedule:
            expected_endpoint, integral = self.exact(expected_endpoint, target, duration,
                                                       .12 if target == 0. else .18)
            expected_integral += integral
        for dt in (.01, .02, .05):
            with self.subTest(dt=dt):
                current, total = 0., 0.
                for target, duration in schedule:
                    for _ in range(int(round(duration / dt))):
                        current, mean = self.mod.eased_control(current, target, dt)
                        total += mean * dt
                self.assertAlmostEqual(current, expected_endpoint, places=13)
                self.assertAlmostEqual(total, expected_integral, places=13)

    def test_new_flight_starts_with_zero_control_memory(self):
        flight = self.flight()
        self.assertEqual((flight.pitch_input, flight.roll_input), (0., 0.))

    def test_early_pitch_and_roll_are_less_than_instantaneous_control(self):
        for axis, rate in (('pitch', self.mod.PITCH_RATE), ('roll', self.mod.ROLL_RATE)):
            with self.subTest(axis=axis):
                flight = self.flight()
                self.step(flight, axis, 1., .05)
                endpoint, integral = self.exact(0., 1., .05, .18)
                self.assertGreater(getattr(flight, axis), 0.)
                self.assertLess(getattr(flight, axis), rate * .05)
                self.assertAlmostEqual(getattr(flight, axis), rate * integral, places=13)
                self.assertAlmostEqual(getattr(flight, axis + '_input'), endpoint, places=13)
                expected = self.mod.q_from_euler(0., rate * integral if axis == 'pitch' else 0.,
                                                rate * integral if axis == 'roll' else 0.)
                self.assertOrientation(flight.orientation, expected)

    def test_held_control_reaches_and_keeps_maximum_rate(self):
        for axis, rate in (('pitch', self.mod.PITCH_RATE), ('roll', self.mod.ROLL_RATE)):
            with self.subTest(axis=axis):
                flight = self.flight()
                self.run_segment(flight, axis, 1., 3., .02)
                start = getattr(flight, axis)
                self.run_segment(flight, axis, 1., .4, .02)
                self.assertAlmostEqual(getattr(flight, axis + '_input'), 1., places=7)
                self.assertAlmostEqual((getattr(flight, axis) - start) / .4, rate, places=7)

    def test_release_coasts_with_decreasing_rate_and_finite_total_angle(self):
        for axis, rate in (('pitch', self.mod.PITCH_RATE), ('roll', self.mod.ROLL_RATE)):
            with self.subTest(axis=axis):
                flight = self.flight()
                self.run_segment(flight, axis, 1., .6, .02)
                initial_input = getattr(flight, axis + '_input')
                initial_angle = getattr(flight, axis)
                deltas = []
                for _ in range(6):
                    before = getattr(flight, axis)
                    previous_input = getattr(flight, axis + '_input')
                    self.step(flight, axis, 0., .05)
                    deltas.append(getattr(flight, axis) - before)
                    self.assertGreater(getattr(flight, axis + '_input'), 0.)
                    self.assertLess(getattr(flight, axis + '_input'), previous_input)
                self.assertTrue(all(a > b > 0. for a, b in zip(deltas, deltas[1:])))
                endpoint, integral = self.exact(initial_input, 0., .3, .12)
                self.assertAlmostEqual(getattr(flight, axis + '_input'), endpoint, places=13)
                self.assertAlmostEqual(getattr(flight, axis) - initial_angle, rate * integral, places=13)
                self.run_segment(flight, axis, 0., 3., .02)
                self.assertAlmostEqual(getattr(flight, axis) - initial_angle,
                                       rate * initial_input * .12, places=11)

    def test_reversal_continues_before_crossing_zero_then_turns_back(self):
        for axis in ('pitch', 'roll'):
            with self.subTest(axis=axis):
                flight = self.flight()
                self.run_segment(flight, axis, 1., .6, .02)
                before_angle = getattr(flight, axis)
                before_input = getattr(flight, axis + '_input')
                self.step(flight, axis, -1., .01)
                endpoint, _ = self.exact(before_input, -1., .01, .18)
                self.assertAlmostEqual(getattr(flight, axis + '_input'), endpoint, places=13)
                self.assertGreater(getattr(flight, axis + '_input'), 0.)
                self.assertLess(getattr(flight, axis + '_input'), before_input)
                self.assertGreater(getattr(flight, axis), before_angle)
                self.run_segment(flight, axis, -1., .4, .02)
                self.assertLess(getattr(flight, axis + '_input'), 0.)
                angle = getattr(flight, axis)
                self.step(flight, axis, -1., .02)
                self.assertLess(getattr(flight, axis), angle)

    def test_flight_single_axis_angles_and_orientation_match_integral_across_fps(self):
        schedule = ((1., .3), (0., .2), (-1., .4), (1., .1), (0., .3))
        for axis, rate in (('pitch', self.mod.PITCH_RATE), ('roll', self.mod.ROLL_RATE)):
            for dt in (.01, .02, .05):
                with self.subTest(axis=axis, dt=dt):
                    flight = self.flight()
                    endpoint, total = 0., 0.
                    for target, duration in schedule:
                        endpoint, integral = self.exact(endpoint, target, duration,
                                                        .12 if target == 0. else .18)
                        total += integral
                        self.run_segment(flight, axis, target, duration, dt)
                        self.assertAlmostEqual(getattr(flight, axis + '_input'), endpoint, places=12)
                        self.assertAlmostEqual(getattr(flight, axis), rate * total, places=12)
                        expected = self.mod.q_from_euler(0., rate * total if axis == 'pitch' else 0.,
                                                        rate * total if axis == 'roll' else 0.)
                        self.assertOrientation(flight.orientation, expected)

    def test_threshold_resets_both_controls_and_reactivation_starts_from_rest(self):
        for speed in (self.mod.ENABLE_SPEED, self.mod.ENABLE_SPEED - .01):
            with self.subTest(speed=speed):
                flight = self.flight()
                flight.pitch_input, flight.roll_input = .8, -.7
                orientation = flight.orientation
                self.h.state.speed = speed
                flight.step(self.h.drive, self.h.state, self.h.vehicle, .02, True, False, False, True)
                self.assertEqual((flight.pitch_input, flight.roll_input), (0., 0.))
                self.assertOrientation(flight.orientation, orientation)
                self.h.state.speed = 150.
                self.step(flight, 'pitch', 1., .02)
                endpoint, integral = self.exact(0., 1., .02, .18)
                self.assertAlmostEqual(flight.pitch_input, endpoint, places=13)
                self.assertAlmostEqual(flight.pitch, self.mod.PITCH_RATE * integral, places=13)
                self.assertEqual(flight.roll_input, 0.)


if __name__ == '__main__':
    unittest.main()
