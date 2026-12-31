# -*- coding: utf-8 -*-
"""Injected OH2 5.24 host fixtures; never imports or launches a client."""
from __future__ import division
import math
import unittest

from tank_workshop.victory_oh2 import VictoryBridge, attach, load_profile
from test_workshop_victory_broadside import Scheduler, gun


class NS(object):
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Vector(object):
    def __init__(self, *v):
        if len(v) == 1:
            v = tuple(v[0])
        self.x, self.y, self.z = v

    def __iter__(self):
        return iter((self.x, self.y, self.z))

    def __add__(self, b):
        return Vector(self.x+b.x, self.y+b.y, self.z+b.z)

    def __sub__(self, b):
        return Vector(self.x-b.x, self.y-b.y, self.z-b.z)

    def dot(self, b):
        return self.x*b.x+self.y*b.y+self.z*b.z

    def scale(self, n):
        return Vector(self.x*n, self.y*n, self.z*n)

    @property
    def length(self):
        return math.sqrt(self.dot(self))


class Matrix(object):
    def __init__(self, original=None):
        self.translation = Vector(0, 0, 0) if original is None else Vector(original.translation)
        self.angle = 0 if original is None else original.angle

    def applyVector(self, v):
        c, s = math.cos(self.angle), math.sin(self.angle)
        return Vector(c*v.x+s*v.z, v.y, -s*v.x+c*v.z)

    def applyPoint(self, v):
        return self.applyVector(v)+self.translation

    def invert(self):
        self.angle = -self.angle
        self.translation = self.applyVector(self.translation.scale(-1))


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.scheduler = Scheduler()
        self.events, self.reports, self.segments = [], [], []
        self.total, self.gui, self.alive, self.colliding = 200, False, True, False
        self.world = NS(time=self.scheduler.clock, callback=self.scheduler.schedule,
                        cancelCallback=self.scheduler.cancel)
        self.math = NS(Vector3=Vector, Matrix=Matrix)
        rows = []
        for i in range(106):
            side = 'starboard' if i < 53 else 'port'
            row = gun(i+1, deck=i % 4, side=side, z=0)
            row.update(native_index=i, muzzle_node=('HP_gunFire' if i == 0 else 'HP_Victory_Gun_%03d' % (i+1)),
                       pivot_node='HP_Victory_Pivot_%03d' % (i+1))
            rows.append(row)
        # Make a late native index the first bow station.
        rows[52]['pivot_world_m'] = (1, 0, 10)
        rows[52]['muzzle_world_m'] = (2, 0, 10)
        self.profile = dict(schema=1, vehicle_tag='uk:HMS_Victory',
                            gun_name='Gun_HMS_Victory_Broadside', default_deck=0,
                            double_click_s=0.28, interval_s=0.2, reload_s=32,
                            guns=rows)
        self.nodes = {}
        for row in rows:
            for key in ('muzzle_node', 'pivot_node'):
                matrix = Matrix()
                matrix.translation = Vector(row['muzzle_world_m'] if key == 'muzzle_node' else row['pivot_world_m'])
                self.nodes[row[key]] = matrix
        self.shell = NS(kind='ARMOR_PIERCING', armorDamage=(400, 0), effectsIndex=7,
                        kindIdx=0, caliber=117.3)
        self.descriptor = NS(type=NS(name='uk:HMS_Victory'),
                             gun=NS(name='Gun_HMS_Victory_Broadside',
                                    multiGun=[NS(gunFire=g['muzzle_node']) for g in rows]),
                             shot=NS(shell=self.shell, speed=800, gravity=9.81, maxDistance=10000))
        self.vehicle = NS(id=7, isStarted=True, isAlive=lambda: self.alive,
                          typeDescriptor=self.descriptor, matrix=Matrix(),
                          appearance=NS(compoundModel=NS(node=lambda name: self.nodes.get(name)), collisions=object()),
                          collideSegmentExt=self.collide)
        events = self.events
        class Input(object):
            isStarted, isDetached = True, False
            def handleKeyEvent(self, event):
                events.append(('stock-input', event))
                return 'stock-input'
            def getDesiredShotPoint(self):
                return Vector(1000, 0, 0)
        class Avatar(object):
            def shoot(self, *a, **kw):
                events.append(('stock-shoot', a, kw))
                return 'stock-shoot'
        self.Input, self.Avatar = Input, Avatar
        self.avatar = Avatar()
        self.avatar.playerVehicleID = 7
        self.avatar.arena = NS(period=3)
        self.avatar.inputHandler = Input()
        self.avatar.isForcedGuiControlMode = lambda: self.gui
        self.avatar.userSeesWorld = lambda: True
        self.avatar.isObserver = lambda: False
        self.avatar.updateVehicleAmmo = self.update_ammo
        self.avatar.showTracer = lambda *a: self.events.append(('tracer', a))
        self.world.player = lambda: self.avatar
        self.world.entity = lambda ident: self.vehicle if ident == 7 else None
        self.shooting = NS(_nextShotID=1, _shotsFired=0, _vehicleStats={},
                           _currentShells=lambda avatar: (self.total, min(1, self.total)),
                           _ammoCtrl=lambda avatar: NS(getCurrentShellCD=lambda: 11),
                           _gunCycle=lambda desc: dict(clipSize=1, burstSize=1, isTwinGun=False),
                           dualGunFor=lambda desc: None,
                           _mechanicFactor=lambda ident, shell: 1.5,
                           _stat=lambda table, key: table.setdefault(key, {'shots': 0}),
                           _predictedShotEffect=lambda *a, **kw: self.events.append(('effect', kw)),
                           _prefabIndex=lambda shell: -1,
                           _playShotSound=lambda *a: self.events.append(('sound', a)),
                           applyShotFeedback=lambda *a: self.events.append(('feedback', a)),
                           _flyAndResolve=lambda *a, **kw: self.events.append(('resolve', a, kw)))
        self.mechanics = NS(canShoot=lambda ident: True, hasGunReloadServer=lambda ident: False)
        self.bridge = VictoryBridge(self.world, self.math, self.shooting, self.mechanics,
                                    self.profile, report=lambda key, msg: self.reports.append(msg))
        self.server = NS(_handlers={'vehicle_shoot': lambda *a, **kw: ('stock-event', a, kw)})
        self.server.register = lambda name, handler: self.server._handlers.__setitem__(name, handler)
        self.keys = NS(KEY_LEFTMOUSE=1, KEY_F6=2, KEY_ESCAPE=3)

    def collide(self, start, end):
        self.segments.append((start, end))
        return [object()] if self.colliding else []

    def update_ammo(self, *args):
        self.events.append(('ammo', args))
        self.total = args[2]

    def click(self):
        self.assertTrue(self.bridge.input(True, self.bridge.left_key))
        self.assertTrue(self.bridge.input(False, self.bridge.left_key))

    def double(self):
        self.click()
        self.scheduler.advance(0.1)
        self.click()

    def resolved(self):
        return [e for e in self.events if e[0] == 'resolve']

    def install(self):
        self.bridge = attach(self.world, self.math, self.shooting, self.mechanics,
                             self.server, self.Input, self.Avatar, lambda e: e,
                             self.keys, self.profile, 3)
        self.bridge.report = lambda key, msg: self.reports.append(msg)
        return self.bridge

    def test_double_dispatches_53_using_native_indices_and_individual_damage(self):
        self.double()
        self.scheduler.advance(11)
        shots = self.resolved()
        self.assertEqual(len(shots), 53)
        tracers = [e[1] for e in self.events if e[0] == 'tracer']
        effects = [e[1]['gunIndex'] for e in self.events if e[0] == 'effect']
        self.assertEqual(effects[0], 52)
        self.assertEqual([t[-2] for t in tracers], effects)
        self.assertEqual(sorted(effects), list(range(53)))
        self.assertEqual(self.total, 147)
        self.assertEqual(len([e for e in self.events if e[0] == 'ammo']), 53)
        self.assertEqual(self.shooting._shotsFired, 53)
        self.assertEqual(self.shooting._nextShotID, 54)
        self.assertEqual(self.shooting._vehicleStats[7]['shots'], 53)
        for e in shots:
            self.assertAlmostEqual(e[2]['damageFactor'], 1.5*18.35/400)
        self.assertEqual(self.events[0][0], 'ammo')
        self.assertEqual(self.shell.armorDamage, (400, 0))

    def test_single_waits_and_only_selected_deck_fires(self):
        self.click()
        self.scheduler.advance(0.279)
        self.assertEqual(self.resolved(), [])
        self.scheduler.advance(4)
        indices = [e[1]['gunIndex'] for e in self.events if e[0] == 'effect']
        self.assertEqual(len(indices), 14)
        self.assertTrue(all(i % 4 == 0 and i < 53 for i in indices))

    def test_live_muzzle_is_resampled_for_each_native_barrel(self):
        self.double()
        moved = self.nodes[self.profile['guns'][0]['muzzle_node']]
        moved.translation = Vector(20, 3, 0)
        self.scheduler.advance(0.31)
        shots = self.resolved()
        self.assertEqual(len(shots), 2)
        origin = shots[1][1][5]
        self.assertEqual(tuple(origin), (20, 3, 0))
        effects = [e[1]['gunIndex'] for e in self.events if e[0] == 'effect']
        self.assertEqual(effects[:2], [52, 0])

    def test_missing_any_node_fails_closed_without_stock_or_ammo(self):
        self.install()
        del self.nodes[self.profile['guns'][105]['pivot_node']]
        event = (True, 1, 0, False)
        self.assertTrue(self.avatar.inputHandler.handleKeyEvent(event))
        self.assertIsNone(self.avatar.shoot())
        self.assertIsNone(self.server._handlers['vehicle_shoot']())
        self.scheduler.advance(1)
        self.assertEqual(self.events, [])
        self.assertTrue(any('missing node' in r for r in self.reports))

    def test_missing_collision_capability_and_own_hit_block(self):
        self.vehicle.appearance.collisions = None
        self.click()
        self.scheduler.advance(1)
        self.assertEqual(self.resolved(), [])
        self.vehicle.appearance.collisions = object()
        self.colliding = True
        self.click()
        self.scheduler.advance(2)
        self.assertEqual(self.total, 200)
        self.assertEqual(self.resolved(), [])

    def test_collision_segment_starts_outside_muzzle_and_is_bounded(self):
        self.double()
        start, end = self.segments[-1]
        origin = self.resolved()[0][1][5]
        self.assertAlmostEqual((start-origin).length, 0.05)
        self.assertAlmostEqual((end-origin).length, 150)

    def test_non_target_passes_stock_arguments_and_input_unchanged(self):
        self.install()
        self.descriptor.type.name = 'uk:Other'
        self.assertEqual(self.avatar.shoot(True, extra=2), 'stock-shoot')
        self.assertEqual(self.server._handlers['vehicle_shoot'](5, x=3), ('stock-event', (5,), {'x': 3}))
        event = (True, 1, 0, False)
        self.assertEqual(self.avatar.inputHandler.handleKeyEvent(event), 'stock-input')
        self.assertEqual(self.events[-1], ('stock-input', event))

    def test_repeat_install_and_late_registration(self):
        first = self.install()
        original_input = self.Input.handleKeyEvent
        self.assertIs(self.install(), first)
        self.assertIs(self.Input.handleKeyEvent, original_input)
        calls = []
        self.server.register('vehicle_shoot', lambda *a: calls.append(a))
        self.assertIsNone(self.server._handlers['vehicle_shoot'](1))
        self.assertEqual(calls, [])
        self.descriptor.type.name = 'uk:Other'
        self.server._handlers['vehicle_shoot'](2)
        self.assertEqual(calls, [(2,)])

    def test_gui_pause_cancels_salvo_preserves_reload_and_requires_up(self):
        self.bridge.input(True, 'LMB')
        self.scheduler.advance(0.28)
        self.assertEqual(len(self.resolved()), 1)
        ready = self.bridge.controller.ready_at('Gun_053')
        self.gui = True
        self.scheduler.advance(0.41)
        self.assertTrue(self.bridge.must_release)
        self.assertFalse(self.bridge.controller.busy)
        self.assertEqual(self.bridge.controller.ready_at('Gun_053'), ready)
        self.gui = False
        self.bridge.input(True, 'LMB', repeat=True)
        self.scheduler.advance(2)
        self.assertEqual(len(self.resolved()), 1)
        self.bridge.input(False, 'LMB')
        self.assertFalse(self.bridge.must_release)

    def test_vehicle_or_arena_change_cancels_watch_and_old_callbacks(self):
        self.double()
        old_controller = self.bridge.controller
        stale = list(self.scheduler.callbacks)
        self.avatar.arena = NS(period=3)
        self.bridge.input(True, 'F6')
        self.assertIsNone(self.bridge.controller)
        self.assertFalse(old_controller.busy)
        self.assertIsNone(self.bridge._watch_handle)
        before = len(self.resolved())
        for callback in stale:
            callback()
        self.scheduler.advance(2)
        self.assertEqual(len(self.resolved()), before)
        self.assertTrue(self.scheduler.cancelled)

    def test_up_clears_latch_even_after_gui_or_vehicle_change(self):
        self.bridge.input(True, 'LMB')
        self.gui = True
        self.assertFalse(self.bridge.input(False, 'LMB'))
        self.assertFalse(self.bridge._held)
        self.assertFalse(self.bridge.must_release)
        self.descriptor.type.name = 'uk:Other'
        self.assertFalse(self.bridge.input(False, 'LMB'))

    def test_f6_cycles_decks_ignores_repeat_and_preserves_ammo_keys(self):
        for expected in (1, 2, 3, 0):
            self.assertTrue(self.bridge.input(True, 'F6'))
            self.assertEqual(self.bridge.deck, expected)
            self.assertTrue(self.bridge.input(True, 'F6', repeat=True))
            self.assertEqual(self.bridge.deck, expected)
            self.assertTrue(self.bridge.input(True, 'F6'))
            self.assertEqual(self.bridge.deck, expected)
            self.bridge.input(False, 'F6')
        for key in ('1', '2', '3'):
            self.assertFalse(self.bridge.input(True, key))

    def test_escape_is_passed_through_but_cancels_pending(self):
        self.click()
        self.assertFalse(self.bridge.input(True, 'ESCAPE'))
        self.scheduler.advance(1)
        self.assertEqual(self.resolved(), [])

    def test_ballistic_range_solution_and_pitch_failure_do_not_consume(self):
        self.descriptor.shot.maxDistance = 50
        self.click()
        self.scheduler.advance(1)
        self.assertEqual(self.total, 200)
        self.descriptor.shot.maxDistance = 10000
        self.descriptor.shot.speed = 5
        self.click()
        self.scheduler.advance(2)
        self.assertEqual(self.total, 200)
        self.descriptor.shot.speed = 800
        for g in self.profile['guns'] + self.bridge.controller.guns:
            g['pitch_max_deg'] = 0.01
        self.click()
        self.scheduler.advance(3)
        self.assertEqual(self.total, 200)

    def test_he_or_shared_reload_mechanic_is_blocked(self):
        self.shell.kind = 'HIGH_EXPLOSIVE'
        self.click()
        self.scheduler.advance(1)
        self.assertEqual(self.total, 200)
        self.shell.kind = 'ARMOR_PIERCING'
        self.mechanics.hasGunReloadServer = lambda ident: True
        self.click()
        self.scheduler.advance(2)
        self.assertEqual(self.total, 200)

    def test_native_name_order_mismatch_is_blocked(self):
        self.descriptor.gun.multiGun.reverse()
        self.click()
        self.scheduler.advance(1)
        self.assertEqual(self.resolved(), [])
        self.assertTrue(any('order mismatch' in r for r in self.reports))

    def test_visual_failure_still_resolves_once_and_reloads(self):
        def fail(*a, **kw):
            raise RuntimeError('visual failure')
        self.shooting._predictedShotEffect = fail
        self.double()
        self.assertEqual(len(self.resolved()), 1)
        self.assertEqual(len([e for e in self.events if e[0] == 'tracer']), 1)
        self.assertAlmostEqual(self.bridge.controller.ready_at('Gun_053'), 32.1)

    def test_resolver_exception_is_committed_and_reloaded(self):
        def fail(*a, **kw):
            raise RuntimeError('resolver failure')
        self.shooting._flyAndResolve = fail
        self.double()
        self.assertEqual(self.total, 199)
        self.assertAlmostEqual(self.bridge.controller.ready_at('Gun_053'), 32.1)
        self.assertTrue(any('committed resolver error' in r for r in self.reports))

    def test_last_live_ammo_consumed_once_without_shared_reload(self):
        self.total = 1
        self.double()
        self.scheduler.advance(11)
        self.assertEqual(self.total, 0)
        self.assertEqual(len(self.resolved()), 1)
        self.assertEqual([e[1][2:] for e in self.events if e[0] == 'ammo'], [(0, 0, 0, 0, 0)])

    def test_gui_mouse_and_f6_pass_through_but_stock_shoot_remains_suppressed(self):
        self.install()
        self.gui = True
        for key in (self.keys.KEY_LEFTMOUSE, self.keys.KEY_F6):
            down = (True, key, 0, False)
            up = (False, key, 0, False)
            self.assertEqual(self.avatar.inputHandler.handleKeyEvent(down), 'stock-input')
            self.assertEqual(self.avatar.inputHandler.handleKeyEvent(up), 'stock-input')
        self.assertIsNone(self.avatar.shoot())
        self.assertIsNone(self.server._handlers['vehicle_shoot']())
        self.assertEqual(self.bridge.deck, 0)
        self.assertEqual(self.total, 200)
        self.assertFalse(self.bridge._held)
        self.assertFalse(self.bridge.must_release)

    def test_silent_ammo_update_noop_never_dispatches_or_starts_reload(self):
        self.avatar.updateVehicleAmmo = lambda *a: None
        self.double()
        self.assertEqual(self.total, 200)
        self.assertEqual(self.resolved(), [])
        self.assertEqual(self.bridge.controller.ready_at('Gun_053'), float('-inf'))
        self.assertTrue(any('ammunition update mismatch' in r for r in self.reports))

    def test_ammo_update_failure_before_commit_does_not_reload(self):
        def fail(*args):
            raise RuntimeError('ammo update failed')
        self.avatar.updateVehicleAmmo = fail
        self.double()
        self.assertEqual(self.total, 200)
        self.assertEqual(self.resolved(), [])
        self.assertEqual(self.bridge.controller.ready_at('Gun_053'), float('-inf'))

    def test_ammo_update_failure_after_commit_records_reload(self):
        def fail(*args):
            self.update_ammo(*args)
            raise RuntimeError('post-commit notification failed')
        self.avatar.updateVehicleAmmo = fail
        self.double()
        self.assertEqual(self.total, 199)
        self.assertEqual(self.resolved(), [])
        self.assertAlmostEqual(self.bridge.controller.ready_at('Gun_053'), 32.1)

    def test_auto_next_ready_deck_after_first_deck_salvo(self):
        self.profile['auto_next_ready_deck'] = True
        self.bridge.input(True, 'F6')
        self.bridge.input(False, 'F6')
        self.click()
        self.scheduler.advance(4)
        first = [e[1]['gunIndex'] for e in self.events if e[0] == 'effect']
        self.assertTrue(first)
        self.assertTrue(all(i % 4 == 1 for i in first))
        self.click()
        self.scheduler.advance(8)
        all_indices = [e[1]['gunIndex'] for e in self.events if e[0] == 'effect']
        second = all_indices[len(first):]
        self.assertTrue(second)
        self.assertTrue(all(i % 4 == 2 for i in second))

    def test_auto_deck_does_not_change_second_click_full_side_upgrade(self):
        self.bridge.deck = 2
        self.double()
        self.scheduler.advance(11)
        self.assertEqual(len(self.resolved()), 53)

    def test_loader_binary_resource_and_missing_resource(self):
        resources = NS(openSection=lambda path: NS(asBinary=b'{"schema": 1}'))
        self.assertEqual(load_profile(resources), {'schema': 1})
        with self.assertRaises(ValueError):
            load_profile(NS(openSection=lambda path: None))


if __name__ == '__main__':
    unittest.main()
