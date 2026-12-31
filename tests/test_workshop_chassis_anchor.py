"""Packed FLOAT12 chassis attachment retargeting and preparation atomicity."""
from pathlib import Path
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

import numpy as np

from tank_workshop.chassis_anchor import align_chassis_anchor
from tank_workshop.native import packed_module
from tank_workshop.scaled_chassis import LosslessXML


IDENTITY = '1 0 0 0 1 0 0 0 1'


def packed_visual(*, has_v=True, palette_v=False, matrix=None, root_matrix=None):
    root_matrix = root_matrix or IDENTITY + ' 0 .5 0'
    matrix = matrix or IDENTITY + ' 0 .427233 0'
    text = f'''<root><node><identifier>Root</identifier><transform>{root_matrix}</transform>
    <node><identifier>{'V' if has_v else 'Mount'}</identifier><transform>{matrix}</transform>
    <node><identifier>V_BlendBone</identifier><transform>{IDENTITY} .1 -.2 .3</transform>
      <node><identifier>SkinDescendant</identifier><transform>{IDENTITY} .4 .5 .6</transform></node></node>
    <node><identifier>Track_VD</identifier><transform>{IDENTITY} -.3 -.4 -.5</transform></node>
    <node><identifier>WD</identifier><transform>{IDENTITY} .6 -.7 .8</transform></node></node>
    <node><identifier>Wwheel</identifier><transform>{IDENTITY} 2 -.3 4</transform></node>
    <node><identifier>^Tank</identifier><transform>{IDENTITY} 0 0 0</transform></node></node>
    <renderSet><treatAsWorldSpaceObject>1</treatAsWorldSpaceObject>
      <node>{'V' if palette_v else 'V_BlendBone'}</node><node>Track_VD</node></renderSet>
    <extent>32</extent><enabled>1</enabled><opaque>^Tank</opaque></root>'''
    root = ET.fromstring(text)
    types = {id(element): (3 if element.tag == 'transform' else
                         2 if element.tag == 'extent' else
                         4 if element.tag in ('enabled', 'treatAsWorldSpaceObject') else
                         5 if (element.text or '').startswith('^') else 1)
             for element in root.iter()}
    return packed_module().pack_full(root, types)


def worlds(raw):
    """Independent raw FLOAT12 hierarchy evaluation, not the production walker."""
    doc = LosslessXML(raw)
    result = {}

    def walk(node, parent):
        payload = doc.values[id(node.find('transform'))].payload
        values = np.array(struct.unpack('<12f', payload))
        local = np.eye(4)
        local[:3, :3] = values[:9].reshape(3, 3).T
        local[:3, 3] = values[9:]
        world = parent @ local
        result[node.findtext('identifier')] = world
        for child in node.findall('node'):
            walk(child, world)

    for node in doc.root.findall('node'):
        walk(node, np.eye(4))
    return result


class ChassisAnchorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'res'
        self.root.mkdir()

    def add(self, relative='normal/lod0/Chassis.visual_processed', raw=None):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(packed_visual() if raw is None else raw)
        return path

    def zero_write_failure(self, target, **kwargs):
        before = {path: path.read_bytes() for path in self.root.rglob('*') if path.is_file()}
        with patch.object(Path, 'write_bytes', side_effect=AssertionError('write during preparation failure')):
            with self.assertRaises(ValueError):
                align_chassis_anchor(self.root, target, **kwargs)
        self.assertEqual(before, {path: path.read_bytes() for path in self.root.rglob('*') if path.is_file()})

    def test_target_delta_and_all_non_v_worlds_unchanged(self):
        path = self.add()
        before_raw = path.read_bytes()
        before = worlds(before_raw)
        report = align_chassis_anchor(self.root, [0, .97, 0])
        after = worlds(path.read_bytes())
        np.testing.assert_allclose(after['V'][:3, 3], [0, .97, 0], atol=3e-8, rtol=0)
        for name in before:
            if name != 'V':
                np.testing.assert_allclose(after[name], before[name], atol=1e-7, rtol=0)
        visual = report['visuals'][0]
        self.assertEqual(visual['child_compensation_count'], 3)
        self.assertEqual(set(visual['compensated_children']), {'V_BlendBone', 'Track_VD', 'WD'})
        np.testing.assert_array_equal(visual['delta'], (after['V'][:3, 3] - before['V'][:3, 3]))
        self.assertAlmostEqual(visual['requested_delta'][1], .97 - (.5 + struct.unpack('<f', struct.pack('<f', .427233))[0]), places=15)
        self.assertLess(visual['non_v_world_max_drift'], 1e-5)
        self.assertEqual(len(visual['typed_payload_diff_paths']), 4)
        self.assertTrue(report['preparation_atomic'])
        self.assertNotEqual(report['inputs'][0]['sha256'], report['after_list'][0]['sha256'])
        self.assertEqual(report['after_list'][0]['sha256'], visual['after_sha256'])

    def test_rotated_scaled_parent_and_anchor_preserve_world_linear(self):
        parent = '0 2 0 -3 0 0 0 0 4 .2 .5 -.4'
        anchor = '0 -1 0 1 0 0 0 0 1 .1 .427233 .3'
        path = self.add(raw=packed_visual(root_matrix=parent, matrix=anchor))
        before = worlds(path.read_bytes())
        target = [.7, .97, -.9]
        align_chassis_anchor(self.root, target)
        after = worlds(path.read_bytes())
        np.testing.assert_array_equal(before['V'][:3, :3], after['V'][:3, :3])
        np.testing.assert_allclose(after['V'][:3, 3], target, atol=1e-6, rtol=0)
        for name in before:
            if name != 'V':
                np.testing.assert_allclose(after[name], before[name], atol=1e-6, rtol=0)

    def test_all_lods_normal_crash_skin_and_other_resources(self):
        visuals = [self.add(relative) for relative in (
            'normal/lod0/Chassis.visual_processed', 'normal/lod4/Chassis.visual_processed',
            'crash/lod2/Chassis.visual_processed', '_skins/skin/normal/lod1/Chassis.visual_processed')]
        untouched = {}
        for ref in ('texture.dds', 'physical.track', 'normal/lod0/Chassis.primitives_processed',
                    'track/segment.visual_processed', 'another.model'):
            path = self.root / ref
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'opaque-original-' + ref.encode())
            untouched[path] = path.read_bytes()
        report = align_chassis_anchor(self.root, [0, .970778917, 0])
        self.assertEqual(report['visual_count'], 4)
        for path in visuals:
            np.testing.assert_allclose(worlds(path.read_bytes())['V'][:3, 3], [0, .970778917, 0], atol=1e-7)
        self.assertTrue(all(path.read_bytes() == raw for path, raw in untouched.items()))
        self.assertEqual(len(report['inputs']), 9)
        self.assertEqual(sum(not entry['unchanged'] for entry in report['after_list']), 4)

    def test_metadata_blob_int_bool_and_untouched_payloads_exact(self):
        path = self.add()
        old = LosslessXML(path.read_bytes())
        align_chassis_anchor(self.root, [0, .97, 0])
        new = LosslessXML(path.read_bytes())
        self.assertEqual(old.prefix, new.prefix)
        changes = 0
        for a, b in zip(old.root.iter(), new.root.iter()):
            av, bv = old.values[id(a)], new.values[id(b)]
            self.assertEqual((a.tag, av.kind, av.name_index, av.section),
                             (b.tag, bv.kind, bv.name_index, bv.section))
            if av.payload != bv.payload:
                self.assertEqual(a.tag, 'transform')
                self.assertEqual(len(bv.payload), 48)
                self.assertEqual(av.payload[:36], bv.payload[:36])
                changes += 1
        self.assertEqual(changes, 4)
        self.assertEqual(worlds(path.read_bytes())['^Tank'].shape, (4, 4))

    def test_no_v_in_later_file_prevents_all_writes(self):
        self.add('a/Chassis.visual_processed')
        self.add('z/Chassis.visual_processed', packed_visual(has_v=False))
        self.zero_write_failure([0, .97, 0])

    def test_bad_payload_in_later_file_prevents_all_writes(self):
        self.add('a/Chassis.visual_processed')
        self.add('z/Chassis.visual_processed', packed_visual(matrix='1 0 0'))
        self.zero_write_failure([0, .97, 0])

    def test_string_matrix_rejected_even_with_twelve_numbers(self):
        path = self.add()
        doc = LosslessXML(path.read_bytes())
        value = doc.values[id(doc.root.find('node/transform'))]
        value.kind = 1
        value.payload = value.text.encode()
        path.write_bytes(doc.serialize())
        self.zero_write_failure([0, .97, 0])

    def test_palette_v_reference_prevents_all_writes(self):
        self.add('a/Chassis.visual_processed')
        self.add('z/Chassis.visual_processed', packed_visual(palette_v=True))
        self.zero_write_failure([0, .97, 0])

    def test_finite_explicit_target_required(self):
        self.add()
        for target in (None, [0, 1], [0, 1, 2, 3], [0, float('nan'), 0],
                       [0, float('inf'), 0], [0, True, 0], '0 .97 0', [[0], [1], [0]], [0, 1e40, 0]):
            with self.subTest(target=target):
                self.zero_write_failure(target)
        with self.assertRaises(TypeError):
            align_chassis_anchor(self.root)

    def test_explicit_selection_and_outside_paths(self):
        selected = self.add('a/Chassis.visual_processed')
        ignored = self.add('z/Chassis.visual_processed', packed_visual(has_v=False))
        ignored_raw = ignored.read_bytes()
        report = align_chassis_anchor(self.root, [0, .97, 0], visual_paths=[selected.relative_to(self.root)])
        self.assertEqual(report['visual_count'], 1)
        self.assertEqual(ignored.read_bytes(), ignored_raw)
        outside = Path(self.tmp.name) / 'Chassis.visual_processed'
        outside.write_bytes(packed_visual())
        self.zero_write_failure([0, .97, 0], visual_paths=[selected, outside])
        self.assertEqual(outside.read_bytes(), packed_visual())

    def test_plain_xml_and_empty_selection_rejected(self):
        self.zero_write_failure([0, .97, 0])
        self.add(raw=b'<root><node><identifier>V</identifier></node></root>')
        self.zero_write_failure([0, .97, 0])
        self.zero_write_failure([0, .97, 0], visual_paths=[])

    def test_singular_parent_rejected_before_writes(self):
        self.add(raw=packed_visual(root_matrix='0 0 0 0 1 0 0 0 1 0 .5 0'))
        self.zero_write_failure([0, .97, 0])


if __name__ == '__main__':
    unittest.main()
