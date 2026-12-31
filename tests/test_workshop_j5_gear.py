"""Regression oracle for actual generated J5 gear overlay and source animation."""
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest import mock
import zipfile
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop.core import Scene
from tank_workshop.landing_gear import preview_matrices, assembly_progress, sequence_duration
from tank_workshop.j5_gear_build import BASE, _matrix_rows

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'artifacts/J5_gear_11/gear_resources'
SOURCE = ROOT / '模组工程/固定翼/J-5-前后起落架同步联动.wotproj'
GROUND = ROOT / '模组工程/固定翼/J-5-中系十级TD走地鸡.wotproj'
PACKAGE = Path('H:/WOT_DEV/mods/2.3.1.2/000_zzz_Workshop_J5_Z10ME_combined.wotmod')


class FakeMatrix:
    def __init__(self):
        self.rows = np.zeros((4,4))
    def setIdentity(self):
        self.rows = np.eye(4)
    def setElement(self, row, col, value):
        self.rows[row,col] = value


def runtime_module():
    spec = importlib.util.spec_from_file_location('gear_test_runtime', ROOT/'tank_workshop/j5_gear_runtime.py')
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {'BigWorld': types.SimpleNamespace(time=lambda: 10.), 'Math': types.SimpleNamespace(Matrix=FakeMatrix)}):
        spec.loader.exec_module(module)
    return module


class GearClockTests(unittest.TestCase):
    def setUp(self):
        self.runtime = runtime_module()
    def test_threshold_strict_and_latched_until_state_reset(self):
        r = self.runtime
        self.assertEqual(r.advance(1.,False,50.,1.,6.),(1.,False))
        self.assertEqual(r.advance(1.,False,None,1.,6.),(1.,False))
        f,l = r.advance(1.,False,50.001,1.,6.)
        self.assertTrue(l)
        self.assertAlmostEqual(f,5./6.)
        f,l = r.advance(f,l,0.,6.,6.)
        self.assertEqual((f,l),(0.,True))
        self.assertEqual(r.advance(f,l,0.,1.,6.),(0.,True))
    def test_rows_and_translation_match_bigworld_api(self):
        source = np.eye(4)
        source[:3,3] = [2.,3.,4.]
        result = self.runtime.matrix(_matrix_rows(source))
        np.testing.assert_array_equal(result.rows,source.T)


@unittest.skipUnless((OUTPUT/'gear_profile.json').is_file(),'Generated gear fixture missing')
class GearNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = json.loads((OUTPUT/'gear_profile.json').read_text())
        cls.report = json.loads((OUTPUT/'gear_build_report.json').read_text(encoding='utf-8'))
        cls.source = Scene.load(SOURCE)
        cls.ground = Scene.load(GROUND)
        cls.runtime = runtime_module()
    def test_resources_only_native_visuals_and_python27_module(self):
        paths = [p.relative_to(OUTPUT/'res').as_posix() for p in (OUTPUT/'res').rglob('*') if p.is_file()]
        self.assertEqual(set(paths),{BASE+'Hull.visual_processed',BASE+'Chassis.visual_processed','scripts/client/gui/mods/mod_zzzzzzz_j5_gear.pyc'})
        self.assertEqual((OUTPUT/'res/scripts/client/gui/mods/mod_zzzzzzz_j5_gear.pyc').read_bytes()[:4],b'\x03\xf3\r\n')
    def test_all_groups_covered_once_and_glass_unchanged(self):
        hull = ET.parse(OUTPUT/'res'/BASE/'Hull.visual_processed').getroot()
        ids = [int(g.text) for g in hull.findall('renderSet/geometry/primitiveGroup')]
        self.assertEqual(sorted(ids),list(range(57)))
        static = {int(g.text) for g in hull.find('renderSet/geometry').findall('primitiveGroup')}
        animated = {g['group'] for g in self.report['hull_animated_groups']}
        self.assertFalse(static & animated)
        self.assertEqual(len(animated),17)
        with zipfile.ZipFile(PACKAGE) as archive:
            original = ET.fromstring(archive.read('res/'+BASE+'Hull.visual_processed'))
        for i in (10,12):
            before = next(g for g in original.findall('renderSet/geometry/primitiveGroup') if int(g.text)==i)
            after = next(g for g in hull.findall('renderSet/geometry/primitiveGroup') if int(g.text)==i)
            def values(element):
                return (element.tag, (element.text or '').strip(), tuple(sorted(element.attrib.items())), tuple(values(child) for child in element))
            self.assertEqual(values(before),values(after))
    def test_four_tires_move_with_source_and_native_nodes_retained(self):
        chassis = ET.parse(OUTPUT/'res'/BASE/'Chassis.visual_processed').getroot()
        tracks = {track['node']: track['samples'] for track in self.profile['tracks']}
        wheels = self.ground.settings['j5_ground']['wheels']
        offset = np.array([0.,max(w['radius']-w['hub'][1] for w in wheels),0.])
        for wheel in wheels:
            name = 'HP_j5gear_' + wheel['label']
            holder = next(n for n in chassis.iter('node') if n.findtext('identifier')==name)
            self.assertEqual(holder.findtext('node/identifier'),'Contact_'+wheel['label'])
            self.assertEqual(holder.findtext('node/node/identifier'),wheel['label'])
            source_uid = wheel['source_node']
            deployed = preview_matrices(self.source,1.)[source_uid]
            for fraction in (0.,.17,.5,.79,1.):
                values = self.runtime.sample(tracks[name],fraction)
                delta = np.eye(4); delta[:,:3] = np.array(values).reshape(4,3); delta = delta.T
                world = preview_matrices(self.source,fraction)[source_uid] @ np.linalg.inv(deployed)
                hub = np.array(wheel['hub'])
                actual = delta @ np.r_[hub+offset,1.]
                expected = world @ np.r_[hub,1.]; expected[:3] += offset
                np.testing.assert_allclose(actual,expected,atol=4e-5)
            self.assertGreater(np.max(np.abs(np.array(tracks[name][0])-tracks[name][-1])),.1)
    def test_source_timing_reverse_and_deployed_identity(self):
        registry = self.source.settings['fixed_wing']['landing_gear']
        duration = sequence_duration(registry)
        self.assertAlmostEqual(duration,6.268275691409072)
        self.assertEqual(self.profile['duration'],duration)
        # On reverse the main reaches closed before the door finishes closing.
        self.assertEqual(assembly_progress(registry,{'timing_role':'main'},.3),0.)
        self.assertGreater(assembly_progress(registry,{'timing_role':'door'},.3),0.)
        for track in self.profile['tracks']:
            np.testing.assert_array_equal(track['samples'][-1],_matrix_rows(np.eye(4)))
        f,l = 1.,False
        for i in range(601):
            f,l = self.runtime.advance(f,l,55.,duration/600.,duration)
        self.assertEqual((f,l),(0.,True))


if __name__ == '__main__':
    unittest.main()
