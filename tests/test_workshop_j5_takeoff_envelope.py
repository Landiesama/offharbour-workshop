"""44 takeoff grace: runway rotation must not enter the airborne sink band."""
import contextlib
import io
import math
import unittest

from tests import test_workshop_j5_pitch as pitch_support


class TakeoffEnvelopeTests(unittest.TestCase):
    @contextlib.contextmanager
    def harness(self, enabled=True):
        """Use the existing isolated client fixture without importing its TestCase."""
        support = pitch_support.PitchTests(methodName='runTest')
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                support.setUp()
                support.mod.AIRBORNE_LIMITS_ENABLED = enabled
                support.mod.CONTROL_RISE_SECONDS = .18
                support.mod.CONTROL_RELEASE_SECONDS = .12
                yield support
            finally:
                support.doCleanups()

    def runway_run(self, support, dt, hold_seconds, duration=4., output=1.):
        state, mod = support.state, support.mod
        state.position.y = 1.
        state.speed = 112.5 / 3.6
        state.attitude = state.attitudeTarget = (0., 0.)
        state.airborne = False
        state._j5Throttle = output
        records = []
        for index in range(int(round(duration / dt))):
            elapsed = index * dt
            support.down = ({support.keys.KEY_S} if elapsed < hold_seconds - 1.e-9 else set())
            support.drive._step(state, dt)
            records.append(dict(
                time=(index + 1) * dt,
                flight=getattr(state, mod._SLOT, None),
                altitude=state.position.y,
                speed=state.speed,
                sink=getattr(state, '_j5LowSpeedSink', False),
                airborne=state.airborne,
            ))
        return records

    def assert_uninterrupted_takeoff(self, support, records):
        first = records[0]['flight']
        self.assertIsNotNone(first, 'S must create the initial runway Flight')
        for sample in records:
            self.assertIs(sample['flight'], first,
                          'Flight was disposed/recreated at %.3fs' % sample['time'])
        self.assertEqual(support.original.call_count, 1,
                         'Only the initial handover should call the native ground step')
        previous_altitude = 1.
        ever_above_band = False
        for sample in records:
            ever_above_band |= sample['speed'] > support.mod.LOW_SPEED_MAX_KMH / 3.6
            if not ever_above_band:
                self.assertFalse(sample['sink'],
                                 'LOWSPD interrupted takeoff before the first >150km/h crossing')
            self.assertGreaterEqual(sample['altitude'] + 1.e-9, previous_altitude,
                                    'Takeoff lost height at %.3fs' % sample['time'])
            previous_altitude = sample['altitude']
        self.assertGreater(records[-1]['altitude'], 6.)
        self.assertTrue(records[-1]['airborne'])
        return first

    def test_runway_short_pull_then_release_climbs_at_all_frame_cadences(self):
        for dt in (.02, .05, .1):
            for hold_seconds in (.5, 1.):
                with self.subTest(dt=dt, hold_seconds=hold_seconds):
                    with self.harness() as support:
                        records = self.runway_run(support, dt, hold_seconds)
                        self.assert_uninterrupted_takeoff(support, records)
                        self.assertTrue(any(row['speed'] > 150. / 3.6 for row in records),
                                        'Full throttle should clear the sink band during this run')

    def test_takeoff_below_band_has_no_elapsed_time_cutoff(self):
        with self.harness() as support:
            records = self.runway_run(support, .1, .5, output=0.)
            self.assert_uninterrupted_takeoff(support, records)
            self.assertTrue(all(row['speed'] < 150. / 3.6 for row in records))
            self.assertTrue(all(not row['sink'] for row in records))
            self.assertGreaterEqual(records[-1]['speed'], 110. / 3.6)

    def test_after_first_fast_airborne_pass_falling_back_to_130_sinks(self):
        with self.harness() as support:
            records = self.runway_run(support, .1, .5)
            flight = self.assert_uninterrupted_takeoff(support, records)
            self.assertGreater(support.state.speed, 150. / 3.6)
            flight.pitch = .2
            support.state.speed = 130. / 3.6
            support.state._j5Throttle = 0.
            support.down.clear()
            for _ in range(20):
                previous_y = support.state.position.y
                support.drive._step(support.state, .1)
                self.assertIs(getattr(support.state, support.mod._SLOT, None), flight)
                self.assertTrue(support.state._j5LowSpeedSink)
                self.assertAlmostEqual(support.state.position.y - previous_y, -.2)
                self.assertAlmostEqual(support.state.vSpeed, -2.)
                self.assertGreaterEqual(support.state.speed, 110. / 3.6)
            support.down = {support.keys.KEY_S}
            previous_y = support.state.position.y
            support.drive._step(support.state, .1)
            self.assertTrue(support.state._j5LowSpeedSink)
            self.assertAlmostEqual(support.state.position.y - previous_y, -.2)

    def test_midair_spawn_at_130_sinks_immediately_without_takeoff_grace(self):
        with self.harness() as support:
            flight = support.fly(pitch=math.radians(60.), altitude=100., speed=130. / 3.6)
            support.state._j5Throttle = 0.
            for _ in range(10):
                previous_y = support.state.position.y
                support.drive._step(support.state, .1)
                self.assertIs(getattr(support.state, support.mod._SLOT, None), flight)
                self.assertTrue(support.state._j5LowSpeedSink)
                self.assertAlmostEqual(support.state.position.y - previous_y, -.2)
                self.assertAlmostEqual(support.state.vSpeed, -2.)

    def test_landing_disposes_old_grace_and_retry_gets_new_runway_grace(self):
        with self.harness() as support:
            old_flight = support.fly(altitude=100., speed=130. / 3.6)
            support.state._j5Throttle = 0.
            support.drive._step(support.state, .1)
            self.assertTrue(support.state._j5LowSpeedSink)
            support.state.position.y = old_flight.ground + old_flight.offset + .01
            support.drive._step(support.state, .1)
            self.assertFalse(hasattr(support.state, support.mod._SLOT))
            self.assertFalse(support.state.airborne)
            self.assertFalse(support.state._j5LowSpeedSink)
            support.original.reset_mock()
            records = self.runway_run(support, .1, .5)
            new_flight = self.assert_uninterrupted_takeoff(support, records)
            self.assertIsNot(new_flight, old_flight)

    def test_pending_takeoff_preserves_110_floor_and_zero_ctrl_brake_edges(self):
        with self.harness() as support:
            flight = support.fly(pitch=.1, altitude=1., speed=112.5 / 3.6)
            support.state.position.y = 1.1
            support.state.speed = 80. / 3.6
            support.state._j5Throttle = 0.
            support.drive._step(support.state, .1)
            self.assertIs(getattr(support.state, support.mod._SLOT, None), flight)
            self.assertAlmostEqual(support.state.speed, 110. / 3.6)
            self.assertFalse(support.state._j5LowSpeedSink)
            support.state._j5Throttle = .01
            support.down = {support.keys.KEY_LCONTROL}
            support.drive._step(support.state, .1)
            self.assertEqual(support.state._j5Throttle, 0.)
            self.assertFalse(support.state._j5AirBrake)
            support.drive._step(support.state, .1)
            self.assertFalse(support.state._j5AirBrake)
            support.down.clear()
            support.drive._step(support.state, .1)
            support.down = {support.keys.KEY_RCONTROL}
            support.drive._step(support.state, .1)
            self.assertTrue(support.state._j5AirBrake)
            self.assertAlmostEqual(support.state.speed, 110. / 3.6)
            support.state.speed = 200. / 3.6
            before = support.state.speed
            support.drive._step(support.state, .1)
            expected = 110. / 3.6 + (before - 110. / 3.6) * math.exp(-.035)
            self.assertAlmostEqual(support.state.speed, expected)
            self.assertTrue(support.state._j5AirBrake)

    def test_source_default_flag_disabled_retains_legacy_runway_climb(self):
        with self.harness(enabled=False) as support:
            records = self.runway_run(support, .1, .5)
            self.assert_uninterrupted_takeoff(support, records)
            self.assertTrue(all(not row['sink'] for row in records))

    def test_disabled_envelope_retains_legacy_midair_speed_and_reverse_throttle(self):
        with self.harness(enabled=False) as support:
            flight = support.fly(altitude=100., speed=80. / 3.6)
            support.state._j5Throttle = 0.
            support.down = {support.keys.KEY_LCONTROL}
            support.drive._step(support.state, .1)
            self.assertIs(getattr(support.state, support.mod._SLOT, None), flight)
            self.assertLess(support.state.speed, 110. / 3.6)
            self.assertAlmostEqual(support.state._j5Throttle, -.01)
            self.assertFalse(support.state._j5AirBrake)
            self.assertFalse(support.state._j5LowSpeedSink)


if __name__ == '__main__':
    unittest.main()
