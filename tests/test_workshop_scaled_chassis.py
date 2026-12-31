"""Synthetic native container/scene/driver closure regression tests."""
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET

import numpy as np
from tank_workshop.native import packed_module, read_sections
from tank_workshop.scaled_chassis import (LosslessXML, ResourceSources,
    build_scaled_chassis, scale_primitives, scale_visual, scale_track)


def container(sections):
    out = bytearray(struct.pack('<I',0x42a14e65))
    table = bytearray()
    for name,data in sections.items():
        out.extend(data)
        out.extend(b'\0'*(-len(data)%4))
        encoded=name.encode()
        table.extend(struct.pack('<I4II',len(data),0,0,0,0,len(encoded)))
        table.extend(encoded)
        table.extend(b'\0'*(-len(encoded)%4))
    out.extend(table)
    out.extend(struct.pack('<I',len(table)))
    return bytes(out)


def vertices(stride=40):
    kind,decl = ('BPVTxyznuviiiwwtb','set3/xyznuviiiwwtbpc') if stride==40 else ('BPVTxyznuvtb','set3/xyznuvtbpc')
    b=bytearray(kind.encode().ljust(64,b'\0')+struct.pack('<I',0)+decl.encode().ljust(64,b'\0')+struct.pack('<I',3))
    for i in range(3):
        rec=bytearray(range(stride))
        struct.pack_into('<3f',rec,0,i+.25,2.5,-1.75)
        if stride==40:
            rec[24:27]=bytes((0,0,3))
            rec[29:31]=bytes((0,255))
        b.extend(rec)
    return bytes(b)


def primitive(stride=40):
    return container({'mesh.vertices':vertices(stride),'mesh.indices':b'index-buffer-odd',
                      'mesh.uv2':b'UV-unchanged', 'weightpalettes':b'\x03\x00\x00\x00'})


def pack(text):
    root=ET.fromstring(text)
    tm={id(e):(3 if e.tag in ('transform','min','max') else 2 if e.tag=='extent' else 4 if e.tag=='tank' else 1)
        for e in root.iter()}
    return packed_module().pack_full(root,tm)


TRANSFORM='1 0 0 0 1 0 0 0 1 0.123456791 2 -3'


def visual():
    # Identical matrices in separate sibling sections intentionally exercise
    # descriptor-based edits rather than searching a float sequence.
    return pack(f'''<root><node><identifier>Scene Root</identifier><transform>{TRANSFORM}</transform>
      <node><identifier>Track_L0</identifier><transform>{TRANSFORM}</transform></node>
      <node><identifier>Wheel_L0</identifier><transform>{TRANSFORM}</transform></node></node>
      <renderSet><node>Scene Root</node><node>Track_L0</node><geometry><vertices>mesh.vertices</vertices>
      <primitiveGroup><material><identifier>track_mat_L_skinned</identifier><fx>shaders/test.fx</fx>
      <property>normalMap<Texture>vehicles/shared/ANM_R.dds</Texture></property>
      <property>alphaReference<Int>64</Int></property></material></primitiveGroup></geometry></renderSet></root>''')


def fixtures():
    base='vehicles/russian/R115_IS-3_auto/'
    ch=f'''<root><chassis><ExactLabel><maxHealth>999</maxHealth><hullPosition>0 .970778917 0</hullPosition>
    <models><undamaged>{base}normal/lod0/Chassis.model</undamaged></models>
    <tracks><trackPair><textureScale>-2.7</textureScale></trackPair></tracks>
    <wheels><group><template>Wheel_L</template><startIndex>0</startIndex><count>1</count><radius>.3</radius></group></wheels>
    <groundNodes><group><template>Track_L</template><startIndex>0</startIndex><count>1</count><minOffset>-.1</minOffset></group></groundNodes>
    <trackNodes><enable>true</enable><node><name>Track_L0</name><forwardElastK>1.13</forwardElastK></node></trackNodes>
    <splineDesc><trackPair><left>{base}track/left.track</left><segmentModelLeft>{base}track/segment1.model</segmentModelLeft><segmentLength>.34</segmentLength></trackPair></splineDesc>
    <physicalTracks><left><segmentsCount>84</segmentsCount><mainSegment><model>{base}track/segment1.model</model><length>.1755</length></mainSegment><collisionHull><part><xStart>-2.7</xStart><xStep>.01</xStep><ySamples>.2 .3 .4</ySamples></part></collisionHull><snapWheels><front><wheelName>Wheel_L0</wheelName><jointIdx>8</jointIdx><basePos>2 .7</basePos></front></snapWheels></left></physicalTracks>
    <trackThickness>-.0245</trackThickness><drivingWheels>Wheel_L0</drivingWheels>
    </ExactLabel><OtherLabel/></chassis></root>'''
    resources={'scripts/item_defs/vehicles/ussr/R115_IS-3_auto_S.xml':ch.encode(),
               'shaders/test.fx':b'shader', 'vehicles/shared/ANM_R.dds':b'dds'}
    for lod in range(5):
        ref=base+f'normal/lod{lod}/Chassis'
        parent=f'<parent>{base}normal/lod{lod+1}/Chassis</parent><extent>32</extent>' if lod<4 else ''
        resources[ref+'.model']=pack(f'<root><tank>1</tank><visibilityBox><min>-1 0 -2</min><max>1 2 3</max></visibilityBox><nodefullVisual>{ref}</nodefullVisual>{parent}</root>')
        resources[ref+'.visual_processed']=visual()
        resources[ref+'.primitives_processed']=primitive()
    ref=base+'track/segment1'
    resources[ref+'.model']=pack(f'<root><nodelessVisual>{ref}</nodelessVisual></root>')
    resources[ref+'.visual_processed']=visual()
    resources[ref+'.primitives_processed']=primitive(32)
    resources[base+'track/left.track']=b'''<COLLADA xmlns="urn:test"><asset><unit name="centimeter" meter="1"/></asset><library_visual_scenes><visual_scene><node id="L_loc"><matrix>.01 0 0 0 0 .01 0 0 0 0 .01 0 0 0 0 1</matrix><node id="Wheel_L0_loc"><matrix>1 0 0 100 0 1 0 200 0 0 1 -300 0 0 0 1</matrix></node></node></visual_scene></library_visual_scenes></COLLADA>'''
    return resources


class ScaledChassisTests(unittest.TestCase):
    def wheel_fixture(self):
        from test_workshop_havok_transform import _fixture
        data = fixtures()
        key = 'scripts/item_defs/vehicles/ussr/R115_IS-3_auto_S.xml'
        root = ET.fromstring(data[key]); ch = root.find('chassis/ExactLabel')
        for tag in ('tracks', 'trackNodes', 'splineDesc', 'physicalTracks', 'trackThickness', 'wheels'):
            ch.remove(ch.find(tag))
        ch.append(ET.fromstring('<wheels><wheel><name>Wheel_L0</name><nonTrack>true</nonTrack>'
            '<geometry><radius>0.6</radius><width>0.3</width></geometry>'
            '<wheelPos>1 2 3</wheelPos><armor><wheel>5</wheel></armor>'
            '<deflatable>true</deflatable><steeringProcessor>true</steeringProcessor>'
            '<deflation><maxYShift>0.1</maxYShift><explodedRadius>0.4</explodedRadius></deflation>'
            '<hitTester><collisionModelClient>vehicles/test/collision_client/Wheel.model</collisionModelClient>'
            '<collisionModelServer>vehicles/test/collision/Wheel.model</collisionModelServer></hitTester>'
            '</wheel></wheels>'))
        data[key] = ET.tostring(root)
        data['vehicles/test/collision_client/Wheel.havok'] = _fixture()
        return data, key

    def test_wheeled_export_without_tracks_scales_geometry_not_armor(self):
        data, key = self.wheel_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            r = build_scaled_chassis(data, 'ussr', 'R115_IS-3_auto_S', 'ExactLabel', 2,
                'vehicles/private/wheel', Path(tmp)/'out', allowed_output_root=tmp)
            self.assertEqual(r['block_reasons'], [])
            self.assertEqual(r['chassis_kind'], 'wheeled')
            ch = ET.fromstring(r['scaled_chassis_xml_bytes'])
            self.assertIsNone(ch.find('tracks'))
            self.assertIsNone(ch.find('physicalTracks'))
            wheel = ch.find('wheels/wheel')
            self.assertEqual(wheel.findtext('geometry/radius'), '1.2')
            self.assertEqual(wheel.findtext('wheelPos'), '2 4 6')
            self.assertEqual(wheel.findtext('armor/wheel'), '5')
            self.assertEqual(wheel.findtext('steeringProcessor'), 'true')
            logical = wheel.findtext('hitTester/collisionModelClient')
            havok = Path(tmp)/'out'/'res'/str(Path(logical).with_suffix('.havok'))
            self.assertTrue(havok.is_file())
            self.assertEqual(r['wheel_collisions'][1]['status'], 'source_reference_retained')
            self.assertTrue(any('Wheel server collision' in pending for pending in r['pending']))

    def test_wheel_processor_override_preserved_and_pivot_offset_scaled(self):
        data, key = self.wheel_fixture()
        root = ET.fromstring(data[key]); wheel = root.find('chassis/ExactLabel/wheels/wheel')
        ET.SubElement(ET.SubElement(wheel, 'scrollProcessor'), 'nodeOverride').text = 'Wheel_L0'
        ET.SubElement(wheel.find('geometry'), 'pivotXOffset').text = '-0.145'
        data[key] = ET.tostring(root)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            r = build_scaled_chassis(data, 'ussr', 'R115_IS-3_auto_S', 'ExactLabel', 2,
                                    'vehicles/private/wheel', Path(tmp)/'out')
            self.assertEqual(r['block_reasons'], [])
            wheel = ET.fromstring(r['scaled_chassis_xml_bytes']).find('wheels/wheel')
            self.assertEqual(wheel.findtext('scrollProcessor/nodeOverride'), 'Wheel_L0')
            self.assertEqual(wheel.findtext('geometry/pivotXOffset'), '-0.29')
            self.assertEqual(r['driver_contract']['names']['wheel_processor_overrides'], ['Wheel_L0'])

    def test_missing_wheel_processor_override_node_blocks_before_output(self):
        data, key = self.wheel_fixture()
        root = ET.fromstring(data[key]); wheel = root.find('chassis/ExactLabel/wheels/wheel')
        ET.SubElement(ET.SubElement(wheel, 'scrollProcessor'), 'nodeOverride').text = 'Missing_SCR'
        data[key] = ET.tostring(root)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            r = build_scaled_chassis(data, 'ussr', 'R115_IS-3_auto_S', 'ExactLabel', 2,
                                    'vehicles/private/wheel', Path(tmp)/'out')
            self.assertEqual(r['status'], 'blocked')
            self.assertTrue(any('Missing_SCR' in reason for reason in r['block_reasons']))
            self.assertFalse((Path(tmp)/'out'/'res').exists())

    def test_missing_tracks_is_not_enough_to_classify_wheeled(self):
        data, key = self.wheel_fixture()
        data[key] = data[key].replace(b'<nonTrack>true</nonTrack>', b'<nonTrack>false</nonTrack>')
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            r = build_scaled_chassis(data, 'ussr', 'R115_IS-3_auto_S', 'ExactLabel', 1,
                                    'vehicles/private/wheel', Path(tmp)/'out')
            self.assertTrue(any('block absent: tracks' in reason for reason in r['block_reasons']))

    def test_missing_wheel_client_collision_blocks_without_resource_output(self):
        data, key = self.wheel_fixture()
        del data['vehicles/test/collision_client/Wheel.havok']
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            r = build_scaled_chassis(data, 'ussr', 'R115_IS-3_auto_S', 'ExactLabel', 1,
                                    'vehicles/private/wheel', Path(tmp)/'out')
            self.assertEqual(r['status'], 'blocked')
            self.assertFalse((Path(tmp)/'out'/'res').exists())

    def test_bpvt40_preserves_skin_uv_normal_tangent_indices_palettes(self):
        raw=primitive()
        out,checks=scale_primitives(raw,3.47553)
        before,after=read_sections(raw),read_sections(out)
        self.assertEqual(raw[-60:],out[-60:])
        for name,b in before.items():
            if name!='mesh.vertices':
                self.assertEqual(b,after[name])
        b,a=before['mesh.vertices'],after['mesh.vertices']
        self.assertEqual(b[:136],a[:136])
        for i in range(3):
            offset=136+i*40
            self.assertEqual(b[offset+12:offset+40],a[offset+12:offset+40])
            np.testing.assert_allclose(struct.unpack_from('<3f',a,offset),np.array(struct.unpack_from('<3f',b,offset))*3.47553,rtol=1e-7)
        self.assertTrue(checks[-1]['other_sections_exact'])

    def test_segment_bpvt32_and_bad_declaration(self):
        before=primitive(32)
        after,_=scale_primitives(before,2)
        self.assertEqual(read_sections(before)['mesh.vertices'][148:168],read_sections(after)['mesh.vertices'][148:168])
        broken=bytearray(vertices());broken[68:72]=b'bad!'
        with self.assertRaises(ValueError):
            scale_primitives(container({'mesh.vertices':bytes(broken)}),2)

    def test_scale_rejects_negative_nonuniform_nan_zero(self):
        for scale in (-1,0,float('nan'),float('inf'),(2,2,3),[2,2,2],True,'2'):
            with self.subTest(scale=scale),self.assertRaises(ValueError):
                scale_primitives(primitive(),scale)

    def test_lossless_packed_float_roundtrip_and_duplicate_matrices(self):
        raw=visual()
        doc=LosslessXML(raw)
        self.assertEqual(raw,doc.serialize())
        before=[e.text for e in doc.root.iter('transform')]
        changes=[];scale_visual(doc,3.47553,changes)
        result=LosslessXML(doc.serialize())
        self.assertEqual(len(changes),3)
        for old,e in zip(before,result.root.iter('transform')):
            a=np.array([float(v) for v in old.split()]);b=np.array([float(v) for v in e.text.split()])
            np.testing.assert_array_equal(a[:9],b[:9])
            np.testing.assert_allclose(a[9:]*3.47553,b[9:],rtol=1e-7)

    def test_track_unit_root_linear_and_metric_points(self):
        raw=fixtures()['vehicles/russian/R115_IS-3_auto/track/left.track']
        doc=LosslessXML(raw);changes=[];scale_track(doc,3.47553,changes)
        root=ET.fromstring(doc.serialize());ns={'c':'urn:test'}
        unit=root.find('.//c:unit',ns)
        self.assertEqual(unit.attrib,{'name':'centimeter','meter':'1'})
        matrices=root.findall('.//c:matrix',ns)
        a=np.array([float(v) for v in matrices[0].text.split()]).reshape(4,4)
        b=np.array([float(v) for v in matrices[1].text.split()]).reshape(4,4)
        np.testing.assert_array_equal(np.diag(a),[.01,.01,.01,1])
        np.testing.assert_allclose((a@b)[:3,3],np.array([1,2,-3])*3.47553)

    def test_packed_track_matrix_own_text_with_sid_child(self):
        from tank_workshop.scaled_chassis import _track_checks
        raw=pack('''<COLLADA><asset><unit><meter>1</meter><name>centimeter</name></unit></asset>
        <node><id>L_loc</id><matrix>.01 0 0 0 0 .01 0 0 0 0 .01 0 0 0 0 1<sid>transform</sid></matrix>
        <node><id>Wheel_loc</id><matrix>1 0 0 100 0 1 0 200 0 0 1 -300 0 0 0 1<sid>transform</sid></matrix></node></node></COLLADA>''')
        before=LosslessXML(raw);after=LosslessXML(raw);changes=[]
        scale_track(after,3.47553,changes)
        reread=LosslessXML(after.serialize())
        check=_track_checks(before.root,reread.root,3.47553)
        self.assertEqual(len(changes),2)
        self.assertLess(check['world_locator_max_residual_m'],1e-5)
        self.assertAlmostEqual(check['locator_polyline_perimeter_after_m'],check['locator_polyline_perimeter_before_m']*3.47553)
        matrices=list(reread.root.iter('matrix'))
        self.assertEqual(matrices[1].findtext('sid'),'transform')
        self.assertAlmostEqual(float(matrices[1].text.split()[3]),347.553,places=4)

    def test_complete_lod_closure_source_hashes_and_merge_fragment(self):
        data=fixtures();snapshot=dict(data)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            report=build_scaled_chassis(data,'ussr','R115_IS-3_auto_S','ExactLabel',3.47553,'vehicles/private/fixture',Path(tmp)/'out')
            self.assertEqual(report['block_reasons'],[])
            self.assertEqual(report['status'],'offline_candidate_built')
            self.assertTrue(report['closure_verified'])
            self.assertEqual(data,snapshot)
            self.assertTrue(all(x['unchanged_after_build'] for x in report['inputs']))
            self.assertTrue(report['deployment_blocked'])
            fragment=ET.fromstring(report['scaled_chassis_xml_bytes'])
            self.assertIsNone(fragment.find('maxHealth'))
            self.assertIsNone(fragment.find('hullPosition'))
            self.assertEqual(fragment.findtext('physicalTracks/left/segmentsCount'),'84')
            self.assertEqual(fragment.findtext('physicalTracks/left/snapWheels/front/jointIdx'),'8')
            self.assertEqual(fragment.findtext('tracks/trackPair/textureScale'),'-2.7')
            self.assertAlmostEqual(float(fragment.findtext('wheels/group/radius')),.3*3.47553)
            private=Path(tmp)/'out'/'res'
            for ref in report['private_paths']:
                self.assertTrue((private/ref).is_file())
            self.assertEqual(len([r for r in report['resources'] if '/normal/lod' in r['source_resource'] and r['source_resource'].endswith('.model')]),5)
            self.assertEqual(report['driver_contract']['counts']['groundNodes'],1)
            for r in report['resources']:
                if r['source_resource'].endswith('.model'):
                    root=LosslessXML((private/r['private_resource']).read_bytes()).root
                    for e in root.iter():
                        if e.tag=='parent':self.assertTrue(e.text.startswith('vehicles/private/fixture/'))

    def test_unknown_field_and_missing_closure_and_bad_bones_block(self):
        for mode in ('unknown','missing','bones','label'):
            data=fixtures()
            xml='scripts/item_defs/vehicles/ussr/R115_IS-3_auto_S.xml'
            if mode=='unknown':data[xml]=data[xml].replace(b'<tracks>',b'<tracks><mysteryLength>42</mysteryLength>')
            if mode=='missing':del data['vehicles/shared/ANM_R.dds']
            if mode=='bones':data[xml]=data[xml].replace(b'<drivingWheels>Wheel_L0',b'<drivingWheels>AbsentWheel')
            with self.subTest(mode=mode),tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
                report=build_scaled_chassis(data,'ussr','R115_IS-3_auto_S','bad' if mode=='label' else 'ExactLabel',2,'vehicles/private/fixture',Path(tmp)/'out')
                self.assertEqual(report['status'],'blocked')
                self.assertTrue(report['block_reasons'])
                self.assertFalse((Path(tmp)/'out'/'res').exists())

    def test_visual_suffix_normalized_and_extent_bool_types_preserved(self):
        data=fixtures();base='vehicles/russian/R115_IS-3_auto/'
        for ref,tag in ((base+'normal/lod0/Chassis.model','nodefullVisual'),(base+'track/segment1.model','nodelessVisual')):
            doc=LosslessXML(data[ref]);doc.root.find(tag).text+='.visual_processed';data[ref]=doc.serialize()
        old=dict(data)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            r=build_scaled_chassis(data,'ussr','R115_IS-3_auto_S','ExactLabel',3,'vehicles/private/check',Path(tmp)/'out')
            self.assertEqual(r['block_reasons'],[])
            self.assertEqual(len(r['reference_normalizations']),2)
            self.assertEqual(data,old)
            self.assertEqual(len(r['model_stem_closure_checks']),6)
            for check in r['model_stem_closure_checks']:
                self.assertFalse(check['stem'].endswith('.visual_processed'))
                self.assertTrue((Path(tmp)/'out'/'res'/check['visual']).is_file())
                self.assertTrue((Path(tmp)/'out'/'res'/check['primitives']).is_file())
            model=LosslessXML((Path(tmp)/'out'/'res'/'vehicles/private/check'/base/'normal/lod0/Chassis.model').read_bytes())
            extent=model.root.find('extent');tank=model.root.find('tank')
            self.assertEqual(extent.text,'32');self.assertEqual(model.values[id(extent)].kind,2)
            self.assertEqual(model.values[id(tank)].kind,4)
            self.assertEqual(model.values[id(tank)].payload,b'\x01')

    def test_native_only_reader_rejects_overrides_and_plaintext_visual(self):
        for kw in ({'roots':['cache']},{'vehicle_xml':{'key':'cache.xml'}}):
            with self.assertRaises(ValueError):ResourceSources(native_only=True,**kw)
        data=fixtures();ref='vehicles/russian/R115_IS-3_auto/normal/lod0/Chassis.visual_processed'
        data[ref]=ET.tostring(LosslessXML(data[ref]).root)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            r=build_scaled_chassis(data,'ussr','R115_IS-3_auto_S','ExactLabel',3,'vehicles/private/check',Path(tmp)/'out')
            self.assertEqual(r['status'],'blocked')
            self.assertIn('decoded cache rejected',r['block_reasons'][0])

    def test_native_flat_box_collider_scales_all_length_rows(self):
        data=fixtures();key='scripts/item_defs/vehicles/ussr/R115_IS-3_auto_S.xml'
        data[key]=data[key].replace(b'<trackPair><textureScale>',b'<trackPair><trackDebris><physicalParams><hullCollider><boxCollider>1 0 0 0 2 0 0 0 3 4 5 6</boxCollider></hullCollider><interpolationsCount>1</interpolationsCount></physicalParams></trackDebris><textureScale>')
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            r=build_scaled_chassis(data,'ussr','R115_IS-3_auto_S','ExactLabel',3,'vehicles/private/check',Path(tmp)/'out')
            self.assertEqual(r['block_reasons'],[])
            fragment=ET.fromstring(r['scaled_chassis_xml_bytes'])
            np.testing.assert_array_equal([float(v) for v in fragment.findtext('.//boxCollider').split()],[3,0,0,0,6,0,0,0,9,12,15,18])
            self.assertEqual(fragment.findtext('.//interpolationsCount'),'1')
            self.assertTrue(any(path.endswith('/interpolationsCount[0]') for path in (item['xpath'] for item in r['field_changes'])))

    def test_resource_sources_reads_explicit_root_without_changes(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            root=Path(tmp);(root/'fixture').write_bytes(b'input')
            sources=ResourceSources([root])
            self.assertEqual(sources.read('fixture'),b'input')
            self.assertEqual((root/'fixture').read_bytes(),b'input')
            for ref in ('../escape','C:/active','/absolute'):
                with self.assertRaises(ValueError):sources.read(ref)


if __name__=='__main__':
    unittest.main()
