import math
import unittest

from tank_workshop.sail_animation import SailTransition


class SailTransitionTests(unittest.TestCase):
    def starts(self, value=0.):
        return {'sail-%02d' % i: value for i in range(18)}

    def test_endpoints_and_duration(self):
        for start, target in ((0., 1.), (1., 0.), (.37, .8)):
            starts = self.starts(start)
            transition = SailTransition(starts, target, 4.)
            self.assertEqual(transition.sample(0.), starts)
            self.assertEqual(transition.sample(-10.), starts)
            self.assertEqual(transition.sample(4.), self.starts(target))
            self.assertEqual(transition.sample(40.), self.starts(target))
            self.assertFalse(transition.finished(3.999))
            self.assertTrue(transition.finished(4.))
            self.assertEqual(transition.duration_s, 4.)
            self.assertAlmostEqual(max(d + length for d, length, _ in transition._schedule.values()), 4.)
            self.assertEqual(min(d for d, _, _ in transition._schedule.values()), 0.)

    def test_monotonic_no_overshoot_deploy_and_furl(self):
        for target in (0., 1.):
            starts = {uid: i / 17. for i, uid in enumerate(self.starts())}
            transition = SailTransition(starts, target, 3.)
            previous = transition.sample(0.)
            for frame in range(1, 302):
                current = transition.sample(frame / 100.)
                for uid, start in starts.items():
                    self.assertGreaterEqual(current[uid], min(start, target))
                    self.assertLessEqual(current[uid], max(start, target))
                    self.assertGreaterEqual((current[uid] - previous[uid]) * (target - start), -1e-14)
                previous = current

    def test_start_and_end_velocity_near_zero_for_each_sail(self):
        for start, target in ((0., 1.), (1., 0.)):
            transition = SailTransition(self.starts(start), target, 4.)
            epsilon = 1e-5
            for uid, (delay, duration, _) in transition._schedule.items():
                before = transition.sample(delay)[uid]
                after = transition.sample(delay + epsilon)[uid]
                end_before = transition.sample(delay + duration - epsilon)[uid]
                end = transition.sample(delay + duration)[uid]
                self.assertLess(abs(after - before) / epsilon, 1e-5)
                self.assertLess(abs(end - end_before) / epsilon, 1e-5)

    def test_stagger_varies_curves_and_is_order_independent(self):
        starts = self.starts()
        transition = SailTransition(starts, 1., 4., seed=19)
        values = transition.sample(2.)
        self.assertGreaterEqual(len(set(round(v, 5) for v in values.values())), 3)
        reverse = SailTransition(dict(reversed(list(starts.items()))), 1., 4., seed=19)
        self.assertEqual(values, reverse.sample(2.))
        self.assertNotEqual(values, SailTransition(starts, 1., 4., seed=20).sample(2.))
        self.assertTrue(any(v == 0. for v in transition.sample(.2).values()))
        self.assertTrue(any(v > 0. for v in transition.sample(.2).values()))

    def test_uniform_and_single_sail(self):
        transition = SailTransition(self.starts(), 1., 4., stagger=False)
        self.assertEqual(set(transition.sample(2.).values()), {.5})
        one = SailTransition({'a': .2}, .8, 4.)
        self.assertAlmostEqual(one.sample(2.)['a'], .5)
        self.assertEqual(one._schedule['a'], (0., 4., 0.))

    def test_rebase_and_random_access_determinism(self):
        first = SailTransition(self.starts(), 1., 4., seed=2)
        current = first.sample(1.4)
        second = SailTransition(current, 0., 3., seed=3)
        self.assertEqual(second.sample(0.), current)
        old_sample = second.sample(1.7)
        second.sample(.2)
        second.sample(3.)
        self.assertEqual(second.sample(1.7), old_sample)
        current['sail-00'] = 1.
        self.assertNotEqual(second.starts['sail-00'], 1.)

    def test_stationary_and_empty(self):
        for starts in ({}, self.starts(1.)):
            transition = SailTransition(starts, 1., 4.)
            self.assertEqual(transition.duration_s, 0.)
            self.assertTrue(transition.finished(0.))
            self.assertEqual(transition.sample(0.), starts)
        mixed = SailTransition({'a': 1., 'b': 0.}, 1., 4.)
        self.assertEqual(mixed.sample(2.)['a'], 1.)
        self.assertEqual(mixed._schedule['b'], (0., 4., 0.))

    def test_target_clamp_and_bad_inputs(self):
        self.assertEqual(SailTransition({'a': .2}, 3., 4.).target, 1.)
        self.assertEqual(SailTransition({'a': .2}, -3., 4.).target, 0.)
        for duration in (0., -1., math.nan, math.inf):
            with self.assertRaises(ValueError): SailTransition({'a': 0.}, 1., duration)
        for value in (-.01, 1.01, math.nan, math.inf):
            with self.assertRaises(ValueError): SailTransition({'a': value}, 1., 4.)
        for target in (math.nan, math.inf):
            with self.assertRaises(ValueError): SailTransition({}, target, 4.)
        for starts in ([], {'': 0.}, {1: 0.}):
            with self.assertRaises(ValueError): SailTransition(starts, 1., 4.)
        for seed in (.5, True, 'seed'):
            with self.assertRaises(ValueError): SailTransition({}, 1., 4., seed=seed)
        transition = SailTransition({'a': 0.}, 1., 4.)
        for elapsed in (math.nan, math.inf):
            with self.assertRaises(ValueError): transition.sample(elapsed)
            with self.assertRaises(ValueError): transition.finished(elapsed)


if __name__ == '__main__':
    unittest.main()
