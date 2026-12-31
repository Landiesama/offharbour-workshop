"""Hermetic TAG0 fixtures plus optional read-only original-client regressions."""
from pathlib import Path
import hashlib
import math
import struct
import unittest

import numpy as np

from tank_workshop.havok import sections
from tank_workshop.havok_mesh import TagMeshReader
from tank_workshop.havok_transform import transform_havok, HavokTransformError


def _packed(n):
    if n < 128:
        return bytes([n])
    if n < 16384:
        return bytes([0x80 | (n >> 8), n & 255])
    if n < 2097152:
        return bytes([0xc0 | (n >> 16), (n >> 8) & 255, n & 255])
    raise ValueError(n)


def _section(tag, data, leaf=True):
    return struct.pack('>I', len(data)+8+(0x40000000 if leaf else 0))+tag.encode()+data


def _fixture(*, unsupported_second=False, bad_section_size=False, alias=False,
             rotation=False, shared_only=False):
    # TYPE sizes and offsets are intentionally explicit; no dependency on native
    # binaries or the transform module's private parser/patch implementation.
    types = [None]
    def t(name, size, fields=(), parent=0):
        types.append((name, size, fields, parent))
        return len(types)-1
    char=t('char',1); ptr=t('T*',4); variant=t('hkRefVariant',4,[('ptr',0,ptr)])
    refptr=t('hkRefPtr',4,[('ptr',0,ptr)]); arr=t('hkArray',4)
    root=t('hkRootLevelContainer',4,[('namedVariants',0,arr)])
    named=t('hkRootLevelContainer::NamedVariant',12,[('name',0,ptr),('className',4,ptr),('variant',8,variant)])
    container=t('hkMemoryResourceContainer',12,[('name',0,ptr),('resourceHandles',4,arr),('children',8,arr)])
    handle=t('hkMemoryResourceHandle',12,[('variant',0,variant),('name',4,ptr),('references',8,arr)])
    system=t('hknpPhysicsSystemData',56,[('bodyCinfos',8,arr)])
    real=t('float',4); vec=t('hkVector4',16); quat=t('hkQuaternion',16)
    u16=t('hkUint16',2); u8=t('hkUint8',1)
    body=t('hknpPhysicsSystemData::ExtendedBodyCinfo',160,[('shape',0,ptr),('materialId',16,u16),('name',20,ptr),('position',48,vec),('orientation',64,quat)])
    u32=t('hkUint32',4)
    shape=t('hknpCompressedMeshShape',52,[('data',28,ptr),('numTriangles',40,u32),('numConvexShapes',44,u32),('externShapes',48,arr),('convexRadius',8,real),('properties',20,ptr)])
    aabb=t('hkAabb',32,[('min',0,vec),('max',16,vec)])
    base=t('hkcdStaticMeshTree::Base',80,[('domain',16,aabb),('sections',64,arr),('primitives',68,arr),('sharedVerticesIndex',72,arr)])
    tree=t('hknpCompressedMeshShapeTree',96,parent=base)
    simd=t('hkcdSimdTree',8,[('nodes',0,arr)])
    data_type=t('hknpCompressedMeshShapeData',128,[('meshTree',0,tree),('simdTree',96,simd),('hasSimdTree',116,u8)])
    codec=t('T[N]',24)
    sec_type=t('hkcdStaticMeshTree::Section',95 if bad_section_size else 96,[('domain',16,aabb),('codecParms',48,codec),('numPackedVertices',88,u8),('numPrimitives',89,u8)])
    node=t('hkcdSimdTree::Node',128,[(n,k*16,vec) for k,n in enumerate(('lx','hx','ly','hy','lz','hz'))]+[('data',96,vec),('isLeaf',112,u8)])
    primitive=t('hkcdStaticMeshTree::Primitive',4); u64=t('hkUint64',8)
    flags=t('HKBodyFlagsData',48,[('minBounds_',16,vec),('maxBounds_',32,vec)])
    compound=t('hknpCompoundShape',128)
    names=[]; fields=[]
    def string_id(values, value):
        if value not in values:values.append(value)
        return values.index(value)
    for name,_,fs,_ in types[1:]:
        string_id(names,name)
        for name,_,_ in fs:string_id(fields,name)
    tna=_packed(len(types))
    tbdy=b''
    for i,(name,size,fs,parent) in enumerate(types[1:],1):
        tna+=_packed(names.index(name))+_packed(0)
        tbdy+=_packed(i)+_packed(parent)+_packed(8|32)+_packed(size)+_packed(4)+_packed(len(fs))
        for field,off,ti in fs:
            tbdy+=_packed(fields.index(field))+_packed(0)+_packed(off)+_packed(ti)
    def blob(size):return bytearray(size)
    def put(b,off,fmt,*vals):struct.pack_into('<'+fmt,b,off,*vals)
    bodies=blob(320 if unsupported_second else 160)
    put(bodies,0,'I',14);put(bodies,20,'I',15);put(bodies,48,'3f',.2,.3,.4)
    q=(0.,0.,math.sin(math.pi/4),math.cos(math.pi/4)) if rotation else (0.,0.,0.,1.)
    put(bodies,64,'4f',*q)
    if unsupported_second:
        put(bodies,160,'I',21);put(bodies,180,'I',15);put(bodies,224,'4f',0,0,0,1)
    sh=blob(52);put(sh,8,'f',.01);put(sh,28,'I',16);put(sh,40,'I',1)
    md=blob(128);put(md,16,'3f',0,0,0);put(md,32,'3f',1,1,0)
    put(md,64,'6I',17,18,22 if shared_only else 0,0 if shared_only else 19,23 if shared_only else 0,0)
    put(md,96,'I',20);md[116]=1
    sec=blob(96);put(sec,16,'3f',0,0,0);put(sec,32,'3f',1,1,0)
    if shared_only:
        put(sec,48,'3f',3.40282e38,3.40282e38,3.40282e38);put(sec,60,'3f',-math.inf,-math.inf,-math.inf)
    else:put(sec,60,'3f',1/2047,1/2047,1/1023)
    sec[88]=0 if shared_only else 3;sec[89]=1
    nd=blob(128)
    for k in range(3):
        put(nd,k*32,'4f',0,math.inf,3.40282e38,0)
        put(nd,k*32+16,'4f',1,-math.inf,3.40282e38,0)
    fl=blob(48);put(fl,16,'3f',0,0,0);put(fl,32,'3f',1,1,0)
    items=[None, (root,1,struct.pack('<I',2)),(named,1,struct.pack('<III',3,4,5)),
        (char,8,b'default\0'),(char,20,b'hkResourceContainer\0'),
        (container,1,struct.pack('<III',3,6,0)),(refptr,2,struct.pack('<II',7,8)),
        (handle,1,struct.pack('<III',9,10,0)),(handle,1,struct.pack('<III',11,12,0)),
        (system,1,struct.pack('<II',0,0)+struct.pack('<I',13)+bytes(44)),
        (char,len(b'Collision Physics Data\0'),b'Collision Physics Data\0'),
        (flags,1,fl),(char,len(b'HKBodyFlagsData\0'),b'HKBodyFlagsData\0'),
        (body,2 if unsupported_second else 1,bodies),(shape,1,sh),
        (char,len(b's_armor_1\0'),b's_armor_1\0'),(data_type,1,md),
        (sec_type,1,sec),(primitive,1,bytes([0,1,2,2])),
        (u32,3,struct.pack('<3I',0,2047,2047<<11)),(node,1,nd)]
    if unsupported_second:items.append((compound,1,bytes(128)))
    elif alias:items.append((shape,1,sh))
    else:
        opaque=bytearray(md);put(opaque,64,'I',0);put(opaque,96,'I',0);opaque[116]=0
        items.append((data_type,1,opaque))
    # The optional shared-only geometry is encoded in domain-normalized 21/21/22 bits.
    if shared_only:
        items.extend([(u16,3,struct.pack('<3H',0,1,2)),(u64,3,struct.pack('<3Q',0,2097151,2097151<<21))])
    payload=bytearray();index=bytearray(12)
    for ti,count,b in items[1:]:
        payload.extend(bytes((-len(payload))%16));off=len(payload);payload.extend(b)
        # Fixture char counts must reflect exact bytes, independently of metadata.
        if ti==char:count=len(b)
        index.extend(struct.pack('<III',ti,off,count))
    type_section=_section('TYPE',_section('TST1',b'\0'.join(x.encode() for x in names)+b'\0')+_section('TNA1',tna)+_section('FST1',b'\0'.join(x.encode() for x in fields)+b'\0')+_section('TBDY',tbdy),False)
    return _section('TAG0',_section('SDKV',b'20200200')+_section('DATA',bytes(payload))+type_section+_section('INDX',_section('ITEM',bytes(index)),False),False)


class TransformTests(unittest.TestCase):
    def test_argument_validation(self):
        for value in (0,-1,float('nan'),float('inf'),True,(1,1,1),'1'):
            with self.subTest(scale=value),self.assertRaises(ValueError):transform_havok(b'',value)
        for value in ((),(1,2),(1,2,3,4),(1,float('inf'),0),(True,0,0),'123',None):
            with self.subTest(translation=value),self.assertRaises(ValueError):transform_havok(b'',translation=value)
        with self.assertRaises(ValueError):transform_havok('not bytes')
        with self.assertRaises(HavokTransformError):transform_havok(b'not havok')

    def test_fixture_and_noop_byte_exact(self):
        raw=_fixture();out,r=transform_havok(raw)
        self.assertEqual(raw,out);self.assertTrue(r['exportable'])
        self.assertEqual(r['changed_bytes'],0);self.assertFalse(r['supports_rotation'])
        self.assertFalse(r['runtime_verified']);self.assertFalse(r['full_resource_scaled'])

    def test_mutable_input_is_not_mutated_and_world_affine_verified(self):
        source=bytearray(_fixture(rotation=True));original=bytes(source)
        out,r=transform_havok(source,1.25,(.125,-.2,.3))
        self.assertEqual(bytes(source),original);self.assertNotEqual(out,original)
        self.assertEqual(len(out),len(source));self.assertTrue(r['collision_coverage_complete'])
        self.assertLess(r['max_world_error_m'],1e-5)
        self.assertTrue(r['indices_and_ids_equal']);self.assertTrue(r['item_table_equal'])
        self.assertEqual(TagMeshReader(original).types,TagMeshReader(out).types)
        allowed={i for p in r['changes'] for i in range(p['offset'],p['offset']+4)}
        for i,(a,b) in enumerate(zip(original,out)):
            if i not in allowed:self.assertEqual(a,b)
        restored=bytearray(out)
        for p in r['changes']:restored[p['offset']:p['offset']+4]=bytes.fromhex(p['old_hex'])
        self.assertEqual(bytes(restored),original)
        self.assertTrue(r['rollback_original_bytes_exact'])
        self.assertFalse(r['numeric_inverse_byte_exact_guaranteed'])

    def test_translation_changes_body_pose_not_mesh_vertices(self):
        raw=_fixture(rotation=True);out,r=transform_havok(raw,translation=(2,3,4))
        a,b=TagMeshReader(raw),TagMeshReader(out)
        np.testing.assert_array_equal(a.mesh(16)['positions'],b.mesh(16)['positions'])
        self.assertTrue(all('body.position' in c['field'] or 'cached_bounds' in c['field'] for c in r['changes']))

    def test_unused_shared_only_codec_sentinel_bytes_are_preserved(self):
        raw=_fixture(shared_only=True);out,r=transform_havok(raw,1.25,(.2,.3,.4))
        a,b=TagMeshReader(raw),TagMeshReader(out)
        sa=a.items[17]['offset']
        self.assertEqual(a.data[sa+48:sa+72],b.data[sa+48:sa+72])
        self.assertGreater(r['preserved_sentinel_sections'],0)
        self.assertGreater(r['simd_preserved_sentinel_lanes'],0)
        si=a.items[20]['offset']
        for k in range(3):
            self.assertEqual(a.data[si+k*32+4:si+k*32+12],b.data[si+k*32+4:si+k*32+12])
        self.assertLess(r['max_world_error_m'],1e-5)

    def test_noncollision_mesh_header_retained_and_labeled(self):
        raw=_fixture();out,r=transform_havok(raw,1.25)
        a,b=TagMeshReader(raw),TagMeshReader(out)
        self.assertEqual(a.item_bytes(21,128),b.item_bytes(21,128))
        self.assertEqual(r['untouched_noncollision_meshes'],[{'data_item':21,'status':'untouched','payload_byte_exact':True}])

    def test_unsupported_second_body_blocks_whole_export(self):
        raw=_fixture(unsupported_second=True)
        with self.assertRaises(HavokTransformError) as caught:transform_havok(raw,1.25)
        r=caught.exception.report
        self.assertEqual(r['collision_body_count'],2)
        self.assertFalse(r['exportable']);self.assertFalse(r['collision_coverage_complete'])
        self.assertEqual(r['unsupported_collision_bodies'][0]['reason'],'hknpCompoundShape')
        original,r=transform_havok(raw,1.25,allow_partial_inspection=True)
        self.assertEqual(original,raw);self.assertEqual(r['status'],'diagnostic_only')
        self.assertFalse(r['partial_export_produced']);self.assertFalse(r['exportable'])

    def test_abi_and_alias_fail_closed(self):
        for raw in (_fixture(bad_section_size=True),_fixture(alias=True)):
            with self.assertRaises(HavokTransformError):transform_havok(raw,1.25)

    def test_two_systems_sharing_collision_body_array_fail_closed(self):
        raw=_fixture();h=TagMeshReader(raw)
        data_start=next(x for x in sections(raw,0,len(raw))[0]['children'] if x['tag']=='DATA')['start']+8
        # The otherwise opaque item becomes a second system pointing to the
        # collision body array. This is an ownership ambiguity, not extra mesh.
        bad=bytearray(raw);struct.pack_into('<I',bad,data_start+h.items[21]['offset']+8,13)
        item_section=None
        def walk(rows):
            for row in rows:
                if row['tag']=='ITEM':return row
                found=walk(row.get('children',[]))
                if found:return found
        item_section=walk(sections(raw,0,len(raw)))
        system_type=h.items[9]['type_id']
        struct.pack_into('<I',bad,item_section['start']+8+21*12,system_type)
        with self.assertRaises(HavokTransformError) as caught:transform_havok(bytes(bad),1.25)
        self.assertIn('noncollision system',str(caught.exception))

    def test_overflow_and_geometry_collapse_block(self):
        for scale in (1e300,1e-300):
            with self.subTest(scale=scale),self.assertRaises(HavokTransformError):transform_havok(_fixture(),scale)


_CACHE=Path(__file__).resolve().parents[1]/'模组成品包/WoT Vehicle SDK Editior 1.0.0/cache/c4dcc00e7a9d_vehicle_models/vehicles/russian'
_SAMPLES=(('R115_IS-3_auto','Chassis'),('R77_KV2','Hull'),('R77_KV2','Turret_01'),('R77_KV2','Turret_02'))


@unittest.skipUnless(all((_CACHE/v/'collision_client'/(p+'.havok')).is_file() for v,p in _SAMPLES),'optional original-client cache absent')
class NativeTransformTests(unittest.TestCase):
    def test_four_native_originals_scale_translation_and_rollback(self):
        for (v,p),triangles in zip(_SAMPLES,(512,144,496,420)):
            with self.subTest(vehicle=v,part=p):
                path=_CACHE/v/'collision_client'/(p+'.havok');raw=path.read_bytes();digest=hashlib.sha256(raw).hexdigest()
                out,r=transform_havok(raw,1.25,(.125,-.2,.3))
                self.assertEqual(path.read_bytes(),raw);self.assertEqual(hashlib.sha256(raw).hexdigest(),digest)
                self.assertEqual(len(out),len(raw));self.assertLess(r['max_world_error_m'],1e-5)
                self.assertTrue(r['collision_coverage_complete']);self.assertTrue(r['rollback_original_bytes_exact'])
                self.assertEqual(r['collision_body_count'],{'Chassis':2,'Hull':14,'Turret_01':8,'Turret_02':8}[p])
                self.assertFalse(r['game_tested']);self.assertFalse(r['server_physics_synchronized'])
                self.assertTrue(r['untouched_noncollision_meshes'])
                saved=bytearray(out)
                allowed={i for edit in r['changes'] for i in range(edit['offset'],edit['offset']+4)}
                for i,(a,b) in enumerate(zip(raw,out)):
                    if i not in allowed:self.assertEqual(a,b)
                for edit in r['changes']:
                    saved[edit['offset']:edit['offset']+4]=bytes.fromhex(edit['old_hex'])
                self.assertEqual(bytes(saved),raw)
                for extra in r['untouched_noncollision_meshes']:
                    self.assertEqual(TagMeshReader(raw).item_bytes(extra['data_item'],128),
                                     TagMeshReader(out).item_bytes(extra['data_item'],128))
                self.assertEqual(sum(len(TagMeshReader(out).mesh(b['data_item'])['indices']) for b in r['collision_bodies']),triangles)
                # Test inverse parameters, but do not equate numeric closeness with
                # byte-exact original recovery: float32 multiply/divide rounds.
                inverse,rr=transform_havok(out,.8,tuple(-np.asarray((.125,-.2,.3))*.8))
                self.assertEqual(len(inverse),len(raw));self.assertLess(rr['max_world_error_m'],1e-5)
                self.assertFalse(rr['numeric_inverse_byte_exact_guaranteed'])
                self.assertNotEqual(inverse,raw)
                translated,tr=transform_havok(raw,translation=(.125,0,0))
                unshifted,ur=transform_havok(translated,translation=(-.125,0,0))
                self.assertEqual(path.read_bytes(),raw)
                if p=='Chassis':self.assertEqual(unshifted,raw)
                # Even translation has rounding on another real original.
                if p=='Turret_01':self.assertNotEqual(unshifted,raw)


if __name__=='__main__':unittest.main()
