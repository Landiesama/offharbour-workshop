"""Central-only J5 instruments, oil percentage and actual-angle readouts."""
import unittest
from tests.test_workshop_j5_hud import load
from tests.test_workshop_j5_hud_attitude_outline import pose


class CentralHudTests(unittest.TestCase):
    def setUp(self):
        self.mod = load()

    def rows(self, **kwargs):
        data = dict(speed_kmh=163., altitude_m=120., agl_m=75., throttle=1.,
                    orientation=pose(), adaptive=True, rate_pitch=26.7, rate_roll=60.,
                    status='LOCK 12345 tracking ERR 0.50deg', air_brake=True,
                    low_speed_sink=True)
        data.update(kwargs)
        return self.mod.hud_layout(data)

    def test_all_foreground_is_central_and_no_old_sidebar_nodes(self):
        rows = self.rows()
        self.assertTrue(all(abs(r['x']) <= .5 for r in rows))
        self.assertFalse(any(r['x'] == -.94 for r in rows))
        self.assertEqual(self.mod.HUD_SPEED_X, -.34)
        self.assertEqual(self.mod.HUD_ALT_X, .34)
        for part in ('flight_readout', 'flight_vertical', 'flight_agl', 'flight_flags',
                     'flight_rates', 'flight_status', 'control_hint'):
            items = [r for r in rows if r.get('part') == part]
            self.assertTrue(items, part)
            self.assertTrue(all(r['x'] == 0. for r in items), part)
        self.assertEqual(len([r for r in rows if r.get('part') == 'control_hint']), 2)
        self.assertTrue(all(len(r['text']) <= 38 for r in rows))

    def test_numeric_angles_use_actual_pose_instead_of_stale_manual_pitch(self):
        row = next(r for r in self.rows(orientation=pose(12., -25.),
                   pitch_degrees=73., roll_degrees=119.) if r.get('part') == 'flight_readout')
        self.assertEqual(row['text'], 'PITCH +12.0  ROLL -25.0')
        self.assertAlmostEqual(row['pitch_value'], 12.)
        self.assertAlmostEqual(row['roll_value'], -25.)
        self.assertEqual((row['x'], row['y']), (0., -.42))

    def test_eight_segment_bar_zero_half_full_reverse_and_clamping(self):
        for throttle, percent, count in ((0., 0., 0), (.5, 50., 4), (1., 100., 8),
                                         (-.1, 0., 0), (-1., 0., 0), (2., 100., 8)):
            with self.subTest(throttle=throttle):
                rows = self.mod.hud_oil_rows(throttle)
                background = [r for r in rows if r['part'] == 'oil_background']
                fill = [r for r in rows if r['part'] == 'oil_fill']
                value = next(r for r in rows if r['part'] == 'oil_value')
                self.assertEqual(len(background), 8)
                self.assertEqual(len(fill), count)
                self.assertEqual(value['value'], percent)
                self.assertEqual(value['text'], '%.0f%%' % percent)
                self.assertTrue(all(r['x'] == -.48 for r in rows))
                self.assertTrue(all(-.28 <= r['y'] <= .28 for r in background + fill))
                self.assertEqual([r['segment'] for r in fill], list(range(count)))
                self.assertTrue(all(r['value'] == percent for r in background + fill))

    def test_full_cap_node_budget_and_responsive_central_projection(self):
        for speed, altitude in ((0., 0.), (163., 120.), (1000., 10000.), (5., -40.)):
            for width, height in ((1920., 1080.), (1080., 1920.), (3440., 1440.)):
                rows = self.rows(speed_kmh=speed, altitude_m=altitude)
                result = self.mod.hud_outline_rows(rows, width, height)
                self.assertLess(len(result), 650)
                self.assertTrue(all(abs(r['x']) <= .5 for r in result if not r['outline']))


if __name__ == '__main__':
    unittest.main()
