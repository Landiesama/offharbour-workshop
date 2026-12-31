"""Independent hand-packed fixtures: these tests never call the exporter writer."""
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np
from tank_workshop.load_diagnostics import (
    Finding, STATUS_LABELS, diagnose_export, diagnose_scene, diagnose_template,
    report_json, report_text, show_diagnostics,
)

VEHICLE = 'scripts/item_defs/vehicles/uk/Fixture.xml'
MODEL = 'vehicles/british/Fixture/normal/lod0/Chassis.model'
VISUAL = MODEL.removesuffix('.model') + '.visual_processed'
PRIMITIVES = MODEL.removesuffix('.model') + '.primitives_processed'
TEXTURE = 'vehicles/british/Fixture/texture/AM.dds'


def container(sections):
    result = bytearray(struct.pack('<I', 0x42A14E65)); table = bytearray()
    for name, data in sections.items():
        result += data
        encoded = name.encode('utf-8')
        table += struct.pack('<I', len(data)) + bytes(16) + struct.pack('<I', len(encoded))
        table += encoded + bytes((-len(encoded)) % 4)
    return bytes(result + table + struct.pack('<I', len(table)))


def triangle(*, normal=(127, 127, 255), tangent=(255, 127, 127), binormal=(127, 255, 127),
             bad_index=False, flipped=False, declaration=b'set3/xyznuvtbpc', uv_degenerate=False):
    # XY right triangle, outward N=+Z, dP/dU=+X, dP/dV=+Y.
    # Bytes are written explicitly as the externally specified engine layout.
    vertices = b'BPVTxyznuvtb'.ljust(64, b'\0') + bytes(4) + declaration.ljust(64, b'\0') + struct.pack('<I', 3)
    for p, uv in (((0., 0., 0.), (0., 0.)), ((1., 0., 0.), (1., 0.)), ((0., 1., 0.), (0., 1.))):
        vertices += struct.pack('<3f4B2f4B4B', *p, *normal, 0, *(uv if not uv_degenerate else (0., 0.)), *tangent, 0, *binormal, 0)
    face = (0, 1, 2) if flipped else (0, 2, 1)
    if bad_index:
        face = (0, 2, 9)
    indices = b'list'.ljust(64, b'\0') + struct.pack('<II3H4I', 3, 1, *face, 0, 1, 0, 3)
    return {'vertices': vertices, 'indices': indices}


def dds(*, mipmaps=1, truncate=0, dx10=False):
    raw = bytearray(148 if dx10 else 128)
    raw[:4] = b'DDS '
    struct.pack_into('<I', raw, 4, 124)
    struct.pack_into('<I', raw, 8, 0x2100f)
    struct.pack_into('<II', raw, 12, 4, 4)
    struct.pack_into('<I', raw, 28, mipmaps)
    struct.pack_into('<II', raw, 76, 32, 4 if dx10 else 0x41)
    raw[84:88] = b'DX10' if dx10 else bytes(4)
    struct.pack_into('<I', raw, 88, 32)
    if dx10:
        struct.pack_into('<5I', raw, 128, 71, 3, 0, 1, 0)
        data = bytes(8 * max(1, mipmaps))
    else:
        data = bytes(sum(max(1, 4 >> i) ** 2 * 4 for i in range(max(1, mipmaps))))
    return bytes(raw) + (data[:-truncate] if truncate else data)


def fixture(root, *, nodes=('Scene Root', 'WD_L0', 'WD_R0', 'HP_Track_Exhaus_1'),
            tracks=False, sections=None, geometry_size=102, texture=True,
            normal_visual=None):
    root = Path(root)
    def emit(rel, raw):
        path = root / rel; path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw if isinstance(raw, bytes) else raw.encode('utf-8'))
    track_xml = '<tracks><trackPair><leftMaterial>track_mat_L_skinned</leftMaterial><rightMaterial>track_mat_R_skinned</rightMaterial></trackPair></tracks>' if tracks else ''
    emit(VEHICLE, '<Fixture><chassis><Chassis_Test><models><undamaged>' + MODEL + '</undamaged></models>'
         '<drivingWheels>WD_L0 WD_R0</drivingWheels><wheels><group><template>WD_L</template><startIndex>0</startIndex><count>1</count></group></wheels>' + track_xml +
         '</Chassis_Test></chassis><hull><models><undamaged>' + MODEL + '</undamaged></models>'
         '<exhaust><pixie>gas_medium</pixie><nodes>HP_Track_Exhaus_1</nodes></exhaust></hull></Fixture>')
    emit(MODEL, '<root><nodefullVisual>' + MODEL.removesuffix('.model') + '</nodefullVisual></root>')
    tree = '<node><identifier>Scene Root</identifier>' + ''.join('<node><identifier>' + name + '</identifier></node>' for name in nodes if name != 'Scene Root') + '</node>'
    tex = '<property>diffuseMap<Texture>' + TEXTURE + '</Texture></property>' if texture else ''
    visual = ('<root>' + tree + '<renderSet><node>Scene Root</node><geometry><vertices>vertices</vertices><primitive>indices</primitive>'
              '<primitiveGroup>0<material><identifier>tank_chassis_01</identifier>' + tex + '</material></primitiveGroup>'
              '</geometry></renderSet><geometrySize>' + str(geometry_size) + '</geometrySize></root>')
    emit(VISUAL, normal_visual or visual)
    emit(PRIMITIVES, container(sections if sections is not None else triangle()))
    if texture:
        emit(TEXTURE, dds())
    return root


class FakeSources:
    def __init__(self, root):
        self.root = Path(root)
    def read(self, rel):
        path = self.root / rel
        if not path.is_file():
            raise FileNotFoundError(rel)
        return path.read_bytes(), 'res/packages/fixture.pkg'


class LoadDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def findings(self, **kwargs):
        return diagnose_export(self.root, VEHICLE, **kwargs)

    def test_hand_packed_geometry_passes_without_reader_writer_agreement(self):
        fixture(self.root)
        # The implementation must not use the project's writer or static decoder.
        with patch('tank_workshop.exporter.build_static_primitives', side_effect=AssertionError('writer called')), \
             patch('tank_workshop.native.decode_static', side_effect=AssertionError('reader called')):
            findings = self.findings()
        self.assertFalse([f for f in findings if f.status == 'fail'])
        self.assertTrue(any(f.code == 'geometry.independent' and f.status == 'pass' for f in findings))
        self.assertTrue(any(f.code == 'texture.dds_mipmaps' and f.status == 'warning' for f in findings))
        self.assertTrue(any(f.code == 'visual.geometry_size' and f.status == 'pass' for f in findings))
        self.assertEqual([f.status for f in findings if f.code == 'runtime.scope'], ['unverified'])

    def test_missing_wheel_and_exhaust_report_exact_definition_and_visual(self):
        fixture(self.root, nodes=('Scene Root',))
        failed = [f for f in self.findings() if f.code == 'vehicle.node_reference' and f.status == 'fail']
        self.assertEqual({f.details['node'] for f in failed}, {'WD_L0', 'WD_R0', 'HP_Track_Exhaus_1'})
        self.assertTrue(all(VEHICLE.replace('/', os.sep) in f.path for f in failed))
        self.assertTrue(all(VISUAL.replace('/', os.sep) in f.details['target_visual'] for f in failed))
        self.assertTrue(all(f.remedy for f in failed))

    def test_stale_static_track_materials_fail_but_absent_optional_tracks_do_not(self):
        fixture(self.root, tracks=True)
        failed = [f for f in self.findings() if f.code == 'vehicle.track_material' and f.status == 'fail']
        self.assertEqual({f.details['material'] for f in failed}, {'track_mat_L_skinned', 'track_mat_R_skinned'})
        fixture(self.root, tracks=False)
        self.assertFalse(any(f.code == 'vehicle.track_material' for f in self.findings()))

    def test_missing_visual_primitives_and_texture_are_separate_actionable_failures(self):
        fixture(self.root)
        (self.root / TEXTURE).unlink()
        (self.root / PRIMITIVES).unlink()
        findings = self.findings()
        self.assertTrue(any(f.code == 'resource.texture' and f.status == 'fail' and TEXTURE.replace('/', os.sep) in f.path for f in findings))
        self.assertTrue(any(f.code == 'resource.primitives' and f.status == 'fail' for f in findings))
        (self.root / VISUAL).unlink()
        self.assertTrue(any(f.code == 'resource.xml' and f.status == 'fail' and VISUAL.replace('/', os.sep) in f.path for f in self.findings()))

    def test_index_bounds_declaration_and_geometry_size_have_failures(self):
        for sections, size, code in ((triangle(bad_index=True), 102, 'geometry.index_range'),
                                     (triangle(declaration=b'wrong'), 102, 'geometry.declaration'),
                                     (triangle(), 777, 'visual.geometry_size')):
            with self.subTest(code=code):
                fixture(self.root, sections=sections, geometry_size=size)
                self.assertTrue(any(f.code == code and f.status == 'fail' for f in self.findings()))

    def test_processed_vertex_length_and_container_table_are_checked(self):
        sections = triangle(); sections['vertices'] = sections['vertices'][:-1]
        fixture(self.root, sections=sections)
        self.assertTrue(any(f.code == 'geometry.vertex_length' and f.status == 'fail' for f in self.findings()))
        raw = (self.root / PRIMITIVES).read_bytes()
        (self.root / PRIMITIVES).write_bytes(raw[:-3])
        self.assertTrue(any(f.code == 'resource.primitives' and f.status == 'fail' for f in self.findings()))

    def test_unit_length_but_wrong_normals_detected_against_actual_faces(self):
        # Inverted N is still unit length and orthogonal. A structural roundtrip
        # alone would pass; the triangle cross product exposes the mismatch.
        fixture(self.root, sections=triangle(normal=(127, 127, 0)))
        findings = self.findings()
        self.assertTrue(any(f.code == 'geometry.face_normals' and f.status == 'warning' for f in findings))
        self.assertFalse(any(f.code == 'geometry.basis_encoding' for f in findings))

    def test_orthonormal_but_wrong_uv_tangents_detected_independently(self):
        fixture(self.root, sections=triangle(tangent=(0, 127, 127), binormal=(127, 0, 127)))
        findings = self.findings()
        self.assertTrue(any(f.code == 'geometry.uv_basis' for f in findings))
        self.assertFalse(any(f.code == 'geometry.basis_orthogonal' for f in findings))

    def test_signed_normal_bytes_trigger_bias_encoding_hint(self):
        fixture(self.root, sections=triangle(normal=(0, 0, 127), tangent=(127, 0, 0), binormal=(0, 127, 0)))
        findings = self.findings()
        self.assertTrue(any(f.code == 'geometry.basis_encoding' and '-1→0' in f.remedy for f in findings))

    def test_degenerate_uv_warns_without_false_geometry_pass(self):
        fixture(self.root, sections=triangle(uv_degenerate=True))
        findings = self.findings()
        self.assertTrue(any(f.code == 'geometry.uv_degenerate' for f in findings))
        self.assertFalse(any(f.code == 'geometry.independent' for f in findings))

    def test_dds_truncation_full_mips_and_dx10_hint(self):
        fixture(self.root)
        (self.root / TEXTURE).write_bytes(dds(mipmaps=3, truncate=1))
        self.assertTrue(any(f.code == 'texture.dds_length' and f.status == 'fail' for f in self.findings()))
        (self.root / TEXTURE).write_bytes(dds(mipmaps=3))
        self.assertFalse(any(f.code == 'texture.dds_mipmaps' for f in self.findings()))
        (self.root / TEXTURE).write_bytes(dds(dx10=True))
        self.assertTrue(any(f.code == 'texture.dds_dx10' for f in self.findings()))

    def test_template_and_overlay_sources_share_reader_protocol(self):
        native = self.root / 'client'; fixture(native)
        source = FakeSources(native)
        rows = diagnose_template(source, VEHICLE)
        self.assertFalse([f for f in rows if f.status == 'fail'])
        self.assertTrue(any('fixture.pkg' in f.path for f in rows))
        exported = self.root / 'export'; exported.mkdir()
        dest = exported / VEHICLE; dest.parent.mkdir(parents=True); dest.write_bytes((native / VEHICLE).read_bytes())
        self.assertFalse([f for f in diagnose_export(exported, VEHICLE, sources=source) if f.status == 'fail'])
        self.assertTrue(any(f.status == 'fail' for f in diagnose_export(exported, VEHICLE)))

    def test_destroyed_models_not_required_to_retain_live_wheel_nodes(self):
        fixture(self.root)
        destroyed = MODEL.replace('Chassis.model', 'Destroyed.model')
        destroyed_visual = VISUAL.replace('Chassis.visual_processed', 'Destroyed.visual_processed')
        destroyed_primitives = PRIMITIVES.replace('Chassis.primitives_processed', 'Destroyed.primitives_processed')
        (self.root / destroyed).write_text('<root><nodefullVisual>' + destroyed.removesuffix('.model') + '</nodefullVisual></root>', encoding='utf-8')
        tree = ET.parse(self.root / VISUAL)
        for node in list(tree.getroot().find('node').findall('node')):
            tree.getroot().find('node').remove(node)
        tree.write(self.root / destroyed_visual)
        (self.root / destroyed_primitives).write_bytes((self.root / PRIMITIVES).read_bytes())
        definition = ET.parse(self.root / VEHICLE)
        ET.SubElement(definition.getroot().find('chassis/Chassis_Test/models'), 'destroyed').text = destroyed
        definition.write(self.root / VEHICLE)
        self.assertFalse([f for f in self.findings() if f.status == 'fail'])

    def test_declared_only_no_mandatory_wheels_exhaust_guesses(self):
        fixture(self.root, nodes=('Scene Root',))
        definition = ET.parse(self.root / VEHICLE)
        for holder, tags in ((definition.getroot().find('chassis/Chassis_Test'), ('drivingWheels', 'wheels')),
                             (definition.getroot().find('hull'), ('exhaust',))):
            for tag in tags:
                holder.remove(holder.find(tag))
        definition.write(self.root / VEHICLE)
        self.assertFalse([f for f in self.findings() if f.status == 'fail'])

    def test_runtime_feedback_keeps_render_problem_and_unverified_scope(self):
        fixture(self.root)
        findings = self.findings(runtime_feedback={'visible': True, 'coordinates_correct': True, 'material_shadow_issue': True})
        self.assertTrue(any(f.code == 'runtime.visible' and f.status == 'pass' and f.details['source'] == 'user_feedback' for f in findings))
        self.assertTrue(any(f.code == 'runtime.material_shadow' and f.status == 'warning' for f in findings))
        self.assertTrue(any(f.code == 'runtime.scope' and f.status == 'unverified' for f in findings))
        data = json.loads(report_json(findings))
        self.assertEqual(data['schema'], 'tank_workshop.load_diagnostics.v1')
        self.assertIn('不代表', data['scope'])
        self.assertIn('材质/阴影异常', data['known_runtime_feedback'])
        self.assertIn('处理：', report_text(findings))

    def test_autodiscovery_path_argument_and_missing_directory(self):
        fixture(self.root)
        findings = diagnose_export(Path(self.root))
        self.assertTrue(any(f.code == 'geometry.independent' for f in findings))
        missing = diagnose_export(self.root / 'missing', VEHICLE)
        self.assertEqual(missing[0].code, 'resource.root')
        self.assertEqual(missing[0].status, 'fail')
        outside = self.findings() + diagnose_export(self.root, '../outside.xml')
        self.assertTrue(any(f.status == 'fail' and '相对路径' in f.reason for f in outside))

    def test_scene_preflight_empty_and_missing_mesh_are_actionable(self):
        self.assertEqual(diagnose_scene(None)[0].code, 'scene.selection')
        from tank_workshop.core import Scene, Node
        scene = Scene(); node = Node('missing', mesh_id='absent'); scene.nodes[node.uuid] = node
        findings = diagnose_scene(scene)
        self.assertTrue(any(f.code == 'scene.mesh' and f.status == 'fail' for f in findings))

    def test_unknown_status_is_not_silently_serialized(self):
        with self.assertRaises(ValueError):
            Finding('wrong', 'all_game_passed', '', '', '')


class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            raise unittest.SkipTest('PySide6 未安装；算法测试独立运行')
        cls.app = QApplication.instance() or QApplication([])

    def test_scrollable_filter_report_copy_save_and_nonblocking_api(self):
        from PySide6.QtWidgets import QWidget
        with tempfile.TemporaryDirectory() as d:
            root = fixture(Path(d) / 'res')
            parent = QWidget()
            dialog = show_diagnostics(parent, resource=Path(root), vehicle_rel=VEHICLE,
                                      runtime_feedback={'visible': True, 'coordinates_correct': True, 'material_shadow_issue': True})
            try:
                self.assertTrue(dialog.isVisible())
                self.assertIs(parent._load_diagnostics_dialog, dialog)
                self.assertEqual(dialog.target.currentData(), 'export')
                self.assertGreater(dialog.tree.topLevelItemCount(), 0)
                dialog.filter.setCurrentIndex(dialog.filter.findData('warning'))
                for i in range(dialog.tree.topLevelItemCount()):
                    self.assertEqual(dialog.tree.topLevelItem(i).text(0), STATUS_LABELS['warning'])
                dialog.search.setText('mipmap')
                self.assertGreater(dialog.tree.topLevelItemCount(), 0)
                dialog.copy_report()
                self.assertIn('新车加载诊断', self.app.clipboard().text())
                out = Path(d) / 'report.json'
                with patch('tank_workshop.load_diagnostics.QFileDialog.getSaveFileName', return_value=(str(out), 'JSON (*.json)')):
                    dialog.save_json()
                self.assertEqual(json.loads(out.read_text(encoding='utf-8'))['schema'], 'tank_workshop.load_diagnostics.v1')
            finally:
                dialog.close(); parent.close(); self.app.processEvents()


if __name__ == '__main__':
    unittest.main()
