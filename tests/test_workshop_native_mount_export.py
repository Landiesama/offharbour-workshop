"""Native scene translations map to XML offsets without rewriting geometry."""
import copy
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop.core import Scene
from tank_workshop.native_mount_export import apply_native_mounts
from tank_workshop.native_assembly import _signature


class NativeMountExportTests(unittest.TestCase):
    def fixture(self, submeshes=1, refreshed=False):
        scene = Scene()
        baseline = {'chassis': [0., 0., 0.], 'hull': [0., 1., 0.],
                    'turret': [0., 2., 0.], 'gun': [0., 2.5, 1.], 'muzzle': [0., 2.5, 1.]}
        scene.settings['native_mounts'] = copy.deepcopy(baseline)
        groups = {}
        meshes = {}
        previous = None
        for role in ('chassis', 'hull', 'turret', 'gun'):
            group = scene.add_empty(role)
            group.role = role
            group.position = list(baseline[role])
            # GUI chassis and hull are separate roots; turret/gun form a chain.
            if role in ('turret', 'gun'):
                scene.reparent(group.uuid, previous.uuid, True)
            groups[role] = group
            previous = group
            meshes[role] = []
            proxy = None
            if refreshed:
                proxy = scene.add_empty(role + ' old proxy')
                proxy.role = 'mesh'
                proxy.settings['source_role'] = role
                proxy.position = list(baseline[role])
                scene.reparent(proxy.uuid, group.uuid, True)
            for i in range(submeshes):
                node = scene.add_empty(role + ' mesh ' + str(i))
                node.role = 'mesh'
                node.mesh_id = role + str(i)
                node.settings['source_role'] = role
                node.position = list(baseline[role])
                scene.reparent(node.uuid, proxy.uuid if proxy else group.uuid, True)
                meshes[role].append(node)
        muzzle = scene.add_empty('muzzle')
        muzzle.role = 'muzzle'
        muzzle.position = list(baseline['muzzle'])
        scene.reparent(muzzle.uuid, groups['gun'].uuid, True)
        vehicle = ET.fromstring('<New><hull><maxHealth>2400</maxHealth><turretPositions>'
                                '<turret>0 1.0000 0</turret><turret>8 8 8</turret>'
                                '</turretPositions></hull><chassis><NewChassis>'
                                '<hullPosition>0 1.0000 0</hullPosition></NewChassis></chassis>'
                                '<turrets0><NewTurret><gunPosition>0 0.5000 1</gunPosition>'
                                '<guns><Donor>shared</Donor></guns></NewTurret></turrets0>'
                                '<physics><keep>unchanged</keep></physics></New>')
        return scene, vehicle, groups, meshes, muzzle

    def assert_vector(self, vehicle, path, expected):
        self.assertTrue(np.allclose(list(map(float, vehicle.findtext(path).split())), expected))

    def test_untouched_preserves_xml_signature_and_text(self):
        scene, vehicle, _, _, _ = self.fixture()
        before = ET.tostring(vehicle)
        report = apply_native_mounts(scene, vehicle)
        self.assertEqual(report['status'], 'unchanged')
        self.assertEqual(before, ET.tostring(vehicle))
        self.assertFalse(report['changed'])

    def test_nested_hull_and_gun_group_translations(self):
        scene, vehicle, groups, _, _ = self.fixture()
        original = copy.deepcopy(vehicle)
        groups['hull'].position[0] += 3
        groups['gun'].position[2] += 2
        report = apply_native_mounts(scene, vehicle)
        self.assertTrue(report['changed'])
        self.assert_vector(vehicle, 'chassis/NewChassis/hullPosition', [3, 1, 0])
        self.assert_vector(vehicle, 'hull/turretPositions/turret', [0, 1, 0])
        self.assert_vector(vehicle, 'turrets0/NewTurret/gunPosition', [0, .5, 3])
        self.assertEqual(len(report['changes']), 2)
        self.assertEqual(_signature(original.find('physics')), _signature(vehicle.find('physics')))
        self.assertEqual(vehicle.findall('hull/turretPositions/turret')[1].text, '8 8 8')

    def test_direct_gun_mesh_translation(self):
        scene, vehicle, _, meshes, _ = self.fixture()
        meshes['gun'][0].position[0] += .25
        report = apply_native_mounts(scene, vehicle)
        self.assert_vector(vehicle, 'turrets0/NewTurret/gunPosition', [.25, .5, 1])
        self.assertEqual(report['changes'][0]['path'], 'turret/gunPosition')

    def test_refreshed_proxy_children_have_authoritative_origins(self):
        scene, vehicle, _, meshes, _ = self.fixture(submeshes=2, refreshed=True)
        for mesh in meshes['gun']:
            mesh.position[2] = 4
        report = apply_native_mounts(scene, vehicle)
        self.assert_vector(vehicle, 'turrets0/NewTurret/gunPosition', [0, .5, 5])
        self.assertEqual(len(report['source_nodes']['gun']), 2)

    def test_separated_submeshes_fail_atomically(self):
        scene, vehicle, _, meshes, _ = self.fixture(submeshes=2)
        meshes['gun'][0].position[0] += 1
        before = ET.tostring(vehicle)
        with self.assertRaisesRegex(ValueError, '子网格'):
            apply_native_mounts(scene, vehicle)
        self.assertEqual(before, ET.tostring(vehicle))

    def test_rotation_and_scale_rejected_at_group_or_mesh(self):
        for setting, value, location in (('rotation', [0, 10, 0], 'group'),
                                        ('rotation', [1, 0, 0], 'mesh'),
                                        ('scale', [1, 2, 1], 'group')):
            with self.subTest(setting=setting, location=location):
                scene, vehicle, groups, meshes, _ = self.fixture()
                node = groups['gun'] if location == 'group' else meshes['gun'][0]
                setattr(node, setting, value)
                with self.assertRaisesRegex(ValueError, '旋转或缩放'):
                    apply_native_mounts(scene, vehicle)

    def test_whole_vehicle_translation_normalized(self):
        scene, vehicle, groups, _, _ = self.fixture()
        for role in ('chassis', 'hull'):
            groups[role].position = (np.asarray(groups[role].position) + [5, 3, -2]).tolist()
        before = ET.tostring(vehicle)
        report = apply_native_mounts(scene, vehicle)
        self.assertEqual(before, ET.tostring(vehicle))
        self.assertEqual(report['normalization_translation'], [5., 3., -2.])
        self.assertEqual(report['normalized_origins']['chassis'], [0., 0., 0.])

    def test_changed_muzzle_rejected_but_inherited_translation_allowed(self):
        scene, vehicle, groups, _, muzzle = self.fixture()
        groups['gun'].position[0] += 1
        self.assertTrue(apply_native_mounts(scene, vehicle)['changed'])
        muzzle.position[2] += .1
        before = ET.tostring(vehicle)
        with self.assertRaisesRegex(ValueError, '炮口标记'):
            apply_native_mounts(scene, vehicle)
        self.assertEqual(before, ET.tostring(vehicle))

    def test_legacy_scene_and_empty_nodes_skip(self):
        scene = Scene()
        vehicle = ET.fromstring('<root/>')
        self.assertEqual(apply_native_mounts(scene, vehicle)['status'], 'skipped')
        scene.settings['native_mounts'] = {'broken': True}
        self.assertEqual(apply_native_mounts(scene, vehicle)['status'], 'skipped')

    def test_missing_source_and_nonfinite_rejected(self):
        for missing in (True, False):
            scene, vehicle, _, meshes, _ = self.fixture()
            if missing:
                del meshes['hull'][0].settings['source_role']
            else:
                meshes['hull'][0].position[0] = float('nan')
            with self.assertRaises(ValueError):
                apply_native_mounts(scene, vehicle)

    def test_refs_fallback_and_meshless_leaf_proxy(self):
        scene, vehicle, _, meshes, _ = self.fixture()
        for role in meshes:
            node = meshes[role][0]
            del node.settings['source_role']
            node.settings['native_part_ref'] = {'role': role}
            node.mesh_id = None
        report = apply_native_mounts(scene, vehicle)
        self.assertEqual(report['status'], 'unchanged')

    def test_selected_chassis_variant_only(self):
        scene, vehicle, _, meshes, _ = self.fixture()
        holder = vehicle.find('chassis')
        second = copy.deepcopy(holder[0])
        second.tag = 'SecondCloneChassis'
        holder.append(second)
        scene.settings['native_parts'] = [{'role': 'chassis', 'label': 'SecondSourceChassis'}]
        source = ET.fromstring('<root><chassis><FirstSourceChassis/><SecondSourceChassis/></chassis></root>')
        meshes['hull'][0].position[0] += 2
        apply_native_mounts(scene, vehicle, host_root=source)
        self.assertEqual(holder[0].findtext('hullPosition'), '0 1.0000 0')
        self.assert_vector(vehicle, 'chassis/SecondCloneChassis/hullPosition', [2, 1, 0])

    def test_export_api_integration_changes_only_new_vehicle(self):
        from tests.test_workshop_native_assembly import NativeAssemblyTests
        from tank_workshop.native_assembly import export_native_vehicle
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sources, old_scene, prefix = NativeAssemblyTests().fixture(root)
            scene, _, _, meshes, _ = self.fixture()
            scene.settings.update(old_scene.settings)
            # Fixture host has no turretPositions, add the original definition
            # through a reader override, leaving archive bytes unchanged.
            original_xml = sources.xml
            def xml(path, merged=False):
                result = original_xml(path, merged)
                if path == prefix + 'Host.xml':
                    positions = ET.SubElement(result.find('hull'), 'turretPositions')
                    ET.SubElement(positions, 'turret').text = '0 1 0'
                return result
            from unittest.mock import patch
            meshes['gun'][0].position[0] = .75
            before = sources.scripts.read_bytes()
            output = root / 'out'
            with patch.object(sources, 'xml', side_effect=xml):
                report = export_native_vehicle(scene, sources, 'ussr', 'Host', 'NewMounts', output,
                                               display_name='new', level=10, vehicle_class='heavyTank')
            exported = ET.parse(output / 'staging' / 'res' / (prefix + 'NewMounts.xml')).getroot()
            self.assertEqual(sources.scripts.read_bytes(), before)
            self.assertEqual(report['mount_edit']['status'], 'applied')
            turret = exported.find('turrets0')[0]
            self.assertTrue(np.allclose(list(map(float, turret.findtext('gunPosition').split())), [.75, .5, 1]))
            self.assertTrue(report['original_listing_stable'])


if __name__ == '__main__':
    unittest.main()
