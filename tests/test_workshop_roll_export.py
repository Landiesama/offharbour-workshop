"""Native roll export integration, without a game build or client access."""
import ast
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop.core import Scene
from tank_workshop.j5_pitch_build import runtime_config, stage_runtime


def fixture():
    scene = Scene()
    parent = scene.add_empty('assembly')
    parent.position = [10., 2., -4.]
    parent.rotation = [0., 0., 90.]
    hull = scene.add_empty('hull'); hull.role = 'hull'
    hull.parent = parent.uuid; hull.position = [2., 3., 5.]
    scene.settings['fixed_wing'] = {'roll_pivot': {
        'version': 1, 'pivot': [11., 0., -2.], 'roll_rate': 75.}}
    vehicle = ET.fromstring('<Ch_J5Ground><chassis><stock><hullPosition>0 1.8 -0.5</hullPosition></stock></chassis></Ch_J5Ground>')
    return scene, hull, vehicle


class RollExportTests(unittest.TestCase):
    def test_transformed_hull_world_origin_and_actual_attachment(self):
        scene, hull, vehicle = fixture()
        config = runtime_config(scene, vehicle)
        origin = scene.world_matrix(hull.uuid)[:3, 3]
        np.testing.assert_allclose(config['hull_origin'], origin)
        np.testing.assert_allclose(config['pivot_native'], np.array([11., 0., -2.]) - origin + [0., 1.8, -.5])
        self.assertEqual(config['roll_rate_degrees_per_second'], 75.)
        self.assertEqual(scene.settings['fixed_wing']['roll_pivot']['pivot'], [11., 0., -2.])

    def test_actual_native_staging_compiles_pitch_and_renderer(self):
        scene, hull, vehicle = fixture()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = stage_runtime(scene, vehicle, root/'res', root/'generated', host='Ch38_WZ113G_FT')
            self.assertEqual(len(result['private_paths']), 4)
            self.assertIn('scripts/client/gui/mods/mod_zzzzzz_j5_aim_assist.pyc', result['private_paths'])
            for relative in result['private_paths']:
                self.assertEqual((root/'res'/relative).read_bytes()[:4], b'\x03\xf3\x0d\x0a')
            tree = ast.parse((root/'generated/mod_zzzzzz_j5_pitch.py').read_text(encoding='utf-8'))
            constants = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
                         if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                         and n.targets[0].id in ('ORIENTATION_PIVOT', 'HULL_ATTACHMENT', 'ROLL_RATE')
                         and isinstance(n.value, (ast.Constant, ast.Tuple))}
            self.assertEqual(constants['ORIENTATION_PIVOT'], tuple(result['pivot_native']))
            self.assertAlmostEqual(constants['ROLL_RATE'], math.radians(75.))
            self.assertEqual(constants['HULL_ATTACHMENT'], (0., 1.8, -.5))

    def test_defaults_and_other_vehicles_do_not_generate_runtime(self):
        scene, hull, vehicle = fixture()
        with patch('tank_workshop.j5_pitch_build.compile_runtime') as compile_runtime:
            for kwargs in ({'name': 'Ch_Z10ME'}, {'name': 'Ch_Other'}, {'nation': 'usa'}):
                self.assertIsNone(stage_runtime(scene, vehicle, 'unused', 'unused', **kwargs))
            del scene.settings['fixed_wing']['roll_pivot']
            self.assertIsNone(stage_runtime(scene, vehicle, 'unused', 'unused'))
            compile_runtime.assert_not_called()

    def test_gui_export_provider_stages_before_single_pack(self):
        # Real native-provider source, not a replacement exporter stub.
        import inspect
        from tank_workshop.native_assembly import export_native_vehicle, diagnose_native_export
        source = inspect.getsource(export_native_vehicle)
        self.assertLess(source.index('roll_runtime = stage_runtime('), source.index('package = pack_wotmod('))
        self.assertEqual(source.count('package = pack_wotmod('), 1)
        self.assertIn("report['roll_runtime']", source)
        self.assertIn("report.get('roll_runtime')", inspect.getsource(diagnose_native_export))
        from tank_workshop.assembly_export import export_bound_vehicle
        from tank_workshop.j5_ground_build import build
        from tank_workshop.tap import export_tap
        bound = inspect.getsource(export_bound_vehicle)
        self.assertLess(bound.index('roll_runtime=stage_runtime('), bound.index('package=pack_wotmod('))
        self.assertEqual(bound.count('package=pack_wotmod('), 1)
        self.assertIn("result['roll_runtime']=vehicle['roll_runtime']", inspect.getsource(export_tap))
        ground = inspect.getsource(build)
        self.assertLess(ground.index('chassis_xml('), ground.index('roll_runtime=stage_runtime('))


if __name__ == '__main__':
    unittest.main()
