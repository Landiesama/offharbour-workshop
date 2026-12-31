"""Cutout regression: compare pre-BC pixels, with distinct AM alpha/ANM R."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from tank_workshop.materials import convert_material
from tank_workshop.exporter import export_scene_candidate,build_static_primitives
from tank_workshop.native import import_static_model
from tank_workshop.core import Scene,Mesh,Node


class NativeAlphaTests(unittest.TestCase):
    def fixture(self,root):
        normal=np.zeros((4,4,4),np.uint8)
        normal[:,:,0]=np.arange(16,dtype=np.uint8).reshape(4,4)*13
        normal[:,:,1]=83;normal[:,:,2]=19;normal[:,:,3]=167
        am=np.full((4,4,4),255,np.uint8);am[:,:,3]=255-normal[:,:,0]
        sources={}
        for slot,pixels in [('am',am),('normal',normal)]:
            path=root/(slot+'.png');Image.fromarray(pixels).save(path);sources[slot]=str(path)
        return sources,normal,am

    def capture(self):
        pixels={}
        def write(path,array,**kwargs):
            pixels[str(Path(path).resolve())]=np.array(array).copy()
            return {'compression':kwargs['compression'],'semantic':kwargs['semantic'],'complete_mip_chain':True}
        return pixels,write

    def scene(self,sources,configs):
        scene=Scene()
        mesh=Mesh('mesh','triangle',np.array([[0,0,0],[1,0,0],[0,1,0]],float),np.array([[0,0,1]]*3,float),np.array([[0,0],[1,0],[0,1]],float),np.array([[0,1,2]],np.uint32))
        scene.meshes[mesh.id]=mesh
        for cfg in configs:
            node=Node('track',mesh_id=mesh.id,settings={'material_maps':dict(sources),'material_settings':dict(cfg)})
            scene.nodes[node.uuid]=node
        return scene

    def test_auto_anm_preserves_normal_r_before_compression(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sources,normal,am=self.fixture(root);pixels,write=self.capture()
            with patch('tank_workshop.materials.write_dds',side_effect=write):
                report=convert_material(sources,root/'out',normal_encoding='anm',alpha_test=True)
            expected=normal.copy();expected[:,:,2]=0
            np.testing.assert_array_equal(pixels[report['files']['normal']],expected)
            np.testing.assert_array_equal(pixels[report['files']['am']],am)
            self.assertEqual(report['resolved_alpha_mask_source'],'normal_r')
            self.assertIn('preserved',report['alpha_clip_source'])
            self.assertEqual(report['dds']['normal']['semantic'],'normal99a')
            self.assertEqual(report['dds']['normal']['compression'],'DXT5')
            self.assertEqual(Path(report['files']['normal']).name,'NORMAL.dds')

    def test_explicit_am_alpha_keeps_anm_legacy_override(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sources,normal,am=self.fixture(root);pixels,write=self.capture()
            with patch('tank_workshop.materials.write_dds',side_effect=write):
                report=convert_material(sources,root/'out',normal_encoding='anm',alpha_test=True,alpha_mask_source='am_alpha')
            expected=normal.copy();expected[:,:,0]=am[:,:,3];expected[:,:,2]=0
            np.testing.assert_array_equal(pixels[report['files']['normal']],expected)
            self.assertEqual(report['resolved_alpha_mask_source'],'am_alpha')
            self.assertIn('AM alpha transferred',report['alpha_clip_source'])

    def test_rgb_and_ga_auto_transfer_am_alpha_and_keep_xy(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sources,normal,am=self.fixture(root)
            for encoding in ('rgb','ga'):
                with self.subTest(encoding=encoding):
                    pixels,write=self.capture()
                    with patch('tank_workshop.materials.write_dds',side_effect=write):
                        report=convert_material(sources,root/encoding,normal_encoding=encoding,alpha_test=True)
                    result=pixels[report['files']['normal']]
                    np.testing.assert_array_equal(result[:,:,0],am[:,:,3])
                    np.testing.assert_array_equal(result[:,:,1],normal[:,:,1 if encoding=='rgb' else 3])
                    np.testing.assert_array_equal(result[:,:,3],normal[:,:,0 if encoding=='rgb' else 1])
                    self.assertTrue((result[:,:,2]==0).all())
                    self.assertEqual(report['resolved_alpha_mask_source'],'am_alpha')

    def test_normal_r_explicit_without_normal_fails_before_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sources,_,_=self.fixture(root)
            for enabled in (False,True):
                out=root/str(enabled)
                with patch('tank_workshop.materials.write_dds') as write:
                    with self.assertRaisesRegex(ValueError,'normal_r'):
                        convert_material({'am':sources['am']},out,alpha_test=enabled,alpha_mask_source='normal_r')
                    write.assert_not_called()
                self.assertFalse(out.exists())

    def test_auto_anm_without_normal_uses_am_alpha(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sources,_,am=self.fixture(root);pixels,write=self.capture()
            with patch('tank_workshop.materials.write_dds',side_effect=write):
                report=convert_material({'am':sources['am']},root/'out',normal_encoding='anm',alpha_test=True)
            np.testing.assert_array_equal(pixels[report['files']['normal']][:,:,0],am[:,:,3])
            self.assertEqual(report['resolved_alpha_mask_source'],'am_alpha')

    def test_exporter_source_selection_and_cache_are_separate(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sources,normal,am=self.fixture(root)
            cfg={'normal_encoding':'anm','alpha_test':True,'alpha_clip_source':'normal_r'}
            scene=self.scene(sources,[cfg,dict(cfg,alpha_mask_source='am_alpha'),dict(cfg)])
            node=next(iter(scene.nodes.values()))
            node.settings.update(native_preview_type='skinned_rest_mesh',native_skin_format='BPVT40',native_skin_pose='visual_hierarchy_rest',source_model='track.model')
            pixels,write=self.capture()
            with patch('tank_workshop.materials.write_dds',side_effect=write),patch('tank_workshop.dds.write_dds',side_effect=write):
                report=export_scene_candidate(scene,root/'out',pack=False,geometry=False)
            self.assertEqual(len(report['materials']),2)
            first,second=[entry['conversion'] for entry in report['materials']]
            np.testing.assert_array_equal(pixels[first['files']['normal']][:,:,0],normal[:,:,0])
            np.testing.assert_array_equal(pixels[second['files']['normal']][:,:,0],am[:,:,3])
            self.assertNotEqual(first['files']['normal'],second['files']['normal'])
            self.assertEqual(report['objects'][0]['material_xml'],report['objects'][2]['material_xml'])
            self.assertEqual(report['objects'][0]['preview_source']['type'],'skinned_rest_mesh')
            self.assertIn('skin_weights',report['objects'][0]['export_losses'])
            self.assertFalse(report['runtime_mechanisms_exported'])

    def test_exporter_validates_later_node_before_any_write(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sources,_,_=self.fixture(root)
            invalids=[{'alpha_mask_source':'invalid'},{'alpha_clip_source':'normal_r'},{'normal_encoding':'invalid'},{'ao_channel':'RG'},{'metallic':2}]
            for i,invalid in enumerate(invalids):
                with self.subTest(invalid=invalid):
                    scene=self.scene(sources,[{},invalid]);list(scene.nodes.values())[1].settings['material_maps']={}
                    out=root/('out'+str(i))
                    with patch('tank_workshop.materials.write_dds') as write,patch('tank_workshop.exporter.build_static_primitives') as geometry:
                        with self.assertRaises(ValueError):export_scene_candidate(scene,out,pack=False)
                        write.assert_not_called();geometry.assert_not_called()
                    self.assertFalse(out.exists())

    def test_native_import_records_normal_r_from_declared_layout(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);self.fixture(root)
            (root/'track.model').write_text('<root><nodefullVisual>track</nodefullVisual></root>')
            (root/'track.primitives_processed').write_bytes(build_static_primitives([[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]],[[0,0],[1,0],[0,1]]))
            visual='<root><node><identifier>Scene</identifier></node><renderSet><node>Scene</node><geometry><vertices>vertices</vertices><primitive>indices</primitive><primitiveGroup>0<material><property>normalMap<Texture>normal.png</Texture></property><property>g_useNormalPackDXT1<Bool>{flag}</Bool></property><property>alphaTestEnable<Bool>true</Bool></property></material></primitiveGroup></geometry></renderSet></root>'
            for flag in ('false','true'):
                (root/'track.visual_processed').write_text(visual.format(flag=flag))
                node=import_static_model(Scene(),root/'track.model')[0]
                cfg=node.settings['material_settings']
                self.assertEqual(cfg['normal_encoding'],'anm' if flag=='false' else 'rgb')
                self.assertEqual(cfg.get('alpha_clip_source'),'normal_r' if flag=='false' else None)


    def test_native_alpha_reference_property_and_direct_byte_domain(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);self.fixture(root)
            (root/'track.model').write_text('<root><nodefullVisual>track</nodefullVisual></root>')
            (root/'track.primitives_processed').write_bytes(build_static_primitives([[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]],[[0,0],[1,0],[0,1]]))
            visual='<root><node><identifier>Scene</identifier></node><renderSet><node>Scene</node><geometry><vertices>vertices</vertices><primitive>indices</primitive><primitiveGroup>0<material>{reference}</material></primitiveGroup></geometry></renderSet></root>'
            references=['<property>alphaReference<Int>64</Int></property>','<property>alphaReference<Float>64.0</Float></property>','<alphaReference>64</alphaReference>','<alphaReference><Int>64</Int></alphaReference>']
            for reference in references:
                with self.subTest(reference=reference):
                    (root/'track.visual_processed').write_text(visual.format(reference=reference))
                    node=import_static_model(Scene(),root/'track.model')[0]
                    self.assertEqual(node.settings['material_settings']['alpha_reference'],64)
            for value in ('-1','256','nan'):
                with self.subTest(invalid=value):
                    (root/'track.visual_processed').write_text(visual.format(reference='<alphaReference>'+value+'</alphaReference>'))
                    with self.assertRaisesRegex(ValueError,'0至255'):import_static_model(Scene(),root/'track.model')

    def test_export_alpha_reference_preserves_64_and_explicit_cutoff_priority(self):
        import xml.etree.ElementTree as ET
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);sources,_,_=self.fixture(root)
            configs=[{'alpha_reference':64},{'alpha_reference':99},{},{'alpha_reference':99,'alpha_cutoff':64/255}]
            scene=self.scene(sources,configs)
            list(scene.nodes.values())[1].settings['alpha_cutoff']=64/255
            pixels,write=self.capture()
            with patch('tank_workshop.materials.write_dds',side_effect=write),patch('tank_workshop.dds.write_dds',side_effect=write):
                report=export_scene_candidate(scene,root/'out',pack=False,geometry=False)
            values=[]
            for obj in report['objects']:
                material=ET.fromstring(obj['material_xml'])
                values.append(next(int(prop.findtext('Int')) for prop in material.findall('property') if prop.text=='alphaReference'))
            self.assertEqual(values,[64,64,26,64])
            for field,value in [('alpha_reference',256),('alpha_reference',float('nan')),('alpha_cutoff',1.1)]:
                with self.subTest(invalid=(field,value)):
                    out=root/(field+str(value));invalid_scene=self.scene(sources,[{field:value}])
                    with self.assertRaises(ValueError):export_scene_candidate(invalid_scene,out,pack=False)
                    self.assertFalse(out.exists())


if __name__=='__main__':unittest.main()
