"""TAP compatibility is a hard gate: detected, merged, listed, hash-verified."""
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

from tank_workshop.compatibility_check import (
    find_tap_packages, preflight_export, summary_text, verify_delivery_compatibility,
    attach_tap_library,
)
from tank_workshop.core import Scene
from tank_workshop.delivery import DEBUG_DIR, WORK_DIR
from tank_workshop.tap import export_tap
from tank_workshop.vehicles import ClientSources, serialize_xml
from tests import test_workshop_vehicles as vehicle_fixtures

TAP_META = (b'<?xml version="1.0" encoding="utf-8"?><root><id>tank_workshop.tapfixture</id>'
            b'<version>1.0</version><name>TAP Fixture</name></root>')
TAP_FILENAME = '坦克扩展包_TankAddonPack_2.3.1.2.wotmod'
TAP_NATIONS = ('ussr', 'germany', 'usa')
VEHICLES = 'scripts/item_defs/vehicles/'
PLAIN_META = (b'<?xml version="1.0" encoding="utf-8"?><root><id>tank_workshop.Veh</id>'
              b'<version>0.1</version><name>Veh</name></root>')


def rig(count=1):
    scene = Scene()
    for index in range(count):
        turret = scene.add_empty('turret%d' % index)
        turret.role = 'turret'
        turret.settings['weapon'] = {'control': 'main' if index == 0 else 'independent'}
        gun = scene.add_empty('gun%d' % index)
        gun.role = 'gun'
        scene.reparent(gun.uuid, turret.uuid, False)
        muzzle = scene.add_empty('muzzle%d' % index)
        muzzle.role = 'muzzle'
        scene.reparent(muzzle.uuid, gun.uuid, False)
    return scene


def tap_listing(nation, vehicle_id):
    return ('<root><Tap_%s><id>%d</id><userString>Tap %s</userString><level>3</level>'
            '<tags>heavyTank</tags></Tap_%s></root>'
            % (nation, vehicle_id, nation, nation)).encode('utf-8')


def tap_components(nation, gun_id):
    return ('<root><ids><Gun_Tap_%s>%d</Gun_Tap_%s></ids>'
            '<shared><Gun_Tap_%s><shots/></Gun_Tap_%s></shared></root>'
            % (nation, gun_id, nation, nation, nation)).encode('utf-8')


def build_fake_tap(directory, *, name=TAP_FILENAME, nations=TAP_NATIONS, filler=24, uk_list=None):
    """A multi-nation pack: several national list.xml plus per-nation components."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    with zipfile.ZipFile(path, 'x', zipfile.ZIP_STORED) as archive:
        archive.writestr('meta.xml', TAP_META)
        for index, nation in enumerate(nations):
            archive.writestr('res/' + VEHICLES + nation + '/list.xml', tap_listing(nation, 300 + index))
            archive.writestr('res/' + VEHICLES + nation + '/components/guns.xml',
                             tap_components(nation, 40 + index))
        if uk_list is not None:
            archive.writestr('res/' + VEHICLES + 'uk/list.xml', uk_list)
        for index in range(filler):
            archive.writestr('res/gui/tap_pack/%03d.dat' % index, b'tap')
    return path


def client_fixture(root, *, tap=True, filler=24, tap_name=TAP_FILENAME):
    """Base client plus an installed TAP whose uk registry overlaps the export."""
    client = Path(root) / 'client'
    loaded, prefix = vehicle_fixtures.VehicleTests().fixture(client)
    package = None
    if tap:
        base = loaded.xml(VEHICLES + 'uk/list.xml', True)
        package = build_fake_tap(client / 'mods' / loaded.version, name=tap_name,
                                 filler=filler, uk_list=serialize_xml(base))
    return ClientSources(client), prefix, package


class TapDetectionTests(unittest.TestCase):
    def test_library_tap_is_attached_when_client_has_no_active_tap(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sources,_,_=client_fixture(root,tap=False)
            package=build_fake_tap(Path(sources.root)/'backups'/'release',
                                   name='坦克扩展包_TankAddonPack_1.7.wotmod')
            found=attach_tap_library(sources,workspace_root=root/'workspace')
            self.assertEqual(found,str(package.resolve()))
            self.assertIn(package,sources.mods)
            self.assertEqual(len(find_tap_packages(sources)),1)
            check=preflight_export(sources,'uk','LibraryTapCar')
            self.assertTrue(check['tap']['detected'])
            self.assertEqual(check['tap']['packages'][0]['path'],str(package.resolve()))

    def test_library_tap_absence_is_nonblocking(self):
        with tempfile.TemporaryDirectory() as folder:
            sources,_,_=client_fixture(Path(folder),tap=False)
            self.assertIsNone(attach_tap_library(sources,workspace_root=Path(folder)/'empty_workspace'))
            check=preflight_export(sources,'uk','NoTapCar')
            self.assertEqual(check['status'],'checked')
            self.assertFalse(check['tap']['detected'])

    def test_multi_nation_package_is_identified_without_the_tap_filename(self):
        with tempfile.TemporaryDirectory() as folder:
            package = build_fake_tap(Path(folder), name='zz_neutral_pack.wotmod')
            found = find_tap_packages(SimpleNamespace(mods=[package]))
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0]['nations'], ['germany', 'usa', 'ussr'])
            self.assertEqual(found[0]['path'], str(package.resolve()))
            self.assertEqual(len(found[0]['sha256']), 64)
            self.assertGreaterEqual(found[0]['member_count'], 20)
            self.assertIn('多国注册表', found[0]['criteria'])
            self.assertFalse(found[0]['name_hint'])

    def test_shipped_tap_name_with_bulk_members_is_identified(self):
        with tempfile.TemporaryDirectory() as folder:
            package = build_fake_tap(Path(folder), nations=('ussr',), filler=520)
            found = find_tap_packages(SimpleNamespace(mods=[package]))
            self.assertEqual(len(found), 1)
            self.assertTrue(found[0]['name_hint'])
            self.assertIn('名称提示', found[0]['criteria'])
            self.assertGreaterEqual(found[0]['member_count'], 500)

    def test_generated_workshop_merge_is_not_mistaken_for_tap(self):
        with tempfile.TemporaryDirectory() as folder:
            package=Path(folder)/'EBR 155.wotmod'
            with zipfile.ZipFile(package,'w') as archive:
                archive.writestr('meta.xml',b'<root><id>tank_workshop.Fv4201183</id><name>Fv4201183</name></root>')
                archive.writestr('res/scripts/item_defs/vehicles/uk/Fv4201183.xml',b'<root/>')
                for index,nation in enumerate(TAP_NATIONS):
                    archive.writestr('res/'+VEHICLES+nation+'/list.xml',tap_listing(nation,400+index))
                    archive.writestr('res/'+VEHICLES+nation+'/components/guns.xml',tap_components(nation,50+index))
                for index in range(24):archive.writestr('res/gui/bulk/%03d.bin'%index,b'x')
            self.assertEqual(find_tap_packages(SimpleNamespace(mods=[package])),[])

    def test_single_vehicle_pack_is_not_mistaken_for_tap(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'single.wotmod'
            with zipfile.ZipFile(path, 'x', zipfile.ZIP_STORED) as archive:
                archive.writestr('meta.xml', PLAIN_META)
                archive.writestr('res/' + VEHICLES + 'uk/list.xml', b'<root/>')
                archive.writestr('res/' + VEHICLES + 'uk/components/guns.xml', b'<root><ids/></root>')
            self.assertEqual(find_tap_packages(SimpleNamespace(mods=[path])), [])


class TapPreflightTests(unittest.TestCase):
    def test_preflight_detects_tap_without_blocking(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sources, prefix, package = client_fixture(root)
            check = preflight_export(sources, 'uk', 'NewTank')
            self.assertEqual(check['status'], 'checked')
            self.assertTrue(check['tap']['detected'])
            self.assertTrue(check['tap']['required'])
            self.assertEqual([item['path'] for item in check['tap']['packages']],
                             [str(package.resolve())])
            self.assertIn('必须与 TAP 兼容', check['tap']['rule'])
            self.assertIn('必须与 TAP 兼容', summary_text(check))

    def test_preflight_states_absence_of_tap(self):
        with tempfile.TemporaryDirectory() as folder:
            sources, prefix, _ = client_fixture(Path(folder), tap=False)
            check = preflight_export(sources, 'uk', 'NewTank')
            self.assertEqual(check['status'], 'checked')
            self.assertFalse(check['tap']['detected'])
            self.assertEqual(check['tap']['packages'], [])
            self.assertIn('未检测到 TAP', summary_text(check))


class TapDeliveryTests(unittest.TestCase):
    def export(self, root):
        sources, prefix, package = client_fixture(root)
        report = export_tap(rig(1), sources, 'uk', 'Host', 'TapVehicle', Path(root) / 'TapExport',
                            bind=False)
        return sources, report, package, prefix

    def test_export_merges_tap_and_verifies_registry_member_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            sources, report, package, prefix = self.export(Path(folder))
            check = report['compatibility_check']
            tap = check['tap']
            final = Path(report['wotmod']['path'])
            self.assertEqual(check['status'], 'ready', summary_text(check))
            self.assertTrue(tap['detected'])
            self.assertEqual(tap['merged'], 1)
            self.assertEqual(len(tap['packages']), 1)
            self.assertIn(str(package.resolve()), report['compatibility']['installation']['disable'])
            self.assertIn(str(package.resolve()), tap['disable_before_install'])
            self.assertTrue(report['compatibility']['required'])
            verified = tap['verified_members']
            for member in ('res/' + VEHICLES + 'ussr/list.xml',
                           'res/' + VEHICLES + 'ussr/components/guns.xml'):
                self.assertIn(member, verified)
            self.assertIn('res/' + VEHICLES + 'uk/list.xml', tap['merged_members'])
            with zipfile.ZipFile(package) as original, zipfile.ZipFile(final) as merged:
                for member in verified:
                    self.assertEqual(merged.read(member), original.read(member), member)
            instructions = ' '.join(report['delivery']['install_steps'])
            self.assertIn('移出', instructions)

    def test_corrupted_preserved_hashes_block_with_tap_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            sources, report, package, prefix = self.export(Path(folder))
            target = 'res/' + VEHICLES + 'ussr/list.xml'
            entries = [entry for entry in report['compatibility']['preserved_member_hashes']
                       if entry['path'] == target]
            self.assertEqual(len(entries), 1)
            entries[0]['sha256'] = '0' * 64
            check = verify_delivery_compatibility(report, sources)
            self.assertEqual(check['status'], 'blocked')
            self.assertTrue(any(error['kind'] == 'tap_member_changed' for error in check['errors']))
            text = summary_text(check)
            self.assertIn('TAP', text)
            self.assertIn(target, text)

    def test_tap_member_missing_from_final_package_blocks(self):
        with tempfile.TemporaryDirectory() as folder:
            sources, report, package, prefix = self.export(Path(folder))
            report['compatibility']['preserved_member_hashes'] = []
            check = verify_delivery_compatibility(report, sources)
            self.assertEqual(check['status'], 'blocked')
            kinds = {error['kind'] for error in check['errors']}
            self.assertIn('tap_member_unpreserved', kinds)
            self.assertIn('TAP', summary_text(check))

    def test_tap_overlap_without_integration_blocks(self):
        """Overlapping a TAP registry path and not merging it must be refused."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sources, prefix, package = client_fixture(root)
            candidate = root / 'out' / 'plain.wotmod'
            candidate.parent.mkdir(parents=True)
            with zipfile.ZipFile(candidate, 'x', zipfile.ZIP_STORED) as archive:
                archive.writestr('meta.xml', PLAIN_META)
                archive.writestr('res/' + VEHICLES + 'ussr/list.xml', tap_listing('ussr', 9001))
            report = {'wotmod': {'path': str(candidate)},
                      'compatibility': {'required': False,
                                        'installation': {'disable': []}}}
            check = verify_delivery_compatibility(report, sources)
            self.assertEqual(check['status'], 'blocked')
            self.assertTrue(check['tap']['detected'])
            self.assertEqual(check['tap']['merged'], 0)
            messages = ' '.join(error.get('message', '') for error in check['errors'])
            self.assertIn('检测到 TAP 且候选与 TAP 存在重叠资源', messages)
            self.assertIn(str(package.resolve()), messages)

    def test_nation_outside_tap_coverage_coexists(self):
        """TAP carries five nations; a car from another one shares no path with it."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sources, prefix, package = client_fixture(root)
            candidate = root / 'out' / 'japan.wotmod'
            candidate.parent.mkdir(parents=True)
            with zipfile.ZipFile(candidate, 'x', zipfile.ZIP_STORED) as archive:
                archive.writestr('meta.xml', PLAIN_META)
                archive.writestr('res/' + VEHICLES + 'japan/list.xml', tap_listing('japan', 9002))
            report = {'wotmod': {'path': str(candidate)},
                      'compatibility': {'required': False,
                                        'installation': {'disable': []}}}
            check = verify_delivery_compatibility(report, sources)
            self.assertEqual(check['status'], 'ready', summary_text(check))
            self.assertTrue(check['tap']['detected'])
            self.assertFalse(check['tap']['overlap'])
            self.assertIn('可并存，无需整合', ' '.join(check.get('notices', [])))

    def test_no_tap_keeps_the_single_file_export(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sources, prefix, package = client_fixture(root, tap=False)
            self.assertIsNone(package)
            out = root / 'PlainExport'
            report = export_tap(rig(1), sources, 'uk', 'Host', 'PlainVehicle', out, bind=False)
            check = report['compatibility_check']
            self.assertEqual(check['status'], 'ready', summary_text(check))
            self.assertFalse(check['tap']['detected'])
            self.assertEqual(check['tap']['merged'], 0)
            self.assertEqual(check['tap']['verified_members'], [])
            self.assertEqual([item.name for item in out.iterdir() if item.is_file()],
                             ['PlainVehicle.wotmod'])
            self.assertEqual(sorted(item.name for item in out.iterdir()),
                             sorted(['PlainVehicle.wotmod', WORK_DIR, DEBUG_DIR]))
            self.assertFalse(report['delivery']['disable_before_install'])
            self.assertFalse((report['compatibility'] or {}).get('required'))


if __name__ == '__main__':
    unittest.main()
