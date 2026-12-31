import json
import unittest
from math import radians
from types import SimpleNamespace as NS

from tank_workshop.barrel_runtime import rotate_pitch
from tank_workshop.offhangar_multibarrel import apply_barrel_pose, attach_runtime, make_loader
from test_workshop_barrel_runtime import config


class Matrix:
    def setRotateX(self, angle):
        self.angle = angle


MATH = NS(Matrix=Matrix, Vector3=lambda *v: v)


class RuntimeEntryTests(unittest.TestCase):
    def fixture(self):
        values = config()
        values.update(nation='uk', vehicle='Triple')
        values['barrels'][2]['pivot_turret_local'] = (2, 1, 4)
        descriptor = NS(type=NS(name='uk:Triple'))
        paths = []

        def section(path):
            paths.append(path)
            return NS(asBinary=json.dumps(values).encode())

        return values, descriptor, paths, NS(openSection=section)

    def test_resource_is_scoped_and_cached(self):
        _, descriptor, paths, resources = self.fixture()
        load = make_loader(resources)
        self.assertIsNone(load(NS(type=NS(name='uk:../Triple'))))
        self.assertIs(load(descriptor), load(descriptor))
        self.assertEqual(paths, ['tank_workshop/multibarrel/uk/Triple.json'])

    def test_child_transform_preserves_turret_pivot(self):
        values, _, _, _ = self.fixture()
        nodes = {'pivot1': NS(), 'pivot2': NS()}
        self.assertTrue(apply_barrel_pose(MATH, NS(node=nodes.get), values['barrels'], radians(-40)))
        self.assertAlmostEqual(nodes['pivot1'].localMatrix.angle, radians(20))
        self.assertAlmostEqual(nodes['pivot2'].localMatrix.angle, radians(10))
        restored = rotate_pitch(nodes['pivot2'].localMatrix.translation, 40)
        for actual, expected in zip(restored, (2, 1, 3)):
            self.assertAlmostEqual(actual, expected)

    def test_turret_mount_keeps_each_pivot_fixed(self):
        values, _, _, _ = self.fixture()
        nodes = {'pivot1': NS(), 'pivot2': NS()}
        for angle in (0, -40):
            self.assertTrue(apply_barrel_pose(MATH, NS(node=nodes.get), values['barrels'], radians(angle), 'turret'))
            for barrel in values['barrels'][1:]:
                self.assertEqual(nodes[barrel['pivot_node']].localMatrix.translation, barrel['pivot_turret_local'])
        self.assertAlmostEqual(nodes['pivot1'].localMatrix.angle, radians(-20))
        self.assertAlmostEqual(nodes['pivot2'].localMatrix.angle, radians(-30))

    def test_attach_preserves_stock_angling_and_scopes_to_player(self):
        _, descriptor, paths, resources = self.fixture()
        nodes = {'pivot1': NS(), 'pivot2': NS()}
        vehicle = NS(id=1, typeDescriptor=descriptor, appearance=NS(compoundModel=NS(node=nodes.get)))
        calls = []
        turret = NS(publishServerGunAngles=lambda veh, rot: calls.append(veh.id) or 'stock')
        shooting = NS(_onVehicleShoot=lambda: None)
        handlers = {'vehicle_shoot': shooting._onVehicleShoot}
        server = NS(_handlers=handlers, register=handlers.__setitem__)
        args = (NS(player=lambda: NS(playerVehicleID=1)), MATH, resources, shooting, NS(), server, turret, 'turret')
        self.assertTrue(attach_runtime(*args))
        hook = turret.publishServerGunAngles
        self.assertTrue(attach_runtime(*args))
        self.assertIs(turret.publishServerGunAngles, hook)
        self.assertEqual(hook(NS(id=2), NS(gunPitch=0)), 'stock')
        self.assertEqual(paths, [])
        hook(vehicle, NS(gunPitch=radians(-40)))
        self.assertEqual(calls, [2, 1])
        self.assertAlmostEqual(nodes['pivot2'].localMatrix.angle, radians(10))
