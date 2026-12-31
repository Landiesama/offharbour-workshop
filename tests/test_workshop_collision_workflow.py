"""Intent, mount, recipe and transactional XML gates for complete collision export."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop.core import Scene
from tank_workshop import collision_workflow as flow


def vehicle():
    root = ET.fromstring('''<Ch_Test><hull><armor><old>120</old></armor><primaryArmor>old old old</primaryArmor><turretPositions><turret>0 1.4 -0.5</turret></turretPositions><hitTester><collisionModelClient>vehicles/chinese/Ch_Test/collision_client/Hull.model</collisionModelClient><collisionModelServer>server/Hull.model</collisionModelServer><bbox>keep</bbox></hitTester></hull><chassis><Tracks><hullPosition>0 0.2 0</hullPosition><hitTester><collisionModelClient>native/collision_client/Chassis.model</collisionModelClient><collisionModelServer>server/Chassis.model</collisionModelServer></hitTester></Tracks></chassis><turrets0><Turret><gunPosition>0 0.3 0.8</gunPosition><armor><old>200</old></armor><primaryArmor>old old old</primaryArmor><hitTester><collisionModelClient>native/collision_client/Turret.model</collisionModelClient><collisionModelServer>server/Turret.model</collisionModelServer></hitTester><guns><Gun>shared<effects>original_effect</effects><hitTester><collisionModelClient>native/collision_client/Gun.model</collisionModelClient><collisionModelServer>server/Gun.model</collisionModelServer></hitTester></Gun></guns></Turret></turrets0><custom>original</custom></Ch_Test>''')
    return root


class Sources:
    def xml(self, path):
        return ET.fromstring('''<root><materials><armor_1><vehicleDamageFactor>1</vehicleDamageFactor></armor_1><gun><vehicleDamageFactor>0</vehicleDamageFactor><extra>gunHealth</extra><chanceToHitByProjectile>0.33</chanceToHitByProjectile></gun><gunBreech><vehicleDamageFactor>1</vehicleDamageFactor><extra>gunHealth</extra></gunBreech><leftTrack><vehicleDamageFactor>0</vehicleDamageFactor><extra>trackHealth</extra></leftTrack><rightTrack><vehicleDamageFactor>0</vehicleDamageFactor><extra>trackHealth</extra></rightTrack></materials></root>''')
    def read(self, path):
        return b'native', 'fixture'


def scene():
    result = Scene()
    origins = flow.component_origins(vehicle())
    surfaces = []
    for role in flow.ROLES:
        matrix = np.eye(4); matrix[:3, 3] = origins[role]
        surfaces.append(dict(id=role, name=role, role=role, provenance='collision_obj',
            positions=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
            indices=[[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], matrix=matrix.tolist(),
            thickness=[50.] * 4, armor_types=['armor'] * 4, module_kind=None))
    result.settings['armor_surfaces'] = surfaces
    return result


class WorkflowTests(unittest.TestCase):
    def test_actual_mount_localization_and_no_mutation(self):
        data = scene(); before = deepcopy(data.settings)
        components = flow.collect_component_inputs(data, vehicle(), Sources())
        for role in flow.ROLES:
            np.testing.assert_allclose(components[role]['positions'], data.settings['armor_surfaces'][0]['positions'], atol=1e-15)
        self.assertEqual(before, data.settings)
        np.testing.assert_allclose(components['gun']['origin_vehicle_m'], [0, 1.9, .3])

    def test_face_edits_and_module_provenance(self):
        data = scene()
        data.settings['armor_surfaces'][3]['armor_types'][0] = 'special_module'
        data.settings['armor_surfaces'][1]['armor_types'][0] = 'special_module'
        data.settings['armor_surfaces'][1]['module_kind'] = 'track_left'
        data.settings['armor_design'] = dict(overrides={'hull': {'1': dict(thickness=80, armor_type='spaced')}})
        components = flow.collect_component_inputs(data, vehicle(), Sources())
        gun = components['gun']['face_intents'][0]
        self.assertEqual(gun['native_key'], 'gun')
        self.assertTrue(gun['resolution'].startswith('DERIVED'))
        self.assertIsNone(data.settings['armor_surfaces'][3]['module_kind'])
        self.assertEqual(components['chassis']['face_intents'][0]['native_key'], 'leftTrack')
        hull = components['hull']['face_intents'][1]
        self.assertEqual((hull['thickness_mm'], hull['armor_type']), (80., 'spaced'))

    def test_ambiguous_or_unknown_module_blocks(self):
        for role, kind in [('chassis', None), ('hull', None), ('turret', 'unknown')]:
            data = scene()
            row = next(s for s in data.settings['armor_surfaces'] if s['role'] == role)
            row['armor_types'][0] = 'special_module'; row['module_kind'] = kind
            with self.assertRaises(ValueError):flow.collect_component_inputs(data, vehicle(), Sources())

    def test_stale_edits_missing_roles_and_invalid_data_block(self):
        variants = []
        data = scene(); data.settings['armor_design'] = dict(overrides={'gone': {'0': dict(thickness=80)}}); variants.append(data)
        data = scene(); data.settings['armor_surfaces'].pop(); variants.append(data)
        data = scene(); data.settings['armor_surfaces'][0]['matrix'][0][0] = -1; variants.append(data)
        data = scene(); data.settings['armor_surfaces'][0]['thickness'][0] = float('nan'); variants.append(data)
        for data in variants:
            with self.assertRaises(ValueError):flow.collect_component_inputs(data, vehicle(), Sources())

    @patch.object(flow, 'validate_prepared_geometry', return_value={'compound_shape_item': 42})
    def test_recipe_is_bound_to_geometry_but_not_thickness(self, validate):
        data = scene(); components = flow.collect_component_inputs(data, vehicle(), Sources())
        with TemporaryDirectory() as temp:
            folder = Path(temp); raw = b'prepared solid graph'; (folder/'shape.havok').write_bytes(raw)
            rows = {r: dict(input_geometry_sha256=flow.geometry_digest(c), source_havok='shape.havok', sha256=flow.SHA(raw), shape_item=42) for r,c in components.items()}
            path = folder/'recipe.json'; path.write_text(json.dumps(dict(schema='workshop.complete_collision_geometry.v1', components=rows)), encoding='utf-8')
            self.assertEqual(set(flow.load_geometry_recipe(path, components)), set(flow.ROLES))
            data.settings['armor_surfaces'][0]['thickness'][0] = 200
            self.assertEqual(set(flow.load_geometry_recipe(path, flow.collect_component_inputs(data, vehicle(), Sources()))), set(flow.ROLES))
            components['hull']['positions'][0][0] += .001
            with self.assertRaisesRegex(ValueError, '凸分解'):flow.load_geometry_recipe(path, components)
            (folder/'shape.havok').write_bytes(b'changed')
            with self.assertRaises(ValueError):flow.load_geometry_recipe(path, flow.collect_component_inputs(data, vehicle(), Sources()))

    def test_complete_prepare_keeps_noncollision_xml_and_all_server_refs(self):
        import sys, types
        fake = types.ModuleType('tank_workshop.collision_geometry')
        def build(raw, role, positions, indices, intents, **kwargs):
            return dict(raw=(role + ':new_three_branches').encode(), armor={'armor_1': dict(thickness_mm=50, armor_type='armor', overrides={'vehicleDamageFactor': '1'})}, primary_keys=['armor_1'], manifest=dict(all_three_branches=True, root_compacted=True))
        fake.build_component = build
        data = scene(); original = vehicle(); before = ET.tostring(original)
        solids = {r: dict(raw=b'prepared', shape_item=42) for r in flow.ROLES}
        with patch.dict(sys.modules, {'tank_workshop.collision_geometry': fake}), patch.object(flow, 'load_geometry_recipe', return_value=solids):
            report = flow.prepare_complete_collision(data, Sources(), 'china', 'Ch_Test', original, geometry_recipe='explicit')
        self.assertEqual(before, ET.tostring(original))
        self.assertEqual(len(report['private_files']), 4)
        self.assertFalse(report['runtime_verified'])
        self.assertFalse(report['server_physics_synchronized'])
        result = report['vehicle_xml']
        self.assertEqual(result.findtext('custom'), 'original')
        self.assertEqual(result.findtext('hull/hitTester/bbox'), 'keep')
        self.assertEqual(result.findtext('turrets0/Turret/guns/Gun/effects'), 'original_effect')
        self.assertEqual((result.find('turrets0/Turret/guns/Gun').text or '').strip(), 'shared')
        for role, block in flow.component_elements(result).items():
            self.assertEqual(block.findtext('hitTester/collisionModelServer'), flow.component_elements(original)[role].findtext('hitTester/collisionModelServer'))
            self.assertEqual(block.findtext('armor/armor_1/vehicleDamageFactor'), '1')
        self.assertEqual(result.findtext('hull/primaryArmor').split(), ['armor_1'] * 3)

    def test_shared_owner_reference_is_blocked_without_mutation(self):
        import sys, types
        fake = types.ModuleType('tank_workshop.collision_geometry')
        fake.build_component = lambda raw, role, *a, **k: dict(raw=role.encode(), armor={'armor_1': dict(thickness_mm=50, armor_type='armor', overrides={'vehicleDamageFactor': '1'})}, primary_keys=['armor_1'], manifest={})
        data = scene(); target = vehicle()
        target.find('turrets0/Turret/guns/Gun/hitTester/collisionModelClient').text = target.findtext('hull/hitTester/collisionModelClient')
        before = ET.tostring(target)
        solids = {r: dict(raw=b'prepared', shape_item=42) for r in flow.ROLES}
        with patch.dict(sys.modules, {'tank_workshop.collision_geometry': fake}), patch.object(flow, 'load_geometry_recipe', return_value=solids):
            with self.assertRaisesRegex(ValueError, '路径重复'):
                flow.prepare_complete_collision(data, Sources(), 'china', 'Ch_Test', target, geometry_recipe='explicit')
        self.assertEqual(before, ET.tostring(target))

    def test_capture_protects_client_and_leaves_no_output(self):
        import sys, types
        fake = types.ModuleType('tank_workshop.collision_geometry'); fake.validate_component = lambda *a, **k: {}
        with TemporaryDirectory() as temp, patch.dict(sys.modules, {'tank_workshop.collision_geometry': fake}):
            sources = Sources(); sources.root = Path(temp)
            output = Path(temp) / 'res_mods' / 'geometry.json'
            with self.assertRaisesRegex(ValueError, '客户端目录外'):
                flow.capture_geometry_recipe(scene(), sources, vehicle(), {r: 'unused' for r in flow.ROLES}, output)
            self.assertFalse(output.parent.exists())

    def test_host_only_export_never_drops_explicit_collision(self):
        from tank_workshop.tap import export_tap
        data = scene(); data.settings['collision_geometry_recipe'] = 'bound_recipe.json'
        with TemporaryDirectory() as temp:
            output = Path(temp) / 'candidate'
            with self.assertRaisesRegex(ValueError, '宿主克隆'):
                export_tap(data, object(), 'china', 'Host', 'Ch_Test', output, bind=False)
            self.assertFalse(output.exists())

    def test_imported_gate_requires_explicit_recipe(self):
        from tank_workshop.armor_export import ensure_armor_exportable
        data = scene()
        with self.assertRaises(ValueError):ensure_armor_exportable(data)
        data.settings['collision_geometry_recipe'] = 'recipe.json'
        ensure_armor_exportable(data)


if __name__ == '__main__':
    unittest.main()
