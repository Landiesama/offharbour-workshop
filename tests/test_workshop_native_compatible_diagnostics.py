"""Compatibility diagnostics distinguish preserved TAP payloads from new rewrites."""
import hashlib
from pathlib import Path
import tempfile
import unittest
import zipfile
from types import SimpleNamespace

from tank_workshop.native_assembly import diagnose_native_export


class CompatibleDiagnosticsTests(unittest.TestCase):
    def fixture(self, root, candidate_extra=None, compatible_extra=None):
        prefix = 'res/scripts/item_defs/vehicles/ussr/'
        data = {prefix + 'NewTank.xml': b'<NewTank/>',
                prefix + 'list.xml': b'<root><NewTank><id>12</id></NewTank></root>'}
        candidate = root / 'candidate.wotmod'
        merged = root / 'compatible.wotmod'
        preserved = {'res/vehicles/original.dds': b'original texture',
                     'res/scripts/client/original.pyc': b'original script',
                     'res/vehicles/original.model': b'original model'}
        def pack(path, members):
            with zipfile.ZipFile(path, 'w') as archive:
                for name, raw in members.items():
                    archive.writestr(name, raw)
            return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        standalone = pack(candidate, {**data, **(candidate_extra or {})})
        package = pack(merged, {**data, **preserved, **(compatible_extra or {})})
        package['compatibility_integrated'] = True
        integration = {**package, 'candidate': dict(standalone),
                       'absorbed_packages': [{'path': 'original.wotmod', 'sha256': 'source hash'}],
                       'preserved_members': len(preserved),
                       'preserved_member_hashes': [
                           {'source': 'original.wotmod', 'path': name,
                            'sha256': hashlib.sha256(raw).hexdigest()}
                           for name, raw in preserved.items()]}
        return {'wotmod': package, 'standalone_candidate': standalone,
                'compatibility': integration, 'nation': 'ussr', 'name': 'NewTank',
                'vehicle_id': 12, 'dependencies': [], 'original_registries_stable': True,
                'original_listing_stable': True}

    def findings(self, report):
        return {item.code: item for item in diagnose_native_export(report, SimpleNamespace())}

    def test_preserved_dds_pyc_and_geometry_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.findings(self.fixture(Path(tmp)))
            for code in ('native.package_hash', 'native.candidate_hash',
                         'native.preserved_member_hashes', 'native.no_geometry_rewrite',
                         'native.new_registration'):
                self.assertEqual(results[code].status, 'pass', results[code])

    def test_standalone_rewrites_fail_even_when_claimed_preserved(self):
        for suffix in ('.dds', '.pyc', '.model', '.visual_processed', '.primitives_processed'):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as tmp:
                report = self.fixture(Path(tmp), {'res/new' + suffix: b'new rewrite'})
                self.assertEqual(self.findings(report)['native.no_geometry_rewrite'].status, 'fail')

    def test_unmanifested_compatible_addition_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = self.fixture(Path(tmp), compatible_extra={'res/new.pyc': b'new script'})
            self.assertEqual(self.findings(report)['native.no_geometry_rewrite'].status, 'fail')

    def test_changed_preserved_bytes_fail_despite_updated_package_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = self.fixture(Path(tmp), compatible_extra={'res/vehicles/original.dds': b'changed'})
            results = self.findings(report)
            self.assertEqual(results['native.package_hash'].status, 'pass')
            self.assertEqual(results['native.preserved_member_hashes'].status, 'fail')
            self.assertEqual(results['native.no_geometry_rewrite'].status, 'fail')

    def test_missing_preservation_manifest_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = self.fixture(Path(tmp))
            del report['compatibility']['preserved_member_hashes']
            self.assertEqual(self.findings(report)['native.no_geometry_rewrite'].status, 'fail')

    def test_candidate_hash_and_manifest_binding_fail(self):
        for change in ('candidate', 'integration', 'source'):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                report = self.fixture(Path(tmp))
                if change == 'candidate':
                    report['standalone_candidate']['sha256'] = 'wrong'
                elif change == 'integration':
                    report['compatibility']['sha256'] = 'wrong'
                else:
                    report['compatibility']['preserved_member_hashes'][0]['source'] = 'unknown'
                self.assertEqual(self.findings(report)['native.no_geometry_rewrite'].status, 'fail')

    def test_plain_standalone_still_rejects_geometry(self):
        for extra, expected in (({}, 'pass'), ({'res/new.dds': b'new'}, 'fail')):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as tmp:
                report = self.fixture(Path(tmp), candidate_extra=extra)
                report['wotmod'] = report.pop('standalone_candidate')
                report.pop('compatibility')
                self.assertEqual(self.findings(report)['native.no_geometry_rewrite'].status, expected)


if __name__ == '__main__':
    unittest.main()
