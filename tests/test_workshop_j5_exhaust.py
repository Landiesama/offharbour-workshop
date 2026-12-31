import copy
import unittest
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop.j5_exhaust import patch, matrix, NODE

class ExhaustPatchTests(unittest.TestCase):
    def test_preserves_visual_xml_and_sets_proper_rear_basis(self):
        raw = b'<root><node><identifier>Scene Root</identifier><transform>1 0 0 0 1 0 0 0 1 2 3 4</transform><node><identifier>HP_j5gear_h0</identifier><transform>1 0 0 0 1 0 0 0 1 0 0 0</transform></node></node><renderSet><node>HP_j5gear_h0</node><geometry><primitiveGroup>7<material><identifier>glass</identifier></material></primitiveGroup></geometry></renderSet></root>'
        vehicle = b'<v><hull><exhaust><pixie>diesel_large</pixie><nodes>HP_Track_Exhaus_1 HP_Track_Exhaus_2</nodes></exhaust></hull><chassis><c><hullPosition>0 1.38762838 0</hullPosition></c></chassis></v>'
        position = [0, -.00046, -4.11114]
        visual, result, desired = patch(raw, vehicle, position)
        root = visual.find('node')
        node = root.findall('node')[-1]
        self.assertEqual(node.findtext('identifier'), NODE)
        actual = matrix(root) @ matrix(node)
        np.testing.assert_allclose(actual[:3,3], position, atol=1e-10)
        np.testing.assert_allclose(actual[:3,:3] @ [0,0,1], [0,0,-1])
        self.assertAlmostEqual(np.linalg.det(actual[:3,:3]), 1)
        root.remove(node)
        self.assertEqual(ET.tostring(visual), ET.tostring(ET.fromstring(raw)))
        self.assertEqual(result.findtext('hull/exhaust/nodes'), NODE)
        self.assertEqual(result.findtext('hull/exhaust/pixie'), 'diesel_large')
        result.find('hull/exhaust/nodes').text = ET.fromstring(vehicle).findtext('hull/exhaust/nodes')
        self.assertEqual(ET.tostring(result), ET.tostring(ET.fromstring(vehicle)))

    def test_existing_node_rejected(self):
        visual = ('<root><node><identifier>%s</identifier></node></root>' % NODE).encode()
        with self.assertRaises(ValueError):
            patch(visual, b'<v/>', [0,0,0])

if __name__ == '__main__':
    unittest.main()
