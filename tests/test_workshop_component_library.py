"""Self-contained archive/XML/static geometry and optional offscreen Qt fixtures."""
import copy
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from tank_workshop.core import Scene
from tank_workshop.exporter import build_static_primitives
from tank_workshop.native import read_sections
from tank_workshop.vehicles import ClientSources
from tank_workshop import package_cache
from tank_workshop.component_library import (
    ComponentLibraryDialog, QDialog, extract_static_part, import_part, list_vehicle_parts,
)

PREFIX = 'scripts/item_defs/vehicles/uk/'
MODEL = 'vehicles/british/Host/normal/lod0/Part.model'
BASE = MODEL[:-len('.model')]
TEXTURE = 'vehicles/british/Host/normal/lod0/textures/color.dds'


def static_resources(*, relative=False, nodeless=False, skinned=False, worldspace=False):
    ref = 'Part' if relative else BASE
    tag = 'nodelessVisual' if nodeless else 'nodefullVisual'
    model = f'<root><{tag}>{ref}</{tag}></root>'.encode()
    texture = 'textures/color.dds' if relative else TEXTURE
    visual = ('<root><node><identifier>local</identifier><transform>'
              '<row0>1 0 0</row0><row1>0 1 0</row1><row2>0 0 1</row2>'
              '<row3>2 3 4</row3></transform></node><renderSet>'
              f'<treatAsWorldSpaceObject>{str(worldspace).lower()}</treatAsWorldSpaceObject>'
              '<node>local</node><geometry><vertices>vertices</vertices><primitive>indices</primitive>'
              '<primitiveGroup>0<material><property>diffuseMap'
              f'<Texture>{texture}</Texture></property></material></primitiveGroup>'
              '</geometry></renderSet></root>').encode()
    binary = build_static_primitives([[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]],
                                     [[0, 0], [1, 0], [0, 1]], [[0, 0, 1]] * 3)
    if skinned:
        original = read_sections(binary)['vertices'][:64]
        binary = binary.replace(original, b'BPVTxyznuviiiwwtb'.ljust(64, b'\0'), 1)
    return {MODEL: model, BASE + '.visual_processed': visual,
            BASE + '.primitives_processed': binary, TEXTURE: b'fixture texture bytes'}


def fixture(root, resources=None):
    client = root / 'client'
    packages = client / 'res' / 'packages'
    packages.mkdir(parents=True)
    listing = ('<root><Host><id>1</id><userString>#vehicles:secret/localization</userString>'
               '<level>1</level><tags>mediumTank</tags></Host>'
               '<Other><id>2</id><userString>#vehicles:other</userString></Other></root>')
    vehicle = (f'<root><chassis><Chassis_A><models><undamaged>{MODEL}</undamaged>'
               '<destroyed>vehicles/wreck.model</destroyed></models>'
               f'<models><undamaged>{BASE}2.model</undamaged><exploded>vehicles/exploded.model</exploded>'
               '</models></Chassis_A></chassis>'
               f'<hull><models><undamaged>{MODEL}</undamaged></models><turretPositions>999 999 999</turretPositions></hull>'
               f'<turrets0><Turret_A><models><undamaged>{MODEL}</undamaged></models>'
               f'<guns><Local><models><undamaged>{MODEL}</undamaged></models></Local>'
               '<Shared>shared</Shared><Missing>shared</Missing><NoModel>shared</NoModel></guns></Turret_A>'
               '<Turret_B><guns><Shared>shared</Shared></guns></Turret_B></turrets0>'
               f'<guns><RootGun><models><undamaged>{MODEL}</undamaged></models></RootGun></guns></root>')
    guns = (f'<root><shared><Shared><models><undamaged>{MODEL}</undamaged>'
            '<destroyed>vehicles/Gun_wreck.model</destroyed></models></Shared>'
            '<NoModel><models><destroyed>vehicles/only_wreck.model</destroyed></models></NoModel></shared></root>')
    with zipfile.ZipFile(packages / 'scripts.pkg', 'w') as archive:
        archive.writestr(PREFIX + 'list.xml', listing)
        archive.writestr(PREFIX + 'Host.xml', vehicle)
        archive.writestr(PREFIX + 'Other.xml', f'<root><hull><models><undamaged>{MODEL}</undamaged></models></hull></root>')
        archive.writestr(PREFIX + 'components/guns.xml', guns)
        archive.writestr('scripts/item_defs/vehicles/germany/list.xml', '<root><German><id>3</id></German></root>')
        archive.writestr('scripts/item_defs/vehicles/germany/German.xml',
                         f'<root><hull><models><undamaged>{MODEL}</undamaged></models></hull></root>')
    with zipfile.ZipFile(packages / 'vehicles_fixture.pkg', 'w') as archive:
        for name, raw in (resources if resources is not None else static_resources()).items():
            archive.writestr(name, raw)
    return ClientSources(client)


def part(**overrides):
    return dict({'nation': 'uk', 'vehicle': 'Host', 'role': 'hull',
                 'label': 'Hull', 'model': MODEL, 'origin': PREFIX + 'Host.xml'}, **overrides)


class ComponentLibraryTests(unittest.TestCase):
    def test_lists_each_undamaged_models_and_shared_guns_without_wrecks(self):
        with tempfile.TemporaryDirectory() as directory:
            sources = fixture(Path(directory))
            parts = list_vehicle_parts(sources, 'uk', 'Host')
            self.assertEqual([p['role'] for p in parts],
                             ['chassis', 'chassis', 'hull', 'turret', 'gun', 'gun', 'gun'])
            self.assertEqual([p['label'] for p in parts if p['role'] == 'gun'], ['Local', 'Shared', 'RootGun'])
            shared = next(p for p in parts if p['label'] == 'Shared')
            self.assertTrue(shared['origin'].endswith('components/guns.xml'))
            for p in parts:
                self.assertEqual((p['nation'], p['vehicle']), ('uk', 'Host'))
                self.assertNotIn('wreck', p['model'])
                self.assertNotIn('exploded', p['model'])
                self.assertNotIn('#', p['label'])

    def test_missing_shared_registry_keeps_local_models(self):
        with tempfile.TemporaryDirectory() as directory:
            sources = fixture(Path(directory))
            original = sources.xml
            def xml(path, merged=False):
                if path.endswith('components/guns.xml'):
                    raise FileNotFoundError(path)
                return original(path, merged)
            with patch.object(sources, 'xml', side_effect=xml):
                parts = list_vehicle_parts(sources, 'uk', 'Host')
            self.assertEqual([p['label'] for p in parts if p['role'] == 'gun'], ['Local', 'RootGun'])

    def test_resource_and_vehicle_paths_reject_escapes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = fixture(root)
            for bad in ('../escape.model', '/absolute.model', 'C:/outside.model',
                        '\\\\host\\share.model', 'a/../bad.model', 'a/NUL.model', 'a/./b.model'):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    extract_static_part(sources, bad, root / 'cache')
            with self.assertRaises(ValueError):
                list_vehicle_parts(sources, 'uk', '../Host')
            with self.assertRaises(ValueError):
                list_vehicle_parts(sources, '../nation', 'Host')
            with self.assertRaisesRegex(ValueError, '客户端目录之外'):
                extract_static_part(sources, MODEL, sources.root / 'cache')
            self.assertFalse((root / 'cache').exists())

    def test_extract_reuses_the_unpacked_cache_until_the_package_set_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = fixture(root)
            before = {p.name: p.read_bytes() for p in sources.packages.glob('*.pkg')}
            first = extract_static_part(sources, MODEL, root / 'cache')
            stamp = first.stat().st_mtime_ns
            second = extract_static_part(sources, MODEL, root / 'cache')
            # Same package set: the unpack is reused and no file is rewritten.
            self.assertEqual(first, second)
            self.assertEqual(first.stat().st_mtime_ns, stamp)
            self.assertEqual(first.relative_to(first.parents[len(Path(MODEL).parts) - 1]).as_posix(), MODEL)
            self.assertTrue(first.with_suffix('.visual_processed').is_file())
            self.assertTrue(first.with_suffix('.primitives_processed').is_file())
            self.assertEqual((first.parent / 'textures/color.dds').read_bytes(), b'fixture texture bytes')
            marker = package_cache.extraction_marker(root / 'cache', MODEL) / '.cache.json'
            fingerprint = json.loads(marker.read_text(encoding='utf-8'))['fingerprint']
            # Installing a package invalidates the marker, so the next launch rebuilds.
            with zipfile.ZipFile(sources.scripts, 'a') as archive:
                archive.writestr('scripts/item_defs/vehicles/uk/components/extra.xml', '<root/>')
            extract_static_part(sources, MODEL, root / 'cache')
            self.assertNotEqual(json.loads(marker.read_text(encoding='utf-8'))['fingerprint'], fingerprint)
            self.assertEqual({p.name: p.read_bytes() for p in sources.packages.glob('*.pkg')} != before, True)

    def test_nodeless_relative_refs_and_texture_resolve_and_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            resources = static_resources(relative=True, nodeless=True)
            resources[MODEL] = resources[MODEL].replace(b'<root>', b'<root><nodefullVisual>  </nodefullVisual>')
            sources = fixture(root, resources)
            scene = Scene()
            marker = scene.add_empty('existing')
            original_settings = copy.deepcopy(scene.settings)
            nodes = import_part(scene, sources, part(), root / 'cache')
            self.assertEqual(len(nodes), 1)
            node = nodes[0]
            self.assertIs(scene.nodes[marker.uuid], marker)
            self.assertEqual(scene.settings, original_settings)
            self.assertEqual(node.role, 'hull')
            self.assertEqual(node.name, 'uk / Host / Hull [1]')
            self.assertEqual(node.settings['source_nation'], 'uk')
            self.assertEqual(node.settings['source_vehicle'], 'Host')
            self.assertEqual(node.settings['source_resource_model'], MODEL)
            self.assertEqual(node.settings['source_part'], part())
            self.assertTrue(node.settings['preserve_native_normals'])
            self.assertIsNone(node.parent)
            self.assertEqual(node.position, [0., 0., 0.])
            np.testing.assert_allclose(scene.meshes[node.mesh_id].positions,
                                       [[2, 3, 4], [3, 3, 4], [2, 4, 4]])
            self.assertTrue(Path(node.settings['material_maps']['am']).is_file())

    def test_visual_suffix_reference_normalized_in_local_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            resources = static_resources()
            resources[MODEL] = f'<root><nodefullVisual>{BASE}.visual</nodefullVisual></root>'.encode()
            sources = fixture(root, resources)
            nodes = import_part(Scene(), sources, part(), root / 'cache')
            self.assertEqual(len(nodes), 1)

    def test_packed_model_and_visual_use_existing_parser(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            resources = static_resources()
            roots = {b'M': ET.fromstring(resources[MODEL]), b'V': ET.fromstring(resources[BASE + '.visual_processed'])}
            resources[MODEL] = b'\x45\x4e\xa1\x62M'
            resources[BASE + '.visual_processed'] = b'\x45\x4e\xa1\x62V'
            class Reader:
                def read(self, stream):
                    return copy.deepcopy(roots[stream.read()[4:]])
            sources = fixture(root, resources)
            with patch('tank_workshop.native._BW', SimpleNamespace(Reader=Reader)):
                nodes = import_part(Scene(), sources, part(), root / 'cache')
            self.assertEqual(len(nodes), 1)

    def test_bad_visual_or_texture_reference_does_not_create_cache(self):
        for target in ('model', 'texture'):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                resources = static_resources()
                if target == 'model':
                    resources[MODEL] = b'<root><nodefullVisual>../escape</nodefullVisual></root>'
                else:
                    resources[BASE + '.visual_processed'] = resources[BASE + '.visual_processed'].replace(
                        TEXTURE.encode(), b'../escape.dds')
                sources = fixture(root, resources)
                scene = Scene()
                scene.add_empty('existing')
                with self.assertRaises(ValueError):
                    import_part(scene, sources, part(), root / 'cache')
                self.assertEqual(len(scene.nodes), 1)
                self.assertFalse((root / 'cache').exists())

    def test_missing_texture_is_reported_before_scene_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            resources = static_resources()
            del resources[TEXTURE]
            sources = fixture(root, resources)
            scene = Scene()
            with self.assertRaisesRegex(FileNotFoundError, 'color.dds'):
                import_part(scene, sources, part(), root / 'cache')
            self.assertFalse(scene.nodes)
            self.assertFalse((root / 'cache').exists())

    def test_skinning_and_unsupported_vertex_formats_are_explicit(self):
        for options, error in (({'skinned': True}, '顶点类型'), ({'worldspace': True}, '蒙皮')):
            with self.subTest(options=options), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                sources = fixture(root, static_resources(**options))
                scene = Scene()
                marker = scene.add_empty('before')
                with self.assertRaisesRegex(ValueError, error):
                    import_part(scene, sources, part(), root / 'cache')
                self.assertEqual(list(scene.nodes.values()), [marker])
                self.assertFalse(scene.meshes)
                self.assertFalse(scene.materials)

    def test_partial_native_failure_is_transactional(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = fixture(root)
            scene = Scene()
            node = scene.add_empty('before')
            scene.settings['unchanged'] = {'x': 1}
            def fail(pending, *_args, **_kwargs):
                self.assertIsNot(pending, scene)
                pending.add_empty('partial native mutation')
                pending.materials['partial'] = object()
                raise ValueError('fixture import failure')
            with patch('tank_workshop.component_library.import_static_model', side_effect=fail):
                with self.assertRaisesRegex(ValueError, 'fixture import failure'):
                    import_part(scene, sources, part(), root / 'cache')
            self.assertEqual(list(scene.nodes.values()), [node])
            self.assertFalse(scene.materials)
            self.assertFalse(scene.meshes)
            self.assertEqual(scene.settings, {'unchanged': {'x': 1}})

    def test_repeat_import_supports_cross_vehicle_labels_and_reuses_the_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = fixture(root)
            scene = Scene()
            first = import_part(scene, sources, part(), root / 'cache')[0]
            second = import_part(scene, sources, part(nation='germany', vehicle='German'), root / 'cache')[0]
            third = import_part(scene, sources, part(), root / 'cache')[0]
            self.assertEqual(len(scene.nodes), 3)
            self.assertEqual(first.name, third.name)
            self.assertNotEqual(first.uuid, third.uuid)
            # The same model reuses one unpacked cache instead of unpacking again.
            self.assertEqual(first.settings['source_model'], third.settings['source_model'])
            self.assertEqual(second.settings['source_vehicle'], 'German')


@unittest.skipIf(QDialog is None, 'existing PySide6 environment not installed')
class ComponentLibraryDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_dialog_only_selects_internal_names_and_cancel_clears_result(self):
        from PySide6.QtCore import Qt
        with tempfile.TemporaryDirectory() as directory:
            sources = fixture(Path(directory))
            dialog = ComponentLibraryDialog(None, sources, initial_vehicle='Host')
            self.assertEqual(dialog.selected_parts, [])
            self.assertEqual(dialog.vehicle_combo.currentText(), 'Host')
            self.assertNotIn('#', dialog.vehicle_combo.itemText(0))
            self.assertEqual(dialog.tree.topLevelItemCount(), 7)
            dialog.tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Checked)
            dialog._resolve_vehicle()
            self.assertTrue(dialog.import_button.isEnabled())
            with patch('tank_workshop.component_library.import_part') as importer:
                dialog.accept()
                importer.assert_not_called()
            self.assertEqual(len(dialog.selected_parts), 1)
            self.assertEqual(dialog.selected_parts[0]['vehicle'], 'Host')
            dialog.reject()
            self.assertEqual(dialog.selected_parts, [])
            self.assertFalse((Path(directory) / 'cache').exists())

    def test_single_vehicle_select_all_and_switching_clears_previous(self):
        with tempfile.TemporaryDirectory() as directory:
            sources = fixture(Path(directory))
            dialog = ComponentLibraryDialog(None, sources, initial_vehicle='Host', single_vehicle=True)
            self.assertTrue(dialog.select_all.isChecked())
            dialog.select_all.setChecked(False)
            self.assertFalse(dialog.import_button.isEnabled())
            dialog.select_all.setChecked(True)
            dialog.accept()
            self.assertEqual(len(dialog.selected_parts), 7)
            dialog = ComponentLibraryDialog(None, sources, initial_vehicle='Host')
            dialog.select_all.setChecked(True)
            dialog.nation_combo.setCurrentIndex(dialog.nation_combo.findData('germany'))
            self.assertEqual(dialog.selected_parts, [])
            self.assertEqual(dialog.vehicle_combo.currentText(), 'German')
            self.assertEqual(dialog.tree.topLevelItemCount(), 1)
            self.assertFalse(dialog.import_button.isEnabled())
            dialog.select_all.setChecked(True)
            dialog.accept()
            self.assertEqual(dialog.selected_parts[0]['nation'], 'germany')

    def test_json_catalog_strings_and_invalid_vehicle_show_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            sources = fixture(Path(directory))
            catalog = sources.catalog
            with patch.object(sources, 'catalog', side_effect=lambda nation: json.dumps(catalog(nation))):
                dialog = ComponentLibraryDialog(None, sources, initial_vehicle='Other')
                self.assertEqual(dialog.vehicle_combo.currentText(), 'Other')
                self.assertEqual(dialog.tree.topLevelItemCount(), 1)
            dialog.select_all.setChecked(True)
            dialog.vehicle_combo.setEditText('not-a-catalog-vehicle')
            dialog.accept()
            self.assertEqual(dialog.selected_parts, [])
            self.assertIn('读取来源失败', dialog.error_label.text())
            self.assertFalse(dialog.import_button.isEnabled())

    def test_cross_vehicle_basket_deduplication_and_final_current_selection(self):
        from PySide6.QtCore import Qt
        with tempfile.TemporaryDirectory() as directory:
            sources = fixture(Path(directory))
            dialog = ComponentLibraryDialog(None, sources, initial_vehicle='Host')
            self.assertEqual(dialog.nation_combo.currentText(), '英国')
            self.assertEqual(dialog.nation_combo.currentData(), 'uk')
            dialog.tree.topLevelItem(2).setCheckState(0, Qt.CheckState.Checked)
            dialog.stage_checked_parts()
            self.assertEqual(len(dialog.staged_parts), 1)
            self.assertEqual(dialog.basket_tree.topLevelItemCount(), 1)
            self.assertTrue(dialog.import_button.isEnabled())
            dialog.tree.topLevelItem(2).setCheckState(0, Qt.CheckState.Checked)
            dialog.stage_checked_parts()
            self.assertEqual(len(dialog.staged_parts), 1)
            dialog.vehicle_combo.setCurrentIndex(dialog.vehicle_combo.findText('Other'))
            self.assertEqual(len(dialog.staged_parts), 1)
            dialog.select_all.setChecked(True)
            dialog.stage_checked_parts()
            self.assertEqual(len(dialog.staged_parts), 2)
            dialog.nation_combo.setCurrentIndex(dialog.nation_combo.findData('germany'))
            self.assertEqual(len(dialog.staged_parts), 2)
            dialog.select_all.setChecked(True)
            dialog.accept()
            self.assertEqual([(p['nation'], p['vehicle']) for p in dialog.selected_parts],
                             [('uk', 'Host'), ('uk', 'Other'), ('germany', 'German')])
            dialog.reject()
            self.assertEqual(dialog.selected_parts, [])

    def test_basket_remove_selected_and_accept_dedupes_current(self):
        with tempfile.TemporaryDirectory() as directory:
            dialog = ComponentLibraryDialog(None, fixture(Path(directory)), initial_vehicle='Host')
            dialog.select_all.setChecked(True)
            dialog.stage_checked_parts()
            self.assertEqual(len(dialog.staged_parts), 7)
            dialog.select_all.setChecked(True)
            dialog.accept()
            self.assertEqual(len(dialog.selected_parts), 7)
            dialog._check_all(False)
            dialog.basket_tree.topLevelItem(0).setSelected(True)
            self.assertTrue(dialog.remove_button.isEnabled())
            dialog.remove_staged_parts()
            self.assertEqual(len(dialog.staged_parts), 6)
            dialog.basket_tree.selectAll()
            dialog.remove_staged_parts()
            self.assertEqual(dialog.staged_parts, [])
            self.assertFalse(dialog.import_button.isEnabled())

    def test_choose_client_root_success_clears_basket_but_failure_keeps_old_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old_sources = fixture(root / 'old')
            new_sources = fixture(root / 'new')
            dialog = ComponentLibraryDialog(None, old_sources, initial_vehicle='Host')
            self.assertTrue(dialog.client_root.isReadOnly())
            dialog.select_all.setChecked(True)
            dialog.stage_checked_parts()
            staged = copy.deepcopy(dialog.staged_parts)
            catalog = [dialog.vehicle_combo.itemText(i) for i in range(dialog.vehicle_combo.count())]
            with patch('tank_workshop.component_library.QFileDialog.getExistingDirectory',
                       return_value=str(root / 'missing')):
                dialog.choose_client_root()
            self.assertIs(dialog.sources, old_sources)
            self.assertEqual(dialog.staged_parts, staged)
            self.assertEqual([dialog.vehicle_combo.itemText(i) for i in range(dialog.vehicle_combo.count())], catalog)
            self.assertEqual(dialog.tree.topLevelItemCount(), 7)
            self.assertIn('切换游戏目录失败', dialog.error_label.text())
            self.assertTrue(dialog.import_button.isEnabled())
            with patch('tank_workshop.component_library.QFileDialog.getExistingDirectory',
                       return_value=str(new_sources.root)):
                dialog.choose_client_root()
            self.assertEqual(dialog.sources.root, new_sources.root)
            self.assertEqual(dialog.client_root.text(), str(new_sources.root))
            self.assertEqual(dialog.staged_parts, [])
            self.assertEqual(dialog.basket_tree.topLevelItemCount(), 0)
            self.assertEqual(dialog.tree.topLevelItemCount(), 7)
            self.assertFalse(dialog.import_button.isEnabled())

    def test_client_catalog_preflight_failure_and_picker_cancel_keep_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = fixture(root / 'old')
            replacement = fixture(root / 'other')
            dialog = ComponentLibraryDialog(None, sources, initial_vehicle='Other')
            dialog.select_all.setChecked(True)
            dialog.stage_checked_parts()
            with patch.object(replacement, 'catalog', side_effect=ValueError('fixture corrupt source')):
                with patch('tank_workshop.component_library.ClientSources', return_value=replacement):
                    self.assertFalse(dialog.set_client_root(str(replacement.root)))
            self.assertIs(dialog.sources, sources)
            self.assertEqual(dialog.vehicle_combo.currentText(), 'Other')
            self.assertEqual(len(dialog.staged_parts), 1)
            self.assertIn('fixture corrupt source', dialog.error_label.text())
            with patch('tank_workshop.component_library.QFileDialog.getExistingDirectory', return_value=''):
                dialog.choose_client_root()
            self.assertIs(dialog.sources, sources)
            self.assertEqual(len(dialog.staged_parts), 1)

    def test_catalog_error_and_cancel_are_nonmutating(self):
        with tempfile.TemporaryDirectory() as directory:
            sources = fixture(Path(directory))
            with patch.object(sources, 'catalog', side_effect=ValueError('fixture broken catalog')):
                dialog = ComponentLibraryDialog(None, sources)
            self.assertIn('fixture broken catalog', dialog.error_label.text())
            self.assertEqual(dialog.selected_parts, [])
            self.assertFalse(dialog.import_button.isEnabled())
            dialog.reject()


if __name__ == '__main__':
    unittest.main()
