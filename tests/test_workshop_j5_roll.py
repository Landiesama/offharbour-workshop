"""Body-local quaternion attitude and full-flight banked-control regressions."""
import math
import unittest

from tests import test_workshop_j5_pitch as harness


class RollTests(unittest.TestCase):
    load = staticmethod(harness.PitchTests.load)
    fly = harness.PitchTests.fly

    def setUp(self):
        harness.PitchTests.setUp(self)
        for code, name in enumerate(('KEY_A', 'KEY_D', 'KEY_Q', 'KEY_E'), 20):
            setattr(self.keys, name, code)

    def tick(self, flight, pull=False, push=False, left=False, right=False, dt=.1):
        return flight.step(self.drive, self.state, self.vehicle, dt, pull, push, left, right)

    def assertVectorAlmostEqual(self, actual, expected, places=7):
        for a, b in zip(actual, expected):
            self.assertAlmostEqual(a, b, places=places)

    def assertSameOrientation(self, actual, expected):
        for axis in ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.)):
            self.assertVectorAlmostEqual(self.mod.q_rotate(actual, axis),
                                         self.mod.q_rotate(expected, axis))

    def forward(self, flight):
        return self.mod.q_rotate(flight.orientation, (0., 0., 1.))

    def test_rates_and_identity_rotation(self):
        self.assertAlmostEqual(self.mod.PITCH_RATE, math.radians(20.))
        self.assertAlmostEqual(self.mod.ROLL_RATE, math.radians(60.))
        q = self.mod.q_from_euler(0., 0., 0.)
        self.assertVectorAlmostEqual(self.mod.q_rotate(q, (2., -3., 4.)), (2., -3., 4.))

    def test_euler_construction_uses_nose_up_and_right_bank_signs(self):
        q = self.mod.q_from_euler(0., math.pi / 2., 0.)
        self.assertVectorAlmostEqual(self.mod.q_rotate(q, (0., 0., 1.)), (0., 1., 0.))
        q = self.mod.q_from_euler(0., 0., math.pi / 2.)
        self.assertVectorAlmostEqual(self.mod.q_rotate(q, (1., 0., 0.)), (0., -1., 0.))
        self.assertVectorAlmostEqual(self.mod.q_rotate(q, (0., 1., 0.)), (1., 0., 0.))
        q = self.mod.q_from_euler(math.pi / 2., 0., 0.)
        self.assertVectorAlmostEqual(self.mod.q_rotate(q, (0., 0., 1.)), (1., 0., 0.))

    def test_quaternion_multiplication_composes_rotations(self):
        a = self.mod.q_from_euler(.6, -.2, .3)
        b = self.mod.q_from_euler(-.4, .5, -.7)
        vector = (.2, -.4, .8)
        self.assertVectorAlmostEqual(self.mod.q_rotate(self.mod.q_mul(a, b), vector),
            self.mod.q_rotate(a, self.mod.q_rotate(b, vector)))

    def test_quaternion_step_rates_and_nonpositive_time_hold(self):
        identity = self.mod.q_from_euler(0., 0., 0.)
        self.assertSameOrientation(self.mod.q_step(identity, 1., 0., 1.),
                                  self.mod.q_from_euler(0., math.radians(20.), 0.))
        self.assertSameOrientation(self.mod.q_step(identity, 0., 1., 1.),
                                  self.mod.q_from_euler(0., 0., math.radians(60.)))
        for dt in (0., -1.):
            self.assertSameOrientation(self.mod.q_step(identity, 1., 1., dt), identity)

    def test_pitch_after_right_or_left_bank_turns_in_opposite_world_directions(self):
        for roll, sign in ((math.pi / 2., 1.), (-math.pi / 2., -1.)):
            with self.subTest(roll=roll):
                q = self.mod.q_from_euler(0., 0., roll)
                q = self.mod.q_step(q, 1., 0., 1.)
                forward = self.mod.q_rotate(q, (0., 0., 1.))
                self.assertAlmostEqual(forward[0], sign * math.sin(math.radians(20.)))
                self.assertAlmostEqual(forward[1], 0.)
                self.assertAlmostEqual(forward[2], math.cos(math.radians(20.)))

    def test_inverted_pull_points_world_down(self):
        q = self.mod.q_from_euler(0., 0., math.pi)
        q = self.mod.q_step(q, 1., 0., 1.)
        self.assertLess(self.mod.q_rotate(q, (0., 0., 1.))[1], -.3)

    def test_euler_round_trip_preserves_all_axes_through_vertical_and_inversion(self):
        for yaw in (0., .7, -2.6):
            for pitch in (0., .4, math.pi / 2., -math.pi / 2., 1.8, 4., 9.):
                for roll in (0., .6, math.pi / 2., math.pi, -2.2):
                    with self.subTest(yaw=yaw, pitch=pitch, roll=roll):
                        q = self.mod.q_from_euler(yaw, pitch, roll)
                        heading, engine_pitch, engine_roll = self.mod.q_euler(q, yaw)
                        self.assertTrue(all(math.isfinite(v) for v in (heading, engine_pitch, engine_roll)))
                        rebuilt = self.mod.q_from_euler(heading, -engine_pitch, -engine_roll)
                        self.assertSameOrientation(rebuilt, q)

    def test_repeated_quaternion_steps_preserve_orthonormal_basis(self):
        q = self.mod.q_from_euler(.4, .2, -.3)
        for _ in range(2000):
            q = self.mod.q_step(q, 1., 1., .02)
        basis = [self.mod.q_rotate(q, axis) for axis in
                 ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))]
        for i, a in enumerate(basis):
            for j, b in enumerate(basis):
                self.assertAlmostEqual(sum(x * y for x, y in zip(a, b)), float(i == j), places=7)

    def test_roll_setter_rebuilds_orientation_and_pitch_setter_preserves_bank_heading(self):
        flight = self.fly(pitch=.2)
        yaw = self.state.yaw
        flight.roll = math.pi / 2.
        self.assertSameOrientation(flight.orientation, self.mod.q_from_euler(yaw, .2, math.pi / 2.))
        flight.pitch = -.3
        self.assertAlmostEqual(flight.pitch, -.3)
        self.assertAlmostEqual(flight.roll, math.pi / 2.)
        self.assertSameOrientation(flight.orientation, self.mod.q_from_euler(yaw, -.3, math.pi / 2.))

    def test_roll_alone_holds_heading_altitude_and_forward_axis(self):
        flight = self.fly(altitude=10000.)
        initial_forward = self.forward(flight)
        initial_yaw = self.state.yaw
        for _ in range(15):
            self.tick(flight, right=True)
        self.assertAlmostEqual(flight.roll, math.pi / 2.)
        self.assertAlmostEqual(self.state.yaw, initial_yaw)
        self.assertAlmostEqual(self.state.position.y, 10000.)
        self.assertVectorAlmostEqual(self.forward(flight), initial_forward)
        self.assertAlmostEqual(self.state.attitude[1], -math.pi / 2.)

    def test_release_and_opposing_roll_inputs_hold_orientation_without_leveling(self):
        for left, right in ((False, False), (True, True)):
            flight = self.fly(pitch=.2, altitude=10000.)
            flight.roll = .8
            before = flight.orientation
            for _ in range(10):
                self.tick(flight, left=left, right=right)
            self.assertAlmostEqual(flight.roll, .8)
            self.assertSameOrientation(flight.orientation, before)

    def test_roll_counter_remains_unbounded_beyond_720_degrees(self):
        flight = self.fly(altitude=10000., speed=280.)
        self.state._j5Throttle = 1.
        for _ in range(130):
            self.tick(flight, right=True)
        self.assertAlmostEqual(flight.roll, math.radians(780.), places=7)
        self.assertSameOrientation(flight.orientation,
                                  self.mod.q_from_euler(.4, 0., math.radians(780.)))
        for _ in range(260):
            self.tick(flight, left=True)
        self.assertAlmostEqual(flight.roll, math.radians(-780.), places=7)
        self.assertAlmostEqual(self.state.yaw, .4)

    def test_full_flight_quarter_bank_pull_curves_horizontally_in_each_direction(self):
        for roll, sign in ((math.pi / 2., 1.), (-math.pi / 2., -1.)):
            with self.subTest(roll=roll):
                self.state.yaw = 0.
                flight = self.fly(altitude=10000.)
                flight.roll = roll
                start_x, start_z = self.state.position.x, self.state.position.z
                for _ in range(10):
                    self.tick(flight, pull=True)
                self.assertGreater(sign * (self.state.position.x - start_x), 10.)
                self.assertGreater(self.state.position.z - start_z, 100.)
                self.assertAlmostEqual(self.state.position.y, 10000., places=7)
                self.assertGreater(sign * self.state.yaw, .3)
                self.assertGreater(sign * self.forward(flight)[0], .3)
                self.assertAlmostEqual(flight.pitch, math.radians(20.))

    def test_full_flight_inverted_pull_descends(self):
        flight = self.fly(altitude=10000.)
        flight.roll = math.pi
        for _ in range(10):
            self.tick(flight, pull=True)
        self.assertLess(self.state.position.y, 9980.)
        self.assertLess(self.forward(flight)[1], -.3)

    def test_roll_threshold_strictly_above_100_kmh(self):
        for speed, moves in ((0., False), (100. / 3.6, False), (100. / 3.6 + .1, True)):
            with self.subTest(speed=speed):
                flight = self.fly(altitude=10000., speed=speed)
                self.state._j5Throttle = -.1
                self.tick(flight, right=True, dt=.001)
                self.assertEqual(flight.roll > 0., moves)

    def test_airborne_a_d_drive_roll_and_both_cancel(self):
        for names, sign in ((('KEY_D',), 1), (('KEY_A',), -1), (('KEY_A', 'KEY_D'), 0)):
            with self.subTest(names=names):
                flight = self.fly(altitude=10000.)
                self.down = {getattr(self.keys, name) for name in names}
                self.drive._step(self.state, .1)
                self.assertAlmostEqual(flight.roll, sign * math.radians(6.))
                self.assertEqual((self.state.rotationDir, self.state.rotationSpeed), (0, 0))
        self.original.assert_not_called()

    def test_roll_keys_consumed_on_ground_and_in_flight_but_detached_delegate(self):
        handle = self.avatar_module.PlayerAvatar.handleKey
        for key in (self.keys.KEY_A, self.keys.KEY_D):
            for pressed in (True, False):
                self.assertTrue(handle(self.avatar, pressed, key, 0))
        self.fly(altitude=10000.)
        for key in (self.keys.KEY_A, self.keys.KEY_D):
            for pressed in (True, False):
                self.assertTrue(handle(self.avatar, pressed, key, 0))
        self.avatar.inputHandler.isDetached = True
        self.assertEqual(handle(self.avatar, True, self.keys.KEY_D, 0), 'native-key')
        self.avatar.inputHandler.isDetached = False
        self.state.isPlayer = False
        self.assertEqual(handle(self.avatar, True, self.keys.KEY_A, 0), 'native-key')
        self.state.isPlayer = True
        self.state.descriptor.type.name = 'other:tank'
        self.assertEqual(handle(self.avatar, True, self.keys.KEY_D, 0), 'native-key')

    def test_roll_only_activation_requires_exclusive_key_and_speed_above_threshold(self):
        for speed, names, activates in ((100. / 3.6, ('KEY_D',), False),
                (100. / 3.6 + .001, ('KEY_D',), True),
                (100., ('KEY_A',), True), (100., ('KEY_A', 'KEY_D'), False)):
            with self.subTest(speed=speed, names=names):
                if hasattr(self.state, self.mod._SLOT):
                    delattr(self.state, self.mod._SLOT)
                self.down = {getattr(self.keys, name) for name in names}
                self.state.speed = speed
                self.assertEqual(self.drive._step(self.state, .1), 'native-step')
                self.assertEqual(hasattr(self.state, self.mod._SLOT), activates)

    def test_q_e_yaw_without_direct_roll_effect_in_flight(self):
        flight = self.fly(altitude=10000.)
        for name, expected_yaw in (('KEY_Q', .4-math.radians(3.)), ('KEY_E', .4)):
            self.down = {getattr(self.keys, name)}
            self.drive._step(self.state, .1)
            self.assertAlmostEqual(self.state.yaw, expected_yaw)
            self.assertAlmostEqual(flight.roll, 0.)

    def test_detached_airborne_roll_input_holds_orientation(self):
        flight = self.fly(altitude=10000.)
        flight.roll = .6
        before = flight.orientation
        self.avatar.inputHandler.isDetached = True
        self.down = {self.keys.KEY_D, self.keys.KEY_S}
        self.drive._step(self.state, .1)
        self.assertSameOrientation(flight.orientation, before)
        self.assertAlmostEqual(flight.roll, .6)

    def test_published_banked_attitude_reconstructs_actual_orientation(self):
        flight = self.fly(altitude=10000.)
        flight.roll = math.pi / 2.
        for _ in range(10):
            self.tick(flight, pull=True)
        yaw, pitch, roll = self.state.yaw, self.state.attitude[0], self.state.attitude[1]
        self.assertSameOrientation(self.mod.q_from_euler(yaw, -pitch, -roll), flight.orientation)
        self.assertEqual(self.state.attitudeTarget, self.state.attitude)
        for teleport, input_direction in ((True, True), (False, True), (False, False)):
            with self.subTest(teleport=teleport, input_direction=input_direction):
                self.drive.config.BATTLE_DRIVE_USE_TELEPORT = teleport
                self.drive.config.BATTLE_DRIVE_INPUT_DIRECTION = input_direction
                self.tick(flight)
                if teleport:
                    direction = self.drive._teleport.call_args.args[2]
                else:
                    args = self.vehicle.filter.input.call_args.args
                    direction = args[5] if input_direction else args[4]
                self.assertVectorAlmostEqual((direction.z, direction.y, direction.x),
                    (self.state.yaw, self.state.attitude[0], self.state.attitude[1]))


if __name__ == '__main__':
    unittest.main()
