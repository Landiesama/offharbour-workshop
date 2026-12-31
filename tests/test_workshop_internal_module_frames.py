"""Independent contracts for non-destructive internal-module attachment frames."""
import copy
from dataclasses import asdict
import math
import os
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import numpy as np

from tank_workshop.core import Mesh, Node, Scene
from tank_workshop.internal_module_frames import attachment_context
from tank_workshop.weapons import preview_matrices


TURRET = np.array([0.0, 1.44, -0.496])
GUN = np.array([0.0, 1.865, 0.3])


def translation(position):
    matrix = np.eye(4)
    matrix[:3, 3] = position
    return matrix


def yaw(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1.]])


def elevation(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[1, 0, 0, 0], [0, c, s, 0], [0, -s, c, 0], [0, 0, 0, 1.]])


def own_vehicle():
    # Distinct nonzero chassis/hull/gun offsets exercise the full XML mount sum.
    return ET.fromstring('''<OwnVehicle>
      <hull><turretPositions><turret>0 1 -.4</turret></turretPositions></hull>
      <chassis><OwnChassis><hullPosition>0 .44 -.096</hullPosition></OwnChassis></chassis>
      <turrets0><OwnTurret><gunPosition>0 .425 .796</gunPosition>
        <guns><OwnGun/></guns></OwnTurret></turrets0>
    </OwnVehicle>''')


def add_mesh(scene, name, role, parent=None, position=None):
    node = Node(name, role=role, parent=parent, mesh_id='mesh:' + name,
                position=list(position) if position is not None else [0., 0., 0.])
    positions = np.array([[.1, 1.6, -.3], [.3, 1.6, .2], [.1, 1.9, .2]], dtype=np.float32)
    scene.meshes[node.mesh_id] = Mesh(node.mesh_id, name, positions,
                                     np.zeros_like(positions), np.zeros((3, 2)),
                                     np.array([[0, 1, 2]], dtype=np.uint32))
    scene.nodes[node.uuid] = node
    return node


def flat_scene():
    scene = Scene()
    nodes = {role: [add_mesh(scene, role + str(i), role) for i in range(count)]
             for role, count in [('hull', 2), ('chassis', 2), ('turret', 5), ('gun', 2)]}
    scene.settings['vehicle'] = {'nation': 'china', 'name': 'OwnVehicle'}
    return scene, nodes


def snapshot(scene):
    return ([asdict(node) for node in scene.nodes.values()], copy.deepcopy(scene.settings),
            {key: {field: getattr(mesh, field).copy()
                   for field in ('positions', 'indices', 'normals', 'uvs')}
             for key, mesh in scene.meshes.items()})


class AttachmentFrameTests(unittest.TestCase):
    def assert_scene_unchanged(self, scene, before):
        nodes, settings, meshes = before
        self.assertEqual([asdict(node) for node in scene.nodes.values()], nodes)
        self.assertEqual(scene.settings, settings)
        self.assertEqual(set(scene.meshes), set(meshes))
        for key, arrays in meshes.items():
            for field, expected in arrays.items():
                np.testing.assert_array_equal(getattr(scene.meshes[key], field), expected)

    def test_split_chunks_form_one_stable_option_per_component(self):
        scene, nodes = flat_scene()
        parts, posed = attachment_context(scene, own_vehicle())
        self.assertEqual(set(parts), {'hull', 'component:chassis', 'component:turret', 'component:gun'})
        self.assertEqual(parts['hull'][1:], ('hull', None))
        for role in ('chassis', 'turret', 'gun'):
            self.assertEqual(parts['component:' + role][1:], (role, 'component:' + role))
            self.assertEqual(sum(part[1] == role for part in parts.values()), 1)
            self.assertTrue(all(node.uuid not in parts for node in nodes[role]))
        neutral = posed({})
        np.testing.assert_allclose(neutral['component:turret'], translation(TURRET))
        np.testing.assert_allclose(neutral['component:gun'], translation(GUN))
        np.testing.assert_allclose(neutral['component:chassis'], np.eye(4))
        for node in scene.nodes.values():
            np.testing.assert_allclose(neutral[node.uuid], scene.world_matrix(node.uuid), atol=1e-12)

    def test_yaw_pitch_use_mounts_all_chunks_and_gun_inherits_yaw(self):
        scene, nodes = flat_scene()
        # A mesh's transform is not its rotation center; retain that transform.
        nodes['turret'][0].position = [.2, -.1, .4]
        before = snapshot(scene)
        _, posed = attachment_context(scene, own_vehicle())
        result = posed({'component:turret': {'yaw': 90}, 'component:gun': {'pitch': 30}})
        turret_frame = translation(TURRET) @ yaw(90)
        gun_frame = turret_frame @ translation(GUN - TURRET) @ elevation(30)
        np.testing.assert_allclose(result['component:turret'], turret_frame, atol=1e-12)
        np.testing.assert_allclose(result['component:gun'], gun_frame, atol=1e-12)
        for role, frame, origin in [('turret', turret_frame, TURRET), ('gun', gun_frame, GUN)]:
            for node in nodes[role]:
                expected = frame @ translation(-origin) @ scene.world_matrix(node.uuid)
                np.testing.assert_allclose(result[node.uuid], expected, atol=1e-12)
        for node in nodes['hull'] + nodes['chassis']:
            np.testing.assert_allclose(result[node.uuid], scene.world_matrix(node.uuid), atol=1e-12)
        # Positive pitch elevates the gun's forward axis, including after turret yaw.
        tip = (gun_frame @ np.array([0, 0, 1, 1.]))[:3]
        self.assertGreater(tip[1], gun_frame[1, 3])
        self.assert_scene_unchanged(scene, before)

    def test_flat_component_descendant_inherits_exactly_once(self):
        scene, nodes = flat_scene()
        child = add_mesh(scene, 'turret_detail', 'mesh', nodes['turret'][0].uuid, [.2, .1, .3])
        before = snapshot(scene)
        _, posed = attachment_context(scene, own_vehicle())
        result = posed({'component:turret': {'yaw': 60}})
        expected_delta = translation(TURRET) @ yaw(60) @ translation(-TURRET)
        np.testing.assert_allclose(result[child.uuid], expected_delta @ scene.world_matrix(child.uuid), atol=1e-12)
        self.assert_scene_unchanged(scene, before)

    def test_native_empty_rig_keeps_uuid_frames_and_weapon_semantics(self):
        scene = Scene()
        hull = scene.add_empty('hull'); hull.role = 'hull'; hull.position = [2., .5, -.3]
        turret = scene.add_empty('turret', hull.uuid); turret.role = 'turret'; turret.position = [.1, 1., -.2]
        turret.rotation = [0., 15., 0.]
        gun = scene.add_empty('gun', turret.uuid); gun.role = 'gun'; gun.position = [0., .4, .8]
        detail = add_mesh(scene, 'detail', 'mesh', gun.uuid, [0., 0., .6])
        before = snapshot(scene)
        parts, posed = attachment_context(scene)
        self.assertEqual(set(parts), {'hull', turret.uuid, gun.uuid})
        self.assertEqual(parts['hull'][2], hull.uuid)
        poses = {turret.uuid: {'yaw': 45}, gun.uuid: {'pitch': 15, 'recoil': 1}}
        expected = preview_matrices(scene, poses)
        for key, matrix in expected.items():
            np.testing.assert_allclose(posed(poses)[key], matrix, atol=1e-12)
        self.assertIn(detail.uuid, posed(poses))
        self.assert_scene_unchanged(scene, before)

    def test_flat_gun_under_native_turret_inherits_yaw_once(self):
        scene = Scene()
        turret = scene.add_empty('native_turret'); turret.role = 'turret'; turret.position = TURRET.tolist()
        gun = add_mesh(scene, 'local_gun', 'gun', turret.uuid, GUN - TURRET)
        before = snapshot(scene)
        parts, posed = attachment_context(scene, own_vehicle())
        self.assertEqual(parts[turret.uuid][2], turret.uuid)
        self.assertIn('component:gun', parts)
        np.testing.assert_allclose(posed({})[gun.uuid], scene.world_matrix(gun.uuid), atol=1e-12)
        result = posed({turret.uuid: {'yaw': 65}, 'component:gun': {'pitch': 20}})
        expected = translation(TURRET) @ yaw(65) @ translation(GUN - TURRET) @ elevation(20)
        np.testing.assert_allclose(result['component:gun'], expected, atol=1e-12)
        np.testing.assert_allclose(result[gun.uuid], expected, atol=1e-12)
        self.assert_scene_unchanged(scene, before)

    def test_xml_mounts_override_stale_saved_mounts_and_missing_is_explicit(self):
        scene, _ = flat_scene()
        with self.assertRaises(ValueError):
            attachment_context(scene)
        scene.settings['native_mounts'] = {'chassis': [0, 0, 0], 'turret': [3, 7, 9], 'gun': [3, 8, 10]}
        _, saved_pose = attachment_context(scene)
        np.testing.assert_allclose(saved_pose({})['component:turret'][:3, 3], [3, 7, 9])
        _, own_pose = attachment_context(scene, own_vehicle())
        np.testing.assert_allclose(own_pose({})['component:turret'][:3, 3], TURRET)
        scene.settings['native_mounts']['turret'] = [0, float('nan'), 0]
        with self.assertRaises(ValueError):
            attachment_context(scene)


class AttachmentDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def make_dialog(self, scene, saved=None):
        from tank_workshop.internal_modules_dialog import InternalModulesDialog, marker_mesh
        parts, posed = attachment_context(scene, own_vehicle())
        crew = [ET.fromstring('<' + role + '/>') for role in ('commander', 'gunner', 'loader', 'driver')]
        references = []
        for node in scene.nodes.values():
            item = marker_mesh(node.uuid, node.role, scene.world_matrix(node.uuid), [0, 0, 0])
            item['collision'] = False
            references.append(item)
        return InternalModulesDialog(None, {}, crew, saved, parts=parts, pose_provider=posed, references=references)

    def close_dialog(self, dialog):
        dialog.deleteLater()
        self.app.processEvents()

    def test_rebind_edited_crew_keeps_world_then_saved_virtual_key_reloads(self):
        scene, _ = flat_scene()
        worlds = {'commander1': [-.25, 1.9, -.7], 'gunner1': [.3, 1.75, -.2],
                  'loader1': [-.4, 1.8, -.3], 'driver1': [.4, .9, 1.1]}
        dialog = self.make_dialog(scene, {'crew_positions': worlds})
        try:
            for key in ('commander1', 'gunner1', 'loader1'):
                uid = 'crew:' + key
                box = dialog._attachment_boxes[uid]
                box.setCurrentIndex(box.findData('component:turret'))
                np.testing.assert_allclose(dialog._marker_items[uid]['matrix'][:3, 3], worlds[key], atol=.00051)
            self.assertEqual(dialog._attachment_boxes['crew:driver1'].currentData(), 'hull')
            scene.settings['internal_module_health'] = dialog.values()
            self.assertEqual(scene.settings['internal_module_health']['attachments']['crew:commander1'], 'component:turret')
        finally:
            self.close_dialog(dialog)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'crew.wotproj'
            scene.save(path)
            reloaded = Scene.load(path)
            restored = self.make_dialog(reloaded, reloaded.settings['internal_module_health'])
            try:
                for key in ('commander1', 'gunner1', 'loader1'):
                    uid = 'crew:' + key
                    self.assertEqual(restored._attachment_boxes[uid].currentData(), 'component:turret')
                    np.testing.assert_allclose(restored._marker_items[uid]['matrix'][:3, 3], worlds[key], atol=.00051)
                restored._pose_fields['component:turret'].setValue(90)
                expected_delta = translation(TURRET) @ yaw(90) @ translation(-TURRET)
                for key in ('commander1', 'gunner1', 'loader1'):
                    expected = (expected_delta @ np.r_[worlds[key], 1.])[:3]
                    np.testing.assert_allclose(restored._marker_items['crew:' + key]['matrix'][:3, 3], expected, atol=.00051)
                np.testing.assert_allclose(restored._marker_items['crew:driver1']['matrix'][:3, 3], worlds['driver1'])
            finally:
                self.close_dialog(restored)

    def test_switching_attachment_at_nonzero_pose_keeps_current_world(self):
        scene, _ = flat_scene()
        dialog = self.make_dialog(scene, {'crew_positions': {'commander1': [.33, 1.81, -.29]}})
        try:
            uid = 'crew:commander1'
            box = dialog._attachment_boxes[uid]
            box.setCurrentIndex(box.findData('component:turret'))
            dialog._pose_fields['component:turret'].setValue(47)
            dialog._pose_fields['component:gun'].setValue(19)
            old_world = dialog._marker_items[uid]['matrix'][:3, 3].copy()
            box.setCurrentIndex(box.findData('component:gun'))
            np.testing.assert_allclose(dialog._marker_items[uid]['matrix'][:3, 3], old_world, atol=.0009)
            old_world = dialog._marker_items[uid]['matrix'][:3, 3].copy()
            box.setCurrentIndex(box.findData('hull'))
            np.testing.assert_allclose(dialog._marker_items[uid]['matrix'][:3, 3], old_world, atol=.00051)
        finally:
            self.close_dialog(dialog)

    def test_explicit_missing_target_is_preserved_as_missing_choice(self):
        scene, _ = flat_scene()
        saved = {'attachments': {'crew:commander1': 'deleted-explicit-turret'},
                 'crew_positions': {'commander1': [.3, 1.8, -.2]}}
        dialog = self.make_dialog(scene, saved)
        try:
            box = dialog._attachment_boxes['crew:commander1']
            self.assertEqual(box.currentData(), 'deleted-explicit-turret')
            self.assertEqual(dialog.values()['attachments']['crew:commander1'], 'deleted-explicit-turret')
            self.assertGreaterEqual(box.findData('component:turret'), 0)
            self.assertEqual(dialog.values()['crew_positions']['commander1'], saved['crew_positions']['commander1'])
        finally:
            self.close_dialog(dialog)


if __name__ == '__main__':
    unittest.main()
