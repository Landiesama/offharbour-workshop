"""Independent behavioral checks for bounded, pilot-relative mouse trim."""
import importlib.util
import math
from pathlib import Path
import unittest


_spec = importlib.util.spec_from_file_location(
    '_j5_aim_assist_tested', Path(__file__).resolve().parents[1] /
    'tank_workshop' / 'j5_aim_assist.py')
aim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(aim)


def mul(a, b):
    w, x, y, z = a
    v, i, j, k = b
    return (w*v-x*i-y*j-z*k, w*i+x*v+y*k-z*j,
            w*j-x*k+y*v+z*i, w*k+x*j-y*i+z*v)


def inverse(q):
    return q[0], -q[1], -q[2], -q[3]


def rotate(q, vector):
    return mul(mul(q, (0.,) + tuple(vector)), inverse(q))[1:]


def angle(a, b):
    dot = min(1., max(-1., abs(sum(x*y for x, y in zip(a, b)))))
    return math.degrees(2. * math.acos(dot))


def axis_angle(axis, degrees):
    half = math.radians(degrees) / 2.
    return (math.cos(half),) + tuple(v*math.sin(half) for v in axis)


def direction(yaw=0., elevation=0.):
    y, p = math.radians(yaw), math.radians(elevation)
    return math.sin(y)*math.cos(p), math.sin(p), math.cos(y)*math.cos(p)


def separation(a, b):
    return math.degrees(math.acos(min(1., max(-1., sum(x*y for x, y in zip(a, b))))))


class TrimMathTests(unittest.TestCase):
    def settle(self, trim, base, target, seconds=3., dt=.02):
        actual = base
        for _ in range(int(round(seconds/dt))):
            actual = trim.apply(base, target, dt)
        return actual

    def test_small_mouse_point_improves_forward_alignment(self):
        trim = aim.Trim()
        point = (40., 30., 1000.)
        target = aim.direction_to(point, (0., 0., 0.))
        before = separation((0., 0., 1.), target)
        actual = self.settle(trim, aim.IDENTITY, target)
        after = separation(rotate(actual, (0., 0., 1.)), target)
        self.assertLess(after, before / 4.)
        self.assertGreater(angle(actual, aim.IDENTITY), 1.)

    def test_camera_feedback_cannot_accumulate_beyond_pilot_relative_cap(self):
        trim = aim.Trim()
        actual = aim.IDENTITY
        for _ in range(1500):
            base = trim.base_orientation(actual)
            # Deliberately chase a point that remains six degrees to the right
            # of the already assisted pose, the positive-feedback worst case.
            target = rotate(actual, direction(yaw=6.))
            actual = trim.apply(base, target, .02)
            self.assertLessEqual(angle(actual, aim.IDENTITY), aim.MAX_CORRECTION_DEGREES + 1.e-6)
            self.assertLessEqual(angle(base, aim.IDENTITY), 1.e-5)

    def test_doubled_range_tracks_thirteen_degrees_but_caps_at_ten(self):
        trim = aim.Trim()
        actual = self.settle(trim, aim.IDENTITY, direction(yaw=13.), seconds=5.)
        self.assertEqual(trim.status, 'tracking')
        self.assertGreater(angle(actual, aim.IDENTITY), 9.7)
        self.assertLessEqual(angle(actual, aim.IDENTITY), 10.+1.e-6)
        actual = self.settle(trim, aim.IDENTITY, direction(yaw=16.01), seconds=5.)
        self.assertEqual(trim.status, 'outside_cone')
        self.assertLess(angle(actual, aim.IDENTITY), .001)

    def test_outside_cone_behind_missing_and_invalid_are_neutral(self):
        for target in (direction(yaw=aim.CAPTURE_DEGREES+.01),
                       direction(elevation=-aim.CAPTURE_DEGREES-1.),
                       (0., 0., -1.), None, (0., 0., 0.),
                       (float('nan'), 0., 1.), (0., float('inf'), 1.)):
            with self.subTest(target=target):
                trim = aim.Trim()
                self.settle(trim, aim.IDENTITY, direction(yaw=3.))
                actual = self.settle(trim, aim.IDENTITY, target, seconds=5.)
                self.assertLess(angle(actual, aim.IDENTITY), .001)
                self.assertNotEqual(trim.status, 'tracking')

    def test_pitch_yaw_and_bank_are_local_to_a_rolled_aircraft(self):
        trim = aim.Trim()
        base = axis_angle((0., 0., 1.), 120.)
        target = rotate(base, direction(yaw=4., elevation=3.))
        actual = self.settle(trim, base, target)
        local = mul(inverse(base), actual)
        nose = rotate(local, (0., 0., 1.))
        right = rotate(local, (1., 0., 0.))
        self.assertGreater(nose[0], 0.)
        self.assertGreater(nose[1], 0.)
        self.assertLess(right[1], 0.)
        self.assertLessEqual(angle(actual, base), aim.MAX_CORRECTION_DEGREES + 1.e-6)
        self.assertLess(separation(rotate(actual, (0., 0., 1.)), target),
                        separation(rotate(base, (0., 0., 1.)), target))

    def test_each_update_respects_four_degree_per_second_rate(self):
        for dt in (.005, .02, .1):
            with self.subTest(dt=dt):
                trim = aim.Trim()
                actual = aim.IDENTITY
                for target in (direction(yaw=7.), direction(yaw=-7.), None):
                    for _ in range(200):
                        previous = actual
                        actual = trim.apply(aim.IDENTITY, target, dt)
                        self.assertLessEqual(angle(actual, previous),
                                             4.*dt + 1.e-6)

    def test_manual_takeover_rebases_actual_without_a_snap_and_pauses(self):
        trim = aim.Trim()
        actual = self.settle(trim, aim.IDENTITY, direction(yaw=4.))
        self.assertGreater(angle(actual, aim.IDENTITY), 1.)
        base = trim.base_orientation(actual, manual=True)
        self.assertLess(angle(base, actual), 1.e-5)
        result = trim.apply(base, direction(yaw=-4.), .02, manual=True)
        self.assertLess(angle(result, actual), 1.e-5)
        for _ in range(14):
            result = trim.apply(base, direction(yaw=-4.), .02)
            self.assertLess(angle(result, actual), 1.e-5)
        for _ in range(3):
            result = trim.apply(base, direction(yaw=-3.), .02)
        self.assertGreater(angle(result, actual), .001)

    def test_centered_point_does_not_auto_level_a_120_degree_bank(self):
        trim = aim.Trim()
        base = axis_angle((0., 0., 1.), 120.)
        target = rotate(base, (0., 0., 1.))
        actual = self.settle(trim, base, target, seconds=10.)
        self.assertLess(angle(actual, base), 1.e-5)

    def test_point_inside_point15_degree_deadzone_does_not_move(self):
        for yaw, pitch in ((.1, 0.), (0., -.1), (.05, .05)):
            trim = aim.Trim()
            actual = self.settle(trim, aim.IDENTITY, direction(yaw, pitch))
            self.assertLess(angle(actual, aim.IDENTITY), 1.e-5)

    def test_invalid_and_near_world_points_have_no_direction(self):
        for point in (None, (0., 0., 0.), (0., 0., 24.99),
                      (float('nan'), 0., 1000.)):
            self.assertIsNone(aim.direction_to(point, (0., 0., 0.)))
        self.assertEqual(aim.direction_to((0., 0., 25.), (0., 0., 0.)),
                         (0., 0., 1.))


class MouseIntentReaderTests(unittest.TestCase):
    def avatar(self, mode='arcade', point=(40., 30., 1000.)):
        from types import SimpleNamespace
        from unittest.mock import Mock
        handler = SimpleNamespace(ctrlModeName=mode, isStarted=True,
                                  isDetached=False,
                                  getDesiredShotPoint=Mock(return_value=point))
        return SimpleNamespace(playerVehicleID=7, inputHandler=handler,
                               isForcedGuiControlMode=lambda: False,
                               isObserver=lambda: False)

    def test_muzzle_origin_uses_finite_position_and_falls_back_on_invalid(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        fallback = (10., 100., 20.)
        muzzle = (12., 101., 25.)
        getter = Mock(return_value=(muzzle, (0., 0., 900.)))
        avatar = SimpleNamespace(gunRotator=SimpleNamespace(getCurShotPosition=getter))
        self.assertEqual(aim.mouse_origin(avatar, fallback), muzzle)
        for invalid in ((float('nan'), 101., 25.), (12., float('inf'), 25.),
                        None, (), (1., 2.)):
            with self.subTest(invalid=invalid):
                getter.return_value = (invalid, (0., 0., 900.))
                self.assertEqual(aim.mouse_origin(avatar, fallback), fallback)
        getter.side_effect = RuntimeError('rotator unavailable')
        self.assertEqual(aim.mouse_origin(avatar, fallback), fallback)
        self.assertEqual(aim.mouse_origin(None, fallback), fallback)
        self.assertIsNone(aim.mouse_origin(None, (float('nan'), 0., 0.)))

    def test_arcade_and_sniper_read_player_intent(self):
        for mode in ('arcade', 'sniper'):
            avatar = self.avatar(mode)
            self.assertEqual(aim.mouse_point(avatar, 7), (40., 30., 1000.))
            avatar.inputHandler.getDesiredShotPoint.assert_called_once_with()

    def test_other_modes_detach_chat_observer_and_other_vehicle_do_not_read(self):
        for change in ('strategic', 'arty', 'postmortem', 'detached',
                       'stopped', 'chat', 'observer', 'other_vehicle'):
            with self.subTest(change=change):
                avatar = self.avatar()
                vehicleid = 7
                if change in ('strategic', 'arty', 'postmortem'):
                    avatar.inputHandler.ctrlModeName = change
                elif change == 'detached':
                    avatar.inputHandler.isDetached = True
                elif change == 'stopped':
                    avatar.inputHandler.isStarted = False
                elif change == 'chat':
                    avatar.isForcedGuiControlMode = lambda: True
                elif change == 'observer':
                    avatar.isObserver = lambda: True
                else:
                    vehicleid = 8
                self.assertIsNone(aim.mouse_point(avatar, vehicleid))
                avatar.inputHandler.getDesiredShotPoint.assert_not_called()

    def test_none_intent_does_not_fall_back_to_camera(self):
        import sys
        from types import ModuleType
        from unittest.mock import Mock, patch
        cameras = ModuleType('AvatarInputHandler.cameras')
        cameras.getWorldRayAndPosition = Mock(return_value=((0., 0., 1.), (0., 0., 0.)))
        handler_package = ModuleType('AvatarInputHandler')
        handler_package.cameras = cameras
        with patch.dict(sys.modules, {'AvatarInputHandler': handler_package,
                                     'AvatarInputHandler.cameras': cameras}):
            self.assertIsNone(aim.mouse_point(self.avatar(point=None), 7))
        cameras.getWorldRayAndPosition.assert_not_called()


class FlightIntegrationTests(unittest.TestCase):
    def setUp(self):
        from tests import test_workshop_j5_pitch as harness
        from unittest.mock import patch
        self.h = harness.PitchTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        self.h.avatar.inputHandler.ctrlModeName = 'arcade'
        self.h.avatar.inputHandler.getDesiredShotPoint = lambda: (50., 100., 1000.)
        runtime = patch.object(self.h.mod, 'aim_runtime', return_value=aim)
        runtime.start()
        self.addCleanup(runtime.stop)
        fixed_speed = patch.object(self.h.mod, 'airspeed_step', side_effect=lambda speed, *args: speed)
        fixed_speed.start()
        self.addCleanup(fixed_speed.stop)

    def test_ground_no_implicit_flight(self):
        self.h.state.position.y = 0.
        self.h.state.speed = 150.
        initial_y = self.h.state.position.y
        for _ in range(50):
            self.h.drive._step(self.h.state, .02)
        self.assertFalse(hasattr(self.h.state, self.h.mod._SLOT))
        self.assertEqual(self.h.state.position.y, initial_y)
        self.assertEqual(self.h.original.call_count, 50)

    def test_existing_flight_trim_disabled_at_ground_or_at_100_kmh(self):
        for altitude, speed in ((10000., 100./3.6), (2., 150.)):
            with self.subTest(altitude=altitude, speed=speed):
                flight = self.h.fly(altitude=altitude, speed=speed)
                target = rotate(flight.orientation, direction(yaw=4.))
                self.h.avatar.inputHandler.getDesiredShotPoint = lambda: tuple(
                    self.h.state.position[i] + target[i]*1000. for i in range(3))
                self.h.tick(flight, dt=.02)
                self.assertLess(flight.aim_trim.correction_degrees, 1.e-5)
                self.assertEqual(flight.aim_trim.status, 'inactive')

    def test_manual_priority_and_mouse_trim_during_existing_flight(self):
        flight = self.h.fly(altitude=10000., speed=150.)
        target = rotate(flight.orientation, direction(yaw=4.))
        self.h.avatar.inputHandler.getDesiredShotPoint = lambda: tuple(
            self.h.state.position[i] + target[i]*1000. for i in range(3))
        for _ in range(100):
            self.h.tick(flight, dt=.02)
        self.assertGreater(flight.aim_trim.correction_degrees, .5)
        actual = flight.orientation
        self.h.tick(flight, pull=True, dt=.02)
        self.assertEqual(flight.aim_trim.status, 'manual')
        self.assertLess(flight.aim_trim.correction_degrees, 1.e-5)
        expected = mul(actual, axis_angle((1., 0., 0.), -20.*.02))
        self.assertLess(angle(flight.orientation, expected), 1.e-5)


if __name__ == '__main__':
    unittest.main()
