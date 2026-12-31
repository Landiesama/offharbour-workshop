import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from tank_workshop.vehicle_registry_installation import synchronize_vehicle_registries


class LooseVehicleInstallationTest(unittest.TestCase):
    def test_preserves_records_is_idempotent_and_checks_conflicts_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefix = 'scripts/item_defs/vehicles/china/'
            listing = root / prefix / 'list.xml'
            gun = root / prefix / 'components/guns.xml'
            gun.parent.mkdir(parents=True)
            original = b'<root><Old><id>1</id></Old></root>'
            listing.write_bytes(original)
            gun.write_bytes(b'<root><ids><Existing>31</Existing></ids></root>')
            package = root / 'candidate.wotmod'
            with ZipFile(package, 'w') as z:
                z.writestr('res/' + prefix + 'list.xml',
                           '<root><Old><id>99</id></Old><NewTank><id>2</id></NewTank></root>')
                z.writestr('res/' + prefix + 'components/guns.xml',
                           '<root><ids><Gun_NewTank_Main>31</Gun_NewTank_Main></ids>'
                           '<shared><Gun_NewTank_Main><power>1</power></Gun_NewTank_Main></shared></root>')
            def sync():
                return synchronize_vehicle_registries(package, SimpleNamespace(loose=root),
                                                      'china', 'NewTank', root / 'backup')
            with self.assertRaisesRegex(ValueError, 'ID collision'):
                sync()
            self.assertEqual(listing.read_bytes(), original)
            gun.write_bytes(b'<root><ids><Existing>32</Existing></ids></root>')
            result = sync()
            self.assertEqual(len(result['updated']), 2)
            self.assertEqual((Path(result['backup']) / prefix / 'list.xml').read_bytes(), original)
            self.assertEqual(ET.parse(listing).findtext('Old/id'), '1')
            self.assertEqual(ET.parse(listing).findtext('NewTank/id'), '2')
            self.assertEqual(ET.parse(gun).findtext('shared/Gun_NewTank_Main/power'), '1')
            self.assertEqual(sync()['updated'], [])
