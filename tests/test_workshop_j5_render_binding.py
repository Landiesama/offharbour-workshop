"""Renderer affine and lifecycle contracts; independent native YPR oracle."""
import math
import sys
import types
import unittest
from tests import test_workshop_j5_pitch as harness
from tests.test_workshop_j5_native_roll_axis import AXES, IDENTITY, native_ypr, mv

V3 = harness.Vector3


class Matrix:
    def __init__(self, provider=None):
        self.rotation, self.translation = IDENTITY, V3()
        if provider is not None:
            cols = [provider.applyVector(V3(a)) for a in AXES]
            self.rotation = tuple(tuple(cols[j][i] for j in range(3)) for i in range(3))
            self.translation = provider.applyPoint(V3())

    def setRotateYPR(self, angles):
        self.rotation, self.translation = native_ypr(*angles), V3()

    def setTranslate(self, value):
        self.rotation, self.translation = IDENTITY, V3(value)

    def applyVector(self, value):
        return V3(mv(self.rotation, tuple(value[i] for i in range(3))))

    def applyPoint(self, value):
        return self.applyVector(value) + self.translation


class Node:
    def __init__(self, model):
        self.model, self._local, self.fail_next = model, Matrix(), False

    @property
    def localMatrix(self):
        return self._local

    @localMatrix.setter
    def localMatrix(self, value):
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError('injected binding failure')
        self._local = value

    def applyVector(self, value):
        return self.model.matrix.applyVector(self.localMatrix.applyVector(value))

    def applyPoint(self, value):
        return self.model.matrix.applyPoint(self.localMatrix.applyPoint(value))


class Model:
    def __init__(self, provider):
        self.matrix, self.v = provider, Node(self)

    def node(self, name):
        assert name == 'V'
        return self.v


class RenderBindingTests(unittest.TestCase):
    def setUp(self):
        self.h = harness.PitchTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        self.mod, self.state = self.h.mod, self.h.state
        self.vehicle, self.drive = self.h.vehicle, self.h.drive
        sys.modules['Math'].Matrix = Matrix
        self.provider = Matrix()
        self.vehicle.matrix = self.provider
        self.model = Model(self.provider)
        self.original_v = self.model.v.localMatrix
        self.original_v.setRotateYPR((.1, .2, .3))
        self.original_v.translation = V3(4., 5., 6.)
        self.vehicle.appearance = types.SimpleNamespace(compoundModel=self.model)
        self.mod.ORIENTATION_PIVOT = (0., 1.38762838, -.94058)
        self.mod.HULL_ATTACHMENT = (0., 1.38762838, 0.)
        self.addCleanup(self.mod.fini)

    def assertVector(self, a, b):
        for i in range(3):
            self.assertAlmostEqual(a[i], b[i], places=8)

    def flight(self):
        return types.SimpleNamespace(yaw=math.radians(65.), render_pitch=math.radians(-35.), render_roll=0.)

    def assertRestored(self, flight, model=None, original=None):
        model = self.model if model is None else model
        original = self.original_v if original is None else original
        self.assertIs(model.matrix, self.vehicle.matrix)
        self.assertIs(model.v.localMatrix, original)
        self.assertIsNone(flight.render_binding)
        self.assertNotIn(id(flight), self.mod._render_active)

    def test_full_affine_bank_sweep_world_pivot_translation_and_persistent_providers(self):
        flight = self.flight()
        pivot, attachment = self.mod.ORIENTATION_PIVOT, self.mod.HULL_ATTACHMENT
        local = V3(tuple(pivot[i] - attachment[i] for i in range(3)))
        root = node = None
        for bank, center in ((0., (20., 100., -30.)), (90., (20., 100., -30.)),
                             (180., (20., 100., -30.)), (90., (80., 160., 15.))):
            with self.subTest(bank=bank, center=center):
                flight.render_roll = -math.radians(bank)
                expected = native_ypr(flight.yaw, flight.render_pitch, flight.render_roll)
                offset = mv(expected, pivot)
                self.state.position = V3(tuple(center[i] - offset[i] for i in range(3)))
                self.assertTrue(self.mod.apply_render_frame(flight, self.state, self.vehicle))
                if root is None:
                    root, node = self.model.matrix, self.model.v.localMatrix
                self.assertIs(self.model.matrix, root)
                self.assertIs(self.model.v.localMatrix, node)
                for axis in AXES:
                    self.assertVector(root.applyVector(V3(axis)), mv(expected, axis))
                    self.assertVector(self.model.v.applyVector(V3(axis)), mv(expected, axis))
                self.assertVector(self.model.v.applyPoint(local), center)
                self.assertVector(root.translation, self.state.position)
        self.mod.release_render_frame(flight)
        self.assertRestored(flight)

    def test_native_animation_binding_is_preserved_and_landing_restores(self):
        flight = self.h.fly(altitude=100.)
        def animate(*args):
            self.model.matrix = self.provider
            self.model.v.localMatrix = self.original_v
        self.drive._animate.side_effect = animate
        flight.step(self.drive, self.state, self.vehicle, .02, False, False)
        self.assertIs(self.model.matrix, self.provider)
        self.assertIs(self.model.v.localMatrix, self.original_v)
        self.assertFalse(self.mod._render_active)
        self.mod.apply_render_frame(flight,self.state,self.vehicle)
        self.state.position.y = -.1
        flight.step(self.drive, self.state, self.vehicle, .02, False, False)
        self.assertRestored(flight)
        self.assertFalse(hasattr(self.state, self.mod._SLOT))

    def test_model_replacement_restores_old_and_binds_new(self):
        flight = self.flight()
        self.mod.apply_render_frame(flight, self.state, self.vehicle)
        replacement = Model(self.provider)
        original = replacement.v.localMatrix
        self.vehicle.appearance.compoundModel = replacement
        self.assertTrue(self.mod.apply_render_frame(flight, self.state, self.vehicle))
        self.assertIs(self.model.matrix, self.provider)
        self.assertIs(self.model.v.localMatrix, self.original_v)
        self.assertIsNot(replacement.matrix, self.provider)
        self.mod.release_render_frame(flight)
        self.assertRestored(flight, replacement, original)

    def test_missing_model_releases_binding(self):
        flight = self.flight()
        self.mod.apply_render_frame(flight, self.state, self.vehicle)
        self.vehicle.appearance.compoundModel = None
        self.assertFalse(self.mod.apply_render_frame(flight, self.state, self.vehicle))
        self.assertRestored(flight)

    def test_fini_restores_and_is_idempotent(self):
        flight = self.flight()
        self.mod.apply_render_frame(flight, self.state, self.vehicle)
        self.mod.fini()
        self.assertRestored(flight)
        self.mod.fini()
        self.assertRestored(flight)

    def test_invalid_vehicle_runtime_releases(self):
        flight = self.h.fly()
        self.mod.apply_render_frame(flight, self.state, self.vehicle)
        self.drive._isAlive.return_value = False
        self.assertEqual(self.drive._step(self.state, .02), 'native-step')
        self.assertRestored(flight)
        self.assertFalse(hasattr(self.state, self.mod._SLOT))

    def test_node_failure_after_root_assignment_rolls_back_and_retries(self):
        flight = self.flight()
        self.model.v.fail_next = True
        self.assertFalse(self.mod.apply_render_frame(flight, self.state, self.vehicle))
        self.assertRestored(flight)
        self.assertTrue(self.mod.apply_render_frame(flight, self.state, self.vehicle))

    def test_missing_matrix_support_is_graceful(self):
        math_module = sys.modules['Math']
        del math_module.Matrix
        try:
            self.assertFalse(self.mod.apply_render_frame(self.flight(), self.state, self.vehicle))
            self.assertFalse(self.mod._render_active)
            self.assertIs(self.model.matrix, self.provider)
            self.assertIs(self.model.v.localMatrix, self.original_v)
        finally:
            math_module.Matrix = Matrix


if __name__ == '__main__':
    unittest.main()
