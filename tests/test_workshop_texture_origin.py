"""Native/OBJ row conventions and explicit legacy material reload regressions."""
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace, MethodType
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from tank_workshop.core import Scene
from tank_workshop.exporter import export_scene_candidate
from tank_workshop.native import import_static_model, reload_native_material_maps
from tank_workshop.viewport import Viewport, texture_origin


class TextureOriginTests(unittest.TestCase):
    def test_asymmetric_rows_native_unflipped_obj_flipped_and_cache_separate(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'rows.dds'
            pixels=np.array([[[255,0,0,255],[0,255,0,255]],
                             [[0,0,255,255],[255,255,0,255]]],dtype=np.uint8)
            Image.fromarray(pixels).save(path)
            view=SimpleNamespace(textures={},errors=[])
            uploaded=[]
            with ExitStack() as stack:
                for name in ('glBindTexture','glTexParameteri'):
                    stack.enter_context(patch('tank_workshop.viewport.'+name))
                generate=stack.enter_context(patch('tank_workshop.viewport.glGenTextures',side_effect=[11,12]))
                stack.enter_context(patch('tank_workshop.viewport.glTexImage2D',side_effect=lambda *args: uploaded.append(args[-1])))
                self.assertEqual(Viewport._texture(view,path,'d3d_top_left'),11)
                self.assertEqual(Viewport._texture(view,path),12)
                self.assertEqual(Viewport._texture(view,str(path),'d3d_top_left'),11)
            self.assertEqual(generate.call_count,2)
            self.assertEqual(uploaded,[pixels.tobytes(),pixels[::-1].tobytes()])
            self.assertEqual(set(view.textures),{(str(path),'d3d_top_left',False),(str(path),'obj_bottom_left',True)})
            self.assertEqual(view.errors,[])

    def test_legacy_native_and_explicit_custom_origin(self):
        self.assertEqual(texture_origin({}),'obj_bottom_left')
        self.assertEqual(texture_origin({'source_model':'cache/Hull.model'}),'d3d_top_left')
        self.assertEqual(texture_origin({'source_model':'cache/Hull.model','material_settings':{'texture_origin':'obj_bottom_left'}}),'obj_bottom_left')

    def test_shader_binds_every_channel_with_same_native_origin(self):
        view=SimpleNamespace(shader=1,wire=False,uniforms={},mode='hangar')
        calls=[]
        view._texture=lambda path,origin: calls.append((path,origin)) or 1
        item={'source_model':'cache/Hull.model','material_maps':{slot:slot+'.dds' for slot in ('am','normal','gmm','ao')}}
        with ExitStack() as stack:
            for name in ('glUseProgram','glGetUniformLocation','glUniform1f','glUniform1i','glUniform2f','glActiveTexture','glBindTexture'):
                stack.enter_context(patch('tank_workshop.viewport.'+name))
            self.assertTrue(Viewport.material_shader(view,item))
        self.assertEqual(calls,[(slot+'.dds','d3d_top_left') for slot in ('am','normal','gmm','ao')])


class NativeMaterialReloadTests(unittest.TestCase):
    def fixture(self,root):
        obj=root/'x.obj'
        obj.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nvt .1 .2\nvt .8 .2\nvt .1 .9\nf 1/1 2/2 3/3\n')
        scene=Scene();scene.import_obj(obj)
        report=export_scene_candidate(scene,root/'candidate','CaretMaterial')
        model=root/'candidate'/'staging'/'res'/(report['objects'][0]['resource']+'.model')
        visual=model.with_suffix('.visual_processed')
        xml=ET.parse(visual)
        props=xml.getroot().findall('.//material/property')
        for prop in props:
            if (prop.text or '').strip()=='metallicGlossMap':prop.text=' ^metallicGlossMap '
        xml.write(visual)
        loaded=Scene();node=import_static_model(loaded,model)[0]
        return loaded,node

    def test_caret_gmm_binds_without_replacing_diffuse_or_uvs(self):
        with tempfile.TemporaryDirectory() as directory:
            scene,node=self.fixture(Path(directory));maps=node.settings['material_maps']
            self.assertEqual(set(maps),{'am','normal','gmm','ao'})
            self.assertNotEqual(maps['am'],maps['gmm'])
            self.assertEqual(scene.materials[scene.meshes[node.mesh_id].material].diffuse_map,maps['am'])
            np.testing.assert_allclose(scene.meshes[node.mesh_id].uvs,[[.1,.2],[.8,.2],[.1,.9]])
            self.assertEqual(node.settings['material_settings']['texture_origin'],'d3d_top_left')

    def test_explicit_reload_only_adds_missing_gmm_preserves_user_edits(self):
        with tempfile.TemporaryDirectory() as directory:
            scene,node=self.fixture(Path(directory))
            expected_gmm=node.settings['material_maps'].pop('gmm')
            node.settings['material_settings'].pop('texture_origin')
            node.settings.pop('native_material_index') # legacy project
            node.settings['material_maps']['am']='user_am.dds'
            node.settings['material_settings'].update(roughness=.91,flip_normal_y=True)
            node.settings['preview_texture']='user_override.png'
            parent=scene.add_empty('user parent');node.parent=parent.uuid
            node.position=[2,3,4];node.rotation=[15,25,35];node.scale=[2,3,4]
            mesh=scene.meshes[node.mesh_id];mesh.uvs+=.125
            before=deepcopy(node);uvs=mesh.uvs.copy();material=scene.materials[mesh.material]
            result=reload_native_material_maps(scene,[node.uuid])
            self.assertEqual(result,{'updated':1,'added_gmm':1,'skipped':[]})
            self.assertIs(scene.meshes[node.mesh_id],mesh);self.assertIs(scene.materials[mesh.material],material)
            np.testing.assert_array_equal(mesh.uvs,uvs)
            for field in ('parent','position','rotation','scale','uuid','mesh_id'):
                self.assertEqual(getattr(node,field),getattr(before,field))
            self.assertEqual(node.settings['material_maps'],dict(before.settings['material_maps'],gmm=expected_gmm))
            self.assertEqual(node.settings['material_settings'],dict(before.settings['material_settings'],texture_origin='d3d_top_left'))
            self.assertEqual(node.settings['preview_texture'],'user_override.png')
            self.assertEqual(reload_native_material_maps(scene,[node.uuid])['updated'],0)

    def test_custom_gmm_and_origin_are_preserved_including_explicit_empty_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            scene,node=self.fixture(Path(directory))
            node.settings['material_settings']['texture_origin']='obj_bottom_left'
            for custom in ('user_gmm.dds',''):
                node.settings['material_maps']['gmm']=custom
                before=deepcopy(node.settings)
                self.assertEqual(reload_native_material_maps(scene,[node.uuid])['updated'],0)
                self.assertEqual(node.settings,before)

    def test_unavailable_source_reports_skip_without_mutation(self):
        scene=Scene();node=scene.add_empty('old native')
        node.settings={'source_model':'absent.model','material_maps':{'am':'custom.dds'}}
        before=deepcopy(node.settings)
        report=reload_native_material_maps(scene,[node.uuid])
        self.assertEqual(report['updated'],0);self.assertEqual(len(report['skipped']),1)
        self.assertEqual(node.settings,before)


if __name__=='__main__':unittest.main()
