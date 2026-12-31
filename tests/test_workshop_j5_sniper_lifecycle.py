"""Offline strict sniper lifecycle regressions; no game/client operations."""
import importlib.util
import math
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from tests import test_workshop_j5_lock_follow as support
from tests.test_workshop_j5_sniper_follow import CameraMatrix, CameraVector

class Native:
    def __init__(self):
        self.active = False
        self.enables = self.disables = self.destroys = 0
        self.update = Mock()
        self.overrideZoom = Mock(side_effect=lambda zoom: zoom)
        self.onSiegeStateChanged = Mock()
    def enable(self, *args):
        assert not self.active, 'double native enable'
        self.active = True
        self.enables += 1
    def disable(self):
        assert self.active, 'unpaired native disable'
        self.active = False
        self.disables += 1
    def destroy(self):
        assert not self.active
        self.destroys += 1

class Lifecycle(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('_lifecycle_aim', Path(__file__).resolve().parents[1]/'tank_workshop'/'j5_aim_assist.py')
        self.aim = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.aim)
        self.wait = {}
        self.serial = 0
        self.vehicle = SimpleNamespace(id=7, matrix=CameraMatrix(), position=CameraVector(), isAlive=lambda: True, typeDescriptor=SimpleNamespace(type=SimpleNamespace(name='china:Ch_J5Ground')))
        self.avatar = SimpleNamespace(playerVehicleID=7, getVehicleAttached=lambda: self.vehicle, isObserver=lambda: False)
        self.gun = Mock(side_effect=lambda *a: CameraMatrix(self.vehicle.matrix))
        fixture = self
        class SniperCamera:
            def __init__(self):
                self.native = Native()
                self.__aimingSystem = self.native
                self.__waitVehicleCallbackId = None
                self.pending = {}
                self.fail_enable = self.fail_disable = False
            aimingSystem = property(lambda s: s.__aimingSystem)
            def __cameraUpdate(self):
                self.__aimingSystem.update(.02)
                return 0.
            def delayCallback(self, delay, fn): self.pending[fn] = True
            def stopCallback(self, fn): self.pending.pop(fn, None)
            def enable(self, point, zoom):
                self.__aimingSystem.enable(point, fixture.gun)
                fixture.serial += 1
                self.__waitVehicleCallbackId = fixture.serial
                fixture.wait[fixture.serial] = True
                self.delayCallback(0., self.__cameraUpdate)
                if self.fail_enable: raise RuntimeError('after schedule')
            def disable(self):
                if self.fail_disable: raise RuntimeError('before stop')
                if self.__waitVehicleCallbackId is not None:
                    fixture.wait.pop(self.__waitVehicleCallbackId, None)
                    self.__waitVehicleCallbackId = None
                self.stopCallback(self.__cameraUpdate)
                if isinstance(self.__aimingSystem, fixture.aim.WorldSniperAiming) or self.native.active:
                    self.__aimingSystem.disable()
            def destroy(self):
                self.disable()
                self.__aimingSystem.destroy()
        self.Camera = SniperCamera
        mathmod = ModuleType('Math'); mathmod.Matrix, mathmod.Vector3 = CameraMatrix, CameraVector
        big = ModuleType('BigWorld'); big.player = lambda: self.avatar; big.cancelCallback = lambda n: self.wait.pop(n, None)
        aih = ModuleType('AvatarInputHandler'); aih.AimingSystems = SimpleNamespace(getDesiredShotPoint=Mock(return_value=(0.,0.,1000.)))
        dyn = ModuleType('AvatarInputHandler.DynamicCameras')
        cam = ModuleType('AvatarInputHandler.DynamicCameras.SniperCamera'); cam.SniperCamera = SniperCamera
        context = patch.dict(sys.modules, {'Math': mathmod, 'BigWorld': big, 'AvatarInputHandler': aih, 'AvatarInputHandler.DynamicCameras': dyn, 'AvatarInputHandler.DynamicCameras.SniperCamera': cam})
        context.start(); self.addCleanup(context.stop); self.addCleanup(self.aim.fini)
        self.aim.init()
    def start(self):
        cam = self.Camera(); cam.enable((0.,0.,1000.), True)
        self.assertIsInstance(cam.aimingSystem, self.aim.WorldSniperAiming)
        return cam
    def quiet(self, cam, count=1):
        self.assertIs(cam.aimingSystem, cam.native)
        self.assertEqual((cam.native.enables,cam.native.disables), (count,count))
        self.assertFalse(cam.native.active)
        self.assertEqual((cam.pending,self.wait,self.aim._sniper_cameras), ({},{},[]))
        self.assertIsNone(cam._SniperCamera__waitVehicleCallbackId)
    def test_hundred_repeat_recreate(self):
        cam = self.Camera()
        for i in range(100):
            cam.enable((0.,0.,1000.), True); self.assertTrue(cam.native.active)
            self.assertEqual(len(cam.pending),1); cam.disable(); self.quiet(cam,i+1)
    def test_repeated_enable_forces_balanced_shutdown(self):
        cam=self.start(); old=cam.aimingSystem; cam.enable((1000.,0.,0.),True)
        self.assertIsNot(cam.aimingSystem,old)
        self.assertEqual((cam.native.enables,cam.native.disables),(2,1))
        cam.disable(); self.quiet(cam,2)
    def test_partial_enable_schedule_failure(self):
        cam=self.Camera(); cam.fail_enable=True
        with self.assertRaisesRegex(RuntimeError,'after schedule'): cam.enable((0.,0.,1000.),True)
        self.quiet(cam)
    def test_disable_failure_before_stop(self):
        cam=self.start(); cam.fail_disable=True
        with self.assertRaisesRegex(RuntimeError,'before stop'): cam.disable()
        self.quiet(cam)
    def test_fini_cancels_callbacks_and_native_once(self):
        cam=self.start(); self.aim.fini(); self.quiet(cam); self.aim.fini()
        self.assertEqual(cam.native.disables,1)
    def test_adapter_disable_idempotent(self):
        cam=self.start(); adapter=cam.aimingSystem; adapter.disable(); adapter.disable()
        self.assertEqual(cam.native.disables,1); cam.disable(); self.quiet(cam)
    def test_detached_destroy_retains_exit_angles(self):
        cam=self.start(); adapter=cam.aimingSystem; adapter.handleMovement(.4,-.2)
        expected=(adapter.turretYaw,adapter.gunPitch)
        self.vehicle=None; self.assertEqual((adapter.turretYaw,adapter.gunPitch),expected)
        self.avatar=None; self.assertEqual((adapter.turretYaw,adapter.gunPitch),expected)
        cam.destroy(); self.quiet(cam); self.assertEqual(cam.native.destroys,1)
    def test_late_inputs_stop_after_invalid_context_and_disable(self):
        cam=self.start(); adapter=cam.aimingSystem; adapter.handleMovement(.4,-.2)
        expected=(adapter.yaw,adapter.elevation)
        self.vehicle.inWorld=False; adapter.handleMovement(.7,.5)
        self.assertEqual((adapter.yaw,adapter.elevation),expected)
        self.assertIsNone(adapter.getDesiredShotPoint())
        self.vehicle.inWorld=True; adapter.disable(); adapter.handleMovement(.7,.5)
        self.assertEqual((adapter.yaw,adapter.elevation),expected)
        cam.disable(); self.quiet(cam)
    def test_late_siege_does_not_delegate(self):
        cam=self.start(); cam.aimingSystem.onSiegeStateChanged(1)
        cam.native.onSiegeStateChanged.assert_not_called(); cam.disable(); self.quiet(cam)
    def test_stop_callback_failure_still_releases_native_and_pointer(self):
        cam=self.start(); cam.stopCallback=Mock(side_effect=RuntimeError('stop failed'))
        with self.assertRaisesRegex(RuntimeError,'stop failed'): cam.disable()
        self.assertIs(cam.aimingSystem,cam.native); self.assertFalse(cam.native.active)
        self.assertEqual(cam.native.disables,1); self.assertEqual(self.aim._sniper_cameras,[])
    def test_native_pairing_keeps_world_view(self):
        cam=self.start(); adapter=cam.aimingSystem; adapter.handleMovement(math.radians(140.),math.radians(-25.))
        expected=support.direction(140.,25.)
        for ypr in ((1.,.5,2.),(-2.,1.4,-1.),(3.,-1.2,3.)):
            self.vehicle.matrix.setRotateYPR(ypr); adapter.update(.02)
            ray=adapter.matrix.applyVector(CameraVector(0.,0.,1.))
            self.assertLess(support.separation(expected,tuple(ray[i] for i in range(3))),1.e-5)
        cam.disable(); self.quiet(cam)
    def test_other_vehicle_untouched(self):
        self.vehicle.typeDescriptor.type.name='other'; cam=self.Camera(); cam.enable((0.,0.,1000.),True)
        self.assertIs(cam.aimingSystem,cam.native); self.assertEqual(self.aim._sniper_cameras,[])
        cam.disable(); self.quiet(cam)

if __name__ == '__main__': unittest.main()
