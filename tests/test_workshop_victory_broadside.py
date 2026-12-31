# -*- coding: utf-8 -*-
"""Deterministic engine-free Victory input, geometry and scheduling tests."""
from __future__ import division
import heapq
import io
import json
import math
import os
import unittest

from tank_workshop.victory_broadside import (
    VictoryBroadsideController, build_plan, gun_can_bear, target_side)


def gun(number=1, deck=1, side='starboard', z=0, y=0, **changes):
    sign = 1 if side == 'starboard' else -1
    row = dict(gun_id='Gun_%03d' % number, deck_index=deck, side=side,
               pivot_world_m=(sign, y, z), muzzle_world_m=(sign*2, y, z),
               outward_bore_vector=(sign, 0, 0), yaw_min_deg=-80,
               yaw_max_deg=80, pitch_min_deg=-80, pitch_max_deg=80,
               proposed_damage=18.35)
    row.update(changes)
    return row


class Scheduler(object):
    def __init__(self):
        self.now, self.serial, self.queue = 0.0, 0, []
        self.cancelled, self.callbacks = set(), []

    def clock(self):
        return self.now

    def schedule(self, delay, callback):
        self.serial += 1
        heapq.heappush(self.queue, (self.now+delay, self.serial, callback))
        self.callbacks.append(callback)
        return self.serial

    def cancel(self, handle):
        self.cancelled.add(handle)

    def advance(self, until):
        while self.queue and self.queue[0][0] <= until:
            time, handle, callback = heapq.heappop(self.queue)
            self.now = time
            if handle not in self.cancelled:
                callback()
        self.now = until


class GeometryTests(unittest.TestCase):
    def test_sides_decks_and_no_shared_forward_axis(self):
        rows = [gun(), gun(2, deck=2), gun(3, side='port')]
        self.assertEqual([g['gun_id'] for g in build_plan(rows, (100, 0, 0), 2)], ['Gun_002'])
        self.assertEqual([g['gun_id'] for g in build_plan(rows, (-100, 0, 0))], ['Gun_003'])
        self.assertIsNone(target_side((0, 0, 100)))
        self.assertTrue(gun_can_bear(gun(yaw_min_deg=-1, yaw_max_deg=1), (100, 0, 0)))
        self.assertFalse(gun_can_bear(gun(yaw_min_deg=-1, yaw_max_deg=1), (100, 0, 10)))

    def test_signed_yaw_both_sides_and_pitch(self):
        star = gun(yaw_min_deg=0, yaw_max_deg=15, pitch_min_deg=-5, pitch_max_deg=10)
        port = gun(side='port', yaw_min_deg=0, yaw_max_deg=15)
        self.assertTrue(gun_can_bear(star, (100, 0, -10)))
        self.assertFalse(gun_can_bear(star, (100, 0, 10)))
        self.assertTrue(gun_can_bear(port, (-100, 0, 10)))
        self.assertFalse(gun_can_bear(port, (-100, 0, -10)))
        self.assertTrue(gun_can_bear(star, (100, 10, -1)))
        self.assertFalse(gun_can_bear(star, (100, 30, -1)))
        self.assertFalse(gun_can_bear(star, (100, -30, -1)))

    def test_oblique_and_pitched_bore(self):
        bore = (0.8, 0.36, 0.48)
        g = gun(outward_bore_vector=bore, yaw_min_deg=-0.001,
                yaw_max_deg=0.001, pitch_min_deg=-0.001, pitch_max_deg=0.001)
        target = tuple(g['muzzle_world_m'][i] + 100*bore[i] for i in range(3))
        self.assertTrue(gun_can_bear(g, target))
        self.assertFalse(gun_can_bear(g, (100, 0, 0)))

    def test_invalid_backwards_and_zero_distance(self):
        g = gun()
        for target in ((1, 0, 0), (2, 0, 0), (0.5, 0, 0),
                       (float('nan'), 0, 0), (100, float('inf'), 0), None):
            self.assertFalse(gun_can_bear(g, target))
        for field, value in (('outward_bore_vector', (0, 0, 0)),
                             ('outward_bore_vector', (0, 1, 0)),
                             ('muzzle_world_m', (float('inf'), 0, 0)),
                             ('yaw_max_deg', float('nan'))):
            self.assertFalse(gun_can_bear(gun(**{field: value}), (100, 0, 0)))
        self.assertFalse(gun_can_bear(gun(outward_bore_vector=(-1, 0, 0)), (100, 0, 0)))

    def test_station_order_native_indices_and_clear(self):
        rows = [gun(9, deck=3, z=10.03), gun(7, deck=1, z=10.01, y=2),
                gun(8, deck=1, z=10.02, y=1), gun(6, deck=1, z=12),
                gun(5, deck=1, z=-10)]
        p = build_plan(rows, (100, 0, 0))
        self.assertEqual([g['gun_id'] for g in p], ['Gun_006', 'Gun_008', 'Gun_007', 'Gun_009', 'Gun_005'])
        self.assertEqual([g['native_index'] for g in p], [5, 7, 6, 8, 4])
        self.assertEqual([g['ordinal'] for g in p], list(range(5)))
        self.assertNotIn('ordinal', rows[0])
        p = build_plan(rows, (100, 0, 0), is_clear=lambda g, t, f: g['gun_id'] != 'Gun_008')
        self.assertEqual(len(p), 4)
        self.assertEqual(p[-1]['proposed_damage'], 18.35)

    def test_source_catalog_106_and_sides(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        path = os.path.join(root, u'模型制作', u'HMS_Victory_英国十级HT_20261203',
                            u'设计资料', u'炮位清单.json')
        with io.open(path, encoding='utf-8') as stream:
            rows = json.load(stream)
        self.assertEqual(len(rows), 106)
        self.assertEqual(sum(g['side'] == 'starboard' for g in rows), 53)
        self.assertEqual(sum(g['side'] == 'port' for g in rows), 53)
        for g in rows:
            b, p = g['outward_bore_vector'], g['pivot_world_m']
            target = tuple(p[i] + 1000*b[i] for i in range(3))
            self.assertTrue(gun_can_bear(g, target), g['gun_id'])
            plan = build_plan([g], target)
            self.assertEqual(plan[0]['native_index'], int(g['gun_id'].split('_')[1])-1)


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.scheduler = Scheduler()
        self.target, self.frame = (100, 0, 0), (0, 0, 0)
        self.active, self.ammo = True, 200
        self.blocked, self.failed, self.shots = set(), set(), []
        self.make([gun(1, z=1), gun(2, deck=2, z=0), gun(3, z=-1)])

    def make(self, rows, **kwargs):
        self.controller = VictoryBroadsideController(
            rows, self.scheduler.clock, self.scheduler.schedule, self.scheduler.cancel,
            lambda: self.target, lambda: self.frame,
            lambda target, frame: tuple(target[i]-frame[i] for i in range(3)),
            self.fire, is_clear=lambda g, t, f: g['gun_id'] not in self.blocked,
            is_active=lambda: self.active, has_ammo=lambda g: self.ammo > 0, **kwargs)
        return self.controller

    def fire(self, g, target, frame):
        if g['gun_id'] in self.failed:
            return False
        self.ammo -= 1
        self.shots.append((self.scheduler.now, g['gun_id'], g['proposed_damage'], target, frame))
        return True

    def click(self, deck=1, token=None):
        result = self.controller.press(deck, token)
        self.controller.release(token)
        return result

    def double(self):
        self.click()
        self.scheduler.advance(0.1)
        self.click()

    def test_single_waits_then_only_one_deck(self):
        self.assertTrue(self.click())
        self.scheduler.advance(0.279)
        self.assertEqual(self.shots, [])
        self.scheduler.advance(1)
        self.assertEqual([s[1] for s in self.shots], ['Gun_001', 'Gun_003'])
        self.assertAlmostEqual(self.shots[0][0], 0.28)
        self.assertAlmostEqual(self.shots[1][0], 0.48)

    def test_double_upgrades_without_first_click_fire_and_is_idempotent(self):
        self.double()
        self.assertEqual(len(self.shots), 1)
        self.assertAlmostEqual(self.shots[0][0], 0.1)
        self.scheduler.advance(1)
        for callback in self.scheduler.callbacks:
            callback()
        self.assertEqual([s[1] for s in self.shots], ['Gun_001', 'Gun_002', 'Gun_003'])
        self.assertIsNone(self.controller.pending)
        self.assertFalse(self.controller.busy)

    def test_window_boundary_half_open_before_and_exact(self):
        self.click()
        self.scheduler.advance(0.28-1e-8)
        self.click()
        self.scheduler.advance(2)
        self.assertEqual(len(self.shots), 3)
        self.setUp()
        self.click()
        # Input wins event-loop ordering at the exact deadline: still a single.
        self.scheduler.now = 0.28
        self.assertFalse(self.click())
        self.scheduler.advance(2)
        self.assertEqual([s[1] for s in self.shots], ['Gun_001', 'Gun_003'])

    def test_busy_third_press_long_hold_and_token_dedup(self):
        self.assertTrue(self.controller.press(1, 'a'))
        self.assertFalse(self.controller.press(1, 'b'))
        self.controller.release()
        self.assertFalse(self.click(token='a'))
        self.scheduler.advance(0.1)
        self.assertTrue(self.click(token='c'))
        self.assertFalse(self.click(token='d'))
        self.scheduler.advance(0.4)
        self.assertFalse(self.click(token='e'))
        self.scheduler.advance(2)
        self.assertEqual(len(self.shots), 3)
        self.assertIsNone(self.controller.pending)

    def test_third_press_suppressed_even_for_one_barrel(self):
        self.make([gun()])
        self.double()
        self.assertFalse(self.click())
        self.scheduler.advance(1)
        self.assertEqual(len(self.shots), 1)
        self.assertIsNone(self.controller.pending)

    def test_53_slots_last_is_10_4_seconds_and_no_queue(self):
        self.make([gun(i+1, z=26-i) for i in range(53)])
        self.double()
        self.assertEqual(len(self.controller.last_plan), 53)
        self.scheduler.advance(4)
        self.assertFalse(self.click())
        self.scheduler.advance(20)
        self.assertEqual(len(self.shots), 53)
        self.assertAlmostEqual(self.shots[-1][0]-self.shots[0][0], 10.4)
        self.assertEqual(self.ammo, 147)

    def test_live_blocked_slot_keeps_damage_and_timing(self):
        self.double()
        self.blocked.add('Gun_002')
        self.scheduler.advance(2)
        self.assertEqual([s[1] for s in self.shots], ['Gun_001', 'Gun_003'])
        self.assertAlmostEqual(self.shots[-1][0], 0.5)
        self.assertEqual([s[2] for s in self.shots], [18.35, 18.35])
        self.assertEqual(self.ammo, 198)
        self.assertEqual(self.controller.ready_at('Gun_002'), float('-inf'))

    def test_moving_target_and_frame_are_resampled(self):
        self.double()
        self.target = (-100, 0, 0)
        self.scheduler.advance(0.31)
        self.target, self.frame = (110, 0, 0), (10, 0, 0)
        self.scheduler.advance(2)
        self.assertEqual([s[1] for s in self.shots], ['Gun_001', 'Gun_003'])
        self.assertEqual(self.shots[-1][3:], ((110, 0, 0), (10, 0, 0)))

    def test_frame_rotation_adapter_can_remove_arc(self):
        self.controller.to_local = lambda target, frame: (target[0], 0, frame)
        self.frame = 0
        self.double()
        self.frame = 10000
        self.scheduler.advance(2)
        self.assertEqual(len(self.shots), 1)

    def test_cancel_pending_active_and_stale_callbacks_after_restart(self):
        self.click()
        stale = list(self.scheduler.callbacks)
        self.controller.cancel()
        for callback in stale:
            callback()
        self.assertEqual(self.shots, [])
        self.double()
        stale = list(self.scheduler.callbacks)
        self.controller.cancel(reset_reload=True)
        self.scheduler.advance(1)
        self.click(deck=2)
        for callback in stale:
            callback()
        self.scheduler.advance(2)
        self.assertEqual([s[1] for s in self.shots], ['Gun_001', 'Gun_002'])

    def test_per_barrel_reload_other_deck_still_available(self):
        self.click()
        self.scheduler.advance(1)
        self.click(deck=2)
        self.scheduler.advance(2)
        self.assertEqual([s[1] for s in self.shots], ['Gun_001', 'Gun_003', 'Gun_002'])
        self.click()
        self.scheduler.advance(3)
        self.assertEqual(len(self.shots), 3)
        self.scheduler.advance(33)
        self.click()
        self.scheduler.advance(34)
        self.assertEqual(len(self.shots), 5)

    def test_ammo_and_fire_failure_do_not_reload_or_redistribute(self):
        self.failed.add('Gun_002')
        self.double()
        self.scheduler.advance(0.31)
        self.ammo = 0
        self.scheduler.advance(2)
        self.assertEqual(len(self.shots), 1)
        self.assertEqual(self.controller.ready_at('Gun_002'), float('-inf'))
        self.assertEqual(self.controller.ready_at('Gun_003'), float('-inf'))
        self.assertAlmostEqual(self.controller.ready_at('Gun_001'), 32.1)
        self.assertFalse(self.controller.busy)

    def test_lifecycle_and_invalid_target_gates(self):
        self.active = False
        self.assertFalse(self.click())
        self.active = True
        self.double()
        self.active = False
        self.scheduler.advance(2)
        self.assertEqual(len(self.shots), 1)
        self.controller.cancel()
        self.active, self.target = True, (float('nan'), 0, 0)
        self.assertFalse(self.click())

    def test_side_change_does_not_upgrade_or_fire_wrong_side(self):
        self.click()
        self.scheduler.advance(0.1)
        self.target = (-100, 0, 0)
        self.assertFalse(self.click())
        self.scheduler.advance(1)
        self.assertEqual(self.shots, [])

    def test_hold_past_window_never_becomes_a_double(self):
        self.assertTrue(self.controller.press(1))
        self.scheduler.advance(1)
        self.assertFalse(self.controller.press(2))
        self.scheduler.advance(2)
        self.assertEqual([s[1] for s in self.shots], ['Gun_001', 'Gun_003'])
        self.controller.release()
        self.assertTrue(self.click(deck=2))
        self.scheduler.advance(3)
        self.assertEqual(self.shots[-1][1], 'Gun_002')

    def test_target_disappears_between_slots(self):
        self.double()
        self.target = None
        self.scheduler.advance(2)
        self.assertEqual(len(self.shots), 1)
        self.assertFalse(self.controller.busy)
        self.assertFalse(self.click())

    def test_reload_exact_deadline_is_available(self):
        self.make([gun()])
        self.double()
        self.assertAlmostEqual(self.controller.ready_at('Gun_001'), 32.1)
        self.scheduler.advance(31.82)
        self.click()
        self.scheduler.advance(32.1)
        self.assertEqual(len(self.shots), 2)
        self.assertAlmostEqual(self.shots[-1][0], 32.1)

    def test_port_input_only_fires_port_barrels(self):
        self.make([gun(1), gun(2, side='port'), gun(3, side='port', deck=2)])
        self.target = (-100, 0, 0)
        self.double()
        self.scheduler.advance(2)
        self.assertEqual([s[1] for s in self.shots], ['Gun_002', 'Gun_003'])

    def test_initial_reload_filter_compacts_plan_and_avoids_empty_busy(self):
        self.controller._reload['Gun_001'] = 100
        self.controller._reload['Gun_003'] = 100
        self.click()
        self.scheduler.advance(0.28)
        self.assertFalse(self.controller.busy)
        self.assertEqual(self.controller.last_plan, [])
        self.assertEqual(self.shots, [])
        self.scheduler.advance(1)
        self.click()
        self.scheduler.advance(1.1)
        self.click()
        self.assertEqual([g['gun_id'] for g in self.controller.last_plan], ['Gun_002'])
        self.assertEqual(self.controller.last_plan[0]['ordinal'], 0)
        self.assertEqual(self.controller.last_plan[0]['delay_s'], 0)
        self.assertEqual(self.shots[0][1], 'Gun_002')

    def test_initial_empty_ammo_does_not_schedule_busy_slots(self):
        self.ammo = 0
        self.double()
        self.assertEqual(self.controller.last_plan, [])
        self.assertFalse(self.controller.busy)
        self.assertEqual(self.shots, [])

    def test_configuration_rejects_invalid_durations(self):
        for name in ('double_click_s', 'interval_s', 'reload_s'):
            for value in (0, -1, float('nan'), float('inf')):
                with self.assertRaises(ValueError):
                    self.make([gun()], **{name: value})


if __name__ == '__main__':
    unittest.main()
