"""Exercise native mouse/sensitivity entry points against the J5 world view."""
import math
from pathlib import Path
import sys
import textwrap
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from tank_workshop import j5_aim_assist as aim
from tests.test_workshop_j5_sniper_follow import CameraMatrix, CameraVector

NATIVE = Path('artifacts/J5_sniper_follow_34/native')


def native_methods(filename, class_name, methods):
    text = (NATIVE / filename).read_text(encoding='utf-8')
    if class_name:
        text = text[text.index('class ' + class_name + '('):].split('\nclass ', 1)[0]
    lines = text.splitlines(True)
    collected = []
    indent = '    ' if class_name else ''
    for method in methods:
        start = next(i for i, line in enumerate(lines) if line.startswith(indent + 'def ' + method + '('))
        end = start + 1
        while end < len(lines) and (not lines[end].strip() or lines[end].startswith(indent + '    ')):
            end += 1
        collected.append(''.join(lines[start:end]))
    return ''.join(collected)


class SniperInputChain(unittest.TestCase):
    def setUp(self):
        self.vehicle = SimpleNamespace(id=7, matrix=CameraMatrix(), isAlive=lambda: True,
            inWorld=True, isStarted=True)
        self.avatar = SimpleNamespace(playerVehicleID=7, getVehicleAttached=lambda: self.vehicle,
            isObserver=lambda: False)
        mathmod = ModuleType('Math'); mathmod.Matrix, mathmod.Vector3 = CameraMatrix, CameraVector
        big = ModuleType('BigWorld'); big.player = lambda: self.avatar
        aih = ModuleType('AvatarInputHandler')
        aih.AimingSystems = SimpleNamespace(getDesiredShotPoint=Mock(return_value=(200., 30., 1000.)))
        modules = patch.dict(sys.modules, {'Math': mathmod, 'BigWorld': big, 'AvatarInputHandler': aih})
        modules.start(); self.addCleanup(modules.stop)
        self.adapter = aim.WorldSniperAiming(SimpleNamespace(enable=Mock(), disable=Mock()))
        self.adapter.enable((0., 0., 1000.), lambda *args: self.vehicle.matrix)
        self.addCleanup(self.adapter.disable)
        self.cursor = SimpleNamespace(position=None)
        namespace = {'GUI': SimpleNamespace(mcursor=lambda: self.cursor)}
        exec(native_methods('DynamicCameras___init__.py', None, ['calcYawPitchDelta']), namespace)
        code = 'class SniperCamera(object):\n' + native_methods('DynamicCameras_SniperCamera.py', 'SniperCamera', ['update', '__rotateAndZoom'])
        exec(code, namespace)
        code = 'class SniperControlMode(object):\n' + native_methods('AvatarInputHandler_control_modes.py', 'SniperControlMode', ['handleMouseEvent'])
        exec(code, namespace)
        code = 'class GunMode(object):\n' + native_methods('AvatarInputHandler_control_modes.py', '_GunControlMode', ['getDesiredShotPoint'])
        exec(code, namespace)
        self.camera = namespace['SniperCamera']()
        self.camera._cfg = dict(sensitivity=.02, keySensitivity=.04, scrollSensitivity=.1,
            horzInvert=False, vertInvert=False)
        self.camera._SniperCamera__zoom = 2.
        self.camera._SniperCamera__aimingSystem = self.adapter
        self.camera._SniperCamera__autoUpdateDxDyDz = SimpleNamespace(set=Mock())
        self.camera._SniperCamera__setupZoom = Mock()
        self.camera.aimingSystem = self.adapter
        self.mode = namespace['SniperControlMode']()
        self.mode._aih = SimpleNamespace(isObserverFPV=False)
        self.mode._aimOffset = (.0, .0); self.mode._cam = self.camera
        self.gun_mode = namespace['GunMode']()
        self.gun_mode._cam = self.camera

    def test_raw_mouse_reaches_view_yaw_and_pitch(self):
        self.assertTrue(self.mode.handleMouseEvent(20., -10., 0.))
        self.assertAlmostEqual(self.adapter.yaw, .2)
        self.assertAlmostEqual(self.adapter.elevation, .1)
        forward = self.adapter.matrix.applyVector(CameraVector(0., 0., 1.))
        self.assertGreater(forward.x, .19); self.assertGreater(forward.y, .09)
        self.assertEqual(self.cursor.position, self.mode._aimOffset)

    def test_inversion_and_zoom_sensitivity_keep_native_signs(self):
        self.camera._cfg.update(horzInvert=True, vertInvert=True)
        self.camera._SniperCamera__zoom = 4.
        self.mode.handleMouseEvent(20., -10., 0.)
        self.assertAlmostEqual(self.adapter.yaw, -.1)
        self.assertAlmostEqual(self.adapter.elevation, -.05)

    def test_free_look_flags_gate_shot_intent_without_freezing_view(self):
        for flag in (1, 2, 4):
            self.gun_mode._aimingMode = flag
            before = self.adapter.yaw
            self.mode.handleMouseEvent(10., 0., 0.)
            self.assertAlmostEqual(self.adapter.yaw - before, .1)
            self.assertIsNone(self.gun_mode.getDesiredShotPoint())
        self.gun_mode._aimingMode = 0
        self.assertIsNotNone(self.gun_mode.getDesiredShotPoint())

    def test_camera_stays_free_beyond_five_degree_weapon_arc(self):
        self.mode.handleMouseEvent(120., -30., 0.)
        self.assertGreater(self.adapter.yaw, math.radians(60.))
        self.assertGreater(self.adapter.elevation, math.radians(10.))
        self.assertEqual(self.vehicle.matrix.q, (1., 0., 0., 0.))

    def test_observer_and_invalid_vehicle_do_not_consume_movement(self):
        self.mode._aih.isObserverFPV = True; self.mode.handleMouseEvent(20., -10., 0.)
        self.assertEqual((self.adapter.yaw, self.adapter.elevation), (0., 0.))
        self.mode._aih.isObserverFPV = False
        self.vehicle.isStarted = False; self.mode.handleMouseEvent(20., -10., 0.)
        self.assertEqual((self.adapter.yaw, self.adapter.elevation), (0., 0.))
        self.vehicle.isStarted = True; self.vehicle.id = 8
        self.mode.handleMouseEvent(20., -10., 0.)
        self.assertEqual((self.adapter.yaw, self.adapter.elevation), (0., 0.))

    def test_keyboard_input_is_queued_with_native_key_sensitivity(self):
        self.camera.update(10., 0., 0., True)
        self.camera._SniperCamera__autoUpdateDxDyDz.set.assert_called_once_with(10., 0., 0.)
        self.assertEqual(self.adapter.yaw, 0.)
        self.camera._SniperCamera__rotateAndZoom(10., 0., 0.)
        self.assertAlmostEqual(self.adapter.yaw, .2)


if __name__ == '__main__':
    unittest.main()
