"""Turretless assembly: invisible turret node carries the gun."""
import unittest

from tank_workshop.core import Scene
from tank_workshop.hidden_turret import (attach_hidden_turret, gun_mount,
                                         hidden_turret_offset, hull_turret_ring)

HULL_XML = '<root><hull><turretPositions><turret>0 0.715476 0.6685</turret></turretPositions></hull></root>'
GUN_XML = ('<root><turrets0><Turret_01><gunPosition>0 0.20942 0.8174</gunPosition></Turret_01>'
           '</turrets0></root>')


class Sources:
    def __init__(self, files):
        self.files = dict(files)

    def xml(self, path, packed=False):
        try:
            return __import__('tank_workshop.native', fromlist=['parse_xml']).parse_xml(self.files[path])
        except KeyError:
            raise FileNotFoundError(path)


def sources():
    return Sources({'scripts/item_defs/vehicles/ussr/Hull_Car.xml': HULL_XML.encode(),
                    'scripts/item_defs/vehicles/ussr/Gun_Car.xml': GUN_XML.encode()})


HULL = {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'hull', 'label': 'Hull',
        'model': 'vehicles/russian/Hull_Car/normal/lod0/Hull.model'}
GUN = {'nation': 'ussr', 'vehicle': 'Gun_Car', 'role': 'gun', 'label': 'Turret_01',
       'model': 'vehicles/russian/Gun_Car/normal/lod0/Gun_01.model'}


class HiddenTurretTests(unittest.TestCase):
    def test_ring_and_gun_offsets_come_from_source_xml(self):
        s = sources()
        self.assertEqual(hull_turret_ring(s, HULL), [0.0, 0.715476, 0.6685])
        self.assertEqual(gun_mount(s, GUN), [0.0, 0.20942, 0.8174])
        offsets = hidden_turret_offset(s, HULL, GUN)
        self.assertEqual(offsets['turret_position'], [0.0, 0.715476, 0.6685])
        self.assertEqual(offsets['gun_local'], [0.0, 0.20942, 0.8174])

    def test_missing_sources_degrade_to_origin(self):
        empty = Sources({})
        self.assertEqual(hull_turret_ring(empty, HULL), [0.0, 0.0, 0.0])
        self.assertEqual(gun_mount(empty, GUN), [0.0, 0.0, 0.0])

    def test_hidden_turret_parents_the_gun_at_the_ring(self):
        scene = Scene()
        hull = scene.add_empty('Hull')
        gun_a = scene.add_empty('Gun_A')
        gun_b = scene.add_empty('Gun_B')
        for node in (gun_a, gun_b):
            scene.reparent(node.uuid, hull.uuid, keep_world=False)
        turret = attach_hidden_turret(scene, [gun_a, gun_b], [0.0, 0.715476, 0.6685])
        self.assertTrue(turret.settings['hidden_turret'])
        self.assertEqual(turret.role, 'turret')
        self.assertEqual(turret.position, [0.0, 0.715476, 0.6685])
        self.assertEqual(gun_a.parent, turret.uuid)
        self.assertEqual(gun_b.parent, turret.uuid)
        self.assertEqual(turret.parent, hull.uuid)

    def test_gun_world_matrix_is_ring_plus_local(self):
        scene = Scene()
        hull = scene.add_empty('Hull')
        gun = scene.add_empty('Gun')
        scene.reparent(gun.uuid, hull.uuid, keep_world=False)
        gun.position = [0.0, 0.20942, 0.8174]
        turret = attach_hidden_turret(scene, [gun], [0.0, 0.715476, 0.6685])
        world = scene.world_matrix(gun.uuid)
        self.assertAlmostEqual(world[1, 3], 0.715476 + 0.20942, places=6)
        self.assertAlmostEqual(world[2, 3], 0.6685 + 0.8174, places=6)
        self.assertEqual(scene.world_matrix(turret.uuid)[1, 3], 0.715476)

    def test_split_parents_and_empty_gun_rejected(self):
        scene = Scene()
        p1, p2 = scene.add_empty('P1'), scene.add_empty('P2')
        a, b = scene.add_empty('A'), scene.add_empty('B')
        scene.reparent(a.uuid, p1.uuid, keep_world=False)
        scene.reparent(b.uuid, p2.uuid, keep_world=False)
        with self.assertRaisesRegex(ValueError, '没有主炮'):
            attach_hidden_turret(scene, [], [0, 0, 0])
        with self.assertRaisesRegex(ValueError, '不同父级'):
            attach_hidden_turret(scene, [a, b], [0, 0, 0])


if __name__ == '__main__':
    unittest.main()
