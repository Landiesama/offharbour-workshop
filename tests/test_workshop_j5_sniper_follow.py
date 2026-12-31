"""Offline sniper intent, world-yaw/pitch steering, and persistent bank contracts."""
import math
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from tests import test_workshop_j5_lock_follow as support

aim = support.aim
IDENTITY, FORWARD = support.IDENTITY, support.FORWARD
angle, direction = support.angle, support.direction
rotate, separation = support.rotate, support.separation
rotation_vector, unit = support.rotation_vector, support.unit


def pose(yaw=0., elevation=0., bank=0.):
    return support.mul(support.axis_angle((0., 1., 0.), yaw),
        support.mul(support.axis_angle((1., 0., 0.), -elevation),
                    support.axis_angle((0., 0., 1.), bank)))


def attitude(q):
    """Measure world heading/elevation and actual bank from independent axes."""
    forward, right = rotate(q, FORWARD), rotate(q, (1., 0., 0.))
    yaw = math.atan2(forward[0], forward[2])
    elevation = math.atan2(forward[1], math.hypot(forward[0], forward[2]))
    level_right = (math.cos(yaw), 0., -math.sin(yaw))
    level_up = (-math.sin(yaw)*math.sin(elevation), math.cos(elevation),
                -math.cos(yaw)*math.sin(elevation))
    bank = math.atan2(sum(a*b for a, b in zip(right, level_up)),
                      sum(a*b for a, b in zip(right, level_right)))
    return tuple(math.degrees(value) for value in (yaw, elevation, bank))


def delta_degrees(value, previous):
    return (value-previous+180.) % 360.-180.


class SniperReaderTests(unittest.TestCase):
    def setUp(self):
        self.point = (400., 120., 2000.)
        self.get_point = Mock(return_value=self.point)
        self.handler = SimpleNamespace(ctrlModeName='sniper', isStarted=True,
            isDetached=False, getDesiredShotPoint=self.get_point)
        self.avatar = SimpleNamespace(playerVehicleID=7, inputHandler=self.handler,
            autoAimVehicle=None, isForcedGuiControlMode=lambda: False,
            isObserver=lambda: False)

    def test_default_gate_no_ignore_or_fallback(self):
        self.assertEqual(aim.sniper_point(self.avatar, 7), self.point)
        self.get_point.assert_called_once_with()
        self.get_point.return_value = None
        self.assertIsNone(aim.sniper_point(self.avatar, 7))

    def test_only_exact_sniper_reads_intent(self):
        for mode in ('arcade', 'strategic', 'arty', 'postmortem', 'dualgun', 'twinGun', None):
            with self.subTest(mode=mode):
                self.handler.ctrlModeName = mode
                self.get_point.reset_mock()
                self.assertIsNone(aim.sniper_point(self.avatar, 7))
                self.get_point.assert_not_called()

    def test_any_native_lock_reserves_owner_even_invalid(self):
        for lock in (SimpleNamespace(id=27), SimpleNamespace(id=7), SimpleNamespace(id=None), object()):
            self.avatar.autoAimVehicle = lock
            self.assertIsNone(aim.sniper_point(self.avatar, 7))
            self.get_point.assert_not_called()

    def test_context_gates_before_reading(self):
        for reason in ('other_vehicle', 'stopped', 'detached', 'gui', 'observer'):
            with self.subTest(reason=reason):
                self.avatar.playerVehicleID = 8 if reason == 'other_vehicle' else 7
                self.handler.isStarted = reason != 'stopped'
                self.handler.isDetached = reason == 'detached'
                self.avatar.isForcedGuiControlMode = lambda: reason == 'gui'
                self.avatar.isObserver = lambda: reason == 'observer'
                self.get_point.reset_mock()
                self.assertIsNone(aim.sniper_point(self.avatar, 7))
                self.get_point.assert_not_called()
        self.assertIsNone(aim.sniper_point(None, 7))

    def test_invalid_and_throwing_points(self):
        for point in (None, (), (1., 2.), (float('nan'), 0., 1.), (0., float('inf'), 1.)):
            self.get_point.return_value = point
            self.assertIsNone(aim.sniper_point(self.avatar, 7))
        for error in (RuntimeError('gone'), AttributeError('gone'), TypeError('gone')):
            self.get_point.side_effect = error
            self.assertIsNone(aim.sniper_point(self.avatar, 7))


class SniperMathTests(unittest.TestCase):
    def test_faster_profile_preserves_native_lock(self):
        names = ('max_pull_degrees', 'max_roll_degrees', 'response_seconds',
                 'roll_response_seconds', 'deadzone_degrees')
        self.assertEqual(tuple(getattr(aim.LockFollow(), n) for n in names), (12., 45., .6, .25, .05))
        sniper = aim.SniperFollow()
        self.assertIsInstance(sniper, aim.LockFollow)
        self.assertEqual(tuple(getattr(sniper, n) for n in names), (18., 0., .18, .12, .08))
        self.assertIs(sniper.world_yaw, True)
        self.assertEqual(sniper.max_yaw_degrees, 30.)

    def test_faster_small_pitch_error_response(self):
        target = direction(0., 1.)
        old = aim.LockFollow().controls(IDENTITY, target, .02)[0]
        follower = aim.SniperFollow()
        pitch, roll = follower.controls(IDENTITY, target, .02)
        self.assertGreater(pitch, abs(old)*1.5)
        self.assertEqual(roll, 0.)
        self.assertEqual(follower.yaw_rate, 0.)

    def test_direct_signed_pitch_and_yaw_without_automatic_roll(self):
        for yaw, elevation in ((90., 0.), (-90., 0.), (0., 30.), (0., -30.),
                               (130., 35.), (-130., -35.)):
            with self.subTest(yaw=yaw, elevation=elevation):
                follower = aim.SniperFollow()
                pitch, roll = follower.controls(IDENTITY, direction(yaw, elevation), .02)
                self.assertEqual(roll, 0.)
                self.assertEqual(follower.roll_rate, 0.)
                self.assertEqual(pitch, follower.pitch_rate)
                self.assertLessEqual(abs(pitch), math.radians(18.)+1.e-10)
                self.assertLessEqual(abs(follower.yaw_rate), math.radians(30.)+1.e-10)
                if elevation:
                    self.assertGreater(pitch*elevation, 0.)
                else:
                    self.assertEqual(pitch, 0.)
                if yaw:
                    self.assertGreater(follower.yaw_rate*yaw, 0.)
                else:
                    self.assertEqual(follower.yaw_rate, 0.)
                actual = follower.step_orientation(IDENTITY, .02)
                actual_yaw, actual_pitch, actual_bank = attitude(actual)
                self.assertAlmostEqual(actual_yaw, math.degrees(follower.yaw_rate)*.02, places=7)
                self.assertAlmostEqual(actual_pitch, math.degrees(pitch)*.02, places=7)
                self.assertAlmostEqual(actual_bank, 0., places=7)

    def test_full_sphere_convergence_with_pitch_yaw_caps(self):
        for yaw, elevation in ((30., 0.), (-90., -20.), (180., 0.), (165., 35.)):
            with self.subTest(yaw=yaw, elevation=elevation):
                follower, actual = aim.SniperFollow(), IDENTITY
                target = direction(yaw, elevation)
                for _ in range(1800):
                    previous_yaw, previous_pitch, unused = attitude(actual)
                    actual = follower.apply(actual, target, .02)
                    current_yaw, current_pitch, current_bank = attitude(actual)
                    self.assertLessEqual(abs(delta_degrees(current_yaw, previous_yaw)), 30.*.02+1.e-5)
                    self.assertLessEqual(abs(current_pitch-previous_pitch), 18.*.02+1.e-5)
                    self.assertAlmostEqual(current_bank, 0., places=7)
                self.assertLessEqual(separation(rotate(actual, FORWARD), target), .09)
                self.assertAlmostEqual(sum(v*v for v in actual), 1., places=10)

    def test_rear_target_turns_in_yaw_without_banking_or_pull(self):
        follower, actual = aim.SniperFollow(), IDENTITY
        first = follower.apply(actual, (0., 0., -1.), .02)
        x, y, z = rotation_vector(actual, first)
        self.assertAlmostEqual(x, 0., places=7)
        self.assertGreater(abs(y), .01)
        self.assertAlmostEqual(z, 0., places=7)
        self.assertLess(separation(rotate(first, FORWARD), (0., 0., -1.)), 180.)
        actual = first
        for _ in range(600):
            actual = follower.apply(actual, (0., 0., -1.), .02)
            unused, elevation, bank = attitude(actual)
            self.assertAlmostEqual(elevation, 0., places=7)
            self.assertAlmostEqual(bank, 0., places=7)
        self.assertLessEqual(separation(rotate(actual, FORWARD), (0., 0., -1.)), .09)

    def test_step_orientation_recomposes_world_yaw_pitch_and_actual_bank(self):
        for bank in (0., 37., -51., 120., 180., -135.):
            for sign in (-1., 1.):
                with self.subTest(bank=bank, sign=sign):
                    follower = aim.SniperFollow()
                    follower.pitch_rate = math.radians(18.)*sign
                    follower.yaw_rate = math.radians(30.)*sign
                    follower.roll_rate = 0.
                    base = pose(71., 43., bank)
                    actual = follower.step_orientation(base, .1)
                    expected = pose(71.+3.*sign, 43.+1.8*sign, bank)
                    self.assertLess(angle(actual, expected), 1.e-5)

    def test_step_orientation_pitch_is_bounded_at_both_poles(self):
        for sign in (-1., 1.):
            follower = aim.SniperFollow()
            follower.pitch_rate = sign*math.radians(18.)
            follower.yaw_rate = math.radians(30.)
            base = pose(70., sign*89.4, 37.)
            actual = follower.step_orientation(base, .1)
            yaw, elevation, bank = attitude(actual)
            self.assertAlmostEqual(yaw, 73., places=7)
            self.assertAlmostEqual(elevation, sign*89.5, places=7)
            self.assertAlmostEqual(bank, 37., places=7)
            self.assertGreater(rotate(actual, (0., 1., 0.))[1], 0.)

    def test_repeated_sphere_target_changes_never_accumulate_bank_or_invert(self):
        targets = ((90., 0.), (-165., 65.), (180., -70.), (-35., -45.),
                   (115., 89.5), (-125., -89.5), (0., 20.), (0., 0.))
        for initial_bank in (0., 37.):
            with self.subTest(initial_bank=initial_bank):
                follower, actual = aim.SniperFollow(), pose(bank=initial_bank)
                for cycle in range(3):
                    for index, (yaw, elevation) in enumerate(targets):
                        target = direction(yaw, elevation)
                        for _ in range(750):
                            actual = follower.apply(actual, target, .02,
                                target_id=(cycle, index))
                            unused, actual_pitch, actual_bank = attitude(actual)
                            self.assertAlmostEqual(delta_degrees(actual_bank, initial_bank), 0., places=6)
                            self.assertLessEqual(abs(actual_pitch), 89.5+1.e-7)
                            self.assertGreater(rotate(actual, (0., 1., 0.))[1], 0.)
                        self.assertLessEqual(separation(rotate(actual, FORWARD), target), .09)
                        self.assertAlmostEqual(sum(v*v for v in actual), 1., places=10)
                held = actual
                for _ in range(100):
                    actual = follower.apply(actual, None, .02)
                    self.assertLess(angle(actual, held), 1.e-5)
                self.assertLess(angle(actual, pose(bank=initial_bank)), .1)

    def test_lost_manual_invalid_dt_hold_pose(self):
        base = support.axis_angle((0., 0., 1.), 135.)
        for target in (rotate(base, FORWARD), None):
            self.assertLess(angle(base, aim.SniperFollow().apply(base, target, .02)), 1.e-5)
        follower = aim.SniperFollow()
        result = follower.apply(base, direction(-90.), .02, manual=True)
        for _ in range(13):
            result = follower.apply(result, direction(-90.), .02)
            self.assertLess(angle(base, result), 1.e-5)
        for dt in (0., -.02):
            self.assertLess(angle(base, aim.SniperFollow().apply(base, direction(-90.), dt)), 1.e-5)


class FlightSniperTests(unittest.TestCase):
    fly = support.FlightLockFollowTests.fly
    tick = support.FlightLockFollowTests.tick
    advance = support.FlightLockFollowTests.advance
    lock = support.FlightLockFollowTests.lock

    def setUp(self):
        support.FlightLockFollowTests.setUp(self)
        self.h.avatar.inputHandler.ctrlModeName = 'sniper'

    def point(self, flight, yaw=0., elevation=0., distance=1.e6):
        ray = rotate(flight.orientation, direction(yaw, elevation))
        point = tuple(self.h.state.position[i]+ray[i]*distance for i in range(3))
        self.mouse_point.return_value = point
        return point

    def test_sniper_persistent_owner_bypasses_trim(self):
        flight = self.fly()
        initial = flight.orientation
        point = self.point(flight, yaw=90.)
        with patch.object(flight.aim_trim, 'apply', wraps=flight.aim_trim.apply) as trim_apply:
            self.advance(flight, count=500)
        self.assertTrue(flight._sniper_active)
        self.assertFalse(flight._lock_active)
        self.assertGreater(angle(initial, flight.orientation), 16.)
        self.assertLess(separation(rotate(flight.orientation, FORWARD),
            unit(tuple(point[i]-self.h.state.position[i] for i in range(3)))), 30.)
        self.assertTrue(self.h.state._j5AimStatus.startswith('sniper_'))
        self.assertLess(angle(flight.aim_trim.offset, IDENTITY), 1.e-5)
        trim_apply.assert_not_called()

    def test_lock_preempts_sniper_invalid_lock_holds(self):
        flight = self.fly()
        self.point(flight, yaw=-90.)
        self.lock(flight, yaw=90.)
        with patch.object(flight.sniper_follow, 'controls', wraps=flight.sniper_follow.controls) as sniper:
            self.advance(flight, count=20)
            self.assertTrue(self.h.state._j5AimStatus.startswith('lock'))
            self.assertTrue(flight._lock_active)
            self.assertFalse(flight._sniper_active)
            self.lock_point = None
            actual = flight.orientation
            self.advance(flight, count=30)
            self.assertLess(angle(actual, flight.orientation), 1.e-5)
            self.assertFalse(any(call.args[1] is not None for call in sniper.call_args_list))

    def test_sniper_native_lock_turns_in_yaw_without_roll(self):
        flight = self.fly()
        initial = flight.orientation
        self.point(flight, yaw=-90.)
        self.lock(flight, yaw=90.)
        self.assertIsInstance(flight.sniper_lock_follow, aim.SniperFollow)
        self.assertIsNot(flight.sniper_lock_follow, flight.sniper_follow)
        self.assertIsNot(flight.sniper_lock_follow, flight.lock_follow)
        with patch.object(flight.sniper_lock_follow, 'controls',
                wraps=flight.sniper_lock_follow.controls) as locked_sniper, patch.object(
                flight.lock_follow, 'controls', wraps=flight.lock_follow.controls) as arcade:
            self.tick(flight)
        x, y, z = rotation_vector(initial, flight.orientation)
        self.assertAlmostEqual(x, 0., places=7)
        self.assertGreater(y, .01)
        self.assertLessEqual(y, 30.*.02+1.e-5)
        self.assertAlmostEqual(z, 0., places=7)
        self.assertTrue(any(call.args[1] is not None for call in locked_sniper.call_args_list))
        self.assertFalse(any(call.args[1] is not None for call in arcade.call_args_list))
        self.assertTrue(self.h.state._j5AimStatus.startswith('lock'))
        self.assertEqual(self.h.state._j5LockTargetID, 27)
        self.assertTrue(flight._lock_active)
        self.assertFalse(flight._sniper_active)
        self.mouse_point.assert_not_called()
        self.predict.assert_called_once_with()

    def test_sniper_native_lock_has_positive_and_negative_pitch_without_roll(self):
        for elevation in (-30., 30.):
            with self.subTest(elevation=elevation):
                flight = self.fly()
                initial = flight.orientation
                self.lock(flight, yaw=0., elevation=elevation)
                self.tick(flight)
                x, y, z = rotation_vector(initial, flight.orientation)
                self.assertLess(x*elevation, 0.)
                self.assertLessEqual(abs(x), 18.*.02+1.e-5)
                self.assertAlmostEqual(y, 0., places=7)
                self.assertAlmostEqual(z, 0., places=7)
                self.assertTrue(flight._lock_active)
                self.assertFalse(flight._sniper_active)

    def test_sniper_native_lock_preserves_actual_bank_through_turns_and_exit(self):
        for bank in (-55., 37.):
            with self.subTest(bank=bank):
                flight = self.fly(pitch=.3)
                flight.roll = math.radians(bank)
                initial_bank = attitude(flight.orientation)[2]
                for yaw, elevation in ((100., 35.), (-135., -40.), (180., 20.)):
                    self.lock(flight, yaw=yaw, elevation=elevation)
                    for _ in range(350):
                        self.tick(flight)
                        actual_bank = attitude(flight.orientation)[2]
                        self.assertAlmostEqual(delta_degrees(actual_bank, initial_bank), 0., places=6)
                        self.assertGreater(rotate(flight.orientation, (0., 1., 0.))[1], 0.)
                actual = flight.orientation
                self.h.avatar.autoAimVehicle = None
                self.h.avatar.inputHandler.ctrlModeName = 'arcade'
                self.mouse_point.return_value = None
                self.advance(flight, count=40)
                self.assertLess(angle(actual, flight.orientation), 1.e-5)
                self.assertFalse(flight._lock_active)
                self.assertFalse(flight._sniper_active)
                self.assertAlmostEqual(delta_degrees(attitude(flight.orientation)[2], initial_bank), 0., places=6)
                self.h.avatar.inputHandler.ctrlModeName = 'sniper'

    def test_free_look_none_holds_without_stale_chase(self):
        flight = self.fly()
        self.point(flight, yaw=65.)
        self.advance(flight, count=100)
        actual = flight.orientation
        self.mouse_point.return_value = None
        self.advance(flight, count=100)
        self.assertLess(angle(actual, flight.orientation), 1.e-5)

    def test_arcade_sniper_arcade_rebases_without_pop(self):
        self.h.avatar.inputHandler.ctrlModeName = 'arcade'
        flight = self.fly()
        self.point(flight, yaw=4.)
        self.advance(flight, count=80)
        self.assertGreater(flight.aim_trim.correction_degrees, 1.)
        actual = flight.orientation
        initial_bank = attitude(actual)[2]
        self.h.avatar.inputHandler.ctrlModeName = 'sniper'
        self.point(flight, yaw=45.)
        self.tick(flight)
        self.assertLessEqual(angle(actual, flight.orientation), math.hypot(18., 30.)*.02+1.e-5)
        self.assertLess(angle(flight.aim_trim.offset, IDENTITY), 1.e-5)
        self.advance(flight, count=100)
        actual = flight.orientation
        self.assertAlmostEqual(delta_degrees(attitude(actual)[2], initial_bank), 0., places=7)
        self.assertGreater(rotate(actual, (0., 1., 0.))[1], 0.)
        self.h.avatar.inputHandler.ctrlModeName = 'arcade'
        self.mouse_point.return_value = None
        self.advance(flight, count=100)
        self.assertLess(angle(actual, flight.orientation), 1.e-5)
        self.assertAlmostEqual(delta_degrees(attitude(flight.orientation)[2], initial_bank), 0., places=7)
        self.assertFalse(flight._sniper_active)

    def test_raw_six_keys_and_cancelling_pairs_preempt(self):
        for keys in ({'pull': True}, {'push': True}, {'left': True}, {'right': True},
                     {'yaw_left': True}, {'yaw_right': True}, {'pull': True, 'push': True},
                     {'left': True, 'right': True}, {'yaw_left': True, 'yaw_right': True}):
            with self.subTest(keys=keys):
                flight = self.fly()
                self.point(flight, yaw=75., elevation=-20.)
                self.advance(flight, count=25)
                actual = flight.orientation
                p = int(keys.get('pull', False))-int(keys.get('push', False))
                r = int(keys.get('right', False))-int(keys.get('left', False))
                y = int(keys.get('yaw_right', False))-int(keys.get('yaw_left', False))
                expected = self.h.mod.q_step(actual, p, r, .02, y)
                self.tick(flight, **keys)
                self.assertLess(angle(expected, flight.orientation), 1.e-5)
                self.assertEqual(flight.sniper_follow.status, 'manual')
                self.assertLess(angle(flight.aim_trim.offset, IDENTITY), 1.e-5)
                actual = flight.orientation
                for _ in range(13):
                    self.tick(flight)
                    self.assertLess(angle(actual, flight.orientation), 1.e-5)

    def test_eased_manual_release_retains_priority_during_pause(self):
        self.h.mod.CONTROL_RISE_SECONDS, self.h.mod.CONTROL_RELEASE_SECONDS = .18, .12
        flight = self.fly()
        self.point(flight, yaw=70.)
        self.advance(flight, count=30)
        actual = flight.orientation
        endpoint, average = self.h.mod.eased_control(0., 1., .02)
        self.tick(flight, pull=True)
        self.assertLess(angle(flight.orientation,
            self.h.mod.q_step(actual, average, 0., .02)), 1.e-5)
        actual = flight.orientation
        unused, average = self.h.mod.eased_control(endpoint, 0., .02)
        self.tick(flight)
        self.assertLess(angle(flight.orientation,
            self.h.mod.q_step(actual, average, 0., .02)), 1.e-5)
        self.assertEqual(flight.sniper_follow.status, 'manual')

    def test_intent_refreshes_next_outer_frame(self):
        flight = self.fly()
        self.point(flight, yaw=40.)
        records = []
        def hold(q, ray, dt, enabled=True, manual=False, target_id=None):
            records.append(ray)
            flight.sniper_follow.status = 'lock_tracking'
            return 0., 0.
        with patch.object(flight.sniper_follow, 'controls', side_effect=hold):
            self.tick(flight)
            self.point(flight, yaw=-40.)
            self.tick(flight)
        self.assertEqual(self.mouse_point.call_count, 2)
        self.assertGreater(separation(records[0], records[1]), 70.)

    def test_context_speed_clearance_gates(self):
        for reason in ('strategic', 'arty', 'postmortem', 'detached', 'gui', 'observer',
                       'threshold', 'low_altitude'):
            with self.subTest(reason=reason):
                self.h.avatar.inputHandler.ctrlModeName = reason if reason in (
                    'strategic', 'arty', 'postmortem') else 'sniper'
                self.h.avatar.inputHandler.isDetached = reason == 'detached'
                self.h.avatar.isForcedGuiControlMode = lambda: reason == 'gui'
                self.h.avatar.isObserver = lambda: reason == 'observer'
                flight = self.fly(altitude=5. if reason == 'low_altitude' else 10000.,
                    speed=100./3.6 if reason == 'threshold' else 150.)
                self.point(flight, yaw=90.)
                actual = flight.orientation
                self.tick(flight)
                self.assertLess(angle(actual, flight.orientation), 1.e-5)
                self.assertFalse(flight._sniper_active)

    def test_point_once_frame_muzzle_rotates_substeps(self):
        flight = self.fly()
        local_muzzle = (8., 3., 10.)
        self.muzzle.side_effect = lambda: (tuple(self.h.state.position[i]+
            rotate(flight.orientation, local_muzzle)[i] for i in range(3)), FORWARD)
        point = self.point(flight, yaw=70., elevation=15., distance=500.)
        errors = []
        original = flight.sniper_follow.controls
        def observe(q, ray, dt, enabled=True, manual=False, target_id=None):
            origin = tuple(self.h.state.position[i]+rotate(q, local_muzzle)[i] for i in range(3))
            expected = unit(tuple(point[i]-origin[i] for i in range(3)))
            errors.append(separation(ray, expected))
            return original(q, ray, dt, enabled, manual, target_id)
        with patch.object(flight.sniper_follow, 'controls', side_effect=observe):
            self.tick(flight, dt=.1)
        self.mouse_point.assert_called_once_with()
        self.muzzle.assert_called_once_with()
        self.assertEqual(len(errors), 5)
        self.assertLess(max(errors), 1.e-5)


class CameraVector:
    def __init__(self, x=0., y=0., z=0.):
        self.x, self.y, self.z = x, y, z
    def __getitem__(self, i):
        return (self.x, self.y, self.z)[i]


class CameraMatrix:
    def __init__(self, other=None):
        self.q = other.q if other is not None else IDENTITY
        self.translation = other.translation if other is not None else CameraVector()
    def setIdentity(self):
        self.q, self.translation = IDENTITY, CameraVector()
    def setRotateYPR(self, value):
        yaw, pitch, roll = value
        self.q = support.mul(support.axis_angle((0., 1., 0.), math.degrees(yaw)),
            support.mul(support.axis_angle((1., 0., 0.), math.degrees(pitch)),
                        support.axis_angle((0., 0., 1.), math.degrees(roll))))
    def applyVector(self, value):
        return CameraVector(*rotate(self.q, tuple(value[i] for i in range(3))))
    def invert(self):
        self.q = support.inverse(self.q)
        self.translation = CameraVector(*rotate(self.q, tuple(-self.translation[i] for i in range(3))))


class WorldSniperCameraTests(unittest.TestCase):
    def setUp(self):
        import sys
        from types import ModuleType
        self.vehicle = SimpleNamespace(id=7, matrix=CameraMatrix(), position=CameraVector(),
            isAlive=lambda: True, typeDescriptor=SimpleNamespace(type=SimpleNamespace(name='china:Ch_J5Ground')))
        self.avatar = SimpleNamespace(playerVehicleID=7, isObserver=lambda: False,
            getVehicleAttached=lambda: self.vehicle)
        self.origin = (10., 20., 30.)
        self.gun = Mock(side_effect=self.gun_matrix)
        self.native = SimpleNamespace(enable=Mock(), disable=Mock(), overrideZoom=Mock(return_value=999.))
        self.shot = Mock(return_value=(400., 120., 2000.))
        math_module = ModuleType('Math')
        math_module.Matrix, math_module.Vector3 = CameraMatrix, CameraVector
        big = ModuleType('BigWorld')
        big.player = lambda: self.avatar
        aih = ModuleType('AvatarInputHandler')
        aih.AimingSystems = SimpleNamespace(getDesiredShotPoint=self.shot)
        dynamic = ModuleType('AvatarInputHandler.DynamicCameras')
        camera_module = ModuleType('AvatarInputHandler.DynamicCameras.SniperCamera')
        fixture = self
        class NativeCamera:
            def __init__(self):
                self._SniperCamera__aimingSystem = fixture.native
                self.fail_enable = self.fail_disable = False
            def enable(self, targetPos, saveZoom):
                if self.fail_enable:
                    raise RuntimeError('enable failed')
                current = self._SniperCamera__aimingSystem
                if isinstance(current, aim.WorldSniperAiming):
                    current.enable(targetPos, fixture.gun)
                return 'enabled'
            def disable(self):
                self._SniperCamera__aimingSystem.disable()
                if self.fail_disable:
                    raise RuntimeError('disable failed')
                return 'disabled'
        self.Camera = camera_module.SniperCamera = NativeCamera
        self.original_enable, self.original_disable = NativeCamera.enable, NativeCamera.disable
        modules = patch.dict(sys.modules, {'Math': math_module, 'BigWorld': big,
            'AvatarInputHandler': aih, 'AvatarInputHandler.DynamicCameras': dynamic,
            'AvatarInputHandler.DynamicCameras.SniperCamera': camera_module})
        modules.start()
        self.addCleanup(modules.stop)
        self.addCleanup(aim.fini)
        self.adapter = aim.WorldSniperAiming(self.native)
        self.adapter.enable((10., 20., 1030.), self.gun)

    def gun_matrix(self, yaw, pitch):
        matrix = CameraMatrix(self.vehicle.matrix)
        matrix.translation = CameraVector(*self.origin)
        return matrix

    def forward(self):
        return tuple(self.adapter.matrix.applyVector(CameraVector(0., 0., 1.))[i] for i in range(3))

    def test_mouse_moves_view_with_stationary_body_beyond_td_arc(self):
        self.adapter.handleMovement(math.radians(120.), 0.)
        self.assertLess(separation(self.forward(), direction(120.)), 1.e-5)
        self.assertLess(angle(self.vehicle.matrix.q, IDENTITY), 1.e-5)
        self.adapter.handleMovement(math.radians(300.), 0.)
        self.assertLess(separation(self.forward(), direction(60.)), 1.e-5)

    def test_pitch_normal_pole_bounds_and_positive_native_pitch_down(self):
        self.adapter.handleMovement(0., math.radians(10.))
        self.assertAlmostEqual(self.adapter.elevation, math.radians(-10.))
        self.adapter.handleMovement(0., -100.)
        self.assertAlmostEqual(self.adapter.elevation, math.radians(89.5))
        self.adapter.handleMovement(0., 100.)
        self.assertAlmostEqual(self.adapter.elevation, math.radians(-89.5))

    def test_body_yaw_pitch_roll_do_not_drag_world_view(self):
        self.adapter.handleMovement(.4, -.3)
        expected = self.forward()
        for yaw, pitch, roll in ((1., .5, 2.), (-2., 1.4, -1.), (3., -1.2, 3.)):
            self.vehicle.matrix.setRotateYPR((yaw, pitch, roll))
            self.adapter.update(.02)
            self.assertLess(separation(expected, self.forward()), 1.e-5)

    def test_origin_updates_without_view_feedback(self):
        self.adapter.handleMovement(.3, -.2)
        expected = self.forward()
        self.origin = (100., 200., 300.)
        self.adapter.update(.02)
        self.assertEqual(tuple(self.adapter.matrix.translation[i] for i in range(3)), self.origin)
        self.assertLess(separation(expected, self.forward()), 1.e-5)
        self.assertIs(self.adapter.matrixProvider, self.adapter.matrix)

    def test_native_shot_helper_receives_world_origin_direction(self):
        self.adapter.handleMovement(.3, -.2)
        self.assertEqual(self.adapter.getDesiredShotPoint(), self.shot.return_value)
        self.shot.assert_called_once()
        origin, ray = self.shot.call_args.args
        self.assertEqual(tuple(origin[i] for i in range(3)), self.origin)
        self.assertLess(separation(tuple(ray[i] for i in range(3)), direction(math.degrees(.3), math.degrees(.2))), 1.e-5)
        self.assertEqual(self.shot.call_args.kwargs, {})

    def test_exit_angles_are_body_relative(self):
        self.vehicle.matrix.setRotateYPR((.8, .4, .6))
        self.adapter.handleMovement(.3, -.2)
        expected = rotate(support.inverse(self.vehicle.matrix.q), self.forward())
        self.assertAlmostEqual(self.adapter.turretYaw, math.atan2(expected[0], expected[2]))
        self.assertAlmostEqual(self.adapter.gunPitch, -math.atan2(expected[1], math.hypot(expected[0], expected[2])))

    def test_zoom_passthrough_and_policy_methods_do_not_touch_native(self):
        for zoom in (1., 2., 8., 25.):
            self.assertEqual(self.adapter.overrideZoom(zoom), zoom)
        self.native.overrideZoom.assert_not_called()
        expected = self.forward()
        self.adapter.forceFullStabilization(False)
        self.adapter.enableHorizontalStabilizerRuntime(False)
        self.adapter.enableAutoRotation(True)
        self.assertLess(separation(expected, self.forward()), 1.e-5)

    def test_enable_seed_target_and_invalid_deltas(self):
        self.adapter.enable((1010., 20., 30.), self.gun)
        self.assertLess(separation(self.forward(), direction(90.)), 1.e-5)
        before = self.forward()
        for dx, dy in ((float('nan'), 0.), (0., float('inf'))):
            self.adapter.handleMovement(dx, dy)
            self.assertLess(separation(before, self.forward()), 1.e-5)

    def test_hooks_scope_enable_disable_and_idempotence(self):
        aim.init()
        wrapper = self.Camera.enable
        aim.init()
        self.assertIs(self.Camera.enable, wrapper)
        camera = self.Camera()
        descriptor = self.vehicle.typeDescriptor
        self.assertEqual(camera.enable((10., 20., 1030.), True), 'enabled')
        self.assertIsInstance(camera._SniperCamera__aimingSystem, aim.WorldSniperAiming)
        self.assertIs(self.vehicle.typeDescriptor, descriptor)
        self.assertEqual(camera.disable(), 'disabled')
        self.assertIs(camera._SniperCamera__aimingSystem, self.native)
        self.assertEqual(aim._sniper_cameras, [])

    def test_other_vehicle_observer_and_wrong_owner_untouched(self):
        aim.init()
        for reason in ('name', 'observer', 'owner', 'dead'):
            with self.subTest(reason=reason):
                self.vehicle.typeDescriptor.type.name = 'other' if reason == 'name' else 'china:Ch_J5Ground'
                self.avatar.isObserver = lambda: reason == 'observer'
                self.avatar.playerVehicleID = 8 if reason == 'owner' else 7
                self.vehicle.isAlive = lambda: reason != 'dead'
                camera = self.Camera()
                camera.enable((10., 20., 1030.), True)
                self.assertIs(camera._SniperCamera__aimingSystem, self.native)
                camera.disable()

    def test_enable_exception_restores_native(self):
        aim.init()
        camera = self.Camera()
        camera.fail_enable = True
        with self.assertRaises(RuntimeError):
            camera.enable((10., 20., 1030.), True)
        self.assertIs(camera._SniperCamera__aimingSystem, self.native)
        self.assertEqual(aim._sniper_cameras, [])

    def test_disable_exception_restores_native(self):
        aim.init()
        camera = self.Camera()
        camera.enable((10., 20., 1030.), True)
        camera.fail_disable = True
        with self.assertRaises(RuntimeError):
            camera.disable()
        self.assertIs(camera._SniperCamera__aimingSystem, self.native)
        self.assertEqual(aim._sniper_cameras, [])

    def test_fini_restores_live_cameras_and_hooks(self):
        aim.init()
        camera = self.Camera()
        camera.enable((10., 20., 1030.), True)
        aim.fini()
        self.assertIs(camera._SniperCamera__aimingSystem, self.native)
        self.assertIs(self.Camera.enable, self.original_enable)
        self.assertIs(self.Camera.disable, self.original_disable)
        self.assertEqual(aim._sniper_cameras, [])


if __name__ == '__main__':
    unittest.main()
