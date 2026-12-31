"""Adaptive angular-rate settings reach the saved J5 runtime, not XML gun arcs."""
import ast
import copy
from pathlib import Path
import tempfile
import unittest
from tank_workshop.j5_pitch_build import runtime_config, stage_runtime
from tests.test_workshop_roll_export import fixture


class AdaptiveBuildTests(unittest.TestCase):
    def test_legacy_settings_stay_legacy(self):
        scene, _, vehicle = fixture()
        self.assertNotIn('adaptive_flight', runtime_config(scene, vehicle))

    def test_saved_tuning_defaults_and_immutability(self):
        scene, _, vehicle = fixture()
        scene.settings['fixed_wing']['flight_response'] = {}
        before = copy.deepcopy(scene.settings)
        tuning = runtime_config(scene, vehicle)['adaptive_flight']
        self.assertEqual(tuning, dict(roll_reference_kmh=300., roll_max_rate_degrees=100., pitch_radius_scale=.75))
        self.assertEqual(scene.settings, before)

    def test_tuning_validation(self):
        scene, _, vehicle = fixture()
        for key, bad_values in {
            'roll_reference_kmh': [0., -1., True, '300', float('nan'), float('inf')],
            'roll_max_rate_degrees': [0., -1., True, '100', 361., float('nan')],
            'pitch_radius_scale': [0., -1., True, '.75', .001, 3., float('inf')],
        }.items():
            for value in bad_values:
                with self.subTest(key=key, value=value):
                    scene.settings['fixed_wing']['flight_response'] = {key: value}
                    with self.assertRaises(ValueError):
                        runtime_config(scene, vehicle)
        scene.settings['fixed_wing']['flight_response'] = 'fast'
        with self.assertRaises(ValueError):
            runtime_config(scene, vehicle)

    def test_real_py27_export_has_latest_100_cap_and_radius(self):
        scene, _, vehicle = fixture()
        scene.settings['fixed_wing']['flight_response'] = dict(
            roll_reference_kmh=300., roll_max_rate_degrees=100., pitch_radius_scale=.75)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = stage_runtime(scene, vehicle, root/'res', root/'generated')
            self.assertEqual(result['adaptive_flight']['roll_max_rate_degrees'], 100.)
            tree = ast.parse((root/'generated/mod_zzzzzz_j5_pitch.py').read_text(encoding='utf-8'))
            keys = {'ROLL_SPEED_SCALING', 'ROLL_REFERENCE_KMH', 'ROLL_MAX_RATE_DEGREES', 'PITCH_RADIUS_SCALE'}
            constants = {node.targets[0].id: ast.literal_eval(node.value)
                         for node in tree.body if isinstance(node, ast.Assign)
                         and isinstance(node.targets[0], ast.Name) and node.targets[0].id in keys}
            self.assertEqual(constants, dict(ROLL_SPEED_SCALING=True, ROLL_REFERENCE_KMH=300.,
                                             ROLL_MAX_RATE_DEGREES=100., PITCH_RADIUS_SCALE=.75))
            for relative in result['private_paths']:
                self.assertEqual((root/'res'/relative).read_bytes()[:4], b'\x03\xf3\x0d\x0a')


if __name__ == '__main__':
    unittest.main()
