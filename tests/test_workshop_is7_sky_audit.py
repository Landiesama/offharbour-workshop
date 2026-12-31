"""Sky audit must catch mesh-only lifts and preserve arbitrary source edits."""
import unittest
from tank_workshop.core import Scene
from tank_workshop.is7_sky_gui_audit import capture_nodes, assert_preserved_coordinates


class SkyCoordinateAuditTests(unittest.TestCase):
    def fixture(self):
        scene = Scene()
        hull = scene.add_empty('hull'); hull.role = 'hull'; hull.position = [0, .896721, 0]
        turret = scene.add_empty('turret', hull.uuid); turret.role = 'turret'; turret.position = [0, .715476, .6685]
        gun = scene.add_empty('gun', turret.uuid); gun.role = 'gun'; gun.position = [0, .20942, .8174]
        mesh = scene.add_empty('source gun mesh', gun.uuid); mesh.position = [0, 0, -.9675709526678113]
        return scene, turret, mesh

    def test_parent_lift_preserves_existing_gun_offset(self):
        scene, turret, mesh = self.fixture()
        before = capture_nodes(scene)
        turret.position[1] += 8
        report = assert_preserved_coordinates(before, capture_nodes(scene), turret.uuid)
        self.assertIn(mesh.uuid, report['turret_subtree_moved_y8'])
        self.assertEqual(mesh.position[2], -.9675709526678113)
        self.assertEqual(len(report['non_turret_unchanged']), 1)

    def test_mesh_only_lift_rejected(self):
        scene, turret, mesh = self.fixture()
        before = capture_nodes(scene)
        mesh.position[1] += 8
        with self.assertRaises(AssertionError):
            assert_preserved_coordinates(before, capture_nodes(scene), turret.uuid)


if __name__ == '__main__':
    unittest.main()
