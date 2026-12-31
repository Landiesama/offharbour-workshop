import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tank_workshop.compatibility_check import (preflight_export,
    verify_delivery_compatibility, summary_text, scan_client_inventory, scan_package_paths)
from tests import test_workshop_vehicles as vehicle_fixtures


class CompatibilityCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sources, self.prefix = vehicle_fixtures.VehicleTests().fixture(self.root)
        self.mods = self.root / 'mods' / self.sources.version
        self.mods.mkdir(parents=True)

    def package(self, name, members=None, directory=None):
        directory = directory or self.mods
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / name
        with zipfile.ZipFile(path, 'w') as archive:
            for member, content in (members or {'res/gui/unique.txt': 'ok'}).items():
                archive.writestr(member, content)
        return path

    def report(self, candidate, disable=()):
        return {'wotmod': {'path': str(candidate)},
                'compatibility': {'installation': {'disable': [str(p) for p in disable]}}}

    def block(self, name='NewTank'):
        with self.assertRaisesRegex(ValueError, '导出前兼容性检查未通过') as raised:
            preflight_export(self.sources, 'uk', name)
        check = raised.exception.report
        self.assertEqual(check['status'], 'blocked')
        json.dumps(check)
        return check

    def test_no_mods_clean_and_summary(self):
        check = preflight_export(self.sources, 'uk', 'NewTank')
        self.assertEqual(check['status'], 'checked')
        self.assertEqual(check['package_count'], 0)
        self.assertIn('客户端：', summary_text(check))
        self.assertIn('版本：2.3.1.2', summary_text(check))
        json.dumps(check)

    def test_broken_zip_blocks_before_output(self):
        broken = self.mods / 'broken.wotmod'
        broken.write_bytes(b'not zip')
        check = self.block()
        self.assertTrue(check['errors'])
        self.assertFalse((self.root / 'output').exists())
        self.assertEqual(broken.read_bytes(), b'not zip')

    def test_effective_id_collision_all_nations(self):
        self.package('collision.wotmod', {'res/scripts/item_defs/vehicles/ussr/list.xml':
            '<root><A><id>91</id></A><B><id>91</id></B></root>'})
        check = self.block()
        self.assertTrue(any(c.get('severity') == 'error' and c['nation'] == 'ussr'
                            for c in check['id_conflicts']))

    def test_invalid_id_blocks(self):
        self.package('badid.wotmod', {'res/' + self.prefix + 'list.xml':
            '<root><Invalid><id>oops</id></Invalid></root>'})
        self.assertTrue(any(e.get('kind') == 'id' for e in self.block()['errors']))

    def test_existing_name_blocks(self):
        self.assertTrue(any(e.get('kind') == 'existing_vehicle' for e in self.block('Host')['errors']))

    def test_refresh_added_mod_case_insensitive_and_version_scoped(self):
        self.assertEqual(self.sources.mods, [])
        added = self.package('added.WOTMOD')
        other = self.root / 'mods' / '9.9'
        self.package('bad.wotmod', directory=other).write_bytes(b'bad')
        check = preflight_export(self.sources, 'uk', 'NewTank')
        self.assertEqual(self.sources.mods, [added])
        self.assertEqual(check['package_count'], 1)
        self.assertEqual(check['version'], '2.3.1.2')

    def test_registry_overlap_deferred_then_final_excludes_absorbed(self):
        member = 'res/' + self.prefix + 'list.xml'
        xml = '<root><Added><id>11</id></Added></root>'
        first = self.package('one.wotmod', {member: xml})
        second = self.package('two.wotmod', {member: xml})
        check = preflight_export(self.sources, 'uk', 'NewTank')
        self.assertEqual(check['status'], 'checked')
        self.assertEqual(check['existing_resource_conflicts']['count'], 1)
        candidate = self.package('merged.wotmod', {member: xml}, self.root / 'out')
        original_mods = list(self.sources.mods)
        original_bytes = [p.read_bytes() for p in original_mods]
        final = verify_delivery_compatibility(self.report(candidate, [first, second]), self.sources)
        self.assertEqual(final['status'], 'ready', final)
        self.assertEqual(final['package_count'], 1)
        self.assertEqual(self.sources.mods, original_mods)
        self.assertEqual([p.read_bytes() for p in original_mods], original_bytes)
        self.assertIn(str(candidate), summary_text(final))
        self.assertIn(str(first), summary_text(final))
        self.assertIn('先备份并移出', final['rule'])
        json.dumps(final)

    def test_final_remaining_resource_collision_blocks(self):
        self.package('old.wotmod')
        preflight_export(self.sources, 'uk', 'NewTank')
        candidate = self.package('candidate.wotmod', directory=self.root / 'out')
        final = verify_delivery_compatibility(self.report(candidate), self.sources)
        self.assertEqual(final['status'], 'blocked')
        self.assertTrue(final['resource_conflicts'])

    def test_startup_inventory_snapshot_is_reused_and_invalidated_on_package_change(self):
        pkg=self.package('startup.wotmod',{'res/gui/startup.txt':'v1'})
        snapshot=scan_client_inventory(self.sources)
        self.sources.compatibility_inventory=snapshot
        with patch('tank_workshop.compatibility_check.scan_installed_ids',side_effect=AssertionError('should reuse snapshot')), \
             patch('tank_workshop.compatibility_check.scan_package_paths',side_effect=AssertionError('should reuse snapshot')):
            check=preflight_export(self.sources,'uk','NewTank')
        self.assertEqual(check['package_count'],1)
        pkg.write_bytes(pkg.read_bytes()+b'changed')
        with patch('tank_workshop.compatibility_check.scan_package_paths',wraps=scan_package_paths) as scan:
            preflight_export(self.sources,'uk','NewTank')
        self.assertTrue(scan.called)

    def test_cyber_watermark_package_is_scanned_and_force_merged(self):
        from tank_workshop.delivery import prepare_compatible_delivery
        from tank_workshop.watermark import CYBER_WATERMARK
        marked=self.package('old_tank.wotmod',{'res/gui/old_tank.dat':'old'})
        with zipfile.ZipFile(marked,'a') as archive:
            archive.writestr('meta.xml',('<root><description>'+CYBER_WATERMARK+'</description></root>').encode())
        legacy=self.package('legacy_tank.wotmod',{'res/scripts/item_defs/vehicles/france/LegacyTank.xml':'legacy'})
        with zipfile.ZipFile(legacy,'a') as archive:
            archive.writestr('meta.xml',b'<root><id>tank_workshop.LegacyTank</id><name>LegacyTank</name></root>')
        self.sources.mods=[marked,legacy]
        inventory=scan_client_inventory(self.sources)
        detected={item['path']:item['kind'] for item in inventory['watermarked_packages']}
        self.assertEqual(detected[str(marked.resolve())],'cyber_watermark')
        self.assertEqual(detected[str(legacy.resolve())],'legacy_workshop_tank')
        candidate=self.package('new_tank.wotmod',{'res/gui/new_tank.dat':'new'},directory=self.root/'candidate')
        report={'wotmod':{'path':str(candidate),'sha256':'candidate'}}
        delivery_root=Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(delivery_root,ignore_errors=True))
        prepare_compatible_delivery(report,self.sources,delivery_root,name='NewTank')
        self.assertEqual(report['package_path_conflicts'],[])
        from tank_workshop.watermark import package_components
        expected=report['compatibility']['composition']
        self.assertEqual(set(expected),{'old_tank','legacy_tank','NewTank'})
        self.assertEqual(report['compatibility']['combined_filename'],'+'.join(expected)+'.wotmod')
        self.assertEqual(package_components(report['wotmod']['path']),expected)
        self.assertEqual({item['path'] for item in report['compatibility']['watermarked_packages']},
                         {str(marked.resolve()),str(legacy.resolve())})
        with zipfile.ZipFile(report['wotmod']['path']) as archive:
            self.assertEqual(archive.read('res/gui/old_tank.dat'),b'old')
            self.assertEqual(archive.read('res/gui/new_tank.dat'),b'new')
            self.assertEqual(archive.read('res/scripts/item_defs/vehicles/france/LegacyTank.xml'),b'legacy')
            self.assertIn(CYBER_WATERMARK,archive.read('meta.xml').decode('utf-8'))

    def test_loose_override_is_included_in_compatible_delivery(self):
        from tank_workshop.delivery import prepare_compatible_delivery
        candidate=self.package('candidate.wotmod',{'res/gui/unique.txt':'candidate'},directory=self.root/'out')
        loose=self.sources.loose/'gui/unique.txt';loose.parent.mkdir(parents=True,exist_ok=True);loose.write_text('active loose')
        report={'wotmod':{'path':str(candidate),'sha256':'candidate'}}
        delivery_root=Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(delivery_root,ignore_errors=True))
        prepare_compatible_delivery(report,self.sources,delivery_root,name='NewTank')
        final=verify_delivery_compatibility(report,self.sources)
        self.assertEqual(final['status'],'ready',final)
        self.assertEqual(report['compatibility']['loose_overrides'][0]['action'],'preserve_runtime_loose_precedence')
        self.assertEqual(final['loose_resources'][0]['status'],'identical')

    def test_final_loose_override_blocks_unintegrated_delivery(self):
        candidate = self.package('candidate.wotmod', directory=self.root / 'out')
        loose = self.sources.loose / 'gui' / 'unique.txt'
        loose.parent.mkdir(parents=True)
        loose.write_text('overrides')
        final = verify_delivery_compatibility(self.report(candidate), self.sources)
        self.assertEqual(final['status'], 'blocked')
        self.assertTrue(any(e.get('kind') == 'loose_override' for e in final['errors']))

    def test_final_invalid_id_and_broken_zip_block(self):
        candidate = self.package('candidate.wotmod', {'res/' + self.prefix + 'list.xml':
            '<root><A><id>8</id></A><B><id>8</id></B></root>'}, self.root / 'out')
        self.assertEqual(verify_delivery_compatibility(self.report(candidate), self.sources)['status'], 'blocked')
        candidate.write_bytes(b'bad zip')
        self.assertEqual(verify_delivery_compatibility(self.report(candidate), self.sources)['status'], 'blocked')

    def test_simple_sources_and_no_real_client_root(self):
        candidate = self.package('candidate.wotmod', directory=self.root / 'out')
        sources = SimpleNamespace(mods=[], scripts=self.sources.scripts)
        original_resolve = Path.resolve
        def guarded(path, *args, **kwargs):
            self.assertFalse(str(path).upper().startswith('H:'))
            return original_resolve(path, *args, **kwargs)
        with patch.object(Path, 'resolve', guarded):
            self.assertEqual(preflight_export(sources, 'uk', 'NewTank')['status'], 'checked')
            final = verify_delivery_compatibility(self.report(candidate), sources)
        self.assertEqual(final['status'], 'ready')
        self.assertIsNone(final['client_root'])
        self.assertEqual(sources.mods, [])

    def test_delivery_disable_fallback(self):
        old = self.package('old.wotmod')
        preflight_export(self.sources, 'uk', 'NewTank')
        candidate = self.package('candidate.wotmod', directory=self.root / 'out')
        report = {'wotmod': {'path': str(candidate)},
                  'delivery': {'disable_before_install': [str(old)]}}
        self.assertEqual(verify_delivery_compatibility(report, self.sources)['status'], 'ready')

    def test_nested_disabled_package_explicitly_reports_scanner_limitation(self):
        old = self.package('old.wotmod', directory=self.mods / 'nested')
        candidate = self.package('candidate.wotmod', directory=self.root / 'out')
        final = verify_delivery_compatibility(self.report(candidate, [old]), self.sources)
        self.assertEqual(final['status'], 'blocked')
        self.assertTrue(any(e.get('kind') == 'nested_exclusion' for e in final['errors']))

    def test_scan_exception_fail_closed(self):
        with patch('tank_workshop.compatibility_check.scan_installed_ids', side_effect=OSError('scan failed')):
            self.assertTrue(any(e.get('kind') == 'id_scan' for e in self.block()['errors']))


if __name__ == '__main__':
    unittest.main()
