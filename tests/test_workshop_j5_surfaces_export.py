"""Live flight-surface state and real post-airbrake Hull export contracts."""
import copy
import importlib.util
import math
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop import fixed_wing_surfaces
from tank_workshop.assembly_export import component_plan
from tank_workshop.core import Scene, Node, compose
from tank_workshop.j5_airbrake_build import _hull_uids, _matrix_rows, _translation
from tank_workshop.j5_surfaces_build import BASE, MODULE, JOINT_PREFIX, build_overlay, build_profile
from tank_workshop.tap import PY27, PY2_MAGIC
from tests.test_workshop_j5_airbrake_export import FakeMatrix, FakeModel, values

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT/'模组工程/固定翼/J-5_翼面绑定_天线Alpha修复_减速板左右镜像.wotproj'
VISUAL = ROOT/'artifacts/J5_airbrake_native_export_check_20261126_rigid480_lid15/res'/BASE/'Hull.visual_processed'


def runtime_module():
    spec = importlib.util.spec_from_file_location('_j5_surface_test', ROOT/'tank_workshop/j5_surfaces_runtime.py')
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {'BigWorld': types.SimpleNamespace(), 'Math': types.SimpleNamespace(Matrix=FakeMatrix)}):
        spec.loader.exec_module(module)
    return module


def simple_profile():
    return dict(tracks=[dict(node=JOINT_PREFIX+axis, channel=axis, samples=[
        _matrix_rows(_translation([-1., 0., 0.])), _matrix_rows(np.eye(4)),
        _matrix_rows(_translation([1., 0., 0.]))]) for axis in ('pitch', 'roll', 'yaw')])


@unittest.skipUnless(PROJECT.is_file() and VISUAL.is_file(), 'Approved local project fixture missing')
class SurfacesExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = Scene.load(PROJECT)
        cls.plan = component_plan(cls.scene)
        cls.uids = _hull_uids(cls.plan)
        cls.profile = build_profile(cls.scene, cls.plan['origins'][cls.plan['roots']['hull']], cls.uids)

    def test_approved_signs_and_rigid_signed_samples_match_evaluated_worlds(self):
        scene, profile = self.scene, self.profile
        self.assertEqual(profile['sample_count'], 481)
        self.assertLess(profile['max_midpoint_matrix_error'], 2.e-6)
        self.assertLess(profile['max_midpoint_rigidity_error'], 1.e-12)
        signs = {(b['kind'], b['side']): b['sign'] for b in profile['tracks']}
        self.assertEqual(signs, {('aileron','left'):1., ('aileron','right'):-1.,
                                ('elevator','left'):1., ('elevator','right'):1., ('rudder','center'):-1.})
        runtime = runtime_module()
        origin = profile['hull_origin']
        neutral = fixed_wing_surfaces.preview_worlds(scene)
        for track in profile['tracks']:
            uid, pivot = track['node_id'], track['pivot_id']
            self.assertEqual(self.uids[track['group']], uid)
            np.testing.assert_array_equal(track['samples'][240], _matrix_rows(np.eye(4)))
            for command in (-1., -.731, 0., .413, 1.):
                worlds = fixed_wing_surfaces.preview_worlds(scene, **{track['channel']:command})
                actual = runtime.matrix(runtime.sample(track['samples'], command)).rows.T
                exact = _translation(-np.asarray(origin)) @ worlds[uid] @ np.linalg.inv(neutral[uid]) @ _translation(origin)
                np.testing.assert_allclose(actual, exact, atol=2.e-6, rtol=0.)
                np.testing.assert_allclose(actual[:3,:3].T @ actual[:3,:3], np.eye(3), atol=1.e-12)
                # Independent authored-pivot check catches double or reversed signs.
                rotation = [0.,0.,0.]
                rotation['XYZ'.index(track['axis'])] = command*track['max_degrees']*track['sign']
                source = scene.world_matrix(pivot) @ compose(Node('probe', rotation=rotation)) @ compose(scene.nodes[uid])
                np.testing.assert_allclose(worlds[uid], source, atol=1.e-12)

    @unittest.skipUnless(PY27.is_file(), 'Bundled Python 2.7 missing')
    def test_overlay_has_five_unique_group_maps_preserves_19_nodes_57_meshes_and_py27(self):
        source = ET.parse(VISUAL).getroot()
        original = VISUAL.read_bytes()
        settings = copy.deepcopy(self.scene.settings)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)/'overlay'
            with patch('tank_workshop.j5_surfaces_build.build_profile', return_value=copy.deepcopy(self.profile)):
                report = build_overlay(self.scene, VISUAL, output)
            result = ET.parse(output/'res'/BASE/'Hull.visual_processed').getroot()
            self.assertEqual(report['hull_group_count'], 57)
            self.assertEqual(len(report['preserved_animation_nodes']), 19)
            old_nodes = {n.findtext('identifier'):values(n) for n in source.iter('node')
                         if n.find('identifier') is not None and n.findtext('identifier') != 'Scene Root'}
            new_nodes = {n.findtext('identifier'):values(n) for n in result.iter('node')
                         if n.find('identifier') is not None and n.findtext('identifier') != 'Scene Root'}
            for name, value in old_nodes.items():
                self.assertEqual(new_nodes[name], value, name)
            self.assertEqual(len(new_nodes)-len(old_nodes), 5)
            before = {int(g.text):values(g) for g in source.findall('renderSet/geometry/primitiveGroup')}
            groups = result.findall('renderSet/geometry/primitiveGroup')
            self.assertEqual(len(groups), 57)
            self.assertEqual(sorted(int(g.text) for g in groups), list(range(57)))
            self.assertEqual({int(g.text):values(g) for g in groups}, before)
            for track in self.profile['tracks']:
                render = [r for r in result.findall('renderSet') if r.findtext('node') == track['node']]
                self.assertEqual(len(render), 1)
                self.assertEqual([int(g.text) for g in render[0].findall('geometry/primitiveGroup')], [track['group']])
                joint = next(n for n in result.find('node').findall('node') if n.findtext('identifier') == track['node'])
                np.testing.assert_array_equal([[float(v) for v in joint.findtext('transform/row%d'%i).split()]
                                               for i in range(4)], np.eye(4).T[:,:3])
            for render in source.findall('renderSet'):
                if render.findtext('node','').startswith(('HP_j5gear_', 'HP_j5airbrake_')):
                    target = next(r for r in result.findall('renderSet') if r.findtext('node') == render.findtext('node'))
                    self.assertEqual(values(target), values(render))
            paths = {p.relative_to(output/'res').as_posix() for p in (output/'res').rglob('*') if p.is_file()}
            self.assertEqual(paths, {BASE+'Hull.visual_processed', 'scripts/client/gui/mods/'+MODULE+'.pyc'})
            self.assertEqual((output/'res/scripts/client/gui/mods'/(MODULE+'.pyc')).read_bytes()[:4], PY2_MAGIC)
            generated = (output/'generated'/(MODULE+'.py')).read_text()
            self.assertIn('native flight surfaces installed:', generated)
            self.assertNotIn('isKeyDown', generated)
            self.assertEqual(VISUAL.read_bytes(), original)
            self.assertEqual(self.scene.settings, settings)

    def test_raw_visual_bytes_work_and_duplicate_groups_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch('tank_workshop.j5_surfaces_build.build_profile', return_value=copy.deepcopy(self.profile)):
                report = build_overlay(self.scene, VISUAL.read_bytes(), Path(directory)/'ok', compile_runtime=False)
                self.assertEqual(len(report['hull_animated_groups']),5)
                root = ET.parse(VISUAL).getroot()
                geometry = root.find('renderSet/geometry')
                geometry.append(copy.deepcopy(geometry.find('primitiveGroup')))
                with self.assertRaisesRegex(ValueError, 'duplicate'):
                    build_overlay(self.scene, ET.tostring(root), Path(directory)/'bad', compile_runtime=False)


class SurfacesRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.r = runtime_module()
        self.r.PROFILE = simple_profile()
        self.model = FakeModel([track['node'] for track in self.r.PROFILE['tracks']])
        self.vehicle = types.SimpleNamespace(appearance=types.SimpleNamespace(compoundModel=self.model))
        self.flight = types.SimpleNamespace(pitch_input=.4, roll_input=-.7, yaw_input=.2)
        self.state = types.SimpleNamespace(_j5PitchFlight=self.flight)
        self.addCleanup(self.r.fini)

    def test_manual_channels_clamp_release_ground_yaw_and_no_attitude_confusion(self):
        r = self.r
        self.state._j5PitchDegrees = 90.
        self.state._j5RollDegrees = -180.
        self.assertEqual(r.channels(self.state), dict(pitch=.4,roll=-.7,yaw=.2))
        r.update(self.state,self.vehicle,.1)
        for axis,value in (('pitch',.4),('roll',-.7),('yaw',.2)):
            self.assertAlmostEqual(self.model.nodes[JOINT_PREFIX+axis].localMatrix.rows[3,0],value)
        self.flight.pitch_input = self.flight.roll_input = self.flight.yaw_input = 0.
        r.update(self.state,self.vehicle,.1)
        for node in self.model.nodes.values():
            np.testing.assert_array_equal(node.localMatrix.rows,np.eye(4))
        del self.state._j5PitchFlight
        self.state._j5GroundYawInput = -.3
        self.assertEqual(r.channels(self.state),dict(pitch=0.,roll=0.,yaw=-.3))
        self.state._j5GroundYawInput = float('nan')
        self.assertEqual(r.channels(self.state)['yaw'],0.)

    def test_automatic_rates_follow_live_caps_and_actual_body_quaternion_signs(self):
        f = self.flight
        f.pitch_rate, f.roll_rate = .4, 1.2
        f._sniper_active = True
        f.sniper_follow = types.SimpleNamespace(status='lock_pitch_yaw',pitch_rate=.2,roll_rate=0.,yaw_rate=-self.r._yaw_rate*.3)
        self.assertEqual(self.r.channels(self.state),dict(pitch=.5,roll=0.,yaw=-.3))
        # Pure body-roll motion, even though the stale/manual input says -.7.
        f.orientation = (math.cos(.024),0.,0.,-math.sin(.024))
        actual = self.r.channels(self.state,(1.,0.,0.,0.),.1)
        self.assertAlmostEqual(actual['roll'],.4)
        self.assertEqual(actual['pitch'],0.)
        self.assertEqual(actual['yaw'],0.)

    def test_replacement_partial_failure_and_fini_restore_exact_providers(self):
        r = self.r
        r.update(self.state,self.vehicle,.1)
        old = self.model
        replacement = FakeModel(list(old.nodes))
        self.vehicle.appearance.compoundModel = replacement
        replacement.nodes[JOINT_PREFIX+'roll'].fail_next = True
        self.assertFalse(r.update(self.state,self.vehicle,.1))
        for model in (old,replacement):
            for node in model.nodes.values():
                self.assertIs(node.localMatrix,node.original)
        self.assertTrue(r.update(self.state,self.vehicle,.1))
        r.fini(); r.fini()
        for node in replacement.nodes.values():
            self.assertIs(node.localMatrix,node.original)

    def test_real_pitch_easing_hook_order_release_and_battle_teardown(self):
        from tests.test_workshop_j5_pitch import PitchTests
        harness = PitchTests(methodName='runTest'); harness.setUp()
        self.addCleanup(harness.doCleanups)
        harness.mod.CONTROL_RISE_SECONDS = .18
        harness.mod.CONTROL_RELEASE_SECONDS = .12
        flight = harness.fly()
        harness.vehicle.appearance = self.vehicle.appearance
        for i,key in enumerate(('KEY_A','KEY_D','KEY_Q','KEY_E'),20):
            setattr(harness.keys,key,i)
        mods = sys.modules['gui.mods']
        mods.mod_zzzzzz_j5_pitch = harness.mod
        airbrake = types.ModuleType('gui.mods.mod_zzzzzzzz_j5_airbrake')
        airbrake.init = Mock()
        mods.mod_zzzzzzzz_j5_airbrake = airbrake
        harness.drive.stop = Mock()
        harness.drive.stopVehicle = Mock()
        harness.battle.leave = Mock()
        harness.battle._endBattle = Mock()
        with patch.dict(sys.modules,{'gui.mods.mod_zzzzzz_j5_pitch':harness.mod,
                                     'gui.mods.mod_zzzzzzzz_j5_airbrake':airbrake}):
            self.r.BigWorld = harness.big
            self.r.init()
            wrapped = harness.drive._step
            self.r.init()
            self.assertIs(harness.drive._step,wrapped)
            airbrake.init.assert_called_once()
            harness.down = {harness.keys.KEY_S,harness.keys.KEY_D,harness.keys.KEY_Q}
            harness.drive._step(harness.state,.1)
            observed = getattr(harness.state,self.r._SLOT)['channels']
            self.assertEqual(observed,dict(pitch=flight.pitch_input,roll=flight.roll_input,yaw=flight.yaw_input))
            self.assertGreater(observed['pitch'],0.)
            self.assertGreater(observed['roll'],0.)
            self.assertLess(observed['yaw'],0.)
            harness.down.clear()
            for _ in range(35):
                harness.drive._step(harness.state,.1)
            for node in self.model.nodes.values():
                np.testing.assert_array_equal(node.localMatrix.rows,np.eye(4))
            for teardown,args in ((harness.drive.stopVehicle,(7,)),(harness.drive.stop,()),
                                  (harness.battle.leave,()),(harness.battle._endBattle,('test',))):
                self.r.update(harness.state,harness.vehicle,.1)
                teardown(*args)
                self.assertFalse(hasattr(harness.state,self.r._SLOT))
                for node in self.model.nodes.values():
                    self.assertIs(node.localMatrix,node.original)
            self.r.update(harness.state,harness.vehicle,.1)
            harness.drive._isAlive.return_value = False
            harness.drive._step(harness.state,.1)
            self.assertFalse(hasattr(harness.state,self.r._SLOT))


if __name__ == '__main__':
    unittest.main()
