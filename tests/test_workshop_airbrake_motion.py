"""Rigid interpolation, nested hinges and isolated flight-surface channels."""
from copy import deepcopy
import math
import unittest
import numpy as np
from tank_workshop.core import Node, Scene, compose
from tank_workshop.airbrake_preview import interpolate_rigid, preview_worlds
from tank_workshop.fixed_wing_surfaces import bindings, preview_worlds as surface_worlds


def fixture():
    s = Scene()
    root = s.add_empty('airframe'); root.position = [5., 2., -8.]; root.rotation = [0., 12., 0.]
    outer = s.add_empty('outer', root.uuid); outer.position = [1., 0., -2.]
    inner = s.add_empty('inner', outer.uuid); inner.position = [0., .2, -.3]
    panel = s.add_empty('panel', inner.uuid); panel.position = [0., 0., -.6]
    fixed = s.add_empty('fixed', root.uuid)
    tracks = []
    for pivot, rotation in [(outer, [0., 55., 0.]), (inner, [15., 0., 0.])]:
        opened = deepcopy(pivot); opened.rotation = rotation
        tracks.append(dict(node_id=pivot.uuid, parent_id=pivot.parent,
                           closed_local=compose(pivot).tolist(), open_local=compose(opened).tolist()))
    s.settings = {'fixed_wing': {'root_id': root.uuid,
        'airbrake_animation': {'version': 2, 'tracks': tracks}}}
    return s, root, outer, inner, panel, fixed


class AirbrakeMotionTests(unittest.TestCase):
    def test_shortest_arc_preserves_rigidity_and_fixed_hinge(self):
        a = compose(Node('a', position=[1., 2., 3.], rotation=[0., 170., 0.]))
        b = compose(Node('b', position=[1., 2., 3.], rotation=[0., -170., 0.]))
        mid = interpolate_rigid(a, b, .5)
        np.testing.assert_allclose(mid[:3,:3].T @ mid[:3,:3], np.eye(3), atol=1e-12)
        self.assertAlmostEqual(np.linalg.det(mid[:3,:3]), 1.)
        np.testing.assert_allclose(mid[:3,3], a[:3,3])
        np.testing.assert_allclose(mid[:3,:3], np.diag([-1.,1.,-1.]), atol=1e-12)

    def test_half_turn_interpolation_and_invalid_inputs(self):
        half = compose(Node('b', rotation=[180., 0., 0.]))
        for f in (.1,.5,.9):
            mid = interpolate_rigid(np.eye(4), half, f)
            np.testing.assert_allclose(mid[:3,:3].T @ mid[:3,:3], np.eye(3), atol=1e-12)
        with self.assertRaises(ValueError): interpolate_rigid(np.eye(4), np.eye(4), float('nan'))
        with self.assertRaises(ValueError): interpolate_rigid(np.eye(4), np.diag([2.,1.,1.,1.]), .5)

    def test_nested_parent_relative_motion_and_no_mutation(self):
        s, root, outer, inner, panel, fixed = fixture()
        nodes, settings = deepcopy(s.nodes), deepcopy(s.settings)
        zero = preview_worlds(s,0.)
        self.assertEqual(set(zero), {outer.uuid, inner.uuid, panel.uuid})
        for uid in zero: np.testing.assert_allclose(zero[uid], s.world_matrix(uid), atol=1e-12)
        for f in np.linspace(0.,1.,21):
            world = preview_worlds(s,float(f))
            for uid in world:
                np.testing.assert_allclose(world[uid][:3,:3].T @ world[uid][:3,:3], np.eye(3), atol=1e-12)
            local = np.linalg.solve(world[outer.uuid], world[inner.uuid])
            np.testing.assert_allclose(local[:3,3], inner.position, atol=1e-12)
            self.assertAlmostEqual(np.linalg.norm(world[panel.uuid][:3,3]-world[inner.uuid][:3,3]),.6)
        self.assertEqual(s.nodes,nodes); self.assertEqual(s.settings,settings)

    def test_reparented_hinge_requires_recapture(self):
        s, root, outer, inner, panel, fixed = fixture()
        inner.parent = root.uuid
        with self.assertRaises(ValueError): preview_worlds(s,.5)

    def test_empty_project_has_no_motion(self):
        self.assertEqual(preview_worlds(Scene(),.8),{})


class AirbrakeSequenceTests(unittest.TestCase):
    def test_internal_start_is_fifteen_percent_of_outer_lid_motion(self):
        from tank_workshop.airbrake_preview import track_fraction,sequence_inner_start
        sequence=dict(outer_end_fraction=.45,inner_start_outer_fraction=.15,easing='smoothstep')
        data=dict(sequence=sequence); outer=dict(group_id='outer'); inner=dict(group_id='inner')
        start=sequence_inner_start(sequence)
        self.assertAlmostEqual(track_fraction(data,outer,start),.15,places=10)
        self.assertEqual(track_fraction(data,inner,start),0.)
        self.assertEqual(track_fraction(data,inner,start-1.e-4),0.)
        self.assertGreater(track_fraction(data,inner,start+1.e-4),0.)
        self.assertLess(start,.15)
        self.assertEqual(track_fraction(data,outer,1.),1.)
        self.assertEqual(track_fraction(data,inner,1.),1.)
        self.assertEqual(track_fraction(data,inner,0.),0.)

    def test_lids_finish_before_internal_motion_and_close_last(self):
        s, root, inner_y, inner_x, panel, fixed = fixture()
        data=s.settings['fixed_wing']['airbrake_animation']
        for track in data['tracks']: track['group_id']='inner'
        cover=s.add_empty('cover',root.uuid);cover.position=[1.,0.,-1.]
        opened=deepcopy(cover);opened.rotation=[0.,-55.,0.]
        data['tracks'].append(dict(node_id=cover.uuid,parent_id=cover.parent,group_id='outer',
            closed_local=compose(cover).tolist(),open_local=compose(opened).tolist()))
        data['sequence']=dict(outer_end_fraction=.45,inner_start_fraction=.55,easing='smoothstep')
        worlds={f:preview_worlds(s,f) for f in (0.,.2,.45,.5,.55,.75,1.)}
        for f in (.2,.45,.5,.55):
            np.testing.assert_allclose(worlds[f][inner_y.uuid],worlds[0.][inner_y.uuid],atol=1e-12)
            np.testing.assert_allclose(worlds[f][inner_x.uuid],worlds[0.][inner_x.uuid],atol=1e-12)
        for f in (.45,.5,.55,.75):
            np.testing.assert_allclose(worlds[f][cover.uuid],worlds[1.][cover.uuid],atol=1e-12)
        self.assertFalse(np.allclose(worlds[.2][cover.uuid],worlds[0.][cover.uuid]))
        self.assertFalse(np.allclose(worlds[.75][inner_y.uuid],worlds[0.][inner_y.uuid]))
        # Sampling the same progress downward closes links while lids stay open.
        for f in (.75,.55,.5,.45):
            np.testing.assert_allclose(worlds[f][cover.uuid],worlds[1.][cover.uuid],atol=1e-12)
        np.testing.assert_allclose(preview_worlds(s,0.)[cover.uuid],s.world_matrix(cover.uuid),atol=1e-12)


class SurfaceMotionTests(unittest.TestCase):
    def test_channels_move_only_associated_surfaces_and_restores_zero(self):
        s=Scene(); body=s.add_empty('body')
        for prefix,axis in [('aileron_l_32_0','X'),('aileron_r_43_0','X'),
                            ('elevator0_21_0','X'),('elevator1_22_0','X'),('rudder_19_0','Y')]:
            p=s.add_empty('AxisPivot_'+axis,body.uuid)
            p.settings['rotation_pivot']={'axes':[axis]}
            m=s.add_empty('vehicle#'+prefix,p.uuid);m.position=[0.,0.,-1.]
        self.assertEqual(len(bindings(s)),5)
        baseline={uid:s.world_matrix(uid) for uid in s.nodes}
        for channel in ('roll','pitch','yaw'):
            worlds=surface_worlds(s,**{channel:1.})
            for b in bindings(s):
                uid=b['node_id']; changed=not np.allclose(worlds[uid],baseline[uid])
                self.assertEqual(changed,b['channel']==channel)
        for uid,w in surface_worlds(s).items(): np.testing.assert_allclose(w,baseline[uid])
        self.assertEqual(surface_worlds(Scene(),roll=1.),{})


if __name__=='__main__': unittest.main()
