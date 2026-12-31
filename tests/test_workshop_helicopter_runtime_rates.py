"""Configured helicopter attitude rates and legacy easing compatibility."""
import ast
import math
from pathlib import Path
import unittest

class HelicopterRuntimeRateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / 'tank_workshop' / 'z10me_flight.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('_ease', '_attitude_step')]
        cls.ns = {}
        exec(compile(tree, str(path), 'exec'), cls.ns)

    def test_pitch_degrees_per_second(self):
        angle, _ = self.ns['_attitude_step']((0., 0., 0.), 0., math.radians(30.), .1, 2., math.radians(15.))
        self.assertAlmostEqual(math.degrees(angle), 1.5)

    def test_roll_no_overshoot(self):
        angle, segment = 0., (0., 0., 0.)
        for _ in range(100):
            angle, segment = self.ns['_attitude_step'](segment, angle, math.radians(-10.), .1, 2., math.radians(5.))
            self.assertGreaterEqual(angle, math.radians(-10.))
        self.assertAlmostEqual(math.degrees(angle), -10.)

    def test_legacy_unchanged(self):
        args = ((0., 0., 0.), .05, .3, .1, 2.)
        self.assertEqual(self.ns['_attitude_step'](*args, None), self.ns['_ease'](*args))

    def test_zero_rate_holds(self):
        angle, _ = self.ns['_attitude_step']((0., 0., 0.), .1, .5, .1, 2., 0.)
        self.assertEqual(angle, .1)

if __name__ == '__main__':
    unittest.main()
