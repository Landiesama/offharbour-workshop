"""Body-local yaw contracts and real-default easing; no client required."""
import math
from pathlib import Path
import unittest
from unittest.mock import patch
from tests import test_workshop_j5_pitch as harness


class YawFixture:
    def setUp(self):
        self.h = harness.PitchTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        self.mod = self.h.mod
        for code, name in enumerate(('KEY_A', 'KEY_D', 'KEY_Q', 'KEY_E'), 20):
            setattr(self.h.keys, name, code)
        self.fixed_speed(self.mod)

    def fixed_speed(self, mod):
        p = patch.object(mod, 'airspeed_step', side_effect=lambda speed, *args: speed)
        p.start()
        self.addCleanup(p.stop)

    def flight(self, bank=0., speed=150.):
        self.h.state.yaw = 0.
        flight = self.h.fly(altitude=10000., speed=speed)
        flight.roll = bank
        return flight

    def step(self, f, left=False, right=False, dt=.02, pull=False, roll=False):
        f.step(self.h.drive, self.h.state, self.h.vehicle, dt,
               pull, False, False, roll, left, right)

    def assertVector(self, actual, expected):
        for a, b in zip(actual, expected):
            self.assertAlmostEqual(a, b, places=12)

    def assertOrientation(self, actual, expected):
        for axis in ((1.,0.,0.), (0.,1.,0.), (0.,0.,1.)):
            self.assertVector(self.mod.q_rotate(actual, axis), self.mod.q_rotate(expected, axis))


class YawTests(YawFixture, unittest.TestCase):
    def test_rate_optional_q_step_argument_and_nonpositive_time(self):
        self.assertAlmostEqual(self.mod.YAW_RATE, math.radians(30.))
        q = self.mod.q_from_euler(.3,-.4,.6)
        self.assertOrientation(self.mod.q_step(q,.7,-.2,.05), self.mod.q_step(q,.7,-.2,.05,0.))
        for dt in (0.,-1.):
            self.assertEqual(self.mod.q_step(q,0.,0.,dt,1.), q)

    def test_pure_yaw_math_sign_and_rate(self):
        for command in (-1.,1.):
            with self.subTest(command=command):
                angle = command * math.radians(30.)
                q = self.mod.q_step((1.,0.,0.,0.),0.,0.,1.,command)
                self.assertVector(self.mod.q_rotate(q,(0.,0.,1.)), (math.sin(angle),0.,math.cos(angle)))

    def test_banked_yaw_uses_local_y_and_preserves_body_up(self):
        for bank in (math.pi/2.,-math.pi/2.):
            for command in (-1.,1.):
                with self.subTest(bank=bank,command=command):
                    q = self.mod.q_from_euler(0.,0.,bank)
                    actual = self.mod.q_step(q,0.,0.,1.,command)
                    angle = command * math.radians(30.)
                    self.assertVector(self.mod.q_rotate(actual,(0.,0.,1.)),
                        (0.,-math.copysign(1.,bank)*math.sin(angle),math.cos(angle)))
                    self.assertVector(self.mod.q_rotate(actual,(0.,1.,0.)),self.mod.q_rotate(q,(0.,1.,0.)))

    def test_mixed_body_rates_match_rodrigues_and_preserve_quaternion_norm(self):
        q = self.mod.q_from_euler(.4,-.3,.8)
        omega = (-math.radians(20.),math.radians(30.),-math.radians(60.))
        magnitude = math.sqrt(sum(v*v for v in omega))
        x,y,z = (v/magnitude for v in omega)
        c,s = math.cos(magnitude*.07),math.sin(magnitude*.07)
        local = (y*s+x*z*(1.-c),-x*s+y*z*(1.-c),c+z*z*(1.-c))
        self.assertVector(self.mod.q_rotate(self.mod.q_step(q,1.,1.,.07,1.),(0.,0.,1.)),
                          self.mod.q_rotate(q,local))
        for _ in range(2000):
            q = self.mod.q_step(q,1.,-1.,.02,.8)
        self.assertAlmostEqual(sum(v*v for v in q),1.,places=13)
        axes = [self.mod.q_rotate(q,a) for a in ((1.,0.,0.),(0.,1.,0.),(0.,0.,1.))]
        for i,a in enumerate(axes):
            for j,b in enumerate(axes):
                self.assertAlmostEqual(sum(x*y for x,y in zip(a,b)),float(i == j),places=12)

    def test_old_flight_positional_calls_default_to_zero_yaw(self):
        f = self.flight()
        before = f.orientation
        f.step(self.h.drive,self.h.state,self.h.vehicle,.1,False,False)
        f.step(self.h.drive,self.h.state,self.h.vehicle,.1,False,False,False,False)
        self.assertOrientation(f.orientation,before)
        self.assertEqual(f.yaw_input,0.)

    def test_original_step_hook_e_positive_q_negative_at_neutral(self):
        for key,sign in (('KEY_E',1.),('KEY_Q',-1.)):
            with self.subTest(key=key):
                f = self.flight()
                start = self.h.state.position.x
                self.h.down = {getattr(self.h.keys,key)}
                self.h.drive._step(self.h.state,.1)
                self.assertAlmostEqual(self.h.state.yaw,sign*math.radians(3.),places=12)
                self.assertEqual((f.pitch,f.roll,f.yaw_input),(0.,0.,sign))
                self.assertGreater(sign*(self.h.state.position.x-start),0.)
                self.assertOrientation(f.orientation,self.mod.q_from_euler(sign*math.radians(3.),0.,0.))
        self.h.original.assert_not_called()

    def test_full_flight_banked_yaw_moves_vertically(self):
        for bank,sign in ((math.pi/2.,-1.),(-math.pi/2.,1.)):
            with self.subTest(bank=bank):
                f = self.flight(bank)
                self.step(f,right=True,dt=.1)
                self.assertGreater(sign*(self.h.state.position.y-10000.),0.)
                self.assertVector(self.mod.q_rotate(f.orientation,(0.,0.,1.)),
                    (0.,sign*math.sin(math.radians(3.)),math.cos(math.radians(3.))))

    def test_opposing_keys_neutral_through_original_hook(self):
        f = self.flight(.6)
        before = f.orientation
        self.h.down = {self.h.keys.KEY_Q,self.h.keys.KEY_E}
        self.h.drive._step(self.h.state,.1)
        self.assertOrientation(f.orientation,before)
        self.assertEqual(f.yaw_input,0.)

    def test_yaw_only_ground_keys_never_activate_flight_at_any_speed(self):
        for speed in (0., -20./3.6, 99./3.6, 100./3.6, 150.):
            for names,sign in ((('KEY_E',),1.), (('KEY_Q',),-1.), (('KEY_Q','KEY_E'),0.), ((),0.)):
                with self.subTest(speed=speed,keys=names):
                    self.h.state.speed = speed
                    self.h.state.yaw = 0.
                    self.h.state._j5GroundYawInput = 0.
                    self.h.down = {getattr(self.h.keys,k) for k in names}
                    self.assertEqual(self.h.drive._step(self.h.state,.1),'native-step')
                    self.assertFalse(hasattr(self.h.state,self.mod._SLOT))
                    self.assertAlmostEqual(self.h.state.yaw,sign*math.radians(3.),places=12)

    def test_original_key_hook_consumes_press_release_with_scope_gating(self):
        handle = self.h.avatar_module.PlayerAvatar.handleKey
        for airborne in (False,True):
            if airborne:
                self.flight()
            for key in (self.h.keys.KEY_Q,self.h.keys.KEY_E):
                for pressed in (False,True):
                    self.assertIs(handle(self.h.avatar,pressed,key,0),True)
        self.h.original_key.assert_not_called()
        for reason in ('detached','nonplayer','other_vehicle','outside_battle'):
            with self.subTest(reason=reason):
                with patch.object(self.h.avatar.inputHandler,'isDetached',reason == 'detached'), \
                     patch.object(self.h.state,'isPlayer',reason != 'nonplayer'), \
                     patch.object(self.h.state.descriptor.type,'name',
                                  'other:tank' if reason == 'other_vehicle' else 'china:Ch_J5Ground'), \
                     patch.object(self.h.battle,'isInBattle',lambda: reason != 'outside_battle'):
                    for key in (self.h.keys.KEY_Q,self.h.keys.KEY_E):
                        self.assertEqual(handle(self.h.avatar,True,key,0),'native-key')

    def test_detached_yaw_keys_hold_active_orientation(self):
        f = self.flight(.6)
        before = f.orientation
        self.h.avatar.inputHandler.isDetached = True
        self.h.down = {self.h.keys.KEY_E}
        self.h.drive._step(self.h.state,.1)
        self.assertOrientation(f.orientation,before)
        self.assertEqual(f.yaw_input,0.)


class YawEasingTests(YawFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        # Legacy fixture sets both taus to zero; reload real production defaults.
        self.mod = self.h.load('_j5_yaw_easing_tested',Path(self.h.mod.__file__))
        self.assertEqual(self.mod.CONTROL_RISE_SECONDS,.18)
        self.assertEqual(self.mod.CONTROL_RELEASE_SECONDS,.12)
        self.h.mod = self.mod
        self.fixed_speed(self.mod)
        # Reinstall the original hooks around the fresh-default module.
        self.h.drive._step = self.h.original
        self.h.avatar_module.PlayerAvatar.handleKey = self.h.original_key
        self.mod.init()

    @staticmethod
    def exact(current,target,duration,tau):
        decay = math.exp(-duration/tau)
        return target+(current-target)*decay,target*duration+(current-target)*tau*(1.-decay)

    def test_initial_yaw_uses_exact_rise_integral_from_rest(self):
        for sign in (-1.,1.):
            with self.subTest(sign=sign):
                f = self.flight()
                self.assertEqual(f.yaw_input,0.)
                self.step(f,left=sign < 0.,right=sign > 0.,dt=.05)
                endpoint,integral = self.exact(0.,sign,.05,.18)
                self.assertAlmostEqual(f.yaw_input,endpoint,places=13)
                self.assertAlmostEqual(f.yaw,math.radians(30.)*integral,places=13)
                self.assertLess(abs(f.yaw),math.radians(30.)*.05)

    def test_hold_reaches_30_degrees_per_second(self):
        f = self.flight()
        for _ in range(150):
            self.step(f,right=True)
        start = f.yaw
        for _ in range(20):
            self.step(f,right=True)
        self.assertAlmostEqual(f.yaw_input,1.,places=7)
        self.assertAlmostEqual((f.yaw-start)/.4,math.radians(30.),places=7)

    def test_release_and_opposing_keys_use_exact_release_decay(self):
        for opposing in (False,True):
            with self.subTest(opposing=opposing):
                f = self.flight()
                for _ in range(30):
                    self.step(f,right=True)
                initial_input,initial_yaw = f.yaw_input,f.yaw
                deltas = []
                for _ in range(6):
                    before,old = f.yaw,f.yaw_input
                    self.step(f,left=opposing,right=opposing,dt=.05)
                    deltas.append(f.yaw-before)
                    self.assertGreater(f.yaw_input,0.)
                    self.assertLess(f.yaw_input,old)
                endpoint,integral = self.exact(initial_input,0.,.3,.12)
                self.assertAlmostEqual(f.yaw_input,endpoint,places=13)
                self.assertAlmostEqual(f.yaw-initial_yaw,math.radians(30.)*integral,places=13)
                self.assertTrue(all(a > b > 0. for a,b in zip(deltas,deltas[1:])))
                for _ in range(150):
                    self.step(f)
                self.assertAlmostEqual(f.yaw-initial_yaw,math.radians(30.)*initial_input*.12,places=11)

    def test_low_speed_resets_pitch_roll_but_yaw_memory_continues(self):
        for speed in (-20./3.6, 0., 99./3.6, self.mod.ENABLE_SPEED):
            with self.subTest(speed=speed):
                f = self.flight(speed=speed)
                f.pitch_input,f.roll_input,f.yaw_input = .8,-.7,.9
                self.step(f,right=True,pull=True,roll=True)
                endpoint,integral = self.exact(.9,1.,.02,.18)
                self.assertEqual((f.pitch_input,f.roll_input),(0.,0.))
                self.assertEqual((f.pitch,f.roll),(0.,0.))
                self.assertAlmostEqual(f.yaw_input,endpoint,places=13)
                self.assertAlmostEqual(f.yaw,math.radians(30.)*integral,places=13)
                self.assertOrientation(f.orientation,self.mod.q_from_euler(f.yaw,0.,0.))
                self.h.state.speed = 150.
                self.step(f,right=True)
                endpoint,integral = self.exact(.9,1.,.04,.18)
                self.assertAlmostEqual(f.yaw_input,endpoint,places=13)
                self.assertAlmostEqual(f.yaw,math.radians(30.)*integral,places=13)

    def test_ground_yaw_keeps_native_translation_and_altitude_at_all_speeds(self):
        for speed in (0.,-20./3.6,99./3.6,100./3.6):
            for key,sign in (('KEY_E',1.),('KEY_Q',-1.)):
                with self.subTest(speed=speed,key=key):
                    self.h.state.speed = speed
                    self.h.state.yaw = 0.
                    self.h.state._j5GroundYawInput = 0.
                    self.h.down = {getattr(self.h.keys,key)}
                    native_position = harness.Vector3(24.,1.5,38.)
                    def native(state,dt):
                        state.position = native_position
                        state.yaw = .25
                        state.attitude = (.12,-.2)
                        state.airborne = False
                        return 'native-step'
                    self.h.original.side_effect = native
                    self.h.original.reset_mock()
                    self.h.drive._teleport.reset_mock()
                    self.assertEqual(self.h.drive._step(self.h.state,.05),'native-step')
                    self.h.original.assert_called_once_with(self.h.state,.05)
                    endpoint,integral = self.exact(0.,sign,.05,.18)
                    self.assertAlmostEqual(self.h.state.yaw,.25+math.radians(30.)*integral,places=13)
                    self.assertAlmostEqual(self.h.state._j5GroundYawInput,endpoint,places=13)
                    self.assertIs(self.h.state.position,native_position)
                    self.assertEqual(self.h.state.attitude,(.12,-.2))
                    self.assertFalse(self.h.state.airborne)
                    self.assertFalse(hasattr(self.h.state,self.mod._SLOT))
                    self.assertEqual(self.h.state.speed,speed)
                    direction = self.h.drive._teleport.call_args.args[2]
                    self.assertAlmostEqual(direction.z,self.h.state.yaw)
                    self.assertAlmostEqual(direction.y,.12)
                    self.assertAlmostEqual(direction.x,-.2)

    def test_ground_release_tail_decays_without_input_or_flight_activation(self):
        self.h.state.speed = 0.
        self.h.state.yaw = 0.
        self.h.down = {self.h.keys.KEY_E}
        for _ in range(6):
            self.h.drive._step(self.h.state,.1)
        initial_input,initial_yaw = self.h.state._j5GroundYawInput,self.h.state.yaw
        self.h.down.clear()
        deltas = []
        for _ in range(6):
            before = self.h.state.yaw
            self.h.drive._step(self.h.state,.05)
            deltas.append(self.h.state.yaw-before)
        endpoint,integral = self.exact(initial_input,0.,.3,.12)
        self.assertAlmostEqual(self.h.state._j5GroundYawInput,endpoint,places=13)
        self.assertAlmostEqual(self.h.state.yaw-initial_yaw,math.radians(30.)*integral,places=13)
        self.assertTrue(all(a > b > 0. for a,b in zip(deltas,deltas[1:])))
        self.assertEqual(self.h.original.call_count,12)
        self.assertFalse(hasattr(self.h.state,self.mod._SLOT))

    def test_ground_yaw_memory_transfers_when_pitch_or_roll_activates_flight(self):
        for key in ('KEY_S','KEY_W','KEY_A','KEY_D'):
            with self.subTest(key=key):
                if hasattr(self.h.state,self.mod._SLOT):
                    delattr(self.h.state,self.mod._SLOT)
                self.h.state.speed = 150.
                self.h.state._j5GroundYawInput = .7
                self.h.down = {getattr(self.h.keys,key)}
                self.h.drive._step(self.h.state,.02)
                f = getattr(self.h.state,self.mod._SLOT)
                endpoint,_ = self.exact(.7,0.,.02,.12)
                self.assertAlmostEqual(f.yaw_input,endpoint,places=13)
                self.assertEqual(self.h.state._j5GroundYawInput,0.)

    def test_schedule_matches_analytic_integral_across_frame_rates(self):
        schedule = ((1.,.3),(0.,.2),(-1.,.4),(1.,.1),(0.,.3))
        for dt in (.01,.02,.05):
            with self.subTest(dt=dt):
                f = self.flight()
                endpoint,total = 0.,0.
                for target,duration in schedule:
                    endpoint,integral = self.exact(endpoint,target,duration,.12 if target == 0. else .18)
                    total += integral
                    for _ in range(int(round(duration/dt))):
                        self.step(f,left=target < 0.,right=target > 0.,dt=dt)
                    self.assertAlmostEqual(f.yaw_input,endpoint,places=12)
                    self.assertAlmostEqual(f.yaw,math.radians(30.)*total,places=12)
                    self.assertOrientation(f.orientation,self.mod.q_from_euler(math.radians(30.)*total,0.,0.))


if __name__ == '__main__':
    unittest.main()
