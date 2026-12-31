"""Hit type owns the whole fill, and user overrides survive native defaults."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from copy import deepcopy
import numpy as np
from PySide6.QtWidgets import QApplication
from tank_workshop.core import Scene
from tank_workshop.armor_editor import ArmorEditorDialog,SPECIAL_MODULE_COLOR,SPACED_ARMOR_COLOR,plate_color,hit_surface_color
from tank_workshop.hit_categories import migrate_hit_categories


def surface(role='hull',kind='armor',mm=80):
    return {'id':role+':test','provenance':'havok','role':role,'shape_name':'s_armor_1','positions':[[0,0,0],[1,0,0],[1,1,0],[0,1,0]],'indices':[[0,1,2],[0,2,3]],'thickness':[mm,mm],'material_ids':[1,1],'armor_types':[kind,kind]}


class ArmorCategoryFillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_module_entire_fill_is_blue_for_all_thicknesses(self):
        for mm in (None,0,20,500,1000):
            with self.subTest(mm=mm):
                track=surface('chassis',mm=mm);track['shape_name']='s_leftTrack'
                d=ArmorEditorDialog(None,Scene(),[track])
                self.assertEqual(d.surfaces[0]['armor_types'],['special_module']*2)
                np.testing.assert_allclose(d.viewport._face_buffers['chassis:test'][1],np.tile(SPECIAL_MODULE_COLOR,(6,1)),atol=1e-7);d.reject()
    def test_spaced_entire_fill_is_distinct_and_armor_keeps_thickness(self):
        d=ArmorEditorDialog(None,Scene(),[surface(kind='spaced')])
        np.testing.assert_allclose(d.viewport._face_buffers['hull:test'][1],np.tile(SPACED_ARMOR_COLOR,(6,1)),atol=1e-7)
        self.assertFalse(np.allclose(SPACED_ARMOR_COLOR,SPECIAL_MODULE_COLOR));self.assertFalse(np.allclose(SPACED_ARMOR_COLOR,plate_color(80)))
        self.assertEqual(hit_surface_color(0,'armor'),(0.,1.,0.));self.assertEqual(hit_surface_color(500,'armor'),(.65,.15,1.));d.reject()
    def test_only_exact_track_and_barrel_names_default_to_external(self):
        for role,shape in (('chassis','s_leftTrack'),('chassis','s_rightTrack'),('gun','s_gun'),('gun','s_gunBreech')):
            original=surface(role);original['shape_name']=shape;copy=deepcopy(original);s=migrate_hit_categories([original])[0]
            self.assertEqual(s['armor_types'],['special_module']*2);self.assertTrue(all(not b['vehicle_hp_damage'] for b in s['face_behaviors']));self.assertEqual(original,copy)
        wheeled=surface('chassis');wheeled['shape_name']='s_armor_9';s=migrate_hit_categories([wheeled])[0]
        self.assertEqual(s['armor_types'],['armor']*2);self.assertTrue(all(b['vehicle_hp_damage'] for b in s['face_behaviors']))
    def test_category_edits_update_entire_fill_and_save_manual_override(self):
        scene=Scene();barrel=surface('gun');barrel['shape_name']='s_gun';d=ArmorEditorDialog(None,scene,[barrel]);self.assertEqual(d.surfaces[0]['armor_types'],['special_module']*2);d.select_face(('gun:test',0))
        for kind,color in [('spaced',SPACED_ARMOR_COLOR),('armor',plate_color(80)),('special_module',SPECIAL_MODULE_COLOR)]:
            d.armor_type_combo.setCurrentIndex(d.armor_type_combo.findData(kind));d.apply_selected();np.testing.assert_allclose(d.viewport._face_buffers['gun:test'][1],np.tile(color,(6,1)),atol=1e-7)
        d.armor_type_combo.setCurrentIndex(d.armor_type_combo.findData('armor'));d.apply_selected();d.accept()
        again=ArmorEditorDialog(None,scene);self.assertEqual(again.surfaces[0]['armor_types'],['armor']*2);np.testing.assert_allclose(again.viewport._face_buffers['gun:test'][1],np.tile(plate_color(80),(6,1)),atol=1e-7);again.reject()
    def test_mixed_face_classifications_have_separate_fills(self):
        s=surface();s['armor_types']=['spaced','special_module'];d=ArmorEditorDialog(None,Scene(),[s]);colors=d.viewport._face_buffers['hull:test'][1]
        np.testing.assert_allclose(colors[:3],np.tile(SPACED_ARMOR_COLOR,(3,1)),atol=1e-7);np.testing.assert_allclose(colors[3:],np.tile(SPECIAL_MODULE_COLOR,(3,1)),atol=1e-7);d.reject()

if __name__=='__main__':unittest.main()
