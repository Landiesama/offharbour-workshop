"""Isolated pitch-flight contracts; Python 3 unittest, no client required."""
import importlib.util
import math
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


class Vector3:
    def __init__(self, x=0., y=0., z=0.):
        if isinstance(x, Vector3):
            x, y, z = x.x, x.y, x.z
        elif isinstance(x, (tuple, list)):
            x, y, z = x
        self.x, self.y, self.z = float(x), float(y), float(z)

    def __add__(self, other):
        return Vector3(self.x + other.x, self.y + other.y, self.z + other.z)

    def __sub__(self, other):
        return Vector3(self.x - other.x, self.y - other.y, self.z - other.z)

    def __mul__(self, value):
        return Vector3(self.x * value, self.y * value, self.z * value)

    __rmul__ = __mul__

    def __truediv__(self, value):
        return self * (1. / value)

    def dot(self, other):
        return self.x * other.x + self.y * other.y + self.z * other.z

    @property
    def lengthSquared(self):
        return self.dot(self)

    @property
    def length(self):
        return math.sqrt(self.lengthSquared)

    def normalise(self):
        length = self.length
        if length:
            self.x, self.y, self.z = self.x / length, self.y / length, self.z / length

    def __getitem__(self, i):
        return (self.x, self.y, self.z)[i]

    def __setitem__(self, i, value):
        setattr(self, ('x', 'y', 'z')[i], float(value))


class PitchTests(unittest.TestCase):
    def setUp(self):
        self.down = set()
        self.avatar = types.SimpleNamespace(playerVehicleID=7,
            inputHandler=types.SimpleNamespace(isStarted=True, isDetached=False),
            isForcedGuiControlMode=lambda: False, isObserver=lambda: False)
        self.vehicle = types.SimpleNamespace(id=7, filter=types.SimpleNamespace(input=Mock()))
        self.state = types.SimpleNamespace(isPlayer=True, vehicleID=7, spaceID=2,
            descriptor=types.SimpleNamespace(type=types.SimpleNamespace(name='china:Ch_J5Ground')),
            position=Vector3(10., 100., 20.), speed=150., yaw=.4,
            attitude=(0., 0.), attitudeTarget=(0., 0.), attitudeVel=(0., 0.),
            rotationDir=1, rotationSpeed=1., movementDir=1, ticks=0,
            airborne=False, vSpeed=0., _j5Throttle=.5)
        self.big = types.ModuleType('BigWorld')
        self.big.player = Mock(side_effect=lambda: self.avatar)
        self.big.entity = Mock(side_effect=lambda ident: self.vehicle if ident == 7 else None)
        self.big.time = Mock(return_value=42.)
        self.big.isKeyDown = lambda code: code in self.down
        self.keys = types.ModuleType('Keys')
        for i, name in enumerate(('KEY_S', 'KEY_W', 'KEY_SPACE', 'KEY_LCONTROL', 'KEY_RCONTROL'), 1):
            setattr(self.keys, name, i)
        self.battle = types.ModuleType('battle')
        self.battle.isInBattle = Mock(return_value=True)
        self.battle.arenaLive = Mock(return_value=True)
        self.drive = types.ModuleType('drive')
        self.original = Mock(return_value='native-step')
        self.drive._step = self.original
        self.drive._states = {7: self.state}
        self.drive._isAlive = Mock(return_value=True)
        self.drive._groundHeight = Mock(return_value=0.)
        self.drive._animate = Mock()
        self.drive._teleport = Mock()
        self.drive._noError = Mock(side_effect=lambda: Vector3())
        self.drive.config = types.SimpleNamespace(BATTLE_DRIVE_USE_TELEPORT=True,
            BATTLE_DRIVE_INPUT_DIRECTION=True, BATTLE_DRIVE_YAW_COMPONENT=2,
            BATTLE_DRIVE_PITCH_COMPONENT=1, BATTLE_DRIVE_ROLL_COMPONENT=0)
        hooks = types.ModuleType('hooks')
        def override(owner, name):
            def apply(fn):
                original = getattr(owner, name)
                setattr(owner, name, lambda *a, **kw: fn(original, *a, **kw))
                return fn
            return apply
        hooks.override = override
        self.avatar_module = types.ModuleType('Avatar')
        self.original_key = Mock(return_value='native-key')
        self.avatar_module.PlayerAvatar = type('PlayerAvatar', (), {'handleKey': self.original_key})
        gui, mods = types.ModuleType('gui'), types.ModuleType('gui.mods')
        offhangar = types.ModuleType('gui.mods.offhangar2')
        offhangar.battle, offhangar.drive, offhangar.hooks = self.battle, self.drive, hooks
        self.terrain = types.ModuleType('terrain')
        self.terrain.groundY = Mock(return_value=0.)
        offhangar.terrain = self.terrain
        modules = {'BigWorld': self.big, 'Math': types.SimpleNamespace(Vector3=Vector3),
                   'Keys': self.keys, 'Avatar': self.avatar_module, 'gui': gui,
                   'gui.mods': mods, 'gui.mods.offhangar2': offhangar}
        self.modules_patch = patch.dict(sys.modules, modules)
        self.modules_patch.start()
        self.addCleanup(self.modules_patch.stop)
        root = Path(__file__).resolve().parents[1] / 'tank_workshop'
        self.throttle = self.load('gui.mods.mod_zzzzz_j5_throttle', root / 'j5_throttle.py')
        self.throttle.init = Mock()
        mods.mod_zzzzz_j5_throttle = self.throttle
        sys.modules['gui.mods.mod_zzzzz_j5_throttle'] = self.throttle
        self.addCleanup(sys.modules.pop, 'gui.mods.mod_zzzzz_j5_throttle', None)
        self.mod = self.load('_j5_pitch_tested', root / 'j5_pitch.py')
        # These legacy flight-math contracts deliberately assume instant controls.
        # Shared roll/native/render fixtures inherit this opt-out; easing contracts
        # load a fresh module with its actual defaults in test_workshop_j5_easing.
        self.mod.CONTROL_RISE_SECONDS = 0.
        self.mod.CONTROL_RELEASE_SECONDS = 0.
        self.mod.init()

    @staticmethod
    def load(name, path):
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def fly(self, pitch=0., altitude=100., speed=150.):
        self.state.position.y = altitude
        self.state.speed = speed
        self.state.attitude = (-pitch, 0.)
        flight = self.mod.Flight(self.state, 0.)
        setattr(self.state, self.mod._SLOT, flight)
        return flight

    def tick(self, flight, pull=False, push=False, dt=.1):
        return flight.step(self.drive, self.state, self.vehicle, dt, pull, push)

    def test_pitch_threshold_strictly_above_100_kmh(self):
        for speed in (0., -10., 100. / 3.6):
            with self.subTest(speed=speed):
                self.assertEqual(self.mod.pitch_step(.2, True, False, speed, 1.), .2)
        self.assertGreater(self.mod.pitch_step(.2, True, False, 100. / 3.6 + 1.e-6, 1.), .2)

    def test_s_positive_w_negative_release_hold_and_both_cancel(self):
        rate = math.radians(20.)
        self.assertAlmostEqual(self.mod.pitch_step(0., True, False, 100., 1.), rate)
        self.assertAlmostEqual(self.mod.pitch_step(0., False, True, 100., 1.), -rate)
        for pull, push in ((False, False), (True, True)):
            self.assertEqual(self.mod.pitch_step(.7, pull, push, 100., 1.), .7)
        self.assertEqual(self.mod.pitch_step(.7, True, False, 100., -1.), .7)

    def test_pitch_has_no_angular_stop_after_full_revolution(self):
        angle = 0.
        for _ in range(400):
            angle = self.mod.pitch_step(angle, True, False, 200., .1)
        self.assertGreater(angle, 2. * math.pi)
        self.assertAlmostEqual(angle, math.radians(800.))
        for _ in range(800):
            angle = self.mod.pitch_step(angle, False, True, 200., .1)
        self.assertLess(angle, -2. * math.pi)

    def test_flight_pull_gains_real_height_and_push_descends(self):
        for pull, push, sign in ((True, False, 1), (False, True, -1)):
            with self.subTest(pull=pull):
                flight = self.fly()
                start = self.state.position.y
                for _ in range(10):
                    self.tick(flight, pull, push)
                self.assertGreater(sign * (self.state.position.y - start), 1.)
                self.assertGreater(sign * flight.pitch, 0.)
                self.assertAlmostEqual(self.state.attitude[0], -flight.pitch)

    def test_flight_release_and_both_hold_attitude(self):
        for pull, push in ((False, False), (True, True)):
            flight = self.fly(pitch=.3)
            self.tick(flight, pull, push)
            self.assertAlmostEqual(flight.pitch, .3)

    def test_flight_orientation_overrides_stale_native_yaw_and_attitude(self):
        flight = self.fly(pitch=.2)
        flight.roll = .6
        yaw = self.state.yaw
        self.state.yaw = 2.
        self.state.attitude = (.8, 1.)
        self.tick(flight)
        self.assertAlmostEqual(self.state.yaw, yaw)
        self.assertAlmostEqual(self.state.attitude[0], -.2)
        self.assertAlmostEqual(self.state.attitude[1], -.6)
        self.assertEqual(self.state.attitudeTarget, self.state.attitude)
        self.assertEqual((self.state.rotationDir, self.state.rotationSpeed), (0, 0))
        direction = self.drive._teleport.call_args.args[2]
        self.assertAlmostEqual(direction.z, yaw)
        self.assertAlmostEqual(direction.x, -.6)
        self.assertLess(direction.y, 0., 'Engine negative pitch must publish nose-up pull')

    def test_publish_pitch_sign_for_every_native_output_path(self):
        cfg = self.drive.config
        for teleport, input_direction in ((True, True), (False, True), (False, False)):
            for pitch in (.4, -.4):
                with self.subTest(teleport=teleport, input_direction=input_direction, pitch=pitch):
                    cfg.BATTLE_DRIVE_USE_TELEPORT = teleport
                    cfg.BATTLE_DRIVE_INPUT_DIRECTION = input_direction
                    self.mod.publish(self.drive, self.state, self.vehicle, pitch)
                    if teleport:
                        direction = self.drive._teleport.call_args.args[2]
                    else:
                        args = self.vehicle.filter.input.call_args.args
                        direction = args[5] if input_direction else args[4]
                    self.assertAlmostEqual(direction.y, -pitch)
                    self.assertAlmostEqual(direction.z, self.state.yaw)
                    self.assertEqual(direction.x, 0.)

    def test_airspeed_retains_forward_cap_and_nonnegative_air_speed(self):
        cap = self.throttle.FORWARD_KMH / 3.6
        for speed in (0., 100., cap, cap * 2.):
            for pitch in (-math.pi / 2., 0., math.pi / 2.):
                for output in (-.1, 0., 1.):
                    with self.subTest(speed=speed, pitch=pitch, output=output):
                        result = self.mod.airspeed_step(speed, output, pitch, .1)
                        self.assertGreaterEqual(result, 0.)
                        self.assertLessEqual(result, cap)
        flight = self.fly(pitch=-.4, altitude=10000., speed=cap)
        for _ in range(200):
            self.tick(flight)
            self.assertLessEqual(self.state.speed, cap)

    def test_activation_threshold_and_exclusive_pitch_key(self):
        for speed, keys, activates in ((100. / 3.6, ('KEY_S',), False),
                (100. / 3.6 + .001, ('KEY_S',), True),
                (100., ('KEY_W',), True), (100., (), False),
                (100., ('KEY_S', 'KEY_W'), False)):
            with self.subTest(speed=speed, keys=keys):
                if hasattr(self.state, self.mod._SLOT):
                    delattr(self.state, self.mod._SLOT)
                self.down = {getattr(self.keys, key) for key in keys}
                self.state.speed = speed
                self.assertEqual(self.drive._step(self.state, .1), 'native-step')
                self.assertEqual(hasattr(self.state, self.mod._SLOT), activates)

    def test_non_player_and_other_vehicle_delegate_without_flight(self):
        self.down.add(self.keys.KEY_S)
        for player, name in ((False, 'china:Ch_J5Ground'), (True, 'other:tank')):
            self.state.isPlayer = player
            self.state.descriptor.type.name = name
            self.assertEqual(self.drive._step(self.state, .1), 'native-step')
            self.assertFalse(hasattr(self.state, self.mod._SLOT))
        self.assertEqual(self.original.call_count, 2)

    def test_invalid_vehicle_and_countdown_clear_active_flight_and_delegate(self):
        for reason in ('missing', 'dead', 'filter', 'outside', 'countdown'):
            with self.subTest(reason=reason):
                self.big.entity.side_effect = lambda ident: self.vehicle
                self.drive._isAlive.return_value = True
                self.vehicle.filter = types.SimpleNamespace(input=Mock())
                self.battle.isInBattle.return_value = True
                self.battle.arenaLive.return_value = True
                self.fly()
                if reason == 'missing':
                    self.big.entity.side_effect = lambda ident: None
                elif reason == 'dead':
                    self.drive._isAlive.return_value = False
                elif reason == 'filter':
                    self.vehicle.filter = None
                elif reason == 'outside':
                    self.battle.isInBattle.return_value = False
                else:
                    self.battle.arenaLive.return_value = False
                self.assertEqual(self.drive._step(self.state, .1), 'native-step')
                self.assertFalse(hasattr(self.state, self.mod._SLOT))
                self.assertIsNone(self.state._j5AGL)

    def test_detached_or_missing_avatar_does_not_activate(self):
        self.down.add(self.keys.KEY_S)
        self.avatar.inputHandler.isDetached = True
        self.drive._step(self.state, .1)
        self.assertFalse(hasattr(self.state, self.mod._SLOT))
        self.avatar = None
        self.drive._step(self.state, .1)
        self.assertFalse(hasattr(self.state, self.mod._SLOT))

    def test_space_and_either_ctrl_keep_throttle_control_in_air(self):
        flight = self.fly()
        for keys, expected in ((('KEY_SPACE',), .51), ((), .51),
                (('KEY_LCONTROL',), .50), (('KEY_RCONTROL',), .49),
                (('KEY_SPACE', 'KEY_LCONTROL'), .49)):
            self.down = {getattr(self.keys, key) for key in keys}
            self.drive._step(self.state, .1)
            self.assertAlmostEqual(self.state._j5Throttle, expected)
            self.assertIs(getattr(self.state, self.mod._SLOT), flight)
        self.assertEqual(self.original.call_count, 0)

    def test_detached_airborne_input_holds_throttle_and_pitch(self):
        flight = self.fly(pitch=.2)
        self.avatar.inputHandler.isDetached = True
        self.down = {self.keys.KEY_SPACE, self.keys.KEY_S}
        self.drive._step(self.state, .1)
        self.assertEqual(self.state._j5Throttle, .5)
        self.assertEqual(flight.pitch, .2)

    def test_pitch_key_consumption_is_player_and_input_scoped(self):
        handle = self.avatar_module.PlayerAvatar.handleKey
        for key in (self.keys.KEY_S, self.keys.KEY_W):
            for pressed in (True, False):
                self.assertTrue(handle(self.avatar, pressed, key, 0))
        self.assertEqual(handle(self.avatar, True, self.keys.KEY_SPACE, 0), 'native-key')
        self.avatar.inputHandler.isDetached = True
        self.assertEqual(handle(self.avatar, True, self.keys.KEY_S, 0), 'native-key')
        self.avatar.inputHandler.isDetached = False
        self.state.isPlayer = False
        self.assertEqual(handle(self.avatar, True, self.keys.KEY_W, 0), 'native-key')

    def test_init_is_idempotent_and_uses_existing_throttle_alias(self):
        step = self.drive._step
        handle = self.avatar_module.PlayerAvatar.handleKey
        self.mod.init()
        self.assertIs(self.drive._step, step)
        self.assertIs(self.avatar_module.PlayerAvatar.handleKey, handle)
        self.throttle.init.assert_called_once_with()
        self.assertIs(self.mod.throttle, self.throttle)

    def test_optional_native_collision_methods_may_be_absent(self):
        flight = self.fly()
        self.tick(flight, True)
        self.assertGreater(self.state.position.y, 100.)
        self.drive._resolveVehicleCollisions = None
        self.drive._resolveStaticHullCollisions = None
        self.tick(flight, True)
        self.assertGreater(self.state.position.y, 100.)

    def test_vehicle_separation_hit_retains_native_impulse_speed(self):
        def separate(state, proposed, dt):
            state.speed *= .99
            proposed.x += .01
            return proposed, True
        self.drive._resolveVehicleCollisions = Mock(side_effect=separate)
        flight = self.fly()
        self.tick(flight, True)
        self.assertGreater(self.drive._resolveVehicleCollisions.call_count, 0)
        self.assertGreater(self.state.speed, 140.)
        self.assertLess(self.state.speed, 150.)
        self.assertGreater(self.state.position.y, 100.)

    def test_takeoff_never_calls_tank_ground_static_hull_resolver(self):
        def tank_ground_contact(state, proposed, previous):
            state.speed = 0.
            return proposed, True
        self.drive._resolveStaticHullCollisions = Mock(side_effect=tank_ground_contact)
        self.big.wg_collideSegment = Mock(return_value=None)
        flight = self.fly(altitude=1., speed=112.5 / 3.6)
        self.state._j5Throttle = 1.
        for _ in range(10):
            self.tick(flight, True)
        self.drive._resolveStaticHullCollisions.assert_not_called()
        self.assertGreater(self.state.speed * 3.6, 100.)
        self.assertGreater(self.state.position.y, 1.)
        self.assertIs(getattr(self.state, self.mod._SLOT), flight)

    def segment_hit(self, normal):
        def collide(space, start, end, *args):
            point = Vector3((start.x + end.x) / 2.,
                            (start.y + end.y) / 2.,
                            (start.z + end.z) / 2.)
            return types.SimpleNamespace(closestPoint=point, normal=normal)
        self.big.wg_collideSegment = Mock(side_effect=collide)

    def test_logged_112_kmh_takeoff_with_vehicle_separation_keeps_climbing(self):
        def separate(state, proposed, dt):
            proposed.x += .001
            return proposed, True
        self.drive._resolveVehicleCollisions = Mock(side_effect=separate)
        self.drive._resolveStaticHullCollisions = Mock(side_effect=AssertionError('tank ground sweep called'))
        self.segment_hit(Vector3(0., 1., 0.))
        flight = self.fly(pitch=.1443, altitude=1., speed=112.5 / 3.6)
        self.state._j5Throttle = 1.
        self.down = {self.keys.KEY_S}
        for _ in range(10):
            self.drive._step(self.state, .1)
        self.assertGreater(self.state.speed * 3.6, 100.)
        self.assertGreater(self.state.position.y, 2.)
        self.assertTrue(self.state.airborne)
        self.assertIs(getattr(self.state, self.mod._SLOT), flight)
        self.drive._resolveVehicleCollisions.assert_called()
        self.drive._resolveStaticHullCollisions.assert_not_called()

    def test_static_ground_normal_does_not_kill_takeoff_speed(self):
        self.segment_hit(Vector3(0., 1., 0.))
        flight = self.fly(altitude=1., speed=112.5 / 3.6)
        self.tick(flight, True)
        self.big.wg_collideSegment.assert_called()
        self.assertGreater(self.state.speed * 3.6, 110.)
        self.assertGreater(self.state.position.y, 1.)
        self.assertIs(getattr(self.state, self.mod._SLOT), flight)

    def test_static_grazing_wall_retains_tangential_motion_and_speed(self):
        self.segment_hit(Vector3(-math.sqrt(.99), 0., -.1))
        self.state.yaw = 0.
        flight = self.fly()
        start_z = self.state.position.z
        self.tick(flight, dt=.02)
        self.big.wg_collideSegment.assert_called()
        self.assertGreater(self.state.speed, 140.)
        self.assertGreater(self.state.position.z, start_z)

    def test_static_head_on_wall_stops_forward_motion(self):
        self.segment_hit(Vector3(0., 0., -1.))
        self.state.yaw = 0.
        flight = self.fly()
        start_z = self.state.position.z
        self.tick(flight, dt=.02)
        self.big.wg_collideSegment.assert_called()
        self.assertAlmostEqual(self.state.speed, 0., delta=.01)
        self.assertLess(self.state.position.z - start_z, 3.)

    def test_descending_contact_clamps_to_floor_and_hands_back_next_tick(self):
        self.state.position.y = 1.
        self.state.attitude = (.6, 0.)
        flight = self.mod.Flight(self.state, 0.)
        setattr(self.state, self.mod._SLOT, flight)
        self.tick(flight)
        self.assertAlmostEqual(self.state.position.y, 1.)
        self.assertFalse(self.state.airborne)
        self.assertFalse(hasattr(self.state, self.mod._SLOT))
        self.assertEqual(self.state.attitude, (0., 0.))
        self.assertEqual(self.state.vSpeed, 0.)
        self.assertGreaterEqual(self.state.speed, -self.throttle.REVERSE_KMH / 3.6)
        self.assertEqual(self.drive._step(self.state, .1), 'native-step')
        self.original.assert_called_once_with(self.state, .1)

    def test_pull_from_runway_gains_height_without_premature_handover(self):
        flight = self.fly(altitude=1.)
        self.tick(flight, True)
        self.assertGreater(self.state.position.y, 1.)
        self.assertTrue(self.state.airborne)
        self.assertIs(getattr(self.state, self.mod._SLOT), flight)

    def test_full_flight_holding_pull_continues_beyond_two_pi(self):
        flight = self.fly(altitude=10000., speed=280.)
        self.state._j5Throttle = 1.
        self.down = {self.keys.KEY_S}
        for _ in range(400):
            self.drive._step(self.state, .1)
        self.assertGreater(flight.pitch, 2. * math.pi)
        self.assertAlmostEqual(flight.pitch, math.radians(800.), places=7)
        self.assertIs(getattr(self.state, self.mod._SLOT), flight)
        rendered = self.mod.q_from_euler(self.state.yaw,
            -self.state.attitude[0], -self.state.attitude[1])
        for axis in ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.)):
            for actual, expected in zip(self.mod.q_rotate(rendered, axis),
                    self.mod.q_rotate(flight.orientation, axis)):
                self.assertAlmostEqual(actual, expected)
        self.assertGreater(self.state.position.y, 2.)
        self.assertLessEqual(self.state.speed, self.throttle.FORWARD_KMH / 3.6)

    def test_elevated_floor_inverted_landing_retains_reverse_cap(self):
        self.terrain.groundY.return_value = 50.
        self.state.position.y = 51.
        self.state.attitude = (-4., 0.)
        flight = self.mod.Flight(self.state, 50.)
        setattr(self.state, self.mod._SLOT, flight)
        self.tick(flight)
        self.assertAlmostEqual(self.state.position.y, 51.)
        self.assertFalse(self.state.airborne)
        self.assertFalse(hasattr(self.state, self.mod._SLOT))
        self.assertAlmostEqual(self.state.speed, -self.throttle.REVERSE_KMH / 3.6)
        self.assertEqual(self.state.attitude, (0., 0.))
        self.assertEqual(self.state._j5StallVelocity, 0.)
        self.assertEqual(self.state._j5PitchDegrees, 0.)

    def test_takeoff_and_landing_discard_only_this_vehicle_native_context(self):
        runtime = types.ModuleType('runtime')
        runtime._contexts = {7: object(), 8: object()}
        other = runtime._contexts[8]
        simulation = types.ModuleType('gui.mods.offhangar2.simulation')
        simulation.runtime = runtime
        with patch.dict(sys.modules, {'gui.mods.offhangar2.simulation': simulation}):
            self.down = {self.keys.KEY_S}
            self.drive._step(self.state, .1)
            self.assertNotIn(7, runtime._contexts)
            self.assertIs(runtime._contexts[8], other)
            runtime._contexts[7] = object()
            self.down.clear()
            flight = getattr(self.state, self.mod._SLOT)
            flight.pitch = -.6
            self.state.position.y = flight.offset
            self.tick(flight)
            self.assertNotIn(7, runtime._contexts)
            self.assertIs(runtime._contexts[8], other)
            self.assertFalse(hasattr(self.state, self.mod._SLOT))
            self.assertEqual(self.drive._step(self.state, .1), 'native-step')

    def test_ground_probe_falls_back_when_terrain_height_unavailable(self):
        self.terrain.groundY.return_value = None
        self.drive._groundHeight.side_effect = (None, 12.)
        position = Vector3(5., 1., 9.)
        self.assertEqual(self.mod.ground_height(self.drive, self.state, position, 10.), 12.)
        probe = self.drive._groundHeight.call_args.args[1]
        self.assertEqual((probe.x, probe.y, probe.z), (5., 90., 9.))


if __name__ == '__main__':
    unittest.main()
