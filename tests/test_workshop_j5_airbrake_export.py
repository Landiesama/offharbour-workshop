"""Native airbrake export and actual-braking runtime contracts; no game required."""
import copy
import importlib.util
import json
import math
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import zipfile
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop import airbrake_preview
from tank_workshop.assembly_export import bind_scene, component_plan, export_bound_vehicle
from tank_workshop.core import Scene, Mesh, Material, compose
from tank_workshop.j5_airbrake_build import (BASE, MODULE, JOINT_PREFIX, animation_config,
    bind_airbrake, build_profile, build_overlay, stage_runtime, _identity_node, _matrix_rows)
from tank_workshop.native import read_sections, decode_static
from tank_workshop.tap import PY27, PY2_MAGIC
from tank_workshop.vehicles import serialize_xml

ROOT = Path(__file__).resolve().parents[1]


def translation(position):
    result = np.eye(4)
    result[:3, 3] = position
    return result


def values(element):
    return (element.tag, (element.text or '').strip(), tuple(sorted(element.attrib.items())),
            tuple(values(child) for child in element))


def fixture():
    """Ten panels under six non-axis-aligned nested hinges, plus static/gear groups."""
    scene = Scene()
    scene.materials['panel'] = Material('panel')
    mesh = Mesh('triangle', 'triangle', np.array([[0., 0., 0.], [.4, 0., 0.], [0., .3, .1]], np.float32),
                np.array([[0., 0., 1.]] * 3, np.float32), np.array([[0., 0.], [1., 0.], [0., 1.]], np.float32),
                np.array([[0, 1, 2]], np.uint32), 'panel')
    scene.meshes[mesh.id] = mesh
    def part(name, parent):
        node = scene.add_empty(name, parent)
        node.role, node.mesh_id = 'mesh', mesh.id
        return node
    chassis = scene.add_empty('chassis'); chassis.role = 'chassis'
    part('chassis_mesh', chassis.uuid)
    hull = scene.add_empty('hull'); hull.role, hull.position = 'hull', [2., 1.25, -3.]
    part('hull_static', hull.uuid)
    part('gear_mesh', hull.uuid).position = [1., -.5, 0.]
    turret = scene.add_empty('turret'); turret.role, turret.position = 'turret', [2., 2., -3.]
    part('turret_mesh', turret.uuid)
    gun = scene.add_empty('gun', turret.uuid); gun.role = 'gun'
    part('gun_mesh', gun.uuid)
    muzzle = scene.add_empty('muzzle', gun.uuid); muzzle.role, muzzle.position = 'muzzle', [0., 0., 1.]
    tracks, members, names = [], [], {}
    for side, sign in (('left', -1.), ('right', 1.)):
        parent, hinges = hull.uuid, []
        for i in range(3):
            hinge = scene.add_empty(side + '_hinge%d' % i, parent)
            hinge.position = [sign * (1.5 if i == 0 else .1), .2 + i * .1, .3]
            hinge.rotation = [3. + i, sign * 11., sign * 7.]
            opened = copy.deepcopy(hinge)
            opened.rotation[i % 2] += sign * (35. + 10. * i)
            tracks.append(dict(node_id=hinge.uuid, parent_id=parent,
                               closed_local=compose(hinge).tolist(), open_local=compose(opened).tolist()))
            hinges.append(hinge.uuid)
            parent = hinge.uuid
        names[side] = []
        for i in range(5):
            panel = part(side + '_panel%d' % i, hinges[min(2, i // 2)])
            panel.position = [sign * .2 * i, .13 * i, -.2 * i]
            panel.rotation = [5. * i, -3. * i, 2. * i]
            members.append(panel.uuid); names[side].append(panel.name)
    scene.settings['fixed_wing'] = dict(airbrake_animation=dict(
        version=2, state='_j5AirBrake', normal_fraction=0, brake_fraction=1,
        open_seconds=.7, close_seconds=.7, member_ids=members, tracks=tracks,
        groups=[dict(left_nodes=names['left'], right_nodes=names['right'])]))
    manifest = {'objects': [dict(node=uid, material_xml=(
        '<material><identifier>original</identifier><fx>panel.fx</fx><property>diffuseMap'
        '<Texture>panel.dds</Texture></property></material>'))
        for uid, node in scene.nodes.items() if node.mesh_id]}
    return scene, component_plan(scene), manifest


def unbound(scene, plan, manifest, resources):
    config = scene.settings['fixed_wing'].pop('airbrake_animation')
    try:
        return bind_scene(scene, plan, resources, 'vehicles/chinese/Ch_J5Ground', manifest)[0]
    finally:
        scene.settings['fixed_wing']['airbrake_animation'] = config


def move_gear_group(visual):
    root = visual.find('node')
    root.append(_identity_node('HP_j5gear_h0'))
    geometry = visual.find('renderSet/geometry')
    gear = next(g for g in geometry.findall('primitiveGroup') if int(g.text) == 1)
    geometry.remove(gear)
    render = ET.SubElement(visual, 'renderSet')
    ET.SubElement(render, 'node').text = 'HP_j5gear_h0'
    ET.SubElement(render, 'treatAsWorldSpaceObject').text = 'false'
    target = ET.SubElement(render, 'geometry')
    ET.SubElement(target, 'vertices').text = 'vertices'
    ET.SubElement(target, 'primitive').text = 'indices'
    target.append(gear)
    return render


class FakeMatrix:
    def __init__(self):
        self.rows = np.eye(4)
    def setIdentity(self):
        self.rows = np.eye(4)
    def setElement(self, row, column, value):
        self.rows[row, column] = value


class FakeNode:
    def __init__(self):
        self.original = self._matrix = FakeMatrix()
        self.fail_next = False
    @property
    def localMatrix(self):
        return self._matrix
    @localMatrix.setter
    def localMatrix(self, matrix):
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError('injected native assignment failure')
        self._matrix = matrix


class FakeModel:
    def __init__(self, names):
        self.nodes = {name: FakeNode() for name in names}
    def node(self, name):
        return self.nodes.get(name)


def runtime_module():
    spec = importlib.util.spec_from_file_location('_airbrake_runtime_test', ROOT/'tank_workshop/j5_airbrake_runtime.py')
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'BigWorld': types.SimpleNamespace(), 'Math': types.SimpleNamespace(Matrix=FakeMatrix)}):
        spec.loader.exec_module(module)
    return module


def simple_profile(count=1):
    return dict(state='_j5AirBrake', open_seconds=.7, close_seconds=.7,
                tracks=[dict(node=JOINT_PREFIX + str(i), samples=[_matrix_rows(np.eye(4)),
                    _matrix_rows(translation([1. + i, 2., 3.]))]) for i in range(count)])


class AirbrakeExportTests(unittest.TestCase):
    def test_native_hull_groups_samples_and_streams_match_editor_evaluator(self):
        scene, plan, manifest = fixture()
        settings = copy.deepcopy(scene.settings)
        transforms = {uid: scene.world_matrix(uid).copy() for uid in scene.nodes}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            baseline = unbound(scene, plan, manifest, root/'baseline')
            profiles = {}
            models, _ = bind_scene(scene, plan, root/'animated', 'vehicles/chinese/Ch_J5Ground',
                                   manifest, animation_profiles=profiles)
            profile = profiles['airbrake']
            self.assertEqual((profile['version'], profile['state'], profile['sample_count']), (2, '_j5AirBrake', 337))
            self.assertEqual(len(profile['tracks']), 10)
            self.assertLess(profile['max_midpoint_matrix_error'], 2.e-4)
            self.assertLess(profile['max_midpoint_rigidity_error'], 1.e-12)
            for role in models:
                a = (root/'baseline'/baseline[role]).with_suffix('.primitives_processed')
                b = (root/'animated'/models[role]).with_suffix('.primitives_processed')
                self.assertEqual(a.read_bytes(), b.read_bytes(), role)
            source = ET.parse((root/'baseline'/baseline['hull']).with_suffix('.visual_processed')).getroot()
            visual = ET.parse((root/'animated'/models['hull']).with_suffix('.visual_processed')).getroot()
            all_groups = visual.findall('renderSet/geometry/primitiveGroup')
            self.assertEqual(sorted(int(g.text) for g in all_groups), list(range(12)))
            self.assertEqual([int(g.text) for g in visual.find('renderSet/geometry').findall('primitiveGroup')], [0, 1])
            source_groups = {int(g.text): values(g) for g in source.findall('renderSet/geometry/primitiveGroup')}
            self.assertEqual({int(g.text): values(g) for g in all_groups}, source_groups)
            sections = read_sections((root/'animated'/models['hull']).with_suffix('.primitives_processed').read_bytes())
            positions, _, _, _, groups = decode_static(sections['vertices'], sections['indices'])
            origin = plan['origins'][plan['roots']['hull']]
            closed = airbrake_preview.preview_worlds(scene, 0.)
            runtime = runtime_module()
            for track in profile['tracks']:
                uid, index, name = track['node_id'], track['group'], track['node']
                self.assertEqual(plan['objects']['hull'][index], uid)
                render = next(r for r in visual.findall('renderSet') if r.findtext('node') == name)
                self.assertEqual([int(g.text) for g in render.findall('geometry/primitiveGroup')], [index])
                joint = next(n for n in visual.find('node').findall('node') if n.findtext('identifier') == name)
                np.testing.assert_array_equal([[float(v) for v in joint.findtext('transform/row%d' % i).split()]
                                               for i in range(4)], np.eye(4).T[:, :3])
                np.testing.assert_array_equal(track['samples'][0], _matrix_rows(np.eye(4)))
                last = profile['sample_count'] - 1
                for frame in (0, last // 6, last // 2, 4 * last // 5, last):
                    fraction = frame / float(last)
                    worlds = airbrake_preview.preview_worlds(scene, fraction)
                    delta = runtime.matrix(track['samples'][frame]).rows.T
                    oracle = translation(-origin) @ worlds[uid] @ np.linalg.inv(closed[uid]) @ translation(origin)
                    np.testing.assert_allclose(delta, oracle, atol=1.e-12)
                    first, count = groups[index][2:]
                    actual = positions[first:first+count] @ delta[:3, :3].T + delta[:3, 3]
                    mesh = scene.meshes[scene.nodes[uid].mesh_id]
                    expected = mesh.positions @ worlds[uid][:3, :3].T + worlds[uid][:3, 3] - origin
                    np.testing.assert_allclose(actual, expected, atol=5.e-7)
                for fraction in (.17, .53, .79):
                    exact = translation(-origin) @ airbrake_preview.preview_worlds(scene, fraction)[uid] @ np.linalg.inv(closed[uid]) @ translation(origin)
                    sampled = runtime.matrix(runtime.sample(track['samples'], fraction)).rows.T
                    np.testing.assert_allclose(sampled, exact, atol=2.e-4)
            self.assertEqual(scene.settings, settings)
            for uid, world in transforms.items():
                np.testing.assert_array_equal(scene.world_matrix(uid), world)

    def test_overlay_preserves_existing_gear_materials_and_never_duplicates_groups(self):
        scene, plan, manifest = fixture()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            models = unbound(scene, plan, manifest, root/'baseline')
            visual_path = (root/'baseline'/models['hull']).with_suffix('.visual_processed')
            primitive_path = visual_path.with_suffix('.primitives_processed')
            visual = ET.parse(visual_path).getroot()
            original_gear = values(move_gear_group(visual))
            original_groups = {int(g.text): values(g) for g in visual.findall('renderSet/geometry/primitiveGroup')}
            package = root/'input.wotmod'
            with zipfile.ZipFile(package, 'w') as archive:
                archive.writestr('res/'+BASE+'Hull.visual_processed', serialize_xml(visual))
                archive.writestr('res/'+BASE+'Hull.primitives_processed', primitive_path.read_bytes())
                archive.writestr('res/scripts/client/gui/mods/mod_zzzzzzz_j5_gear.pyc', b'existing gear')
            package_before = package.read_bytes()
            report = build_overlay(scene, package, root/'overlay')
            result = ET.parse(root/'overlay/res'/BASE/'Hull.visual_processed').getroot()
            self.assertEqual(values(next(r for r in result.findall('renderSet') if r.findtext('node') == 'HP_j5gear_h0')), original_gear)
            self.assertEqual({int(g.text): values(g) for g in result.findall('renderSet/geometry/primitiveGroup')}, original_groups)
            self.assertEqual(len(result.findall('renderSet/geometry/primitiveGroup')), 12)
            self.assertEqual(len(report['hull_animated_groups']), 10)
            paths = {p.relative_to(root/'overlay/res').as_posix() for p in (root/'overlay/res').rglob('*') if p.is_file()}
            self.assertEqual(paths, {BASE+'Hull.visual_processed', 'scripts/client/gui/mods/'+MODULE+'.pyc'})
            self.assertEqual(package.read_bytes(), package_before)
            self.assertEqual((root/'overlay/res/scripts/client/gui/mods'/(MODULE+'.pyc')).read_bytes()[:4], PY2_MAGIC)

    def test_sequenced_export_uses_the_editor_fraction_clock(self):
        scene, plan, _ = fixture()
        data = scene.settings['fixed_wing']['airbrake_animation']
        hull = plan['roots']['hull']
        hull_world = scene.world_matrix(hull)
        for first in (0, 3):
            outer, inner, nested = data['tracks'][first:first+3]
            outer['group_id'], inner['group_id'], nested['group_id'] = 'outer', 'inner', 'inner'
            uid = inner['node_id']
            parent_world = scene.world_matrix(scene.nodes[uid].parent)
            open_world = parent_world @ np.asarray(inner['open_local'])
            scene.reparent(uid, hull, True)
            inner['parent_id'] = hull
            inner['closed_local'] = compose(scene.nodes[uid]).tolist()
            inner['open_local'] = (np.linalg.inv(hull_world) @ open_world).tolist()
        data['sequence'] = dict(outer_end_fraction=.45, inner_start_fraction=.45, easing='smoothstep')
        profile = build_profile(scene, mesh_ids=plan['objects']['hull'], sample_hz=120.)
        tracks = {t['node_id']: t for t in profile['tracks']}
        outer, inner = data['member_ids'][0], data['member_ids'][2]
        runtime = runtime_module()
        np.testing.assert_allclose(runtime.sample(tracks[inner]['samples'], .2), _matrix_rows(np.eye(4)), atol=1.e-12)
        self.assertGreater(np.max(np.abs(np.asarray(runtime.sample(tracks[outer]['samples'], .2)) - _matrix_rows(np.eye(4)))), .1)
        np.testing.assert_allclose(runtime.sample(tracks[outer]['samples'], .7), tracks[outer]['samples'][-1], atol=1.e-12)
        np.testing.assert_allclose(runtime.sample(tracks[inner]['samples'], .4), _matrix_rows(np.eye(4)), atol=1.e-12)
        origin = plan['origins'][hull]
        closed = airbrake_preview.preview_worlds(scene, 0.)
        for frame in (17, 42, 73):
            worlds = airbrake_preview.preview_worlds(scene, frame / 84.)
            for uid, track in tracks.items():
                exact = translation(-origin) @ worlds[uid] @ np.linalg.inv(closed[uid]) @ translation(origin)
                np.testing.assert_allclose(runtime.matrix(track['samples'][frame]).rows.T, exact, atol=1.e-12)

    def test_detached_authoring_pivots_use_explicit_opt_in_hull_ownership(self):
        scene, _, manifest = fixture()
        config = scene.settings['fixed_wing']['airbrake_animation']
        track = config['tracks'][0]
        uid = track['node_id']
        parent_world = scene.world_matrix(scene.nodes[uid].parent)
        scene.reparent(uid, None, True)
        track['parent_id'] = None
        track['closed_local'] = (parent_world @ np.asarray(track['closed_local'])).tolist()
        track['open_local'] = (parent_world @ np.asarray(track['open_local'])).tolist()
        pivot = scene.add_empty('detached_control_pivot')
        surface = scene.add_empty('detached_control_mesh', pivot.uuid)
        surface.role, surface.mesh_id = 'mesh', 'triangle'
        manifest['objects'].append(dict(node=surface.uuid, material_xml='<material><identifier>control</identifier></material>'))
        with self.assertRaisesRegex(ValueError, 'detached_control_mesh'):
            component_plan(scene)
        scene.settings['fixed_wing']['control_surfaces'] = dict(version=1, bindings=[dict(node_id=surface.uuid)])
        before = copy.deepcopy(scene.settings)
        worlds = {u: scene.world_matrix(u).copy() for u in scene.nodes}
        parents = {u: n.parent for u, n in scene.nodes.items()}
        plan = component_plan(scene)
        self.assertIn(surface.uuid, plan['objects']['hull'])
        self.assertTrue(set(config['member_ids']).issubset(plan['objects']['hull']))
        with tempfile.TemporaryDirectory() as directory:
            profiles = {}
            bind_scene(scene, plan, directory, 'vehicles/chinese/Ch_J5Ground', manifest, animation_profiles=profiles)
            self.assertEqual(len(profiles['airbrake']['tracks']), 10)
        self.assertEqual(scene.settings, before)
        self.assertEqual({u: n.parent for u, n in scene.nodes.items()}, parents)
        for u, world in worlds.items():
            np.testing.assert_array_equal(scene.world_matrix(u), world)
        del scene.settings['fixed_wing']['airbrake_animation']
        with self.assertRaises(ValueError):
            component_plan(scene)

    def test_legacy_scene_is_an_exact_no_op_and_does_not_compile(self):
        scene, plan, manifest = fixture()
        del scene.settings['fixed_wing']['airbrake_animation']
        visual = ET.fromstring('<root><node><identifier>Scene Root</identifier></node><renderSet/></root>')
        before = ET.tostring(visual)
        with patch('tank_workshop.j5_airbrake_build.compile_runtime') as compile_runtime:
            self.assertIsNone(bind_airbrake(scene, plan, visual, plan['objects']['hull']))
            self.assertIsNone(stage_runtime(scene, 'unused', 'unused'))
            compile_runtime.assert_not_called()
        self.assertEqual(ET.tostring(visual), before)

    def test_invalid_trigger_nonrigid_or_unsaved_closed_pose_rejected(self):
        scene, plan, _ = fixture()
        saved = copy.deepcopy(scene.settings['fixed_wing']['airbrake_animation'])
        for key, value in (('version', 1), ('state', 'KEY_LCONTROL'), ('normal_fraction', 1),
                           ('brake_fraction', 0), ('open_seconds', 0.), ('close_seconds', float('nan'))):
            with self.subTest(key=key):
                scene.settings['fixed_wing']['airbrake_animation'] = dict(saved, **{key: value})
                with self.assertRaises(ValueError):
                    animation_config(scene)
        scene.settings['fixed_wing']['airbrake_animation'] = saved
        scene.nodes[saved['tracks'][0]['node_id']].rotation[0] += 5.
        with self.assertRaisesRegex(ValueError, 'closed fraction-zero'):
            build_profile(scene)
        scene, plan, _ = fixture()
        original = airbrake_preview.preview_worlds
        def scaled(scene, fraction):
            worlds = original(scene, fraction)
            if fraction:
                worlds[scene.settings['fixed_wing']['airbrake_animation']['member_ids'][0]][:3, 0] *= 1.1
            return worlds
        with patch.object(airbrake_preview, 'preview_worlds', scaled):
            with self.assertRaisesRegex(ValueError, 'must be rigid'):
                build_profile(scene)

    @unittest.skipUnless(PY27.is_file(), 'Bundled Python 2.7 missing')
    def test_bound_export_packages_native_groups_and_actual_runtime_before_pack(self):
        from tests.test_workshop_vehicles import VehicleTests
        scene, _, _ = fixture()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources, _ = VehicleTests().fixture(root)
            report = export_bound_vehicle(scene, sources, 'uk', 'Host', 'AirFixture', root/'out')
            self.assertTrue(report['runtime_mechanisms_exported'])
            runtime = report['airbrake_runtime']
            self.assertEqual(runtime['state'], '_j5AirBrake')
            self.assertEqual(len(runtime['animated_groups']), 10)
            with zipfile.ZipFile(report['package']['path']) as archive:
                pyc = archive.read('res/'+runtime['private_paths'][0])
                self.assertEqual(pyc[:4], PY2_MAGIC)
                visual = ET.fromstring(archive.read('res/'+report['models']['hull'].replace('.model', '.visual_processed')))
                self.assertEqual(len([r for r in visual.findall('renderSet') if r.findtext('node', '').startswith(JOINT_PREFIX)]), 10)
            profile = json.loads((root/'out/generated_airbrake/airbrake_profile.json').read_text())
            self.assertEqual([(t['node'], t['group'], t['node_id']) for t in profile['tracks']],
                             [(t['node'], t['group'], t['node_id']) for t in runtime['animated_groups']])
            generated = (root/'out/generated_airbrake'/(MODULE+'.py')).read_text()
            self.assertIn("getattr(state, '_j5AirBrake', False)", generated)
            self.assertNotIn('isKeyDown', generated)
            self.assertNotIn('KEY_LCONTROL', generated)

    @unittest.skipUnless(PY27.is_file(), 'Bundled Python 2.7 missing')
    def test_airbrake_only_j5_export_stages_pitch_dependencies_with_python27(self):
        from tank_workshop.j5_pitch_build import stage_runtime as stage_pitch
        scene, _, _ = fixture()
        vehicle = ET.fromstring('<root><chassis><stock><hullPosition>2 1.25 -3</hullPosition></stock></chassis></root>')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = stage_pitch(scene, vehicle, root/'res', root/'generated')
            self.assertEqual(len(report['private_paths']), 4)
            for path in report['private_paths']:
                self.assertEqual((root/'res'/path).read_bytes()[:4], PY2_MAGIC)


class AirbrakeRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.runtime = runtime_module()
        self.runtime.PROFILE = simple_profile()
        self.state = types.SimpleNamespace(_j5AirBrake=False, _j5CtrlHeld=True)
        self.model = FakeModel([JOINT_PREFIX+'0'])
        self.vehicle = types.SimpleNamespace(appearance=types.SimpleNamespace(compoundModel=self.model))
        self.addCleanup(self.runtime.fini)

    def test_between_sample_rotation_is_rigid_without_panel_shrink(self):
        opened = np.eye(4)
        angle = math.radians(100.)
        opened[:2, :2] = [[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]]
        opened[:3, 3] = [2., -4., 6.]
        track = [_matrix_rows(np.eye(4)), _matrix_rows(opened)]
        for fraction in (.125, .5, .875):
            actual = self.runtime.matrix(self.runtime.sample(track, fraction)).rows.T
            rotation = actual[:3, :3]
            np.testing.assert_allclose(rotation.T @ rotation, np.eye(3), atol=1.e-12)
            self.assertAlmostEqual(np.linalg.det(rotation), 1., places=12)
            self.assertAlmostEqual(np.linalg.norm(rotation @ [1., 0., 0.]), 1., places=12)
            np.testing.assert_allclose(actual[:3, 3], opened[:3, 3] * fraction, atol=1.e-12)
        midpoint = self.runtime.matrix(self.runtime.sample(track, .5)).rows.T
        self.assertAlmostEqual(midpoint[0, 0], math.cos(angle * .5), places=12)

    def test_default_closed_actual_trigger_reversal_and_native_rows(self):
        r = self.runtime
        self.assertTrue(r.update(self.state, self.vehicle, 20.))
        self.assertEqual(getattr(self.state, r._SLOT)['fraction'], 0.)
        np.testing.assert_array_equal(self.model.nodes[JOINT_PREFIX+'0'].localMatrix.rows, np.eye(4))
        self.state._j5AirBrake = True
        r.update(self.state, self.vehicle, .35)
        self.assertAlmostEqual(getattr(self.state, r._SLOT)['fraction'], .5)
        np.testing.assert_allclose(self.model.nodes[JOINT_PREFIX+'0'].localMatrix.rows[3, :3], [.5, 1., 1.5])
        self.state._j5AirBrake = False
        r.update(self.state, self.vehicle, .175)
        self.assertAlmostEqual(getattr(self.state, r._SLOT)['fraction'], .25)
        r.update(self.state, self.vehicle, .7)
        self.assertEqual(getattr(self.state, r._SLOT)['fraction'], 0.)
        self.assertEqual(r.advance(.5, True, -1.), .5)
        self.assertEqual(r.advance(.5, True, float('nan')), .5)

    def test_model_replacement_missing_nodes_retry_and_fini_restore_exact_originals(self):
        r = self.runtime
        self.state._j5AirBrake = True
        r.update(self.state, self.vehicle, .7)
        old = self.model.nodes[JOINT_PREFIX+'0']
        replacement = FakeModel([])
        self.vehicle.appearance.compoundModel = replacement
        self.assertFalse(r.update(self.state, self.vehicle, 0.))
        self.assertIs(old.localMatrix, old.original)
        replacement.nodes[JOINT_PREFIX+'0'] = FakeNode()
        self.assertTrue(r.update(self.state, self.vehicle, 0.))
        joint = replacement.nodes[JOINT_PREFIX+'0']
        self.assertIsNot(joint.localMatrix, joint.original)
        self.vehicle.appearance.compoundModel = None
        self.assertFalse(r.update(self.state, self.vehicle, 0.))
        self.assertIs(joint.localMatrix, joint.original)
        self.vehicle.appearance.compoundModel = replacement
        self.assertTrue(r.update(self.state, self.vehicle, 0.))
        r.fini(); r.fini()
        self.assertIs(joint.localMatrix, joint.original)
        self.assertFalse(hasattr(self.state, r._SLOT))
        self.assertFalse(r._active)

    def test_partial_assignment_failure_rolls_back_all_nodes_and_retries(self):
        r = self.runtime
        r.PROFILE = simple_profile(2)
        self.model.nodes[JOINT_PREFIX+'1'] = FakeNode()
        self.model.nodes[JOINT_PREFIX+'1'].fail_next = True
        self.state._j5AirBrake = True
        self.assertFalse(r.update(self.state, self.vehicle, .7))
        for node in self.model.nodes.values():
            self.assertIs(node.localMatrix, node.original)
        self.assertTrue(r.update(self.state, self.vehicle, 0.))

    def test_actual_pitch_control_transition_holds_closed_until_zero_release_repress(self):
        from tests.test_workshop_j5_pitch import PitchTests
        harness = PitchTests(methodName='runTest'); harness.setUp()
        self.addCleanup(harness.doCleanups)
        sys.modules['Math'].Matrix = FakeMatrix
        sys.modules['gui.mods.mod_zzzzzz_j5_pitch'] = harness.mod
        self.addCleanup(sys.modules.pop, 'gui.mods.mod_zzzzzz_j5_pitch', None)
        sys.modules['gui.mods'].mod_zzzzzz_j5_pitch = harness.mod
        harness.mod.AIRBORNE_LIMITS_ENABLED = True
        harness.vehicle.appearance = self.vehicle.appearance
        harness.fly(altitude=100., speed=150.)
        self.runtime.BigWorld = harness.big
        self.runtime.init()
        wrapped = harness.drive._step
        self.runtime.init()
        self.assertIs(harness.drive._step, wrapped)
        harness.state._j5Throttle = .005
        harness.down.add(harness.keys.KEY_LCONTROL)
        for _ in range(4):
            harness.drive._step(harness.state, .1)
            self.assertFalse(harness.state._j5AirBrake)
            self.assertEqual(getattr(harness.state, self.runtime._SLOT)['fraction'], 0.)
        harness.down.clear()
        harness.drive._step(harness.state, .1)
        harness.down.add(harness.keys.KEY_LCONTROL)
        harness.drive._step(harness.state, .1)
        self.assertTrue(harness.state._j5AirBrake)
        self.assertAlmostEqual(getattr(harness.state, self.runtime._SLOT)['fraction'], 1./7.)
        harness.down.clear()
        harness.drive._step(harness.state, .1)
        self.assertFalse(harness.state._j5AirBrake)
        self.assertEqual(getattr(harness.state, self.runtime._SLOT)['fraction'], 0.)
        # Hook runs after pitch and restores joints on death and battle exit.
        for invalid in ('death', 'battle', 'countdown', 'other_vehicle', 'not_player', 'missing_entity'):
            with self.subTest(invalid=invalid):
                harness.drive._isAlive.return_value = True
                harness.battle.isInBattle.return_value = True
                harness.battle.arenaLive.return_value = True
                harness.state.isPlayer = True
                harness.state.descriptor.type.name = 'china:Ch_J5Ground'
                harness.big.entity.side_effect = lambda ident: harness.vehicle
                harness.state._j5AirBrake = True
                self.runtime.update(harness.state, harness.vehicle, .7)
                if invalid == 'death': harness.drive._isAlive.return_value = False
                if invalid == 'battle': harness.battle.isInBattle.return_value = False
                if invalid == 'countdown': harness.battle.arenaLive.return_value = False
                if invalid == 'other_vehicle': harness.state.descriptor.type.name = 'china:Other'
                if invalid == 'not_player': harness.state.isPlayer = False
                if invalid == 'missing_entity': harness.big.entity.side_effect = lambda ident: None
                harness.drive._step(harness.state, .1)
                self.assertFalse(hasattr(harness.state, self.runtime._SLOT))
                joint = self.model.nodes[JOINT_PREFIX+'0']
                self.assertIs(joint.localMatrix, joint.original)


if __name__ == '__main__':
    unittest.main()
