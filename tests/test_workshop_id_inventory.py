import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch
import xml.etree.ElementTree as ET

from tank_workshop.id_inventory import KINDS, SCHEMA, scan_installed_ids
from tank_workshop.vehicles import ClientSources


PREFIX = 'scripts/item_defs/vehicles/'


def listing(**entries):
    return '<root>' + ''.join(f'<{name}><id>{value}</id></{name}>' for name, value in entries.items()) + '</root>'


def components(**entries):
    return '<root><ids>' + ''.join(f'<{name}>{value}</{name}>' for name, value in entries.items()) + '</ids></root>'


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.packages = self.root / 'res' / 'packages'
        self.packages.mkdir(parents=True)
        self.archive(self.packages / 'scripts.pkg', {'ussr/list.xml': listing(IS7=100)})
        self.mods = self.root / 'mods' / '2.3.1.2'
        self.mods.mkdir(parents=True)
        self.loose = self.root / 'res_mods' / '2.3.1.2'

    def archive(self, path, data, prefix=''):
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, 'w') as z:
            for rel, xml in data.items():
                z.writestr(prefix + PREFIX + rel, xml)

    def loose_file(self, root, rel, xml):
        path = root / PREFIX / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(xml, encoding='utf-8')

    def scan(self, nations=None):
        return scan_installed_ids(ClientSources(self.root), nations)

    def test_shadowed_name_reserves_all_ids_and_identical_overlays_are_copies(self):
        self.archive(self.mods / 'tap.wotmod', {'ussr/list.xml': listing(IS7=180, TAP=200)}, 'res/')
        self.loose_file(self.loose, 'ussr/list.xml', listing(IS7=180, TAP=200))
        report = self.scan(['ussr'])
        self.assertEqual(report['occupied']['ussr']['vehicle'], [100, 180, 200])
        self.assertEqual(len(report['records']), 5)
        self.assertEqual(len(report['conflicts']), 1)
        conflict = report['conflicts'][0]
        self.assertEqual((conflict['type'], conflict['name'], conflict['ids']), ('shadowed_name_id', 'IS7', [100, 180]))
        self.assertEqual(conflict['severity'], 'warning')
        self.assertEqual(report['schema'], SCHEMA)
        self.assertEqual(report['errors'], [])
        self.assertEqual(report, json.loads(json.dumps(report)))
        self.assertEqual(report, self.scan(['ussr']))

    def test_mod_base_collision_and_independent_nation_and_kind_namespaces(self):
        self.archive(self.mods / 'tap.wotmod', {'ussr/list.xml': listing(TAP=100),
                     'uk/list.xml': listing(British=100), 'ussr/components/guns.xml': components(Gun=100)}, 'res/')
        report = self.scan(['ussr', 'uk'])
        self.assertEqual(len(report['conflicts']), 1)
        c = report['conflicts'][0]
        self.assertEqual((c['type'], c['kind'], c['id'], c['names']), ('id_collision', 'vehicle', 100, ['IS7', 'TAP']))
        self.assertTrue(c['effective'])
        self.assertEqual(c['severity'], 'error')
        self.assertEqual(len(c['records']), 2)
        self.assertEqual(report['occupied']['uk']['vehicle'], [100])
        self.assertEqual(report['occupied']['ussr']['guns'], [100])

    def test_shadow_collision_warns_but_still_reserves_old_id(self):
        self.archive(self.mods / 'tap.wotmod', {'ussr/list.xml': listing(IS7=180, TAP=100)}, 'res/')
        report = self.scan('ussr')
        collision = next(c for c in report['conflicts'] if c['type'] == 'id_collision')
        self.assertFalse(collision['effective'])
        self.assertEqual(collision['severity'], 'warning')
        self.assertEqual(report['occupied']['ussr']['vehicle'], [100, 180])

    def test_enabled_extension_namespaces_disabled_and_stashed_scripts(self):
        enabled = self.loose / 'nested' / 'feature'
        enabled.mkdir(parents=True)
        (enabled / 'extension.xml').write_text('<root xmlns="urn:ext"><FeatureName>TAP</FeatureName><IsEnabled>true</IsEnabled></root>')
        self.loose_file(enabled, 'ussr/components/chassis.xml', '<root xmlns="urn:def" xmlns:delete="urn:delete"><ids><Chassis delete:flag="false">42</Chassis></ids></root>')
        disabled = self.loose / 'disabled'
        disabled.mkdir(parents=True)
        (disabled / 'extension.xml').write_text('<root><FeatureName>off</FeatureName><IsEnabled>false</IsEnabled></root>')
        self.loose_file(disabled, 'ussr/list.xml', listing(Disabled=333))
        nested = disabled / 'child'
        nested.mkdir()
        (nested / 'extension.xml').write_text('<root><FeatureName>child</FeatureName><IsEnabled>true</IsEnabled></root>')
        self.loose_file(nested, 'ussr/list.xml', listing(AlsoDisabled=334))
        self.loose_file(self.loose / 'stash', 'ussr/list.xml', listing(Stashed=999))
        self.loose_file(self.loose, 'ussr/components/engines.xml', components(Engine=43))
        report = self.scan(['ussr'])
        self.assertEqual(report['occupied']['ussr']['vehicle'], [100])
        self.assertEqual(report['occupied']['ussr']['chassis'], [42])
        record = next(r for r in report['records'] if r['name'] == 'Chassis')
        self.assertEqual((record['source_type'], record['feature']), ('extension', 'TAP'))
        self.assertEqual(record['rel'], PREFIX + 'ussr/components/chassis.xml')
        self.assertEqual(report['occupied']['ussr']['engines'], [43])

    def test_invalid_xml_zip_and_ids_are_reported(self):
        self.archive(self.mods / 'badxml.wotmod', {'ussr/components/guns.xml': '<root>'}, 'res/')
        (self.mods / 'badzip.wotmod').write_bytes(b'not zip')
        self.loose_file(self.loose, 'ussr/components/radios.xml', components(Bad='oops', Negative=-1, Valid=7))
        report = self.scan(['ussr'])
        self.assertEqual(sorted(e['kind'] for e in report['errors']), ['archive', 'id', 'id', 'xml'])
        self.assertTrue(all(e['path'] and e['message'] for e in report['errors']))
        self.assertEqual(report['occupied']['ussr']['radios'], [7])

    def test_shell_flat_and_component_ids_all_kinds_and_all_base_layers(self):
        data = {'ussr/components/shells.xml': '<root><AP><id>55</id></AP><HE><id>56</id></HE></root>'}
        for i, kind in enumerate(KINDS[1:]):
            if kind != 'shells':
                data['ussr/components/' + kind + '.xml'] = components(**{kind + '_name': i + 1})
        self.archive(self.packages / 'additional.pkg', data, 'res/')
        self.archive(self.packages / 'duplicate.pkg', {'ussr/list.xml': listing(IS7=101)})
        report = self.scan(['ussr'])
        self.assertEqual(report['occupied']['ussr']['shells'], [55, 56])
        self.assertEqual(report['occupied']['ussr']['vehicle'], [100, 101])
        self.assertTrue(all(report['occupied']['ussr'][kind] for kind in KINDS))
        self.assertEqual(len([r for r in report['records'] if r['name'] == 'IS7']), 2)

    def test_nested_mods_prefixes_version_boundary_and_top_level_exclusion(self):
        self.archive(self.mods / 'own.wotmod', {'ussr/list.xml': listing(Own=777)}, 'res/')
        self.archive(self.mods / 'nested' / 'feature.wotmod', {'ussr/list.xml': listing(Nested=888)}, 'additional/package/res/')
        self.archive(self.root / 'mods' / '1.0.0' / 'old.wotmod', {'ussr/list.xml': listing(Old=999)}, 'res/')
        (self.mods / 'broken.wotmod.bak').write_bytes(b'not zip')
        sources = ClientSources(self.root)
        sources.mods = []
        report = scan_installed_ids(sources, ['ussr'])
        self.assertEqual(report['occupied']['ussr']['vehicle'], [100, 888])
        self.assertEqual(report['errors'], [])

    def test_packed_parser_item_defs_mode_and_archive_open_once(self):
        self.archive(self.mods / 'packed.wotmod', {'ussr/list.xml': 'packed'}, 'res/')
        from tank_workshop.native import parse_xml
        calls = []
        def parse(raw, item_defs=False):
            calls.append(item_defs)
            return ET.fromstring(listing(Packed=12)) if raw == b'packed' else parse_xml(raw, item_defs=item_defs)
        original = zipfile.ZipFile
        opened = []
        def opening(path, *args, **kwargs):
            opened.append(str(path))
            return original(path, *args, **kwargs)
        with patch('tank_workshop.id_inventory.parse_xml', side_effect=parse), patch('tank_workshop.id_inventory.zipfile.ZipFile', side_effect=opening):
            report = self.scan(['ussr'])
        self.assertTrue(all(calls))
        self.assertEqual(len(opened), len(set(opened)))
        self.assertEqual(report['occupied']['ussr']['vehicle'], [12, 100])


if __name__ == '__main__':
    unittest.main()
