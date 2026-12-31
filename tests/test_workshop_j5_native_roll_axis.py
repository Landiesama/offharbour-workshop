"""Independent native-YPR matrix and nonzero-pivot flight regressions.

The matrix oracle deliberately does not use the flight quaternion constructors.
It models the documented native Ry(yaw) Rx(pitch) Rz(roll) convention;
real-client matrix diagnostics remain necessary to verify the native renderer.
"""
import math
import sys
import unittest
from unittest.mock import patch

from tests import test_workshop_j5_pitch as harness


IDENTITY = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))
AXES = IDENTITY


def mm(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3))
                       for j in range(3)) for i in range(3))


def mv(a, v):
    return tuple(sum(row[k] * v[k] for k in range(3)) for row in a)


def rx(angle):
    c, s = math.cos(angle), math.sin(angle)
    return ((1., 0., 0.), (0., c, -s), (0., s, c))


def rz(angle):
    c, s = math.cos(angle), math.sin(angle)
    return ((c, -s, 0.), (s, c, 0.), (0., 0., 1.))


def native_ypr(yaw, pitch, roll):
    c, s = math.cos(yaw), math.sin(yaw)
    return mm(mm(((c, 0., s), (0., 1., 0.), (-s, 0., c)), rx(pitch)), rz(roll))


class NativeFrame:
    def __init__(self, matrix):
        self.matrix = matrix

    def applyVector(self, vector):
        return harness.Vector3(mv(self.matrix, tuple(vector[i] for i in range(3))))


class NativeRollAxisTests(unittest.TestCase):
    def setUp(self):
        self.h = harness.PitchTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        self.mod, self.state = self.h.mod, self.h.state
        self.drive, self.vehicle = self.h.drive, self.h.vehicle
        self.drive.config.BATTLE_DRIVE_PITCH_SIGN = -1.
        self.drive.config.BATTLE_DRIVE_ROLL_SIGN = 1.
        self.drive.config.BATTLE_DRIVE_USE_TELEPORT = False
        self.drive.config.BATTLE_DRIVE_INPUT_DIRECTION = True
        self.state.position = harness.Vector3(20., 10000., -30.)
        self.state.speed = 150.
        self.math = sys.modules['Math']
        self.math.Matrix = lambda matrix: matrix

    def assertVector(self, actual, expected, places=7):
        for a, b in zip(actual, expected):
            self.assertAlmostEqual(a, b, places=places)

    def assertBasis(self, quaternion, matrix):
        for axis in AXES:
            self.assertVector(self.mod.q_rotate(quaternion, axis), mv(matrix, axis))
        basis = [self.mod.q_rotate(quaternion, axis) for axis in AXES]
        for i, a in enumerate(basis):
            for j, b in enumerate(basis):
                self.assertAlmostEqual(sum(x * y for x, y in zip(a, b)), float(i == j))

    def assertPublished(self, matrix):
        args = self.vehicle.filter.input.call_args.args
        direction = args[5]
        published = native_ypr(direction.z, direction.y, direction.x)
        for axis in AXES:
            self.assertVector(mv(published, axis), mv(matrix, axis))
        self.assertAlmostEqual(self.state.attitude[0], direction.y / -1.)
        self.assertAlmostEqual(self.state.attitude[1], direction.x)
        animate = self.drive._animate.call_args.args
        self.assertAlmostEqual(animate[2], direction.y)
        self.assertAlmostEqual(animate[3], direction.x)

    def flight(self, matrix=None):
        if matrix is not None:
            self.vehicle.matrix = NativeFrame(matrix)
        flight = self.mod.Flight(self.state, 0., self.vehicle, self.drive.config)
        setattr(self.state, self.mod._SLOT, flight)
        return flight

    def test_native_matrix_precedes_stale_yaw_and_attitude(self):
        expected = native_ypr(math.radians(65.), math.radians(-35.), math.radians(-27.))
        self.state.yaw = -2.
        self.state.attitude = (-.9, 1.4)
        flight = self.flight(expected)
        self.assertTrue(flight.native_pose)
        self.assertBasis(flight.orientation, expected)
        flight.step(self.drive, self.state, self.vehicle, .02, False, False)
        self.assertPublished(expected)

    def test_missing_native_matrix_uses_installed_pitch_sign(self):
        self.state.yaw = .8
        # Native runtime stores pitch / PITCH_SIGN, not native pitch itself.
        self.state.attitude = (.45, -.3)
        expected = native_ypr(.8, -.45, -.3)
        flight = self.flight()
        self.assertFalse(flight.native_pose)
        self.assertBasis(flight.orientation, expected)
        self.assertGreater(self.mod.q_rotate(flight.orientation, (0., 0., 1.))[1], 0.)
        flight.step(self.drive, self.state, self.vehicle, .02, False, False)
        self.assertPublished(expected)
        self.assertAlmostEqual(self.state.attitude[0], .45)

    def test_degenerate_native_matrix_falls_back_to_signed_state(self):
        self.state.attitude = (.2, -.4)
        flight = self.flight(((0., 0., 0.),) * 3)
        self.assertFalse(flight.native_pose)
        self.assertBasis(flight.orientation, native_ypr(self.state.yaw, -.2, -.4))

    def test_basis_conversion_handles_half_turns_and_scaled_native_axes(self):
        for matrix in (rx(math.pi), rz(math.pi), native_ypr(math.pi, 0., 0.),
                       native_ypr(1.1, -.7, 2.6)):
            with self.subTest(matrix=matrix):
                # Column normalization must retain nonuniform positive scale.
                scaled = tuple(tuple(row[j] * (2., 3., 4.)[j] for j in range(3))
                               for row in matrix)
                self.vehicle.matrix = NativeFrame(scaled)
                self.assertBasis(self.mod.vehicle_orientation(self.vehicle), matrix)

    def test_tilted_roll_pull_roll_moves_body_pivot_with_aircraft(self):
        pivot = (0., 1.38762838, -.94058)
        self.mod.ORIENTATION_PIVOT = pivot
        expected = native_ypr(math.radians(65.), math.radians(-35.), 0.)
        flight = self.flight(expected)
        initial_axis = mv(expected, (0., 0., 1.))
        start = tuple(self.state.position[i] for i in range(3))
        center = tuple(start[i] + pivot[i] for i in range(3))
        initial_center = center
        dt, speed = .02, self.state.speed
        with patch.object(self.mod, 'airspeed_step', side_effect=lambda speed, *args: speed):
            for stage, count in (('roll', 75), ('pull', 50), ('roll', 75)):
                axis_before = mv(expected, (0., 0., 1.))
                for _ in range(count):
                    delta = rz(-math.radians(60.) * dt) if stage == 'roll' else rx(-math.radians(20.) * dt)
                    expected = mm(expected, delta)
                    forward = mv(expected, (0., 0., 1.))
                    center = tuple(a + speed * dt * b for a, b in zip(center, forward))
                    flight.step(self.drive, self.state, self.vehicle, dt,
                                stage == 'pull', False, False, stage == 'roll')
                    self.assertBasis(flight.orientation, expected)
                    self.assertPublished(expected)
                    actual_center = tuple(self.state.position[i] + pivot[i]
                                          for i in range(3))
                    self.assertVector(actual_center, center, places=6)
                if stage == 'roll':
                    self.assertVector(mv(expected, (0., 0., 1.)), axis_before)
            self.assertGreater(sum((a - b) ** 2 for a, b in zip(center, initial_center)), 100000.)
            self.assertGreater(sum((a - b) ** 2 for a, b in zip(mv(expected, (0., 0., 1.)), initial_axis)), .1)

    def test_longitudinal_pivot_coordinate_does_not_change_roll_axis(self):
        before = native_ypr(1.1, -.6, .4)
        after = mm(before, rz(-math.pi / 2.))
        q0 = self.mod.q_from_basis(*(mv(before, axis) for axis in AXES))
        q1 = self.mod.q_from_basis(*(mv(after, axis) for axis in AXES))
        self.assertVector(self.mod.pivot_origin_shift(q0, q1, (0., 1.38762838, -.94058)),
                          self.mod.pivot_origin_shift(q0, q1, (0., 1.38762838, 5.)))


if __name__ == '__main__':
    unittest.main()
