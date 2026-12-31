"""Independent BPVT40 fixtures: reversed bone fields and rest-pose matrices."""
import struct,tempfile,unittest
from pathlib import Path
import numpy as np
from tank_workshop.native import decode_skinned_rest,import_static_model
from tank_workshop.core import Scene


def streams(bones=(0,1,0),weights=(255,0),positions=None):
    positions=positions or [(0,0,-4),(1,0,-4),(0,1,-4)]
    vertices=bytearray(b'BPVTxyznuviiiwwtb'.ljust(64,b'\0')+b'\0'*4+b'set3/xyznuviiiwwtbpc'.ljust(64,b'\0')+struct.pack('<I',3))
    for p in positions:
        row=bytearray(struct.pack('<3f4B2f',*p,127,127,254,0,0,0))
        row.extend(bytes([bones[2]*3,bones[1]*3,bones[0]*3,0,0,weights[1],weights[0],0]))
        row.extend(bytes([254,127,127,0,127,254,127,0]));assert len(row)==40;vertices.extend(row)
    indices=b'list'.ljust(64,b'\0')+struct.pack('<II3H4I',3,1,0,1,2,0,1,0,3)
    return bytes(vertices),indices


def container(v,i):
    data=bytearray(struct.pack('<I',0x42A14E65));table=bytearray()
    for name,raw in [('vertices',v),('indices',i)]:
        data.extend(raw);data.extend(b'\0'*((-len(data))%4));b=name.encode();table.extend(struct.pack('<I4II',len(raw),0,0,0,0,len(b)));table.extend(b);table.extend(b'\0'*((-len(table))%4))
    return bytes(data+table+struct.pack('<I',len(table)))


class SkinPreviewTests(unittest.TestCase):
    def test_reversed_fields_select_correct_bone_and_reflect_winding(self):
        v,i=streams(bones=(1,0,0));a=np.eye(4);b=np.diag([1,1,-1,1]);b[0,3]=7
        p,n,uv,tri,groups=decode_skinned_rest(v,i,[a,b])
        np.testing.assert_allclose(p,[[7,0,4],[8,0,4],[7,1,4]])
        np.testing.assert_allclose(n,[[0,0,-1]]*3);np.testing.assert_array_equal(tri,[[0,1,2]])
        self.assertEqual(groups,[(0,1,0,3)])
    def test_two_bone_weighted_translation(self):
        v,i=streams(weights=(170,85));a=np.eye(4);b=np.eye(4);b[0,3]=9
        p,*_=decode_skinned_rest(v,i,[a,b]);np.testing.assert_allclose(p[:,0],[3,4,3])
    def test_third_implicit_weight(self):
        v,i=streams(bones=(0,1,2),weights=(0,0));palette=np.repeat(np.eye(4)[None],3,axis=0);palette[2,1,3]=5
        p,*_=decode_skinned_rest(v,i,palette);np.testing.assert_allclose(p[:,1],[5,5,6])
    def test_malformed_skin_rejected(self):
        v,i=streams(bones=(2,0,0))
        with self.assertRaisesRegex(ValueError,'索引'):decode_skinned_rest(v,i,[np.eye(4)])
        v,i=streams(weights=(200,100))
        with self.assertRaisesRegex(ValueError,'权重'):decode_skinned_rest(v,i,[np.eye(4)]*2)
        v,i=streams()
        with self.assertRaisesRegex(ValueError,'段长度'):decode_skinned_rest(v[:-1],i,[np.eye(4)]*2)
    def test_visual_hierarchy_accumulates_blendbone_without_double_pivot(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'gun.model').write_text('<root><nodefullVisual>gun</nodefullVisual></root>')
            (root/'gun.visual_processed').write_text('<root><node><identifier>Scene</identifier><node><identifier>G</identifier><transform>1 0 0 0 1 0 0 0 1 0 0 3</transform><node><identifier>G_BlendBone</identifier><transform>1 0 0 0 1 0 0 0 -1 0 0 -3</transform></node></node></node><renderSet><treatAsWorldSpaceObject>true</treatAsWorldSpaceObject><node>G_BlendBone</node><geometry><vertices>^vertices</vertices><primitive>indices</primitive><primitiveGroup>0</primitiveGroup></geometry></renderSet></root>')
            v,i=streams(bones=(0,0,0));(root/'gun.primitives_processed').write_bytes(container(v,i));scene=Scene();nodes=import_static_model(scene,root/'gun.model')
            self.assertEqual(len(nodes),1);self.assertEqual(nodes[0].settings['native_preview_type'],'skinned_rest_mesh')
            np.testing.assert_allclose(scene.meshes[nodes[0].mesh_id].positions[:,2],4)

if __name__=='__main__':unittest.main()
