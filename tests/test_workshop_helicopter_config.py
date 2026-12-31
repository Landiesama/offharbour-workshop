import ast
import copy
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from tank_workshop.core import Scene
from tank_workshop.helicopter_config import (
    default_config, validate_config, apply_config, rotor_bindings,
    render_runtime_source, FLIGHT_DEFAULTS,
)
from tank_workshop.z10me_build import compile_helicopter_runtime
from tank_workshop.tap import PY27


class HelicopterConfigTests(unittest.TestCase):
    def scene(self):
        scene = Scene()
        for name, axes in (('main', ['Y']), ('tail', ['Z'])):
            pivot = scene.add_empty(name)
            pivot.position = [1., 2., 3.]
            pivot.rotation = [10., 20., 30.]
            pivot.settings['rotation_pivot'] = {'purpose': 'custom', 'axes': axes, 'author': name}
            mesh = scene.add_empty(name + '_mesh', pivot.uuid)
            mesh.mesh_id = 'fixture_mesh'
            mesh.position = [2., 0., -1.]
        return scene

    def test_defaults_infer_explicit_pivots_without_mutation(self):
        scene = self.scene()
        before = copy.deepcopy(scene.nodes)
        config = default_config(scene)
        self.assertEqual(config['tail_rotor']['axis'], 'Z')
        self.assertEqual(config['flight'], FLIGHT_DEFAULTS)
        self.assertEqual(scene.nodes, before)
        self.assertNotIn('helicopter', scene.settings)
        self.assertEqual(len(rotor_bindings(scene, config)), 2)
        config['flight']['forward_kmh'] = 1
        self.assertEqual(default_config(scene)['flight']['forward_kmh'], 200)

    def test_ambiguous_legacy_pivots_are_not_guessed(self):
        scene = self.scene()
        node = scene.add_empty('other')
        node.settings['rotation_pivot'] = {'purpose': 'custom', 'axes': ['Y']}
        self.assertIsNone(default_config(scene)['main_rotor']['node_id'])

    def test_binding_preserves_every_world_matrix_and_node_identity(self):
        scene = self.scene()
        config = default_config(scene)
        new = scene.add_empty('new_pivot')
        new.position = [-5., 7., 8.]
        new.rotation = [5., -20., 10.]
        member = config['main_rotor']['member_ids'][0]
        config['main_rotor']['node_id'] = new.uuid
        before = {uid: scene.world_matrix(uid).copy() for uid in scene.nodes}
        apply_config(scene, config)
        self.assertIs(scene.nodes[new.uuid], new)
        self.assertEqual(scene.nodes[member].parent, new.uuid)
        self.assertEqual(new.settings['rotation_pivot']['axes'], ['Y'])
        for uid, matrix in before.items():
            np.testing.assert_allclose(scene.world_matrix(uid), matrix, atol=1e-6)
        config['flight']['forward_kmh'] = 12
        self.assertEqual(scene.settings['helicopter']['flight']['forward_kmh'], 200)

    def test_repeated_binding_preserves_subgroups_and_rejects_implicit_nested_rotors(self):
        scene = self.scene()
        config = default_config(scene)
        main = config['main_rotor']['node_id']
        mesh = config['main_rotor']['member_ids'][0]
        subgroup = scene.add_empty('blade_subgroup', main)
        scene.reparent(mesh, subgroup.uuid, keep_world=True)
        apply_config(scene, config)
        apply_config(scene, scene.settings['helicopter'])
        self.assertEqual(scene.nodes[mesh].parent, subgroup.uuid)
        self.assertEqual(subgroup.parent, main)
        tail = config['tail_rotor']['node_id']
        scene.reparent(tail, subgroup.uuid, keep_world=True)
        config['main_rotor']['member_ids'] = []
        config['tail_rotor']['member_ids'] = []
        before = copy.deepcopy(scene.nodes)
        with self.assertRaisesRegex(ValueError, 'nested'):
            apply_config(scene, config)
        with self.assertRaisesRegex(ValueError, 'nested'):
            rotor_bindings(scene, config)
        self.assertEqual(scene.nodes, before)

    def test_failed_binding_is_atomic(self):
        scene = self.scene()
        config = default_config(scene)
        extra = scene.add_empty('tail_new')
        extra.scale = [1., 3., 2.]
        extra.rotation = [5., 20., 10.]
        config['tail_rotor']['node_id'] = extra.uuid
        before = copy.deepcopy(scene.nodes)
        settings = copy.deepcopy(scene.settings)
        with self.assertRaises(ValueError):
            apply_config(scene, config)
        self.assertEqual(scene.nodes, before)
        self.assertEqual(scene.settings, settings)

    def test_cycles_nested_pivots_and_overlap_rejected(self):
        scene = self.scene()
        config = default_config(scene)
        config['main_rotor']['member_ids'] = [config['tail_rotor']['node_id']]
        before = copy.deepcopy(scene.nodes)
        with self.assertRaises(ValueError):
            apply_config(scene, config)
        self.assertEqual(scene.nodes, before)
        config = default_config(scene)
        config['tail_rotor']['member_ids'] = config['main_rotor']['member_ids'][:]
        with self.assertRaisesRegex(ValueError, 'overlap'):
            validate_config(config, scene)

    def test_validation_rejects_nonfinite_ranges_wrong_types_and_references(self):
        scene = self.scene()
        config = default_config(scene)
        mutations = [
            ('version', 2), ('spinup_s', 0), ('start_delay_s', -1),
            ('flight.yaw_rate_deg_s', float('nan')),
            ('flight.roll_limit_deg', float('inf')),
            ('flight.pitch_transition_s', 0), ('flight.forward_kmh', -1),
            ('main_rotor.axis', 'Q'), ('tail_rotor.speed_rps', True),
            ('main_rotor.node_id', 'missing'), ('downwash.enabled', 1),
            ('downwash.particle_count', 1.5), ('downwash.radius_m', float('inf')),
        ]
        for path, value in mutations:
            with self.subTest(path=path):
                candidate = copy.deepcopy(config)
                keys = path.split('.')
                target = candidate if len(keys) == 1 else candidate[keys[0]]
                target[keys[-1]] = value
                with self.assertRaises(ValueError):
                    validate_config(candidate, scene)
        config['main_rotor']['speed_rps'] = -12.5
        self.assertEqual(validate_config(config)['main_rotor']['speed_rps'], -12.5)

    def test_draft_defaults_and_settings_roundtrip(self):
        scene = Scene()
        config = validate_config({'version': 1})
        apply_config(scene, config)
        with self.assertRaisesRegex(ValueError, 'bound pivot'):
            rotor_bindings(scene, config)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'new.wotproj'
            scene.save(path)
            loaded = Scene.load(path)
            self.assertEqual(default_config(loaded), config)

    def test_rendered_constants_override_before_definition_and_install(self):
        config = default_config(Scene())
        config['tail_rotor'].update(axis='Z', speed_rps=-12.)
        config['flight'].update(yaw_rate_deg_s=45., roll_limit_deg=7., forward_kmh=144.)
        source = 'from __future__ import print_function\nYAW_RATE = 0\nNODES = ()\ndef init():\n    return YAW_RATE\n'
        for module in ('rotors', 'flight'):
            rendered = render_runtime_source(source, config, module)
            namespace = {}
            exec(compile(rendered, '<profile>', 'exec'), namespace)
            ast.parse(rendered)
            self.assertTrue(rendered.startswith('from __future__'))
            if module == 'rotors':
                self.assertEqual(namespace['NODES'][1], ('HP_z10_tail_rotor', 2, -12.))
            else:
                self.assertAlmostEqual(namespace['YAW_RATE'], math.radians(45.))
                self.assertAlmostEqual(namespace['PITCH_RATE'], math.radians(15.))
                self.assertEqual(namespace['FORWARD_RATE'], 40.)

    def test_compile_writes_generated_sources_only_and_two_modules(self):
        config = default_config(Scene())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch('tank_workshop.z10me_build.subprocess.run') as run:
                result = compile_helicopter_runtime(root, root / 'res', config)
            self.assertEqual(set(result), {'flight', 'rotors'})
            self.assertEqual(run.call_count, 2)
            for call in run.call_args_list:
                self.assertEqual(call.kwargs, {'check': True})
                self.assertIn('helicopter_runtime', call.args[0][-3])
                self.assertEqual(call.args[0][0], str(PY27))

    def test_build_selects_configured_or_legacy_runtime_without_saving_input(self):
        from contextlib import nullcontext
        from unittest.mock import Mock
        from tank_workshop.z10me_build import build
        for configured in (False, True):
            with self.subTest(configured=configured), tempfile.TemporaryDirectory() as tmp:
                scene = self.scene()
                turret = scene.add_empty('turret')
                turret.role = 'turret'
                if configured:
                    apply_config(scene, default_config(scene))
                root = Path(tmp)
                project = root / 'original.wotproj'
                project.write_bytes(b'original project sentinel')
                source = Mock()
                source.batch.return_value = nullcontext()
                report = {}
                with patch('tank_workshop.z10me_build.Scene.load', return_value=scene), \
                     patch('tank_workshop.z10me_build.ClientSources', return_value=source), \
                     patch('tank_workshop.z10me_build.assembly.export_bound_vehicle', return_value=report), \
                     patch('tank_workshop.z10me_build.transfer_gun', return_value={}), \
                     patch('tank_workshop.z10me_build.subprocess.run') as run, \
                     patch('tank_workshop.z10me_build.pack_wotmod', return_value='package.wotmod'):
                    self.assertEqual(build(project, root, 'CLIENT'), 'package.wotmod')
                self.assertEqual(report['flight'], configured)
                self.assertEqual(run.call_count, 2 if configured else 1)
                self.assertEqual(project.read_bytes(), b'original project sentinel')
                if configured:
                    self.assertEqual(report['helicopter'], scene.settings['helicopter'])
                    self.assertTrue((root / 'helicopter_runtime' / 'mod_z10me_flight.py').is_file())
                else:
                    self.assertNotIn('helicopter', report)
                    self.assertFalse((root / 'helicopter_runtime').exists())
                    self.assertEqual(Path(run.call_args.args[0][-2]).name, 'z10me_rotors.py')

    @unittest.skipUnless(Path(PY27).is_file(), 'Python 2.7 runtime not installed')
    def test_actual_python27_compilation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = compile_helicopter_runtime(root, root / 'res', default_config(Scene()))
            for rel in result.values():
                self.assertTrue((root / 'res' / rel).is_file())


if __name__ == '__main__':
    unittest.main()
