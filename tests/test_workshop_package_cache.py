"""Package cache: unpack once, then only stat inputs until a package changes."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
import zipfile
from pathlib import Path

from tank_workshop import package_cache
from tank_workshop.component_library import parts_index
from tank_workshop.vehicles import ClientSources

LISTING = ('<root><Host><id>10</id><userString>Host</userString><level>1</level>'
           '<tags>mediumTank</tags></Host></root>')

PART = {'nation': 'uk', 'vehicle': 'Host', 'role': 'hull', 'label': 'Hull',
        'model': 'vehicles/british/Host/normal/lod0/Hull.model', 'origin': 'x'}


def client(root):
    packages = root / 'res' / 'packages'
    packages.mkdir(parents=True)
    with zipfile.ZipFile(packages / 'scripts.pkg', 'w') as archive:
        archive.writestr('scripts/item_defs/vehicles/uk/list.xml', LISTING)
    (root / 'mods' / '2.3.1.2').mkdir(parents=True)
    return root


class CountingLister:
    def __init__(self):
        self.calls = 0

    def __call__(self, sources, nation, vehicle):
        self.calls += 1
        return [dict(PART, vehicle=vehicle)]


class PackageCacheTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = client(Path(self.temporary.name) / 'client')
        cache = Path(self.temporary.name) / 'cache'
        previous = os.environ.get('TANK_WORKSHOP_CACHE')
        os.environ['TANK_WORKSHOP_CACHE'] = str(cache)
        self.addCleanup(lambda: os.environ.__setitem__('TANK_WORKSHOP_CACHE', previous)
                        if previous is not None else os.environ.pop('TANK_WORKSHOP_CACHE', None))
        self.cache = cache

    def test_second_launch_reads_the_cache_without_touching_packages(self):
        first = CountingLister()
        cold = parts_index(ClientSources(self.root), 'uk', first)
        self.assertGreater(first.calls, 0)
        self.assertTrue(package_cache.parts_path(ClientSources(self.root), 'uk').is_file())
        second = CountingLister()
        warm = parts_index(ClientSources(self.root), 'uk', second)
        self.assertEqual(second.calls, 0, 'a warm cache must not rescan packages')
        self.assertEqual(warm['hull'][0]['model'], cold['hull'][0]['model'])

    def test_installing_a_package_invalidates_the_cache(self):
        parts_index(ClientSources(self.root), 'uk', CountingLister())
        with zipfile.ZipFile(self.root / 'res' / 'packages' / 'vehicles_extra.pkg', 'w') as archive:
            archive.writestr('vehicles/x.dds', b'x')
        lister = CountingLister()
        parts_index(ClientSources(self.root), 'uk', lister)
        self.assertGreater(lister.calls, 0)

    def test_installed_mod_and_loose_xml_invalidate_the_cache(self):
        parts_index(ClientSources(self.root), 'uk', CountingLister())
        mod = self.root / 'mods' / '2.3.1.2' / 'addon.wotmod'
        with zipfile.ZipFile(mod, 'w') as archive:
            archive.writestr('res/scripts/item_defs/vehicles/uk/list.xml', LISTING)
        lister = CountingLister()
        parts_index(ClientSources(self.root), 'uk', lister)
        self.assertGreater(lister.calls, 0, 'a new mod must rebuild the catalog')

        parts_index(ClientSources(self.root), 'uk', CountingLister())
        loose = self.root / 'res_mods' / '2.3.1.2' / 'scripts' / 'item_defs' / 'vehicles' / 'uk' / 'list.xml'
        loose.parent.mkdir(parents=True)
        loose.write_text(LISTING, encoding='utf-8')
        lister = CountingLister()
        parts_index(ClientSources(self.root), 'uk', lister)
        self.assertGreater(lister.calls, 0, 'a loose override must rebuild the catalog')

    def test_stale_or_foreign_cache_files_are_ignored(self):
        sources = ClientSources(self.root)
        parts_index(sources, 'uk', CountingLister())
        target = package_cache.parts_path(sources, 'uk')
        payload = target.read_text(encoding='utf-8')
        for broken in (payload.replace('"version": 2', '"version": 1'),
                       payload.replace('"fingerprint": "', '"fingerprint": "deadbeef'),
                       'not json at all'):
            with self.subTest(broken=broken[:24]):
                target.write_text(broken, encoding='utf-8')
                lister = CountingLister()
                parts_index(ClientSources(self.root), 'uk', lister)
                self.assertGreater(lister.calls, 0)

    def test_fingerprint_is_stable_and_changes_with_content(self):
        sources = ClientSources(self.root)
        first = package_cache.fingerprint(sources)
        self.assertEqual(first, package_cache.fingerprint(ClientSources(self.root)))
        with zipfile.ZipFile(self.root / 'res' / 'packages' / 'scripts.pkg', 'a') as archive:
            archive.writestr('scripts/item_defs/vehicles/uk/components/guns.xml', '<root/>')
        self.assertNotEqual(first, package_cache.fingerprint(ClientSources(self.root)))

    def test_sources_without_packages_never_write_cache(self):
        class Bare:
            pass
        self.assertIsNone(package_cache.fingerprint(Bare()))
        self.assertIsNone(package_cache.store_parts(Bare(), 'uk', {}))
        self.assertIsNone(package_cache.load_parts(Bare(), 'uk'))


if __name__ == '__main__':
    unittest.main()
