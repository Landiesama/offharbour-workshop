"""Landing gear UI publishes only binding edits, never preview poses."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from copy import deepcopy
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication
from tank_workshop.app import Window
from tank_workshop.core import Scene, Node, Mesh, uid
from tank_workshop.landing_gear_editor import LandingGearTestDialog


def fixture():
    scene=Scene();root=scene.add_empty('J-5');scene.settings.update(
        vehicle={'name':'J5','display_name':'J-5'},workbench_category='fixed_wing_external',
        fixed_wing={'version':1,'root_id':root.uuid},workflow={'step':'model_import'})
    members={}
    for side,sign in (('l',1),('r',-1)):
        for token,x in (('',1.6),('1',2.13),('2',2.05),('3',.86),('4',1.9),('5',1.82),('6',1.66)):
            name=f'vehicle#gear_{side}{token}_0_0'
            p=np.array([[sign*x,-.05,.3],[sign*(x+.025),-.05,.3],[sign*x,-.025,.325]],dtype=np.float32)
            mesh=Mesh(uid(),name,p,np.tile([0.,1.,0.],(3,1)),np.zeros((3,2)),np.array([[0,1,2]],dtype=np.uint32))
            scene.meshes[mesh.id]=mesh
            node=Node(name=name,parent=root.uuid,mesh_id=mesh.id);scene.nodes[node.uuid]=node
            members[side,token]=node.uuid
    for x,y,ry,rz,tokens in ((2.,0.,23.,0.,('','4','5')),(2.12,-.16,0.,.09,('2',)),(.78,-.13,0.,.87,('3',))):
        pivot=scene.add_empty('AxisPivot_Z');pivot.position=[x,y,.03]
        pivot.rotation=[0.,ry,rz];pivot.settings['rotation_pivot']={'axes':['Z'],'purpose':'unbound'}
        for token in tokens:scene.reparent(members['l',token],pivot.uuid,keep_world=True)
    return scene


class LandingGearEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.inventory=patch.object(Window,'refresh_client_inventory');self.inventory.start()
        self.window=Window();self.window.scene=fixture();self.window.refresh()
        self.window.enter_workbench('fixed_wing_external',editing=True)
        self.dialog=LandingGearTestDialog(self.window)

    def tearDown(self):
        self.dialog.timer.stop();self.dialog.reject();self.dialog.deleteLater()
        self.window.force_close=True;self.window.close();self.window.deleteLater()
        self.app.processEvents();self.inventory.stop()

    def test_preview_never_changes_original_or_candidate_nodes(self):
        before=deepcopy(self.window.scene.nodes);candidate=deepcopy(self.dialog.scene.nodes)
        for value in (1000,500,0,1000,0):self.dialog.slider.setValue(value)
        self.assertEqual(self.window.scene.nodes,before)
        self.assertEqual(self.dialog.scene.nodes,candidate)
        self.assertEqual(self.window.history,[])
        self.assertFalse(self.dialog.viewport.preview_transforms)

    def test_gear_parts_and_six_pivots_are_visible_in_test(self):
        self.assertEqual(len(self.dialog.registry['assemblies']),6)
        self.assertEqual(len(self.dialog.member_ids),14)
        self.assertEqual(len(self.dialog.pivot_ids),6)
        self.dialog.gear_only.setChecked(True)
        visible={item['id'] for item in self.dialog.viewport.items if item['visible']}
        self.assertEqual(visible,self.dialog.member_ids|self.dialog.pivot_ids)
        self.dialog.deploy_button.click()
        self.assertEqual(self.dialog.fraction,1.)
        self.assertTrue(self.dialog.viewport.preview_transforms)
        self.dialog.retract_button.click()
        self.assertEqual(self.dialog.fraction,0.)

    def test_animation_cycles_and_stops_on_close(self):
        self.dialog.auto_button.setChecked(True)
        self.assertTrue(self.dialog.timer.isActive())
        from tank_workshop.landing_gear import sequence_duration
        duration=sequence_duration(self.dialog.registry)
        with patch.object(self.dialog,'clock') as clock:
            clock.elapsed.return_value=duration*1000
            self.dialog.animate();self.assertEqual(self.dialog.fraction,1.)
            clock.elapsed.return_value=duration*2000
            self.dialog.animate();self.assertEqual(self.dialog.fraction,0.)
        self.dialog.reject();self.assertFalse(self.dialog.timer.isActive())

    def test_apply_is_one_undoable_binding_transaction_not_deployed_pose(self):
        original=self.window.scene;original_nodes=deepcopy(original.nodes)
        self.dialog.slider.setValue(1000)
        self.assertTrue(self.dialog.apply_binding())
        self.assertEqual(len(self.window.history),1)
        self.assertTrue(self.window.dirty)
        self.assertFalse(self.dialog.apply_button.isEnabled())
        self.assertEqual(original.nodes,original_nodes)
        for uid in original_nodes:
            if uid in self.dialog.member_ids and self.window.scene.nodes[uid].parent in self.dialog.pivot_ids:
                continue
            np.testing.assert_allclose(self.window.scene.world_matrix(uid),original.world_matrix(uid),atol=1e-9)
        self.window.undo()
        self.assertEqual(self.window.scene.nodes,original_nodes)
        self.assertNotIn('landing_gear',self.window.scene.settings['fixed_wing'])
        self.window.redo()
        self.assertIn('landing_gear',self.window.scene.settings['fixed_wing'])

    def test_existing_configuration_opens_without_another_mirror(self):
        self.dialog.apply_binding()
        again=LandingGearTestDialog(self.window)
        try:
            self.assertFalse(again.pending)
            self.assertEqual(len(again.scene.nodes),len(self.window.scene.nodes))
            self.assertFalse(again.apply_button.isEnabled())
        finally:again.reject();again.deleteLater()

    def test_hand_posed_main_is_captured_and_doors_are_not_recalibrated(self):
        from tank_workshop.core import compose
        self.dialog.apply_binding()
        registry=self.window.scene.settings['fixed_wing']['landing_gear']
        main=next(a for a in registry['assemblies'] if a['side']=='l' and a['label']=='主支柱')
        pivot=self.window.scene.nodes[main['pivot_id']]
        pivot.rotation[2]=86.92040337609087
        endpoint=compose(pivot).copy()
        for assembly in registry['assemblies']:
            if assembly['side']=='l' and assembly['label']!='主支柱':
                self.window.scene.nodes[assembly['pivot_id']].rotation[2]=115.
        again=LandingGearTestDialog(self.window)
        try:
            self.assertTrue(again.pending)
            self.assertTrue(again.manual)
            captured=next(a for a in again.registry['assemblies'] if a['pivot_id']==main['pivot_id'])
            np.testing.assert_allclose(captured['deployed_local_matrix'],endpoint,atol=1e-9)
            for assembly in again.registry['assemblies']:
                if assembly['label']!='主支柱':
                    self.assertNotIn('deployed_local_matrix',assembly)
                    np.testing.assert_allclose(compose(again.scene.nodes[assembly['pivot_id']]),assembly['base_local_matrix'],atol=1e-9)
            again.deploy_button.click();self.assertEqual(again.fraction,1.)
            self.assertIn('手动姿态',again.deploy_button.text())
        finally:again.reject();again.deleteLater()

    def test_dialog_ctrl_s_saves_configuration_not_preview(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.dialog.setModal(True); self.dialog.show()
        self.app.setActiveWindow(self.dialog)
        self.dialog.viewport.setFocus(); self.app.processEvents()
        self.dialog.set_fraction(1.)
        with patch.object(self.window,'save',return_value=True) as save:
            QTest.keyClick(self.dialog.viewport,Qt.Key.Key_S,Qt.KeyboardModifier.ControlModifier)
            self.app.processEvents()
        save.assert_called_once_with()
        self.assertFalse(self.dialog.pending)
        from tank_workshop.core import compose
        for assembly in self.dialog.registry['assemblies']:
            np.testing.assert_allclose(compose(self.window.scene.nodes[assembly['pivot_id']]),assembly['base_local_matrix'],atol=1e-9)

    def test_workbench_step_dispatches_to_fixed_wing_gear_test(self):
        with patch('tank_workshop.landing_gear_editor.run_landing_gear_test') as run:
            self.window.select_workbench_step(1)
        run.assert_called_once_with(self.window,auto_play=False)

if __name__=='__main__':unittest.main()
