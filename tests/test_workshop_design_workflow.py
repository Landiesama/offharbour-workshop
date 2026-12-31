"""Workflow orchestration tests use mock dialogs, never create a GL viewport."""
from copy import deepcopy
from pathlib import Path
import pickle
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from tank_workshop.core import Mesh, Node, Scene
from tank_workshop import design_workflow as workflow


SURFACE = dict(id='native:hull', name='hull', provenance='havok',
               source='vehicles/hull.havok', positions=[[0, 0, 0], [1, 0, 0], [0, 1, 0]],
               indices=[[0, 1, 2]], thickness=[100], armor_types=['armor'], material_ids=[1])


class Signal:
    def __init__(self):
        self.callbacks = []

    def connect(self, callback):
        self.callbacks.append(callback)

    def emit(self):
        for callback in self.callbacks:
            callback()


class FakeEditor:
    def __init__(self, scene, surfaces, result=1, action=None):
        self.scene = scene
        self.surfaces = deepcopy(surfaces)
        self.result = result
        self.action = action
        self.native_load_requested, self.obj_import_requested = Signal(), Signal()
        self.status_label = SimpleNamespace(setText=Mock())
        self.changed = False

    def set_surfaces(self, surfaces):
        self.surfaces = deepcopy(surfaces)

    def has_changes(self):
        return self.changed

    def exec(self):
        if self.action:
            self.action(self)
        if self.result == 1:
            self.scene.settings['armor_surfaces'] = deepcopy(self.surfaces)
        return self.result


class DesignWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.scene = Scene()
        self.scene.settings = dict(vehicle={'name': 'TestTank'}, native_parts=[{'role': 'hull'}],
                                   native_mounts={'hull': [0, 1, 0]}, user_unsaved={'position': [9, 8, 7]})
        self.scene.add_empty('existing')
        self.parent = SimpleNamespace(scene=self.scene, wizard_sources=Mock(return_value=object()),
                                      snapshot=Mock(), mark_dirty=Mock(), refresh=Mock(),
                                      log=SimpleNamespace(appendPlainText=Mock()),
                                      save=Mock(), export_tap=Mock(), project=None)
        self.editor = None

    def run_armor(self, result=1, action=None, loader=None):
        def editor(parent, scene, surfaces):
            self.editor = FakeEditor(scene, surfaces, result=result, action=action)
            return self.editor
        with patch.object(workflow, '_intro', return_value=SimpleNamespace(exec=lambda: 1)), \
                patch.object(workflow, '_editor', side_effect=editor), \
                patch.object(workflow, '_load_native', side_effect=loader or (lambda *_: [deepcopy(SURFACE)])):
            return workflow.run_armor_stage(self.parent)

    def test_intro_cancel_does_not_load_or_edit(self):
        before = pickle.dumps(self.scene)
        with patch.object(workflow, '_intro', return_value=SimpleNamespace(exec=lambda: 0)), \
                patch.object(workflow, '_editor') as editor:
            self.assertFalse(workflow.run_armor_stage(self.parent))
        self.assertEqual(pickle.dumps(self.scene), before)
        self.parent.wizard_sources.assert_not_called()
        self.parent.snapshot.assert_not_called()
        editor.assert_not_called()

    def test_editor_cancel_is_atomic_even_if_editor_changes_working_scene(self):
        before = pickle.dumps(self.scene)
        def edit(editor):
            editor.scene.settings['user_unsaved']['position'] = [0, 0, 0]
            editor.scene.nodes.clear()
        self.assertFalse(self.run_armor(result=0, action=edit))
        self.assertEqual(pickle.dumps(self.scene), before)
        self.parent.snapshot.assert_not_called()
        self.parent.mark_dirty.assert_not_called()

    def test_accept_snapshots_before_commit_and_preserves_geometry(self):
        old_settings = deepcopy(self.scene.settings)
        old_nodes = self.scene.nodes
        self.parent.snapshot.side_effect = lambda: self.assertEqual(self.scene.settings, old_settings)
        self.assertTrue(self.run_armor())
        self.assertIs(self.scene.nodes, old_nodes)
        self.assertEqual(self.scene.settings['workflow_stage'], 'armor_done')
        self.assertEqual(self.scene.settings['armor_surfaces'], [SURFACE])
        self.assertEqual(self.scene.settings['user_unsaved'], old_settings['user_unsaved'])
        self.parent.snapshot.assert_called_once_with()
        self.parent.mark_dirty.assert_called_once_with()
        self.parent.refresh.assert_called_once_with()

    def test_saved_surfaces_and_overrides_take_priority_over_auto_native_load(self):
        self.scene.settings.update(armor_surfaces=[deepcopy(SURFACE)],
                                   armor_design={'schema': 1, 'overrides': {'native:hull': {'0': {'thickness': 50}}}})
        loader = Mock(side_effect=AssertionError('should not reload'))
        self.assertTrue(self.run_armor(loader=loader))
        loader.assert_not_called()
        self.parent.wizard_sources.assert_not_called()
        self.assertEqual(self.scene.settings['armor_design']['overrides']['native:hull']['0']['thickness'], 50)

    def test_source_error_keeps_original_scene_and_opens_empty_editor_with_status(self):
        before = pickle.dumps(self.scene)
        self.parent.wizard_sources.side_effect = ValueError('missing source')
        self.assertFalse(self.run_armor(result=0))
        self.assertEqual(self.editor.surfaces, [])
        self.assertIn('missing source', self.editor.status_label.setText.call_args.args[0])
        self.assertEqual(pickle.dumps(self.scene), before)

    def test_loader_partial_mutation_does_not_leak_on_failure(self):
        def broken(scene, _sources):
            scene.settings['native_broken'] = True
            scene.nodes.clear()
            raise ValueError('decoder failed')
        self.assertTrue(self.run_armor(loader=broken))
        self.assertNotIn('native_broken', self.scene.settings)
        self.assertEqual(len(self.scene.nodes), 1)
        self.assertEqual(self.scene.settings['armor_surfaces'], [])

    def test_explicit_reload_replaces_surfaces_only_after_confirmation(self):
        self.scene.settings.update(armor_surfaces=[deepcopy(SURFACE)],
                                   armor_design={'overrides': {'native:hull': {'0': {'thickness': 60}}}})
        loader = Mock(return_value=[dict(SURFACE, id='reloaded')])
        def action(editor):
            editor.native_load_requested.emit()
        with patch.object(workflow, '_confirm_reset', return_value=False):
            self.assertTrue(self.run_armor(action=action, loader=loader))
        loader.assert_not_called()
        with patch.object(workflow, '_confirm_reset', return_value=True):
            self.assertTrue(self.run_armor(action=action, loader=loader))
        self.assertEqual(self.scene.settings['armor_surfaces'][0]['id'], 'reloaded')
        self.assertEqual(self.scene.settings['armor_design']['overrides'], {})

    def test_native_loader_list_and_dict_forms(self):
        loader = Mock(return_value={'surfaces': [SURFACE], 'warnings': []})
        module = SimpleNamespace(load_vehicle_havok_surfaces=loader)
        with patch.dict('sys.modules', {'tank_workshop.havok_mesh': module}):
            result = workflow._load_native(self.scene, object())
            self.assertEqual(result, [SURFACE])
            self.assertIsNot(result[0], SURFACE)
            loader.return_value = [SURFACE]
            self.assertEqual(workflow._load_native(self.scene, object()), [SURFACE])
            loader.return_value = ([SURFACE], {'errors': ['gun resource missing']})
            self.assertEqual(workflow._load_native(self.scene, object()), [SURFACE])
            self.assertIn('gun resource missing', workflow._native_status(self.scene, [SURFACE]))
            loader.return_value = ([], {'details': [{'model': 'hull.model', 'error': 'bad bytes'}]})
            workflow._load_native(self.scene, object())
            self.assertIn('hull.model：bad bytes', workflow._native_status(self.scene, []))

    def test_collision_obj_is_world_space_and_explicit_provenance(self):
        def imported(scene, path, *, use_groups=False):
            node = Node('collision', position=[4, 5, 6], scale=[2, 2, 2], mesh_id='mesh')
            scene.nodes[node.uuid] = node
            scene.meshes['mesh'] = Mesh('mesh', 'mesh', np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]]),
                                         np.zeros((3, 3)), np.zeros((3, 2)), np.array([[0, 1, 2]]))
        with patch.object(Scene, 'import_obj', imported):
            surfaces = workflow.collision_obj_surfaces('collision.obj')
        self.assertEqual(surfaces[0]['provenance'], 'collision_obj')
        self.assertEqual(surfaces[0]['positions'], [[4, 5, 6], [6, 5, 6], [4, 7, 6]])
        self.assertEqual(surfaces[0]['thickness'], [None])
        self.assertEqual(surfaces[0]['matrix'], np.eye(4).tolist())

    def test_actual_obj_parser(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'collision.obj'
            path.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n', encoding='utf-8')
            surface = workflow.collision_obj_surfaces(path)[0]
            self.assertEqual(surface['indices'], [[0, 1, 2]])
            self.assertEqual(surface['source'], str(path))

    def run_review(self, accepted=1):
        with patch('tank_workshop.tap.prerequisite_status', return_value=[
                {'filename': 'nosecrettanks.wotmod', 'installed': False}]), \
                patch.object(workflow, '_review_dialog', return_value=SimpleNamespace(exec=lambda: accepted)) as dialog:
            result = workflow.run_review_stage(self.parent)
        return result, dialog.call_args.args[1]

    def test_review_cancel_and_normal_export(self):
        result, report = self.run_review(accepted=0)
        self.assertFalse(result)
        self.parent.export_tap.assert_not_called()
        self.assertIn('TestTank', report['text'])
        self.assertIn('hull 1', report['text'])
        self.assertIn('待安装', report['text'])
        self.assertTrue(report['can_export'])
        self.assertTrue(self.run_review()[0])
        self.parent.export_tap.assert_called_once_with()

    def test_overrides_and_collision_obj_block_even_programmatic_accept(self):
        for settings in ({'armor_design': {'overrides': {'surface': {'0': {'thickness': 10}}}}},
                         {'armor_surfaces': [dict(SURFACE, provenance='collision_obj')]}):
            with self.subTest(settings=settings):
                self.scene.settings.update(settings)
                result, report = self.run_review()
                self.assertFalse(result)
                self.assertFalse(report['can_export'])
                self.parent.export_tap.assert_not_called()
                self.scene.settings.pop('armor_design', None)
                self.scene.settings.pop('armor_surfaces', None)
        self.scene.settings['armor_design'] = {'overrides': {'empty': {}}}
        result, report = self.run_review()
        self.assertTrue(result)
        self.assertEqual(report['override_count'], 0)


if __name__ == '__main__':
    unittest.main()
