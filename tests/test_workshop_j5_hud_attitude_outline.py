"""Real attitude recentering and whole-HUD outline regression tests."""
import math
import types
import unittest
from unittest.mock import patch
import sys
from tests.test_workshop_j5_hud import load


def multiply(a, b):
    w,x,y,z=a; W,X,Y,Z=b
    return (w*W-x*X-y*Y-z*Z, w*X+x*W+y*Z-z*Y,
            w*Y-x*Z+y*W+z*X, w*Z+x*Y-y*X+z*W)


def pose(pitch=0., roll=0., yaw=0.):
    p,r,y=map(lambda v:math.radians(v)*.5,(pitch,roll,yaw))
    return multiply(multiply((math.cos(y),0.,math.sin(y),0.),
                             (math.cos(p),-math.sin(p),0.,0.)),
                    (math.cos(r),0.,0.,-math.sin(r)))


class ActualAttitudeTests(unittest.TestCase):
    def setUp(self): self.mod=load()

    def data(self, **kw):
        d=dict(speed_kmh=163.,altitude_m=120.,pitch_degrees=73.,roll_degrees=39.)
        d.update(kw);return d

    def central(self, **kw):
        return [r for r in self.mod.hud_layout(self.data(**kw)) if r.get('part','').startswith('attitude_')]

    def test_level_actual_pose_overrides_stale_control_angles(self):
        rows=self.central(orientation=pose())
        horizon=next(r for r in rows if r['part']=='attitude_horizon')
        bank=next(r for r in rows if r['part']=='attitude_bank')
        self.assertEqual(horizon['y'],0.)
        self.assertEqual(bank['x'],0.)
        self.assertEqual([r['value'] for r in rows if r['part']=='attitude_ladder'],[-15.,-10.,-5.,5.,10.,15.])

    def test_aim_follow_pose_moves_instrument_without_manual_input(self):
        rows=self.central(orientation=pose(10.,-25.),pitch_degrees=0.,roll_degrees=0.)
        self.assertAlmostEqual(next(r['y'] for r in rows if r['part']=='attitude_horizon'),-.1)
        self.assertAlmostEqual(next(r['x'] for r in rows if r['part']=='attitude_bank'),self.mod.hud_bank_x(-25.))

    def test_combined_body_axes_do_not_use_sum_of_controls(self):
        bank=pose(0.,90.); pull=pose(60.,0.)
        q=multiply(bank,pull)
        pitch,roll=self.mod.hud_attitude_degrees(q)
        self.assertAlmostEqual(pitch,0.,places=7)
        rows=self.central(orientation=q,pitch_degrees=60.,roll_degrees=90.)
        self.assertEqual(next(r['y'] for r in rows if r['part']=='attitude_horizon'),0.)

    def test_current_pose_recovery_is_independent_of_previous_frames_and_turns(self):
        expected=self.central(orientation=pose(),pitch_degrees=0.,roll_degrees=0.)
        for angle in (45.,89.9,90.,120.,180.,270.,360.,720.,-450.):
            self.central(orientation=pose(angle,angle),pitch_degrees=angle,roll_degrees=angle)
            self.assertEqual(self.central(orientation=pose(),pitch_degrees=angle,roll_degrees=angle),expected)

    def test_pose_decoding_sign_scale_and_heading(self):
        for pitch in (-80.,-15.,0.,20.,80.):
            for roll in (-160.,-30.,0.,40.,160.):
                for yaw in (0.,75.,180.):
                    q=pose(pitch,roll,yaw)
                    for scale in (1.,-1.,3.,1.e200):
                        p,r=self.mod.hud_attitude_degrees(tuple(v*scale for v in q))
                        self.assertAlmostEqual(p,pitch,places=7)
                        self.assertAlmostEqual(r,roll,places=7)

    def test_vertical_and_inverted_attitudes_remain_finite(self):
        for pitch in (-270.,-180.,-90.,90.,180.,270.):
            actual=self.mod.hud_attitude_degrees(pose(pitch,35.))
            self.assertTrue(all(math.isfinite(v) for v in actual))
            self.assertTrue(-90.000001<=actual[0]<=90.000001)
        self.assertEqual(self.mod.hud_attitude_degrees(pose())[0],0.)

    def test_ladder_stays_populated_across_full_physical_pitch_range(self):
        for index in range(-180,181):
            pitch=index*.5
            rows=self.mod.hud_ladder_rows(pitch)
            self.assertGreaterEqual(len(rows),3,(pitch,rows))
            for mark,y in rows:
                self.assertTrue(-90.<=mark<=90.)
                self.assertTrue(.025<=abs(y)<=.150000001)
                self.assertAlmostEqual(y,(mark-pitch)*.01)

    def test_invalid_pose_falls_back_without_mutating_state(self):
        for q in (None,(),(0.,0.,0.,0.),(1.,2.,3.),(float('nan'),0.,0.,0.)):
            self.assertEqual(self.mod.hud_attitude_degrees(q,370.,-370.),(10.,-10.))
        state=types.SimpleNamespace(_j5Orientation=pose(),_j5PitchDegrees=73.,_j5RollDegrees=39.)
        before=vars(state).copy();data=self.mod.hud_snapshot(state)
        self.assertEqual(data['orientation'],pose())
        self.mod.hud_layout(data)
        self.assertEqual(vars(state),before)


class OutlineTests(unittest.TestCase):
    def setUp(self):self.mod=load()

    def rows(self):return self.mod.hud_layout(dict(speed_kmh=163.,altitude_m=120.,orientation=pose()))

    def test_every_element_gets_four_dark_strokes_and_unchanged_face(self):
        source=self.rows();before=[dict(r) for r in source]
        result=self.mod.hud_outline_rows(source,1920.,1080.)
        self.assertEqual(len(result),len(source)*5)
        shadows=[r for r in result if r['outline']];faces=[r for r in result if not r['outline']]
        for index,row in enumerate(source):
            for shadow in shadows[index*4:index*4+4]:
                self.assertEqual(shadow['text'],row['text']);self.assertEqual(shadow['font'],row['font'])
                self.assertEqual(shadow['colour'],(0,0,0,row['colour'][3]))
                self.assertGreater(shadow['z'],faces[index]['z'])
                self.assertAlmostEqual(abs(shadow['x']-row['x'])*1920./2.,1.25)
                self.assertAlmostEqual(abs(shadow['y']-row['y'])*1080./2.,1.25)
            self.assertEqual(faces[index]['text'],row['text'])
            self.assertEqual(faces[index]['colour'],row['colour'])
        self.assertEqual(source,before)

    def test_outline_width_tracks_resolution_and_fade_alpha(self):
        row=self.rows()[0];row=dict(row,colour=(120,255,140,37))
        for width,height in ((1280.,720.),(1920.,1080.),(3840.,2160.)):
            shadow=self.mod.hud_outline_rows([row],width,height)[0]
            self.assertEqual(shadow['colour'][3],37)
            self.assertAlmostEqual(abs(shadow['x']-row['x'])*width/2.,1.25)
            self.assertAlmostEqual(abs(shadow['y']-row['y'])*height/2.,1.25)

    def test_cache_skips_unchanged_properties_and_releases_all_nodes(self):
        writes=[];roots=[]
        class Node:
            def __setattr__(self,name,value):writes.append((name,value));object.__setattr__(self,name,value)
        gui=types.ModuleType('GUI');gui.Text=lambda text:Node();gui.addRoot=roots.append;gui.delRoot=roots.remove
        gui.screenResolution=lambda:(1920.,1080.)
        with patch.dict(sys.modules,{'GUI':gui}):
            rows=self.rows();self.mod._hud_render(rows)
            count=len(writes);nodes=list(roots)
            self.mod._hud_render(rows)
            self.assertEqual(len(writes),count)
            self.assertEqual(roots,nodes)
            self.assertEqual(len(roots),len(rows)*5)
            self.mod._hud_hide();self.mod._hud_render(rows)
            self.assertTrue(all(n.visible for n in roots))
            self.mod.fini();self.assertEqual(roots,[])
            self.assertEqual(self.mod._hud_node_states,[])


if __name__=='__main__':unittest.main()
