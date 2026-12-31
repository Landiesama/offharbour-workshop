"""Roll visual recovery: actual numeric, full bank tape and rotating horizon."""
import math
import sys
import types
import unittest
from unittest.mock import patch
from tests.test_workshop_j5_hud import load
from tests.test_workshop_j5_hud_attitude_outline import pose


class RollRecoveryTests(unittest.TestCase):
    def setUp(self):self.mod=load()

    def layout(self, roll=0., pitch=0., stale=117.):
        return self.mod.hud_layout(dict(speed_kmh=163.,altitude_m=120.,pitch_degrees=0.,
                                       roll_degrees=stale,orientation=pose(pitch,roll)))

    def projected(self, roll=0., pitch=0., width=1920., height=1080.):
        return self.mod.hud_project_attitude_rows(self.layout(roll,pitch),width,height)

    def test_stale_accumulator_does_not_survive_in_any_roll_display(self):
        for stale in (117.,180.,270.,360.,721.,-450.):
            rows=self.mod.hud_layout(dict(roll_degrees=stale,pitch_degrees=0.,orientation=pose()))
            readout=next(r for r in rows if r.get('part')=='flight_readout')
            self.assertIn('ROLL +0.0',readout['text'])
            self.assertEqual(readout['roll_value'],0.)
            self.assertEqual(next(r['x'] for r in rows if r.get('part')=='attitude_bank'),0.)
            line=[r for r in self.mod.hud_project_attitude_rows(rows) if r.get('horizon_segment')]
            self.assertEqual(len(line),self.mod.HUD_HORIZON_POINTS)
            self.assertTrue(all(r['y']==0. for r in line))

    def test_bank_scale_covers_full_signed_turn_without_aliasing(self):
        self.assertEqual(self.mod.hud_bank_x(180.),.3)
        self.assertEqual(self.mod.hud_bank_x(-180.),-.3)
        self.assertNotEqual(self.mod.hud_bank_x(30.),self.mod.hud_bank_x(150.))
        self.assertAlmostEqual(self.mod.hud_bank_x(120.),.2)
        for value in (360.,-360.,720.,-720.):self.assertEqual(self.mod.hud_bank_x(value),0.)
        values=[self.mod.hud_bank_x(v) for v in self.mod.HUD_BANK_MARKS]
        self.assertEqual(values,sorted(set(values)))

    def test_horizon_slope_matches_actual_bank_at_every_aspect(self):
        for width,height in ((1280.,720.),(1920.,1080.),(1920.,1200.),(1080.,1920.),(3440.,1440.)):
            for roll in (-60.,-30.,0.,30.,60.):
                line=[r for r in self.projected(roll,width=width,height=height) if r.get('horizon_segment')]
                first,last=line[0],line[-1]
                slope=(last['y']-first['y'])*height/((last['x']-first['x'])*width)
                self.assertAlmostEqual(slope,math.tan(math.radians(roll)),places=7)

    def test_pitch_displacement_rotates_with_the_horizon(self):
        for width,height in ((1920.,1080.),(1080.,1920.)):
            rows=self.projected(90.,10.,width,height)
            centre=next(r for r in rows if r.get('part')=='attitude_horizon')
            self.assertAlmostEqual(centre['x'],.1*height/width)
            self.assertAlmostEqual(centre['y'],0.,places=7)
            self.assertEqual(centre['text'],'|')

    def test_positive_negative_full_turns_and_mixed_pitch_recover(self):
        reference=self.mod.hud_outline_rows(self.layout())
        for angle in (45.,90.,179.,180.,181.,270.,359.,360.,720.,-90.,-181.,-360.,-720.):
            self.mod.hud_outline_rows(self.layout(angle,20.))
            recovered=self.mod.hud_outline_rows(self.layout())
            self.assertEqual(recovered,reference)
        for angle in (360.,720.,-360.,-720.):
            self.assertEqual(self.mod.hud_outline_rows(self.layout(angle)),reference)

    def test_tapes_and_aircraft_reference_remain_fixed(self):
        a=self.projected(0.);b=self.projected(55.)
        stationary=lambda rows:[r for r in rows if r.get('part','').startswith(('speed_','altitude_')) or r['text']=='--o--']
        self.assertEqual(stationary(a),stationary(b))

    def test_front_faces_and_outline_return_together_without_new_nodes(self):
        roots=[];created=[]
        gui=types.ModuleType('GUI')
        def text(value):
            n=types.SimpleNamespace();created.append(n);return n
        gui.Text=text;gui.addRoot=roots.append;gui.delRoot=roots.remove;gui.screenResolution=lambda:(1920.,1080.)
        with patch.dict(sys.modules,{'GUI':gui}):
            reference=self.layout();self.mod._hud_render(reference);nodes=list(roots)
            expected=self.mod.hud_outline_rows(reference)
            for angle in (45.,90.,180.,270.,360.,-90.,-360.):
                self.mod._hud_render(self.layout(angle))
                self.mod._hud_render(reference)
                self.assertEqual(roots,nodes)
                visible=[n for n in roots if n.visible]
                self.assertEqual([(n.text,n.position,n.colour) for n in visible],
                                 [(r['text'],(r['x'],r['y'],r['z']),r['colour']) for r in expected])
            self.assertEqual(len(created),len(nodes));self.mod.fini();self.assertEqual(roots,[])


if __name__=='__main__':unittest.main()
