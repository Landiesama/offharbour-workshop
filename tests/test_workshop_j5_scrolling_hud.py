"""Scrolling J5 HUD contracts, isolated from the game and real GUI."""
import math
import sys
import types
import unittest
from unittest.mock import patch

from test_workshop_j5_hud import load


class ScrollingHudTests(unittest.TestCase):
    def setUp(self):
        self.mod = load()

    def layout(self, **values):
        data = dict(speed_kmh=163., altitude_m=120., agl_m=0.,
                    pitch_degrees=0., roll_degrees=0., throttle=0., vspeed=0.,
                    adaptive=False, rate_pitch=26.7, rate_roll=60., status='')
        data.update(values)
        return self.mod.hud_layout(data)

    def parts(self, part, **values):
        return [row for row in self.layout(**values) if row.get('part') == part]

    def indexed(self, part, **values):
        rows = self.parts(part, **values)
        result = {row['value']: row for row in rows}
        self.assertEqual(len(result), len(rows), 'Each moving tick occurs once')
        return result

    def test_geometry_and_refresh_contract(self):
        self.assertEqual(self.mod.HUD_TAPE_ROWS, 3)
        self.assertAlmostEqual(self.mod.HUD_TAPE_SPACING, .115)
        self.assertAlmostEqual(self.mod.HUD_TAPE_HALF_HEIGHT, .345)
        self.assertAlmostEqual(self.mod.HUD_TAPE_CENTRE_GAP, .035)
        self.assertAlmostEqual(self.mod.HUD_TAPE_EDGE_FADE, .035)
        self.assertAlmostEqual(self.mod.HUD_INTERVAL, 1. / 30.)
        self.assertEqual(self.mod.HUD_DIM[3], 190)

    def test_fractional_candidates_and_inclusive_exact_boundaries(self):
        rows = self.mod.hud_tape_rows(163., 20.)
        self.assertEqual([tick for _, tick in rows], [120., 140., 160., 180., 200., 220.])
        for (offset, tick), expected in zip(rows, [-2.15, -1.15, -.15, .85, 1.85, 2.85]):
            self.assertAlmostEqual(offset, expected)
            self.assertAlmostEqual(offset, (tick - 163.) / 20.)
        rows = self.mod.hud_tape_rows(160., 20.)
        self.assertEqual([tick for _, tick in rows], [100., 120., 140., 160., 180., 200., 220.])
        self.assertEqual([offset for offset, _ in rows], [-3., -2., -1., 0., 1., 2., 3.])

    def test_candidates_use_floor_for_negative_values_and_custom_count(self):
        for value in (-163., -20.01, -19.99, -.01, 0., .01, 19.99, 20.01, 163.):
            for step, count in ((20., 3), (100., 3), (20., 1), (20., 0)):
                with self.subTest(value=value, step=step, count=count):
                    lower = int(math.ceil(value / step - count))
                    upper = int(math.floor(value / step + count))
                    expected = [index * step for index in range(lower, upper + 1)]
                    rows = self.mod.hud_tape_rows(value, step, count=count)
                    self.assertEqual([tick for _, tick in rows], expected)
                    for offset, tick in rows:
                        self.assertAlmostEqual(offset, (tick - value) / step)
                        self.assertLessEqual(abs(offset), count)

    def test_same_candidate_tick_moves_continuously_across_major_and_zero_crossings(self):
        for start, end, step in ((163., 163.125, 20.), (159.99, 160.01, 20.),
                                 (-20.01, -19.99, 20.), (-.01, .01, 20.),
                                 (99.99, 100.01, 100.), (-100.01, -99.99, 100.)):
            with self.subTest(start=start, end=end, step=step):
                before = {tick: offset for offset, tick in self.mod.hud_tape_rows(start, step)}
                after = {tick: offset for offset, tick in self.mod.hud_tape_rows(end, step)}
                common = set(before) & set(after)
                self.assertGreaterEqual(len(common), 5)
                for tick in common:
                    self.assertAlmostEqual(after[tick] - before[tick], -(end - start) / step)

    def test_current_readings_are_fixed_and_use_actual_values(self):
        for speed, altitude in ((163., 120.), (163.4, 120.4), (-163.4, -120.4)):
            for part, actual, x in (('speed_current', speed, self.mod.HUD_SPEED_X),
                                    ('altitude_current', altitude, self.mod.HUD_ALT_X)):
                with self.subTest(part=part, actual=actual):
                    rows = self.parts(part, speed_kmh=speed, altitude_m=altitude)
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0]['text'], '>%4d<' % round(actual))
                    self.assertEqual(rows[0]['x'], x)
                    self.assertEqual(rows[0]['y'], 0.)
                    self.assertEqual(rows[0]['colour'], self.mod.HUD_BRIGHT)
        self.assertEqual(self.parts('speed_current')[0]['text'], '> 163<')
        self.assertEqual(self.parts('altitude_current')[0]['text'], '> 120<')

    def test_major_entries_have_tick_identity_and_fractional_positions(self):
        for part, actual, step, x in (('speed_major', 163., 20., self.mod.HUD_SPEED_X),
                                      ('altitude_major', 120., 100., self.mod.HUD_ALT_X)):
            rows = self.indexed(part)
            expected = {tick for offset, tick in self.mod.hud_tape_rows(actual, step)
                        if abs(offset * .115) >= .035}
            self.assertEqual(set(rows), expected)
            for tick, row in rows.items():
                self.assertEqual(row['x'], x)
                self.assertAlmostEqual(row['y'], (tick - actual) / step * .115)
                self.assertIn(str(int(tick)), row['text'])

    def test_same_rendered_major_moves_down_on_increase_and_up_on_decrease(self):
        for part, field, start, step in (('speed_major', 'speed_kmh', 163., 20.),
                                         ('altitude_major', 'altitude_m', 120., 100.)):
            for delta in (.125, -.125):
                before = self.indexed(part, **{field: start})
                after = self.indexed(part, **{field: start + delta})
                common = set(before) & set(after)
                self.assertGreaterEqual(len(common), 4)
                for tick in common:
                    movement = after[tick]['y'] - before[tick]['y']
                    self.assertAlmostEqual(movement, -(delta / step) * .115)
                    self.assertLess(movement * delta, 0.)

    def test_major_crossing_and_negative_layout_do_not_reset_same_tick(self):
        for part, field, step in (('speed_major', 'speed_kmh', 20.),
                                   ('altitude_major', 'altitude_m', 100.)):
            for start in (step - .01, -step - .01, -.01):
                end = start + .02
                before = self.indexed(part, **{field: start})
                after = self.indexed(part, **{field: end})
                common = set(before) & set(after)
                self.assertGreaterEqual(len(common), 4)
                for tick in common:
                    self.assertAlmostEqual(after[tick]['y'] - before[tick]['y'],
                                           -(.02 / step) * .115)

    def test_moving_entries_clip_and_leave_centre_gap(self):
        moving = ('speed_major', 'speed_minor', 'altitude_major', 'altitude_minor')
        for actual in (-163., -20.01, -.1, 0., .1, 19.99, 160., 163., 173.75):
            rows = self.layout(speed_kmh=actual, altitude_m=actual)
            for part in moving:
                selected = [row for row in rows if row.get('part') == part]
                self.assertTrue(selected, part)
                for row in selected:
                    self.assertGreaterEqual(abs(row['y']) + 1.e-12, .035, row)
                    self.assertLessEqual(abs(row['y']), .345 + 1.e-12, row)
                    self.assertGreaterEqual(row['colour'][3], 0, row)
                    self.assertLessEqual(row['colour'][3], 255, row)

    def test_major_alpha_fades_linearly_only_in_edge_band(self):
        for part, field, step in (('speed_major', 'speed_kmh', 20.),
                                   ('altitude_major', 'altitude_m', 100.)):
            for sign in (-1., 1.):
                for distance in (.2, .310, .3275, .34):
                    actual = -sign * distance / .115 * step
                    row = self.indexed(part, **{field: actual})[0.]
                    self.assertAlmostEqual(row['y'], sign * distance)
                    expected = 190 * min(1., max(0., (.345 - distance) / .035))
                    self.assertEqual(row['colour'][:3], self.mod.HUD_DIM[:3])
                    self.assertAlmostEqual(row['colour'][3], expected, delta=1.)

    def test_minor_ticks_have_subdivision_spacing_and_never_duplicate_majors(self):
        self.assertEqual(self.mod.HUD_SPEED_SUBDIVISIONS, 4)
        self.assertEqual(self.mod.HUD_ALT_SUBDIVISIONS, 5)
        for prefix, field, major_step, minor_step, initial, x in (
                ('speed', 'speed_kmh', 20., 5., 163., self.mod.HUD_SPEED_X),
                ('altitude', 'altitude_m', 100., 20., 120., self.mod.HUD_ALT_X)):
            for actual in (initial, -initial):
                with self.subTest(prefix=prefix, actual=actual):
                    minors = self.indexed(prefix + '_minor', **{field: actual})
                    majors = self.indexed(prefix + '_major', **{field: actual})
                    low = int(math.ceil((actual - 3 * major_step) / minor_step))
                    high = int(math.floor((actual + 3 * major_step) / minor_step))
                    expected = {index * minor_step for index in range(low, high + 1)
                                if (index * minor_step) % major_step != 0
                                and abs((index * minor_step - actual) / major_step * .115) >= .035}
                    self.assertEqual(set(minors), expected)
                    self.assertFalse(set(minors) & set(majors))
                    for tick, row in minors.items():
                        self.assertNotEqual(tick % major_step, 0.)
                        self.assertAlmostEqual(row['y'], (tick - actual) / major_step * .115)
                    ordered = sorted(minors)
                    adjacent = [(a, b) for a, b in zip(ordered, ordered[1:]) if b - a == minor_step]
                    self.assertTrue(adjacent)
                    for a, b in adjacent:
                        self.assertAlmostEqual(minors[b]['y'] - minors[a]['y'],
                                               minor_step / major_step * .115)

    def test_same_minor_tick_moves_continuously(self):
        for part, field, step in (('speed_minor', 'speed_kmh', 20.),
                                   ('altitude_minor', 'altitude_m', 100.)):
            before = self.indexed(part, **{field: 163.})
            after = self.indexed(part, **{field: 163.125})
            common = set(before) & set(after)
            self.assertGreaterEqual(len(common), 10)
            for tick in common:
                self.assertAlmostEqual(after[tick]['y'] - before[tick]['y'], -(.125 / step) * .115)

    def test_five_stationary_rails_on_each_side_are_unchanged(self):
        for actual in (0., 163., -163.):
            rows = self.layout(speed_kmh=actual, altitude_m=actual)
            for x in (self.mod.HUD_SPEED_X + .085, self.mod.HUD_ALT_X - .085):
                rails = [row for row in rows if row['text'] == '|' and abs(row['x'] - x) < 1.e-12]
                self.assertEqual(len(rails), 5)
                for row, offset in zip(sorted(rails, key=lambda row: row['y']), range(-2, 3)):
                    self.assertAlmostEqual(row['y'], offset * .115)
                    self.assertEqual(row['colour'], self.mod.HUD_DIM)

    def test_invalid_inputs_produce_only_finite_layout_and_candidates(self):
        for bad in (float('nan'), float('inf'), float('-inf'), None, 'x'):
            with self.subTest(value=bad):
                for step in (20., 100.):
                    for offset, tick in self.mod.hud_tape_rows(bad, step):
                        self.assertTrue(math.isfinite(offset))
                        self.assertTrue(math.isfinite(tick))
                rows = self.layout(speed_kmh=bad, altitude_m=bad, agl_m=bad,
                                   pitch_degrees=bad, roll_degrees=bad, throttle=bad,
                                   vspeed=bad, rate_pitch=bad, rate_roll=bad, adaptive=True)
                for row in rows:
                    self.assertTrue(math.isfinite(row['x']), row)
                    self.assertTrue(math.isfinite(row['y']), row)
                    self.assertTrue(-1. <= row['x'] <= 1., row)
                    self.assertTrue(-1. <= row['y'] <= 1., row)
                    self.assertTrue(all(math.isfinite(channel) for channel in row['colour']), row)
                    self.assertNotIn('nan', row['text'].lower(), row)
                    self.assertNotIn('inf', row['text'].lower(), row)
                    if 'value' in row:
                        self.assertTrue(math.isfinite(row['value']), row)


class ScrollingHudGuiTests(unittest.TestCase):
    layout = ScrollingHudTests.layout

    def setUp(self):
        self.mod = load()
        self.created = []
        self.added = []
        self.deleted = []
        self.cancelled = []
        self.gui = types.ModuleType('GUI')

        def text(value):
            node = types.SimpleNamespace(text=value)
            self.created.append(node)
            return node

        self.gui.Text = text
        self.gui.addRoot = self.added.append
        self.gui.delRoot = self.deleted.append
        self.gui_patch = patch.dict(sys.modules, {'GUI': self.gui})
        self.gui_patch.start()
        self.addCleanup(self.gui_patch.stop)
        self.mod.BigWorld.cancelCallback = self.cancelled.append

    def test_gui_pool_reuses_nodes_and_hides_unused_tail(self):
        candidates = [self.layout(speed_kmh=value, altitude_m=value) for value in (0., 3., 10., 20., 163.)]
        fullest = max(candidates, key=len)
        shortest = min(candidates, key=len)
        outlined_shortest = self.mod.hud_outline_rows(shortest)
        self.mod._hud_render(fullest)
        nodes = list(self.mod._hud_nodes)
        self.assertEqual(len(self.created), len(fullest) * 5)
        self.assertEqual(self.added, nodes)
        self.mod._hud_render(shortest)
        self.assertEqual([id(node) for node in self.mod._hud_nodes], [id(node) for node in nodes])
        self.assertEqual(len(self.created), len(fullest) * 5)
        for node, row in zip(nodes, outlined_shortest):
            self.assertTrue(node.visible)
            self.assertEqual(node.text, row['text'])
            self.assertEqual(node.position, (row['x'], row['y'], row['z']))
            self.assertEqual(node.font, row['font'])
            self.assertEqual(node.colour, row['colour'])
        self.assertTrue(all(not node.visible for node in nodes[len(outlined_shortest):]))
        self.mod._hud_render(shortest[:2])
        self.assertTrue(all(not node.visible for node in nodes[10:]))
        self.mod._hud_hide()
        self.assertTrue(all(not node.visible for node in nodes))
        self.mod._hud_render(fullest)
        self.assertEqual(len(self.created), len(nodes))
        self.assertTrue(all(node.visible for node in nodes))

    def test_fini_removes_pool_and_cancels_callback_once(self):
        self.mod._hud_render(self.layout())
        nodes = list(self.mod._hud_nodes)
        self.mod._hud_callback = 77
        self.mod.fini()
        self.assertEqual(self.cancelled, [77])
        self.assertIsNone(self.mod._hud_callback)
        self.assertEqual(self.mod._hud_nodes, [])
        self.assertCountEqual([id(node) for node in self.deleted], [id(node) for node in nodes])
        self.mod.fini()
        self.assertEqual(self.cancelled, [77])
        self.assertEqual(len(self.deleted), len(nodes))

    def test_tick_without_player_hides_pool_and_schedules_thirty_hz(self):
        self.mod._hud_render(self.layout())
        offhangar = types.ModuleType('gui.mods.offhangar2')
        offhangar.battle = types.SimpleNamespace(isInBattle=lambda: False)
        offhangar.drive = types.SimpleNamespace()
        modules = {'gui': types.ModuleType('gui'), 'gui.mods': types.ModuleType('gui.mods'),
                   'gui.mods.offhangar2': offhangar}
        scheduled = []
        self.mod.BigWorld.callback = lambda interval, fn: scheduled.append((interval, fn)) or 88
        with patch.dict(sys.modules, modules), patch.object(self.mod, 'player_state', return_value=None):
            self.mod._hud_tick()
        self.assertTrue(all(not node.visible for node in self.mod._hud_nodes))
        self.assertEqual(len(scheduled), 1)
        self.assertAlmostEqual(scheduled[0][0], 1. / 30.)
        self.assertIs(scheduled[0][1], self.mod._hud_tick)
        self.assertEqual(self.mod._hud_callback, 88)


if __name__ == '__main__':
    unittest.main()
