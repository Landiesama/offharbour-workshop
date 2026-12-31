"""Independent native-lock reader, bank-and-pull, and arbitration contracts."""
import importlib.util
import math
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

_spec = importlib.util.spec_from_file_location(
    '_j5_lock_follow_tested', Path(__file__).resolve().parents[1] /
    'tank_workshop' / 'j5_aim_assist.py')
aim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(aim)
IDENTITY = (1., 0., 0., 0.)
FORWARD = (0., 0., 1.)


def mul(a, b):
    w, x, y, z = a
    v, i, j, k = b
    return (w*v-x*i-y*j-z*k, w*i+x*v+y*k-z*j,
            w*j-x*k+y*v+z*i, w*k+x*j-y*i+z*v)


def inverse(q):
    return q[0], -q[1], -q[2], -q[3]


def rotate(q, vector):
    return mul(mul(q, (0.,) + tuple(vector)), inverse(q))[1:]


def axis_angle(axis, degrees):
    half = math.radians(degrees)/2.
    return (math.cos(half),) + tuple(v*math.sin(half) for v in axis)


def direction(yaw=0., elevation=0.):
    y, p = math.radians(yaw), math.radians(elevation)
    return math.sin(y)*math.cos(p), math.sin(p), math.cos(y)*math.cos(p)


def unit(vector):
    size = math.sqrt(sum(v*v for v in vector))
    return tuple(v/size for v in vector)


def separation(a, b):
    a, b = unit(a), unit(b)
    return math.degrees(math.acos(max(-1., min(1., sum(x*y for x, y in zip(a, b))))))


def angle(a, b):
    norm = math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))
    dot = abs(sum(x*y for x, y in zip(a, b)))/norm
    return math.degrees(2.*math.acos(max(-1., min(1., dot))))


def rotation_vector(before, after):
    delta = mul(inverse(before), after)
    if delta[0] < 0.:
        delta = tuple(-v for v in delta)
    size = math.sqrt(sum(v*v for v in delta[1:]))
    if size < 1.e-14:
        return (0., 0., 0.)
    degrees = math.degrees(2.*math.atan2(size, delta[0]))
    return tuple(v*degrees/size for v in delta[1:])


class LockFollowMathTests(unittest.TestCase):
    def settle(self, follower, actual, target, seconds=30., dt=.02):
        for _ in range(int(round(seconds/dt))):
            actual = follower.apply(actual, target, dt)
        return actual

    def test_lock_distance_and_mouse_limits_remain_independent(self):
        self.assertEqual(aim.LOCK_MIN_TARGET_DISTANCE_METRES, 2.)
        self.assertEqual(aim.LOCK_MAX_RATE_DEGREES, 12.)
        self.assertEqual(aim.LOCK_MAX_ROLL_DEGREES, 45.)
        self.assertEqual(aim.LOCK_RESPONSE_SECONDS, .6)
        self.assertEqual(aim.LOCK_DEADZONE_DEGREES, .05)
        self.assertEqual((aim.CAPTURE_DEGREES, aim.MAX_CORRECTION_DEGREES,
                          aim.MAX_RATE_DEGREES), (16., 10., 4.))

    def test_far_targets_converge_beyond_mouse_capture_and_correction(self):
        for yaw, elevation in ((30., 0.), (90., 0.), (135., 0.), (179., 0.),
                               (180., 0.), (181., 0.), (-135., 0.),
                               (165., 35.), (-165., -35.)):
            with self.subTest(yaw=yaw, elevation=elevation):
                target = direction(yaw, elevation)
                actual = self.settle(aim.LockFollow(), IDENTITY, target)
                self.assertLessEqual(separation(rotate(actual, FORWARD), target), .06)
                self.assertGreater(angle(actual, IDENTITY), 16.)
                self.assertAlmostEqual(sum(v*v for v in actual), 1., places=10)

    def test_right_target_banks_before_pulling_instead_of_direct_yaw(self):
        actual = aim.LockFollow().apply(IDENTITY, direction(90.), .1)
        x, y, z = rotation_vector(IDENTITY, actual)
        self.assertLess(z, -.01, 'Right target requires right-wing-down bank')
        self.assertAlmostEqual(x, 0., places=7)
        self.assertAlmostEqual(y, 0., places=7)
        self.assertLess(separation(rotate(actual, FORWARD), FORWARD), 1.e-5)

    def test_target_above_pulls_without_body_yaw(self):
        actual = aim.LockFollow().apply(IDENTITY, direction(0., 30.), .1)
        x, y, z = rotation_vector(IDENTITY, actual)
        self.assertLess(x, -.01)
        self.assertAlmostEqual(y, 0., places=7)
        self.assertAlmostEqual(z, 0., places=7)
        self.assertGreater(rotate(actual, FORWARD)[1], 0.)

    def test_target_below_banks_before_positive_pull(self):
        actual = aim.LockFollow().apply(IDENTITY, direction(0., -30.), .1)
        x, y, z = rotation_vector(IDENTITY, actual)
        self.assertGreater(abs(z), .01)
        self.assertAlmostEqual(x, 0., places=7)
        self.assertAlmostEqual(y, 0., places=7)

    def test_exact_rear_latches_one_ninety_degree_bank_then_pulls(self):
        follower, actual = aim.LockFollow(), IDENTITY
        target = (0., 0., -1.)
        first = follower.apply(actual, target, .02)
        self.assertLess(rotation_vector(actual, first)[2], -.01)
        self.assertLess(separation(rotate(first, FORWARD), FORWARD), 1.e-5)
        actual, pull_started = first, False
        for _ in range(400):
            previous = actual
            actual = follower.apply(actual, target, .02)
            x, y, z = rotation_vector(previous, actual)
            if abs(x) > .001:
                self.assertGreater(angle(previous, IDENTITY), 80.)
                self.assertLess(angle(previous, IDENTITY), 100.)
                self.assertLess(x, 0.)
                pull_started = True
                break
        self.assertTrue(pull_started, 'Rear acquisition must not repeat fresh banks forever')
        actual = self.settle(follower, actual, target)
        self.assertLessEqual(separation(rotate(actual, FORWARD), target), .06)

    def test_body_frame_covariance_banked_inverted_and_vertical(self):
        bases = (axis_angle((0., 0., 1.), 120.), axis_angle((0., 0., 1.), 180.),
                 axis_angle((1., 0., 0.), -90.),
                 mul(axis_angle((0., 1., 0.), 73.),
                     mul(axis_angle((1., 0., 0.), -47.), axis_angle((0., 0., 1.), -133.))))
        for base in bases:
            for target in (direction(120., 32.), direction(-25., -20.), (0., 0., -1.)):
                with self.subTest(base=base, target=target):
                    expected = aim.LockFollow().apply(IDENTITY, target, .1)
                    actual = aim.LockFollow().apply(base, rotate(base, target), .1)
                    self.assertLess(angle(actual, mul(base, expected)), 1.e-5)

    def test_aligned_target_preserves_existing_bank_without_auto_level(self):
        for bank in (120., 180., -87.):
            base = axis_angle((0., 0., 1.), bank)
            follower = aim.LockFollow()
            actual = self.settle(follower, base, rotate(base, FORWARD), seconds=3.)
            self.assertLess(angle(actual, base), 1.e-5)
            self.assertEqual(follower.status, 'lock_aligned')

    def test_controls_per_axis_caps_and_apply_zero_body_yaw(self):
        for dt in (.005, .02, .1, .25):
            with self.subTest(dt=dt):
                follower, actual = aim.LockFollow(), IDENTITY
                interval = min(.1, dt)
                for target in (direction(130., 35.), direction(-120., -60.),
                               (0., 0., -1.), direction(5., 2.)):
                    for _ in range(100):
                        previous = actual
                        actual = follower.apply(actual, target, dt)
                        x, y, z = rotation_vector(previous, actual)
                        self.assertLessEqual(abs(x), 12.*interval + 1.e-5)
                        self.assertLessEqual(abs(z), 45.*interval + 1.e-5)
                        self.assertAlmostEqual(y, 0., places=7)
                        self.assertLessEqual(x, 1.e-5, 'Follow pulls rather than pushes')
                        self.assertAlmostEqual(sum(v*v for v in actual), 1., places=10)
                control = aim.LockFollow()
                p, r = control.controls(IDENTITY, direction(90.), dt, target_id=27)
                self.assertGreaterEqual(p, 0.)
                self.assertLessEqual(p, math.radians(12.) + 1.e-10)
                self.assertLessEqual(abs(r), math.radians(45.) + 1.e-10)

    def test_nonpositive_dt_holds_actual_pose(self):
        base = axis_angle((0., 1., 0.), 35.)
        for dt in (0., -.02, -10.):
            self.assertLess(angle(aim.LockFollow().apply(base, direction(-90.), dt), base), 1.e-5)

    def test_deadzone_holds_existing_bank(self):
        follower = aim.LockFollow()
        actual = follower.apply(IDENTITY, direction(.049), .1)
        self.assertLess(angle(actual, IDENTITY), 1.e-5)
        self.assertEqual(follower.status, 'lock_aligned')

    def test_invalid_and_disabled_follow_hold_persistent_pose(self):
        base = axis_angle((0., 1., 0.), 53.)
        for target in (None, (0., 0., 0.), (1., 2.),
                       (float('nan'), 0., 1.), (0., float('inf'), 1.)):
            with self.subTest(target=target):
                follower = aim.LockFollow()
                self.assertLess(angle(follower.apply(base, target, .1), base), 1.e-5)
                self.assertEqual(follower.status, 'no_lock')
        follower = aim.LockFollow()
        self.assertLess(angle(follower.apply(base, direction(-90.), .1, enabled=False), base), 1.e-5)
        self.assertEqual(follower.status, 'inactive')

    def test_manual_priority_immediate_and_pause_before_resuming(self):
        follower = aim.LockFollow()
        actual = self.settle(follower, IDENTITY, direction(90.), seconds=6.)
        held = follower.apply(actual, direction(-90.), .02, manual=True)
        self.assertLess(angle(held, actual), 1.e-5)
        self.assertEqual(follower.status, 'manual')
        self.assertAlmostEqual(follower.pause, aim.MANUAL_PAUSE_SECONDS)
        for _ in range(13):
            held = follower.apply(held, direction(-90.), .02)
            self.assertLess(angle(held, actual), 1.e-5)
        for _ in range(5):
            held = follower.apply(held, direction(-90.), .02)
        self.assertGreater(angle(held, actual), .01)

    def test_lock_loss_does_not_restore_old_heading(self):
        follower = aim.LockFollow()
        actual = self.settle(follower, IDENTITY, direction(90.), seconds=8.)
        self.assertGreater(angle(actual, IDENTITY), 30.)
        held = actual
        for _ in range(100):
            held = follower.apply(held, None, .02)
            self.assertLess(angle(held, actual), 1.e-5)


class LockedTargetReaderTests(unittest.TestCase):
    def setUp(self):
        self.point = (240., 50., 900.)
        self.target = SimpleNamespace(id=27, spaceID=2, isAlive=Mock(return_value=True),
                                      position=(99., 99., 99.), velocity=(1000., 0., 0.))
        self.predict = Mock(return_value=self.point)
        self.handler = SimpleNamespace(ctrlModeName='arcade', isStarted=True,
                                       isDetached=False, getDesiredShotPoint=Mock())
        self.avatar = SimpleNamespace(playerVehicleID=7, spaceID=2,
            autoAimVehicle=self.target, inputHandler=self.handler,
            gunRotator=SimpleNamespace(predictLockedTargetShotPoint=self.predict),
            isForcedGuiControlMode=lambda: False, isObserver=lambda: False, autoAim=Mock())
        self.big = ModuleType('BigWorld')
        self.big.entity, self.big.target = Mock(return_value=self.target), Mock()
        modules = patch.dict(sys.modules, {'BigWorld': self.big})
        modules.start()
        self.addCleanup(modules.stop)

    def read(self):
        return aim.locked_target(self.avatar, 7)

    def test_arcade_sniper_native_point_without_extra_lead_or_selection(self):
        for mode in ('arcade', 'sniper'):
            self.handler.ctrlModeName = mode
            self.predict.reset_mock()
            self.assertEqual(self.read(), (27, self.point))
            self.predict.assert_called_once_with()
        self.handler.getDesiredShotPoint.assert_not_called()
        self.big.target.assert_not_called()
        self.avatar.autoAim.assert_not_called()

    def test_public_lock_absent_has_no_private_id_or_target_fallback(self):
        self.avatar.autoAimVehicle = None
        self.avatar._PlayerAvatar__autoAimVehID = 27
        self.avatar._PlayerAvatar__autoAimVehicle = self.target
        self.assertIsNone(self.read())
        del self.avatar.autoAimVehicle
        self.assertIsNone(self.read())
        self.predict.assert_not_called()
        self.handler.getDesiredShotPoint.assert_not_called()
        self.big.target.assert_not_called()
        self.avatar.autoAim.assert_not_called()

    def test_other_vehicle_inactive_contexts_do_not_predict(self):
        for reason in ('other_vehicle', 'strategic', 'arty', 'postmortem',
                       'stopped', 'detached', 'gui', 'observer'):
            with self.subTest(reason=reason):
                self.avatar.playerVehicleID = 7
                self.handler.ctrlModeName = 'arcade'
                self.handler.isStarted, self.handler.isDetached = True, False
                self.avatar.isForcedGuiControlMode = lambda: False
                self.avatar.isObserver = lambda: False
                if reason == 'other_vehicle':
                    self.avatar.playerVehicleID = 8
                elif reason in ('strategic', 'arty', 'postmortem'):
                    self.handler.ctrlModeName = reason
                elif reason == 'stopped':
                    self.handler.isStarted = False
                elif reason == 'detached':
                    self.handler.isDetached = True
                elif reason == 'gui':
                    self.avatar.isForcedGuiControlMode = lambda: True
                else:
                    self.avatar.isObserver = lambda: True
                self.predict.reset_mock()
                self.assertIsNone(self.read())
                self.predict.assert_not_called()
        self.assertIsNone(aim.locked_target(None, 7))

    def test_self_dead_cross_space_missing_id_do_not_predict(self):
        for reason in ('self', 'dead', 'cross_space', 'missing_id'):
            with self.subTest(reason=reason):
                target = SimpleNamespace(id=27, spaceID=2, isAlive=Mock(return_value=True))
                if reason == 'self':
                    target.id = 7
                elif reason == 'dead':
                    target.isAlive.return_value = False
                elif reason == 'cross_space':
                    target.spaceID = 3
                else:
                    del target.id
                self.avatar.autoAimVehicle = target
                self.predict.reset_mock()
                self.assertIsNone(self.read())
                self.predict.assert_not_called()

    def test_invalid_prediction_not_replaced_by_entity_position(self):
        for point in (None, (), (1., 2.), (float('nan'), 0., 1.), (0., float('inf'), 1.)):
            with self.subTest(point=point):
                self.predict.return_value = point
                self.assertIsNone(self.read())
        self.handler.getDesiredShotPoint.assert_not_called()
        self.big.target.assert_not_called()

    def test_missing_throwing_native_method_holds(self):
        for error in (RuntimeError('gone'), AttributeError('gone'), TypeError('gone')):
            self.predict.side_effect = error
            self.assertIsNone(self.read())
        del self.avatar.gunRotator.predictLockedTargetShotPoint
        self.assertIsNone(self.read())

    def test_lock_changed_during_native_prediction_is_discarded(self):
        replacement = SimpleNamespace(id=28, spaceID=2, isAlive=Mock(return_value=True))
        for new_target in (None, replacement):
            with self.subTest(new_target=new_target):
                self.avatar.autoAimVehicle = self.target
                def predict():
                    self.avatar.autoAimVehicle = new_target
                    return self.point
                self.predict.side_effect = predict
                self.assertIsNone(self.read())


class FlightLockFollowTests(unittest.TestCase):
    def setUp(self):
        from tests import test_workshop_j5_pitch as harness
        self.h = harness.PitchTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        self.target = SimpleNamespace(id=27, spaceID=2, isAlive=Mock(return_value=True))
        self.lock_point = None
        self.h.avatar.spaceID, self.h.avatar.autoAimVehicle = 2, None
        self.h.avatar.inputHandler.ctrlModeName = 'arcade'
        self.mouse_point = Mock(return_value=None)
        self.h.avatar.inputHandler.getDesiredShotPoint = self.mouse_point
        self.predict = Mock(side_effect=lambda: self.lock_point)
        self.muzzle = Mock(side_effect=lambda: (
            tuple(self.h.state.position[i] for i in range(3)), FORWARD))
        self.h.avatar.gunRotator = SimpleNamespace(
            predictLockedTargetShotPoint=self.predict, getCurShotPosition=self.muzzle)
        self.h.big.entity.side_effect = lambda ident: (
            self.h.vehicle if ident == 7 else self.target if ident == 27 else None)
        for code, name in enumerate(('KEY_A', 'KEY_D', 'KEY_Q', 'KEY_E'), 41):
            setattr(self.h.keys, name, code)
        runtime = patch.object(self.h.mod, 'aim_runtime', return_value=aim)
        runtime.start()
        self.addCleanup(runtime.stop)
        fixed = patch.object(self.h.mod, 'airspeed_step', side_effect=lambda speed, *args: speed)
        fixed.start()
        self.addCleanup(fixed.stop)

    def fly(self, altitude=10000., speed=150., pitch=0.):
        return self.h.fly(pitch=pitch, altitude=altitude, speed=speed)

    def lock(self, flight, yaw=90., elevation=0., distance=1.e6):
        ray = rotate(flight.orientation, direction(yaw, elevation))
        self.lock_point = tuple(self.h.state.position[i] + ray[i]*distance for i in range(3))
        self.h.avatar.autoAimVehicle = self.target

    def tick(self, flight, dt=.02, **keys):
        flags = dict(pull=False, push=False, left=False, right=False, yaw_left=False, yaw_right=False)
        flags.update(keys)
        return flight.step(self.h.drive, self.h.state, self.h.vehicle, dt, **flags)

    def advance(self, flight, count=100, dt=.02):
        for _ in range(count):
            self.tick(flight, dt=dt)

    def test_native_lock_owns_pose_and_bypasses_mouse_trim(self):
        flight = self.fly()
        initial = flight.orientation
        self.lock(flight)
        target = unit(tuple(self.lock_point[i]-self.h.state.position[i] for i in range(3)))
        self.mouse_point.return_value = tuple(self.h.state.position[i] +
            rotate(initial, direction(-6.))[i]*1000. for i in range(3))
        with patch.object(flight.aim_trim, 'apply', wraps=flight.aim_trim.apply) as mouse_apply:
            self.advance(flight, count=300)
        self.assertLess(separation(rotate(flight.orientation, FORWARD), target), 75.)
        self.assertGreater(angle(flight.orientation, initial), 16.)
        self.assertTrue(flight._lock_active)
        self.assertLess(angle(flight.aim_trim.offset, IDENTITY), 1.e-5)
        mouse_apply.assert_not_called()

    def test_engage_adopts_active_mouse_trim_without_recenter_snap(self):
        flight = self.fly()
        ray = rotate(flight.orientation, direction(4.))
        self.mouse_point.side_effect = lambda: tuple(
            self.h.state.position[i] + ray[i]*1000. for i in range(3))
        self.advance(flight)
        self.assertGreater(flight.aim_trim.correction_degrees, 1.)
        actual = flight.orientation
        self.lock(flight, yaw=70.)
        self.tick(flight)
        self.assertLessEqual(angle(flight.orientation, actual), math.hypot(45., 12.)*.02 + 1.e-5)
        self.assertLess(angle(flight.aim_trim.offset, IDENTITY), 1.e-5)
        self.assertTrue(flight._lock_active)

    def test_unlock_holds_then_resumes_nonaccumulating_mouse_trim(self):
        flight = self.fly()
        self.lock(flight)
        self.advance(flight, count=300)
        actual = flight.orientation
        self.h.avatar.autoAimVehicle = None
        self.mouse_point.side_effect = lambda: tuple(self.h.state.position[i] +
            rotate(flight.orientation, direction(6.))[i]*1000. for i in range(3))
        self.tick(flight)
        self.assertLess(angle(flight.orientation, actual), 1.e-5)
        self.assertFalse(flight._lock_active)
        for _ in range(12):
            self.tick(flight)
            self.assertLess(angle(flight.orientation, actual), 1.e-5)
        self.advance(flight, count=5)
        self.assertGreater(angle(flight.orientation, actual), .001)
        for _ in range(400):
            self.tick(flight)
            self.assertLessEqual(angle(flight.orientation, actual), 10. + 1.e-5)

    def test_six_manual_keys_and_cancelling_pairs_suppress_all_follow(self):
        cases = ({'pull': True}, {'push': True}, {'left': True}, {'right': True},
                 {'yaw_left': True}, {'yaw_right': True}, {'pull': True, 'push': True},
                 {'left': True, 'right': True}, {'yaw_left': True, 'yaw_right': True})
        for keys in cases:
            with self.subTest(keys=keys):
                flight = self.fly()
                self.lock(flight, yaw=75., elevation=-20.)
                self.advance(flight, count=25)
                actual = flight.orientation
                pitch = int(keys.get('pull', False))-int(keys.get('push', False))
                roll = int(keys.get('right', False))-int(keys.get('left', False))
                yaw = int(keys.get('yaw_right', False))-int(keys.get('yaw_left', False))
                expected = self.h.mod.q_step(actual, pitch, roll, .02, yaw)
                self.tick(flight, **keys)
                self.assertLess(angle(flight.orientation, expected), 1.e-5)
                self.assertEqual(flight.lock_follow.status, 'manual')
                self.assertLess(angle(flight.aim_trim.offset, IDENTITY), 1.e-5)

    def test_eased_manual_press_release_tail_keeps_auto_paused(self):
        self.h.mod.CONTROL_RISE_SECONDS, self.h.mod.CONTROL_RELEASE_SECONDS = .18, .12
        flight = self.fly()
        self.lock(flight)
        self.advance(flight, count=50)
        actual = flight.orientation
        endpoint, average = self.h.mod.eased_control(0., 1., .02)
        self.tick(flight, pull=True)
        self.assertLess(angle(flight.orientation, self.h.mod.q_step(actual, average, 0., .02)), 1.e-5)
        actual = flight.orientation
        unused, average = self.h.mod.eased_control(endpoint, 0., .02)
        self.tick(flight)
        self.assertLess(angle(flight.orientation, self.h.mod.q_step(actual, average, 0., .02)), 1.e-5)
        self.assertEqual(flight.lock_follow.status, 'manual')

    def test_speed_clearance_gates_remain_strict(self):
        for altitude, speed in ((10000., 100./3.6), (5., 150.)):
            with self.subTest(altitude=altitude, speed=speed):
                flight = self.fly(altitude=altitude, speed=speed)
                actual = flight.orientation
                self.lock(flight)
                self.tick(flight)
                self.assertLess(angle(flight.orientation, actual), 1.e-5)
                self.assertEqual(flight.lock_follow.status, 'inactive')
        flight = self.fly(altitude=5.001, speed=100./3.6 + .001)
        self.lock(flight)
        actual = flight.orientation
        self.tick(flight)
        self.assertGreater(angle(flight.orientation, actual), .01)

    def test_ground_lock_no_activation_and_zero_speed_yaw_survives(self):
        self.h.state.position.y, self.h.state.speed = 0., 150.
        self.h.avatar.autoAimVehicle = self.target
        self.lock_point = (10000., 1000., 10000.)
        for _ in range(10):
            self.h.drive._step(self.h.state, .02)
        self.assertFalse(hasattr(self.h.state, self.h.mod._SLOT))
        self.assertEqual(self.h.state.position.y, 0.)
        self.assertEqual(self.h.original.call_count, 10)
        self.h.state.speed = 0.
        initial_yaw = self.h.state.yaw
        self.h.down = {self.h.keys.KEY_Q}
        self.h.drive._step(self.h.state, .02)
        self.assertLess(self.h.state.yaw, initial_yaw)
        self.assertFalse(hasattr(self.h.state, self.h.mod._SLOT))

    def test_lock_sampled_once_and_current_position_used_each_substep(self):
        flight = self.fly()
        self.lock(flight, yaw=30., distance=1000.)
        records = []
        initial = tuple(self.h.state.position[i] for i in range(3))
        forward = rotate(flight.orientation, FORWARD)
        def hold(q, ray, dt, enabled=True, manual=False, target_id=None):
            records.append((ray, enabled, manual))
            flight.lock_follow.status = 'lock'
            return (0., 0.)
        with patch.object(flight.lock_follow, 'controls', side_effect=hold):
            self.tick(flight, dt=.1)
        self.predict.assert_called_once_with()
        self.assertEqual(len(records), 5)
        for index, (ray, enabled, manual) in enumerate(records):
            origin = tuple(initial[i] + forward[i]*150.*.02*index for i in range(3))
            expected = unit(tuple(self.lock_point[i]-origin[i] for i in range(3)))
            self.assertLess(separation(ray, expected), 1.e-5)
            self.assertTrue(enabled)
            self.assertFalse(manual)
        self.assertGreater(separation(records[0][0], records[-1][0]), .05)

    def test_fixed_local_muzzle_offset_rotates_with_current_pose(self):
        flight = self.fly()
        local_muzzle = (8., 3., 10.)
        self.muzzle.side_effect = lambda: (tuple(self.h.state.position[i] +
            rotate(flight.orientation, local_muzzle)[i] for i in range(3)), FORWARD)
        self.lock(flight, yaw=70., elevation=15., distance=500.)
        records = []
        original_controls = flight.lock_follow.controls
        def observe(q, ray, dt, enabled=True, manual=False, target_id=None):
            origin = tuple(self.h.state.position[i] + rotate(q, local_muzzle)[i] for i in range(3))
            expected = unit(tuple(self.lock_point[i]-origin[i] for i in range(3)))
            records.append(separation(ray, expected))
            return original_controls(q, ray, dt, enabled, manual, target_id)
        with patch.object(flight.lock_follow, 'controls', side_effect=observe):
            self.tick(flight, dt=.1)
        self.assertEqual(len(records), 5)
        self.assertLess(max(records), 1.e-5)

    def test_target_prediction_refreshes_next_outer_tick(self):
        flight = self.fly()
        self.lock(flight, yaw=40.)
        records = []
        def hold(q, ray, dt, enabled=True, manual=False, target_id=None):
            records.append(ray)
            flight.lock_follow.status = 'lock'
            return (0., 0.)
        with patch.object(flight.lock_follow, 'controls', side_effect=hold):
            self.tick(flight)
            self.lock(flight, yaw=-40.)
            self.tick(flight)
        self.assertEqual(self.predict.call_count, 2)
        self.assertGreater(separation(records[0], records[1]), 70.)

    def test_invalid_prediction_holds_without_stale_chase(self):
        flight = self.fly()
        self.lock(flight)
        self.advance(flight, count=100)
        actual = flight.orientation
        self.lock_point = None
        self.advance(flight, count=100)
        self.assertLess(angle(flight.orientation, actual), 1.e-5)

    def test_lock_two_metre_cutoff_separate_from_mouse_twenty_five(self):
        for distance, moves in ((10., True), (1.99, False)):
            flight = self.fly()
            self.lock(flight, distance=distance)
            actual = flight.orientation
            self.tick(flight)
            if moves:
                self.assertGreater(angle(flight.orientation, actual), .01)
            else:
                self.assertLess(angle(flight.orientation, actual), 1.e-5)

    def test_detached_gui_observer_hold_pose(self):
        for reason in ('detached', 'gui', 'observer'):
            with self.subTest(reason=reason):
                self.h.avatar.inputHandler.isDetached = False
                self.h.avatar.isForcedGuiControlMode = lambda: False
                self.h.avatar.isObserver = lambda: False
                flight = self.fly()
                self.lock(flight)
                self.advance(flight, count=10)
                actual = flight.orientation
                if reason == 'detached':
                    self.h.avatar.inputHandler.isDetached = True
                elif reason == 'gui':
                    self.h.avatar.isForcedGuiControlMode = lambda: True
                else:
                    self.h.avatar.isObserver = lambda: True
                self.tick(flight)
                self.assertLess(angle(flight.orientation, actual), 1.e-5)

    def test_descending_landing_handover_unchanged(self):
        flight = self.fly(altitude=2., pitch=-.3)
        self.lock(flight)
        self.tick(flight)
        self.assertFalse(hasattr(self.h.state, self.h.mod._SLOT))
        self.assertEqual(self.h.state.attitude, (0., 0.))
        self.assertEqual(self.h.state.vSpeed, 0.)
        self.assertEqual(self.h.state._j5StallVelocity, 0.)
        self.assertEqual(self.h.state._j5AimStatus, 'ground')


if __name__ == '__main__':
    unittest.main()
