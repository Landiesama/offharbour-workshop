"""Isolated J5 gunsight HUD layout contracts; no client or GUI required."""
import importlib.util
import math
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


def load():
    keys = types.ModuleType('Keys')
    for index, name in enumerate(('KEY_SPACE', 'KEY_LCONTROL', 'KEY_RCONTROL'), 1):
        setattr(keys, name, index)
    big = types.ModuleType('BigWorld')
    big.callback = lambda *args: 1
    big.cancelCallback = lambda ident: None
    big.player = lambda: None
    with patch.dict(sys.modules, {'BigWorld': big, 'Keys': keys}):
        spec = importlib.util.spec_from_file_location(
            '_j5_hud_tested', Path(__file__).parents[1] / 'tank_workshop' / 'j5_throttle.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class HudTests(unittest.TestCase):
    def setUp(self):
        self.mod = load()

    def rows(self, **values):
        data = dict(speed_kmh=0., altitude_m=0., agl_m=0., pitch_degrees=0., roll_degrees=0.,
                    throttle=0., vspeed=0., adaptive=False, rate_pitch=26.7, rate_roll=60.,
                    status='')
        data.update(values)
        return self.mod.hud_layout(data)

    def texts(self, **values):
        return [row['text'] for row in self.rows(**values)]

    def test_speed_tape_scrolls_around_exact_fixed_reading(self):
        rows = self.mod.hud_tape_rows(163., 20.)
        self.assertEqual([v for _, v in rows], [120., 140., 160., 180., 200., 220.])
        for offset, value in rows:
            self.assertAlmostEqual(offset, (value - 163.) / 20.)
        elements = [r for r in self.rows(speed_kmh=163.) if r.get('part') == 'speed_current']
        self.assertEqual(len(elements), 1)
        self.assertEqual(elements[0]['text'], '> 163<')
        self.assertEqual(elements[0]['y'], 0.)
        self.assertEqual(elements[0]['colour'], self.mod.HUD_BRIGHT)

    def test_altitude_tape_uses_hundred_metre_steps(self):
        rows = self.mod.hud_tape_rows(-40., self.mod.HUD_ALT_STEP_M)
        self.assertEqual([v for _, v in rows], [-300., -200., -100., 0., 100., 200.])
        texts = [r['text'] for r in self.rows(altitude_m=-40.) if r['x'] == self.mod.HUD_ALT_X]
        self.assertIn('> -40<', texts)
        self.assertIn('-- -200', texts)

    def test_pitch_sign_ladder_and_clipping(self):
        self.assertAlmostEqual(self.mod.hud_pitch_offset(10.), -.10)
        self.assertAlmostEqual(self.mod.hud_pitch_offset(-10.), .10)
        self.assertEqual(self.mod.hud_pitch_offset(90.), -.34)
        self.assertEqual(self.mod.hud_pitch_offset(-90.), .34)
        marks = self.mod.hud_ladder_rows(0.)
        self.assertEqual([m for m, _ in marks], [-15., -10., -5., 5., 10., 15.])
        for mark, y in marks:
            self.assertAlmostEqual(y, mark * .010)
        self.assertGreaterEqual(len(self.mod.hud_ladder_rows(60.)), 3)
        self.assertEqual([m for m, _ in self.mod.hud_ladder_rows(40.)], [25., 30., 35., 45., 50., 55.])
        texts = self.texts(pitch_degrees=0.)
        self.assertIn('--+5--', texts)
        self.assertIn('---5--', texts)
        self.assertEqual(sum(1 for row in self.rows() if row.get('horizon_segment')), self.mod.HUD_HORIZON_POINTS)

    def test_bank_index_is_bounded_symmetric_and_monotonic(self):
        limit = self.mod.HUD_BANK_HALF_WIDTH
        self.assertAlmostEqual(self.mod.hud_bank_x(0.), 0.)
        self.assertAlmostEqual(self.mod.hud_bank_x(30.), -self.mod.hud_bank_x(-30.))
        self.assertAlmostEqual(self.mod.hud_bank_x(180.), limit)
        self.assertAlmostEqual(self.mod.hud_bank_x(-180.), -limit)
        values = [self.mod.hud_bank_x(angle) for angle in self.mod.HUD_BANK_MARKS]
        self.assertEqual(values, sorted(values))
        marks = [r for r in self.rows(roll_degrees=25.) if r['y'] == .30]
        self.assertEqual(len(marks), len(self.mod.HUD_BANK_MARKS))
        pointer = [r for r in self.rows(roll_degrees=25.) if r['text'] == 'v'][0]
        self.assertAlmostEqual(pointer['x'], self.mod.hud_bank_x(25.))
        self.assertEqual(pointer['colour'], self.mod.HUD_WARN)

    def test_snapshot_reads_published_flight_state_only(self):
        state = types.SimpleNamespace(
            speed=100., position=types.SimpleNamespace(y=250.), vSpeed=3.2, _j5AGL=40.,
            _j5Throttle=.35, _j5PitchDegrees=6.5, _j5RollDegrees=-12., _j5AdaptiveRates=True,
            _j5PitchRateDegrees=26.7, _j5RollRateDegrees=20., _j5AimStatus='manual')
        data = self.mod.hud_snapshot(state)
        self.assertAlmostEqual(data['speed_kmh'], 360.)
        self.assertEqual(data['altitude_m'], 250.)
        self.assertEqual(data['agl_m'], 40.)
        self.assertAlmostEqual(data['throttle'], .35)
        self.assertTrue(data['adaptive'])
        self.assertEqual(data['status'], 'AIM manual 0.0deg')

    def test_lock_and_scope_status_lines(self):
        locked = types.SimpleNamespace(_j5LockTargetID=4242, _j5AimStatus='lock_pull',
                                       _j5LockErrorDegrees=2.5)
        self.assertTrue(self.mod.hud_status(locked).startswith('LOCK 4242 lock_pull'))
        scoped = types.SimpleNamespace(_j5SniperFollow=True, _j5AimStatus='sniper_pull',
                                       _j5LockErrorDegrees=1.25)
        self.assertTrue(self.mod.hud_status(scoped).startswith('SCOPE sniper_pull'))
        self.assertEqual(self.mod.hud_status(types.SimpleNamespace()), '')

    def test_legacy_single_line_readout_is_gone(self):
        texts = self.texts(speed_kmh=360., altitude_m=120., adaptive=True, status='LOCK 1 lock 0.1deg')
        joined = ' | '.join(texts)
        self.assertIn('SPD K/H', texts)
        self.assertIn('ALT   M', texts)
        self.assertIn('THR +0%  VS +0.0', texts)
        self.assertIn('RATE P 26.7 R 60.0 deg/s', texts)
        self.assertIn('SPACE/CTRL THR   S/W PITCH', texts)
        self.assertIn('A/D ROLL   Q/E YAW', texts)
        self.assertNotIn('J-5 THROTTLE', joined)
        self.assertNotIn('deg/s  PITCH', joined)

    def test_invalid_values_stay_finite_and_on_screen(self):
        for bad in (float('nan'), float('inf'), None, 'x'):
            elements = self.rows(speed_kmh=bad, altitude_m=bad, pitch_degrees=bad,
                                 roll_degrees=bad, throttle=bad, vspeed=bad,
                                 rate_pitch=bad, rate_roll=bad)
            for row in elements:
                self.assertNotIn('nan', row['text'].lower(), row)
                self.assertNotIn('inf', row['text'].lower(), row)
                self.assertTrue(-1. <= row['x'] <= 1., row)
                self.assertTrue(-1. <= row['y'] <= 1., row)

    def test_adaptive_rate_line_only_when_enabled(self):
        self.assertNotIn('RATE P 26.7 R 60.0 deg/s', self.texts())
        self.assertIn('RATE P 26.7 R 60.0 deg/s', self.texts(adaptive=True))

    def test_pitch_and_roll_readout_matches_state(self):
        self.assertIn('PITCH +6.5  ROLL -12.0', self.texts(pitch_degrees=6.5, roll_degrees=-12.))


if __name__ == '__main__':
    unittest.main()
