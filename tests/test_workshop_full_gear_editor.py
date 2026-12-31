"""Front bindings join the existing rear-gear preview and undo transaction."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from copy import deepcopy
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication
from tank_workshop.app import Window
from tank_workshop.core import Scene
from tank_workshop.landing_gear import assembly_progress,preview_matrices,sequence_duration
from tank_workshop.landing_gear_editor import LandingGearTestDialog

SOURCE=Path(__file__).resolve().parents[1]/'模组工程/固定翼/J-5-外侧舱盖120度联动.wotproj'

@unittest.skipUnless(SOURCE.is_file(),'Actual manually posed front-gear fixture unavailable')
class FullLandingGearEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.inventory=patch.object(Window,'refresh_client_inventory');self.inventory.start()
        self.window=Window();self.window.scene=Scene.load(SOURCE)
        self.window.refresh();self.window.enter_workbench('fixed_wing_external',editing=True)
        self.original=deepcopy(self.window.scene.nodes)
        self.dialog=LandingGearTestDialog(self.window)

    def tearDown(self):
        self.dialog.reject();self.dialog.deleteLater()
        self.window.force_close=True;self.window.close();self.window.deleteLater()
        self.app.processEvents();self.inventory.stop()

    def test_combined_table_has_front_main_and_both_doors_without_extra_geometry(self):
        self.assertTrue(self.dialog.has_front)
        self.assertTrue(self.dialog.pending)
        self.assertEqual(self.dialog.table.rowCount(),9)
        self.assertEqual(len(self.dialog.pivot_ids),9)
        self.assertEqual(len(self.dialog.member_ids),20)
        self.assertEqual(len(self.dialog.scene.meshes),60)
        self.assertEqual(len(self.dialog.scene.nodes),len(self.original)+1)
        self.dialog.gear_only.setChecked(True)
        visible={item['id'] for item in self.dialog.viewport.items if item['visible']}
        self.assertEqual(visible,self.dialog.member_ids|self.dialog.pivot_ids)
        self.assertEqual(self.window.scene.nodes,self.original)

    def test_front_and_rear_main_share_progress_and_reach_original_manual_endpoints(self):
        front=self.dialog.registry['front']['assemblies']
        frontmain=next(a for a in front if a['timing_role']=='main')
        rearmain=next(a for a in self.dialog.registry['assemblies'] if a['label']=='主支柱')
        for fraction in (0.,.1,.36,.5,.9,1.,.5,0.):
            self.dialog.slider.setValue(round(fraction*1000))
            self.assertEqual(assembly_progress(self.dialog.registry,frontmain,fraction),assembly_progress(self.dialog.registry,rearmain,fraction))
        deployed=preview_matrices(self.dialog.scene,1.)
        for assembly in front:
            if assembly['pivot_id'] not in self.original:continue
            for uid in assembly['members']+[assembly['pivot_id']]:
                np.testing.assert_allclose(deployed[uid],self.window.scene.world_matrix(uid),atol=1e-8)
        self.assertAlmostEqual(sequence_duration(self.dialog.registry),6.268275691409072,places=9)
        self.assertEqual(self.window.scene.nodes,self.original)

    def test_apply_is_one_transaction_and_reopening_does_not_mirror_again(self):
        self.dialog.set_fraction(1.)
        self.assertTrue(self.dialog.apply_binding())
        self.assertEqual(len(self.window.history),1)
        self.assertIn('front',self.window.scene.settings['fixed_wing']['landing_gear'])
        again=LandingGearTestDialog(self.window)
        try:
            self.assertFalse(again.pending)
            self.assertEqual(len(again.scene.nodes),len(self.dialog.scene.nodes))
        finally:again.reject();again.deleteLater()
        self.window.undo();self.assertEqual(self.window.scene.nodes,self.original)
        self.assertNotIn('front',self.window.scene.settings['fixed_wing']['landing_gear'])
        self.window.redo();self.assertIn('front',self.window.scene.settings['fixed_wing']['landing_gear'])

if __name__=='__main__':unittest.main()
