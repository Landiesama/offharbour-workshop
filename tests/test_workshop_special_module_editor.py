import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest,copy,json
import numpy as np
from PySide6.QtWidgets import QApplication
from tank_workshop.core import Scene
from tank_workshop.armor_editor import ArmorEditorDialog,normalize_surfaces,armor_color_range,SPECIAL_MODULE_COLOR,plate_color


def module_surface(name='s_leftTrack',role='chassis',thickness=20):
    return {'id':role+':native:1','name':name,'shape_name':name,'provenance':'havok','positions':[[0,0,0],[1,0,0],[0,1,0]],'indices':[[0,1,2]],'thickness':[thickness],'armor_types':['armor'],'material_ids':[0]}


class SpecialModuleDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_old_track_cache_migrates_to_blue_module_without_scene_mutation(self):
        scene=Scene();scene.settings['armor_surfaces']=[module_surface()];before=copy.deepcopy(scene.settings)
        d=ArmorEditorDialog(None,scene);s=d.surfaces[0];self.assertEqual(s['armor_types'],['special_module']);self.assertFalse(s['face_behaviors'][0]['vehicle_hp_damage']);self.assertTrue(s['face_behaviors'][0]['module_damage']);self.assertTrue(s['face_behaviors'][0]['collidable'])
        d.select_face((s['id'],0));self.assertEqual(d.armor_type_combo.currentData(),'special_module');self.assertIn('不直接扣车体血量',d.hit_behavior_label.text());self.assertIn('模块阻挡',d.thickness_label.text());np.testing.assert_allclose(d.viewport._face_buffers[s['id']][1][0],SPECIAL_MODULE_COLOR);d.reject();self.assertEqual(scene.settings,before)
    def test_special_module_saved_reopened_and_explicit_armor_override_persists(self):
        scene=Scene();d=ArmorEditorDialog(None,scene,[module_surface('s_gun','gun',30)]);s=d.surfaces[0];d.select_face((s['id'],0));d.thickness_spin.setValue(35);d.apply_selected();d.accept();scene.settings=json.loads(json.dumps(scene.settings));again=ArmorEditorDialog(None,scene)
        self.assertEqual(again.surfaces[0]['armor_types'],['special_module']);self.assertFalse(again.surfaces[0]['face_behaviors'][0]['vehicle_hp_damage'])
        again.select_face((s['id'],0));again.armor_type_combo.setCurrentIndex(0);again.apply_selected();again.accept();last=ArmorEditorDialog(None,scene);self.assertEqual(last.surfaces[0]['armor_types'],['armor']);self.assertTrue(last.surfaces[0]['face_behaviors'][0]['vehicle_hp_damage'])
    def test_special_module_not_in_armor_color_extremes(self):
        track=module_surface(thickness=999);track['armor_types']=['special_module'];hull=module_surface('s_armor_1','hull',150)
        self.assertEqual(armor_color_range([track,hull]),(150.,150.));self.assertEqual(normalize_surfaces([track])[0]['armor_types'],['special_module'])
    def test_exact_barrel_defaults_to_external_and_gun_armor_plate_stays_hp(self):
        scene=Scene();barrel=module_surface('s_gun','gun',20);plate=dict(module_surface('s_armor_1','gun',120),id='gun:native:2')
        d=ArmorEditorDialog(None,scene,[barrel,plate]);b,p=d.surfaces
        self.assertEqual(b['armor_types'],['special_module']);self.assertEqual(p['armor_types'],['armor']);self.assertTrue(p['face_behaviors'][0]['vehicle_hp_damage'])
        d.select_face((p['id'],0));d.armor_type_combo.setCurrentIndex(d.armor_type_combo.findData('special_module'));d.apply_selected();self.assertFalse(p['face_behaviors'][0]['vehicle_hp_damage']);d.accept()
        again=ArmorEditorDialog(None,scene);self.assertEqual([s['armor_types'] for s in again.surfaces],[['special_module'],['special_module']]);again.reject()
    def test_thickness_only_override_does_not_undo_native_module_class(self):
        scene=Scene();s=module_surface();scene.settings={'armor_surfaces':[s],'armor_design':{'overrides':{s['id']:{'0':{'thickness':25}}}}};d=ArmorEditorDialog(None,scene);self.assertEqual(d.surfaces[0]['armor_types'],['special_module']);self.assertEqual(d.surfaces[0]['thickness'],[25.])

if __name__=='__main__':unittest.main()
