"""Ship import fidelity, virtual anchors, editor transactions and offline ZIPs."""
import base64
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import numpy as np
from PySide6.QtWidgets import QApplication, QDialog, QWidget
from tank_workshop.core import Scene
from tank_workshop.ship_workflow import (RUNTIME_NOTICE, apply_ship_config, default_ship_config,
    export_ship_project, import_ship_model, ship_attachment_context, ship_binding,
    validate_ship, validate_ship_config)
from tank_workshop.ship_editor import ShipEditor

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/lV8AAAAASUVORK5CYII=')
OBJ = '''mtllib ship.mtl
o Hull
g Surface
v -1 0 -3
v 1 0 -3
v 0 1 3
vt 0 0
vt 1 0
vt .5 1
usemtl painted
f 1/1 2/2 3/3
o Turret
g Surface
v 0 1 0
v 1 1 0
v 0 2 0
usemtl steel
f 4/1 5/2 6/3
'''


def model(directory, stem='ship'):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'paint.png').write_bytes(PNG)
    (directory / 'ship.mtl').write_text('newmtl painted\nKd .2 .4 .6\nmap_Kd paint.png\nNs 17\nnewmtl steel\nKd .7 .8 .9\n', encoding='utf-8')
    path = directory / (stem + '.obj')
    path.write_text(OBJ, encoding='utf-8')
    return path


def digest(scene):
    data = {'nodes': [asdict(n) for n in scene.nodes.values()],
            'materials': [asdict(m) for m in scene.materials.values()], 'settings': scene.settings}
    result = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode('utf-8'))
    for mesh in scene.meshes.values():
        for field in ('positions', 'normals', 'uvs', 'indices'):
            result.update(getattr(mesh, field).tobytes())
    return result.hexdigest()


class Host(QWidget):
    def __init__(self, scene):
        super().__init__()
        self.scene = scene
        self.project = Path('unchanged.wotproj')
        self.history = []
        self.dirty = False
        self.refresh_count = 0

    def snapshot(self):
        self.history.append(deepcopy(self.scene))

    def mark_dirty(self):
        self.dirty = True

    def refresh(self):
        self.refresh_count += 1

    def wizard_sources(self):
        raise AssertionError('Ship authoring must not read an installed vehicle')


class ShipBackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ship_test_')
        self.root = Path(self.temp.name)
        self.path = model(self.root / 'assets')
        self.scene, self.report = import_ship_model(self.path, '巡逻艇')

    def tearDown(self):
        self.temp.cleanup()

    def test_obj_preserves_objects_groups_materials_and_legacy_roles(self):
        self.assertEqual({n.name for n in self.scene.nodes.values()},
                         {'Hull / Surface [painted]', 'Turret / Surface [steel]'})
        self.assertEqual(len(self.scene.meshes), 2)
        self.assertEqual(len(self.scene.materials), 2)
        self.assertTrue(all(n.role == 'mesh' and n.parent is None for n in self.scene.nodes.values()))
        self.assertEqual({n.settings['ship_import']['object_name'] for n in self.scene.nodes.values()}, {'Hull', 'Turret'})
        painted = next(m for m in self.scene.materials.values() if m.diffuse_map)
        self.assertEqual(painted.diffuse, (.2, .4, .6))
        self.assertEqual(painted.properties['Ns'], '17')
        self.assertEqual(Path(painted.diffuse_map).read_bytes(), PNG)
        self.assertEqual(self.scene.settings['ship']['bindings'], [])
        self.assertEqual(self.scene.settings['workbench_category'], 'ship_external')
        self.assertTrue(self.report['ok'])
        self.assertFalse(self.report['game_runtime_validated'])
        self.assertIn('大型船舶', RUNTIME_NOTICE)
        from tank_workshop.vehicle_setup import validate_vehicle_settings
        self.assertEqual(validate_vehicle_settings(self.scene.settings['vehicle']), [])

    def test_zip_multiple_objs_same_material_names_remain_independent(self):
        other = model(self.root / 'second')
        archive = self.root / 'ship.zip'
        with zipfile.ZipFile(archive, 'w') as package:
            for prefix, folder in [('a', self.path.parent), ('b', other.parent)]:
                for source in folder.iterdir():
                    package.write(source, prefix + '/' + source.name)
        scene, report = import_ship_model(archive)
        self.assertEqual(report['mesh_objects'], 4)
        self.assertEqual(len(scene.materials), 4)
        self.assertEqual(len({m.material for m in scene.meshes.values()}), 4)
        self.assertTrue(all(Path(m.diffuse_map).is_file() for m in scene.materials.values() if m.diffuse_map))
        self.assertTrue(all(n.role == 'mesh' for n in scene.nodes.values()))

    def test_validation_is_read_only_and_reuses_actual_water_limits(self):
        before = digest(self.scene)
        self.assertTrue(validate_ship(self.scene)['ok'])
        self.assertEqual(digest(self.scene), before)
        config = default_ship_config(self.scene)
        config['water']['draft_m'] = 3.
        with self.assertRaisesRegex(ValueError, 'draft_m'):
            validate_ship_config(config, self.scene)
        self.assertEqual(digest(self.scene), before)
        config = default_ship_config(self.scene)
        config['water']['probe_y_m'] = config['water']['draft_m']
        with self.assertRaisesRegex(ValueError, 'probe_y_m'):
            apply_ship_config(self.scene, config)
        self.assertEqual(digest(self.scene), before)

    def test_explicit_virtual_rigs_preserve_graph_and_compose_child_pose(self):
        ids = list(self.scene.nodes)
        original = digest(self.scene)
        config = ship_binding(self.scene, 'turret', [ids[0]], [4., 2., 3.], binding_id='turret', name='A')
        config = ship_binding(self.scene, 'gun', [ids[1]], [5., 2., 3.], parent_id='turret',
                              binding_id='gun', config=config)
        parts, provider = ship_attachment_context(self.scene, config)
        posed = provider({'ship:turret': {'yaw': 90.}, 'ship:gun': {'pitch': 20.}})
        self.assertIn('ship:turret', parts)
        self.assertIn('ship:gun', parts)
        np.testing.assert_allclose(posed['ship:gun'][:3, 3], [4., 2., 2.], atol=1e-10)
        self.assertFalse(np.allclose(posed[ids[1]], self.scene.world_matrix(ids[1])))
        self.assertEqual(digest(self.scene), original)
        self.assertTrue(all(n.role == 'mesh' for n in self.scene.nodes.values()))
        with self.assertRaisesRegex(ValueError, 'XYZ'):
            ship_binding(self.scene, 'turret', [ids[0]], None)
        with self.assertRaisesRegex(ValueError, '父子关系存在环'):
            ship_binding(self.scene, 'turret', [ids[0]], [1, 2, 3], parent_id='turret',
                         binding_id='turret', config=config)

    def test_opposite_broadside_guns_raise_with_explicit_pose_sign(self):
        left, right = list(self.scene.nodes)
        config = ship_binding(self.scene, 'gun', [left], [0., 0., 0.],
                              axis='Z', pose_sign=-1, binding_id='left')
        config = ship_binding(self.scene, 'gun', [right], [0., 0., 0.],
                              axis='Z', pose_sign=1, binding_id='right', config=config)
        _, provider = ship_attachment_context(self.scene, config)
        neutral = provider({})
        posed = provider({'ship:left': {'pitch': 20.}, 'ship:right': {'pitch': 20.}})
        for uid, direction in ((left, 1.), (right, -1.)):
            muzzle = np.array([direction, 0., 0., 1.])
            self.assertGreater((posed[uid] @ muzzle)[1], (neutral[uid] @ muzzle)[1])
        default = ship_binding(self.scene, 'gun', [left], [0., 0., 0.])
        self.assertEqual(default['bindings'][0]['pose_sign'], 1)
        for invalid in (0, 2, -2, True):
            with self.assertRaisesRegex(ValueError, 'pose_sign'):
                ship_binding(self.scene, 'gun', [left], [0., 0., 0.], pose_sign=invalid)

    def test_config_and_full_project_roundtrip(self):
        config = default_ship_config(self.scene)
        config['notes'] = '保持原材质与层级'
        config['water']['max_speed_kmh'] = 24.
        config['waterline_y_m'] = .7
        config['modules']['crew_positions']['driver1'] = [1., .5, -1.]
        apply_ship_config(self.scene, config)
        path = self.root / 'roundtrip.wotproj'
        self.scene.save(path)
        loaded = Scene.load(path)
        self.assertEqual(loaded.settings['ship'], self.scene.settings['ship'])
        self.assertTrue(validate_ship(loaded)['ok'])
        self.assertEqual(len(loaded.materials), 2)
        self.assertTrue(all(Path(m.diffuse_map).read_bytes() == PNG
                            for m in loaded.materials.values() if m.diffuse_map))

    def test_exclusive_offline_export_readback_materials_obj_and_no_scene_writes(self):
        before = digest(self.scene)
        output = self.root / 'offline_delivery'
        archive = export_ship_project(self.scene, output)
        self.assertEqual(digest(self.scene), before)
        self.assertTrue(archive.is_file())
        with zipfile.ZipFile(archive) as package:
            names = package.namelist()
            self.assertEqual(sum(n.endswith('.wotproj') for n in names), 1)
            self.assertIn('ship_config.json', names)
            self.assertIn('geometry/ship.obj', names)
            self.assertIn('geometry/ship.mtl', names)
            report = json.loads(package.read('report.json'))
            self.assertFalse(report['game_runtime_validated'])
            self.assertTrue(report['project_readback_verified'])
            self.assertTrue(all(not n.endswith('.wotmod') for n in names))
            extraction = self.root / 'readback'
            package.extractall(extraction)
        loaded = Scene.load(next(extraction.glob('*.wotproj')))
        self.assertEqual(loaded.settings['ship'], validate_ship_config(default_ship_config(self.scene), self.scene))
        self.assertEqual({n.role for n in loaded.nodes.values()}, {'mesh'})
        self.assertTrue(any(Path(m.diffuse_map).read_bytes() == PNG for m in loaded.materials.values() if m.diffuse_map))
        obj_scene, obj_report = import_ship_model(extraction / 'geometry' / 'ship.obj')
        self.assertEqual(obj_report['triangles'], self.report['triangles'])
        self.assertEqual(len(obj_scene.materials), 2)
        existing_hash = archive.read_bytes()
        with self.assertRaises(FileExistsError):
            export_ship_project(self.scene, output)
        self.assertEqual(archive.read_bytes(), existing_hash)
        self.assertEqual(digest(self.scene), before)

    def test_review_reports_vehicle_identity_without_mutating_scene(self):
        self.scene.settings['vehicle'].update(name='HMS_Victory', display_name='HMS Victory',
            nation='uk', level='10', **{'class': 'heavyTank'})
        self.scene.settings['vehicle']['authored_metadata'] = {'keep': [3, 4]}
        before = digest(self.scene)
        report = validate_ship(self.scene)
        self.assertEqual(report['vehicle'], self.scene.settings['vehicle'])
        self.assertIn('英国 (uk)', report['text'])
        self.assertIn('10 级', report['text'])
        self.assertIn('heavyTank', report['text'])
        report['vehicle']['authored_metadata']['keep'].append(5)
        self.assertEqual(digest(self.scene), before)

    def test_bad_import_archive_and_output_leave_source_untouched(self):
        path = self.root / 'bad.obj'
        path.write_text('v 0 0 0\nf 1 2 3\n')
        with self.assertRaises(ValueError):
            import_ship_model(path)
        archive = self.root / 'traversal.zip'
        with zipfile.ZipFile(archive, 'w') as package:
            package.writestr('../escape.obj', OBJ)
        with self.assertRaises(ValueError):
            import_ship_model(archive)
        self.assertFalse((self.root / 'escape.obj').exists())
        self.scene.settings['client'] = {'root': str(self.root / 'client')}
        before = digest(self.scene)
        with self.assertRaisesRegex(ValueError, '客户端'):
            export_ship_project(self.scene, self.root / 'client' / 'design')
        self.assertFalse((self.root / 'client').exists())
        self.assertEqual(digest(self.scene), before)


class ShipEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ship_editor_test_')
        self.root = Path(self.temp.name)
        self.scene, _ = import_ship_model(model(self.root / 'assets'))
        self.scene.settings['unknown'] = {'keep': [1, 2]}
        self.scene.settings['vehicle']['authored_metadata'] = {'keep': [3, 4]}
        self.host = Host(self.scene)
        self.dialog = ShipEditor(self.host)

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()
        self.host.close()
        self.host.deleteLater()
        self.app.processEvents()
        self.temp.cleanup()

    def test_cancel_after_model_config_binding_and_water_edits_is_detached(self):
        before = digest(self.scene)
        uid = next(iter(self.scene.nodes))
        self.dialog._pick(uid)
        self.dialog.transform_fields['position'][0].setValue(12.)
        self.dialog.water_fields['max_speed_kmh'].setValue(33.)
        self.dialog.vessel_name.setText('取消名称')
        self.dialog.pivot_confirmed.setChecked(True)
        self.dialog.pivot_fields[0].setValue(4.)
        self.assertTrue(self.dialog.bind_selection(), self.dialog.status.text())
        self.dialog.reject()
        self.assertEqual(digest(self.scene), before)
        self.assertEqual(self.host.history, [])
        self.assertFalse(self.host.dirty)

    def test_apply_preserves_identity_unknowns_and_legacy_roles(self):
        self.dialog.water_fields['max_speed_kmh'].setValue(28.)
        self.dialog.vessel_name.setText('巡逻艇二号')
        self.assertTrue(self.dialog.apply(), self.dialog.status.text())
        self.assertIs(self.host.scene, self.scene)
        self.assertEqual(self.host.project, Path('unchanged.wotproj'))
        self.assertEqual(self.scene.settings['ship']['water']['max_speed_kmh'], 28.)
        self.assertEqual(self.scene.settings['vehicle']['display_name'], '巡逻艇二号')
        self.assertEqual(self.scene.settings['unknown'], {'keep': [1, 2]})
        self.assertTrue(all(n.role == 'mesh' for n in self.scene.nodes.values()))
        self.assertEqual(len(self.host.history), 1)
        self.assertTrue(self.host.dirty)
        self.assertEqual(self.host.refresh_count, 1)

    def test_all_sections_and_real_preview_are_available_without_client(self):
        for index, section in enumerate(('model', 'water', 'weapons', 'armor', 'modules', 'review')):
            self.dialog.enter_section(section)
            self.assertEqual(self.dialog.tabs.currentIndex(), index)
        self.assertEqual({item['id'] for item in self.dialog.preview.items}, set(self.scene.nodes))
        self.assertIn('离线设计检查', self.dialog.review_text.toPlainText())
        self.assertIn('尚未进行', self.dialog.review_text.toPlainText())

    def test_modules_use_authored_rig_and_never_client_sources_then_cancel(self):
        from tank_workshop.internal_modules_dialog import InternalModulesDialog
        uid = next(iter(self.scene.nodes))
        self.dialog.config = ship_binding(self.dialog.scene, 'turret', [uid], [4., 2., 3.], binding_id='naval')
        before = digest(self.scene)
        observed = {}
        def accept_modules(dialog):
            observed['parts'] = dict(dialog._parts)
            observed['crew'] = list(dialog.crew)
            dialog.fields['engine'][0].setValue(600)
            dialog.positions['engine'][0].setValue(2.5)
            dialog._attachment_boxes['module:engine'].setCurrentIndex(
                dialog._attachment_boxes['module:engine'].findData('ship:naval'))
            dialog._pose_fields['ship:naval'].setValue(45.)
            return QDialog.DialogCode.Accepted
        with patch.object(InternalModulesDialog, 'exec', new=accept_modules):
            self.assertTrue(self.dialog.edit_modules())
        self.assertIn('ship:naval', observed['parts'])
        self.assertEqual(len(observed['crew']), 5)
        self.assertEqual(self.dialog.config['modules']['health']['engine'][0], 600)
        self.assertEqual(self.dialog.config['modules']['attachments']['module:engine'], 'ship:naval')
        self.dialog.reject()
        self.assertEqual(digest(self.scene), before)
        self.assertFalse(self.host.dirty)

    def _set_victory_identity(self):
        values = {'display_name': 'HMS Victory', 'name': 'HMS_Victory', 'nation': 'uk',
                  'class': 'heavyTank', 'level': '10', 'price': '6100000', 'health': '2400'}
        self.assertIs(self.dialog.vessel_name, self.dialog.vehicle_fields['display_name'])
        for key, value in values.items():
            self.dialog.vehicle_fields[key].setText(value)
        return values

    def test_victory_identity_candidate_review_and_cancel_keep_original(self):
        before = digest(self.scene)
        values = self._set_victory_identity()
        candidate = self.dialog.build_candidate()
        for key, value in values.items():
            self.assertEqual(candidate.settings['vehicle'][key], value)
        self.assertEqual(candidate.settings['vehicle']['authored_metadata'], {'keep': [3, 4]})
        self.assertEqual(candidate.settings['ship']['vessel_name'], 'HMS Victory')
        self.assertEqual([asdict(n) for n in candidate.nodes.values()], [asdict(n) for n in self.scene.nodes.values()])
        report = self.dialog.review()
        self.assertTrue(report['ok'])
        self.assertIn('英国 (uk)', self.dialog.review_text.toPlainText())
        self.assertIn('10 级', self.dialog.review_text.toPlainText())
        self.assertIn('heavyTank', self.dialog.review_text.toPlainText())
        self.dialog.reject()
        self.assertEqual(digest(self.scene), before)
        self.assertEqual(self.host.history, [])
        self.assertFalse(self.host.dirty)

    def test_victory_identity_apply_save_and_reopen_populates_all_fields(self):
        before = deepcopy(self.scene.settings['vehicle'])
        values = self._set_victory_identity()
        self.assertTrue(self.dialog.apply(), self.dialog.status.text())
        self.assertEqual(self.host.history[0].settings['vehicle'], before)
        self.assertEqual(self.scene.settings['vehicle']['authored_metadata'], {'keep': [3, 4]})
        self.assertEqual(self.scene.settings['ship']['vessel_name'], 'HMS Victory')
        self.assertTrue(all(n.role == 'mesh' for n in self.scene.nodes.values()))
        path = self.root / 'HMS Victory.wotproj'
        self.scene.save(path)
        loaded = Scene.load(path)
        self.assertEqual(loaded.settings['vehicle'], self.scene.settings['vehicle'])
        host = Host(loaded)
        dialog = ShipEditor(host, 'review')
        try:
            for key, value in values.items():
                self.assertEqual(dialog.vehicle_fields[key].text(), value)
            self.assertEqual(dialog.config['vessel_name'], 'HMS Victory')
            self.assertEqual(dialog.review()['vehicle']['nation'], 'uk')
            self.assertEqual(dialog.review()['vehicle']['level'], '10')
            self.assertEqual(dialog.review()['vehicle']['class'], 'heavyTank')
        finally:
            dialog.close()
            dialog.deleteLater()
            host.close()
            host.deleteLater()
            self.app.processEvents()

    def test_invalid_identity_rejected_before_snapshot_or_scene_update(self):
        before = digest(self.scene)
        self._set_victory_identity()
        self.dialog.vehicle_fields['name'].setText('1 invalid name')
        self.dialog.vehicle_fields['price'].setText('-1')
        self.assertFalse(self.dialog.apply())
        self.assertIn('内部资源名', self.dialog.status.text())
        self.assertIn('价格', self.dialog.status.text())
        self.assertEqual(digest(self.scene), before)
        self.assertEqual(self.host.history, [])
        self.assertFalse(self.host.dirty)

    def test_bad_water_and_stale_project_never_snapshot(self):
        self.dialog.water_fields['probe_y_m'].setValue(.7)
        self.assertFalse(self.dialog.apply())
        self.assertEqual(self.host.history, [])
        self.dialog.water_fields['probe_y_m'].setValue(.16)
        self.host.scene = Scene()
        self.assertFalse(self.dialog.apply())
        self.assertEqual(self.host.history, [])


if __name__ == '__main__':
    unittest.main()
