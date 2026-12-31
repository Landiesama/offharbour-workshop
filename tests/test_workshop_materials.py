import tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from tank_workshop.materials import convert_normal_array,convert_material,inspect_texture
from tank_workshop.core import Scene
from tank_workshop.dds import inspect_dds

class MaterialTests(unittest.TestCase):
    def test_anm_conversion_preserves_shader_xy_and_explicit_flip(self):
        rgb=np.array([[[0,64,255,255],[255,192,0,128]]],dtype=np.uint8)
        anm=convert_normal_array(rgb,'rgb')
        np.testing.assert_array_equal(anm[:,:,3],rgb[:,:,0]);np.testing.assert_array_equal(anm[:,:,1],rgb[:,:,1])
        np.testing.assert_array_equal(convert_normal_array(anm,'anm'),anm)
        legacy=rgb.copy();legacy[:,:,1]=rgb[:,:,0];legacy[:,:,3]=rgb[:,:,1]
        np.testing.assert_array_equal(convert_normal_array(legacy,'ga'),anm)
        flipped=convert_normal_array(rgb,'rgb',True);np.testing.assert_array_equal(flipped[:,:,1],255-rgb[:,:,1])
        np.testing.assert_array_equal(flipped[:,:,3],rgb[:,:,0])
    def test_dds_pixels_and_ao_mapping(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);raw=np.zeros((4,4,4),dtype=np.uint8);raw[:]=[31,78,191,125]
            src=root/'src.png';Image.fromarray(raw).save(src)
            report=convert_material({'normal':str(src),'ao':str(src),'am':str(src)},root/'out',ao_channel='R',roughness=.25,metallic=.75)
            for slot,expected in [('normal',(255,78,0,31)),('ao',(0,31,0,255)),('gmm',(191,191,0,255))]:
                with Image.open(report['files'][slot]) as im:pixel=np.array(im.convert('RGBA'))[0,0].astype(int)
                self.assertLessEqual(int(np.abs(pixel-np.array(expected)).max()),4,slot)
                header=inspect_dds(report['files'][slot]);self.assertTrue(header['complete_mip_chain']);self.assertEqual(header['mip_count'],3)
            self.assertEqual(inspect_texture(src)['channels']['R']['mean'],31)
            self.assertEqual(report['normal_encoding'],'anm')
    def test_rough_nonmetal_does_not_become_metal(self):
        with tempfile.TemporaryDirectory() as d:
            result=convert_material({},Path(d)/'out',roughness=.8,metallic=0)
            with Image.open(result['files']['gmm']) as im:p=np.array(im.convert('RGBA'))[0,0].astype(int)
            self.assertLessEqual(abs(int(p[0])-51),4);self.assertEqual(p[1],0);self.assertEqual(p[2],0)
    def test_cutout_alpha_is_written_to_shader_normal_r(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a=np.full((4,4,4),255,np.uint8);a[:2,:,3]=0;src=root/'cutout.png';Image.fromarray(a).save(src)
            report=convert_material({'am':str(src)},root/'out',alpha_test=True)
            with Image.open(report['files']['normal']) as im:normal=np.array(im.convert('RGBA'))
            self.assertTrue((normal[:2,:,0]==0).all());self.assertTrue((normal[2:,:,0]==255).all())
            self.assertEqual(inspect_dds(report['files']['normal'])['compression'],'DXT5')
    def test_all_texture_slots_survive_project_save(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'map.png';Image.new('RGBA',(4,4),(40,80,120,255)).save(source)
            s=Scene();n=s.add_empty('material');n.settings['material_maps']={'normal':str(source),'ao':str(source)}
            path=root/'saved.wotproj';s.save(path);q=Scene.load(path)
            for p in q.nodes[n.uuid].settings['material_maps'].values():self.assertTrue(Path(p).is_file());self.assertNotEqual(str(source),p)
    def test_missing_source_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):convert_material({'normal':'not_a_real_image.png'},Path(d)/'out')

if __name__=='__main__':unittest.main()
