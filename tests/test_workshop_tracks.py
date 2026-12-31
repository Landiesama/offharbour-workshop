import tempfile,unittest,json
from pathlib import Path
import numpy as np
from PIL import Image
from tank_workshop.tracks import build_track_material,assign_material_names,LEFT,RIGHT,FX,ALPHA_REFERENCE
from tank_workshop.core import Scene

class TrackTests(unittest.TestCase):
    def sources(self,root):
        paths={}
        Image.new('RGB',(4,2),(10,20,30)).save(root/'c.png');paths['color']=str(root/'c.png')
        Image.new('L',(4,2),40).save(root/'mask.png');paths['mask']=str(root/'mask.png')
        normal=np.zeros((2,4,3),np.uint8);normal[:]=[200,50,7]
        Image.fromarray(normal,'RGB').save(root/'n.png');paths['normal']=str(root/'n.png')
        Image.new('L',(4,2),90).save(root/'ao.png');paths['ao']=str(root/'ao.png')
        return paths
    def test_channel_mapping_matches_archive(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=self.sources(root)
            report=build_track_material(paths,root/'out')
            with Image.open(report['files']['am']) as im:am=np.array(im.convert('RGBA'))
            self.assertLessEqual(int(np.abs(am[0,0].astype(int)-np.array((10,20,30,255))).max()),4)
            with Image.open(report['files']['anm']) as im:anm=np.array(im.convert('RGBA'))
            self.assertLessEqual(int(np.abs(anm[0,0].astype(int)-np.array((40,205,0,200))).max()),4)
            with Image.open(report['files']['ao']) as im:ao=np.array(im.convert('RGBA'))
            self.assertLessEqual(int(np.abs(ao[0,0].astype(int)-np.array((0,90,0,255))).max()),4)
            with Image.open(report['files']['gmm']) as im:gmm=np.array(im.convert('RGBA'))
            self.assertLessEqual(int(np.abs(gmm[0,0].astype(int)-np.array((96,128,0,255))).max()),4)
            self.assertEqual(report['alpha_reference'],ALPHA_REFERENCE);self.assertEqual(report['fx'],FX)
            self.assertTrue(report['mipmaps']);self.assertFalse(report['runtime_capture'])
    def test_defaults_when_mask_and_ao_absent(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=self.sources(root)
            report=build_track_material({'color':paths['color'],'normal':paths['normal']},root/'out2')
            with Image.open(report['files']['anm']) as im:anm=np.array(im.convert('RGBA'))
            self.assertEqual(int(anm[0,0,0]),255)
            with Image.open(report['files']['ao']) as im:ao=np.array(im.convert('RGBA'))
            self.assertEqual(int(ao[0,0,1]),255)
    def test_rejects_missing_color_and_nonempty_output(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=self.sources(root)
            with self.assertRaisesRegex(ValueError,'color'):build_track_material({'normal':paths['normal']},root/'o1')
            target=root/'o2';target.mkdir();(target/'x.txt').write_text('x')
            with self.assertRaisesRegex(ValueError,'空目录'):build_track_material(paths,target)
            with self.assertRaises(ValueError):build_track_material({'color':str(root/'none.png')},root/'o3')
    def test_material_names_follow_side(self):
        s=Scene();a=s.add_empty('tl');a.role='track_left';b=s.add_empty('tr');b.role='track_right'
        assigned=dict((name,material) for name,material in assign_material_names(s))
        self.assertEqual(assigned['tl'],LEFT);self.assertEqual(assigned['tr'],RIGHT)
        self.assertEqual(s.nodes[a.uuid].settings['track_material'],LEFT)
        with self.assertRaises(ValueError):assign_material_names(Scene())

if __name__=='__main__':unittest.main()
