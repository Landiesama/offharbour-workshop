"""Wizard assembly -> editor: copies, placement, and the armor stage.

The four-step picker exports assembly_instances (every placed copy with the
role offset already folded into world_position). These tests drive the real
apply_startup_payload / create_workflow_structure / run_armor_stage against a
synthetic source, so a wizard run keeps what the user placed and the armor
stage cannot rebuild or re-place it.

Placement is asserted in world space: create_workflow_structure parents the
imported nodes under role empties with keep_world, so local coordinates may
change while the visible pose must not.
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from types import MethodType, SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import tank_workshop.component_library as component_library
import tank_workshop.part_wizard as part_wizard
from tank_workshop import design_workflow as workflow
from tank_workshop.app import Window, import_assembly_instances
from tank_workshop.core import Scene
from tank_workshop.part_wizard import PartAssemblyWizard


class Sources:
    """Synthetic WoT client: one vehicle, the four roles, real mount numbers."""

    def __init__(self):
        self.root = '<synthetic client>'
        self.version = '1.0'
        self.parts = {
            'Hull_Car': [
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'hull', 'label': 'Hull',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Hull.model'},
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'chassis', 'label': 'Chassis_A',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Chassis.model'},
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'turret', 'label': 'Turret_A',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Turret_01.model'},
                {'nation': 'ussr', 'vehicle': 'Hull_Car', 'role': 'gun', 'label': 'Gun_A',
                 'model': 'vehicles/russian/Hull_Car/normal/lod0/Gun_01.model'}],
        }

    def catalog(self, nation):
        return [{'name': name} for name in self.parts]

    def xml(self, path, packed=False):
        from tank_workshop.native import parse_xml
        return parse_xml(b'<root><chassis><Chassis_A><hullPosition>0 0.9 0</hullPosition></Chassis_A>'
                         b'</chassis><hull><turretPositions><turret>0 0.715476 0.6685</turret>'
                         b'</turretPositions></hull><turrets0><Turret_A><gunPosition>0 0.20942 0.8174'
                         b'</gunPosition></Turret_A></turrets0></root>')


def fake_import(scene, sources, part, cache_root):
    """Stand-in for component_library.import_part: one node, model-local offset."""
    node = scene.add_empty(part['label'])
    node.role = part['role']
    node.position = [1.0, 2.0, 3.0]
    node.settings['source_role'] = part['role']
    node.settings['source_model'] = part['model']
    return [node]


class FakeCheckbox:
    def __init__(self, checked=False):
        self.checked = bool(checked)

    def isChecked(self):
        return self.checked


class FakeLineEdit:
    def __init__(self, text=''):
        self._text = str(text)

    def text(self):
        return self._text

    def setText(self, value):
        self._text = str(value)

    def setEditText(self, value):
        self._text = str(value)

    def clear(self):
        self._text = ''


class FakeLog:
    def __init__(self):
        self.lines = []

    def appendPlainText(self, message):
        self.lines.append(str(message))


class Signal:
    def __init__(self):
        self.callbacks = []

    def connect(self, callback):
        self.callbacks.append(callback)

    def emit(self):
        for callback in self.callbacks:
            callback()


class FakeEditor:
    """Armor editor stand-in: opening it must not touch the scene."""

    def __init__(self, working, result=0, action=None):
        self.working = working
        self.result = result
        self.action = action
        self.surfaces = []
        self.status = ''
        self.native_load_requested, self.obj_import_requested = Signal(), Signal()

    def set_surfaces(self, surfaces):
        self.surfaces = list(surfaces)

    def set_status(self, text):
        self.status = str(text)

    def has_changes(self):
        return False

    def exec(self):
        if self.action:
            self.action(self)
        return self.result


class StubWizard:
    """Stands in for the modal picker: returns what a real run exports."""

    def __init__(self, instances, parts, sources):
        self.assembly_instances = [dict(instance) for instance in instances]
        self.selected_parts = [dict(part) for part in parts]
        self.sources = sources
        self.skip_turret = False
        self.skip_checkbox = FakeCheckbox(False)
        self.native_source_checkbox = FakeCheckbox(False)
        self._offsets = {}
        self.mobility_performance = {'version': 1, 'forward': 67.5, 'backward': 22.5}

    def exec(self):
        return 1


VALUES = {'nation': 'ussr', 'display_name': 'Wizard Tank', 'level': 5,
          'class': 'mediumTank', 'health': 100}
PREPARED = {'status': 'prepared', 'host': 'Hull_Car', 'note': 'synthetic base'}


def startup_payload():
    return {'mode': 'new', 'vehicle': dict(VALUES), 'prepared_base': dict(PREPARED),
            'source': 'combine', 'turret_mode': 'single',
            'mobility_performance': {'version': 1, 'forward': 67.5, 'backward': 22.5}}


def make_window(sources):
    """Everything apply_startup_payload touches, minus the Qt main window."""
    window = SimpleNamespace(
        scene=Scene(), project=None, history=[], future=[], sel_order=[],
        weapon_poses={}, rig_state=None, dirty=False,
        client_root=FakeLineEdit(), client_version=FakeLineEdit(), log=FakeLog(),
        vehicle={key: FakeLineEdit() for key in VALUES},
        host_vehicle=FakeLineEdit(),
        tabs=SimpleNamespace(setCurrentIndex=lambda index: None),
        viewport=SimpleNamespace(frame_all=lambda: None))
    window.sync_export_normal_rule = lambda default=1: None
    window.refresh = lambda: None
    window.update_title = lambda: None
    window.mark_dirty = lambda: None
    window.snapshot = lambda: None
    window.wizard_sources = lambda: sources
    window.prepare_wizard_base = lambda values: dict(PREPARED)
    window.apply_startup_payload = MethodType(Window.apply_startup_payload, window)
    window.create_workflow_structure = MethodType(Window.create_workflow_structure, window)
    return window


def workflow_parent(scene):
    """A real QWidget parent carrying the attributes the stage touches."""
    from PySide6.QtWidgets import QWidget
    parent = QWidget()
    parent.scene = scene
    parent.wizard_sources = lambda: Sources()
    parent.snapshot = lambda: None
    parent.mark_dirty = lambda: None
    parent.refresh = lambda: None
    parent.save = lambda: None
    parent.export_tap = lambda: None
    parent.project = None
    parent.log = FakeLog()
    return parent


class WizardIntoEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_finish_dialog_routes_save_export_and_editor(self):
        from PySide6.QtWidgets import QDialog, QPushButton
        window = Window()
        self.addCleanup(window.deleteLater)
        with patch.object(window, 'save', side_effect=(False, True, True)) as save, \
             patch.object(window, 'export_tap', side_effect=(None, True)) as export:
            def drive(dialog):
                self.assertEqual(dialog.objectName(), 'wizard_finish_dialog')
                button = dialog.findChild(QPushButton, 'wizard_save_export')
                button.click()
                export.assert_not_called()
                button.click()
                self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)
                button.click()
                self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
            with patch.object(QDialog, 'exec', drive):
                window.show_wizard_finish()
            self.assertEqual(save.call_count, 3)
            self.assertEqual(export.call_count, 2)
            def enter_editor(dialog):
                dialog.findChild(QPushButton, 'wizard_enter_editor').click()
                self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
            with patch.object(QDialog, 'exec', enter_editor):
                window.show_wizard_finish()
            self.assertEqual(save.call_count, 3)
            self.assertEqual(export.call_count, 2)

    # ---- wizard side -------------------------------------------------------
    def patched_wizard(self):
        self.addCleanup(setattr, part_wizard, 'import_part', part_wizard.import_part)
        part_wizard.import_part = fake_import
        self.addCleanup(setattr, part_wizard, 'list_vehicle_parts', part_wizard.list_vehicle_parts)
        part_wizard.list_vehicle_parts = lambda sources, nation, vehicle: sources.parts[vehicle]
        wizard = PartAssemblyWizard(None, Sources(), 'ussr')
        wizard.choose(wizard.candidates()[0])                       # representative hull
        wizard.select_instance(wizard._instances[0]['instance_id'])
        wizard.duplicate_selected()                                 # copy 2
        wizard.select_instance(wizard._instances[0]['instance_id'])
        wizard.duplicate_selected()                                 # copy 3
        return wizard

    def transform(self, wizard, instance, translation=None, scale=None):
        wizard.select_instance(instance['instance_id'])
        snapshot = lambda: {'instance_id': instance['instance_id'],
                            'position': list(instance['position']),
                            'rotation_deg': list(instance['rotation_deg']),
                            'scale': list(instance['scale'])}
        if translation is not None:
            wizard._transform_snapshot = snapshot()
            wizard._apply_transform({'mode': 'G', 'translation': [float(v) for v in translation]})
        if scale is not None:
            wizard._transform_snapshot = snapshot()
            wizard._apply_transform({'mode': 'S', 'factor': float(scale)})
        wizard._finish_transform(True)

    def wizard_scene(self):
        """Three hulls, one moved, one scaled, exported through the real payload."""
        wizard = self.patched_wizard()
        self.assertEqual(len(wizard._instances), 3)
        hulls = list(wizard._instances)
        self.transform(wizard, hulls[1], translation=[1.5, 0.0, -0.25])
        self.transform(wizard, hulls[2], scale=1.25)
        instances = wizard.assembly_instances
        self.assertEqual(sum(1 for item in instances if item['role'] == 'hull'), 3)
        self.assertEqual(len({item['instance_id'] for item in instances}), 3)
        self.assertEqual(hulls[2]['scale'], [1.25, 1.25, 1.25])
        self.assertTrue(wizard.finish())                    # what "完成" does
        self.assertEqual([part['role'] for part in wizard.selected_parts], ['hull'])

        window = make_window(wizard.sources)
        stub = StubWizard(instances, wizard.selected_parts, wizard.sources)
        with patch.object(part_wizard, 'PartAssemblyWizard', return_value=stub), \
                patch.object(component_library, 'import_part', fake_import):
            self.assertTrue(window.apply_startup_payload(startup_payload()))
        return window, instances, stub

    def hull_nodes(self, scene, instances):
        ids = {instance['instance_id'] for instance in instances if instance['role'] == 'hull'}
        return [node for node in scene.nodes.values() if node.settings.get('instance_id') in ids]

    # ---- 1. copies and placement survive ------------------------------------
    def test_copies_and_transforms_reach_the_editor(self):
        window, instances, _stub = self.wizard_scene()
        scene = window.scene
        hull_instances = [item for item in instances if item['role'] == 'hull']
        nodes = self.hull_nodes(scene, instances)
        self.assertEqual(len(nodes), 3)
        self.assertEqual(scene.settings['mobility_performance'],
                         {'version': 1, 'forward': 67.5, 'backward': 22.5})
        hull_group = next(node for node in scene.nodes.values() if node.name == '车体组件')
        self.assertEqual(sum(1 for node in scene.nodes.values()
                             if node.parent == hull_group.uuid and node.role == 'mesh'), 3)

        for instance in hull_instances:
            node = next(node for node in nodes
                        if node.settings['instance_id'] == instance['instance_id'])
            world = scene.world_matrix(node.uuid)
            self.assertTrue(np.allclose(world[:3, 3], instance['world_position'], atol=1e-6),
                            (instance['instance_id'], world[:3, 3], instance['world_position']))
            self.assertTrue(np.allclose(np.asarray(node.scale, dtype=float), instance['scale'],
                                        atol=1e-6))

        moved = next(item for item in hull_instances if item['world_position'][0] > 1.0)
        scaled = next(item for item in hull_instances if item['scale'][0] > 1.0)
        self.assertAlmostEqual(moved['world_position'][0], 1.5, places=6)
        self.assertAlmostEqual(scaled['scale'][0], 1.25, places=6)
        # The three poses differ exactly the way the wizard left them.
        poses = [scene.world_matrix(node.uuid)[:3, 3] for node in nodes]
        self.assertFalse(np.allclose(poses[0], poses[1]))

    def test_every_role_keeps_its_representative(self):
        window, instances, _stub = self.wizard_scene()
        scene = window.scene
        roles = [node.role for node in scene.nodes.values()]
        self.assertEqual([roles.count(role) for role in ('chassis', 'hull', 'turret', 'gun', 'muzzle')],
                         [1, 1, 1, 1, 1])
        self.assertEqual(sum(1 for node in scene.nodes.values() if node.role == 'mesh'), 3)

    # ---- 2. entering the armor stage keeps the assembly ---------------------
    def test_armor_stage_entry_keeps_nodes_and_transforms(self):
        window, _instances, _stub = self.wizard_scene()
        scene = window.scene
        before = workflow.scene_pose(scene)
        seen = {}

        def open_editor(parent, working, surfaces):
            seen['working'] = working
            return FakeEditor(working, result=0)                    # Rejected

        with patch.object(workflow, '_intro', return_value=SimpleNamespace(exec=lambda: 1)), \
                patch.object(workflow, '_editor', side_effect=open_editor), \
                patch.object(workflow, '_load_native', return_value=[{'id': 'native:hull'}]):
            self.assertFalse(workflow.run_armor_stage(workflow_parent(scene)))

        self.assertIsNot(seen['working'], scene)                    # stage works on a copy
        self.assertEqual(len(scene.nodes), len(before))
        self.assertEqual(workflow.scene_pose(scene), before)
        self.assertEqual([node.settings.get('instance_id') for node in self.hull_nodes(
            scene, scene.settings['assembly_instances'])].count(None), 0)

    # ---- 3. cancelling leaves the scene item-for-item identical -------------
    def test_cancel_after_entering_restores_the_exact_pose(self):
        window, _instances, _stub = self.wizard_scene()
        scene = window.scene
        signature = [(uuid, list(node.position), list(node.rotation), list(node.scale), node.parent)
                     for uuid, node in scene.nodes.items()]
        self.assertTrue(signature)

        def damage_working(parent, working, surfaces):
            working.nodes.clear()                                   # a rebuild inside the stage
            return FakeEditor(working, result=0)

        with patch.object(workflow, '_intro', return_value=SimpleNamespace(exec=lambda: 1)), \
                patch.object(workflow, '_editor', side_effect=damage_working), \
                patch.object(workflow, '_load_native', return_value=[]):
            self.assertFalse(workflow.run_armor_stage(workflow_parent(scene)))

        after = [(uuid, list(node.position), list(node.rotation), list(node.scale), node.parent)
                 for uuid, node in scene.nodes.items()]
        self.assertEqual(after, signature)
        self.assertEqual(set(scene.nodes), {item[0] for item in signature})

    def test_armor_intro_rejection_with_real_dialog_changes_nothing(self):
        window, _instances, _stub = self.wizard_scene()
        scene = window.scene
        before = workflow.scene_pose(scene)
        from PySide6.QtWidgets import QDialog
        with patch.object(QDialog, 'exec', lambda self: 0):         # Rejected
            self.assertFalse(workflow.run_armor_stage(workflow_parent(scene)))
        self.assertEqual(workflow.scene_pose(scene), before)

    # ---- 4. the legacy representative-only path is untouched ---------------
    def test_legacy_selected_parts_only_still_works(self):
        sources = Sources()
        window = make_window(sources)
        parts = list(sources.parts['Hull_Car'])
        with patch.object(component_library, 'import_part', fake_import):
            self.assertTrue(window.apply_startup_payload(startup_payload(), parts=parts))
        scene = window.scene
        self.assertNotIn('assembly_instances', scene.settings)
        meshes = [node for node in scene.nodes.values() if node.role == 'mesh']
        self.assertEqual(len(meshes), 4)
        self.assertFalse(any('instance_id' in node.settings for node in meshes))
        # No instances, so the role empties stay put and the import keeps its own
        # transform: exactly the old representative-only behaviour.
        for node in meshes:
            self.assertTrue(np.allclose(scene.world_matrix(node.uuid)[:3, 3], [1.0, 2.0, 3.0]))

    # ---- 5. native mounts must not overwrite instance placement ------------
    def test_native_mounts_do_not_move_wizard_instances(self):
        sources = Sources()
        hull_part = sources.parts['Hull_Car'][0]
        instance = {'instance_id': 'hull-1', 'role': 'hull', 'part': hull_part,
                    'position': [0.0, 0.0, 0.0], 'rotation_deg': [0.0, 90.0, 0.0],
                    'scale': [1.0, 1.0, 1.0], 'world_position': [3.0, 1.0, 2.0]}

        scene = Scene()
        scene.settings['native_mounts'] = {'chassis': [0, 0, 0], 'hull': [9, 9, 9],
                                           'turret': [8, 8, 8], 'gun': [7, 7, 7],
                                           'muzzle': [7, 7, 7]}
        scene.settings['assembly_instances'] = [instance]
        with patch.object(component_library, 'import_part', fake_import):
            imported = import_assembly_instances(scene, sources, [instance], 'cache')
        Window.create_workflow_structure(None, scene, 'single', imported)

        hull_group = next(node for node in scene.nodes.values() if node.name == '车体组件')
        self.assertTrue(np.allclose(hull_group.position, [3.0, 1.0, 2.0]))
        world = scene.world_matrix(imported[0].uuid)
        self.assertTrue(np.allclose(world[:3, 3], [3.0, 1.0, 2.0], atol=1e-6))
        # The instance's own 90 degree Y rotation survives the reparent.
        self.assertTrue(np.allclose(world[:3, 0], [0.0, 0.0, -1.0], atol=1e-6))

        # Without instances the mount layout is still applied verbatim.
        legacy = Scene()
        legacy.settings['native_mounts'] = dict(scene.settings['native_mounts'])
        node = legacy.add_empty('native hull')
        node.role = 'hull'
        Window.create_workflow_structure(None, legacy, 'single', [node])
        legacy_hull = next(item for item in legacy.nodes.values() if item.name == '车体组件')
        self.assertEqual(legacy_hull.position, [9, 9, 9])
        self.assertEqual(node.parent, legacy_hull.uuid)


if __name__ == '__main__':
    unittest.main()
