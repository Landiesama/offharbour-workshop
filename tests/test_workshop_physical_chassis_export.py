import copy
import hashlib
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np
from tank_workshop.core import Scene
from tank_workshop.physical_chassis_export import (apply_physical_chassis, resolve_physical_chassis,
                                                 PhysicalChassisError, _translate_generated)

PART = {'nation':'ussr', 'vehicle':'R115_IS-3_auto_S', 'role':'chassis',
        'label':'Chassis_R115_IS-3_auto_S',
        'model':'vehicles/russian/R115_IS-3_auto/normal/lod0/Chassis.model',
        'origin':'metadata/cache-only'}


class PhysicalChassisExportTests(unittest.TestCase):
    def scene(self, submeshes=2):
        scene = Scene()
        parent = scene.add_empty('chassis pivot');parent.role = 'chassis'
        parent.scale = [2, 2, 2]
        nodes = []
        for i in range(submeshes):
            node = scene.add_empty('material ' + str(i));node.parent = parent.uuid
            node.scale = [1.737765]*3
            node.settings.update(source_part=copy.deepcopy(PART), source_resource_model=PART['model'],
                                 instance_id='chassis-1', source_role='chassis')
            nodes.append(node)
        # Arbitrary copies of other roles must not constrain the physical path.
        for i in range(5):
            node = scene.add_empty('hull copy');node.role = 'hull'
        scene.settings['physical_chassis'] = {'enabled':True, 'source_part':copy.deepcopy(PART),
                                               'upper_body_offset':[0, 9, 0]}
        return scene, nodes

    def vehicle(self):
        return ET.fromstring('<root><chassis><UserChassis><hullPosition>0 .970778917 0</hullPosition><health>123</health><models><undamaged>old.model</undamaged></models></UserChassis></chassis><hull><turretPositions><turret>0 4 0</turret></turretPositions></hull><turrets0><T><gunPosition>0 2 0</gunPosition><guns><G><ammo>7</ammo></G></guns></T></turrets0><tracks><static/></tracks></root>')

    def fake_build(self, sources, nation, vehicle, label, scale, prefix, output, *, allowed_output_root=None):
        self.build_args = sources, nation, vehicle, label, scale, prefix, output
        self.assertFalse(output.exists())
        self.assertEqual(Path(allowed_output_root).resolve(), output.parent.parent.resolve())
        ref = prefix + '/vehicles/russian/R115_IS-3_auto/normal/lod0/Chassis.model'
        target = output / 'res' / ref;target.parent.mkdir(parents=True)
        raw = b'<root><nodefullVisual>private/stem</nodefullVisual></root>'
        target.write_bytes(raw)
        fragment = ET.Element(label)
        models = ET.SubElement(fragment, 'models')
        for state in ('undamaged', 'destroyed', 'exploded'):
            ET.SubElement(models, state).text = ref
        ET.SubElement(fragment, 'tracks').append(ET.Element('native'))
        ET.SubElement(fragment, 'wheels')
        return {'status':'offline_candidate_built', 'closure_verified':True, 'block_reasons':[],
                'scaled_chassis_xml_bytes':ET.tostring(fragment), 'private_paths':[ref],
                'resources':[{'private_resource':ref, 'sha256':hashlib.sha256(raw).hexdigest()}],
                'inputs':[{'resource':PART['model'], 'origin':'native.pkg!/source'}],
                'field_changes':[{'action':'length_times_scale'}]}

    def run_apply(self, root, scene, vehicle=None, build=None, plan=None, anchor_error=None):
        vehicle = vehicle if vehicle is not None else self.vehicle()
        models = {'chassis':'vehicles/russian/User/normal/lod0/Chassis.model',
                  'hull':'userHull', 'turret':'userTurret', 'gun':'userGun'}
        with patch('tank_workshop.physical_chassis_export.ResourceSources') as resources, \
             patch('tank_workshop.physical_chassis_export.build_scaled_chassis', side_effect=build or self.fake_build) as builder, \
             patch('tank_workshop.chassis_anchor.align_chassis_anchor', return_value={'target_verified':True}, side_effect=anchor_error) as align:
            report = apply_physical_chassis(scene, vehicle, models, SimpleNamespace(packages=[Path('native.pkg')]),
                                            'User', root / 'staging' / 'res', plan or {'origins':{'hull':np.array([0, 1, 0])}})
            if report.get('physical'):
                align.assert_called_once_with(root.resolve()/'work'/'native_physics'/'res', [0, .970778917, 0])
        return report, models, vehicle, resources, builder

    def test_native_only_actual_world_scale_and_preserve_user_xml(self):
        scene, nodes = self.scene()
        before = self.vehicle();original = ET.tostring(before)
        primary = before.find('chassis')[0]
        body = {key:ET.tostring(before.find(key)) for key in ('hull', 'turrets0')}
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
            report, models, after, resources, builder = self.run_apply(Path(d), scene, before)
            resources.assert_called_once_with(packages=[Path('native.pkg')], native_only=True)
            self.assertAlmostEqual(self.build_args[4], 3.47553)
            self.assertEqual(self.build_args[1:4], ('ussr', PART['vehicle'], PART['label']))
            self.assertEqual(self.build_args[5], 'vehicles/russian/User/physical_chassis')
            self.assertEqual(self.build_args[6], Path(d).resolve() / 'work' / 'native_physics')
            self.assertIs(after, before);self.assertIs(after.find('chassis')[0], primary)
            self.assertEqual(primary.tag, 'UserChassis')
            self.assertEqual(primary.findtext('hullPosition'), '0 .970778917 0')
            self.assertEqual(primary.findtext('health'), '123')
            for key, raw in body.items():self.assertEqual(ET.tostring(after.find(key)), raw)
            self.assertIsNone(after.find('tracks'));self.assertIsNotNone(primary.find('tracks/native'))
            self.assertEqual(models['hull'], 'userHull')
            self.assertTrue(report['physical']);self.assertFalse(report['runtime_validated'])
            self.assertFalse(report['anchors']['upper_body_offset_applied'])
            self.assertEqual(report['anchors']['upper_body_offset'], [0, 9, 0])
            self.assertEqual(report['scale_source']['kind'], 'scene.world_matrix')
            self.assertEqual(len(report['scale_source']['nodes']), 2)
            for rel in report['private_paths']:self.assertTrue((Path(d)/'staging'/'res'/rel).is_file())

    def test_export_outside_workspace_is_supported(self):
        scene, _ = self.scene()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            self.assertFalse(root.is_relative_to(Path.cwd().resolve()))
            report, _, _, _, _ = self.run_apply(root, scene)
            self.assertTrue(report['physical'])
            self.assertEqual(Path(report['work_dir']), root / 'work' / 'native_physics')
            for rel in report['private_paths']:
                self.assertTrue((root / 'staging' / 'res' / rel).is_file())

    def test_existing_physics_stage_is_preserved_and_explained(self):
        scene, _ = self.scene()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            stage = root / 'work' / 'native_physics'
            stage.mkdir(parents=True)
            marker = stage / 'keep.txt'
            marker.write_text('user data', encoding='utf-8')
            with self.assertRaisesRegex(PhysicalChassisError, '临时目录已存在'):
                self.run_apply(root, scene)
            self.assertEqual(marker.read_text(encoding='utf-8'), 'user data')

    def test_bound_export_serializes_physical_after_static_track_cleanup(self):
        from test_workshop_assembly import AssemblyTests
        from test_workshop_vehicles import VehicleTests
        from tank_workshop.assembly_export import export_bound_vehicle
        import zipfile
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
            root = Path(d)
            sources, xmlprefix = VehicleTests().fixture(root)
            scene, roots, _ = AssemblyTests().scene(root, stations=1)
            mesh = next(n for n in scene.nodes.values() if n.parent == roots['chassis'].uuid)
            mesh.settings.update(source_part=copy.deepcopy(PART), source_resource_model=PART['model'],
                                 source_role='chassis', instance_id='chassis-1')
            mesh.scale = [3.47553]*3
            scene.settings['physical_chassis'] = {'enabled':True}
            for side in ('left', 'right'):
                node = scene.import_obj(root/'part.obj')[0];node.role = 'track_' + side
                node.parent = roots['chassis'].uuid;node.settings['track'] = {'mode':'uv_scroll'}
            with patch('tank_workshop.physical_chassis_export.ResourceSources'), \
                 patch('tank_workshop.physical_chassis_export.build_scaled_chassis', side_effect=self.fake_build), \
                 patch('tank_workshop.chassis_anchor.align_chassis_anchor', return_value={'readback_verified':True}):
                report = export_bound_vehicle(scene, sources, 'uk', 'Host', 'PhysicalRoute', root/'output')
            self.assertTrue(report['physical_chassis']['physical'])
            self.assertEqual(report['tracks']['mode'], 'native_physical')
            self.assertTrue(report['models']['chassis'].startswith('vehicles/british/PhysicalRoute/physical_chassis/'))
            xml = ET.parse(root/'output'/'staging'/'res'/(xmlprefix+'PhysicalRoute.xml')).getroot()
            self.assertIsNotNone(xml.find('chassis')[0].find('tracks/native'))
            self.assertIsNone(xml.find('tracks'))
            self.assertEqual(xml.find('chassis')[0].findtext('hullPosition'), '0 1 0')
            self.assertEqual(xml.findtext('hull/turretPositions/turret'), '0 1 0')
            with zipfile.ZipFile(report['package']['path']) as package:
                for rel in report['physical_chassis']['private_paths']:
                    self.assertIn('res/' + rel, package.namelist())
            self.assertFalse(any('底盘为静态视觉' in w for w in report['warnings']))

    def test_resource_translation_subtracts_plan_chassis_origin(self):
        scene, nodes = self.scene()
        parent = scene.nodes[nodes[0].parent];parent.position = [10, 20, 30]
        plan = {'roots':{'chassis':parent.uuid}, 'origins':{parent.uuid:np.array([10, 20, 30])}}
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
            report, _, _, _, _ = self.run_apply(Path(d), scene, plan=plan)
            self.assertEqual(report['translation'], [10, 20, 30])
            self.assertEqual(report['resource_translation'], [0, 0, 0])
            self.assertTrue(report['anchors']['alignment']['target_verified'])

    def test_anchor_failure_does_not_copy_or_mutate_user_xml(self):
        scene, _ = self.scene();vehicle = self.vehicle();before = ET.tostring(vehicle)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
            with self.assertRaisesRegex(PhysicalChassisError, 'missing V'):
                self.run_apply(Path(d), scene, vehicle, anchor_error=ValueError('missing V'))
            self.assertEqual(ET.tostring(vehicle), before)
            self.assertFalse((Path(d)/'staging').exists())

    def test_bad_transforms_and_duplicate_instance_fail_before_build_or_files(self):
        for mode in ('nonuniform', 'rotation', 'negative', 'multiple', 'split_submesh', 'wrong_source', 'wrong_scale'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
                scene, nodes = self.scene()
                if mode == 'nonuniform':nodes[0].scale = [1, 2, 1]
                if mode == 'rotation':
                    for node in nodes:node.rotation = [0, 5, 0]
                if mode == 'negative':
                    for node in nodes:node.scale = [-1, -1, -1]
                if mode == 'multiple':nodes[1].settings['instance_id'] = 'chassis-2'
                if mode == 'split_submesh':nodes[1].position = [0, 1, 0]
                if mode == 'wrong_source':scene.settings['physical_chassis']['source_part']['label'] = 'Guessed'
                if mode == 'wrong_scale':scene.settings['physical_chassis']['scale'] = 3.4
                with patch('tank_workshop.physical_chassis_export.build_scaled_chassis') as build:
                    with self.assertRaises(PhysicalChassisError) as error:self.run_apply(Path(d), scene)
                    self.assertEqual(error.exception.report['status'], 'blocked')
                    build.assert_not_called()
                self.assertEqual(list(Path(d).iterdir()), [])

    def test_no_settings_and_explicit_static_are_noops(self):
        for cfg in (None, {'enabled':False}):
            scene, _ = self.scene()
            if cfg is None:scene.settings.pop('physical_chassis')
            else:scene.settings['physical_chassis'] = cfg
            vehicle = self.vehicle();raw = ET.tostring(vehicle)
            with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
                report, _, vehicle, resources, build = self.run_apply(Path(d), scene, vehicle)
                resources.assert_not_called();build.assert_not_called()
                self.assertFalse(report['physical']);self.assertEqual(ET.tostring(vehicle), raw)
                self.assertEqual(list(Path(d).iterdir()), [])

    def test_instance_record_fallback_and_missing_source_rejected(self):
        scene = Scene();scene.settings['physical_chassis'] = {'enabled':True}
        scene.settings['assembly_instances'] = [{'instance_id':'chassis-1', 'role':'chassis', 'part':PART,
                                                  'scale':[3.47553]*3, 'world_position':[1, 2, 3]}]
        report = resolve_physical_chassis(scene)
        self.assertAlmostEqual(report['scale'], 3.47553)
        self.assertEqual(report['translation'], [1, 2, 3])
        scene.settings.pop('assembly_instances')
        with self.assertRaises(PhysicalChassisError):resolve_physical_chassis(scene)

    def test_build_blocked_never_mutates_or_copies(self):
        scene, _ = self.scene();vehicle = self.vehicle();raw = ET.tostring(vehicle)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
            with self.assertRaisesRegex(PhysicalChassisError, 'Native schema missing'):
                self.run_apply(Path(d), scene, vehicle, build=lambda *a, **kw:{'status':'blocked', 'block_reasons':['Native schema missing']})
            self.assertEqual(ET.tostring(vehicle), raw)
            self.assertFalse((Path(d)/'staging').exists())

    def test_private_set_checked_before_any_copy_or_xml_merge(self):
        scene, _ = self.scene();vehicle = self.vehicle();raw = ET.tostring(vehicle)
        def broken(*args, **kwargs):
            report = self.fake_build(*args, **kwargs)
            report['private_paths'].append(report['private_paths'][0] + '.missing')
            return report
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
            with self.assertRaises(PhysicalChassisError):self.run_apply(Path(d), scene, vehicle, build=broken)
            self.assertEqual(ET.tostring(vehicle), raw)
            self.assertFalse((Path(d)/'staging').exists())

    def test_translation_root_track_and_xml_coordinate_frames(self):
        fragment = ET.fromstring('<C><models><undamaged>vehicles/private/Chassis.model</undamaged></models><physicalTracks><left><segmentsPlaneOffset>-1</segmentsPlaneOffset><collisionHull><bottom><part><xStart>5</xStart><ySamples>7 8</ySamples></part></bottom></collisionHull><snapWheels><top><basePos>5 7</basePos><shiftVec>1 2</shiftVec></top></snapWheels><sourceCollisionHullPoints><point>1 2 3</point></sourceCollisionHullPoints></left></physicalTracks></C>')
        visual = b'<root><node><identifier>Scene Root</identifier><transform>1 0 0 0 1 0 0 0 1 0 0 0</transform><node><identifier>Wheel</identifier><transform>1 0 0 0 1 0 0 0 1 1 2 3</transform></node></node><boundingBox><min>0 0 0</min><max>1 1 1</max></boundingBox></root>'
        track = b'<COLLADA><library_visual_scenes><visual_scene><node><matrix>.01 0 0 0 0 .01 0 0 0 0 .01 0 0 0 0 1</matrix><node><matrix>1 0 0 100 0 1 0 200 0 0 1 300 0 0 0 1</matrix></node></node></visual_scene></library_visual_scenes></COLLADA>'
        payloads = {'vehicles/private/Chassis.visual_processed':visual, 'vehicles/private/left.track':track,
                    'vehicles/private/segment.visual_processed':visual, 'vehicles/private/Chassis.primitives_processed':b'skin bytes'}
        _translate_generated(fragment, payloads, [10, 20, 30])
        root = ET.fromstring(payloads['vehicles/private/Chassis.visual_processed'])
        self.assertEqual(root.findtext('node/transform').split()[-3:], ['10', '20', '30'])
        self.assertEqual(root.findtext('node/node/transform').split()[-3:], ['1', '2', '3'])
        tr = ET.fromstring(payloads['vehicles/private/left.track'])
        matrices = tr.findall('.//matrix')
        self.assertEqual([float(matrices[0].text.split()[i]) for i in (3, 7, 11)], [10, 20, 30])
        self.assertEqual(matrices[0].text.split()[0], '0.01')
        self.assertEqual(matrices[1].text.split()[3], '100')
        self.assertEqual(fragment.findtext('.//segmentsPlaneOffset'), '9')
        self.assertEqual(fragment.findtext('.//xStart'), '35')
        self.assertEqual(fragment.findtext('.//ySamples'), '27 28')
        self.assertEqual(fragment.findtext('.//basePos'), '35 27')
        self.assertEqual(fragment.findtext('.//point'), '11 22 33')
        self.assertEqual(fragment.findtext('.//shiftVec'), '1 2')
        self.assertEqual(payloads['vehicles/private/segment.visual_processed'], visual)
        self.assertEqual(payloads['vehicles/private/Chassis.primitives_processed'], b'skin bytes')


if __name__ == '__main__':
    unittest.main()
