"""Camera correction algebra and J-5-only property binding tests."""
import importlib.util
import math
from pathlib import Path
import sys
from types import SimpleNamespace as NS, ModuleType
import unittest
from unittest.mock import patch


class Matrix:
    def __init__(self):
        self.translation = (0., 0., 0.)
        self.bank = 0.
    def setIdentity(self):
        self.__init__()
    def point(self, v):
        c, s = math.cos(self.bank), math.sin(self.bank)
        return (c*v[0]-s*v[1]+self.translation[0],
                s*v[0]+c*v[1]+self.translation[1], v[2]+self.translation[2])


class Product:
    def point(self, v):
        # BigWorld row-vector matrix product: point * a * b.
        return self.b.point(self.a.point(v))


class Camera:
    def get_source(self):
        return self.bound
    def set_source(self, source):
        self.bound = source
    _ArcadeCamera__setVehicleMProv = set_source
    vehicleMProv = property(get_source, set_source)
    def getTargetMProv(self):
        return self.target
    def reinitMatrix(self):
        self._ArcadeCamera__setVehicleMProv(self.getTargetMProv())


class CameraTests(unittest.TestCase):
    def setUp(self):
        vehicle = NS(id=7, typeDescriptor=NS(type=NS(name='china:Ch_J5Ground')))
        self.avatar = NS(playerVehicleID=7, getVehicleAttached=lambda: vehicle)
        self.vehicle = vehicle
        native = ModuleType('BigWorld'); native.player = lambda: self.avatar
        mathmod = ModuleType('Math'); mathmod.Matrix = Matrix
        mathmod.Vector3 = lambda *v: v; mathmod.MatrixProduct = Product
        cammod = ModuleType('AvatarInputHandler.DynamicCameras.ArcadeCamera')
        cammod.ArcadeCamera = Camera
        pitch = NS(ORIENTATION_PIVOT=(0., 1.38762838, -.94058))
        mods = ModuleType('gui.mods'); mods.mod_zzzzzz_j5_pitch = pitch
        self.mockmodules = patch.dict(sys.modules, {'BigWorld':native, 'Math':mathmod,
            'AvatarInputHandler.DynamicCameras.ArcadeCamera':cammod,
            'gui':ModuleType('gui'), 'gui.mods':mods})
        self.mockmodules.start(); self.addCleanup(self.mockmodules.stop)
        spec = importlib.util.spec_from_file_location('j5camera_test', Path(__file__).parents[1]/'tank_workshop/j5_camera.py')
        self.mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.mod)
        self.addCleanup(self.mod.fini)
        self.pivot = pitch.ORIENTATION_PIVOT

    def test_dynamic_provider_cancels_root_swing_without_neutral_jump(self):
        source = Matrix(); center = (50., 100., 70.)
        corrected, chain = self.mod.corrected_source(source, self.pivot)
        for angle in (0., math.pi/2., math.pi, 2.*math.pi):
            source.bank = angle
            source.translation = (0.,0.,0.)
            rotated = source.point(self.pivot)
            source.translation = tuple(center[i]-rotated[i] for i in range(3))
            self.assertEqual(chain[-1], source)
            actual = corrected.point((0.,0.,0.))
            for a, expected in zip(actual, (center[i]-self.pivot[i] for i in range(3))):
                self.assertAlmostEqual(a, expected)
        source.bank = 0.; source.translation = (9.,8.,7.)
        self.assertEqual(corrected.point((0.,0.,0.)), source.translation)

    def test_local_j5_binding_is_native_chain_and_does_not_nest(self):
        self.mod.init(); cam = Camera(); source = Matrix()
        cam.vehicleMProv = source
        first = cam.vehicleMProv
        self.assertIsNot(first, source)
        cam.vehicleMProv = first
        self.assertIs(cam._j5CameraOriginalSource, source)
        self.assertIs(cam._j5CameraProviderChain[-1], source)

    def test_other_vehicle_and_spectator_pass_through(self):
        self.mod.init(); cam = Camera(); source = Matrix()
        self.vehicle.typeDescriptor.type.name = 'china:Other'
        cam.vehicleMProv = source; self.assertIs(cam.bound, source)
        self.vehicle.typeDescriptor.type.name = 'china:Ch_J5Ground'
        self.avatar.playerVehicleID = 8
        cam.vehicleMProv = source; self.assertIs(cam.bound, source)
        self.avatar.playerVehicleID = 7
        cam._ArcadeCamera__postmortemMode = True
        cam.vehicleMProv = source; self.assertIs(cam.bound, source)

    def test_reinit_direct_setter_keeps_correction_and_restores_original(self):
        original_setter = Camera._ArcadeCamera__setVehicleMProv
        self.mod.init(); cam = Camera(); source = Matrix()
        cam.target = source
        cam.reinitMatrix()
        self.assertIsNot(cam.bound, source)
        self.assertIs(cam._j5CameraOriginalSource, source)
        self.assertIs(cam._j5CameraProviderChain[-1], source)
        self.vehicle.typeDescriptor.type.name = 'china:Other'
        cam.reinitMatrix()
        self.assertIs(cam.bound, source)
        self.mod.fini()
        self.assertIs(Camera._ArcadeCamera__setVehicleMProv, original_setter)

    def test_init_is_idempotent_and_fini_restores_property(self):
        original = Camera.vehicleMProv
        self.mod.init(); installed = Camera.vehicleMProv
        self.mod.init(); self.assertIs(Camera.vehicleMProv, installed)
        self.mod.fini(); self.assertIs(Camera.vehicleMProv, original)


if __name__ == '__main__':
    unittest.main()
