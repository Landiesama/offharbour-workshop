"""43 flight envelope, two-stage brake and automatic gear boundaries."""
import copy
import math
import types
import unittest
from unittest.mock import patch
from tests import test_workshop_j5_pitch as pitch_support
from tests.test_workshop_j5_gear import runtime_module
from tests.test_workshop_j5_adaptive_build import fixture
from tank_workshop.j5_pitch_build import runtime_config


class AirborneEnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.h=pitch_support.PitchTests(methodName='runTest');self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.mod=self.h.mod;self.mod.AIRBORNE_LIMITS_ENABLED=True
        self.state=self.h.state;self.throttle=self.h.throttle

    def test_free_air_floor_and_maximum_for_all_pitch_and_power(self):
        cap=self.throttle.FORWARD_KMH/3.6
        for speed in (0.,80./3.6,110./3.6,150./3.6,cap,cap*2.):
            for pitch in (-math.pi/2.,0.,math.pi/2.):
                for output in (-.1,0.,1.):
                    result=self.mod.airborne_airspeed_step(speed,output,pitch,.1)
                    self.assertGreaterEqual(result,110./3.6)
                    self.assertLessEqual(result,cap)

    def test_low_speed_inclusive_boundaries(self):
        for kmh,expected in ((109.,False),(110.,True),(120.,True),(150.,True),(150.001,False)):
            self.assertEqual(self.mod.low_speed_sink_active(kmh/3.6),expected)

    def test_constant_sink_vector_preserves_total_airspeed_at_all_attitudes(self):
        for pitch in (-90.,-60.,0.,60.,90.,180.):
            forward=self.mod.q_rotate(self.mod.q_from_euler(.4,math.radians(pitch),1.),(0.,0.,1.))
            for kmh in (110.,130.,150.):
                velocity=self.mod.low_speed_velocity(forward,kmh/3.6,.4)
                self.assertEqual(velocity[1],-2.)
                self.assertAlmostEqual(math.sqrt(sum(v*v for v in velocity)),kmh/3.6)

    def test_braking_deceleration_is_linear_in_speed_excess(self):
        ratios=[]
        for kmh in (111.,150.,250.,500.,900.):
            before=kmh/3.6;after=self.mod.airborne_airspeed_step(before,0.,0.,.1,True)
            ratios.append((before-after)/(before-110./3.6))
            self.assertAlmostEqual(after,110./3.6+(before-110./3.6)*math.exp(-.035))
        for ratio in ratios:self.assertAlmostEqual(ratio,ratios[0])

    def test_brake_is_step_independent_and_never_crosses_floor(self):
        a=self.mod.airborne_airspeed_step(500./3.6,0.,0.,.1,True);b=500./3.6
        for _ in range(5):b=self.mod.airborne_airspeed_step(b,0.,0.,.02,True)
        self.assertAlmostEqual(a,b)
        for _ in range(3000):b=self.mod.airborne_airspeed_step(b,0.,0.,.1,True)
        self.assertGreaterEqual(b,110./3.6);self.assertAlmostEqual(b,110./3.6)

    def test_floor_applies_only_with_actual_runway_clearance(self):
        flight=self.h.fly(altitude=1.,speed=112.5/3.6)
        self.assertFalse(flight.airborne_rules(self.state))
        self.state.position.y=1.1
        self.assertTrue(flight.airborne_rules(self.state))
        self.state.position.y=1.
        self.assertTrue(flight.airborne_rules(self.state))  # airborne latch lasts until physical contact

    def test_actual_airborne_motion_descends_two_metres_per_second(self):
        flight=self.h.fly(pitch=math.radians(60.),altitude=100.,speed=130./3.6)
        self.state._j5Throttle=0.
        for _ in range(20):self.h.tick(flight,dt=.1)
        self.assertAlmostEqual(self.state.position.y,96.)
        self.assertAlmostEqual(self.state.vSpeed,-2.)
        self.assertGreaterEqual(self.state.speed,110./3.6)
        self.assertTrue(self.state._j5LowSpeedSink)

    def test_above_band_keeps_body_axis_climb(self):
        flight=self.h.fly(pitch=.2,altitude=100.,speed=200./3.6)
        self.h.tick(flight)
        self.assertGreater(self.state.position.y,100.)
        self.assertFalse(self.state._j5LowSpeedSink)

    def test_sink_lands_and_hands_back_without_air_speed_floor_on_ground(self):
        flight=self.h.fly(altitude=10.,speed=110./3.6)
        self.state.position.y=2.1
        for _ in range(10):
            if hasattr(self.state,self.mod._SLOT):self.h.tick(flight)
        self.assertFalse(hasattr(self.state,self.mod._SLOT))
        self.assertEqual(self.state.position.y,2.)
        self.assertFalse(self.state._j5AirBrake)
        self.assertFalse(self.state._j5LowSpeedSink)
        self.assertEqual(self.h.drive._step(self.state,.1),'native-step')

    def controls(self,up=False,down=False,air=True,ready=True):
        return self.throttle.update_controls(self.state,up,down,.1,air,ready)

    def test_hold_to_zero_requires_release_then_fresh_ctrl_for_brake(self):
        self.state._j5Throttle=.015
        self.controls(down=True);self.controls(down=True)
        self.assertEqual(self.state._j5Throttle,0.)
        for _ in range(10):self.controls(down=True);self.assertFalse(self.state._j5AirBrake)
        self.controls();self.controls(down=True)
        self.assertTrue(self.state._j5AirBrake)
        self.controls(down=True);self.assertTrue(self.state._j5AirBrake)
        self.controls();self.assertFalse(self.state._j5AirBrake)

    def test_space_both_keys_input_loss_cancel_and_held_resume_does_not_rearm(self):
        self.state._j5Throttle=0.;self.controls(down=True);self.assertTrue(self.state._j5AirBrake)
        self.controls(down=True,ready=False);self.assertFalse(self.state._j5AirBrake)
        self.controls(down=True);self.assertFalse(self.state._j5AirBrake)
        self.controls();self.controls(down=True);self.controls(up=True)
        self.assertGreater(self.state._j5Throttle,0.);self.assertFalse(self.state._j5AirBrake)
        self.state._j5Throttle=0.;self.controls();self.controls(down=True);self.controls(up=True,down=True)
        self.assertFalse(self.state._j5AirBrake)

    def test_ground_reverse_is_retained_and_held_ctrl_transition_is_not_new_press(self):
        self.state._j5Throttle=0.
        for _ in range(20):self.controls(down=True,air=False)
        self.assertEqual(self.state._j5Throttle,-.1)
        self.controls(down=True,air=True)
        self.assertEqual(self.state._j5Throttle,0.);self.assertFalse(self.state._j5AirBrake)

    def test_real_flight_wrapper_updates_throttle_once_and_applies_brake(self):
        flight=self.h.fly(altitude=100.,speed=300./3.6)
        self.state._j5Throttle=.01;self.h.down={self.h.keys.KEY_LCONTROL}
        self.h.drive._step(self.state,.1)
        self.assertEqual(self.state._j5Throttle,0.);self.assertFalse(self.state._j5AirBrake)
        self.h.down.clear();self.h.drive._step(self.state,.1)
        before=self.state.speed
        self.h.down={self.h.keys.KEY_RCONTROL};self.h.drive._step(self.state,.1)
        self.assertTrue(self.state._j5AirBrake)
        self.assertAlmostEqual(self.state.speed,110./3.6+(before-110./3.6)*math.exp(-.035))
        self.assertIs(getattr(self.state,self.mod._SLOT),flight)

    def test_floor_precedes_collision_so_collision_stop_is_preserved(self):
        self.h.segment_hit(type(self.state.position)(0.,0.,-1.))
        self.state.yaw=0.;flight=self.h.fly(altitude=100.,speed=200./3.6)
        self.h.tick(flight,dt=.02)
        self.assertAlmostEqual(self.state.speed,0.,delta=.01)


class AutoGearTests(unittest.TestCase):
    def setUp(self):self.mod=runtime_module()

    def test_strict_fifty_and_two_fifty_boundaries(self):
        for agl,kmh,deployed in ((49.99,249.99,True),(50.,200.,False),(50.01,200.,False),(49.,250.,False),(49.,251.,False)):
            f,l,e=self.mod.deployment_step(0.,True,agl,kmh/3.6,.1,6.)
            self.assertEqual(f>0.,deployed,(agl,kmh,f))
        self.assertEqual(self.mod.advance(1.,False,50.,.1,6.),(1.,False))
        self.assertLess(self.mod.advance(1.,False,50.01,.1,6.)[0],1.)

    def test_already_down_no_retraction_in_landing_zone(self):
        self.assertEqual(self.mod.deployment_step(1.,True,49.,200./3.6,.1,6.),(1.,False,False))
        self.assertEqual(self.mod.deployment_step(1.,False,50.,200./3.6,.1,6.),(1.,False,False))

    def test_extension_finishes_once_started_and_retraction_uses_original_clock(self):
        f,l,e=self.mod.deployment_step(0.,True,49.,249./3.6,1.,6.)
        self.assertAlmostEqual(f,1./6.);self.assertTrue(e)
        for _ in range(6):f,l,e=self.mod.deployment_step(f,l,60.,300./3.6,1.,6.,e)
        self.assertLess(f,1.)  # completed extension, then started the next retract tick
        self.assertTrue(l);self.assertFalse(e)


class EnvelopeConfigTests(unittest.TestCase):
    def test_saved_opt_in_validates_without_mutating_legacy_project(self):
        scene,_,vehicle=fixture();before=copy.deepcopy(scene.settings)
        self.assertNotIn('airborne_envelope',runtime_config(scene,vehicle))
        scene.settings['fixed_wing']['flight_envelope']={}
        expected=copy.deepcopy(scene.settings)
        self.assertEqual(runtime_config(scene,vehicle)['airborne_envelope']['min_airspeed_kmh'],110.)
        self.assertEqual(scene.settings,expected)
        for bad in (None,True,0.,-1.,float('nan'),float('inf'),'110'):
            scene.settings['fixed_wing']['flight_envelope']={'min_airspeed_kmh':bad}
            with self.assertRaises(ValueError):runtime_config(scene,vehicle)
        scene.settings=before
        self.assertNotIn('airborne_envelope',runtime_config(scene,vehicle))


if __name__=='__main__':unittest.main()
