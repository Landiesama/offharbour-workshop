"""CPU-only preview regressions; real package proof is optional/read-only."""
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from tank_workshop.chassis_motion_preview import ChassisMotionPreview
from tank_workshop.core import Scene
from tank_workshop.native import import_static_model
from tank_workshop.scaled_chassis import ResourceSources


def _container(sections):
    output = bytearray(struct.pack('<I', 0x42a14e65))
    table = bytearray()
    for name, data in sections.items():
        output.extend(data)
        output.extend(b'\0'*(-len(data) % 4))
        encoded = name.encode()
        table.extend(struct.pack('<I4II', len(data), 0, 0, 0, 0, len(encoded)))
        table.extend(encoded)
        table.extend(b'\0'*(-len(encoded) % 4))
    return bytes(output+table+struct.pack('<I', len(table)))


def _vertices(track=False):
    header = b'BPVTxyznuviiiwwtb'.ljust(64, b'\0')+bytes(4)+b'set3/xyznuviiiwwtbpc'.ljust(64, b'\0')+struct.pack('<I', 4)
    records = bytearray()
    for i in range(4):
        record = bytearray(40)
        struct.pack_into('<3f', record, 0, .1*i, .25+.1*i, .2*i)
        record[12:16] = bytes((127, 254, 127, 0))
        struct.pack_into('<2f', record, 16, i*.2, .1)
        # First two weights are byte30 and byte29, indices byte26/25/24.
        record[26], record[25], record[24] = ((6, 9, 0) if track else (0, 3, 6))
        record[30], record[29] = ((255, 0) if track else (128, 64))
        record[32:40] = bytes((254, 127, 127, 0, 127, 127, 254, 0))
        records.extend(record)
    return header+records


def _fixture(root):
    root = Path(root)
    model = root/'Chassis.model'
    model.write_text('<root><nodefullVisual>Chassis</nodefullVisual></root>', encoding='utf-8')
    nodes = ''.join('<node><identifier>%s</identifier><transform>1 0 0 0 1 0 0 0 1 %s 0 0</transform></node>' % (name, x)
                    for name, x in [('W_L0', -1), ('W_R0', 1), ('Track_L0', -1), ('Track_R0', 1)])
    geometry = lambda key, material: '<geometry><vertices>'+key+'.vertices</vertices><primitive>'+key+'.indices</primitive><primitiveGroup>0<material><identifier>'+material+'</identifier><fx>shaders/std_effects/PBS_tank_skinned_uvtransform.fx</fx></material></primitiveGroup></geometry>'
    visual = '<root>'+nodes+'<renderSet><treatAsWorldSpaceObject>true</treatAsWorldSpaceObject>'+''.join('<node>'+n+'</node>' for n in ('W_L0','W_R0','Track_L0','Track_R0'))+geometry('wheel', 'wheel_mat')+geometry('track', 'track_mat_L')+geometry('track', 'track_mat_R')+'</renderSet></root>'
    model.with_suffix('.visual_processed').write_text(visual, encoding='utf-8')
    indices = b'list'.ljust(64, b'\0')+struct.pack('<II3H4I', 3, 1, 0, 1, 2, 0, 1, 0, 4)
    model.with_suffix('.primitives_processed').write_bytes(_container({'wheel.vertices':_vertices(), 'wheel.indices':indices, 'track.vertices':_vertices(True), 'track.indices':indices}))
    xml = b'''<root><chassis><Exact><wheels><group><isLeft>true</isLeft><template>W_L</template><startIndex>0</startIndex><count>1</count><radius>.3</radius></group><wheel><isLeft>false</isLeft><name>W_R0</name><radius>.4</radius></wheel></wheels><tracks><trackPair><leftMaterial>track_mat_L</leftMaterial><rightMaterial>track_mat_R</rightMaterial><textureScale>-2.7</textureScale></trackPair></tracks></Exact><Wrong/></chassis></root>'''
    sources = {'scripts/item_defs/vehicles/test/Test.xml':xml}
    part = {'nation':'test', 'vehicle':'Test', 'label':'Exact'}
    scene = Scene()
    nodes = import_static_model(scene, model)
    return scene, nodes, sources, part


def _snapshot(scene):
    return {key: {name:(id(getattr(mesh, name)), getattr(mesh, name).copy()) for name in ('positions','normals','uvs','indices')} for key, mesh in scene.meshes.items()}


def _unchanged(test, scene, snapshot):
    for key, fields in snapshot.items():
        for name, (identity, array) in fields.items():
            test.assertEqual(id(getattr(scene.meshes[key], name)), identity)
            np.testing.assert_array_equal(getattr(scene.meshes[key], name), array)


class ChassisMotionPreviewTests(unittest.TestCase):
    def test_cpu_skin_opposite_tracks_neutral_and_immutable(self):
        with tempfile.TemporaryDirectory() as root:
            scene, nodes, sources, part = _fixture(root)
            before = _snapshot(scene)
            with patch.object(ChassisMotionPreview, '_load_source', wraps=ChassisMotionPreview._load_source) as load:
                preview = ChassisMotionPreview(scene, nodes, sources, part, scale=3.47553)
                self.assertEqual(load.call_count, 1)
                self.assertTrue(preview.report['wheel_animation'], preview.report)
                self.assertEqual(preview.report['track_animation'], 'uv_scroll')
                neutral = preview.advance(0)
                for node in nodes:
                    np.testing.assert_array_equal(neutral[node.uuid]['positions'], scene.meshes[node.mesh_id].positions)
                moved = preview.advance(10)
                wheel = nodes[0]
                self.assertFalse(np.allclose(moved[wheel.uuid]['positions'], neutral[wheel.uuid]['positions']))
                self.assertAlmostEqual(preview.report['travel_native']['left'], -preview.report['travel_native']['right'])
                self.assertAlmostEqual(moved[nodes[1].uuid]['uv_offset'][1], -moved[nodes[2].uuid]['uv_offset'][1])
                for node in nodes[1:]:
                    np.testing.assert_array_equal(moved[node.uuid]['positions'], neutral[node.uuid]['positions'])
                for descriptor in moved.values():
                    self.assertTrue(np.isfinite(descriptor['normals']).all())
                back = preview.advance(-10)
                for node in nodes:
                    np.testing.assert_allclose(back[node.uuid]['positions'], neutral[node.uuid]['positions'], atol=1e-5, rtol=0)
                self.assertEqual(load.call_count, 1)
            _unchanged(self, scene, before)
            json.dumps(preview.report)

    def test_straight_travel_animates_both_tracks_and_wheel_skin(self):
        with tempfile.TemporaryDirectory() as root:
            scene, nodes, sources, part = _fixture(root)
            before = _snapshot(scene)
            preview = ChassisMotionPreview(scene, nodes, sources, part, scale=2.0)
            neutral = preview.advance_distance(0)
            wheel, left, right = [node.uuid for node in nodes]
            for metres in (1.5, -1.5):
                with self.subTest(metres=metres):
                    moved = preview.advance_distance(metres)
                    native = metres / 2.0
                    self.assertEqual(preview.report['travel_native'], {'left': native, 'right': native})
                    for track in (left, right):
                        self.assertEqual(moved[track]['uv_offset'], [0.0, native / -2.7])
                        np.testing.assert_array_equal(moved[track]['positions'], neutral[track]['positions'])
                        np.testing.assert_array_equal(moved[track]['normals'], neutral[track]['normals'])
                    # The first wheel vertex uses 128/255 left-wheel and 64/255
                    # right-wheel weights. The remaining influence is stationary.
                    left_angle, right_angle = native / .3, native / .4
                    y = .25 * (128*np.cos(left_angle) + 64*np.cos(right_angle) + 63) / 255
                    z = .25 * (128*np.sin(left_angle) + 64*np.sin(right_angle)) / 255
                    x = neutral[wheel]['positions'][0, 0]
                    np.testing.assert_allclose(moved[wheel]['positions'][0], [x, y, z], atol=1e-7)
                    expected_normal = np.array([0., y, z])
                    expected_normal /= np.linalg.norm(expected_normal)
                    np.testing.assert_allclose(moved[wheel]['normals'][0], expected_normal, atol=1e-7)
                    restored = preview.advance_distance(-metres)
                    self.assertEqual(preview.report['travel_native'], {'left': 0.0, 'right': 0.0})
                    for key, pose in neutral.items():
                        for field in ('positions', 'normals', 'uv_offset'):
                            np.testing.assert_array_equal(restored[key][field], pose[field])
            _unchanged(self, scene, before)

    def test_world_scale_and_combined_yaw_distance_reset(self):
        with tempfile.TemporaryDirectory() as root:
            scene, nodes, sources, part = _fixture(root)
            unit = ChassisMotionPreview(scene, nodes, sources, part)
            scaled = ChassisMotionPreview(scene, nodes, sources, part, scale=4.0)
            neutral = scaled.advance(0)
            expected = unit.advance_distance(.5)
            actual = scaled.advance_distance(2.0)
            for key in expected:
                for field in ('positions', 'normals', 'uv_offset'):
                    np.testing.assert_array_equal(actual[key][field], expected[key][field])
            combined = scaled.advance(30.0)
            turn = np.deg2rad(30) * scaled.report['half_track_gauge_native']
            for node, side, expected_travel in zip(nodes[1:], ('left', 'right'), (.5 + turn, .5 - turn)):
                self.assertAlmostEqual(scaled.report['travel_native'][side], expected_travel)
                self.assertAlmostEqual(combined[node.uuid]['uv_offset'][1], expected_travel / -2.7)
            with self.assertRaises(ValueError):
                scaled.advance_distance(float('inf'))
            sampled = scaled.advance(0)
            for key in combined:
                for field in ('positions', 'normals', 'uv_offset'):
                    np.testing.assert_array_equal(sampled[key][field], combined[key][field])
            restored = scaled.reset()
            self.assertEqual(scaled.report['travel_native'], {'left': 0.0, 'right': 0.0})
            for key in neutral:
                for field in ('positions', 'normals', 'uv_offset'):
                    np.testing.assert_array_equal(restored[key][field], neutral[key][field])

    def test_native_three_weights_and_nonwheel_matrix_stays_fixed(self):
        with tempfile.TemporaryDirectory() as root:
            scene, nodes, sources, part = _fixture(root)
            preview = ChassisMotionPreview(scene, nodes, sources, part)
            skin = preview._descriptors[nodes[0].uuid]['skin']
            np.testing.assert_allclose(skin['weights'][0], [128/255, 64/255, 63/255])
            np.testing.assert_array_equal(skin['bones'][0], [0, 1, 2])
            angle = 12.
            moved = preview.advance(angle)[nodes[0].uuid]['positions']
            expected = np.zeros_like(moved)
            for column, name in enumerate(skin['names'][:3]):
                matrix = skin['matrices'][column].copy()
                if name in preview._wheels:
                    side, radius = preview._wheels[name]
                    a = preview.report['travel_native'][side]/radius
                    c, s = np.cos(a), np.sin(a)
                    matrix[:3,:3] = matrix[:3,:3]@np.array([[1,0,0],[0,c,-s],[0,s,c]])
                expected += (skin['raw_positions']@matrix[:3,:3].T+matrix[:3,3])*skin['weights'][:,column,None]
            np.testing.assert_allclose(moved, expected, atol=1e-12)

    def test_blendbone_inverse_bind_rotates_about_exact_wheel_pivot(self):
        with tempfile.TemporaryDirectory() as root:
            scene, nodes, sources, part = _fixture(root)
            visual_path = Path(root)/'Chassis.visual_processed'
            import xml.etree.ElementTree as ET
            visual = ET.fromstring(visual_path.read_bytes())
            for element in visual.findall('node')[:2]:
                name = element.findtext('identifier')
                wheel_x = -1 if name == 'W_L0' else 1
                child = ET.SubElement(element, 'node')
                ET.SubElement(child, 'identifier').text = name+'_BlendBone'
                ET.SubElement(child, 'transform').text = '1 0 0 0 1 0 0 0 1 %s 0 0' % -wheel_x
            for reference in visual.findall('renderSet/node')[:2]:
                reference.text += '_BlendBone'
            visual_path.write_bytes(ET.tostring(visual))
            scene = Scene()
            nodes = import_static_model(scene, Path(root)/'Chassis.model')
            preview = ChassisMotionPreview(scene, nodes, sources, part)
            self.assertTrue(preview.report['wheel_animation'], preview.report)
            self.assertEqual(preview.report['wheel_names'], ['W_L0', 'W_R0'])
            skin = preview._descriptors[nodes[0].uuid]['skin']
            neutral = preview.advance(0)
            moved = preview.advance(11)[nodes[0].uuid]['positions']
            expected = np.zeros_like(moved)
            for column in range(3):
                matrix = skin['matrices'][column]
                binding = skin['wheel_bindings'].get(column)
                if binding:
                    name, wheel_world, inverse_bind = binding
                    side, radius = preview._wheels[name]
                    a = preview.report['travel_native'][side]/radius
                    c, s = np.cos(a), np.sin(a)
                    animated = wheel_world.copy()
                    animated[:3,:3] = wheel_world[:3,:3]@np.array([[1,0,0],[0,c,-s],[0,s,c]])
                    matrix = animated@inverse_bind
                expected += (skin['raw_positions']@matrix[:3,:3].T+matrix[:3,3])*skin['weights'][:,column,None]
            np.testing.assert_allclose(moved, expected, atol=1e-12)
            np.testing.assert_array_equal(preview.reset()[nodes[0].uuid]['positions'], neutral[nodes[0].uuid]['positions'])

    def test_scale_cancels_and_reset_is_neutral(self):
        with tempfile.TemporaryDirectory() as root:
            scene, nodes, sources, part = _fixture(root)
            a = ChassisMotionPreview(scene, nodes, sources, part)
            b = ChassisMotionPreview(scene, nodes, sources, part, scale=7)
            scaled = b.advance(7)
            for key, value in a.advance(7).items():
                np.testing.assert_array_equal(value['positions'], scaled[key]['positions'])
            neutral = b.reset()
            for node in nodes:
                np.testing.assert_array_equal(neutral[node.uuid]['positions'], scene.meshes[node.mesh_id].positions)
                self.assertEqual(neutral[node.uuid]['uv_offset'], [0,0])
            for scale in (0, -1, float('nan'), [1,2,3], True):
                with self.assertRaises(ValueError):
                    ChassisMotionPreview(scene, nodes, sources, part, scale)
            with self.assertRaises(ValueError):
                a.advance(float('inf'))

    def test_exact_chassis_and_edited_or_unsupported_skin_report_unavailable(self):
        with tempfile.TemporaryDirectory() as root:
            scene, nodes, sources, part = _fixture(root)
            wrong = ChassisMotionPreview(scene, nodes, sources, dict(part, label='Absent'))
            self.assertFalse(wrong.report['wheel_animation'])
            self.assertEqual(wrong.advance(10), {})
            scene.meshes[nodes[0].mesh_id].positions[0, 0] += 1
            edited = ChassisMotionPreview(scene, nodes, sources, part)
            self.assertFalse(edited.report['wheel_animation'])
            self.assertTrue(any('mismatch' in reason for reason in edited.report['reasons']))
            path = Path(root)/'Chassis.primitives_processed'
            path.write_bytes(path.read_bytes().replace(b'set3/xyznuviiiwwtbpc', b'set3/unsupportedxxx'))
            with patch.object(ChassisMotionPreview, '_load_source', wraps=ChassisMotionPreview._load_source) as load:
                bad = ChassisMotionPreview(scene, nodes, sources, part)
                self.assertEqual(load.call_count, 1)
                self.assertFalse(bad.report['wheel_animation'])
                self.assertTrue(bad.report['reasons'])
                self.assertEqual(bad.advance(3), {})
                self.assertEqual(load.call_count, 1)

    def test_real_r115_readonly_proof_when_resources_available(self):
        scripts = Path('H:/WOT_DEV/res/packages/scripts.pkg')
        cache = Path(__file__).resolve().parents[1]/'artifacts/component_library/20261114_130128_984754/05_chassis-6/part_1brjl478/res'
        model = cache/'vehicles/russian/R115_IS-3_auto/normal/lod0/Chassis.model'
        if not scripts.is_file() or not model.is_file():
            self.skipTest('Optional read-only R115 native package/cache are absent')
        sources = ResourceSources(packages=[scripts], native_only=True)
        part = {'nation':'ussr', 'vehicle':'R115_IS-3_auto_S', 'label':'Chassis_R115_IS-3_auto_S'}
        scene = Scene()
        nodes = import_static_model(scene, model, cache)
        before = _snapshot(scene)
        preview = ChassisMotionPreview(scene, nodes, sources, part, scale=3.47553)
        self.assertTrue(preview.report['wheel_animation'], preview.report)
        self.assertEqual(preview.report['track_animation'], 'uv_scroll', preview.report)
        neutral = preview.advance(0)
        positive = preview.advance(8)
        travel = dict(preview.report['travel_native'])
        self.assertGreater(travel['left'], 0)
        self.assertLess(travel['right'], 0)
        deltas = {key:float(np.abs(positive[key]['positions']-neutral[key]['positions']).max()) for key in preview.report['animated_nodes']}
        self.assertTrue(any(value > 1e-5 for value in deltas.values()))
        self.assertTrue(all(np.isfinite(d['normals']).all() for d in positive.values()))
        back = preview.advance(-8)
        residual = max(float(np.abs(back[key]['positions']-neutral[key]['positions']).max()) for key in back)
        self.assertLessEqual(residual, 1e-5)
        _unchanged(self, scene, before)
        proof = dict(preview.report, positive_travel_native=travel, wheel_position_max_deltas=deltas,
                     steps_back_max_residual=residual, scene_arrays_immutable=True,
                     scene_array_ids_unchanged=True, normals_finite=True,
                     exact_native_script_source=str(scripts), cached_model_source=str(model))
        print('R115_CPU_PREVIEW_PROOF='+json.dumps(proof, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main()
