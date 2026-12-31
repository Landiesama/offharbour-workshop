import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from copy import deepcopy
from pathlib import Path
import tempfile,unittest
from PySide6.QtWidgets import QApplication,QPushButton
from tank_workshop.core import Scene
from tank_workshop.gui_presets import apply_gui_preset,PRESET_ID

def scene_fixture():
    s=Scene();n=s.add_empty('native chassis');n.position=[1,2,3];n.scale=[2,2,2]
    n.settings={'instance_id':'base-1','source_model':'cache/Chassis.model','source_part':{'role':'chassis','nation':'ussr','vehicle':'R115_IS-3_auto_S','label':'Chassis_R115_IS-3_auto_S','model':'vehicles/russian/R115_IS-3_auto/normal/lod0/Chassis.model'},'material_settings':{'normal_encoding':'anm','alpha_reference':64},'material_maps':{'am':'user.dds'}}
    return s,n

class GuiPresetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_new_native_chassis_enables_physics_without_fixed_test_values(self):
        s,n=scene_fixture();pose=(list(n.position),list(n.rotation),list(n.scale));r=apply_gui_preset(s)
        self.assertTrue(r['physical_default_added']);self.assertTrue(s.settings['physical_chassis']['enabled']);self.assertEqual(s.settings['physical_chassis']['upper_body_offset'],[0,0,0]);self.assertEqual(s.settings['physical_chassis']['anchor_policy'],'align_scene_preserve_wheels');self.assertEqual(pose,(n.position,n.rotation,n.scale))
        self.assertEqual(s.settings['export_normal_sign'],-1);self.assertEqual(s.settings['normal_conversion_rule'],'wot_N_only_v1')
        self.assertEqual(n.settings['material_settings']['alpha_reference'],64);self.assertEqual(n.settings['material_settings']['alpha_clip_source'],'normal_r')
    def test_preset_preserves_explicit_geometry_normal_rule(self):
        s=Scene();s.settings.update(export_normal_sign=1,normal_conversion_rule='source_N_legacy')
        apply_gui_preset(s)
        self.assertEqual(s.settings['export_normal_sign'],1)
        self.assertEqual(s.settings['normal_conversion_rule'],'source_N_legacy')

    def test_reapply_is_idempotent(self):
        s,n=scene_fixture();apply_gui_preset(s);before=deepcopy(s.settings);nodes=deepcopy(n.settings);apply_gui_preset(s);self.assertEqual(s.settings,before);self.assertEqual(n.settings,nodes)
    def test_explicit_static_offsets_battle_and_material_overrides_preserved(self):
        s,n=scene_fixture();s.settings['physical_chassis']={'enabled':False,'upper_body_offset':[0,-.3,0],'anchor_policy':'custom'};s.settings['battle_mount']={'separate':True,'turret_joint':[1,2,3]}
        n.settings['material_settings'].update(alpha_mask_source='am_alpha',texture_origin='obj_bottom_left');before=deepcopy(s.settings);materials=deepcopy(n.settings);apply_gui_preset(s)
        self.assertEqual(s.settings['physical_chassis'],before['physical_chassis']);self.assertEqual(s.settings['battle_mount'],before['battle_mount']);self.assertEqual(n.settings['material_maps'],materials['material_maps']);self.assertEqual(n.settings['material_settings']['alpha_mask_source'],'am_alpha');self.assertEqual(n.settings['material_settings']['texture_origin'],'obj_bottom_left')
    def test_obj_and_native_reference_routes_do_not_gain_physical_flag(self):
        s=Scene();apply_gui_preset(s);self.assertNotIn('physical_chassis',s.settings)
        native,n=scene_fixture();native.settings['native_parts']=[n.settings['source_part']];apply_gui_preset(native);self.assertNotIn('physical_chassis',native.settings)
    def test_save_reopen_retains_version_and_policies(self):
        s,n=scene_fixture();n.settings['material_maps']={};apply_gui_preset(s)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'preset.wotproj';s.save(p);again=Scene.load(p);self.assertEqual(again.settings,s.settings);self.assertEqual(again.settings['gui_presets'][PRESET_ID]['version'],1)
    def test_window_new_project_and_old_project_apply_entry(self):
        from tank_workshop.app import Window
        w=Window();self.assertIn(PRESET_ID,w.scene.settings['gui_presets']);button=w.findChild(QPushButton,'apply_validated_gui_preset');self.assertIsNotNone(button)
        self.assertIsNotNone(w.findChild(QPushButton,'manage_installed_mods_button'))
        s,n=scene_fixture();w.scene=s;w.refresh();self.assertNotIn('physical_chassis',s.settings);w.apply_validated_gui_preset();self.assertTrue(s.settings['physical_chassis']['enabled']);self.assertIn('已验证',w.gui_preset_status.text());w.force_close=True;w.close()
    def test_preset_instances_do_not_share_mutable_offset(self):
        a,n=scene_fixture();b,m=scene_fixture();apply_gui_preset(a);apply_gui_preset(b);a.settings['physical_chassis']['upper_body_offset'][1]=4;self.assertEqual(b.settings['physical_chassis']['upper_body_offset'],[0,0,0])

if __name__=='__main__':unittest.main()
