import hashlib
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from tank_workshop.collision_package import build_collision_package, CollisionPackageError
from tank_workshop.delivery import zip64_local_headers

XML = 'res/scripts/item_defs/vehicles/china/Ch_ZBD86A.xml'
WATER = 'res/scripts/client/gui/mods/mod_water.pyc'
META = b'<root>\n<id>original.tank</id><version>1.2</version><name>Original</name></root>\n'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()


def archive(path, files=None, dirs=('res/',)):
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('meta.xml', META)
        for name in dirs:
            z.writestr(name, b'')
        for name, raw in (files or {XML: b'old', WATER: b'water', 'res/vehicles/model.bin': b'model', 'res/scripts/other.pyc': b'other'}).items():
            z.writestr(name, raw)
    return path


class CollisionPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = archive(self.root / 'base.wotmod')
        self.out = self.root / 'out' / 'single.wotmod'

    def test_exact_updates_preserve_meta_water_models_other_scripts(self):
        baseline = self.base.read_bytes()
        updates = {XML.removeprefix('res/'): b'updated', 'res/new/deep/collision.bin': b'collision'}
        result = build_collision_package(self.base, updates, self.out, expected_base_sha256=SHA(baseline),
            expected_member_sha256={XML: SHA(b'old'), 'meta.xml': SHA(META)}, vehicle_xml_resource=XML)
        with zipfile.ZipFile(self.base) as before, zipfile.ZipFile(self.out) as after:
            wanted = {i.filename: before.read(i) for i in before.infolist() if not i.is_dir()}
            wanted.update({'res/' + n if not n.startswith('res/') else n: raw for n, raw in updates.items()})
            self.assertEqual(wanted, {i.filename: after.read(i) for i in after.infolist() if not i.is_dir()})
            self.assertEqual(after.read('meta.xml'), META)
            self.assertEqual(after.read(WATER), b'water')
            self.assertTrue(all(i.compress_type == zipfile.ZIP_STORED for i in after.infolist()))
        self.assertEqual(self.base.read_bytes(), baseline)
        self.assertEqual(result['changed_existing_files'], [XML])
        self.assertEqual(result['added_files'], ['res/new/deep/collision.bin'])
        self.assertTrue(result['installation']['ready'])
        self.assertFalse(result['deployment_performed'])
        self.assertEqual(len(result['verified_member_hashes']), len(wanted))
        self.assertEqual(result['rollback_recipe']['backup_sha256'], SHA(baseline))
        self.assertEqual(list(self.out.parent.iterdir()), [self.out])

    def test_input_hash_mismatch(self):
        for kwargs in ({'expected_base_sha256': '0'*64}, {'expected_member_sha256': {XML: '0'*64}}, {'expected_member_sha256': {'missing': '0'*64}}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, 'SHA256 mismatch'):
                build_collision_package(self.base, {XML: b'new'}, self.out, **kwargs)
            self.assertFalse(self.out.exists())

    def test_identical_same_xml_cross_package_conflict(self):
        other = archive(self.root / 'other.wotmod', {XML: b'updated'})
        separate = archive(self.root / 'separate.wotmod', {'res/unrelated.bin': b'unrelated'})
        result = build_collision_package(self.base, {XML: b'updated'}, self.out, sources=SimpleNamespace(mods=[self.base, other, separate]))
        self.assertFalse(result['installation']['ready'])
        self.assertEqual(result['conflict_paths'], [XML.casefold()])
        self.assertEqual(len(result['conflicts']), 1)
        self.assertEqual(result['conflicts'][0]['package'], str(other.resolve()))
        with zipfile.ZipFile(self.out) as z:
            self.assertNotIn('res/unrelated.bin', z.namelist())

    def test_multiple_directories_legal_ignored_by_audit(self):
        base = archive(self.root / 'directories.wotmod', dirs=('res/', 'res/scripts/', 'res/vehicles/', 'res/vehicles/a/'))
        other = archive(self.root / 'other.wotmod', {'res/separate.bin': b'ok'}, dirs=('res/', 'res/scripts/'))
        result = build_collision_package(base, {'new/deep/a': b'new'}, self.out, sources=SimpleNamespace(mods=[other]))
        self.assertEqual(result['conflicts'], [])
        with zipfile.ZipFile(self.out) as z:
            self.assertIn('res/vehicles/a/', z.namelist())

    def test_casefold_duplicates_aliases_rejected(self):
        bad = archive(self.root / 'dup.wotmod', {'res/A': b'a', 'res/a': b'b'})
        for base, updates in [(bad, {}), (self.base, {'res/A': b'a', 'a': b'b'}), (self.base, {XML.upper().replace('RES/', 'res/'): b'new'})]:
            with self.subTest(base=base, updates=updates), self.assertRaisesRegex(ValueError, 'casefold'):
                build_collision_package(base, updates, self.out)
            self.assertFalse(self.out.exists())

    def test_no_zip64_local_headers_even_for_forced_zip64_original(self):
        base = self.root / 'zip64.wotmod'
        with zipfile.ZipFile(base, 'w') as z:
            z.writestr('meta.xml', META)
            with z.open('res/forced.bin', 'w', force_zip64=True) as f:
                f.write(b'small content')
        self.assertEqual(zip64_local_headers(base), ['res/forced.bin'])
        build_collision_package(base, {}, self.out)
        self.assertEqual(zip64_local_headers(self.out), [])
        with zipfile.ZipFile(self.out) as z:
            self.assertTrue(all(i.extract_version < 45 for i in z.infolist()))

    def test_identical_loose_override_explicit_failure_report(self):
        loose = self.root / 'loose'
        target = loose / WATER.removeprefix('res/')
        target.parent.mkdir(parents=True)
        target.write_bytes(b'water')
        with self.assertRaises(CollisionPackageError) as caught:
            build_collision_package(self.base, {XML: b'updated'}, self.out, sources=SimpleNamespace(mods=[], loose=loose))
        self.assertEqual(caught.exception.report['loose_overrides'][0]['path'], WATER)
        self.assertFalse(self.out.exists())

    def test_paths_meta_symlink_file_directory_collisions_rejected(self):
        for key in ('../bad', '/absolute', 'res//bad', 'res/./bad', 'res/a/../../b', 'a\\b', 'C:/a', 'meta.xml', 'res/vehicles/model.bin/child'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                build_collision_package(self.base, {key: b'bad'}, self.out)
            self.assertFalse(self.out.exists())
        bad = archive(self.root / 'symlink.wotmod')
        with zipfile.ZipFile(bad, 'a') as z:
            info = zipfile.ZipInfo('res/link')
            info.create_system = 3
            info.external_attr = 0o120777 << 16
            z.writestr(info, b'target')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            build_collision_package(bad, {}, self.out)

    def test_baseline_existing_output_client_directory_protected(self):
        for output, sources in [(self.base, None), (self.root / 'client' / 'out.wotmod', SimpleNamespace(root=self.root / 'client', mods=[]))]:
            with self.subTest(output=output), self.assertRaises(ValueError):
                build_collision_package(self.base, {}, output, sources=sources)
        self.out.parent.mkdir()
        self.out.write_bytes(b'existing')
        with self.assertRaises(ValueError):
            build_collision_package(self.base, {}, self.out)
        self.assertEqual(self.out.read_bytes(), b'existing')

    def test_client_root_inferred_from_standard_baseline_path(self):
        mods = self.root / 'client' / 'mods' / '2.3.1.2'
        mods.mkdir(parents=True)
        base = archive(mods / 'original.wotmod')
        with self.assertRaisesRegex(ValueError, 'outside the client'):
            build_collision_package(base, {}, mods.parent.parent / 'review.wotmod')

    def test_verification_failure_cleans_output(self):
        with patch('tank_workshop.collision_package.verify_installable_package', side_effect=ValueError('failed readback')):
            with self.assertRaisesRegex(ValueError, 'failed readback'):
                build_collision_package(self.base, {}, self.out)
        self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()
