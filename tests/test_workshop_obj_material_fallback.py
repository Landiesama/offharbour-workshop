import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import numpy as np

from tank_workshop.core import Scene


class ObjMaterialFallbackTests(unittest.TestCase):
    def write_obj(self, root, libraries='missing-original.mtl'):
        path = root / 'model.obj'
        declarations = ''.join(f'mtllib {name}\n' for name in libraries.splitlines()) if libraries else ''
        path.write_text(declarations + 'o aircraft\nv 0 0 0\nv 1 0 0\nv 0 1 0\n'
                        'usemtl skin\ng wing_left\nf 1 2 3\ng wing_right\nf 1 3 2\n', encoding='utf-8')
        return path

    def write_mtl(self, root, name, color='1 0 0'):
        texture = root / 'skin.png'
        texture.write_bytes(b'texture fixture')
        path = root / name
        path.write_text(f'newmtl skin\nKd {color}\nmap_Kd skin.png\n', encoding='utf-8')
        return path

    def import_scene(self, path):
        scene = Scene()
        nodes = scene.import_obj(path, use_groups=True)
        return scene, nodes

    def test_missing_unicode_reference_prefers_same_stem_and_packs_diffuse(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            obj = self.write_obj(root, '␗\u200b米\u200b格\u200b-15bis.mtl')
            self.write_mtl(root, 'model.mtl')
            self.write_mtl(root, 'other.mtl', '0 1 0')
            before = {p: p.read_bytes() for p in root.iterdir()}
            scene, nodes = self.import_scene(obj)
            self.assertEqual([scene.meshes[n.mesh_id].name for n in nodes], ['wing_left', 'wing_right'])
            self.assertEqual(len(scene.materials), 1)
            material = next(iter(scene.materials.values()))
            self.assertEqual(material.diffuse, (1., 0., 0.))
            self.assertEqual(Path(material.diffuse_map), root / 'skin.png')
            self.assertTrue(all(scene.meshes[n.mesh_id].material == material.name for n in nodes))
            project = root / 'saved.wotproj'
            scene.save(project)
            with zipfile.ZipFile(project) as archive:
                data = json.loads(archive.read('project.json'))
                packed = data['materials'][0]['diffuse_map']
                self.assertTrue(packed.startswith('textures/'))
                self.assertEqual(archive.read(packed), b'texture fixture')
            loaded = Scene.load(project)
            for item in loaded.materials.values():
                self.assertTrue(Path(item.diffuse_map).is_file())
            self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_unique_sibling_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            obj = self.write_obj(root)
            self.write_mtl(root, 'renamed.MTL')
            scene, _ = self.import_scene(obj)
            self.assertEqual(len(scene.materials), 1)

    def test_valid_reference_wins_over_same_stem(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            obj = self.write_obj(root, 'declared.mtl')
            self.write_mtl(root, 'declared.mtl', '0 1 0')
            self.write_mtl(root, 'model.mtl')
            scene, _ = self.import_scene(obj)
            self.assertEqual(len(scene.materials), 1)
            self.assertEqual(next(iter(scene.materials.values())).diffuse, (0., 1., 0.))

    def test_valid_material_binding_wins_with_mixed_missing_declarations(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            obj = self.write_obj(root, 'declared.mtl\nmissing.mtl')
            self.write_mtl(root, 'declared.mtl', '0 1 0')
            self.write_mtl(root, 'model.mtl')
            scene, nodes = self.import_scene(obj)
            for node in nodes:
                material = scene.materials[scene.meshes[node.mesh_id].material]
                self.assertEqual(material.diffuse, (0., 1., 0.))

    def test_ambiguous_siblings_do_not_bind(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            obj = self.write_obj(root)
            self.write_mtl(root, 'first.mtl')
            self.write_mtl(root, 'second.mtl')
            scene, nodes = self.import_scene(obj)
            self.assertFalse(scene.materials)
            self.assertTrue(all(not scene.meshes[n.mesh_id].material for n in nodes))

    def test_no_declared_library_does_not_trigger_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            obj = self.write_obj(root, '')
            self.write_mtl(root, 'model.mtl')
            scene, _ = self.import_scene(obj)
            self.assertFalse(scene.materials)

    def test_missing_texture_is_not_registered_as_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            obj = self.write_obj(root)
            (root / 'model.mtl').write_text('newmtl skin\nmap_Kd absent.png\n', encoding='utf-8')
            scene, _ = self.import_scene(obj)
            self.assertEqual(next(iter(scene.materials.values())).diffuse_map, '')

    def test_real_j5_optional_fixture(self):
        root = Path(__file__).resolve().parents[1] / '模型参考' / 'J-5'
        obj = root / 'J-5.obj'
        if not obj.is_file():
            self.skipTest('Optional J-5 reference model is not installed')
        sources = [p for p in root.rglob('*') if p.is_file()]
        before = {p: hashlib.sha256(p.read_bytes()).digest() for p in sources}
        scene, nodes = self.import_scene(obj)
        self.assertEqual(len(scene.materials), 7)
        self.assertTrue(nodes)
        self.assertTrue(all(mesh.material for mesh in scene.meshes.values()))
        textured = [material for material in scene.materials.values() if material.diffuse_map]
        self.assertEqual(len(textured), 6)
        self.assertTrue(all(Path(material.diffuse_map).is_file() for material in textured))
        self.assertGreater(sum(len(mesh.indices) for mesh in scene.meshes.values()), 1000)
        points = np.concatenate([mesh.positions for mesh in scene.meshes.values()])
        self.assertTrue(np.isfinite(points).all())
        self.assertTrue((points.max(axis=0) > points.min(axis=0)).all())
        # Additional OBJ maps remain raw metadata; this change adds no shader bindings.
        self.assertTrue(any('map_normal' in material.properties for material in textured))
        self.assertTrue(all('material_maps' not in node.settings for node in nodes))
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / 'j5.wotproj'
            scene.save(project)
            with zipfile.ZipFile(project) as archive:
                data = json.loads(archive.read('project.json'))
                packed = [material['diffuse_map'] for material in data['materials'] if material['diffuse_map']]
                self.assertEqual(len(packed), 6)
                self.assertTrue(all(name in archive.namelist() for name in packed))
        self.assertEqual(before, {p: hashlib.sha256(p.read_bytes()).digest() for p in sources})


if __name__ == '__main__':
    unittest.main()
