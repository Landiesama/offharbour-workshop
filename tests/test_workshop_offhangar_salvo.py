import unittest
from types import SimpleNamespace as NS

from tank_workshop.offhangar_salvo import SalvoBridge, converged_velocity


class Vector(NS):
    def __sub__(self, other):
        return Vector(x=self.x-other.x, y=self.y-other.y, z=self.z-other.z)

    def dot(self, other):
        return self.x * other.x + self.y * other.y + self.z * other.z

    def scale(self, k):
        return Vector(x=self.x * k, y=self.y * k, z=self.z * k)


class ConvergenceTests(unittest.TestCase):
    def test_three_muzzles_reach_same_point_with_gravity(self):
        for x, y in ((0, 0), (-1, 1.2), (2, 2.4)):
            delta = Vector(x=10-x, y=9-y, z=200)
            velocity = converged_velocity(delta, 800, 9.81)
            time = delta.z / velocity.z
            self.assertAlmostEqual(x + velocity.x*time, 10)
            self.assertAlmostEqual(y + velocity.y*time - 0.5*9.81*time*time, 9)
            self.assertAlmostEqual(velocity.dot(velocity), 800**2)

    def test_unreachable_target(self):
        self.assertIsNone(converged_velocity(Vector(x=0, y=200, z=0), 10, 9.81))
from test_workshop_barrel_runtime import config


class OffhangarSalvoTests(unittest.TestCase):
    def fixture(self):
        self.queued, self.hits, self.tracers, self.reloads, self.stock = [], [], [], [], []
        self.total = 3
        self.active = True
        self.config = config()
        shell = NS(armorDamage=(400, 0), effectsIndex=1, kindIdx=0, caliber=155)
        desc = NS(shot=NS(shell=shell, speed=800, gravity=9.81, maxDistance=700),
                  gun=NS(multiGun=[NS(gunFire='muzzle'+str(i)) for i in range(3)]))
        vehicle = NS(id=7, isStarted=True, isAlive=lambda: self.active,
                     appearance=NS(compoundModel=object()), typeDescriptor=desc)
        avatar = NS(playerVehicleID=7, gunRotator=NS(gunPitch=-0.65),
                    showTracer=lambda *args: self.tracers.append(args))
        world = NS(player=lambda: avatar, entity=lambda an_id: vehicle if an_id==7 else None)
        bridge_math = NS(Vector3=lambda *values: values)
        frame = NS(applyPoint=lambda p: (p[0]+100,p[1],p[2]), applyVector=lambda v: v)
        ammo = NS(getCurrentShellCD=lambda: 11)
        shooting = NS(_onVehicleShoot=lambda *a, **kw: self.stock.append(a),
                      _gunCycle=lambda desc: dict(clipSize=1, burstSize=1, isTwinGun=False),
                      dualGunFor=lambda desc: None, _gateRemaining=lambda: 0,
                      _ammoCtrl=lambda a: ammo, _currentShells=lambda a: (self.total, 1),
                      _schedule=lambda delay, fn: self.queued.append((delay, fn)),
                      _afterShell=self.after_shell, rngEnabled=lambda: False,
                      _nextShotID=1, _shotsFired=0, _vehicleStats={},
                      _stat=lambda table, key: table.setdefault(key, {'shots': 0}),
                      _predictedShotEffect=lambda *a, **kw: None,
                      _prefabIndex=lambda shell: -1, _playShotSound=lambda *a: None,
                      applyShotFeedback=lambda *a: None, _mechanicFactor=lambda *a: 1.0,
                      _flyAndResolve=lambda *a, **kw: self.hits.append((a,kw)))
        handlers = {'vehicle_shoot': shooting._onVehicleShoot}
        server = NS(_handlers=handlers, register=handlers.__setitem__)
        bridge = SalvoBridge(world, bridge_math, shooting, NS(canShoot=lambda n: True),
                             lambda desc: self.config, lambda veh: frame)
        self.assertTrue(bridge.install(server))
        self.assertTrue(bridge.install(server))
        return handlers['vehicle_shoot']

    def after_shell(self, avatar, vehicle, cycle, isLast):
        self.total -= 1
        self.reloads.append(isLast)

    def test_salvo_resolves_each_projectile_once(self):
        fire = self.fixture()
        fire()
        fire()  # Trigger spam while the salvo is armed.
        self.assertEqual(len(self.hits), 1)
        self.assertEqual([d for d, fn in self.queued], [.2,.4])
        for _, fn in self.queued:
            fn()
            fn()
        self.assertEqual([args[2] for args, kwargs in self.hits], [1,2,3])
        self.assertEqual([args[5][0] for args, kwargs in self.hits], [100,101,102])
        self.assertEqual([kwargs['damageFactor']*400 for args, kwargs in self.hits], [400,450,500])
        self.assertEqual([tracer[-2] for tracer in self.tracers], [0,1,2])
        self.assertEqual(self.total, 0)
        self.assertEqual(self.reloads, [False,False,True])

    def test_delayed_shells_use_live_muzzles_and_frozen_target(self):
        fire = self.fixture()
        bridge = fire.__self__
        bridge.turret_matrix = None
        aim = Vector(x=1, y=2, z=200)
        avatar = bridge.world.player()
        avatar.inputHandler = NS(getDesiredShotPoint=lambda: aim)
        avatar.gunRotator.getCurShotPosition = lambda: (None, Vector(x=0, y=0, z=800, length=800))
        muzzles = [Vector(x=i, y=0, z=0) for i in range(3)]
        bridge.world.entity(7).appearance.compoundModel = NS(node=lambda name: NS(translation=muzzles[int(name[-1])]))
        bridge.math = NS(Matrix=lambda node: node, Vector3=lambda v: Vector(**vars(v)))
        fire()
        aim.x = 90
        muzzles[1] = Vector(x=4, y=2, z=1)
        muzzles[2] = Vector(x=7, y=3, z=2)
        for _, callback in self.queued:
            callback()
        self.assertEqual([args[5].x for args, _ in self.hits], [0, 4, 7])
        for args, _ in self.hits:
            origin, velocity = args[5:7]
            time = (200 - origin.z) / velocity.z
            self.assertAlmostEqual(origin.x + time * velocity.x, 1)
            self.assertAlmostEqual(origin.y + time * velocity.y - 0.5 * 9.81 * time ** 2, 2)

    def test_short_ammo_and_stale_callbacks(self):
        fire = self.fixture()
        self.total = 2
        fire()
        self.assertEqual(self.reloads, [False])
        self.assertEqual(len(self.queued), 1)
        self.active = False
        self.queued[0][1]()
        self.assertEqual(len(self.hits), 1)
        self.assertEqual(self.total, 1)

    def test_stock_exception_does_not_replay_the_trigger(self):
        fire = self.fixture()
        self.config = None
        bridge = fire.__self__

        def stock():
            self.stock.append('called')
            raise ValueError('stock error')

        bridge.stock = stock
        with self.assertRaisesRegex(ValueError, 'stock error'):
            fire()
        self.assertEqual(self.stock, ['called'])

    def test_unconfigured_and_mismatched_vehicles_use_stock(self):
        fire = self.fixture()
        self.config['barrels'][1]['muzzle_node'] = 'mismatch'
        fire(1)
        self.config = None
        fire(2)
        self.assertEqual(self.stock, [(1,), (2,)])
        self.assertEqual(self.hits, [])
