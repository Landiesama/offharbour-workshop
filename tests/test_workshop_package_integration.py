import hashlib
import struct
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
import warnings
import zipfile
import xml.etree.ElementTree as ET

from tank_workshop.package_integration import build_compatible_package

REG = 'res/scripts/item_defs/vehicles/ussr/list.xml'
COMP = 'res/scripts/item_defs/vehicles/ussr/components/chassis.xml'
GUN_EFFECTS = 'res/scripts/item_defs/vehicles/common/gun_effects.xml'


def listing(*records):
    return ('<root>' + ''.join('<%s><id>%s</id><userString>%s</userString></%s>' % (name, number, name, name) for name, number in records) + '</root>').encode()


def archive(path, files, meta=b'<root/>'):
    with zipfile.ZipFile(path, 'w') as target:
        target.writestr('meta.xml', meta)
        target.writestr('res/', b'')
        for name, raw in files.items():
            target.writestr(name, raw)
    return path


class PackageIntegrationTests(unittest.TestCase):
    def test_loose_registry_is_union_merged_without_losing_candidate_records(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);loose=base/'loose';loose.mkdir()
            old_xml=b'<root><shot_source><effects><shotSound><wwsoundPC>wpn_main_PC</wwsoundPC></shotSound></effects></shot_source></root>'
            new_xml=b'<root><shot_source><effects><shotSound><wwsoundPC>wpn_main_PC</wwsoundPC></shotSound></effects></shot_source><shot_TW_new><effects><shotSound><wwsoundPC>wpn_huge_PC</wwsoundPC></shotSound></effects></shot_TW_new></root>'
            old=archive(base/'old.wotmod',{GUN_EFFECTS:old_xml})
            candidate=archive(base/'new.wotmod',{GUN_EFFECTS:new_xml})
            loose_file=loose/'scripts/item_defs/vehicles/common/gun_effects.xml'
            loose_file.parent.mkdir(parents=True);loose_file.write_bytes(old_xml)
            result=build_compatible_package(candidate,SimpleNamespace(mods=[old],loose=loose),base/'out')
            with zipfile.ZipFile(result['package']) as built:
                root=ET.fromstring(built.read(GUN_EFFECTS))
                self.assertEqual(root.findtext('shot_source/effects/shotSound/wwsoundPC'),'wpn_main_PC')
                self.assertEqual(root.findtext('shot_TW_new/effects/shotSound/wwsoundPC'),'wpn_huge_PC')
            self.assertEqual(result['loose_overrides'][0]['action'],'registry_union')
            self.assertIn(GUN_EFFECTS,result['overwritten_paths'])

    def test_loose_nonregistry_bytes_are_preserved_and_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);loose=base/'loose';candidate=archive(base/'new.wotmod',{'res/gui/icon.dds':b'candidate'})
            target=loose/'gui/icon.dds';target.parent.mkdir(parents=True);target.write_bytes(b'active loose')
            result=build_compatible_package(candidate,SimpleNamespace(mods=[],loose=loose),base/'out')
            with zipfile.ZipFile(result['package']) as built:
                self.assertEqual(built.read('res/gui/icon.dds'),b'active loose')
            self.assertEqual(result['loose_overrides'][0]['action'],'preserve_runtime_loose_precedence')

    def test_watermarked_vehicle_update_merges_all_packages_and_prefers_new_candidate(self):
        from tank_workshop.watermark import CYBER_WATERMARK
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            old_meta=('<root><id>tank_workshop.OldTank</id><name>OldTank</name><description>'+CYBER_WATERMARK+'</description></root>').encode()
            new_meta=('<root><id>tank_workshop.NewTank</id><name>NewTank</name><description>'+CYBER_WATERMARK+'</description></root>').encode()
            old=archive(base/'old.wotmod',{REG:b'<root><Tank><id>1</id><userString>Old version</userString></Tank></root>','res/gui/tank.dds':b'old'},old_meta)
            candidate=archive(base/'new.wotmod',{REG:b'<root><Tank><id>1</id><userString>New version</userString></Tank><NewTank><id>2</id><userString>NewTank</userString></NewTank></root>','res/gui/tank.dds':b'new'},new_meta)
            result=build_compatible_package(candidate,SimpleNamespace(mods=[old]),base/'out',include_packages=[old])
            with zipfile.ZipFile(result['package']) as built:
                registry=ET.fromstring(built.read(REG))
                self.assertEqual(registry.findtext('Tank/userString'),'New version')
                self.assertEqual(registry.findtext('NewTank/id'),'2')
                self.assertEqual(built.read('res/gui/tank.dds'),b'new')
                self.assertIn(CYBER_WATERMARK,built.read('meta.xml').decode())
            self.assertEqual(result['watermarked_packages'][0]['path'],str(old.resolve()))
            self.assertEqual({item['action'] for item in result['watermark_overrides']},
                             {'prefer_marked_candidate_records','prefer_marked_candidate_resource'})

    def test_transitive_closure_and_every_original_payload_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder); client = base / 'client'; client.mkdir()
            candidate = archive(client / 'new.wotmod', {REG: listing(('Old', 1), ('New', 6224)), 'res/new.bin': b'new'})
            first = archive(client / 'first.wotmod', {REG: listing(('Old', 1)), 'res/bridge.bin': b'bridge', 'res/large.bin': b'old' * 800000})
            second = archive(client / 'second.wotmod', {'res/bridge.bin': b'bridge', 'res/second.bin': b'second'})
            separate = archive(client / 'separate.wotmod', {'res/separate.bin': b'leave alone'})
            mods = [second, separate, first, candidate]
            before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in mods}
            result = build_compatible_package(candidate, SimpleNamespace(root=client, mods=mods), base / 'out')
            self.assertEqual({Path(x['path']) for x in result['absorbed_packages']}, {first, second})
            self.assertEqual(set(map(Path, result['installation']['disable'])), {first, second, candidate})
            self.assertTrue(result['original_entries_stable'])
            self.assertEqual(result['preserved_members'], 4)
            self.assertEqual(result['overwritten_paths'], [REG])
            with zipfile.ZipFile(result['package']) as built:
                self.assertEqual(set(built.namelist()) & {'res/separate.bin'}, set())
                self.assertEqual(built.read('res/large.bin'), b'old' * 800000)
                self.assertEqual(built.read('res/second.bin'), b'second')
                root = ET.fromstring(built.read(REG))
                self.assertEqual(root.findtext('Old/id'), '1')
                self.assertEqual(root.findtext('New/id'), '6224')
                self.assertTrue(all(i.compress_type == zipfile.ZIP_STORED for i in built.infolist()))
            self.assertEqual(before, {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in mods})
            with self.assertRaisesRegex(ValueError, 'already exists'):
                build_compatible_package(candidate, SimpleNamespace(root=client, mods=mods), base / 'out')

    def test_changed_old_record_and_id_collision_fail_without_output(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            old = archive(base / 'old.wotmod', {REG: listing(('Old', 1))})
            for suffix, raw, message in [
                ('body', listing(('Old', 2), ('New', 3)), 'Original registry entry changed'),
                ('ids', listing(('Old', 1), ('New', 1)), 'ID collision'),
            ]:
                candidate = archive(base / (suffix + '.wotmod'), {REG: raw})
                with self.assertRaisesRegex(ValueError, message):
                    build_compatible_package(candidate, SimpleNamespace(mods=[old]), base / suffix)
                self.assertFalse((base / suffix / 'IS7_180_compatible.wotmod').exists())

    def test_gun_effect_registry_additions_merge_without_rewriting_existing_effects(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            old_xml = b'<root><shot_source><effects><shotSound><wwsoundPC>wpn_main_PC</wwsoundPC></shotSound><pixie>flash</pixie></effects></shot_source></root>'
            new_xml = b'<root><shot_source><effects><shotSound><wwsoundPC>wpn_main_PC</wwsoundPC></shotSound><pixie>flash</pixie></effects></shot_source><shot_TW_new><effects><shotSound><wwsoundPC>wpn_huge_PC</wwsoundPC></shotSound><pixie>flash</pixie></effects></shot_TW_new></root>'
            old = archive(base / 'old.wotmod', {GUN_EFFECTS: old_xml})
            candidate = archive(base / 'new.wotmod', {GUN_EFFECTS: new_xml})
            result = build_compatible_package(candidate, SimpleNamespace(mods=[old]), base / 'out')
            with zipfile.ZipFile(result['package']) as built:
                root = ET.fromstring(built.read(GUN_EFFECTS))
                self.assertEqual(root.findtext('shot_source/effects/shotSound/wwsoundPC'), 'wpn_main_PC')
                self.assertEqual(root.findtext('shot_TW_new/effects/shotSound/wwsoundPC'), 'wpn_huge_PC')
            self.assertEqual(result['overwritten_paths'], [GUN_EFFECTS])
            changed = archive(base / 'changed.wotmod', {GUN_EFFECTS: new_xml.replace(b'wpn_main_PC', b'wpn_large_PC', 1)})
            with self.assertRaisesRegex(ValueError, 'Original registry entry changed'):
                build_compatible_package(changed, SimpleNamespace(mods=[old]), base / 'changed')

    def test_component_merge_shared_stable_and_nonregistry_collision(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            old_xml = b'<root><ids><Old>65000</Old></ids><shared><Old><armor>20</armor></Old></shared></root>'
            new_xml = b'<root><ids><Old>65000</Old><New>65534</New></ids><shared><Old><armor>20</armor></Old></shared></root>'
            old = archive(base / 'old.wotmod', {COMP: old_xml, 'res/old.bin': b'old'})
            candidate = archive(base / 'new.wotmod', {COMP: new_xml})
            result = build_compatible_package(candidate, SimpleNamespace(mods=[old]), base / 'ok')
            with zipfile.ZipFile(result['package']) as built:
                root = ET.fromstring(built.read(COMP))
                self.assertEqual(root.findtext('shared/Old/armor'), '20')
                self.assertEqual(root.findtext('ids/New'), '65534')
            bad = archive(base / 'bad.wotmod', {'res/old.bin': b'changed'})
            with self.assertRaisesRegex(ValueError, 'Non-registry resource collision'):
                build_compatible_package(bad, SimpleNamespace(mods=[old]), base / 'fail')
            changed = archive(base / 'shared.wotmod', {COMP: new_xml.replace(b'>20<', b'>21<')})
            with self.assertRaisesRegex(ValueError, 'Original registry entry changed'):
                build_compatible_package(changed, SimpleNamespace(mods=[old]), base / 'changed')

    def test_flat_shell_union_preserves_old_body_and_checks_ids(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            shells = 'res/scripts/item_defs/vehicles/ussr/components/shells.xml'
            old_xml = b'<root><OldShell><id>10</id><damage>100</damage></OldShell></root>'
            new_xml = b'<root><NewShell><id>11</id><damage>120</damage></NewShell></root>'
            old = archive(base / 'old.wotmod', {shells: old_xml})
            candidate = archive(base / 'new.wotmod', {shells: new_xml})
            result = build_compatible_package(candidate, SimpleNamespace(mods=[old]), base / 'ok')
            with zipfile.ZipFile(result['package']) as built:
                root = ET.fromstring(built.read(shells))
                self.assertEqual(ET.tostring(root.find('OldShell')), ET.tostring(ET.fromstring(old_xml).find('OldShell')))
                self.assertEqual(root.findtext('NewShell/id'), '11')
                self.assertEqual(root.findtext('NewShell/damage'), '120')
                self.assertEqual(len(root), 2)
            self.assertEqual(result['overwritten_paths'], [shells])
            collision = archive(base / 'collision.wotmod', {shells: new_xml.replace(b'<id>11</id>', b'<id>10</id>')})
            with self.assertRaisesRegex(ValueError, 'ID collision'):
                build_compatible_package(collision, SimpleNamespace(mods=[old]), base / 'collision')
            changed = archive(base / 'changed.wotmod', {shells: old_xml.replace(b'<damage>100</damage>', b'<damage>101</damage>')})
            with self.assertRaisesRegex(ValueError, 'Original registry entry changed'):
                build_compatible_package(changed, SimpleNamespace(mods=[old]), base / 'changed')
            self.assertFalse((base / 'collision' / 'IS7_180_compatible.wotmod').exists())
            self.assertFalse((base / 'changed' / 'IS7_180_compatible.wotmod').exists())

    def test_streamed_members_use_zip32_headers_until_zip64_size_required(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            small_name = 'res/old_vehicle.xml'
            large_name = 'res/large.bin'
            small = b'<Vehicle><speedLimits><forward>59.6</forward></speedLimits></Vehicle>'
            large = b'x' * 2048
            old = archive(base / 'old.wotmod', {REG: listing(('Old', 1)), small_name: small,
                                               large_name: large})
            candidate = archive(base / 'new.wotmod', {REG: listing(('Old', 1), ('New', 2))})
            # Lower only the size threshold to exercise the large-member path
            # without allocating gigabytes or changing streaming behavior.
            with patch.object(zipfile, 'ZIP64_LIMIT', 1024):
                result = build_compatible_package(candidate, SimpleNamespace(mods=[old]), base / 'out')
            with zipfile.ZipFile(result['package']) as built, Path(result['package']).open('rb') as raw:
                for name, payload, is_zip64 in ((small_name, small, False), (large_name, large, True)):
                    info = built.getinfo(name)
                    self.assertEqual(built.read(name), payload)
                    raw.seek(info.header_offset)
                    header = struct.unpack('<IHHHHHIIIHH', raw.read(30))
                    raw.read(header[9])
                    extra = raw.read(header[10])
                    self.assertEqual(header[3], zipfile.ZIP_STORED)
                    self.assertEqual(header[7], 0xffffffff if is_zip64 else len(payload))
                    self.assertEqual(header[8], 0xffffffff if is_zip64 else len(payload))
                    self.assertEqual(info.file_size, len(payload))
                    if is_zip64:
                        self.assertEqual(extra[:4], b'\x01\x00\x10\x00')
                    else:
                        self.assertEqual(header[1], 20)
                        self.assertEqual(extra, b'')

    def test_duplicate_zip_paths_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder); candidate = base / 'duplicate.wotmod'
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', UserWarning)
                with zipfile.ZipFile(candidate, 'w') as target:
                    target.writestr('res/X.bin', b'a')
                    target.writestr('res/x.bin', b'a')
            with self.assertRaisesRegex(ValueError, 'Duplicate ZIP path'):
                build_compatible_package(candidate, SimpleNamespace(mods=[]), base / 'out')


if __name__ == '__main__':
    unittest.main()
