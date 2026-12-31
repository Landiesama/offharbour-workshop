import unittest,tempfile,struct,zipfile
from pathlib import Path
import numpy as np
from tank_workshop.exporter import build_static_primitives,pack_wotmod,export_scene_candidate
from tank_workshop.core import Scene

class ExportTests(unittest.TestCase):
    def test_static_binary_tangent_and_sections(self):
        p=[[0,0,0],[1,0,0],[0,1,0]];uv=[[0,0],[1,0],[0,1]]
        b=build_static_primitives(p,[[0,1,2]],uv,[[0,0,1]]*3)
        self.assertEqual(struct.unpack_from('<I',b)[0],0x42A14E65)
        self.assertEqual(struct.unpack_from('<I',b,4+132)[0],3)
        record=4+136
        self.assertEqual(struct.unpack_from('<4B',b,record+12),(127,127,255,0))
        self.assertEqual(struct.unpack_from('<4B',b,record+24),(255,127,127,0))
        self.assertEqual(struct.unpack_from('<4B',b,record+28),(127,255,127,0))
        section=4+136+3*32
        self.assertEqual(b[section:section+4],b'list')
        self.assertEqual(struct.unpack_from('<3H',b,section+72),(2,1,0))
        table_len=struct.unpack_from('<I',b,len(b)-4)[0];table=b[-4-table_len:-4]
        self.assertEqual(struct.unpack_from('<I',table)[0],136+96)
    def test_normal_sign_trial_changes_only_normal_three_bytes(self):
        p=[[0,0,0],[1,0,0],[0,1,0]];tri=[[0,1,2]];uv=[[0,0],[1,0],[0,1]]
        a=build_static_primitives(p,tri,uv,[[0,0,1]]*3)
        b=build_static_primitives(p,tri,uv,[[0,0,1]]*3,normal_sign=-1)
        allowed={4+136+i*32+12+j for i in range(3) for j in range(3)}
        differences={i for i,(x,y) in enumerate(zip(a,b)) if x!=y}
        self.assertTrue(differences);self.assertTrue(differences<=allowed);self.assertEqual(len(a),len(b))
        for i in range(3):
            self.assertEqual(struct.unpack_from('<4B',b,4+136+i*32+12),(127,127,0,0))
        with self.assertRaises(ValueError):build_static_primitives(p,tri,uv,normal_sign=0)
    def test_package_and_py2_validation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);stage=root/'stage';(stage/'res'/'a').mkdir(parents=True);(stage/'res'/'a'/'x.txt').write_text('sample')
            result=pack_wotmod(stage,root/'sample.wotmod',watermark=True);self.assertEqual(result['files'],1)
            from tank_workshop.watermark import CYBER_WATERMARK
            with zipfile.ZipFile(result['path']) as z:
                self.assertIn('res/a/',z.namelist());self.assertEqual(z.read('res/a/x.txt'),b'sample')
                self.assertIn(CYBER_WATERMARK,z.read('meta.xml').decode('utf-8'))
                self.assertTrue(all(i.compress_type==zipfile.ZIP_STORED for i in z.infolist()))
            (stage/'res'/'bad.pyc').write_bytes(b'bad!')
            with self.assertRaises(ValueError):pack_wotmod(stage,root/'bad.wotmod')
    def test_resource_candidate(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);obj=root/'triangle.obj';obj.write_text('o hull\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
            scene=Scene();scene.import_obj(obj);result=export_scene_candidate(scene,root/'candidate','TestCandidate')
            self.assertFalse(result['vehicle_registered']);self.assertEqual(len(result['objects']),1)
            from tank_workshop.watermark import package_has_watermark
            with zipfile.ZipFile(result['package']['path']) as z:self.assertIsNone(z.testzip())
            self.assertFalse(package_has_watermark(result['package']['path']))

if __name__=='__main__':unittest.main()
