"""Read-only Offhangar2 visibility regression checks against real module bodies.

Python 2.7 runs the installed .pyc via marshal; Python 3 runs readable source.
All BigWorld/game modules are stubs. No game process, config, or account writes.
Run with -B to suppress Python bytecode caches.
"""
from __future__ import print_function

import json
import marshal
import os
import sys
import types
import unittest


SOURCE = r'H:\WOT_DEV\r5_workspace\src\scripts\client\gui\mods\offhangar2'
INSTALLED = r'H:\WOT_DEV\res_mods\2.3.1.2\scripts\client\gui\mods\offhangar2'
PY27 = sys.version_info[:2] == (2, 7)


class Obj(object):
    def __init__(self, **attrs):
        self.__dict__.update(attrs)


def read_code(relative):
    root = INSTALLED if PY27 else SOURCE
    suffix = '.pyc' if PY27 else '.py'
    path = os.path.join(root, relative + suffix)
    with open(path, 'rb') as stream:
        data = stream.read()
    if PY27:
        if data[:4] != b'\x03\xf3\r\n':
            raise AssertionError('Expected Python 2.7 .pyc magic: ' + path)
        return marshal.loads(data[8:])
    return compile(data, path, 'exec')


def function_from_module(relative, name, namespace):
    namespace.setdefault('__builtins__', __builtins__)
    code = read_code(relative)
    for child in code.co_consts:
        if isinstance(child, types.CodeType) and child.co_name == name:
            return types.FunctionType(child, namespace, name)
    raise AssertionError('Missing existing function: ' + name)


@unittest.skipUnless(os.path.isfile(os.path.join(SOURCE, 'spotting.py')),
                     'Local Offhangar2 fixture not installed')
class VisibilityTests(unittest.TestCase):
    def setUp(self):
        self.saved = {}
        self.callbacks = []
        self.messages = []
        self.lock_installs = []
        self.config = Obj(BATTLE_SPOTTING=False, SPOTTING_TICK=1.0,
                          SPOTTING_SHOT_PENALTY_TIME=4.0,
                          SPOTTING_HIDE_MODE='draw', SPOTTING_MAX_RENDER=565.0,
                          SPOTTING_LOCK_SPOTTED_ONLY=True,
                          SPOTTING_OUTLINE_SPOTTED_ONLY=True, DIAG_ENABLED=False)
        self.teams = {1: 1, 2: 1, 3: 2, 4: 2}
        self.player = Obj(playerVehicleID=1, vehicle=Obj(id=1), spaceID=9)
        self.player_vehicle = Obj(id=1, pos=Obj(x=0.0, z=0.0))
        self.world = Obj(time=lambda: 100.0, player=lambda: self.player,
                         entity=lambda ident: self.player_vehicle,
                         callback=lambda delay, fn: self.callbacks.append((delay, fn)),
                         entities={})
        self.log = Obj(info=lambda *args: None,
                       exc=lambda *args: self.messages.append(args))
        self.bots = Obj(teamOf=lambda ident: self.teams.get(ident))
        self.turret = Obj(installTargetLockGate=lambda: self.lock_installs.append(True),
                          dropTargetLock=lambda ident: False)
        self.package = types.ModuleType('gui.mods.offhangar2')
        self.package.__path__ = []
        self.package.config = self.config
        self.package.log = self.log
        self.package.bots = self.bots
        self.package.turret = self.turret
        self.package.battle = Obj(isInBattle=lambda: True)
        gui = types.ModuleType('gui')
        gui.__path__ = []
        mods = types.ModuleType('gui.mods')
        mods.__path__ = []
        gui.mods = mods
        mods.offhangar2 = self.package
        for name, module in [('gui', gui), ('gui.mods', mods),
                             ('gui.mods.offhangar2', self.package),
                             ('BigWorld', self.world), ('Math', types.ModuleType('Math'))]:
            self.replace_module(name, module)
        self.spotting = self.load('spotting')
        self.package.spotting = self.spotting
        self.sync = self.load(os.path.join('simulation', 'spotting_sync'))

    def replace_module(self, name, module):
        self.saved[name] = sys.modules.get(name)
        sys.modules[name] = module

    def load(self, relative):
        name = 'gui.mods.offhangar2.' + relative.replace(os.sep, '.')
        module = types.ModuleType(name)
        module.__file__ = os.path.join(INSTALLED if PY27 else SOURCE, relative)
        self.replace_module(name, module)
        exec(read_code(relative), module.__dict__)
        return module

    def tearDown(self):
        for name, old in self.saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old
        self.assertEqual(self.messages, [])

    def vehicle(self, ident, alive=True, distance=100.0):
        return Obj(id=ident, isStarted=True, isAlive=lambda: alive,
                   pos=Obj(x=distance, z=0.0), appearance=Obj())

    def test_off_prevents_callback_and_target_lock_install(self):
        self.spotting.start()
        self.assertFalse(self.spotting._state['running'])
        self.assertEqual(self.callbacks, [])
        self.assertEqual(self.lock_installs, [])

    def test_off_reports_all_teams_and_vehicles_spotted(self):
        self.spotting.start()
        for team in (1, 2):
            for ident in (1, 2, 3, 4, 9999):
                self.assertTrue(self.spotting.isSpottedFor(team, ident))

    def test_enabled_starts_once_and_keeps_deadline_filter(self):
        self.config.BATTLE_SPOTTING = True
        self.spotting.start()
        self.spotting.start()
        self.assertTrue(self.spotting._state['running'])
        self.assertEqual(len(self.callbacks), 1)
        self.assertTrue(self.lock_installs)
        self.assertFalse(self.spotting.isSpottedFor(1, 3))
        self.spotting._spottedBy[1] = {3: 101.0, 4: 99.0}
        self.assertTrue(self.spotting.isSpottedFor(1, 3))
        self.assertFalse(self.spotting.isSpottedFor(1, 4))

    def test_hot_boolean_change_does_not_stop_existing_loop(self):
        self.config.BATTLE_SPOTTING = True
        self.spotting.start()
        self.config.BATTLE_SPOTTING = False
        self.spotting.start()
        self.assertTrue(self.spotting._state['running'])
        self.assertFalse(self.spotting.isSpottedFor(1, 3))

    def test_native_sync_off_passes_show_and_gui_through(self):
        enemy = self.vehicle(3)
        calls = []
        self.spotting._conceal = lambda veh: self.fail('Unexpected concealment')
        self.assertFalse(self.sync._unspotted_enemy(enemy))
        show = self.sync._show(lambda veh, shown: calls.append(('show', veh.id, shown)))
        gui = self.sync._start_gui(lambda veh: calls.append(('gui', veh.id)))
        show(enemy, True)
        gui(enemy)
        self.assertEqual(calls, [('show', 3, True), ('gui', 3)])
        self.assertEqual(self.spotting._hidden, set())

    def test_native_sync_on_hides_only_live_unspotted_enemy(self):
        self.config.BATTLE_SPOTTING = True
        self.assertTrue(self.sync._unspotted_enemy(self.vehicle(3)))
        self.assertFalse(self.sync._unspotted_enemy(self.vehicle(2)))
        self.assertFalse(self.sync._unspotted_enemy(self.vehicle(1)))
        self.assertFalse(self.sync._unspotted_enemy(self.vehicle(3, alive=False)))
        self.spotting._spottedBy[1] = {3: 101.0}
        self.assertFalse(self.sync._unspotted_enemy(self.vehicle(3)))

    def test_draw_and_gui_calls_are_distinct_and_no_world_leave(self):
        enemy = self.vehicle(3)
        calls = []
        enemy.onLeaveWorld = lambda: self.fail('Unexpected world unload')
        enemy.onEnterWorld = lambda: self.fail('Unexpected world reload')
        enemy.stopGUIVisual = lambda: calls.append(('gui', False))
        enemy.startGUIVisual = lambda: calls.append(('gui', True))
        self.spotting._setDrawn = lambda veh, drawn: calls.append(('draw', drawn)) or True
        self.assertTrue(self.spotting._conceal(enemy))
        self.assertTrue(self.spotting._reveal(enemy))
        self.assertEqual(calls, [('draw', False), ('gui', False),
                                 ('draw', True), ('gui', True)])

    def test_apply_to_world_never_hides_allies(self):
        friendly, enemy = self.vehicle(2), self.vehicle(3)
        calls = []
        self.spotting._position = lambda veh: veh.pos
        self.spotting._conceal = lambda veh: calls.append(veh.id) or True
        self.spotting._probeBudget = lambda: False
        live = [(2, 1, friendly, friendly.pos, True),
                (3, 2, enemy, enemy.pos, True)]
        self.spotting._applyToWorld(self.player, live, 100.0, [])
        self.assertEqual(calls, [3])
        self.assertEqual(self.spotting._hidden, set([3]))

    def test_zero_render_limit_alone_does_not_spot_enemy(self):
        self.config.SPOTTING_MAX_RENDER = 0.0
        enemy = self.vehicle(3, distance=1000.0)
        calls = []
        self.spotting._position = lambda veh: veh.pos
        self.spotting._conceal = lambda veh: calls.append(veh.id) or True
        self.spotting._probeBudget = lambda: False
        self.spotting._applyToWorld(self.player,
                                   [(3, 2, enemy, enemy.pos, True)], 100.0, [])
        self.assertEqual(calls, [3])

    def test_render_limit_can_hide_enemy_already_spotted(self):
        enemy = self.vehicle(3, distance=1000.0)
        calls = []
        self.spotting._position = lambda veh: veh.pos
        self.spotting._conceal = lambda veh: calls.append('hide') or True
        self.spotting._reveal = lambda veh: calls.append('show') or True
        self.spotting._probeBudget = lambda: False
        self.spotting._spottedBy[1] = {3: 101.0}
        live = [(3, 2, enemy, enemy.pos, True)]
        self.spotting._applyToWorld(self.player, live, 100.0, [])
        self.config.SPOTTING_MAX_RENDER = 0.0
        self.spotting._applyToWorld(self.player, live, 100.0, [])
        self.assertEqual(calls, ['hide', 'show'])
        self.assertEqual(self.spotting._hidden, set())

    def test_outline_and_lock_existing_gates_follow_spotting_state(self):
        namespace = {'config': self.config, 'BigWorld': self.world, 'log': self.log}
        enemy = self.vehicle(3)
        for name in ('_outlineAllowed', '_lockAllowed'):
            gate = function_from_module('turret', name, namespace)
            self.assertTrue(gate(enemy))
            self.spotting._state['running'] = True
            self.assertFalse(gate(enemy))
            self.assertTrue(gate(self.vehicle(2)))
            self.spotting._state['running'] = False

    @unittest.skipUnless(PY27, 'Native Python 2.7 config bytecode check')
    def test_installed_config_generic_override_keeps_ai_and_physics(self):
        namespace = {
            '_CONFIG_RESERVED': frozenset(),
            '_NAME_CHARS': 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_',
            '_JSON_OVERRIDES': json.loads('{"BATTLE_SPOTTING": false}'),
            '_JSON_SEEN': set(), '_JSON_WARNINGS': [], '_JSON_INJECTED': [],
            '_TRUE_WORDS': frozenset(['1', 'true', 'yes', 'on', 'y', 't']),
            '_FALSE_WORDS': frozenset(['0', 'false', 'no', 'off', 'n', 'f', '']),
            'BATTLE_SPOTTING': True, 'BOTS_AI': True, 'BOTS_SHOOT': True,
            'BOTS_STATIONARY': False, 'OH2_NP': 'full',
            'RB7_FULL_DISTANCE_PHYSICS': True,
        }
        for name in ('_isConfigName', '_asBool', '_coerce', '_applyOverrides'):
            namespace[name] = function_from_module('config', name, namespace)
        before = {key: namespace[key] for key in ('BOTS_AI', 'BOTS_SHOOT',
                  'BOTS_STATIONARY', 'OH2_NP', 'RB7_FULL_DISTANCE_PHYSICS')}
        namespace['_applyOverrides']()
        self.assertIs(namespace['BATTLE_SPOTTING'], False)
        self.assertEqual({key: namespace[key] for key in before}, before)
        self.assertEqual(namespace['_JSON_INJECTED'], [])
        self.assertEqual(namespace['_JSON_WARNINGS'], [])


if __name__ == '__main__':
    print('Backend:', 'installed Python 2.7 bytecode' if PY27 else 'readable source')
    unittest.main(verbosity=2)
