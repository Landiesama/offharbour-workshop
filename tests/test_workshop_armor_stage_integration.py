"""Armor-stage transition and transactional native-collision handoff."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import xml.etree.ElementTree as ET
from tank_workshop.core import Scene
from tank_workshop.armor_binding import apply_native_armor
from tank_workshop.design_workflow import run_armor_stage
import test_workshop_design_workflow as flow
import test_workshop_armor_native_export as native

class ArmorStageIntegrationTests(unittest.TestCase):
    def test_linear_entry_skips_intro_and_commits_armor_without_changing_pose(self):
        scene=Scene();node=scene.add_empty('user assembly');node.position=[2,3,4];pose=scene.world_matrix(node.uuid).copy()
        parent=SimpleNamespace(scene=scene,wizard_sources=Mock(return_value=object()),snapshot=Mock(),mark_dirty=Mock(),refresh=Mock(),log=SimpleNamespace(appendPlainText=Mock()))
        def editor(_parent,working,surfaces):return flow.FakeEditor(working,surfaces,result=1)
        with patch('tank_workshop.design_workflow._intro',side_effect=AssertionError('linear flow already selected armor')),patch('tank_workshop.design_workflow._load_native',return_value=[deepcopy(flow.SURFACE)]),patch('tank_workshop.design_workflow._editor',side_effect=editor):
            self.assertTrue(run_armor_stage(parent,show_intro=False))
        self.assertNotIn('armor_native_enabled',scene.settings);self.assertEqual(scene.settings['workflow_stage'],'armor_done')
        import numpy as np
        np.testing.assert_array_equal(scene.world_matrix(node.uuid),pose)
    def test_face_edit_enables_native_armor_output(self):
        scene=Scene();node=scene.add_empty('assembly')
        parent=SimpleNamespace(scene=scene,wizard_sources=Mock(return_value=object()),snapshot=Mock(),mark_dirty=Mock(),refresh=Mock(),log=SimpleNamespace(appendPlainText=Mock()))
        def editor(_parent,working,surfaces):
            fake=flow.FakeEditor(working,surfaces,result=1)
            def accept():
                surface=deepcopy(surfaces[0]);surface['id']='native:hull'
                working.settings['armor_surfaces']=[surface]
                working.settings['armor_design']={'overrides':{'native:hull':{'0':{'thickness':150,'armor_type':'spaced'}}}}
                working.settings['armor_surfaces'][0]['thickness'][0]=150
                working.settings['armor_surfaces'][0]['armor_types'][0]='spaced'
                return 1
            fake.exec=accept
            return fake
        with patch('tank_workshop.design_workflow._intro',side_effect=AssertionError('linear entry')),patch('tank_workshop.design_workflow._load_native',return_value=[deepcopy(flow.SURFACE)]),patch('tank_workshop.design_workflow._editor',side_effect=editor):
            self.assertTrue(run_armor_stage(parent,show_intro=False))
        self.assertTrue(scene.settings['armor_native_enabled'])
        self.assertEqual(scene.settings['armor_design']['overrides']['native:hull']['0']['thickness'],150)
    def test_cancel_of_linear_armor_keeps_settings_and_original_pose(self):
        scene=Scene();node=scene.add_empty('existing');node.scale=[3,3,3];original=deepcopy(scene.settings)
        parent=SimpleNamespace(scene=scene,wizard_sources=Mock(),snapshot=Mock(),mark_dirty=Mock(),refresh=Mock(),log=SimpleNamespace(appendPlainText=Mock()))
        with patch('tank_workshop.design_workflow._load_native',return_value=[deepcopy(flow.SURFACE)]),patch('tank_workshop.design_workflow._editor',side_effect=lambda parent,working,surfaces:flow.FakeEditor(working,surfaces,result=0)):
            self.assertFalse(run_armor_stage(parent,show_intro=False))
        self.assertEqual(scene.settings,original);self.assertEqual(node.scale,[3,3,3]);parent.snapshot.assert_not_called()
    def test_collision_binding_prepares_then_commits_only_private_paths(self):
        scene,_,_,plan=native.setup_scene();sources=native.Sources();vehicle=native.target_xml();before=ET.tostring(vehicle);files={'keep.bin':b'keep'}
        with patch('tank_workshop.armor_native_export.transform_havok',side_effect=native.writer),patch('tank_workshop.armor_native_export.decode_havok_mesh',side_effect=native.decoded):
            replacement,report=apply_native_armor(scene,sources,'ussr','ArmorBinding',vehicle,files,plan)
        self.assertEqual(ET.tostring(vehicle),before);self.assertIsNot(replacement,vehicle);self.assertEqual(files['keep.bin'],b'keep');self.assertEqual(report['private_file_count'],4)
        self.assertNotIn('private_files',report);self.assertNotIn('vehicle_xml',report)
        import json
        json.dumps(report)
    def test_collision_binding_failure_does_not_commit_partial_files(self):
        scene,_,_,plan=native.setup_scene();source=native.Sources();source.files.clear();vehicle=native.target_xml();before=ET.tostring(vehicle);files={'keep.bin':b'keep'}
        with self.assertRaises(ValueError):apply_native_armor(scene,source,'ussr','ArmorBinding',vehicle,files,plan)
        self.assertEqual(files,{'keep.bin':b'keep'});self.assertEqual(ET.tostring(vehicle),before)

if __name__=='__main__':unittest.main()
