"""Read back the actual native J-5 artifact, not just scene metadata."""
import unittest
from pathlib import Path
import json
import zipfile
import numpy as np
from tank_workshop.core import Scene
from tank_workshop.j5_ground_build import wheel_specs,verify_build,NAME,HOST,CHINA
from tank_workshop.native import parse_xml

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/'artifacts/J5_ground_05'
PROJECT=ROOT/'模组工程/固定翼/J-5-中系十级TD走地鸡.wotproj'

@unittest.skipUnless((BUILD/'j5_ground_build.json').is_file(),'Native build fixture not available')
class J5GroundNativeTests(unittest.TestCase):
    def setUp(self):
        self.scene=Scene.load(PROJECT)
        self.report=json.loads((BUILD/'j5_ground_build.json').read_text(encoding='utf-8'))
        self.package=Path(self.report['package']['path'])

    def test_package_registration_preserves_helicopter_and_registers_new_chinese_tier_x_td(self):
        self.assertEqual(HOST,'Ch38_WZ113G_FT')
        with zipfile.ZipFile(self.package) as z:
            root=parse_xml(z.read('res/'+CHINA+'list.xml'),item_defs=True)
            own=root.find(NAME);self.assertEqual(own.findtext('level'),'10')
            tags=own.findtext('tags').split();self.assertIn('AT-SPG',tags);self.assertIn('wheeledVehicle',tags)
            self.assertIsNotNone(root.find('Ch_Z10ME'))
            ids=[n.findtext('id') for n in root if n.find('id') is not None]
            self.assertEqual(len(ids),len(set(ids)))
            self.assertFalse(any(n.endswith(('.py','.pyc')) for n in z.namelist()))
            self.assertIsNone(z.testzip())

    def test_four_wheels_have_real_geometry_and_four_contacts(self):
        wheels=wheel_specs(self.scene)
        proof=verify_build(BUILD/'staging/res',self.scene,wheels)
        self.assertEqual(proof['unique_contacts'],4)
        with zipfile.ZipFile(self.package) as z:
            path='res/vehicles/chinese/'+NAME+'/normal/lod0/Chassis.visual_processed'
            visual=parse_xml(z.read(path))
            renders={r.findtext('node') for r in visual.findall('renderSet')}
            self.assertTrue({'WD_L0','WD_R0','WD_L1','WD_R1'}<=renders)
            for label,_,_,_,_ in wheels:
                self.assertIsNotNone(next((n for n in visual.iter('node') if n.findtext('identifier')==label),None))
            paths=z.namelist()
            self.assertEqual(sum(p.endswith('/Chassis.visual_processed') for p in paths),1)

    def test_weapon_limits_muzzle_and_no_flight(self):
        proof=verify_build(BUILD/'staging/res',self.scene,wheel_specs(self.scene))
        self.assertEqual(proof['yaw_degrees'],[0.,0.]);self.assertEqual(proof['pitch_degrees'],[0.,0.])
        np.testing.assert_allclose(proof['muzzle_world'],[-.31414586413192636,-.6246105425624235,3.969416322749996],atol=1e-12)
        self.assertFalse(proof['flight_runtime'])
        self.assertEqual(self.report['host'],HOST)

if __name__=='__main__':unittest.main()
