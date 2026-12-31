"""Hermetic SDK20200200 collision writer/adapter and adversarial gate regressions."""
from copy import deepcopy
import json
import math
import struct
import unittest
import numpy as np
from tank_workshop.collision_geometry import (CollisionGeometryError,build_component,build_components,
    build_component_from_obj,compact_tagfile,geometry_digest,validate_component)
from tank_workshop.collision_geometry.tagfile import Tagfile,Editor,BRANCHES,u32
from tank_workshop.havok import sections

P=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]])
T=np.array([[0,2,1],[0,1,3],[0,3,2],[1,2,3]])


def packed(n):
    if n<128:return bytes((n,))
    if n<16384:return bytes((0x80|(n>>8),n&255))
    if n<2097152:return bytes((0xc0|(n>>16),(n>>8)&255,n&255))
    raise ValueError(n)


def section(tag,payload,leaf=True):
    return struct.pack('>I',(0x40000000 if leaf else 0)|(len(payload)+8))+tag.encode()+payload


def simd(keys,lo=(0.,0.,0.),hi=(1.,1.,1.)):
    result=bytearray(256)
    for node in range(2):
        leaf=node==1
        result[node*128+112]=int(leaf)
        for lane in range(4):
            active=leaf and lane<len(keys)
            for j in range(3):
                struct.pack_into('<f',result,node*128+32*j+4*lane,lo[j] if active else 3.4e38)
                struct.pack_into('<f',result,node*128+32*j+16+4*lane,hi[j] if active else -3.4e38)
            struct.pack_into('<I',result,node*128+96+4*lane,keys[lane] if active else (0xffffffff if leaf else 0))
    return bytes(result)


def fixture(native=False,orphan=False):
    """Independent TYPE/index encoder; no writer helper builds fixture geometry."""
    types=[None]
    def ty(name,size,fields=(),fmt=7,sub=None,parent=0):
        types.append(dict(name=name,size=size,fields=fields,fmt=fmt,sub=sub,parent=parent))
        return len(types)-1
    char=ty('char',1,fmt=2);u8=ty('hkUint8',1,fmt=4);u16=ty('hkUint16',2,fmt=4)
    u32t=ty('hkUint32',4,fmt=4);u64=ty('hkUint64',8,fmt=4);flt=ty('float',4,fmt=5)
    ptr=ty('T*',4,fmt=6);arr=ty('hkArray',4,fmt=8)
    vec3=ty('hkFloat3',12,fmt=3*256+8,sub=flt);vec4=ty('hkVector4',16,fmt=4*256+8,sub=flt)
    codec=ty('T[N]',24,fmt=6*256+8,sub=flt)
    refptr=ty('hkRefPtr',4,[('ptr',0,ptr)])
    root=ty('hkRootLevelContainer',4,[('namedVariants',0,arr)])
    named=ty('hkRootLevelContainer::NamedVariant',12,[('name',0,ptr),('className',4,ptr),('variant',8,ptr)])
    container=ty('hkMemoryResourceContainer',12,[('name',0,ptr),('resourceHandles',4,arr),('children',8,arr)])
    handle=ty('hkMemoryResourceHandle',12,[('variant',0,ptr),('name',4,ptr),('references',8,arr)])
    system=ty('hknpPhysicsSystemData',56,[('materials',0,arr),('motionProperties',4,arr),('bodyCinfos',8,arr),('constraintCinfos',12,arr)])
    body=ty('hknpPhysicsSystemData::ExtendedBodyCinfo',160,[('shape',0,ptr),('materialId',16,u16),('name',20,ptr),('position',48,vec4),('orientation',64,vec4),('massDistribution',116,ptr),('dragProperties',120,ptr),('localFrame',140,ptr),('attachedBody',152,u32t)])
    aabb=ty('hkAabb',32,[('min',0,vec4),('max',16,vec4)])
    tree=ty('hkcdStaticMeshTree::Base',96,[('nodes',0,arr),('domain',16,aabb),('sections',64,arr),('primitives',68,arr),('sharedVerticesIndex',72,arr),('packedVertices',76,arr),('sharedVertices',80,arr),('primitiveDataRuns',84,arr)])
    mesh_tree=ty('hknpCompressedMeshShapeTree',96,parent=tree)
    simd_tree=ty('hkcdSimdTree',8,[('nodes',0,arr),('isCompact',4,u8)])
    meshdata=ty('hknpCompressedMeshShapeData',128,[('meshTree',0,mesh_tree),('simdTree',96,simd_tree),('hasSimdTree',116,u8)])
    sec=ty('hkcdStaticMeshTree::Section',96,[('nodes',0,arr),('domain',16,aabb),('codecParms',48,codec)])
    node=ty('hkcdSimdTree::Node',128,[(name,i*16,vec4) for i,name in enumerate(('lx','hx','ly','hy','lz','hz'))]+[('data',96,vec4),('isLeaf',112,u8)])
    primitive=ty('hkcdStaticMeshTree::Primitive',4,fmt=4);run=ty('hkcdStaticMeshTree::PrimitiveDataRun',4,fmt=4)
    aabb4=ty('hkcdStaticTree::CodecRaw',4,fmt=4);root5=ty('hkcdStaticTree::Codec5',5,fmt=4)
    compressed=ty('hknpCompressedMeshShape',52,[('convexRadius',8,flt),('properties',20,ptr),('data',28,ptr),('triangleIsInterior',32,arr),('numTriangles',40,u32t),('numConvexShapes',44,u32t),('externShapes',48,arr)])
    flaginfo=ty('HKBodyFlagsData::Info',20,[('name',0,ptr),('collisionFlags',4,u64),('normalMatKind',12,u32t),('destroyedMatKind',16,u32t)])
    flags=ty('HKBodyFlagsData',48,[('flags_',0,arr),('minBounds_',16,vec4),('maxBounds_',32,vec4)])
    hullface=ty('hknpConvexHull::Face',4,[('firstIndex',0,u16),('numIndices',2,u8),('minHalfAngle',3,u8)])
    hulledge=ty('hknpConvexHull::Edge',4,[('faceIndex',0,u16),('edgeIndex',2,u8)])
    hull=ty('hknpConvexHull',24,[(name,i*4,arr) for i,name in enumerate(('vertices','planes','faces','indices','faceLinks','vertexEdges'))])
    mass=ty('hknpShapeMassProperties',40,[('compressedMassProperties',8,codec)])
    entry=ty('hknpShapeProperties::Entry',4,[('object',0,ptr)])
    convex=ty('hknpConvexShape',52,[('properties',20,ptr),('hull',24,hull)])
    inst=ty('hkFreeListArray::Element',64,[('rotation',0,vec4),('translation',16,vec3),('leafIndex',28,u16),('flags',30,u16),('scale',32,vec3),('shapeTag',44,u16),('destructionTag',46,u16),('shape',48,ptr)])
    free=ty('hkFreeListArray',12,[('elements',0,arr),('firstFree',4,u32t),('numAllocated',8,u32t)])
    dynamic=ty('hknpCompoundShapeCdDynamicTree',20,[('nodes',0,arr),('firstFree',4,u32t),('numLeaves',8,u32t),('path',12,u32t),('root',16,u32t)])
    compdata=ty('hknpCompoundShapeData',36,[('aabbTree',0,dynamic),('simdTree',20,simd_tree),('type',28,u8)])
    compound=ty('hknpCompoundShape',128,[('properties',20,ptr),('instances',28,free),('instanceVelocities',40,arr),('aabb',48,aabb),('boundingRadius',80,flt),('isMutable',84,u8),('estimatedNumShapeKeys',88,u32t),('boundingVolumeData',92,compdata)])
    items=[(0,0,b'')]
    def add(ti,payload,count=1):
        items.append((ti,count,bytes(payload)));return len(items)-1
    def text(value):return add(char,value.encode()+b'\0',len(value)+1)
    def put(raw,off,fmt,*values):struct.pack_into('<'+fmt,raw,off,*values)
    def box(raw,off,lo=(0.,0.,0.),hi=(1.,1.,1.)):
        put(raw,off,'4f',*lo,0.);put(raw,off+16,'4f',*hi,0.)
    # A closed tetrahedron, with original triangle winding and exact corner codec.
    packedverts=add(u32t,struct.pack('<4I',0,2047,2047<<11,1023<<22),4)
    prim=add(primitive,b''.join(bytes((*tri,int(tri[-1]))) for tri in T),4)
    bt=add(aabb4,b''.join(bytes((0,0,0,x)) for x in (5,3,0,2,3,4,6)),7)
    rt=add(root5,bytes(5));runs=add(run,b'\xff\xff\x00\x04');interior=add(u32t,bytes(4))
    cm_simd=add(node,simd([0,2,4,6]),2)
    sectionraw=bytearray(96);put(sectionraw,0,'I',bt);box(sectionraw,16)
    put(sectionraw,48,'3f',0,0,0);put(sectionraw,60,'3f',1/2047,1/2047,1/1023);sectionraw[88:91]=bytes((4,4,1))
    sectionitem=add(sec,sectionraw)
    data=bytearray(128);put(data,0,'I',rt);box(data,16);put(data,48,'3I',4,3,6)
    put(data,64,'6I',sectionitem,prim,0,packedverts,0,runs);put(data,96,'I',cm_simd);data[116]=1
    dataitem=add(meshdata,data)
    sh=bytearray(52);put(sh,28,'5I',dataitem,interior,7,4,0);meshshape=add(compressed,sh)
    # Native convex six-array topology, independently constructed from tetra faces.
    planes=[];directed={}
    for fi,tri in enumerate(T):
        q=P[tri];normal=np.cross(q[1]-q[0],q[2]-q[0]);normal/=np.linalg.norm(normal)
        planes.append([*normal,-float(normal@q[0])])
        for edge,a in enumerate(tri):directed[(int(a),int(tri[(edge+1)%3]))]=(fi,edge)
    links=[];vertexedges=[None]*4
    for fi,tri in enumerate(T):
        for edge,a in enumerate(tri):
            b=int(tri[(edge+1)%3]);links.append(directed[(b,int(a))])
            if vertexedges[a] is None:vertexedges[a]=(fi,edge)
    pointsitem=add(vec3,np.asarray(P,dtype='<f4').tobytes(),4)
    planesitem=add(vec4,np.asarray(planes,dtype='<f4').tobytes(),4)
    facesitem=add(hullface,b''.join(struct.pack('<HBB',3*i,3,64) for i in range(4)),4)
    indicesitem=add(u8,bytes(T.astype('u1').ravel()),12)
    linksitem=add(hulledge,b''.join(struct.pack('<HBB',*link,0) for link in links),12)
    vedgesitem=add(hulledge,b''.join(struct.pack('<HBB',*link,0) for link in vertexedges),4)
    massraw=bytes(8)+bytes(8)+struct.pack('<3hH',1,1,1,0x3780)+struct.pack('<4H',32768,32768,32768,62768)+struct.pack('<2f',1.,1/6)
    mi=add(mass,massraw);ei=add(entry,struct.pack('<I',mi))
    cv=bytearray(52);put(cv,20,'I',ei);put(cv,24,'6I',pointsitem,planesitem,facesitem,indicesitem,linksitem,vedgesitem);ci=add(convex,cv)
    instance=bytearray(64);put(instance,0,'4f',0,0,0,1);put(instance,32,'3f',1,1,1);put(instance,48,'I',ci)
    instanceitem=add(inst,instance);simditem=add(node,simd([0]),2)
    comp=bytearray(128);comp[4]=1;put(comp,20,'I',ei);put(comp,28,'3I',instanceitem,0xffffffff,1);box(comp,48)
    put(comp,80,'f',1.);put(comp,88,'I',1);put(comp,112,'I',simditem);comp[120]=2
    compounditem=add(compound,comp)
    # The graph has four named resources and separate body arrays for all branches.
    armorname=text('s_armor_1');armorkey=text('armor_1');gunname=text('s_gun');gunkey=text('gun')
    def bodyraw(shape,name,marker=91):
        b=bytearray(160);put(b,0,'II',shape,marker);put(b,20,'I',name);put(b,64,'4f',0,0,0,1);put(b,152,'i',-1);return b
    cb=bodyraw(meshshape,armorname)
    if native:cb.extend(bodyraw(meshshape,gunname,1234))
    cbi=add(body,cb,2 if native else 1)
    physicsname=text('part_physics');triggername=text('part_trigger')
    pbi=add(body,bodyraw(compounditem,physicsname));tbi=add(body,bodyraw(compounditem,triggername))
    systems=[]
    for bi in (cbi,pbi,tbi):
        sys=bytearray(56);put(sys,8,'I',bi);systems.append(add(system,sys))
    fb=bytearray(struct.pack('<IQII',armorkey,0x1122334455667788,1,2))
    if native:fb.extend(struct.pack('<IQII',gunkey,0x8877665544332211,25,26))
    fri=add(flaginfo,fb,2 if native else 1)
    fd=bytearray(48);put(fd,0,'I',fri);box(fd,16);fi=add(flags,fd)
    handles=[]
    for name,variant in zip((*BRANCHES,'HKBodyFlagsData'),(*systems,fi)):
        ni=text(name);handles.append(add(handle,struct.pack('<III',variant,ni,0)))
    handlesitem=add(refptr,struct.pack('<4I',*handles),4)
    default=text('default');classname=text('hkResourceContainer')
    con=add(container,struct.pack('<III',default,handlesitem,0))
    variant=add(named,struct.pack('<III',default,classname,con))
    rootitem=add(root,struct.pack('<I',variant))
    if orphan:add(char,b'UNREACHABLE_OLD_HOST_PAYLOAD\0',27)
    type_names=[];field_names=[]
    for item in types[1:]:
        if item['name'] not in type_names:type_names.append(item['name'])
        for name,off,ti in item['fields']:
            if name not in field_names:field_names.append(name)
    tna=packed(len(types));tbdy=b''
    for i,item in enumerate(types[1:],1):
        tna+=packed(type_names.index(item['name']))+packed(0)
        flagsbits=1|8|32|(2 if item['sub'] else 0)
        tbdy+=packed(i)+packed(item['parent'])+packed(flagsbits)+packed(item['fmt'])
        if item['sub']:tbdy+=packed(item['sub'])
        tbdy+=packed(item['size'])+packed(4)+packed(len(item['fields']))
        for name,off,ti in item['fields']:tbdy+=packed(field_names.index(name))+packed(0)+packed(off)+packed(ti)
    payload=bytearray();table=bytearray(12)
    for ti,count,b in items[1:]:
        payload.extend(bytes((-len(payload))%16));off=len(payload);payload.extend(b);table.extend(struct.pack('<III',ti,off,count))
    typesection=section('TYPE',section('TST1',b'\0'.join(n.encode() for n in type_names)+b'\0')+section('TNA1',tna)+section('FST1',b'\0'.join(n.encode() for n in field_names)+b'\0')+section('TBDY',tbdy),False)
    raw=section('TAG0',section('SDKV',b'20200200')+section('DATA',bytes(payload))+typesection+section('INDX',section('ITEM',bytes(table)),False),False)
    # Unused native-only string prototypes are removed just as for real outputs.
    if not orphan:raw,_=compact_tagfile(raw)
    tag=Tagfile(raw);g=tag.discover()
    shape=u32(tag.item(g['body_arrays'][BRANCHES[1]]))
    return raw,shape


def intents():
    return [dict(face_1based=i+1,thickness_mm=mm,armor_type=kind,module_kind=module,native_key=key,
                 resolution='EXPLICIT',source_surface='edited',source_face=i)
            for i,(mm,kind,module,key) in enumerate(((50,'armor',None,None),(80,'spaced',None,None),
                                                    (200,'armor',None,None),(50,'special_module','gun','gun')))]


def mutate_data(raw,item,offset,fmt,*values):
    tag=Tagfile(raw)
    data=next(row for row in tag.tree[0]['children'] if row['tag']=='DATA')
    out=bytearray(raw)
    struct.pack_into('<'+fmt,out,data['start']+8+tag.r.items[item]['offset']+offset,*values)
    return bytes(out)


class CollisionGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw,cls.compound=fixture();cls.native,_=fixture(native=True)
        cls.payload=build_component(cls.raw,'hull',P,T,intents(),native_template=cls.native,
                                   compound_input={'raw':cls.raw,'shape_item':cls.compound})

    def test_independent_fixture_and_three_branch_readback(self):
        report=validate_component(self.raw,role='hull',expected_positions=P,expected_indices=T)
        self.assertTrue(report['all_items_root_reachable']);self.assertEqual(report['compound_shape_item'],self.compound)
        self.assertTrue(report['sampled_coverage']);self.assertFalse(report['source_solid_equivalence_exact'])
        for branch in BRANCHES:self.assertGreater(report['branches'][branch]['body_count'],0)

    def test_rebuild_preserves_each_face_thickness_native_kind_and_xml_semantics(self):
        payload=self.payload;manifest=payload['manifest']
        self.assertEqual([row['thickness_mm'] for row in payload['armor'].values()],[50,80,200,50])
        self.assertEqual(payload['armor']['armor_2']['overrides'],{'vehicleDamageFactor':'0'})
        self.assertEqual(payload['armor']['gun']['overrides'],{})
        self.assertEqual(manifest['zones'][-1]['normalMatKind'],25)
        report=validate_component(payload['raw'],role='hull',expected_positions=P,expected_indices=T,
                                  face_intents=intents(),manifest=manifest,native_template=self.native)
        self.assertTrue(report['native_body_flags_verified']);self.assertTrue(report['face_intents_verified'])
        self.assertEqual(report['collision_triangles'],4);self.assertEqual(len(manifest['zones']),4)
        self.assertTrue(manifest['compound']['simd_rebuilt']);self.assertTrue(manifest['compound']['graph_deep_cloned'])
        self.assertFalse(manifest['runtime_verified']);self.assertFalse(manifest['game_tested'])
        json.dumps(manifest)

    def test_memory_inputs_unchanged_deterministic_and_role_count_not_hardcoded(self):
        raw=bytearray(self.raw);native=bytearray(self.native);p=P.copy();t=T.copy();faces=intents()
        a=build_component(raw,'custom_part',p,t,faces,native_template=native,compound_input={'raw':raw,'shape_item':self.compound})
        b=build_component(raw,'custom_part',p,t,faces,native_template=native,compound_input={'raw':raw,'shape_item':self.compound})
        self.assertEqual(a['raw'],b['raw']);self.assertEqual(bytes(raw),self.raw);self.assertEqual(bytes(native),self.native)
        np.testing.assert_array_equal(p,P);np.testing.assert_array_equal(t,T);self.assertEqual(faces,intents())
        batch=build_components({'custom_part':self.raw},{'custom_part':dict(positions=P,indices=T,face_intents=intents())},
                               native_templates={'custom_part':self.native},compound_inputs={'custom_part':{'raw':self.raw,'shape_item':self.compound}})
        self.assertEqual(list(batch['components']),['custom_part']);self.assertTrue(batch['manifest']['all_roles_rebuilt'])

    def test_compaction_removes_orphan_item_and_unindexed_old_data(self):
        bad,shape=fixture(orphan=True)
        with self.assertRaises(CollisionGeometryError):validate_component(bad)
        raw,report=compact_tagfile(bad)
        self.assertGreater(report['removed_item_count'],0);self.assertNotIn(b'UNREACHABLE_OLD_HOST_PAYLOAD',Tagfile(raw).r.data)
        self.assertTrue(validate_component(raw)['no_unreachable_data'])
        again,rep=compact_tagfile(raw);self.assertEqual(again,raw)

    def test_invalid_face_maps_and_missing_native_modules_fail(self):
        for change in ('count','missing_key','bad_key','bad_kind','wrong_enum','wrong_face'):
            faces=intents()
            if change=='count':faces.pop()
            elif change=='missing_key':faces[-1]['native_key']=None
            elif change=='bad_key':faces[-1]['native_key']='leftTrack'
            elif change=='bad_kind':faces[0]['armor_type']='unknown'
            elif change=='wrong_enum':faces[-1]['native_normalMatKind']=123
            else:faces[0]['face_1based']=2
            with self.subTest(change=change),self.assertRaises(CollisionGeometryError):
                build_component(self.raw,'hull',P,T,faces,native_template=self.native,compound_input={'raw':self.raw,'shape_item':self.compound})
        with self.assertRaises(CollisionGeometryError):build_component(self.raw,'hull',P,T,intents())

    def test_invalid_mesh_inputs_and_digest_binding(self):
        digest=geometry_digest(P,T);self.assertEqual(digest,geometry_digest(P.tolist(),T.tolist()))
        self.assertNotEqual(digest,geometry_digest(P+.1,T));self.assertNotEqual(digest,geometry_digest(P,T[::-1]))
        for p,t in ((P,T.astype(float)),(P,[[0,0,1]]),(P,[[0,1,9]]),(P*np.nan,T)):
            with self.subTest(t=t),self.assertRaises(CollisionGeometryError):geometry_digest(p,t)

    def test_obj_adapter_is_explicit_memory_text_and_complete_face_map(self):
        obj='\n'.join('v '+' '.join(map(str,p)) for p in P)+'\n'+'\n'.join('f '+' '.join(str(i+1) for i in tri) for tri in T)
        payload=build_component_from_obj(self.raw,'part',obj.encode(),json.dumps(list(reversed(intents()))),
                                       native_template=self.native,compound_input={'raw':self.raw,'shape_item':self.compound})
        self.assertEqual(payload['manifest']['input_triangles'],4)
        with self.assertRaises(CollisionGeometryError):build_component_from_obj(self.raw,'part',obj,intents()[:-1])

    def test_body_pose_cached_bounds_native_flags_and_face_tampering_fail(self):
        raw=self.payload['raw'];tag=Tagfile(raw);g=tag.discover()
        changes=[mutate_data(raw,g['body_item'],48,'f',.1),mutate_data(raw,g['flags_item'],16,'f',100),
                 mutate_data(raw,g['flags_rows'],12,'I',999)]
        for index,bad in enumerate(changes):
            manifest=deepcopy(self.payload['manifest']);manifest['sha256']=__import__('hashlib').sha256(bad).hexdigest()
            with self.subTest(index=index),self.assertRaises(CollisionGeometryError):
                validate_component(bad,expected_positions=P,expected_indices=T,face_intents=intents(),manifest=manifest,native_template=self.native)
        manifest=deepcopy(self.payload['manifest']);manifest['zones'][0]['face_sources'][0]['face_1based']=2
        with self.assertRaises(CollisionGeometryError):
            validate_component(raw,expected_positions=P,expected_indices=T,face_intents=intents(),manifest=manifest,native_template=self.native)

    def test_identity_old_host_compound_with_self_consistent_caches_is_rejected(self):
        tag=Tagfile(self.raw)
        from tank_workshop.collision_geometry.validation import compound_geometry
        c=compound_geometry(tag,self.compound);child=c['children'][0]
        editor=Editor(tag)
        points=child['points']*2
        editor.replace(child['array_items']['vertices'],points.astype('<f4').tobytes(),4)
        planes=np.frombuffer(tag.item(child['array_items']['planes']),dtype='<f4').reshape(-1,4).copy();planes[:,3]*=2
        editor.replace(child['array_items']['planes'],planes.astype('<f4').tobytes(),4)
        comp=bytearray(tag.item(self.compound));struct.pack_into('<3f',comp,64,2,2,2);struct.pack_into('<f',comp,80,2)
        editor.replace(self.compound,comp,1);editor.replace(c['simd_item'],simd([0],hi=(2.,2.,2.)),2)
        bad,_=compact_tagfile(editor.finish())
        # Pure structural gate accepts this internally consistent physical graph.
        self.assertTrue(validate_component(bad)['all_body_poses_identity'])
        with self.assertRaises(CollisionGeometryError) as caught:
            validate_component(bad,expected_positions=P,expected_indices=T)
        self.assertIn(caught.exception.code,('SOLID_HOST_GEOMETRY','SOLID_BOUNDS'))

    def test_bad_sdk_unknown_sections_and_missing_branch_are_rejected(self):
        raw=self.raw.replace(b'20200200',b'20180100',1)
        with self.assertRaises(CollisionGeometryError):validate_component(raw)
        raw=self.raw.replace(b'TPAD',b'PTCH',1) if b'TPAD' in self.raw else self.raw.replace(b'FST1',b'PTCH',1)
        with self.assertRaises(CollisionGeometryError):validate_component(raw)
        raw=self.raw.replace(b'Trigger Physics Data',b'Trigger Physics Xata',1)
        with self.assertRaises(CollisionGeometryError):validate_component(raw)


if __name__=='__main__':unittest.main()
