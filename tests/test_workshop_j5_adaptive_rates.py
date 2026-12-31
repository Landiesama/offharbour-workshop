"""New37 adaptive rates: independent numerical circles and runtime contracts."""
import math
import unittest
from unittest.mock import patch
from tests import test_workshop_j5_pitch as harness
from tests import test_workshop_j5_lock_follow as support

IDENTITY = (1., 0., 0., 0.)
SPEEDS_KMH = (0., 100., 150., 300., 600., 900., 1200.)


def norm(v):
    return math.sqrt(sum(x*x for x in v))


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def circumradius(a, b, c):
    """Fit actual numerical positions independently of v/omega."""
    ab, ac, bc = sub(b, a), sub(c, a), sub(c, b)
    return norm(ab)*norm(ac)*norm(bc)/(2.*norm(cross(ab, ac)))


def flight_path(module, rate, speed=120., seconds=20., dt=.005):
    """Warm/full input; pure q_step; cumulative body-Z; SAME fixed velocity."""
    q, pos = IDENTITY, (0., 0., 0.)
    positions, speeds = [pos], []
    angle, period, previous = 0., None, (0., 0., 1.)
    for index in range(int(round(seconds/dt))):
        q = module.q_step(q, 1., 0., dt, pitch_rate=rate, roll_rate=0.)
        forward = support.rotate(q, (0., 0., 1.))
        pos = tuple(pos[i]+forward[i]*speed*dt for i in range(3))
        speeds.append(norm(sub(pos, positions[-1]))/dt)
        positions.append(pos)
        turn = math.atan2(norm(cross(previous, forward)), sum(a*b for a, b in zip(previous, forward)))
        old_angle = angle
        angle += turn
        if period is None and angle >= 2.*math.pi:
            period = index*dt+(2.*math.pi-old_angle)/turn*dt
        previous = forward
    return positions, period, speeds


class AdaptiveRatesMathTests(unittest.TestCase):
    def setUp(self):
        self.h = harness.PitchTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        self.mod = self.h.mod

    def adaptive(self):
        self.mod.ROLL_SPEED_SCALING = True
        self.mod.ROLL_REFERENCE_KMH = 300.
        self.mod.ROLL_MAX_RATE_DEGREES = 100.
        self.mod.PITCH_RADIUS_SCALE = .75

    def test_source_defaults_preserve_legacy_rates(self):
        self.assertIs(self.mod.ROLL_SPEED_SCALING, False)
        self.assertEqual(self.mod.PITCH_RADIUS_SCALE, 1.)
        self.assertEqual(self.mod.ROLL_REFERENCE_KMH, 300.)
        self.assertEqual(self.mod.ROLL_MAX_RATE_DEGREES, 100.)
        for kmh in SPEEDS_KMH:
            pitch, roll = self.mod.flight_rates(kmh/3.6)
            self.assertAlmostEqual(pitch, math.radians(20.), places=12)
            self.assertAlmostEqual(roll, math.radians(60.), places=12)

    def test_new37_speed_table_monotonic_and_capped_in_radians(self):
        self.adaptive()
        observed = []
        for kmh, expected in zip(SPEEDS_KMH, (0., 20., 30., 60., 100., 100., 100.)):
            with self.subTest(kmh=kmh):
                pitch, roll = self.mod.flight_rates(kmh/3.6)
                self.assertAlmostEqual(pitch, math.radians(20./.75), places=12)
                self.assertAlmostEqual(roll, math.radians(expected), places=12)
                self.assertLessEqual(roll, math.radians(100.))
                observed.append(roll)
        self.assertEqual(observed, sorted(observed))
        self.assertEqual(observed[-3:], [math.radians(100.)]*3)

    def test_invalid_speed_never_yields_nan_or_negative_rate(self):
        for enabled in (False, True):
            self.adaptive()
            self.mod.ROLL_SPEED_SCALING = enabled
            for speed in (None, 'not-a-speed', float('nan'), float('inf'), -float('inf'), -100., 0.):
                with self.subTest(enabled=enabled, speed=speed):
                    rates = self.mod.flight_rates(speed)
                    self.assertEqual(len(rates), 2)
                    self.assertTrue(all(math.isfinite(v) and v >= 0. for v in rates))
                    self.assertLessEqual(rates[1], math.radians(100.))

    def test_q_step_old_defaults_and_yaw_30_remain_unchanged(self):
        self.adaptive()
        for pitch, roll, yaw in ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.), (.4, -.7, .3)):
            actual = self.mod.q_step(IDENTITY, pitch, roll, .25, yaw)
            explicit = self.mod.q_step(IDENTITY, pitch, roll, .25, yaw,
                pitch_rate=math.radians(20.), roll_rate=math.radians(60.))
            self.assertLess(support.angle(actual, explicit), 1.e-5)
        for kwargs in ({}, dict(pitch_rate=math.radians(20./.75), roll_rate=math.radians(100.))):
            actual = self.mod.q_step(IDENTITY, 0., 0., .1, 1., **kwargs)
            self.assertAlmostEqual(support.rotation_vector(IDENTITY, actual)[1], 3., places=9)

    def test_body_local_pitch_at_high_bank_without_euler(self):
        self.adaptive()
        pr, rr = self.mod.flight_rates(600./3.6)
        for bank in (89.999, 120., 180., -135.):
            base = support.mul(support.axis_angle((0., 1., 0.), 71.), support.axis_angle((0., 0., 1.), bank))
            with self.subTest(bank=bank):
                with patch.object(self.mod, 'q_euler', side_effect=AssertionError('Euler integration')):
                    actual = self.mod.q_step(base, 1., 0., .1, pitch_rate=pr, roll_rate=rr)
                expected = support.mul(base, support.axis_angle((1., 0., 0.), -20./.75*.1))
                self.assertLess(support.angle(actual, expected), 1.e-5)
                x, y, z = support.rotation_vector(base, actual)
                self.assertAlmostEqual(x, -20./.75*.1, places=8)
                self.assertAlmostEqual(y, 0., places=8)
                self.assertAlmostEqual(z, 0., places=8)

    def test_world_yaw_profile_scales_pitch_but_keeps_zero_roll_and_fixed_yaw(self):
        self.adaptive()
        follower = support.aim.SniperFollow()
        for kmh in SPEEDS_KMH:
            with self.subTest(kmh=kmh):
                pitch, roll = self.mod.flight_rates(kmh/3.6)
                self.mod.set_follow_rate_caps(follower, support.aim, pitch, roll, sniper=True)
                self.assertAlmostEqual(follower.max_pull_degrees, 18./.75, places=8)
                self.assertEqual(follower.max_roll_degrees, 0.)
                self.assertAlmostEqual(follower.max_yaw_degrees, 30., places=10)

    def test_constant_speed_numerical_circle_radius_and_period(self):
        self.adaptive()
        old_rate, new_rate = math.radians(20.), self.mod.flight_rates(120.)[0]
        old_path, old_period, old_speeds = flight_path(self.mod, old_rate)
        new_path, new_period, new_speeds = flight_path(self.mod, new_rate)
        indices = (0, 1200, 2400)
        old_radius = circumradius(*(old_path[i] for i in indices))
        new_radius = circumradius(*(new_path[i] for i in indices))
        self.assertAlmostEqual(new_radius/old_radius, .75, delta=2.e-6)
        self.assertAlmostEqual(old_period, 18., delta=1.e-7)
        self.assertAlmostEqual(new_period, 13.5, delta=1.e-7)
        self.assertAlmostEqual(new_period/old_period, .75, delta=1.e-8)
        self.assertAlmostEqual(old_radius, 120./old_rate, delta=.001)
        self.assertAlmostEqual(new_radius, 120./new_rate, delta=.001)
        for speeds in (old_speeds, new_speeds):
            self.assertLess(max(abs(speed-120.) for speed in speeds), 1.e-8)


class AdaptiveRatesFlightTests(unittest.TestCase):
    fly = support.FlightLockFollowTests.fly
    tick = support.FlightLockFollowTests.tick
    lock = support.FlightLockFollowTests.lock

    def setUp(self):
        support.FlightLockFollowTests.setUp(self)
        self.mod = self.h.mod
        self.mod.ROLL_SPEED_SCALING = True
        self.mod.ROLL_REFERENCE_KMH = 300.
        self.mod.ROLL_MAX_RATE_DEGREES = 100.
        self.mod.PITCH_RADIUS_SCALE = .75

    def test_manual_limits_use_actual_speed_not_throttle(self):
        for kmh in (150., 300., 600., 900., 1200.):
            for throttle in (-.1, 0., 1.):
                with self.subTest(kmh=kmh, throttle=throttle):
                    flight = self.fly(speed=kmh/3.6)
                    setattr(self.h.state, self.h.throttle._SLOT, throttle)
                    before = flight.orientation
                    self.tick(flight, pull=True, right=True, yaw_right=True)
                    x, y, z = support.rotation_vector(before, flight.orientation)
                    self.assertAlmostEqual(x, -20./.75*.02, places=7)
                    self.assertAlmostEqual(y, 30.*.02, places=7)
                    self.assertAlmostEqual(z, -min(100., 60.*kmh/300.)*.02, places=7)

    def test_per_substep_rates_refresh_from_updated_speed(self):
        flight = self.fly(speed=150./3.6)
        before, sampled = flight.orientation, []
        original = self.mod.flight_rates
        def observe(speed):
            sampled.append(speed)
            return original(speed)
        def accelerate(speed, output, pitch, dt):
            return speed+150./3.6
        with patch.object(self.mod, 'flight_rates', side_effect=observe), patch.object(self.mod, 'airspeed_step', side_effect=accelerate):
            self.tick(flight, dt=.1, right=True)
        expected_speeds = [kmh/3.6 for kmh in (150., 300., 450., 600., 750.)]
        self.assertEqual(len(sampled), 5)
        for actual, expected in zip(sampled, expected_speeds):
            self.assertAlmostEqual(actual, expected, places=10)
        x, y, z = support.rotation_vector(before, flight.orientation)
        self.assertAlmostEqual(x, 0., places=8)
        self.assertAlmostEqual(y, 0., places=8)
        self.assertAlmostEqual(z, -.02*sum((30., 60., 90., 100., 100.)), places=7)

    def test_manual_keys_and_cancelling_pairs_keep_priority(self):
        cases = ({'pull': True}, {'right': True}, {'yaw_right': True}, {'pull': True, 'push': True}, {'left': True, 'right': True}, {'yaw_left': True, 'yaw_right': True})
        for keys in cases:
            with self.subTest(keys=keys):
                flight = self.fly(speed=600./3.6)
                self.lock(flight, yaw=-90., elevation=30.)
                before = flight.orientation
                pitch = int(keys.get('pull', False))-int(keys.get('push', False))
                roll = int(keys.get('right', False))-int(keys.get('left', False))
                yaw = int(keys.get('yaw_right', False))-int(keys.get('yaw_left', False))
                expected = self.mod.q_step(before, pitch, roll, .02, yaw, pitch_rate=math.radians(20./.75), roll_rate=math.radians(100.))
                self.tick(flight, **keys)
                self.assertLess(support.angle(flight.orientation, expected), 1.e-5)
                self.assertEqual(flight.lock_follow.status, 'manual')

    def follow(self, flight, owner):
        self.h.avatar.autoAimVehicle = None
        self.h.avatar.inputHandler.ctrlModeName = 'arcade'
        if owner == 'lock':
            self.lock(flight, yaw=90.)
            return flight.lock_follow
        self.h.avatar.inputHandler.ctrlModeName = 'sniper'
        if owner == 'sniper_lock':
            self.lock(flight, yaw=90.)
            return flight.sniper_lock_follow
        self.mouse_point.return_value = (1000000., 10000., 20.)
        return flight.sniper_follow

    def test_abnormal_automatic_demand_clamped_to_manual_envelope(self):
        for owner in ('lock', 'sniper', 'sniper_lock'):
            for kmh in (150., 600., 1200.):
                with self.subTest(owner=owner, kmh=kmh):
                    flight = self.fly(speed=kmh/3.6)
                    follower = self.follow(flight, owner)
                    def excessive(*args, **kwargs):
                        follower.status = 'lock_tracking'
                        if getattr(follower, 'world_yaw', False):
                            follower.pitch_rate = math.radians(400.)
                            follower.yaw_rate = math.radians(-400.)
                            follower.roll_rate = 0.
                            return follower.pitch_rate, 0.
                        return math.radians(400.), math.radians(-400.)
                    before = flight.orientation
                    with patch.object(follower, 'controls', side_effect=excessive):
                        self.tick(flight)
                    if getattr(follower, 'world_yaw', False):
                        forward = support.rotate(support.inverse(before),
                            support.rotate(flight.orientation, support.FORWARD))
                        pitch = math.degrees(math.atan2(forward[1], math.hypot(forward[0], forward[2])))
                        yaw = math.degrees(math.atan2(forward[0], forward[2]))
                        self.assertGreater(pitch, .01)
                        self.assertLess(yaw, -.01)
                        self.assertLessEqual(pitch, 20./.75*.02+1.e-6)
                        self.assertLessEqual(abs(yaw), 30.*.02+1.e-6)
                        self.assertAlmostEqual(support.rotate(flight.orientation, (1., 0., 0.))[1], 0., places=8)
                    else:
                        x, y, z = support.rotation_vector(before, flight.orientation)
                        self.assertGreater(abs(x), .01)
                        self.assertGreater(abs(z), .01)
                        self.assertLessEqual(abs(x), 20./.75*.02+1.e-6)
                        self.assertLessEqual(abs(z), min(100., 60.*kmh/300.)*.02+1.e-6)
                        self.assertAlmostEqual(y, 0., places=8)

    def test_automatic_profiles_scale_below_manual_limits(self):
        for owner, pull, roll in (('lock', 12., 45.), ('sniper', 18., 0.), ('sniper_lock', 18., 0.)):
            for kmh in (150., 600., 1200.):
                with self.subTest(owner=owner, kmh=kmh):
                    flight = self.fly(speed=kmh/3.6)
                    follower = self.follow(flight, owner)
                    before, profiles = flight.orientation, []
                    def observe(*args, **kwargs):
                        profiles.append((follower.max_pull_degrees, follower.max_roll_degrees,
                                         getattr(follower, 'max_yaw_degrees', None)))
                        follower.status = 'lock_tracking'
                        if getattr(follower, 'world_yaw', False):
                            follower.pitch_rate = math.radians(follower.max_pull_degrees)
                            follower.yaw_rate = math.radians(follower.max_yaw_degrees)
                            follower.roll_rate = 0.
                            return follower.pitch_rate, 0.
                        return (math.radians(follower.max_pull_degrees),
                                math.radians(follower.max_roll_degrees))
                    with patch.object(follower, 'controls', side_effect=observe):
                        self.tick(flight)
                    expected_pull = pull/.75
                    expected_roll = roll*min(100., 60.*kmh/300.)/60.
                    self.assertTrue(profiles)
                    for actual_pull, actual_roll, actual_yaw in profiles:
                        self.assertAlmostEqual(actual_pull, expected_pull, places=8)
                        self.assertAlmostEqual(actual_roll, expected_roll, places=8)
                        if getattr(follower, 'world_yaw', False):
                            self.assertAlmostEqual(actual_yaw, 30., places=10)
                    if getattr(follower, 'world_yaw', False):
                        expected = support.mul(support.axis_angle((0., 1., 0.), 30.*.02),
                            support.mul(before, support.axis_angle((1., 0., 0.), -expected_pull*.02)))
                        self.assertLess(support.angle(flight.orientation, expected), 1.e-5)
                        self.assertEqual(follower.roll_rate, 0.)
                    else:
                        x, y, z = support.rotation_vector(before, flight.orientation)
                        self.assertAlmostEqual(x, -expected_pull*.02, places=7)
                        self.assertAlmostEqual(z, -expected_roll*.02, places=7)
                        self.assertAlmostEqual(y, 0., places=8)


if __name__ == '__main__':
    unittest.main()
