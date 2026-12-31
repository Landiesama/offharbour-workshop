import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from tank_workshop.compatibility_check import verify_delivery_compatibility
from tests import test_workshop_vehicles as vehicle_fixtures


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class LooseCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sources, _ = vehicle_fixtures.VehicleTests().fixture(self.root)
        self.mods = self.root / 'mods' / self.sources.version
        self.mods.mkdir(parents=True)
        self.member = 'res/scripts/client/mods/mod_t28mt.pyc'
        self.old_bytes = b'original packaged script'
        self.loose = self.sources.loose / self.member[4:]
        self.loose.parent.mkdir(parents=True)
        self.loose.write_bytes(b'existing user loose script')

    def package(self, name, members, installed=False):
        path = (self.mods if installed else self.root / 'out') / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, 'w') as archive:
            for member, content in members.items():
                archive.writestr(member, content)
        return path

    def report(self, *, candidate_members=None, final_bytes=None):
        source = self.package('old.wotmod', {self.member: self.old_bytes}, installed=True)
        standalone = self.package('standalone.wotmod', candidate_members if candidate_members is not None
                                  else {'res/gui/new.txt': b'new candidate resource'})
        final = self.package('final.wotmod', {self.member: self.old_bytes if final_bytes is None else final_bytes,
                                             'res/gui/new.txt': b'new candidate resource'})
        return {'wotmod': {'path': str(final)},
                'standalone_candidate': {'path': str(standalone)},
                'compatibility': {
                    'installation': {'disable': [str(source)]},
                    'preserved_member_hashes': [{'source': str(source), 'path': self.member,
                                                'sha256': sha256(self.old_bytes)}]}}

    def test_identical_loose_bytes_allowed(self):
        report = self.report(candidate_members={self.member: self.old_bytes})
        self.loose.write_bytes(self.old_bytes)
        # Identical payloads need neither a candidate inventory nor old-package proof.
        del report['standalone_candidate']
        report['compatibility']['preserved_member_hashes'] = []
        check = verify_delivery_compatibility(report, self.sources)
        self.assertEqual(check['status'], 'ready', check)
        self.assertEqual(check['loose_resources'], [{
            'path': str(self.loose), 'member': self.member,
            'loose_sha': sha256(self.old_bytes), 'final_sha': sha256(self.old_bytes),
            'source': None, 'status': 'identical'}])
        self.assertFalse(check['warnings'])
        json.dumps(check)

    def test_verified_existing_different_override_allowed(self):
        report = self.report()
        original_loose = self.loose.read_bytes()
        source = Path(report['compatibility']['preserved_member_hashes'][0]['source'])
        second = 'res/scripts/client/offhangar2/shooting.pyc'
        second_loose = self.sources.loose / second[4:]
        second_loose.parent.mkdir(parents=True)
        second_loose.write_bytes(b'existing second loose script')
        self.package('old.wotmod', {self.member: self.old_bytes, second: b'old second'}, installed=True)
        original_source = source.read_bytes()
        self.package('final.wotmod', {self.member: self.old_bytes, second: b'old second',
                                    'res/gui/new.txt': b'new candidate resource'})
        report['compatibility']['preserved_member_hashes'].append(
            {'source': str(source), 'path': second, 'sha256': sha256(b'old second')})
        real_zip = zipfile.ZipFile
        opened_sources = []

        def track_zip(path, *args, **kwargs):
            if Path(path) == source:
                opened_sources.append(str(path))
            return real_zip(path, *args, **kwargs)

        with patch('tank_workshop.compatibility_check.zipfile.ZipFile', side_effect=track_zip):
            check = verify_delivery_compatibility(report, self.sources)
        self.assertEqual(check['status'], 'ready', check)
        self.assertEqual([item['status'] for item in check['loose_resources']],
                         ['inherited_override', 'inherited_override'])
        for record in check['loose_resources']:
            self.assertEqual(record['source'], str(source))
            self.assertNotEqual(record['loose_sha'], record['final_sha'])
        self.assertTrue(any('2 个继承' in warning and 'effective 内容合并前后不变' in warning
                            and '运行状态仍待实测' in warning for warning in check['warnings']))
        # One source open for cached member verification and one for TAP
        # detection; a second member adds no source open.
        self.assertEqual(len(opened_sources), 2)
        self.assertEqual(self.loose.read_bytes(), original_loose)
        self.assertEqual(source.read_bytes(), original_source)
        json.dumps(check)

    def test_candidate_different_override_blocks(self):
        for candidate in ('contains_member', 'no_standalone'):
            with self.subTest(candidate=candidate):
                report = self.report(candidate_members={self.member: self.old_bytes})
                if candidate == 'no_standalone':
                    del report['standalone_candidate']
                check = verify_delivery_compatibility(report, self.sources)
                self.assertEqual(check['status'], 'blocked', check)
                self.assertEqual(check['loose_resources'][0]['status'], 'loose_override')
                self.assertTrue(any(error.get('kind') == 'loose_override' for error in check['errors']))

    def test_forged_preserved_hash_blocks(self):
        for forged in ('record_hash', 'source_bytes', 'uninstalled_source', 'wrong_member'):
            with self.subTest(forged=forged):
                report = self.report()
                entry = report['compatibility']['preserved_member_hashes'][0]
                if forged == 'record_hash':
                    entry['sha256'] = sha256(b'forged hash')
                elif forged == 'source_bytes':
                    self.package('old.wotmod', {self.member: b'source changed'}, installed=True)
                elif forged == 'uninstalled_source':
                    entry['source'] = str(self.package('uninstalled.wotmod', {self.member: self.old_bytes}))
                else:
                    entry['path'] = 'res/scripts/client/mods/other.pyc'
                check = verify_delivery_compatibility(report, self.sources)
                self.assertEqual(check['status'], 'blocked', check)
                self.assertEqual(check['loose_resources'][0]['status'], 'loose_override')
                self.assertTrue(any(error.get('kind') == 'loose_override' for error in check['errors']))


if __name__ == '__main__':
    unittest.main()
