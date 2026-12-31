"""Isolated J5 throttle contract tests; no game runtime required."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class ThrottleTests(unittest.TestCase):
    def setUp(self):
        self.keys = types.ModuleType('Keys')
        for i, name in enumerate(('KEY_SPACE', 'KEY_LCONTROL', 'KEY_RCONTROL'), 1):
            setattr(self.keys, name, i)
        self.down = set()
        self.vehicle = types.SimpleNamespace(id=7)
        self.avatar = types.SimpleNamespace(playerVehicleID=7,
            inputHandler=types.SimpleNamespace(isStarted=True, isDetached=False),
            isForcedGuiControlMode=lambda: False, isObserver=lambda: False)
        self.state = types.SimpleNamespace(isPlayer=True, vehicleID=7,
            descriptor=types.SimpleNamespace(type=types.SimpleNamespace(name='china:Ch_J5Ground')),
            movementDir=0, rotationDir=1, yaw=.4, position=(1, 2, 3))
        self.big = types.ModuleType('BigWorld')
        self.big.player = lambda: self.avatar
        self.big.entity = lambda ident: self.vehicle if ident == 7 else None
        self.big.isKeyDown = lambda code: code in self.down
        self.big.callback = lambda *args: 99
        self.big.cancelCallback = lambda ident: None
        self.battle = types.ModuleType('battle')
        self.battle.isInBattle = lambda: True
        self.battle.arenaLive = lambda: True
        self.drive = types.ModuleType('drive')
        self.drive._states = {7: self.state}
        self.drive._isAlive = lambda vehicle: True
        self.drive._step = lambda state, dt: (state.movementDir, state.rotationDir)
        self.drive.config = types.SimpleNamespace(BATTLE_DRIVE_ABS_SPEED_LIMIT=25.)
        self.drive._wgSpeedYaw = lambda state, vehicle, dt: None
        self.cruise = types.ModuleType('cruise')
        self.calls = []
        def engine(body, dt, world, movement, turn, fraction):
            self.calls.append((body.power, movement, turn, fraction))
            self.actual_limits = (body.forward, body.backward)
            return 'engine'
        self.cruise.step = engine
        self.controls = types.ModuleType('physics_controls')
        self.controls.install = lambda: None
        self.controls._handbrake = lambda state, vehicle: True
        hooks = types.ModuleType('hooks')
        def override(owner, name):
            def apply(fn):
                original = getattr(owner, name)
                setattr(owner, name, lambda *a, **k: fn(original, *a, **k))
                return fn
            return apply
        hooks.override = override
        self.avatar_module = types.ModuleType('Avatar')
        self.avatar_module.PlayerAvatar = type('PlayerAvatar', (), {'handleKey': lambda *a: 'original'})
        oh = types.ModuleType('gui.mods.offhangar2')
        oh.battle, oh.drive, oh.hooks, oh.physics_controls = self.battle, self.drive, hooks, self.controls
        sim = types.ModuleType('gui.mods.offhangar2.simulation')
        sim.cruise = self.cruise
        runtime = types.ModuleType('runtime')
        self.runtime_installed = False
        def install_runtime():
            if not self.runtime_installed:
                self.drive._step = lambda state, dt: (state.movementDir, state.rotationDir)
                self.runtime_installed = True
        runtime.install = install_runtime
        sim.runtime = runtime
        mods = {'BigWorld': self.big, 'Keys': self.keys, 'Avatar': self.avatar_module,
                'gui': types.ModuleType('gui'), 'gui.mods': types.ModuleType('gui.mods'),
                'gui.mods.offhangar2': oh, 'gui.mods.offhangar2.simulation': sim}
        self.modules_patch = patch.dict(sys.modules, mods)
        self.modules_patch.start()
        self.addCleanup(self.modules_patch.stop)
        spec = importlib.util.spec_from_file_location('_j5_throttle_tested', Path(__file__).parents[1] / 'tank_workshop' / 'j5_throttle.py')
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)
        self.mod._hud_tick = lambda: None
        self.mod.init()

    def test_rate_range_hold_both_and_dt(self):
        value = 0.
        for _ in range(100):
            value = self.mod.advance(value, True, False, .1)
        self.assertAlmostEqual(value, 1.)
        self.assertEqual(self.mod.advance(value, True, False, .1), 1.)
        self.assertEqual(self.mod.advance(.35, False, False, .1), .35)
        self.assertEqual(self.mod.advance(.35, True, True, .1), .35)
        self.assertEqual(self.mod.advance(0., False, True, -1.), 0.)
        self.assertAlmostEqual(self.mod.advance(0., True, False, 10.), .01)
        value = 0.
        for _ in range(20):
            value = self.mod.advance(value, False, True, .1)
        self.assertEqual(value, -.1)

    def test_longitudinal_only_and_released_hold(self):
        self.down.add(self.keys.KEY_SPACE)
        self.assertEqual(self.drive._step(self.state, .1), (1, 1))
        self.assertAlmostEqual(self.state._j5Throttle, .01)
        self.down.clear()
        self.drive._step(self.state, .1)
        self.assertAlmostEqual(self.state._j5Throttle, .01)
        self.assertEqual((self.state.yaw, self.state.position), (.4, (1, 2, 3)))
        self.state._j5Throttle = -.1
        self.drive._step(self.state, .1)
        self.assertEqual(self.state.movementDir, -1)

    def test_power_scope_and_restore(self):
        body = types.SimpleNamespace(power=1200., forward=10., backward=4.)
        world = types.SimpleNamespace(vehicle=self.vehicle)
        self.state._j5Throttle = -.1
        self.assertEqual(self.cruise.step(body, .02, world, -1, 1, .25), 'engine')
        self.assertEqual(self.calls[-1], (60000. * 735.5 * .1, -1, 1, 1.))
        self.assertEqual(body.power, 1200.)
        self.assertAlmostEqual(self.actual_limits[0], .85 * 340.294)
        self.assertAlmostEqual(self.actual_limits[1], 20. / 3.6)
        self.assertEqual((body.forward, body.backward), (10., 4.))
        self.state.isPlayer = False
        self.cruise.step(body, .02, world, -1, 1, .25)
        self.assertEqual(self.calls[-1], (1200., -1, 1, .25))

    def test_power_restored_after_exception(self):
        # Reinstall against a throwing native boundary.
        self.mod._installed = False
        def throwing(*args):
            raise RuntimeError('native failure')
        self.cruise.step = throwing
        self.mod.init()
        self.state._j5Throttle = .5
        body = types.SimpleNamespace(power=1200., forward=10., backward=4.)
        with self.assertRaises(RuntimeError):
            self.cruise.step(body, .02, types.SimpleNamespace(vehicle=self.vehicle), 1, 0, 1.)
        self.assertEqual(body.power, 1200.)

    def test_handbrake_and_key_scope(self):
        self.assertFalse(self.controls._handbrake(self.state, self.vehicle))
        handle = self.avatar_module.PlayerAvatar.handleKey
        self.assertTrue(handle(self.avatar, True, self.keys.KEY_SPACE, 0))
        self.avatar.inputHandler.isDetached = True
        self.assertEqual(handle(self.avatar, True, self.keys.KEY_SPACE, 0), 'original')
        self.state.isPlayer = False
        self.assertTrue(self.controls._handbrake(self.state, self.vehicle))

    def test_later_physics_init_preserves_final_throttle_wrapper(self):
        from gui.mods.offhangar2.simulation import runtime
        wrapped = self.drive._step
        runtime.install()
        self.assertIs(self.drive._step, wrapped)
        self.down.add(self.keys.KEY_SPACE)
        self.drive._step(self.state, .1)
        self.assertAlmostEqual(self.state._j5Throttle, .01)

    def test_actual_legacy_solver_reaches_forward_and_reverse_limits(self):
        import math
        base = Path(__file__).parents[1] / 'Offhanger 源码/01_源码仓库/Offhanger 5.24源码/src/scripts/client/gui/mods/offhangar2/drive.py'
        text = base.read_text(encoding='utf-8')
        source = text[text.index('def _wgSpeedYaw('):text.index('\ndef _step(', text.index('def _wgSpeedYaw('))]
        config = self.drive.config
        config.BATTLE_DRIVE_BRAKE_ACCEL = 5.
        namespace = dict(math=math, config=config, BigWorld=self.big,
                         _groundIndex=lambda v: 0,
                         _wgSlopeFactors=lambda s: (0., 1.),
                         _wgTractionCeiling=lambda data, ground: 8.)
        exec(source, namespace)
        self.drive._wgSpeedYaw = namespace['_wgSpeedYaw']
        self.mod._installed = False
        self.mod.init()
        state = self.state
        state.wgData = dict(rollingFriction=(.08855, .10465, .161), smplPower=830.,
                            massT=55., speedTerm=0., terrainResistance=(1.1,1.3,2.),
                            onStillRot=1., onMoveRot=1.)
        original_data = state.wgData
        state.fwdLimit, state.bkwdLimit = 40./3.6, 16./3.6
        state.speed = state.rotationSpeed = 0.
        state.rotationDir = 0
        state.rotationLimit = .5
        state.boost = None
        state.attitudeTarget = (0., 0.)
        state._j5Throttle = 1.
        state.movementDir = 1
        maximum = 0.
        for _ in range(15000):
            self.drive._wgSpeedYaw(state, self.vehicle, .02)
            maximum = max(maximum, state.speed)
        self.assertGreater(maximum * 3.6, 1040.)
        self.assertLessEqual(maximum * 3.6, self.mod.FORWARD_KMH + .01)
        self.assertIs(state.wgData, original_data)
        self.assertEqual(config.BATTLE_DRIVE_ABS_SPEED_LIMIT, 25.)
        state.speed = 0.
        state._j5Throttle = -.1
        state.movementDir = -1
        for _ in range(1000):
            self.drive._wgSpeedYaw(state, self.vehicle, .02)
        self.assertAlmostEqual(abs(state.speed) * 3.6, 20., delta=.2)
        state.isPlayer = False
        state.speed = 100.
        self.drive._wgSpeedYaw(state, self.vehicle, .02)
        self.assertLessEqual(state.speed, 25.)

    def test_dead_and_countdown_reset(self):
        self.state._j5Throttle = .8
        self.drive._isAlive = lambda vehicle: False
        self.drive._step(self.state, .1)
        self.assertEqual((self.state._j5Throttle, self.state.movementDir), (0., 0))
        self.drive._isAlive = lambda vehicle: True
        self.battle.arenaLive = lambda: False
        self.state._j5Throttle = .8
        self.drive._step(self.state, .1)
        self.assertEqual((self.state._j5Throttle, self.state.movementDir), (0., 0))


if __name__ == '__main__':
    unittest.main()
