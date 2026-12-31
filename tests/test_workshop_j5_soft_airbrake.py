"""45 soft braking: bounded near thrust, smooth at the airspeed floor."""
import math
import unittest
from tests import test_workshop_j5_pitch as support

class SoftAirbrakeTests(unittest.TestCase):
    def setUp(self):
        self.h=support.PitchTests(methodName='runTest');self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.m=self.h.mod;self.m.AIRBORNE_LIMITS_ENABLED=True;self.m.AIRBRAKE_MAX_DECELERATION_M_S2=9.
    def test_deceleration_grows_with_speed_but_stays_near_thrust(self):
        previous=0.
        for kmh in (110.001,111.,130.,150.,200.,300.,500.,900.,1040.):
            v=kmh/3.6;after=self.m.airborne_airspeed_step(v,0.,0.,.1,True)
            rate=(v-after)/.1
            self.assertGreater(rate,previous);self.assertLessEqual(rate,9.+1.e-9)
            previous=rate
        self.assertGreater(previous,8.);self.assertLess(previous,9.)
    def test_exact_flow_matches_many_substeps_and_approaches_floor(self):
        for kmh in (111.,150.,300.,900.):
            before=kmh/3.6;a=self.m.airborne_airspeed_step(before,0.,0.,.1,True);b=before
            for _ in range(5):b=self.m.airborne_airspeed_step(b,0.,0.,.02,True)
            self.assertAlmostEqual(a,b)
            for _ in range(4000):b=self.m.airborne_airspeed_step(b,0.,0.,.1,True)
            self.assertGreaterEqual(b,110./3.6);self.assertAlmostEqual(b,110./3.6)
    def test_high_speed_drop_is_below_old_brake_and_slightly_above_thrust(self):
        for kmh in (300.,500.,900.):
            v=kmh/3.6;after=self.m.airborne_airspeed_step(v,0.,0.,.1,True)
            old=110./3.6+(v-110./3.6)*math.exp(-.035)
            self.assertGreater(after,old)
        v=300./3.6
        acceleration=(self.m.airspeed_step(v,1.,0.,.01)-v)/.01
        braking=(v-self.m.airborne_airspeed_step(v,0.,0.,.01,True))/.01
        self.assertGreater(braking,acceleration);self.assertLess(braking,acceleration*1.15)
    def test_actual_airborne_step_respects_brake_cap(self):
        flight=self.h.fly(altitude=100.,speed=500./3.6)
        self.h.state._j5AirBrake=True;self.h.state._j5Throttle=0.
        before=self.h.state.speed
        self.h.tick(flight,dt=.1)
        self.assertLessEqual(before-self.h.state.speed,.9+1.e-9)
        self.assertGreaterEqual(self.h.state.speed,110./3.6)

if __name__=='__main__':unittest.main()
