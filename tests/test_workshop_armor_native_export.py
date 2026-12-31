"""Native armor staging, source ownership, transforms, gates and XML transactions."""
from copy import deepcopy
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop.core import Scene, Node
from tank_workshop.armor_native_export import prepare_native_armor, NativeArmorExportError, ROLES


LABELS = dict(chassis='Tracks', hull='Hull', turret='Turret', gun='Gun')


def component(tag, role):
    result = ET.Element(tag)
    ET.SubElement(result, 'keepSource').text = 'do-not-copy'
    armor = ET.SubElement(result, 'armor')
    a = ET.SubElement(armor, 'armor_1'); a.text = '120.000'
    ET.SubElement(a, 'vehicleDamageFactor').text = '0'
    ET.SubElement(a, 'chanceToHitByProjectile').text = '1'
    hit = ET.SubElement(result, 'hitTester')
    ET.SubElement(hit, 'collisionModelClient').text = 'vehicles/native/explicit/collision_client/' + role + '.model'
    ET.SubElement(hit, 'collisionModelServer').text = 'vehicles/native/explicit/collision/' + role + '.model'
    ET.SubElement(hit, 'customTester').text = 'kept'
    return result


def source_xml():
    root = ET.Element('Tank')
    root.append(component('hull', 'hull'))
    c = ET.SubElement(root, 'chassis'); c.append(component('Tracks', 'chassis'))
    t = ET.SubElement(root, 'turrets0'); turret = component('Turret', 'turret'); t.append(turret)
    guns = ET.SubElement(turret, 'guns'); guns.append(component('Gun', 'gun'))
    return root


def target_xml():
    root = source_xml()
    root.tag = 'New'
    for a in root.iter('armor_1'): a.text = '999'
    for element in root.iter('keepSource'): element.tag = 'keepHost'; element.text = 'host-other-parameter'
    for element in root.iter('collisionModelClient'): element.text = 'host/wrong_client.model'
    for element in root.iter('collisionModelServer'): element.text = 'host/wrong_server.model'
    return root


class Sources:
    def __init__(self):
        self.root = source_xml()
        self.reads, self.xml_reads = [], []
        self.files = {'vehicles/native/explicit/%s/%s.havok' % (folder, role):
                      (folder + ':' + role).encode() for folder in ('collision', 'collision_client') for role in ROLES}
        self.registry = ET.fromstring('<root><shared/></root>')
        self.common = ET.fromstring('<root><materials><armor_1><vehicleDamageFactor>1.0</vehicleDamageFactor></armor_1></materials></root>')

    def xml(self, path, *args):
        self.xml_reads.append(path)
        if path.endswith('/common/vehicle.xml'): return self.common
        if path.endswith('/components/guns.xml'): return self.registry
        if path.endswith('/Tank.xml'): return self.root
        raise FileNotFoundError(path)

    def read(self, path):
        self.reads.append(path)
        if path not in self.files: raise FileNotFoundError(path)
        return self.files[path], 'fixture-package'


def setup_scene():
    scene = Scene(); scene.settings['armor_native_enabled'] = True
    roots, materials = {}, {}
    for role in ROLES:
        root = scene.add_empty(role); root.role = role; roots[role] = root
        part = dict(nation='ussr', vehicle='Tank', role=role, label=LABELS[role],
                    model='vehicles/russian/Tank/normal/lod0/' + LABELS[role] + '.model')
        node = Node('native', parent=root.uuid, mesh_id='mesh',
                    settings=dict(source_part=part, instance_id=role))
        scene.nodes[node.uuid] = node; materials[role] = node
    plan = dict(roots=dict(chassis=roots['chassis'].uuid, hull=roots['hull'].uuid,
                           turrets=[roots['turret'].uuid]), main_turret=roots['turret'].uuid,
                barrels=[dict(gun=roots['gun'].uuid)],
                origins={root.uuid: [0, 0, 0] for root in roots.values()})
    return scene, roots, materials, plan


def writer(raw, scale, translation):
    return raw + b':private', dict(exportable=True, collision_coverage_complete=True,
                                  full_resource_scaled=False, runtime_verified=False,
                                  scale=scale, translation=list(translation), body_names_unchanged=True)


def decoded(raw, source=''):
    body = dict(positions=np.array([[0.,0.,0.], [1.,0.,0.], [0.,1.,0.], [1.,1.,0.]]),
                indices=np.array([[0,1,2], [1,3,2]], dtype=np.uint32),
                body_item=7, body_ordinal=0, shape_name='s_armor_1', armor_key='armor_1')
    return dict(meshes=[body], errors=[])


def edit_surface(scene, nodes, role='hull', edits=None):
    body = decoded(b'')['meshes'][0]
    surface = dict(body, id='edit', provenance='havok', role=role, instance_id=role,
                   source_part=deepcopy(nodes[role].settings['source_part']))
    scene.settings['armor_surfaces'] = [surface]
    scene.settings['armor_design'] = dict(overrides=dict(edit=edits or {'0': {'thickness': 180}, '1': {'thickness': 180}}))
    return surface


@patch('tank_workshop.armor_native_export.transform_havok', side_effect=writer)
class NativeArmorTests(unittest.TestCase):
    def prepare(self, scene, sources=None, vehicle=None, plan=None):
        return prepare_native_armor(scene, sources or Sources(), 'ussr', 'Private', vehicle if vehicle is not None else target_xml(), plan)

    def test_disabled_is_strict_noop_without_sources_or_havok(self, write):
        scene = Scene(); vehicle = target_xml()
        report = self.prepare(scene, object(), vehicle)
        self.assertFalse(report['enabled']); self.assertTrue(report['exportable'])
        self.assertIs(report['vehicle_xml'], vehicle); self.assertEqual(report['private_files'], {})
        write.assert_not_called()
        scene.settings['armor_native_enabled'] = 'true'
        self.assertFalse(self.prepare(scene, object(), vehicle)['enabled'])

    def test_explicit_logical_hit_tester_full_armor_and_no_mutation(self, write):
        scene, roots, nodes, plan = setup_scene(); sources = Sources(); vehicle = target_xml()
        before = ET.tostring(vehicle); source_before = ET.tostring(sources.root); settings = deepcopy(scene.settings)
        report = self.prepare(scene, sources, vehicle, plan)
        self.assertTrue(report['exportable']); self.assertEqual(report['status'], 'prepared')
        self.assertEqual(ET.tostring(vehicle), before); self.assertEqual(ET.tostring(sources.root), source_before)
        self.assertEqual(scene.settings, settings); self.assertIsNot(report['vehicle_xml'], vehicle)
        self.assertEqual(len(report['private_files']), 4)
        self.assertTrue(all(path.endswith('.havok') for path in report['private_files']))
        self.assertTrue(all('collision_client' in path for path in sources.reads))
        hull = report['vehicle_xml'].find('hull')
        self.assertEqual(hull.findtext('armor/armor_1'), '120.000')
        self.assertEqual(hull.findtext('armor/armor_1/vehicleDamageFactor'), '0')
        self.assertEqual(hull.findtext('keepHost'), 'host-other-parameter'); self.assertIsNone(hull.find('keepSource'))
        self.assertEqual(hull.findtext('hitTester/customTester'), 'kept')
        self.assertEqual(hull.findtext('hitTester/collisionModelServer'), 'vehicles/native/explicit/collision/hull.model')
        self.assertEqual(hull.findtext('hitTester/collisionModelClient'), 'vehicles/russian/Private/collision_client/hull.model')
        self.assertFalse(report['runtime_verified']); self.assertFalse(report['full_resource_scaled'])
        self.assertTrue(all(not s['client_writer']['full_resource_scaled'] for s in report['sources']))

    def test_actual_trs_overrides_stale_metadata_and_subtracts_user_pivot(self, write):
        scene, roots, nodes, plan = setup_scene()
        roots['hull'].position = [10, 2, 3]; nodes['hull'].position = [4, 5, 6]; nodes['hull'].scale = [3,3,3]
        plan['origins'][roots['hull'].uuid] = [12, 3, 4]
        scene.settings['assembly_instances'] = [dict(part=nodes['hull'].settings['source_part'], instance_id='hull', scale=[99]*3)]
        report = self.prepare(scene, plan=plan)
        audit = next(s for s in report['sources'] if s['role'] == 'hull')
        self.assertEqual(audit['scale'], 3); self.assertEqual(audit['translation'], [2,4,5])
        self.assertEqual(audit['transform_source'], 'scene.world_matrix')
        self.assertFalse(audit['server_not_transformed'])
        self.assertIn('vehicles/russian/Private/collision/hull.havok', report['private_files'])
        self.assertEqual(audit['client_writer']['translation'], audit['server_writer']['translation'])

    def test_many_material_meshes_one_instance(self, write):
        scene, roots, nodes, plan = setup_scene()
        for i in range(4):
            extra = deepcopy(nodes['chassis']); extra.uuid += str(i); scene.nodes[extra.uuid] = extra
        report = self.prepare(scene, plan=plan)
        self.assertEqual(len(report['sources']), 4); self.assertEqual(write.call_count, 4)
        self.assertEqual(len(next(s for s in report['sources'] if s['role'] == 'chassis')['nodes']), 5)

    def test_multiple_physical_hulls_share_one_collision_profile(self, write):
        scene, roots, nodes, plan = setup_scene()
        extra = deepcopy(nodes['hull']); extra.uuid += 'copy'; extra.settings['instance_id'] = 'copy'
        scene.nodes[extra.uuid] = extra
        report = self.prepare(scene, plan=plan)
        self.assertTrue(report['exportable'])
        collapsed = report['collapsed_instances']['hull']
        self.assertEqual(collapsed['chosen'], 'hull')
        self.assertIn('copy', collapsed['shared'])
        self.assertEqual(len([p for p in report['private_files'] if 'collision_client' in p]), 4)

    def test_split_material_pose_blocks(self, write):
        scene, roots, nodes, plan = setup_scene()
        extra = deepcopy(nodes['hull']); extra.uuid += 'copy'; extra.position = [1,0,0]; scene.nodes[extra.uuid] = extra
        with self.assertRaisesRegex(NativeArmorExportError, 'ambiguity'):
            self.prepare(scene, plan=plan)

    def test_rotation_nonuniform_negative_zero_gate(self, write):
        for field, value in [('rotation', [0,1,0]), ('scale', [1,2,1]), ('scale', [-1,-1,-1]), ('scale', [0,0,0])]:
            with self.subTest(field=field, value=value):
                scene, roots, nodes, plan = setup_scene(); setattr(nodes['hull'], field, value)
                with self.assertRaisesRegex(NativeArmorExportError, 'unsupported TRS'):
                    self.prepare(scene, plan=plan)

    def test_missing_chassis_or_gun_is_blocked(self, write):
        for role in ('chassis', 'gun'):
            scene, roots, nodes, plan = setup_scene(); scene.nodes.pop(nodes[role].uuid)
            with self.assertRaisesRegex(NativeArmorExportError, 'missing native collision source roles: ' + role):
                self.prepare(scene, plan=plan)

    def test_hidden_turret_no_body_allowed_and_no_host_hit_tester(self, write):
        scene, roots, nodes, plan = setup_scene(); scene.nodes.pop(nodes['turret'].uuid)
        roots['turret'].settings['hidden_turret'] = True
        report = self.prepare(scene, plan=plan)
        self.assertEqual(len(report['private_files']), 3)
        self.assertIsNone(report['vehicle_xml'].find('turrets0/Turret/hitTester'))
        self.assertIn('hidden_turret', report)

    def test_hidden_marker_with_visible_unknown_turret_is_blocked(self, write):
        scene, roots, nodes, plan = setup_scene(); nodes['turret'].settings.clear()
        roots['turret'].settings['hidden_turret'] = True
        with self.assertRaisesRegex(NativeArmorExportError, 'turret'):
            self.prepare(scene, plan=plan)

    def test_source_owner_role_mismatch_blocks(self, write):
        scene, roots, nodes, plan = setup_scene(); nodes['hull'].parent = roots['gun'].uuid
        with self.assertRaisesRegex(NativeArmorExportError, 'owner mismatch'):
            self.prepare(scene, plan=plan)

    def test_transformed_server_missing_keeps_source_reference_and_warns(self, write):
        scene, roots, nodes, plan = setup_scene(); nodes['hull'].scale = [2]*3
        source = Sources(); source.files.pop('vehicles/native/explicit/collision/hull.havok')
        vehicle = target_xml(); before = ET.tostring(vehicle)
        report = self.prepare(scene, source, vehicle, plan)
        self.assertEqual(ET.tostring(vehicle), before)
        hull = report['vehicle_xml'].find('hull')
        self.assertEqual(hull.findtext('hitTester/collisionModelServer'), 'vehicles/native/explicit/collision/hull.model')
        self.assertTrue(report['sources'][-1]['server_not_transformed'])
        self.assertTrue(any('服务端碰撞' in w for w in report['warnings']))

    def test_transformed_server_missing_blocks_in_strict_mode(self, write):
        scene, roots, nodes, plan = setup_scene(); nodes['hull'].scale = [2]*3
        scene.settings['armor_native_strict_server'] = True
        source = Sources(); source.files.pop('vehicles/native/explicit/collision/hull.havok')
        with self.assertRaisesRegex(NativeArmorExportError, 'server_not_transformed'):
            self.prepare(scene, source, plan=plan)

    def test_missing_client_no_visual_fallback_when_explicit(self, write):
        scene, roots, nodes, plan = setup_scene(); source = Sources()
        source.files.pop('vehicles/native/explicit/collision_client/hull.havok')
        with self.assertRaises(NativeArmorExportError) as cm:
            self.prepare(scene, source, plan=plan)
        self.assertIn('explicit/collision_client/hull.havok', str(cm.exception))
        self.assertEqual(cm.exception.report['private_files'], {})

    def test_shared_gun_merges_local_hit_tester_override(self, write):
        scene, roots, nodes, plan = setup_scene(); source = Sources()
        local = source.root.find('turrets0/Turret/guns/Gun')
        for child in list(local): local.remove(child)
        local.text = 'shared'; h = ET.SubElement(local, 'hitTester')
        ET.SubElement(h, 'collisionModelClient').text = 'vehicles/native/explicit/collision_client/gun.model'
        source.registry.find('shared').append(component('Gun', 'gun'))
        report = self.prepare(scene, source, plan=plan)
        gun = report['vehicle_xml'].find('turrets0/Turret/guns/Gun')
        self.assertEqual(gun.findtext('armor/armor_1'), '120.000')
        self.assertEqual(gun.findtext('hitTester/customTester'), 'kept')

    def test_writer_incomplete_report_blocks(self, write):
        write.side_effect = lambda *args: (b'bad', dict(exportable=True, collision_coverage_complete=False))
        scene, roots, nodes, plan = setup_scene()
        with self.assertRaisesRegex(NativeArmorExportError, 'complete collision') as cm:
            self.prepare(scene, plan=plan)
        self.assertFalse(cm.exception.report['writer_error']['collision_coverage_complete'])

    def test_hull_edit_does_not_decode_unedited_turret(self, write):
        scene, roots, nodes, plan = setup_scene()
        edit_surface(scene, nodes)
        with patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded) as decode:
            report = self.prepare(scene, plan=plan)
        decode.assert_called_once_with(b'collision_client:hull',
                                       'vehicles/native/explicit/collision_client/hull.havok')
        self.assertEqual(report['vehicle_xml'].findtext('hull/armor/armor_1'), '180')
        self.assertIn('vehicles/russian/Private/collision_client/turret.havok', report['private_files'])

    def test_turret_edit_validates_only_verified_collision_branch(self, write):
        scene, roots, nodes, plan = setup_scene()
        edit_surface(scene, nodes, role='turret')
        vehicle = target_xml()
        before = ET.tostring(vehicle)

        def write_with_manifest(raw, scale, translation):
            transformed, report = writer(raw, scale, translation)
            report['collision_bodies'] = [{'body_item': 7, 'body_ordinal': 0}]
            return transformed, report

        write.side_effect = write_with_manifest
        result = decoded(b'')
        extra = dict(result['meshes'][0], body_item=99)
        result['meshes'].append(extra)
        result['errors'].append(dict(body_item=98, body_ordinal=0,
                                     shape_name='trigger', error='unsupported codec'))
        scene.settings['armor_native_strict_regions'] = True
        with patch('tank_workshop.armor_native_export.decode_havok_mesh', return_value=result):
            report = self.prepare(scene, vehicle=vehicle, plan=plan)
            self.assertEqual(report['vehicle_xml'].findtext('turrets0/Turret/armor/armor_1'), '180')
            result['errors'].append(dict(body_item=7, body_ordinal=0,
                                         shape_name='s_armor_1', error='broken mesh'))
            with self.assertRaisesRegex(NativeArmorExportError, r'turret .*turret\.havok.*s_armor_1: broken mesh'):
                self.prepare(scene, vehicle=vehicle, plan=plan)
            result['errors'].pop()
            result['meshes'].pop(0)
            with self.assertRaisesRegex(NativeArmorExportError, 'missing collision bodies'):
                self.prepare(scene, vehicle=vehicle, plan=plan)
        self.assertEqual(ET.tostring(vehicle), before)

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_unbound_default_module_degrades_to_armor_with_warning(self, decode, write):
        scene, roots, nodes, plan = setup_scene()
        edit_surface(scene, nodes, edits={'0': {'thickness': 180}})
        body = decoded(b'')['meshes'][0]
        module_surface = dict(body, id='gun_breech', provenance='havok', role='gun',
                              instance_id='gun', armor_key='gunBreech', shape_name='s_gunBreech',
                              source_part=deepcopy(nodes['gun'].settings['source_part']),
                              armor_types=['special_module', 'special_module'])
        scene.settings['armor_surfaces'] = [scene.settings['armor_surfaces'][0], module_surface]
        report = self.prepare(scene, plan=plan)
        self.assertTrue(report['exportable'])
        rows = report['unbound_default_modules']
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['role'], rows[0]['reason']), ('gun', 'no_native_module_binding'))
        self.assertTrue(any('外部模块' in warning and 'gun/' in warning
                            for warning in report['warnings']))

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_explicit_module_faces_without_binding_become_spaced(self, decode, write):
        scene, roots, nodes, plan = setup_scene()
        body = decoded(b'')['meshes'][0]
        surface = dict(body, id='explicit', provenance='havok', role='hull', instance_id='hull',
                       source_part=deepcopy(nodes['hull'].settings['source_part']),
                       armor_types=['special_module', 'special_module'])
        scene.settings['armor_surfaces'] = [surface]
        scene.settings['armor_design'] = dict(overrides={'explicit': {
            '0': {'armor_type': 'special_module'}, '1': {'armor_type': 'special_module'}}})
        report = self.prepare(scene, plan=plan)
        change = report['armor_changes'][0]
        self.assertEqual(change['category'], 'spaced')
        self.assertTrue(any('外部模块没有原生设备绑定' in warning for warning in report['warnings']))
        self.assertNotIn('unbound_default_modules', report)


        from tank_workshop.armor_native_export import NativeRegionConflict
        scene, roots, nodes, plan = setup_scene()
        edit_surface(scene, nodes, edits={'0': {'thickness': 100}, '1': {'thickness': 250}})
        vehicle = target_xml()
        with self.assertRaises(NativeRegionConflict) as caught:
            self.prepare(scene, vehicle=vehicle, plan=plan)
        conflict = caught.exception
        self.assertEqual((conflict.role, conflict.armor_key), ('hull', 'armor_1'))
        self.assertEqual({row['thickness'] for row in conflict.values}, {100.0, 250.0})
        self.assertEqual(sum(row['faces'] for row in conflict.values), 2)
        self.assertEqual(vehicle.findtext('hull/armor/armor_1'), '999')

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_forced_region_thickness_resolves_conflict_and_warns(self, decode, write):
        scene, roots, nodes, plan = setup_scene()
        edit_surface(scene, nodes, edits={'0': {'thickness': 100}, '1': {'thickness': 250}})
        scene.settings['armor_native_region_uniform'] = {'hull/armor_1': 200}
        report = self.prepare(scene, plan=plan)
        region = report['vehicle_xml'].find('hull/armor/armor_1')
        self.assertEqual(region.text, '200')
        self.assertEqual(region.findtext('vehicleDamageFactor'), '0')
        change = report['armor_changes'][0]
        self.assertEqual(change['scope'], 'region_forced_uniform')
        self.assertEqual({row['thickness'] for row in change['expanded']['replaced_values']},
                         {100.0, 250.0})
        self.assertTrue(any('统一值' in warning for warning in report['warnings']))


        scene, roots, nodes, plan = setup_scene(); edit_surface(scene, nodes)
        report = self.prepare(scene, plan=plan)
        region = report['vehicle_xml'].find('hull/armor/armor_1')
        self.assertEqual(region.text, '180'); self.assertEqual(region.findtext('vehicleDamageFactor'), '0')
        self.assertEqual(region.findtext('chanceToHitByProjectile'), '1')
        self.assertEqual(report['armor_changes'][0]['scope'], 'entire_native_region')

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_subset_region_edit_expands_and_warns(self, decode, write):
        scene, roots, nodes, plan = setup_scene(); edit_surface(scene, nodes, edits={'0': {'thickness': 180}})
        report = self.prepare(scene, plan=plan)
        self.assertEqual(report['vehicle_xml'].findtext('hull/armor/armor_1'), '180')
        self.assertEqual(report['armor_changes'][0]['scope'], 'region_expanded_from_plate_edit')
        self.assertTrue(any('整块' in w for w in report['warnings']))

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_subset_region_edit_can_require_split_in_strict_mode(self, decode, write):
        scene, roots, nodes, plan = setup_scene(); scene.settings['armor_native_strict_regions'] = True
        edit_surface(scene, nodes, edits={'0': {'thickness': 180}})
        with self.assertRaisesRegex(NativeArmorExportError, 'region split required'):
            self.prepare(scene, plan=plan)

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_unchanged_subset_preserves_source_text(self, decode, write):
        scene, roots, nodes, plan = setup_scene(); edit_surface(scene, nodes, edits={'0': {'thickness': 120}})
        report = self.prepare(scene, plan=plan)
        self.assertEqual(report['vehicle_xml'].findtext('hull/armor/armor_1'), '120.000')

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_spaced_conversion_uses_verified_common_defaults(self, decode, write):
        scene, roots, nodes, plan = setup_scene()
        edit_surface(scene, nodes, edits={str(i): {'armor_type': 'spaced'} for i in range(2)})
        report = self.prepare(scene, plan=plan)
        region = report['vehicle_xml'].find('hull/armor/armor_1')
        self.assertEqual(region.findtext('vehicleDamageFactor'), '0'); self.assertIsNone(region.find('extra'))
        self.assertIsNone(region.find('damageKind'))

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_external_module_exports_as_no_damage_region(self, decode, write):
        scene, roots, nodes, plan = setup_scene()
        edit_surface(scene, nodes, edits={str(i): {'armor_type': 'special_module'} for i in range(2)})
        report = self.prepare(scene, plan=plan)
        region = report['vehicle_xml'].find('hull/armor/armor_1')
        self.assertEqual(region.findtext('vehicleDamageFactor'), '0')
        self.assertEqual(report['armor_changes'][0]['category'], 'spaced')
        self.assertTrue(any('间隙装甲' in w for w in report['warnings']))

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_unknown_common_damage_semantics_blocks(self, decode, write):
        scene, roots, nodes, plan = setup_scene(); source = Sources(); source.common = ET.Element('root')
        edit_surface(scene, nodes, edits={str(i): {'armor_type': 'spaced'} for i in range(2)})
        with self.assertRaisesRegex(NativeArmorExportError, 'damage semantics'):
            self.prepare(scene, source, plan=plan)

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_stale_edit_or_obj_is_never_ignored(self, decode, write):
        for mismatch in ('instance', 'obj', 'topology'):
            scene, roots, nodes, plan = setup_scene(); s = edit_surface(scene, nodes)
            if mismatch == 'instance': s['instance_id'] = 'old'
            elif mismatch == 'obj': s['provenance'] = 'collision_obj'
            else: s['positions'] = s['positions'] + 1
            with self.assertRaises(NativeArmorExportError): self.prepare(scene, plan=plan)

    def test_imported_collision_without_overrides_blocks(self, write):
        scene, roots, nodes, plan = setup_scene()
        scene.settings['armor_surfaces'] = [dict(provenance='collision_obj')]
        with self.assertRaisesRegex(NativeArmorExportError, 'topology writer'):
            self.prepare(scene, plan=plan)
        write.assert_not_called()

    def test_ambiguous_unselected_host_components_block(self, write):
        scene, roots, nodes, plan = setup_scene(); target = target_xml()
        target.find('chassis').append(ET.Element('Other'))
        with self.assertRaisesRegex(NativeArmorExportError, 'selected target component must be unique'):
            self.prepare(scene, vehicle=target, plan=plan)

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_explicit_armor_sets_vehicle_damage_factor_one(self, decode, write):
        scene, roots, nodes, plan = setup_scene()
        edit_surface(scene, nodes, edits={str(i): {'armor_type': 'armor'} for i in range(2)})
        report = self.prepare(scene, plan=plan)
        self.assertEqual(report['vehicle_xml'].findtext('hull/armor/armor_1/vehicleDamageFactor'), '1')

    @patch('tank_workshop.armor_native_export.decode_havok_mesh', side_effect=decoded)
    def test_partial_category_edit_applies_to_whole_region(self, decode, write):
        scene, roots, nodes, plan = setup_scene()
        edit_surface(scene, nodes, edits={'0': {'armor_type': 'spaced'}})
        report = self.prepare(scene, plan=plan)
        self.assertEqual(report['vehicle_xml'].findtext('hull/armor/armor_1/vehicleDamageFactor'), '0')
        self.assertEqual(report['armor_changes'][0]['scope'], 'region_expanded_from_plate_edit')

    def test_shared_gun_local_thickness_preserves_shared_properties(self, write):
        scene, roots, nodes, plan = setup_scene(); source = Sources()
        shared = component('Gun', 'gun'); source.registry.find('shared').append(shared)
        local = source.root.find('turrets0/Turret/guns/Gun')
        for child in list(local): local.remove(child)
        local.text = 'shared'
        ET.SubElement(ET.SubElement(local, 'armor'), 'armor_1').text = '42'
        report = self.prepare(scene, source, plan=plan)
        gun = report['vehicle_xml'].find('turrets0/Turret/guns/Gun')
        self.assertEqual(gun.findtext('armor/armor_1'), '42')
        self.assertEqual(gun.findtext('armor/armor_1/chanceToHitByProjectile'), '1')
        self.assertEqual(gun.findtext('armor/armor_1/vehicleDamageFactor'), '0')

    @patch('tank_workshop.armor_native_export.decode_havok_mesh')
    def test_bound_native_track_gun_and_device_keep_exact_kind(self, decode, write):
        for role, key, shape in [('chassis', 'leftTrack', 's_leftTrack'),
                                 ('gun', 'gun', 's_gun'),
                                 ('turret', 'surveyingDevice', 's_surveyingDevice')]:
            scene, roots, nodes, plan = setup_scene(); source = Sources()
            body = decoded(b'')['meshes'][0]; body.update(armor_key=key, shape_name=shape)
            decode.return_value = dict(meshes=[body], errors=[])
            comp = {'chassis': source.root.find('chassis/Tracks'),
                    'gun': source.root.find('turrets0/Turret/guns/Gun'),
                    'turret': source.root.find('turrets0/Turret')}[role]
            region = comp.find('armor/armor_1'); region.tag = key
            ET.SubElement(region, 'extra').text = 'nativeHealthBinding'
            ET.SubElement(region, 'damageKind').text = 'auto' if role == 'chassis' else 'device'
            surface = edit_surface(scene, nodes, role, {str(i): {'thickness': 160, 'armor_type': 'special_module'} for i in range(2)})
            surface.update(armor_key=key, shape_name=shape)
            report = self.prepare(scene, source, plan=plan)
            target = {'chassis':'chassis/Tracks', 'gun':'turrets0/Turret/guns/Gun', 'turret':'turrets0/Turret'}[role]
            out = report['vehicle_xml'].find(target + '/armor/' + key)
            self.assertEqual(out.text, '160'); self.assertEqual(out.findtext('extra'), 'nativeHealthBinding')
            self.assertEqual(out.findtext('damageKind'), 'auto' if role == 'chassis' else 'device')
            self.assertEqual(report['armor_changes'][0]['category'], 'special_module')


class NativeArmorRealWriterTests(unittest.TestCase):
    def test_typed_tag0_complete_client_server_real_transform(self):
        from test_workshop_havok_transform import _fixture
        from tank_workshop.havok_mesh import TagMeshReader
        scene, roots, nodes, plan = setup_scene(); source = Sources()
        original = _fixture(rotation=True)
        source.files = {key: original for key in source.files}
        nodes['hull'].scale = [1.25]*3; nodes['hull'].position = [.2, .3, .4]
        before = ET.tostring(source.root)
        report = prepare_native_armor(scene, source, 'ussr', 'Private', target_xml(), plan)
        self.assertTrue(report['exportable']); self.assertEqual(len(report['private_files']), 5)
        self.assertEqual(ET.tostring(source.root), before)
        self.assertTrue(all(raw == original for raw in source.files.values()))
        a = TagMeshReader(original); old_body = a.bodies()[0]
        old = a.mesh(old_body['data_item'])['positions']
        old_m = np.asarray(old_body['body_matrix'])
        expected = (old @ old_m[:3,:3].T + old_m[:3,3])*1.25 + [.2,.3,.4]
        for folder in ('collision_client', 'collision'):
            raw = report['private_files']['vehicles/russian/Private/' + folder + '/hull.havok']
            b = TagMeshReader(raw); body = b.bodies()[0]; m = np.asarray(body['body_matrix'])
            actual = b.mesh(body['data_item'])['positions'] @ m[:3,:3].T + m[:3,3]
            np.testing.assert_allclose(actual, expected, atol=1e-5, rtol=0)
        hull_audit = next(s for s in report['sources'] if s['role'] == 'hull')
        self.assertTrue(hull_audit['client_writer']['collision_coverage_complete'])
        self.assertFalse(hull_audit['client_writer']['full_resource_scaled'])
        self.assertFalse(hull_audit['server_writer']['runtime_verified'])

    def test_typed_tag0_unsupported_body_preserves_transaction_and_writer_report(self):
        from test_workshop_havok_transform import _fixture
        scene, roots, nodes, plan = setup_scene(); source = Sources()
        source.files = {key: _fixture(unsupported_second=True) for key in source.files}
        target = target_xml(); before = ET.tostring(target)
        with self.assertRaises(NativeArmorExportError) as cm:
            prepare_native_armor(scene, source, 'ussr', 'Private', target, plan)
        self.assertEqual(cm.exception.report['private_files'], {})
        self.assertFalse(cm.exception.report['writer_error']['collision_coverage_complete'])
        self.assertEqual(cm.exception.report['writer_error']['collision_body_count'], 2)
        self.assertEqual(ET.tostring(target), before)


if __name__ == '__main__':
    unittest.main()
