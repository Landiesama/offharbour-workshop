"""Native Wwise boundary tests; mocks do not prove audible in-game output."""
import importlib.util
import math
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

NS = types.SimpleNamespace


class FakeVoice:
    def __init__(self, event, result=True):
        self.event, self.result = event, result
        self.plays = self.stops = 0
        self.values, self.history = {}, []

    def setRTPC(self, name, value):
        self.values[name] = value
        self.history.append((name, value))

    def play(self):
        self.plays += 1
        return self.result

    def stop(self):
        self.stops += 1


class AudioTests(unittest.TestCase):
    def setUp(self):
        self.now, self.alive = 100., True
        self.vehicle = self.vehicle_for(7)
        self.entities = {7: self.vehicle}
        self.arena = NS(period=1, periodEndTime=110.)
        self.avatar = NS(playerVehicleID=7, arena=self.arena, inputHandler=NS(ctrlModeName='arcade'))
        self.state = NS(vehicleID=7, isPlayer=True, descriptor=self.vehicle.typeDescriptor, _j5Throttle=.5)
        self.drive = types.ModuleType('drive')
        self.drive._states = {7: self.state}
        self.pending, self.cancelled, self.sounds, self.results = [], [], [], {}
        big = types.ModuleType('BigWorld')
        big.time = big.serverTime = lambda: self.now
        big.player, big.entity = lambda: self.avatar, self.entities.get
        big.callback = lambda dt, fn: (self.pending.append((dt, fn)), len(self.pending))[1]
        big.cancelCallback = self.cancelled.append
        sound = types.ModuleType('SoundGroups')
        sound.g_instance = NS(getSound2D=self.get_sound)
        constants = types.ModuleType('constants')
        constants.ARENA_PERIOD = NS(PREBATTLE=1, BATTLE=2)
        hooks = types.ModuleType('hooks')
        def override(owner, name):
            def apply(fn):
                original = getattr(owner, name)
                setattr(owner, name, lambda *a, **kw: fn(original, *a, **kw))
                return fn
            return apply
        hooks.override = override
        self.spawn = types.ModuleType('spawn')
        self.stock_calls = []
        self.spawn.engineEvents = lambda vehicle: (self.stock_calls.append(vehicle), ('stock', 'stock'))[1]
        self.assembler = types.ModuleType('model_assembler')
        self.component = object()
        self.assembler.Vehicular = NS(VehicleAudition=self.component)
        self.data = (830., 55., 1., ('engine_ext', 'engine_int'), ('chassis_ext', 'chassis_int'), ('repair',), ('break',), '', '')
        self.assembly_calls = []
        # Host contract: artifacts/native_render_decompiled/model_assembler.py:418,448.
        def original(isPlayer, appearance, queue):
            self.assembly_calls.append((isPlayer, appearance, queue))
            return queue.createComponent(appearance.gameObject, self.component, appearance.id, isPlayer, self.data)
        self.assembler.assembleVehicleAudition = original
        offhangar = types.ModuleType('gui.mods.offhangar2')
        offhangar.drive, offhangar.hooks, offhangar.spawn = self.drive, hooks, self.spawn
        systems = types.ModuleType('vehicle_systems')
        systems.model_assembler = self.assembler
        modules = {'BigWorld': big, 'SoundGroups': sound, 'constants': constants,
                   'gui': types.ModuleType('gui'), 'gui.mods': types.ModuleType('gui.mods'),
                   'gui.mods.offhangar2': offhangar, 'vehicle_systems': systems,
                   'vehicle_systems.model_assembler': self.assembler}
        p = patch.dict(sys.modules, modules)
        p.start()
        self.addCleanup(p.stop)
        spec = importlib.util.spec_from_file_location('_j5_audio_tested', Path(__file__).parents[1] / 'tank_workshop/j5_audio.py')
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)
        self.addCleanup(self.mod.fini)

    def vehicle_for(self, ident, name='china:Ch_J5Ground'):
        return NS(id=ident, gameObject=object(), typeDescriptor=NS(type=NS(name=name)), isAlive=lambda: self.alive)

    def get_sound(self, event):
        voice = FakeVoice(event, self.results.get(event, True))
        self.sounds.append(voice)
        return voice

    def tick(self, dt=0.):
        self.now += dt
        self.mod._tick()

    def battle(self):
        self.arena.period = 2
        self.tick()
        self.assertIsNotNone(self.mod._voice)
        return self.mod._voice

    def assert_pitch(self, ratio):
        for s in self.mod._voice.sounds:
            self.assertAlmostEqual(s.values['j5_jet_pitch'], self.mod.pitch_cents(ratio))

    def gain(self, index):
        return self.mod._voice.sounds[index].values[('j5_jet_external_gain', 'j5_jet_sniper_gain')[index]]

    def test_helpers_oil_reverse_startup_cents_floor_and_max(self):
        for throttle, expected in ((0, 1), (.5, 1.25), (1, 1.5), (-.1, 1), (-100, 1), (100, 1.5)):
            self.assertEqual(self.mod.pitch_ratio(throttle), expected)
        for elapsed, expected in ((-1, 0), (0, 0), (3, .5), (6, 1), (100, 1)):
            self.assertEqual(self.mod.startup_ratio(elapsed), expected)
        for ratio in (-1, 0, 1./128, 1./64):
            self.assertEqual(self.mod.pitch_cents(ratio), -7200.)
        self.assertEqual(self.mod.pitch_cents(1), 0)
        self.assertAlmostEqual(self.mod.pitch_cents(1.25), 386.3137138648348)
        self.assertAlmostEqual(self.mod.pitch_cents(1.5), 701.9550008653874)

    def test_native_events_start_silent_and_six_seconds_normal_play_once(self):
        voice = self.battle()
        self.assertEqual([s.event for s in voice.sounds], ['j5_jet_external', 'j5_jet_sniper'])
        self.assert_pitch(0)
        self.assertEqual((self.gain(0), self.gain(1)), (0, 0))
        self.tick(6)
        self.assert_pitch(1.25)
        self.assertEqual((self.gain(0), self.gain(1)), (1, 0))
        self.assertEqual([s.plays for s in voice.sounds], [1, 1])

    def test_subfloor_silent_then_halfway_startup(self):
        voice = self.battle()
        self.tick(.001)
        self.assertEqual(self.gain(0), 0)
        self.now = voice.started + 3
        self.tick()
        self.assert_pitch(.625)
        self.assertAlmostEqual(self.gain(0), .5)

    def test_actual_setter_gains_bounded_and_pitch_max_701955(self):
        voice = self.battle()
        for throttle in (-100, -.1, 0, .5, 1, 100):
            for sniper in (False, True):
                self.now += 6
                voice.pump(throttle, sniper)
        for s in voice.sounds:
            for name, value in s.history:
                self.assertTrue(math.isfinite(value))
                if name == 'j5_jet_pitch':
                    self.assertGreaterEqual(value, -7200)
                    self.assertLessEqual(value, 701.955001)
                else:
                    self.assertIn(name, ('j5_jet_external_gain', 'j5_jet_sniper_gain', 'j5_jet_bass_gain', 'j5_jet_sub_gain', 'j5_jet_rumble_gain'))
                    self.assertGreaterEqual(value, 0)
                    self.assertLessEqual(value, 1)

    def test_bass_layers_thresholds_and_external_camera_only(self):
        for throttle, expected in ((-.1,(0.,0.)),(.5,(0.,0.)),(.75,(.5,0.)),(.9,(.8,0.)),(.95,(.9,.5)),(1.,(1.,1.))):
            actual = self.mod.bass_gains(throttle)
            for a,b in zip(actual,expected):
                self.assertAlmostEqual(a,b)
        voice = self.battle()
        self.now += 6.
        voice.pump(1.,False)
        self.assertAlmostEqual(voice.sounds[0].values['j5_jet_bass_gain'],1.)
        self.assertAlmostEqual(voice.sounds[0].values['j5_jet_sub_gain'],1.)
        self.assertAlmostEqual(voice.sounds[0].values['j5_jet_rumble_gain'],1.)
        self.assertAlmostEqual(voice.sounds[0].values['j5_jet_external_gain'],.8)
        self.now += .15
        voice.pump(1.,True)
        self.assertAlmostEqual(voice.sounds[0].values['j5_jet_bass_gain'],0.)
        self.assertAlmostEqual(voice.sounds[0].values['j5_jet_sub_gain'],0.)
        self.assertNotIn('j5_jet_bass_gain',voice.sounds[1].values)
        self.assertNotIn('j5_jet_sub_gain',voice.sounds[1].values)

    def test_camera_150ms_crossfade_retains_events_phase_pitch(self):
        voice = self.battle()
        self.tick(6)
        sounds, started = tuple(voice.sounds), voice.started
        self.avatar.inputHandler.ctrlModeName = 'sniper'
        self.tick(.05)
        self.assertAlmostEqual(self.gain(1), 1./3)
        self.assert_pitch(1.25)
        self.tick(.05)
        self.tick(.05)
        self.assertAlmostEqual(self.gain(0), 0)
        self.assertAlmostEqual(self.gain(1), 1)
        self.avatar.inputHandler.ctrlModeName = 'arcade'
        self.tick(.15)
        self.assertAlmostEqual(self.gain(0), 1)
        self.assertAlmostEqual(self.gain(1), 0)
        self.assertIs(self.mod._voice, voice)
        self.assertEqual(voice.started, started)
        self.assertEqual(tuple(voice.sounds), sounds)
        self.assertEqual([s.plays for s in sounds], [1, 1])
        self.assertEqual([s.stops for s in sounds], [0, 0])
        self.assert_pitch(1.25)

    def test_camera_during_startup_does_not_reset_ramp(self):
        voice = self.battle()
        self.tick(3)
        self.avatar.inputHandler.ctrlModeName = 'sniper'
        self.tick(.15)
        self.assert_pitch(3.15/6*1.25)
        self.assertEqual(voice.started, 100)
        self.assertEqual([s.plays for s in voice.sounds], [1, 1])

    def test_camera_modes(self):
        for mode in ('sniper', 'dualgun', 'twinGun', 'arcade', None):
            self.avatar.inputHandler.ctrlModeName = mode
            self.assertEqual(self.mod.is_sniper(self.avatar), mode in ('sniper', 'dualgun', 'twinGun'))

    def test_prebattle_last_six_seconds_and_battle_reuses_voice(self):
        self.tick()
        self.assertIsNone(self.mod._voice)
        self.now = 104
        self.tick()
        voice = self.mod._voice
        self.assertIsNotNone(voice)
        self.now = 107
        self.tick()
        self.assert_pitch(.5)
        self.now, self.arena.period = 110, 2
        self.tick()
        self.assertIs(self.mod._voice, voice)
        self.assert_pitch(1.25)
        self.assertEqual([s.plays for s in voice.sounds], [1, 1])

    def test_prebattle_missing_expired_or_far_deadline_does_not_start(self):
        for end in (0, 99, 107):
            self.arena.periodEndTime = end
            self.tick()
            self.assertIsNone(self.mod._voice)

    def test_inflight_throttle_retained_oil_and_reverse(self):
        self.state._j5AGL = 500
        self.battle()
        self.tick(6)
        for throttle, expected in ((0, 1), (.5, 1.25), (1, 1.5), (-.1, 1)):
            self.state._j5Throttle = throttle
            self.tick(.05)
            self.assert_pitch(expected)
            self.assertEqual(self.state._j5Throttle, throttle)

    def test_missing_nonplayer_and_mismatched_states_idle(self):
        self.battle()
        self.tick(6)
        cases = [None, {'isPlayer': False}, {'vehicleID': 8},
                 {'descriptor': self.vehicle_for(7, 'china:Ch_Z10').typeDescriptor}]
        for change in cases:
            self.drive._states.clear()
            if change is not None:
                fields = dict(vars(self.state))
                fields.update(change)
                self.drive._states[7] = NS(**fields)
            self.tick(.05)
            with self.subTest(change=change):
                self.assert_pitch(1)

    def test_death_lobby_afterbattle_missing_vehicle_z10_close(self):
        for reason in ('death', 'lobby', 'afterbattle', 'missing', 'z10'):
            self.alive = True
            self.avatar.arena = self.arena
            self.entities[7] = self.vehicle
            self.vehicle.typeDescriptor.type.name = 'china:Ch_J5Ground'
            voice = self.battle()
            sounds = tuple(voice.sounds)
            if reason == 'death':
                self.alive = False
            elif reason == 'lobby':
                self.avatar.arena = None
            elif reason == 'afterbattle':
                self.arena.period = 3
            elif reason == 'missing':
                self.entities.clear()
            else:
                self.vehicle.typeDescriptor.type.name = 'china:Ch_Z10'
            self.tick()
            with self.subTest(reason=reason):
                self.assertIsNone(self.mod._voice)
                self.assertEqual([s.stops for s in sounds], [1, 1])

    def test_vehicle_switch_stops_old_events(self):
        old = self.battle()
        sounds = tuple(old.sounds)
        self.avatar.playerVehicleID = 8
        self.entities[8] = self.vehicle_for(8)
        self.tick()
        self.assertEqual(self.mod._voice.vehicle_id, 8)
        self.assertEqual([s.stops for s in sounds], [1, 1])

    def test_failed_play_cleanup_and_retry_after_lifecycle_reset(self):
        self.results['j5_jet_sniper'] = False
        self.arena.period = 2
        self.tick()
        self.assertIsNone(self.mod._voice)
        self.assertEqual([s.stops for s in self.sounds], [1, 1])
        self.tick(.05)
        self.assertEqual(len(self.sounds), 2)
        self.alive = False
        self.tick()
        self.alive = True
        self.results.clear()
        self.tick()
        self.assertIsNotNone(self.mod._voice)

    def test_init_once_fini_cancel_and_stop_once(self):
        self.mod.init()
        wrapped = self.assembler.assembleVehicleAudition
        self.mod.init()
        self.assertIs(self.assembler.assembleVehicleAudition, wrapped)
        self.assertEqual(len(self.pending), 1)
        voice = self.battle()
        sounds = tuple(voice.sounds)
        callback = self.mod._callback
        self.assertEqual(self.pending[-1], (.05, self.mod._tick))
        self.mod.fini()
        self.assertIn(callback, self.cancelled)
        self.assertIsNone(self.mod._voice)
        self.assertIsNone(self.mod._callback)
        self.mod.fini()
        self.assertEqual([s.stops for s in sounds], [1, 1])

    def test_stock_hook_only_player_j5(self):
        self.mod.init()
        self.assertEqual(self.spawn.engineEvents(self.vehicle), (None, None))
        self.assertEqual(self.stock_calls, [])
        for vehicle in (self.vehicle_for(8), self.vehicle_for(7, 'china:Ch_Z10')):
            self.assertEqual(self.spawn.engineEvents(vehicle), ('stock', 'stock'))
            self.assertIs(self.stock_calls[-1], vehicle)

    def test_exact_native_assembler_signature_player_scope_preserves_chassis(self):
        self.mod.init()
        for player, appearance in ((True, self.vehicle), (False, self.vehicle),
                                   (True, self.vehicle_for(7, 'china:Ch_Z10'))):
            calls, result = [], object()
            queue = NS(spaceID=42, createComponent=lambda *a, **kw: (calls.append((a, kw)), result)[1])
            self.assertIs(self.assembler.assembleVehicleAudition(player, appearance, queue), result)
            args, kwargs = calls[0]
            self.assertEqual(args[:4], (appearance.gameObject, self.component, appearance.id, player))
            expected = list(self.data)
            if player and appearance is self.vehicle:
                expected[3] = ('z10_hunter_stock_silent',)*2
                wrapped = self.assembly_calls[-1][2]
                self.assertEqual(wrapped.spaceID, 42)
                wrapped.createComponent(appearance.gameObject, object(), appearance.id, True, self.data)
                self.assertEqual(calls[-1][0][4], self.data)
            else:
                self.assertIs(self.assembly_calls[-1][2], queue)
            self.assertEqual(args[4], tuple(expected))
            self.assertEqual(kwargs, {})
            self.assertEqual(args[4][4:], self.data[4:])


if __name__ == '__main__':
    unittest.main()
