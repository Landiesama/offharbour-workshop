"""Self-contained original renderSet fixtures for native previews."""
import copy
from pathlib import Path
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET

import numpy as np

from tank_workshop.component_library import list_vehicle_parts
from tank_workshop.core import Scene
from tank_workshop.native_preview import PROXY_NOTE, build_native_preview

WORKSPACE = Path(__file__).resolve().parents[1]
PREFIX = 'scripts/item_defs/vehicles/ussr/'


def primitives(kind=b'BPVTxyznuvtb', invalid_index=False):
    # Construct native fixture bytes directly, without using the static exporter.
    vertex = kind.ljust(64, b'\0') + b'\0'*4 + b'set3/xyznuvtbpc'.ljust(64, b'\0')
    vertex += struct.pack('<I', 3)
    for p, uv in zip(((0, 0, 0), (1, 0, 0), (0, 1, 0)), ((0, 0), (1, 0), (0, 1))):
        vertex += struct.pack('<3f4B2f4B4B', *p, 127, 127, 254, 0, *uv,
                              254, 127, 127, 0, 127, 254, 127, 0)
    indices = b'list'.ljust(64, b'\0') + struct.pack('<II3H4I', 3, 1, 0, 1,
                                                                  99 if invalid_index else 2, 0, 1, 0, 3)
    payload = bytearray(b'\x65\x4e\xa1\x42')
    table = bytearray()
    for name, data in ((b'vertices', vertex), (b'indices', indices)):
        payload += data
        table += struct.pack('<I', len(data)) + b'\0'*16 + struct.pack('<I', len(name))
        table += name + b'\0'*((-len(name)) % 4)
    return bytes(payload + table + struct.pack('<I', len(table)))


class Sources:
    def __init__(self, root, gun_mode='static', box='model', invalid_index=False):
        self.root = root / 'client'
        self.files = {}
        models = {r: 'vehicles/russian/IS7/normal/lod0/' + r
                  for r in ('chassis', 'hull', 'turret')}
        models['gun'] = 'vehicles/russian/Obj261/normal/lod0/gun'
        self.models = models
        self.files[PREFIX + 'IS7.xml'] = (f'<root><chassis>'
            '<WrongChassis><hullPosition>99 99 99</hullPosition></WrongChassis>'
            f'<SelectedChassis><models><undamaged>{models["chassis"]}.model</undamaged></models>'
            '<hullPosition>1 2 3</hullPosition></SelectedChassis></chassis>'
            f'<hull><models><undamaged>{models["hull"]}.model</undamaged></models>'
            '<turretPositions><turret>4 5 6</turret></turretPositions></hull><turrets0>'
            '<WrongTurret><gunPosition>88 88 88</gunPosition></WrongTurret>'
            f'<SelectedTurret><models><undamaged>{models["turret"]}.model</undamaged></models>'
            '<gunPosition>7 8 9</gunPosition></SelectedTurret></turrets0></root>').encode()
        self.files[PREFIX + 'Obj261.xml'] = (f'<root><guns><ObjGun><models>'
            f'<undamaged>{models["gun"]}.model</undamaged></models></ObjGun></guns>'
            '<hull><turretPositions><turret>999 999 999</turret></turretPositions></hull></root>').encode()
        for role, base in models.items():
            is_gun = role == 'gun'
            bounds = '<min>-2 -3 -4</min><max>5 6 7</max>'
            model_box = '<visibilityBox>' + bounds + '</visibilityBox>' if box == 'model' and is_gun else ''
            visual_box = '<boundingBox>' + bounds + '</boundingBox>' if box == 'visual' and is_gun else ''
            self.files[base + '.model'] = (f'<root>{model_box}<nodefullVisual>{base}</nodefullVisual></root>').encode()
            worldspace = 'true' if is_gun and gun_mode == 'worldspace' else 'false'
            self.files[base + '.visual_processed'] = (f'<root>{visual_box}'
                '<node><identifier>local</identifier><transform><row0>1 0 0</row0>'
                '<row1>0 1 0</row1><row2>0 0 1</row2><row3>10 20 30</row3>'
                '</transform></node><renderSet>'
                f'<treatAsWorldSpaceObject>{worldspace}</treatAsWorldSpaceObject>'
                '<node>local</node><geometry><vertices>vertices</vertices><primitive>indices</primitive>'
                '<primitiveGroup>0<material><property>diffuseMap<Texture>textures/a.dds</Texture>'
                '</property></material></primitiveGroup></geometry></renderSet></root>').encode()
            kind = b'BPVTxyznuviiiwwtb' if is_gun and gun_mode == 'skinned' else b'BPVTxyznuvtb'
            self.files[base + '.primitives_processed'] = primitives(kind, invalid_index and is_gun)
            self.files[str(Path(base).parent).replace('\\', '/') + '/textures/a.dds'] = b'DDS fixture'

    def read(self, path):
        if path not in self.files:
            raise FileNotFoundError(path)
        return self.files[path], 'fixture'

    def xml(self, path, merged=False):
        return ET.fromstring(self.read(path)[0])

    def parts(self):
        return list_vehicle_parts(self, 'ussr', 'IS7') + list_vehicle_parts(self, 'ussr', 'Obj261')


class NativePreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='preview_test_', dir=WORKSPACE)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def build(self, sources, scene=None):
        return build_native_preview(scene if scene is not None else Scene(), sources,
                                    sources.parts(), self.root / 'cache')

    def test_static_meshes_and_authoritative_mount_chain(self):
        sources = Sources(self.root)
        before = copy.deepcopy(sources.files)
        scene = Scene()
        scene.settings['native_parts'] = ['owned by app']
        result = self.build(sources, scene)
        self.assertEqual(set(result), {'nodes', 'preview_notes', 'mounts'})
        self.assertEqual(result['preview_notes'], [])
        self.assertEqual(result['mounts'], {'chassis': [0, 0, 0], 'hull': [1, 2, 3],
                                         'turret': [5, 7, 9], 'gun': [12, 15, 18]})
        self.assertEqual(len(scene.nodes), 4)
        for node, part in zip(result['nodes'], sources.parts()):
            self.assertIs(scene.nodes[node.uuid], node)
            self.assertEqual(node.position, result['mounts'][node.role])
            self.assertIsNone(node.parent)
            self.assertEqual(node.settings['native_part_ref'], part)
            self.assertTrue(node.settings['preserve_native_normals'])
            self.assertNotIn('native_preview_proxy', node.settings)
            np.testing.assert_allclose(scene.meshes[node.mesh_id].positions,
                                       [[10, 20, 30], [11, 20, 30], [10, 21, 30]])
            self.assertTrue(Path(node.settings['material_maps']['am']).is_file())
        self.assertEqual(sources.files, before)
        self.assertEqual(scene.settings, {'native_parts': ['owned by app']})

    def test_worldspace_proxy_uses_actual_model_bounds(self):
        sources = Sources(self.root, gun_mode='worldspace')
        scene = Scene()
        result = self.build(sources, scene)
        gun = result['nodes'][-1]
        self.assertTrue(gun.settings['native_preview_proxy'])
        self.assertEqual(gun.settings['native_preview_bounds_source'], 'model/visibilityBox')
        self.assertIn(PROXY_NOTE, gun.name)
        self.assertIn(PROXY_NOTE, result['preview_notes'][0])
        self.assertEqual(gun.position, [12, 15, 18])
        mesh = scene.meshes[gun.mesh_id]
        np.testing.assert_allclose(mesh.positions.min(0), [-2, -3, -4])
        np.testing.assert_allclose(mesh.positions.max(0), [5, 6, 7])
        self.assertEqual(len(scene.meshes), 4)

    def test_skinned_uses_visual_box_or_meshless_reference(self):
        for box in ('visual', 'none'):
            with self.subTest(box=box):
                sources = Sources(self.root, gun_mode='skinned', box=box)
                scene = Scene()
                result = self.build(sources, scene)
                gun = result['nodes'][-1]
                self.assertTrue(gun.settings['native_preview_proxy'])
                self.assertEqual(gun.position, [12, 15, 18])
                if box == 'visual':
                    self.assertEqual(gun.settings['native_preview_bounds_source'], 'visual/boundingBox')
                    self.assertIsNotNone(gun.mesh_id)
                else:
                    self.assertIsNone(gun.mesh_id)
                    self.assertEqual(gun.settings['native_preview_type'], 'model_ref')
                    self.assertIn('无几何预览', result['preview_notes'][0])

    def test_missing_resources_raise_and_leave_scene_unchanged(self):
        for suffix in ('.model', '.visual_processed', '.primitives_processed'):
            with self.subTest(suffix=suffix):
                sources = Sources(self.root, gun_mode='worldspace')
                del sources.files[sources.models['gun'] + suffix]
                scene = Scene()
                existing = scene.add_empty('existing')
                with self.assertRaises(FileNotFoundError):
                    self.build(sources, scene)
                self.assertEqual(list(scene.nodes), [existing.uuid])
                self.assertEqual(scene.meshes, {})
        sources = Sources(self.root, gun_mode='worldspace')
        del sources.files[str(Path(sources.models['gun']).parent).replace('\\', '/') + '/textures/a.dds']
        with self.assertRaises(FileNotFoundError):
            self.build(sources)

    def test_invalid_indices_and_malformed_bounds_propagate(self):
        with self.assertRaisesRegex(ValueError, '索引超过顶点范围'):
            self.build(Sources(self.root, invalid_index=True))
        sources = Sources(self.root, gun_mode='worldspace')
        path = sources.models['gun'] + '.model'
        sources.files[path] = sources.files[path].replace(b'-2 -3 -4', b'9 9 9')
        with self.assertRaisesRegex(ValueError, '最小值超过最大值'):
            self.build(sources)

    def test_selected_labels_are_exact_and_cache_is_workspace_only(self):
        sources = Sources(self.root)
        parts = sources.parts()
        parts[0]['label'] = 'missing'
        with self.assertRaisesRegex(ValueError, '选中部件定义'):
            build_native_preview(Scene(), sources, parts, self.root / 'cache')
        with self.assertRaisesRegex(ValueError, '工作区'):
            build_native_preview(Scene(), sources, sources.parts(), WORKSPACE.parent / 'outside-cache')


if __name__ == '__main__':
    unittest.main()
