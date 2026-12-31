import unittest

from tank_workshop.barrel_runtime import build_salvo, dispatch_salvo, validate_config


def config():
    return {'schema': 1, 'barrels': [
        dict(index=i, id=str(i), pivot_node='pivot'+str(i), muzzle_node='muzzle'+str(i),
             min_pitch=-5, max_pitch=10+i*10, damage=400+i*50,
             pivot_turret_local=(i, 0, 1), muzzle_pivot_local=(0, 0, 2))
        for i in range(3)]}


class BarrelRuntimeTests(unittest.TestCase):
    def test_three_tubes_keep_separate_origins_velocity_and_damage(self):
        shots = build_salvo(validate_config(config()), 35, 800, 3)
        self.assertEqual([s['delay'] for s in shots], [0, .2, .4])
        self.assertEqual([s['pitch'] for s in shots], [10, 20, 30])
        self.assertEqual([s['origin'][0] for s in shots], [0, 1, 2])
        self.assertEqual([s['damage'] for s in shots], [400, 450, 500])
        self.assertAlmostEqual(shots[-1]['origin'][1], 1.0)
        self.assertAlmostEqual(shots[-1]['velocity'][1], 400.0)
        self.assertEqual(len(build_salvo(validate_config(config()), 35, 800, 1)), 1)
        self.assertEqual(build_salvo(validate_config(config()), 35, 800, 0), [])

    def test_invalid_configuration_is_rejected(self):
        for key, bad in [('index', 99), ('max_pitch', float('nan')), ('damage', -1),
                         ('muzzle_node', 'muzzle0'), ('pivot_turret_local', [0, 1])]:
            candidate = config()
            candidate['barrels'][1][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_config(candidate)

    def test_callbacks_fire_each_barrel_once_and_skip_after_vehicle_change(self):
        shots = build_salvo(validate_config(config()), -20, 800, 3)
        self.assertEqual([s['pitch'] for s in shots], [-5, -5, -5])
        pending, fired, current = [], [], [True]
        self.assertTrue(dispatch_salvo(shots, lambda: current[0],
                                       lambda delay, callback: pending.append(callback), fired.append))
        self.assertEqual([s['index'] for s in fired], [0])
        pending[0]()
        pending[0]()
        current[0] = False
        pending[1]()
        self.assertEqual([s['damage'] for s in fired], [400, 450])
