import unittest
from pathlib import Path
import xml.etree.ElementTree as ET
from tank_workshop.core import Scene
from tank_workshop.j5_canopy import canopy_groups,patch_visual,glass_material
ROOT=Path(__file__).resolve().parents[1]

class J5CanopyTests(unittest.TestCase):
    def test_source_opacity_selects_only_two_canopy_groups(self):
        scene=Scene.load(ROOT/'模组工程/固定翼/J-5-中系十级TD走地鸡.wotproj')
        self.assertEqual(canopy_groups(scene),[10,12])

    def test_fix_preserves_other_materials_and_is_idempotent(self):
        raw=(ROOT/'artifacts/J5_ground_05/staging/res/vehicles/chinese/Ch_J5Ground/normal/lod0/Hull.visual_processed').read_bytes()
        fixed=patch_visual(raw,[10,12]);self.assertEqual(fixed,patch_visual(fixed,[10,12]))
        a=ET.fromstring(raw);b=ET.fromstring(fixed)
        for old,new in zip(a.findall('.//primitiveGroup'),b.findall('.//primitiveGroup')):
            if int(old.text.strip()) in (10,12):self.assertEqual(new.findtext('material/fx'),'shaders/std_effects/PBS_glass.fx')
            else:self.assertEqual(ET.tostring(old),ET.tostring(new))

    def test_glass_shader_and_properties_match_proven_helicopter_fix(self):
        path=ROOT/'artifacts/Z10ME_canopy_06/staging/res/vehicles/chinese/Ch_Z10ME/normal/lod0/Hull.visual_processed'
        ref=next(g.find('material') for g in ET.parse(path).getroot().findall('.//primitiveGroup') if g.text.strip()=='5')
        new=glass_material(10)
        self.assertEqual(ref.findtext('fx'),new.findtext('fx'))
        self.assertEqual([ET.tostring(p).replace(b'\n',b'').replace(b'\t',b'') for p in ref.findall('property')],[ET.tostring(p) for p in new.findall('property')])

if __name__=='__main__':unittest.main()
