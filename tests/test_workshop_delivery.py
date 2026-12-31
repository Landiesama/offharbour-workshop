import json
import struct
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

from tank_workshop.delivery import (
    DEBUG_DIR, INSTALL_HINT, WORK_DIR, converge_delivery, normalize_package_identity,
    verify_installable_package, zip64_local_headers,
)
from tank_workshop.tap import export_tap
import test_workshop_tap as tap_fixtures
import test_workshop_vehicles as fixtures

META_OK = b'<?xml version="1.0" encoding="utf-8"?><root><id>tank_workshop.Veh</id><version>0.1</version><name>Veh</name></root>'


def build(path, files, meta=META_OK):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, 'x', zipfile.ZIP_STORED) as target:
        if meta is not None:
            target.writestr('meta.xml', meta)
        target.writestr('res/', b'')
        for name, raw in files.items():
            target.writestr(name, raw)
    return Path(path)


class DeliveryLayoutTests(unittest.TestCase):
    def test_tap_export_root_holds_only_the_single_wotmod(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, prefix = fixtures.VehicleTests().fixture(root)
            out = root / 'SingleTap'
            report = export_tap(tap_fixtures.TapTests().rig(1), source, 'uk', 'Host', 'SingleTap', out, bind=False)
            deliverable = out / 'SingleTap.wotmod'
            self.assertEqual(sorted(item.name for item in out.iterdir()), sorted(['SingleTap.wotmod', WORK_DIR, DEBUG_DIR]))
            self.assertEqual(Path(report['wotmod']['path']), deliverable)
            self.assertEqual(report['delivery']['install'], str(deliverable))
            self.assertTrue(report['delivery']['install_hint'].startswith(INSTALL_HINT))
            self.assertIn(str(deliverable), report['delivery']['install_hint'])
            self.assertTrue(report['delivery']['single_file'])
            self.assertEqual(report['layout']['deliverables'], ['SingleTap.wotmod'])
            self.assertFalse((out / 'data').exists())
            self.assertFalse((out / 'staging').exists())
            self.assertTrue((out / WORK_DIR / 'data' / 'staging' / 'res').is_dir())
            self.assertTrue((out / DEBUG_DIR / 'tap_manifest.json').is_file())
            self.assertEqual(report['vehicle_manifest'], WORK_DIR + '/data/vehicle_manifest.json')

    def test_deliverable_members_are_res_prefixed_and_carry_meta(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, prefix = fixtures.VehicleTests().fixture(root)
            report = export_tap(tap_fixtures.TapTests().rig(1), source, 'uk', 'Host', 'MemberTap', root / 'MemberTap', bind=False)
            package = Path(report['wotmod']['path'])
            details = verify_installable_package(package)
            with zipfile.ZipFile(package) as archive:
                names = archive.namelist()
                members = [name for name in names if not name.endswith('/')]
                self.assertIn('meta.xml', members)
                self.assertTrue(all(name == 'meta.xml' or name.startswith('res/') for name in members))
                self.assertEqual(len(members), len({name.casefold() for name in members}))
                self.assertEqual(details['members'], len(members))
                self.assertEqual(details['meta_id'], 'tank_workshop.MemberTap')
                self.assertEqual(details['meta_version'], '0.1')
                self.assertTrue(any(name.endswith('MemberTap.xml') for name in members))
                self.assertEqual(details['test_vehicle_definitions'], [])
            self.assertEqual(report['delivery']['package']['sha256'], report['wotmod']['sha256'])

    def test_deliverable_has_no_zip64_local_headers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, prefix = fixtures.VehicleTests().fixture(root)
            report = export_tap(tap_fixtures.TapTests().rig(1), source, 'uk', 'Host', 'Zip32Tap', root / 'Zip32Tap', bind=False)
            package = Path(report['wotmod']['path'])
            self.assertEqual(zip64_local_headers(package), [])
            with zipfile.ZipFile(package) as archive, package.open('rb') as raw:
                for info in archive.infolist():
                    raw.seek(info.header_offset)
                    header = struct.unpack('<IHHHHHIIIHH', raw.read(30))
                    self.assertEqual(header[3], zipfile.ZIP_STORED)
                    if info.file_size < zipfile.ZIP64_LIMIT:
                        self.assertEqual(header[7], info.file_size)
                        self.assertEqual(header[8], info.file_size)

    def test_mechanism_export_generates_no_program_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, prefix = fixtures.VehicleTests().fixture(root)
            out = root / 'MultiTap'
            report = export_tap(tap_fixtures.TapTests().rig(2), source, 'uk', 'Host', 'MultiTap', out, bind=False)
            self.assertEqual(report['mode'], 'wotmod_only')
            self.assertEqual(report['pyc'], [])
            self.assertIsNone(report['res_mods'])
            self.assertFalse(list(out.rglob('*.pyc')))
            self.assertFalse(list(out.rglob('*.py')))
            self.assertFalse(list(out.rglob('*.exe')))

    def test_stray_root_entries_abort_before_any_move(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            package = build(out / 'data' / 'Stray.wotmod', {'res/a.bin': b'a'})
            (out / 'notes.txt').write_text('x', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '多余条目'):
                converge_delivery({'wotmod': {'path': str(package)}}, out, name='Stray')
            self.assertTrue(package.is_file())
            self.assertTrue((out / 'notes.txt').is_file())


    def test_second_export_into_same_directory_is_refused_and_deliverable_survives(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, prefix = fixtures.VehicleTests().fixture(root)
            out = root / 'TwiceTap'
            report = export_tap(tap_fixtures.TapTests().rig(1), source, 'uk', 'Host', 'TwiceTap', out, bind=False)
            before = Path(report['wotmod']['path']).read_bytes()
            with self.assertRaisesRegex(ValueError, '新目录'):
                export_tap(tap_fixtures.TapTests().rig(1), source, 'uk', 'Host', 'TwiceTap', out, bind=False)
            self.assertEqual(sorted(item.name for item in out.iterdir()), sorted(['TwiceTap.wotmod', WORK_DIR, DEBUG_DIR]))
            self.assertEqual((out / 'TwiceTap.wotmod').read_bytes(), before)


class WotmodOnlyPublishTests(unittest.TestCase):
    def export(self, root, *, tap=True, module=None, gui_script=None):
        import test_workshop_tap_compatibility as compat
        sources, prefix, package = compat.client_fixture(root, tap=tap)
        if module is not None:
            with zipfile.ZipFile(package, 'a', zipfile.ZIP_STORED) as archive:
                archive.writestr('res/scripts/client/gui/mods/mod_existing_tap.pyc', module)
        if gui_script is not None:
            with zipfile.ZipFile(package, 'a', zipfile.ZIP_STORED) as archive:
                archive.writestr('res/gui/tap/lib.js', gui_script)
        report = export_tap(compat.rig(1), sources, 'uk', 'Host', 'OnlyTap', root/'cache'/'build', bind=False)
        output = root/'selected_output';output.mkdir()
        return report, output/'OnlyTap.wotmod', package

    def test_selected_directory_contains_exactly_one_wotmod(self):
        from tank_workshop.delivery import publish_wotmod_only
        with tempfile.TemporaryDirectory() as folder:
            report, output, tap = self.export(Path(folder))
            original = tap.read_bytes()
            report = publish_wotmod_only(report, output)
            self.assertEqual([p.name for p in output.parent.iterdir()], ['OnlyTap.wotmod'])
            self.assertEqual(report['wotmod']['path'], str(output.resolve()))
            self.assertEqual(report['delivery']['program_files'], [])
            self.assertEqual(report['layout']['intermediate_dirs'], [])
            self.assertTrue(report['compatibility_check']['tap']['detected'])
            self.assertEqual(report['compatibility_check']['status'], 'ready')
            self.assertEqual(report['compatibility_check']['tap']['install'], str(output.resolve()))
            self.assertEqual(tap.read_bytes(), original)
            self.assertTrue(Path(report['delivery']['debug_dir']).is_dir())

    def test_existing_output_is_never_overwritten(self):
        from tank_workshop.delivery import publish_wotmod_only
        with tempfile.TemporaryDirectory() as folder:
            report, output, _ = self.export(Path(folder))
            output.write_bytes(b'keep my package')
            with self.assertRaisesRegex(ValueError, '已存在'):
                publish_wotmod_only(report, output)
            self.assertEqual(output.read_bytes(), b'keep my package')

    def test_tap_absence_allows_normal_publish_without_a_deliverable_sidecar(self):
        from tank_workshop.delivery import publish_wotmod_only
        with tempfile.TemporaryDirectory() as folder:
            report, output, _ = self.export(Path(folder), tap=False)
            report = publish_wotmod_only(report, output)
            self.assertTrue(output.is_file())
            self.assertFalse(report['compatibility_check']['tap']['detected'])
            self.assertEqual(report['compatibility_check']['status'], 'ready')
            self.assertEqual([path.name for path in output.parent.iterdir()], [output.name])

    def test_failed_compatibility_blocks_publish(self):
        from tank_workshop.delivery import publish_wotmod_only
        with tempfile.TemporaryDirectory() as folder:
            report, output, _ = self.export(Path(folder))
            report['compatibility_check']['status'] = 'blocked'
            with self.assertRaisesRegex(ValueError, '兼容检查'):
                publish_wotmod_only(report, output)
            self.assertFalse(output.exists())

    def test_old_tap_module_is_hash_verified_and_preserved_inside_one_package(self):
        from tank_workshop.delivery import publish_wotmod_only
        with tempfile.TemporaryDirectory() as folder:
            raw = b'\x03\xf3\x0d\x0a' + b'fixture module only'
            report, output, _ = self.export(Path(folder), module=raw)
            report = publish_wotmod_only(report, output)
            self.assertEqual(len(report['delivery']['inherited_program_members']), 1)
            self.assertEqual(report['delivery']['added_program_members'], [])
            self.assertFalse(report['delivery']['data_only'])
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read('res/scripts/client/gui/mods/mod_existing_tap.pyc'), raw)
            self.assertEqual([p.name for p in output.parent.iterdir()], ['OnlyTap.wotmod'])

    def test_existing_tap_interface_script_is_preserved_with_source_proof(self):
        from tank_workshop.delivery import publish_wotmod_only
        with tempfile.TemporaryDirectory() as folder:
            report, output, _ = self.export(Path(folder), gui_script=b'old TAP interface')
            report = publish_wotmod_only(report, output)
            self.assertEqual(len(report['delivery']['inherited_program_members']), 1)
            self.assertEqual(report['delivery']['added_program_members'], [])
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read('res/gui/tap/lib.js'), b'old TAP interface')

    def test_gui_uses_internal_build_cache_and_publishes_only_selected_file(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from tank_workshop.app import Window
        from types import SimpleNamespace
        from unittest.mock import patch
        import test_workshop_tap_compatibility as compat
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder);sources, _, tap_package = compat.client_fixture(root)
            mods=sources.root/'mods'/sources.version;chosen=mods/'DifferentName.wotmod'
            with zipfile.ZipFile(mods/'A.wotmod','w') as archive:
                archive.writestr('meta.xml','<root><description>TW-CYBERMARK/1</description></root>')
                archive.writestr('res/gui/a.dat',b'old A')
            values=dict(nation='uk',name='EBR155',display_name='EBR155',level='3',
                        price='1000',health='1000',**{'class':'heavyTank'})
            logs=[]
            fake=SimpleNamespace(scene=compat.rig(1),vehicle_values=lambda:values,
                client_root=SimpleNamespace(text=lambda:str(sources.root)),
                client_version=SimpleNamespace(text=lambda:sources.version),
                host_vehicle=SimpleNamespace(currentText=lambda:'Host'),
                log=SimpleNamespace(appendPlainText=logs.append),mark_dirty=lambda:None)
            # The actual GUI export path uses bind=True. This test supplies a clone
            # scene only, so use the real builder with its explicit clone option.
            real_export=export_tap
            def build_export(*args,**kw):
                kw['bind']=False
                return real_export(*args,**kw)
            with patch('tank_workshop.app.QFileDialog.getSaveFileName',return_value=(str(chosen),'WoT')) as save_dialog, \
                 patch('tank_workshop.app.QFileDialog.getExistingDirectory',side_effect=AssertionError('file dialog only')), \
                 patch('tank_workshop.vehicles.ClientSources',return_value=sources), \
                 patch('tank_workshop.delivery.new_export_build_dir',return_value=root/'internal_cache'/'build'), \
                 patch('tank_workshop.tap.export_tap',side_effect=build_export), \
                 patch('tank_workshop.load_diagnostics.diagnose_export',return_value=[]), \
                 patch('tank_workshop.app.QMessageBox.information'):
                Window.export_tap(fake)
            output=mods/'A+EBR155.wotmod'
            self.assertTrue(output.is_file())
            self.assertFalse(tap_package.is_file())
            self.assertTrue(list((sources.root/'backups'/'workshop_absorbed').glob('*/'+tap_package.name)))
            self.assertEqual(save_dialog.call_args.args[2], str(mods/'EBR155.wotmod'))
            self.assertEqual(fake.scene.settings['last_export']['wotmod'], str(output.resolve()))
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read('res/gui/a.dat'),b'old A')
                self.assertIn('res/scripts/item_defs/vehicles/uk/EBR155.xml',archive.namelist())
                self.assertIn('res/gui/tap_pack/000.dat',archive.namelist())

            self.assertTrue((root/'internal_cache'/'build'/'debug'/'load_diagnostics.json').is_file())

    def test_project_save_uses_tank_name_and_keeps_chosen_directory(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from types import SimpleNamespace
        from unittest.mock import patch
        from tank_workshop.app import Window
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder);written=[]
            values=dict(name='EBR155',display_name='EBR155',nation='france',level='10',price='1000',health='1000',**{'class':'lightTank'})
            fake=SimpleNamespace(project=None,vehicle_values=lambda:values,
                scene=SimpleNamespace(settings={},save=lambda path:written.append(Path(path))),
                client_root=SimpleNamespace(text=lambda:'client'),
                client_version=SimpleNamespace(text=lambda:'2.3.1.2'),
                host_vehicle=SimpleNamespace(currentText=lambda:'Host'),
                update_title=lambda:None,log=SimpleNamespace(appendPlainText=lambda _line:None),dirty=True)
            chosen=root/'WrongProjectName.wotproj'
            with patch('tank_workshop.app.QFileDialog.getSaveFileName',return_value=(str(chosen),'Project')):
                Window.save(fake)
            expected=root/'EBR155.wotproj'
            self.assertEqual(written,[expected])
            self.assertEqual(fake.project,expected)

    def test_changed_original_tap_module_blocks_publish(self):
        from tank_workshop.delivery import publish_wotmod_only
        with tempfile.TemporaryDirectory() as folder:
            report, output, package = self.export(Path(folder), module=b'\x03\xf3\x0d\x0aold')
            with zipfile.ZipFile(package, 'a') as archive:
                archive.writestr('res/changed_after_check.dat', b'changed')
            with self.assertRaisesRegex(ValueError, '新增程序成员'):
                publish_wotmod_only(report, output)
            self.assertFalse(output.exists())

    def test_added_program_extensions_block_without_touching_output(self):
        from tank_workshop.delivery import publish_wotmod_only
        for suffix in ('.EXE', '.py', '.PYC', '.dll', '.bat', '.ps1', '.js'):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as folder:
                report, output, _ = self.export(Path(folder))
                with zipfile.ZipFile(report['wotmod']['path'], 'a') as archive:
                    archive.writestr('res/program'+suffix, b'new code')
                with self.assertRaisesRegex(ValueError, '新增程序成员'):
                    publish_wotmod_only(report, output)
                self.assertEqual(list(output.parent.iterdir()), [])


class InstalledLoadConflictTests(unittest.TestCase):
    def make(self, root, name, members):
        path = root/name
        with zipfile.ZipFile(path, 'x', zipfile.ZIP_STORED) as archive:
            archive.writestr('meta.xml', META_OK)
            for member in members:
                archive.writestr(member, b'x')
        return path

    def test_reports_every_installed_package_that_would_ignore_the_new_one(self):
        from tank_workshop.delivery import installed_load_conflicts
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            new = self.make(root, 'New.wotmod', ['res/vehicles/a/x.dds', 'res/vehicles/a/y.dds'])
            self.make(root, 'Old.wotmod', ['res/vehicles/a/x.dds', 'res/vehicles/a/y.dds'])
            self.make(root, 'Other.wotmod', ['res/vehicles/a/x.dds'])
            self.make(root, 'Unrelated.wotmod', ['res/vehicles/b/z.dds'])
            found = installed_load_conflicts(new, root)
            self.assertEqual([Path(item['package']).name for item in found], ['Old.wotmod', 'Other.wotmod'])
            self.assertEqual([item['shared_paths'] for item in found], [2, 1])
            self.assertNotIn('New.wotmod', [Path(item['package']).name for item in found])
            self.assertEqual(installed_load_conflicts(new, root/'empty_missing'), [])

    def test_no_conflict_when_only_unrelated_packages_installed(self):
        from tank_workshop.delivery import installed_load_conflicts
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            new = self.make(root, 'New.wotmod', ['res/vehicles/a/x.dds'])
            self.make(root, 'Unrelated.wotmod', ['res/vehicles/b/z.dds'])
            self.assertEqual(installed_load_conflicts(new, root), [])


class CoexistenceTests(unittest.TestCase):
    """Plan explicit replacement without renaming, installing or deleting files."""

    def make(self, root, name, members, meta=META_OK):
        path = root/name
        with zipfile.ZipFile(path, 'x', zipfile.ZIP_STORED) as archive:
            archive.writestr('meta.xml', meta)
            for member in members:
                archive.writestr(member, b'x')
        return path

    def test_superset_plan_preserves_both_files_without_renaming(self):
        from tank_workshop.delivery import supersede_contained_packages
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            old = self.make(root, 'Workshop_NewTank_20261114_125728_530512.wotmod', ['res/a.dds'])
            new = self.make(root, 'Workshop_NewTank_20261117_192249_856260.wotmod',
                            ['res/a.dds', 'res/b.dds'])
            before = old.read_bytes()
            report = supersede_contained_packages(new, root)
            self.assertEqual(report['strategy'], 'replace_contained_packages')
            self.assertEqual(report['package'], str(new.resolve()))
            self.assertIsNone(report['renamed'])
            self.assertEqual([Path(item['package']).name for item in report['contained']],
                             ['Workshop_NewTank_20261114_125728_530512.wotmod'])
            self.assertTrue(old.is_file())
            self.assertEqual(old.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in root.glob('*.wotmod')), sorted([
                'Workshop_NewTank_20261114_125728_530512.wotmod',
                'Workshop_NewTank_20261117_192249_856260.wotmod']))

    def test_external_delivery_preserves_disable_lists_and_filename(self):
        from tank_workshop.delivery import supersede_contained_packages,update_delivery_package_path,apply_superset_load_order
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);mods=root/'mods';output=root/'desktop';mods.mkdir();output.mkdir()
            old=self.make(mods,'EBR 155.wotmod',['res/a.dds','res/b.dds'])
            new=self.make(output,'Fv4201 183.wotmod',['res/a.dds','res/b.dds','res/c.dds'])
            report={'wotmod':{'path':str(new)},'delivery':{'install':str(new),'install_hint':'install '+str(new),'install_steps':['move old; copy '+str(new)],'package':{'path':str(new)},'disable_before_install':[str(old)]},'compatibility':{'path':str(new),'installation':{'install':str(new),'disable':[str(old)]}},'compatibility_check':{'install':str(new),'disable_before_install':[str(old)],'tap':{'install':str(new),'disable_before_install':[str(old)]}},'layout':{'deliverables':[new.name]}}
            load=supersede_contained_packages(new,mods)
            self.assertEqual(load['strategy'],'replace_contained_packages')
            self.assertEqual(load['package'],str(new.resolve()))
            self.assertIsNone(load['renamed'])
            self.assertTrue(old.is_file())
            self.assertTrue(Path(load['package']).is_file())
            update_delivery_package_path(report,load['package'])
            apply_superset_load_order(report,load)
            self.assertEqual(report['wotmod']['path'],load['package'])
            self.assertEqual(report['delivery']['install'],load['package'])
            self.assertEqual(report['compatibility_check']['tap']['install'],load['package'])
            self.assertEqual(report['layout']['deliverables'],[Path(load['package']).name])
            self.assertEqual(report['delivery']['disable_before_install'],[str(old)])
            self.assertEqual(report['delivery']['superseded_packages'],[str(old)])
            self.assertEqual(report['compatibility']['installation']['disable'],[str(old)])
            self.assertEqual(report['compatibility_check']['disable_before_install'],[str(old)])
            self.assertEqual(report['compatibility_check']['tap']['disable_before_install'],[str(old)])
            self.assertIn('备份', ' '.join(report['delivery']['install_steps']))
            self.assertIn('移出 mods', ' '.join(report['delivery']['install_steps']))
            self.assertIn('禁止依赖文件名排序', ' '.join(report['delivery']['install_steps']))
            self.assertNotIn('旧包可留', str(report))

    def test_non_superset_overlap_is_reported_not_renamed(self):
        from tank_workshop.delivery import supersede_contained_packages
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.make(root, 'Other.wotmod', ['res/a.dds', 'res/theirs.dds'])
            new = self.make(root, 'Mine.wotmod', ['res/a.dds'])
            report = supersede_contained_packages(new, root)
            self.assertEqual(report['strategy'], 'blocked')
            self.assertIsNone(report['renamed'])
            self.assertEqual([Path(item['package']).name for item in report['unresolved']], ['Other.wotmod'])
            self.assertTrue((root/'Mine.wotmod').is_file())

    def test_no_overlap_needs_no_rename(self):
        from tank_workshop.delivery import supersede_contained_packages
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.make(root, 'Unrelated.wotmod', ['res/z.dds'])
            new = self.make(root, 'Mine.wotmod', ['res/a.dds'])
            report = supersede_contained_packages(new, root)
            self.assertEqual(report['strategy'], 'no_conflict')
            self.assertTrue((root/'Mine.wotmod').is_file())


    def test_replacement_plan_unions_disable_lists_and_fills_missing_reports(self):
        from tank_workshop.delivery import apply_superset_load_order
        report={'delivery':{'disable_before_install':['a']},
                'compatibility':{'installation':{'disable':['b']}},
                'compatibility_check':{'disable_before_install':['c'],
                    'tap':{'disable_before_install':['d']}}}
        plan={'strategy':'replace_contained_packages','package':'new.wotmod',
              'contained':[{'package':'e'},{'package':'a'}]}
        apply_superset_load_order(report,plan)
        expected=['a','b','c','d','e']
        self.assertEqual(report['delivery']['disable_before_install'],expected)
        self.assertEqual(report['compatibility']['installation']['disable'],expected)
        self.assertEqual(report['compatibility_check']['disable_before_install'],expected)
        self.assertEqual(report['compatibility_check']['tap']['disable_before_install'],expected)
        empty={}
        apply_superset_load_order(empty,plan)
        self.assertEqual(empty['compatibility']['installation']['disable'],['e','a'])

    def test_directory_entries_do_not_prevent_containment(self):
        from tank_workshop.delivery import supersede_contained_packages
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            old=self.make(root,'old.wotmod',['res/','res/a/','res/a/x'])
            new=self.make(root,'new.wotmod',['res/a/x','res/a/y'])
            plan=supersede_contained_packages(new,root)
            self.assertEqual(plan['strategy'],'replace_contained_packages')
            self.assertEqual(plan['contained'][0]['package'],str(old))


class DeliveryVerificationTests(unittest.TestCase):
    def test_accepts_client_shaped_package(self):
        with tempfile.TemporaryDirectory() as folder:
            package = build(Path(folder) / 'ok.wotmod', {'res/scripts/item_defs/vehicles/uk/list.xml': b'<root/>'})
            details = verify_installable_package(package)
            self.assertEqual(details['meta_id'], 'tank_workshop.Veh')
            self.assertEqual(details['zip64_local_headers'], [])
            self.assertEqual(details['empty_members'], [])

    def test_rejects_member_outside_res(self):
        with tempfile.TemporaryDirectory() as folder:
            package = build(Path(folder) / 'bad.wotmod', {'res/a.bin': b'a', 'readme.txt': b'x'})
            with self.assertRaisesRegex(ValueError, '不在 res/ 下'):
                verify_installable_package(package)

    def test_rejects_missing_meta(self):
        with tempfile.TemporaryDirectory() as folder:
            package = build(Path(folder) / 'nometa.wotmod', {'res/a.bin': b'a'}, meta=None)
            with self.assertRaisesRegex(ValueError, 'meta.xml'):
                verify_installable_package(package)

    def test_rejects_duplicate_members(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'duplicate.wotmod'
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', UserWarning)
                build(path, {'res/A.bin': b'a', 'res/a.bin': b'a'})
            with self.assertRaisesRegex(ValueError, '成员重名'):
                verify_installable_package(path)

    def test_rejects_zip64_local_header(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'zip64.wotmod'
            with zipfile.ZipFile(path, 'x', zipfile.ZIP_STORED) as target:
                target.writestr('meta.xml', META_OK)
                with target.open('res/big.bin', 'w', force_zip64=True) as stream:
                    stream.write(b'x' * 64)
            self.assertEqual(zip64_local_headers(path), ['res/big.bin'])
            with self.assertRaisesRegex(ValueError, 'ZIP64'):
                verify_installable_package(path)

    def test_rejects_bad_meta_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            with self.assertRaisesRegex(ValueError, 'id 不合规'):
                verify_installable_package(build(folder / 'badid.wotmod', {'res/a.bin': b'a'},
                                                 meta=b'<root><id>bad id!</id><version>0.1</version></root>'))
            with self.assertRaisesRegex(ValueError, 'version 不合规'):
                verify_installable_package(build(folder / 'badver.wotmod', {'res/a.bin': b'a'},
                                                 meta=b'<root><id>tank_workshop.Veh</id><version>beta</version></root>'))

    def test_shared_default_identity_is_rewritten_only_once(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            shared = build(folder / 'shared.wotmod', {'res/a.bin': b'a'},
                           meta=b'<root><id>tank_workshop.candidate</id><version>0.1</version><name>c</name></root>')
            result = normalize_package_identity(shared, 'Veh')
            self.assertTrue(result['rewritten'])
            self.assertEqual(result['id'], 'tank_workshop.Veh')
            self.assertEqual(verify_installable_package(shared)['meta_id'], 'tank_workshop.Veh')
            with zipfile.ZipFile(shared) as archive:
                self.assertEqual(archive.read('res/a.bin'), b'a')
                self.assertEqual(zip64_local_headers(shared), [])
            explicit = build(folder / 'explicit.wotmod', {'res/a.bin': b'a'})
            self.assertFalse(normalize_package_identity(explicit, 'Other')['rewritten'])
            self.assertEqual(verify_installable_package(explicit)['meta_id'], 'tank_workshop.Veh')


class DeliveryNativeTests(unittest.TestCase):
    def test_native_export_delivers_single_wotmod_and_hides_staging(self):
        import test_workshop_native_assembly as native_fixtures
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sources, scene, prefix = native_fixtures.NativeAssemblyTests().fixture(root)
            out = root / 'native'
            report = export_tap(scene, sources, 'ussr', 'Host', 'NewTank', out,
                                version='2.3.1.2', display_name='IS-7 180', level=10, vehicle_class='heavyTank')
            self.assertEqual(report['provider'], 'native_source')
            deliverable = out / 'NewTank.wotmod'
            self.assertEqual(sorted(item.name for item in out.iterdir()), sorted(['NewTank.wotmod', WORK_DIR, DEBUG_DIR]))
            self.assertEqual(Path(report['wotmod']['path']), deliverable)
            self.assertTrue(Path(report['delivery']['install']).is_file())
            self.assertEqual(report['delivery']['install_into'], '<客户端根>/mods/2.3.1.2')
            self.assertTrue((out / WORK_DIR / 'data' / 'native_manifest.json').is_file())
            self.assertEqual(report['vehicle_manifest'], WORK_DIR + '/data/native_manifest.json')
            self.assertFalse((out / 'data').exists())
            details = verify_installable_package(deliverable)
            self.assertEqual(details['meta_id'], 'tank_workshop.NewTank')
            self.assertEqual(details['zip64_local_headers'], [])
            self.assertTrue(any(name.endswith('NewTank.xml') for name in details['vehicle_definitions']))


class DeliveryConflictTests(unittest.TestCase):
    def test_overlapping_installed_package_is_merged_into_the_single_deliverable(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            client = root / 'client'
            source, prefix = fixtures.VehicleTests().fixture(client)
            seed = export_tap(tap_fixtures.TapTests().rig(1), source, 'uk', 'Host', 'SeedTap', root / 'seed', bind=False)
            mods = client / 'mods' / '2.3.1.2'
            mods.mkdir(parents=True)
            previous = mods / 'zz_Previous.wotmod'
            previous.write_bytes(Path(seed['wotmod']['path']).read_bytes())
            source = fixtures.ClientSources(client)
            self.assertIn(previous, [Path(item) for item in source.mods])
            out = root / 'SecondTap'
            report = export_tap(tap_fixtures.TapTests().rig(1), source, 'uk', 'Host', 'SecondTap', out, bind=False)
            self.assertEqual(report['package_path_conflicts'][0]['package'], str(previous.resolve()))
            deliverable = out / 'SecondTap.wotmod'
            self.assertEqual(sorted(item.name for item in out.iterdir()), sorted(['SecondTap.wotmod', WORK_DIR, DEBUG_DIR]))
            self.assertEqual(Path(report['wotmod']['path']), deliverable)
            self.assertTrue(report['delivery']['merged_with_installed'])
            self.assertEqual(report['delivery']['disable_before_install'], [str(previous.resolve())])
            self.assertIn(str(previous.resolve()), ' '.join(report['delivery']['install_steps']))
            standalone = Path(report['standalone_candidate']['path'])
            self.assertEqual(standalone.parent.name, 'data')
            self.assertTrue(standalone.is_relative_to(out / WORK_DIR))
            self.assertTrue(standalone.is_file())
            with zipfile.ZipFile(deliverable) as archive:
                names = archive.namelist()
                self.assertIn('res/' + prefix + 'SecondTap.xml', names)
                self.assertIn('res/' + prefix + 'SeedTap.xml', names)
                meta = archive.read('meta.xml').decode('utf-8')
                self.assertIn('<id>tank_workshop.SecondTap</id>', meta)
                self.assertIn('<name>SecondTap</name>', meta)
                self.assertNotIn('IS7 180', meta)
            self.assertEqual(zip64_local_headers(deliverable), [])
            self.assertTrue((out / WORK_DIR / 'compatibility' / 'integration_manifest.json').is_file())


if __name__ == '__main__':
    unittest.main()
