"""Native references, registry stability, and no geometry export regression tests."""
import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

from tank_workshop.component_library import list_vehicle_parts
from tank_workshop.native_assembly import export_native_vehicle, _signature
from tank_workshop.vehicles import ClientSources


class NativeAssemblyTests(unittest.TestCase):
    def fixture(self, root, inline=False):
        prefix = 'scripts/item_defs/vehicles/ussr/'
        packages = root / 'res' / 'packages'
        packages.mkdir(parents=True)
        def models(name):
            return '<models><undamaged>vehicles/russian/' + name + '.model</undamaged></models>'
        host = ('<root><hull><maxHealth>2400</maxHealth>' + models('Hull') +
                '<armor><front>150</front></armor></hull><engines><Engine>shared</Engine></engines>'
                '<radios><Radio>shared</Radio></radios><chassis><Chassis_Host>' + models('Chassis') +
                '<hullPosition>0 1 0</hullPosition></Chassis_Host></chassis>'
                '<turrets0><Turret_Host>' + models('Turret') +
                '<gunPosition>0 0.7 1.2</gunPosition><guns><Gun_Host>shared'
                '<pitchLimits><min>-6</min><max>18</max><custom>host</custom></pitchLimits>'
                '</Gun_Host></guns></Turret_Host></turrets0><physics><detailed><chassis>'
                '<Chassis_Host><grounds>4</grounds></Chassis_Host>'
                '</chassis></detailed></physics></root>')
        override = models('InlineGun') if inline else ''
        donor = ('<root><turrets0><Turret_Donor><gunPosition>0 9 9</gunPosition><guns>'
                 '<_180mm_B_1_P>shared<reloadTime>35</reloadTime>' + override +
                 '</_180mm_B_1_P></guns></Turret_Donor></turrets0></root>')
        guns = ('<root><ids><Gun_Host>3</Gun_Host><_180mm_B_1_P>4</_180mm_B_1_P></ids>'
                '<shared><Gun_Host>' + models('HostGun') + '<shots><HostShell/></shots></Gun_Host>'
                '<_180mm_B_1_P>' + models('DonorGun') +
                '<shots><HE><piercingPower>102</piercingPower></HE><AP/></shots>'
                '<sound>Obj261Sound</sound><effects>Obj261Effects</effects>'
                '<pitchLimits><min>-5</min><max>60</max></pitchLimits>'
                '</_180mm_B_1_P></shared></root>')
        data = {
            prefix + 'list.xml': '<root><Host><id>10</id><level>10</level>'
                '<tags>heavyTank HD collectorVehicle</tags><notInShop>true</notInShop></Host>'
                '<Donor><id>11</id><level>10</level><tags>SPG HD</tags></Donor></root>',
            prefix + 'Host.xml': host,
            prefix + 'Donor.xml': donor,
            prefix + 'components/chassis.xml': '<root><ids><Chassis_Host>1</Chassis_Host></ids><shared/></root>',
            prefix + 'components/turrets.xml': '<root><ids><Turret_Host>2</Turret_Host></ids><shared/></root>',
            prefix + 'components/guns.xml': guns,
            prefix + 'components/shells.xml': '<root><HostShell><id>20</id></HostShell>'
                '<HE><id>21</id></HE><AP><id>22</id></AP></root>',
        }
        for name in ('Hull', 'Chassis', 'Turret', 'HostGun', 'DonorGun', 'InlineGun'):
            base = 'vehicles/russian/' + name
            data[base + '.model'] = '<root><nodefullVisual>' + base + '</nodefullVisual></root>'
            data[base + '.visual_processed'] = '<root><renderSet><Texture>vehicles/russian/shared.dds</Texture></renderSet></root>'
            data[base + '.primitives_processed'] = b'native opaque primitives'
        data['vehicles/russian/shared.dds'] = b'native opaque texture'
        with zipfile.ZipFile(packages / 'scripts.pkg', 'w') as archive:
            for rel, raw in data.items():
                archive.writestr(rel, raw)
        sources = ClientSources(root)
        parts = [p for p in list_vehicle_parts(sources, 'ussr', 'Host') if p['role'] != 'gun']
        parts += [p for p in list_vehicle_parts(sources, 'ussr', 'Donor') if p['role'] == 'gun']
        scene = SimpleNamespace(settings={'native_parts': parts}, nodes={})
        return sources, scene, prefix

    def export(self, sources, scene, output, **options):
        return export_native_vehicle(scene, sources, 'ussr', 'Host', 'NewTank', output,
                                     display_name='IS-7 180', level=10, vehicle_class='heavyTank', **options)

    def xml(self, output, prefix, file):
        return ET.parse(output / 'staging' / 'res' / (prefix + file)).getroot()

    def test_editor_pitch_limits_override_native_host_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, prefix = self.fixture(Path(tmp))
            scene.settings['gun_pitch_limits'] = {'min_pitch': -11.5, 'max_pitch': 23.0}
            report = self.export(sources, scene, Path(tmp) / 'out')
            gun = self.xml(Path(tmp) / 'out', prefix, 'NewTank.xml').find('turrets0')[0].find('guns')[0]
            self.assertEqual(float(gun.findtext('pitchLimits/min')), -23.0)
            self.assertEqual(float(gun.findtext('pitchLimits/max')), 11.5)
            self.assertEqual(gun.findtext('pitchLimits/custom'), 'host')
            self.assertEqual(report['pitch_limits']['min_pitch'], -11.5)
            self.assertEqual(report['pitch_limits']['max_pitch'], 23.0)
            self.assertEqual(report['pitch_limits']['wot_min_pitch'], -23.0)
            self.assertEqual(report['pitch_limits']['wot_max_pitch'], 11.5)

    def test_editor_yaw_limits_are_written_on_installed_native_gun(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, prefix = self.fixture(Path(tmp))
            scene.settings['turret_limits'] = {'yaw_min': -11.5, 'yaw_max': 23.0}
            report = self.export(sources, scene, Path(tmp) / 'out')
            with zipfile.ZipFile(report['package']['path']) as archive:
                vehicle = ET.fromstring(archive.read('res/' + prefix + 'NewTank.xml'))
                guns = ET.fromstring(archive.read('res/' + prefix + 'components/guns.xml'))
            gun = vehicle.find('turrets0/*/guns/*')
            self.assertEqual(gun.findtext('turretYawLimits'), '-11.5 23')
            self.assertIsNone(guns.find('shared/' + gun.tag + '/turretYawLimits'))
            self.assertFalse(report['turret_yaw_limits']['full_rotation'])

    def test_shared_gun_complete_reference_and_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, prefix = self.fixture(Path(tmp))
            output = Path(tmp) / 'output'
            report = self.export(sources, scene, output)
            vehicle = self.xml(output, prefix, 'NewTank.xml')
            self.assertEqual(vehicle.findtext('hull/maxHealth'), '2400')
            self.assertEqual(vehicle.findtext('engines/Engine'), 'shared')
            self.assertEqual(vehicle.findtext('radios/Radio'), 'shared')
            turret = vehicle.find('turrets0')[0]
            self.assertNotEqual(turret.tag, 'Turret_Host')
            self.assertEqual(turret.findtext('gunPosition'), '0 0.7 1.2')
            self.assertEqual(len(turret.find('guns')), 1)
            gun = turret.find('guns')[0]
            self.assertEqual(gun.tag, '_180mm_B_1_P')
            self.assertEqual(gun.text, 'shared')
            self.assertEqual(gun.findtext('reloadTime'), '35')
            self.assertEqual(gun.findtext('pitchLimits/max'), '18')
            reg = self.xml(output, prefix, 'components/guns.xml')
            self.assertEqual(reg.findtext('shared/_180mm_B_1_P/sound'), 'Obj261Sound')
            self.assertIsNotNone(reg.find('shared/_180mm_B_1_P/shots/HE'))
            listing = self.xml(output, prefix, 'list.xml')
            self.assertIn('collectorVehicle', listing.findtext('Host/tags'))
            self.assertNotIn('collectorVehicle', listing.findtext('NewTank/tags'))
            self.assertIsNone(listing.find('NewTank/notInShop'))
            self.assertEqual(listing.findtext('NewTank/price'), '1000')
            self.assertEqual(len(listing.find('NewTank/price')), 0)
            self.assertEqual(report['mode'], 'wotmod_only')
            self.assertEqual(report['pyc'], [])
            self.assertFalse(report['game_tested'])
            self.assertEqual(len(report['files']), 6)
            self.assertTrue(report['dependencies'])
            self.assertTrue(all(d['exists'] and d['origin'] for d in report['dependencies']))
            with zipfile.ZipFile(report['wotmod']['path']) as archive:
                files = [n for n in archive.namelist() if not n.endswith('/') and n != 'meta.xml']
                self.assertEqual(len(files), 6)
                self.assertTrue(all(n.startswith('res/scripts/item_defs/') for n in files))
            self.assertEqual(report['wotmod']['sha256'], hashlib.sha256(Path(report['wotmod']['path']).read_bytes()).hexdigest())
            manifest = json.loads((output / 'native_manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(manifest['gun']['model'], 'vehicles/russian/DonorGun.model')

    def test_inline_model_override_wins_over_shared_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, prefix = self.fixture(Path(tmp), inline=True)
            report = self.export(sources, scene, Path(tmp) / 'out')
            self.assertEqual(report['gun']['model'], 'vehicles/russian/InlineGun.model')
            paths = {d['path'] for d in report['dependencies']}
            self.assertIn('vehicles/russian/InlineGun.model', paths)
            self.assertNotIn('vehicles/russian/DonorGun.model', paths)
            gun = self.xml(Path(tmp) / 'out', prefix, 'NewTank.xml').find('turrets0')[0].find('guns')[0]
            self.assertEqual(gun.findtext('models/undamaged'), 'vehicles/russian/InlineGun.model')

    def test_existing_entries_and_input_archive_stay_exact(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, prefix = self.fixture(Path(tmp))
            before = sources.scripts.read_bytes()
            output = Path(tmp) / 'out'
            self.export(sources, scene, output)
            self.assertEqual(before, sources.scripts.read_bytes())
            for file in ('list.xml', 'components/chassis.xml', 'components/turrets.xml', 'components/guns.xml'):
                original = sources.xml(prefix + file, True)
                current = self.xml(output, prefix, file)
                for section in original:
                    if file == 'list.xml':
                        self.assertEqual(_signature(section), _signature(current.find(section.tag)))
                    else:
                        for entry in section:
                            self.assertEqual(_signature(entry), _signature(current.find(section.tag + '/' + entry.tag)))
            self.assertEqual(_signature(sources.xml(prefix + 'components/guns.xml', True)),
                             _signature(self.xml(output, prefix, 'components/guns.xml')))

    def test_pitch_policy_donor_and_explicit_health(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, prefix = self.fixture(Path(tmp))
            scene.settings['native_pitch_policy'] = 'donor'
            output = Path(tmp) / 'out'
            self.export(sources, scene, output, health=2500)
            root = self.xml(output, prefix, 'NewTank.xml')
            gun = root.find('turrets0')[0].find('guns')[0]
            self.assertIsNone(gun.find('pitchLimits'))
            self.assertEqual(root.findtext('hull/maxHealth'), '2500')

    def test_bad_policy_rejected_without_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, _ = self.fixture(Path(tmp))
            scene.settings['native_pitch_policy'] = 'auto'
            with self.assertRaisesRegex(ValueError, 'pitch_policy'):
                self.export(sources, scene, Path(tmp) / 'out')
            self.assertFalse((Path(tmp) / 'out').exists())

    def test_cross_nation_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, _ = self.fixture(Path(tmp))
            scene.settings['native_parts'][-1]['nation'] = 'germany'
            with self.assertRaisesRegex(ValueError, '同国'):
                self.export(sources, scene, Path(tmp) / 'out')
            self.assertFalse((Path(tmp) / 'out').exists())

    def test_non_host_body_and_forged_model_or_origin_rejected(self):
        for field, value in (('vehicle', 'Donor'), ('model', 'vehicles/russian/DonorGun.model'), ('origin', 'forged.xml')):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as tmp:
                sources, scene, _ = self.fixture(Path(tmp))
                scene.settings['native_parts'][0][field] = value
                with self.assertRaises(ValueError):
                    self.export(sources, scene, Path(tmp) / 'out')

    def test_missing_gun_and_duplicate_roles_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, _ = self.fixture(Path(tmp))
            scene.settings['native_parts'].pop()
            with self.assertRaises(ValueError):
                self.export(sources, scene, Path(tmp) / 'out')
            scene.settings['native_parts'].append(copy.deepcopy(scene.settings['native_parts'][0]))
            with self.assertRaises(ValueError):
                self.export(sources, scene, Path(tmp) / 'out')

    def test_static_geometry_writers_are_never_called(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, _ = self.fixture(Path(tmp))
            with patch('tank_workshop.exporter.build_static_primitives', side_effect=AssertionError('geometry writer called')), \
                 patch('tank_workshop.exporter.make_model', side_effect=AssertionError('model writer called')), \
                 patch('tank_workshop.exporter.export_scene_candidate', side_effect=AssertionError('scene writer called')), \
                 patch('tank_workshop.assembly_export._write_model', side_effect=AssertionError('assembly writer called')):
                self.export(sources, scene, Path(tmp) / 'out')

    def test_multi_main_and_secondary_rejected(self):
        for nodes in ({'a': SimpleNamespace(role='gun', settings={}), 'b': SimpleNamespace(role='gun', settings={})},
                      {'a': SimpleNamespace(role='gun', settings={'weapon': {'control': 'secondary'}})}):
            with tempfile.TemporaryDirectory() as tmp:
                sources, scene, _ = self.fixture(Path(tmp))
                scene.nodes = nodes
                with self.assertRaisesRegex(ValueError, 'single main'):
                    self.export(sources, scene, Path(tmp) / 'out')

    def test_donor_root_gun_is_not_a_turret_gun(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, prefix = self.fixture(Path(tmp))
            original_xml = sources.xml
            def donor_root_only(path, merged=False):
                root = original_xml(path, merged)
                if path == prefix + 'Donor.xml':
                    guns = copy.deepcopy(root.find('turrets0')[0].find('guns'))
                    root.remove(root.find('turrets0'))
                    root.append(guns)
                return root
            with patch.object(sources, 'xml', side_effect=donor_root_only):
                with self.assertRaisesRegex(ValueError, 'turrets0'):
                    self.export(sources, scene, Path(tmp) / 'out')
            self.assertFalse((Path(tmp) / 'out').exists())

    def test_missing_shared_gun_definition_or_id_rejected(self):
        for section in ('shared', 'ids'):
            with self.subTest(section=section), tempfile.TemporaryDirectory() as tmp:
                sources, scene, prefix = self.fixture(Path(tmp))
                original_xml = sources.xml
                def missing_entry(path, merged=False):
                    root = original_xml(path, merged)
                    if path == prefix + 'components/guns.xml':
                        parent = root.find(section)
                        parent.remove(parent.find('_180mm_B_1_P'))
                    return root
                with patch.object(sources, 'xml', side_effect=missing_entry):
                    with self.assertRaises(ValueError):
                        self.export(sources, scene, Path(tmp) / 'out')
                self.assertFalse((Path(tmp) / 'out').exists())

    def test_strict_signatures_detect_clone_corruption(self):
        from tank_workshop.vehicles import clone_host
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, _ = self.fixture(Path(tmp))
            def corrupt_clone(*args, **kwargs):
                result = clone_host(*args, **kwargs)
                result['registries']['guns'].find('shared/_180mm_B_1_P/sound').text = 'changed'
                return result
            with patch('tank_workshop.native_assembly.clone_host', side_effect=corrupt_clone):
                with self.assertRaisesRegex(ValueError, '原组件登记'):
                    self.export(sources, scene, Path(tmp) / 'out')
            self.assertFalse((Path(tmp) / 'out').exists())

    def test_host_modules_and_new_identifiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, prefix = self.fixture(Path(tmp))
            original = sources.xml(prefix + 'Host.xml')
            output = Path(tmp) / 'out'
            report = self.export(sources, scene, output)
            new = self.xml(output, prefix, 'NewTank.xml')
            for tag in ('hull', 'engines', 'radios'):
                self.assertEqual(_signature(original.find(tag)), _signature(new.find(tag)))
            self.assertNotIn(report['vehicle_id'], (10, 11))
            self.assertEqual(len(set(report['component_ids'].values())), 2)
            self.assertTrue(set(report['component_ids'].values()).isdisjoint({1, 2, 3, 4}))
            self.assertEqual(len(report['source_definitions']), 7)
            self.assertTrue(all(d['origin'] == 'res/packages/scripts.pkg' for d in report['source_definitions']))

    def test_existing_output_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, _ = self.fixture(Path(tmp))
            output = Path(tmp) / 'out'
            output.mkdir()
            with self.assertRaises(ValueError):
                self.export(sources, scene, output)
            self.assertEqual(list(output.iterdir()), [])

    def test_missing_referenced_shell_rejected_before_output(self):
        for inline in (False, True):
            with self.subTest(inline=inline), tempfile.TemporaryDirectory() as tmp:
                sources, scene, prefix = self.fixture(Path(tmp))
                original_xml = sources.xml
                def missing_shell(path, merged=False):
                    root = original_xml(path, merged)
                    if inline and path == prefix + 'Donor.xml':
                        shots = ET.SubElement(root.find('turrets0')[0].find('guns')[0], 'shots')
                        ET.SubElement(shots, 'MissingInlineShell')
                    elif not inline and path == prefix + 'components/shells.xml':
                        root.remove(root.find('AP'))
                    return root
                with patch.object(sources, 'xml', side_effect=missing_shell):
                    with self.assertRaisesRegex(ValueError, 'shots|弹药|炮弹|shell'):
                        self.export(sources, scene, Path(tmp) / 'out')
                self.assertFalse((Path(tmp) / 'out').exists())

    def test_shadowed_shells_merge_base_and_preserve_current_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sources, scene, prefix = self.fixture(root)
            mods = root / 'mods' / sources.version
            mods.mkdir(parents=True)
            overlay_shells = ('<root><HE><id>21</id><damage>999</damage></HE>'
                              '<AddonShell><id>23</id></AddonShell></root>')
            overlay_guns = ('<root><ids><AddonGun>5</AddonGun></ids><shared>'
                            '<AddonGun><shots><AddonShell/></shots></AddonGun></shared></root>')
            with zipfile.ZipFile(mods / 'highest.wotmod', 'w') as archive:
                archive.writestr('res/' + prefix + 'components/shells.xml', overlay_shells)
                archive.writestr('res/' + prefix + 'components/guns.xml', overlay_guns)
            sources = ClientSources(root)
            output = root / 'out'
            report = self.export(sources, scene, output)
            merged = self.xml(output, prefix, 'components/shells.xml')
            self.assertEqual([entry.tag for entry in merged], ['HE', 'AddonShell', 'HostShell', 'AP'])
            for original in ET.fromstring(overlay_shells):
                self.assertEqual(_signature(original), _signature(merged.find(original.tag)))
            self.assertEqual(merged.findtext('HostShell/id'), '20')
            self.assertEqual(merged.findtext('AP/id'), '22')
            self.assertEqual(report['shells']['count'], 4)
            self.assertTrue(report['shells']['merged_same_nation'])
            guns = self.xml(output, prefix, 'components/guns.xml')
            self.assertIsNotNone(guns.find('shared/Gun_Host/shots/HostShell'))
            self.assertIsNotNone(guns.find('shared/AddonGun/shots/AddonShell'))
            self.assertEqual(_signature(sources.xml(prefix + 'components/shells.xml', True)),
                             _signature(merged))

    def test_missing_dependency_fails_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources, scene, _ = self.fixture(Path(tmp))
            original = sources.read
            def missing(path):
                if path.endswith('.dds'):
                    raise FileNotFoundError(path)
                return original(path)
            with patch.object(sources, 'read', side_effect=missing):
                with self.assertRaises(FileNotFoundError):
                    self.export(sources, scene, Path(tmp) / 'out')
            self.assertFalse((Path(tmp) / 'out').exists())


if __name__ == '__main__':
    unittest.main()
