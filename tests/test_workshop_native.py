import tempfile,unittest,struct
from pathlib import Path
import numpy as np
from tank_workshop.core import Scene
from tank_workshop.exporter import build_static_primitives,export_scene_candidate
from tank_workshop.native import read_sections,decode_static,import_static_model

class NativeTests(unittest.TestCase):
    def test_binary_readback(self):
        p=np.array([[0,0,0],[1,0,0],[0,1,0]],dtype=np.float32);uv=np.array([[0,0],[1,0],[0,1]],dtype=np.float32)
        raw=build_static_primitives(p,[[0,1,2]],uv,[[0,0,1]]*3);sec=read_sections(raw)
        q,n,t,i,groups=decode_static(sec['vertices'],sec['indices'])
        np.testing.assert_array_equal(q,p);np.testing.assert_array_equal(t,uv);np.testing.assert_array_equal(i,[[0,1,2]])
        self.assertEqual(groups,[(0,1,0,3)])
        with self.assertRaises(ValueError):read_sections(raw[:-3])
    def test_export_model_geometry_and_texture_readback(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);obj=root/'x.obj';obj.write_text('o hull\nv 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 0 1\nf 1/1 2/2 3/3\n')
            s=Scene();n=s.import_obj(obj)[0];n.position=[3,4,5];n.rotation=[0,45,0]
            expected=s.meshes[n.mesh_id].positions@s.world_matrix(n.uuid)[:3,:3].T+[3,4,5]
            report=export_scene_candidate(s,root/'candidate','RoundTrip')
            model=root/'candidate'/'staging'/'res'/(report['objects'][0]['resource']+'.model')
            q=Scene();nodes=import_static_model(q,model);mesh=q.meshes[nodes[0].mesh_id]
            np.testing.assert_allclose(mesh.positions,expected,atol=1e-6)
            np.testing.assert_array_equal(mesh.indices,[[0,1,2]])
            self.assertEqual(set(nodes[0].settings['material_maps']),{'am','normal','gmm','ao'})
            for path in nodes[0].settings['material_maps'].values():self.assertTrue(Path(path).is_file())
    def test_aligned_native_sections_and_nonzero_padding_rejected(self):
        entries=[('indices',b'123456'),('vertices',b'abcdefgh')];data=bytearray(struct.pack('<I',0x42A14E65));table=bytearray()
        for name,payload in entries:
            data.extend(payload);data.extend(b'\0'*((-len(data))%4));encoded=name.encode();table.extend(struct.pack('<I4II',len(payload),0,0,0,0,len(encoded)));table.extend(encoded);table.extend(b'\0'*((-len(table))%4))
        raw=bytes(data+table+struct.pack('<I',len(table)))
        self.assertEqual(read_sections(raw),dict(entries))
        corrupt=bytearray(raw);corrupt[10]=1
        with self.assertRaisesRegex(ValueError,'填充'):read_sections(corrupt)
    def test_caret_geometry_reference_resolves_without_decoding_name(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);obj=root/'x.obj';obj.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n');s=Scene();s.import_obj(obj)
            report=export_scene_candidate(s,root/'candidate','Caret')
            model=root/'candidate'/'staging'/'res'/(report['objects'][0]['resource']+'.model');visual=model.with_suffix('.visual_processed')
            text=visual.read_text();self.assertIn('<vertices>vertices</vertices>',text);visual.write_text(text.replace('<vertices>vertices</vertices>','<vertices>^vertices</vertices>'))
            q=Scene();self.assertTrue(import_static_model(q,model))
    def test_unsupported_vertices_explicit(self):
        raw=build_static_primitives([[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]],[[0,0],[1,0],[0,1]])
        sec=read_sections(raw);bad=b'BPVTxyznuviiiwwtb'.ljust(64,b'\0')+sec['vertices'][64:]
        with self.assertRaisesRegex(ValueError,'顶点类型'):decode_static(bad,sec['indices'])

if __name__=='__main__':unittest.main()
