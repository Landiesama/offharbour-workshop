"""Row-vector affine provider tests; no game installation is required."""
import importlib.util
import math
import pathlib
import sys
import types
import unittest
from unittest.mock import patch


def multiply(a, b):
    return [[sum(a[i][k]*b[k][j] for k in range(4))
             for j in range(4)] for i in range(4)]


class Vector(tuple):
    def __new__(cls, *values):
        return tuple.__new__(cls, values)


class Matrix:
    def __init__(self, source=None):
        self.values = ([row[:] for row in source.data()] if source else
                       [[float(i == j) for j in range(4)] for i in range(4)])

    def data(self):
        return self.values

    def setIdentity(self):
        self.__init__()

    @property
    def translation(self):
        return Vector(*self.values[3][:3])

    @translation.setter
    def translation(self, value):
        self.values[3][:3] = value

    def setRotateYPR(self, angles):
        yaw, pitch, roll = angles
        cy, sy, cp, sp, cr, sr = (math.cos(yaw), math.sin(yaw),
            math.cos(pitch), math.sin(pitch), math.cos(roll), math.sin(roll))
        y = [[cy,0,-sy,0],[0,1,0,0],[sy,0,cy,0],[0,0,0,1]]
        p = [[1,0,0,0],[0,cp,sp,0],[0,-sp,cp,0],[0,0,0,1]]
        r = [[cr,sr,0,0],[-sr,cr,0,0],[0,0,1,0],[0,0,0,1]]
        self.values = multiply(multiply(r, p), y)

    def applyPoint(self, point):
        return Vector(*(sum((tuple(point)+(1.,))[i]*self.values[i][j]
                            for i in range(4)) for j in range(3)))

    def applyVector(self, point):
        return Vector(*(sum(point[i]*self.values[i][j] for i in range(3))
                        for j in range(3)))


class Product:
    def data(self):
        return multiply(self.a.data(), self.b.data())


class Wrapper:
    def __init__(self, source):
        self.source = source

    def data(self):
        return self.source.data()


class Model:
    def __init__(self):
        self.source = Matrix()
        self.writes = 0
        self.v = Matrix()
        self.v.translation = Vector(0., 1.38762838, 0.)

    @property
    def matrix(self):
        return Wrapper(self.source)  # deliberately unstable getter identity

    @matrix.setter
    def matrix(self, source):
        self.writes += 1
        self.source = source

    def node(self, name):
        raise AssertionError('V attachment must never be accessed')


class RenderPivotTests(unittest.TestCase):
    def setUp(self):
        self.entities = {}
        self.pitch = types.ModuleType('gui.mods.mod_zzzzzz_j5_pitch')
        self.pitch._SLOT = '_actualFlightSlot'
        self.pitch.ORIENTATION_PIVOT = (0., 1.38762838, -.94058)
        self.drive = types.ModuleType('drive')
        self.events = []
        self.drive._animate = lambda *a: self.events.append('animate') or 'animated'
        self.drive._step = lambda *a: self.events.append('step') or 'stepped'
        self.drive._isAlive = lambda v: v.alive
        def override(owner, name):
            def install(function):
                original = getattr(owner, name)
                setattr(owner, name, lambda *a: function(original, *a))
                return function
            return install
        gui = types.ModuleType('gui')
        mods = types.ModuleType('gui.mods')
        off = types.ModuleType('gui.mods.offhangar2')
        off.drive, off.hooks = self.drive, types.SimpleNamespace(override=override)
        modules = {'Math': types.SimpleNamespace(Matrix=Matrix, MatrixProduct=Product,
                   Vector3=Vector), 'BigWorld': types.SimpleNamespace(entity=self.entities.get),
                   'gui': gui, 'gui.mods': mods, 'gui.mods.offhangar2': off,
                   self.pitch.__name__: self.pitch}
        self.patch = patch.dict(sys.modules, modules)
        self.patch.start()
        path = pathlib.Path(__file__).resolve().parents[1]/'tank_workshop'/'j5_render_pivot.py'
        spec = importlib.util.spec_from_file_location('render_pivot_test_target', path)
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)
        self.vehicle = types.SimpleNamespace(id=7, matrix=Matrix(), alive=True,
            filter=object(), appearance=types.SimpleNamespace(compoundModel=Model()))
        self.entities[7] = self.vehicle
        self.state = types.SimpleNamespace(vehicleID=7, _actualFlightSlot=object())

    def tearDown(self):
        self.mod.fini()
        self.patch.stop()

    def assertPoint(self, got, expected):
        for a, b in zip(got, expected):
            self.assertAlmostEqual(a, b, places=8)

    def test_live_native_chain_once_all_axes_center_and_movement(self):
        model = self.vehicle.appearance.compoundModel
        binding = self.mod.apply(self.vehicle)
        pivot = self.pitch.ORIENTATION_PIVOT
        hull_center = (pivot[0], pivot[1]-model.v.translation[1], pivot[2])
        for frame in range(120):
            bank = (0., math.pi/2, math.pi)[frame % 3]
            root = (10.+frame*2., 100.+frame*.3, 20.-frame)
            self.vehicle.matrix.setRotateYPR((.7, -.4, bank))
            self.vehicle.matrix.translation = root
            self.assertIs(self.mod.apply(self.vehicle), binding)
            corrected = Matrix(model.source)
            self.assertPoint(corrected.applyPoint(pivot), tuple(root[i]+pivot[i] for i in range(3)))
            # V stays at original hull height: V-local centre maps to root pivot.
            self.assertPoint(corrected.applyPoint(model.v.applyPoint(hull_center)),
                             tuple(root[i]+pivot[i] for i in range(3)))
            for axis in ((1.,0.,0.), (0.,1.,0.), (0.,0.,1.)):
                self.assertPoint(corrected.applyVector(axis), self.vehicle.matrix.applyVector(axis))
        self.assertEqual(model.writes, 1)
        self.assertIs(binding['source'], self.vehicle.matrix)
        self.assertPoint(model.v.translation, (0.,1.38762838,0.))

    def test_native_selftest_and_default(self):
        self.assertLess(self.mod.native_provider_selftest(), .0001)
        del self.pitch.ORIENTATION_PIVOT
        self.assertEqual(self.mod.apply(self.vehicle)['pivot'], self.mod.DEFAULT_PIVOT)

    def test_hooks_landing_and_fini_restore_exact_source(self):
        self.mod.init()
        model = self.vehicle.appearance.compoundModel
        self.assertEqual(self.drive._animate(self.state,self.vehicle,0,0,.01), 'animated')
        binding = self.mod._active[7]
        self.assertEqual(self.events, ['animate'])
        del self.state._actualFlightSlot
        self.drive._animate(self.state,self.vehicle,0,0,.01)
        self.assertIs(model.source, binding['original_source'])
        self.assertEqual(model.writes, 2)
        self.mod.apply(self.vehicle)
        binding = self.mod._active[7]
        self.mod.fini()
        self.assertIs(model.source, binding['original_source'])
        self.assertFalse(self.mod._active)

    def test_replacement_restores_old_and_binds_new(self):
        old = self.vehicle.appearance.compoundModel
        binding = self.mod.apply(self.vehicle)
        new = Model()
        self.vehicle.appearance.compoundModel = new
        replacement = self.mod.apply(self.vehicle)
        self.assertIs(old.source, binding['original_source'])
        self.assertIs(replacement['model'], new)
        self.assertEqual(new.writes, 1)

    def test_step_invalid_and_slot_removed_cleanup_without_animation(self):
        self.mod.init()
        for cause in ('slot', 'missing', 'dead', 'filter', 'model'):
            self.state._actualFlightSlot = object()
            self.vehicle.alive, self.vehicle.filter = True, object()
            self.vehicle.appearance.compoundModel = Model()
            self.entities[7] = self.vehicle
            binding = self.mod.apply(self.vehicle)
            if cause == 'slot': del self.state._actualFlightSlot
            if cause == 'missing': self.entities.clear()
            if cause == 'dead': self.vehicle.alive = False
            if cause == 'filter': self.vehicle.filter = None
            if cause == 'model': self.vehicle.appearance.compoundModel = Model()
            self.assertEqual(self.drive._step(self.state,.01), 'stepped')
            self.assertFalse(self.mod._active, cause)
            self.assertIs(binding['model'].source, binding['original_source'])


if __name__ == '__main__':
    unittest.main()
