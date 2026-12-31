import tempfile,unittest,zipfile,copy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import xml.etree.ElementTree as ET
from tank_workshop.vehicles import ClientSources,clone_host,export_clone
from tank_workshop.native import parse_xml

class VehicleTests(unittest.TestCase):
    def test_large_xml_layout_preserves_numbers_mixed_content_and_input(self):
        from tank_workshop.vehicles import serialize_xml
        root=ET.fromstring('<root xmlns:xmlref="http://bwt/xmlref"><speedLimits><forward>59.6</forward><backward>15</backward></speedLimits><gun>shared<reloadTime>35.5</reloadTime></gun></root>')
        for i in range(4000):ET.SubElement(root,'record_'+str(i)).text='1.25'
        before=ET.tostring(root);raw=serialize_xml(root);decoded=ET.fromstring(raw)
        self.assertGreater(len(raw.splitlines()),4000);self.assertLess(max(map(len,raw.splitlines())),200)
        self.assertEqual(decoded.findtext('speedLimits/forward'),'59.6');self.assertEqual(decoded.find('gun').text,'shared')
        self.assertEqual(decoded.findtext('gun/reloadTime'),'35.5');self.assertEqual(before,ET.tostring(root))
        self.assertTrue(raw.endswith(b'\n'))
    def fixture(self,root,siege=False):
        packages=root/'res'/'packages';packages.mkdir(parents=True)
        prefix='scripts/item_defs/vehicles/uk/'
        listing='<root><Host><id>10</id><userString>Host</userString><level>1</level><tags>mediumTank HD earn_crystals</tags></Host></root>'
        vehicle='<root><hull><maxHealth>100</maxHealth><armor><armor_1>50<vehicleDamageFactor>0</vehicleDamageFactor></armor_1></armor></hull><chassis><Chassis_Host><hullPosition>0 1 0</hullPosition></Chassis_Host></chassis><turrets0><Turret_Host><gunPosition>0 1 0</gunPosition><guns><Gun_Host>shared<reloadTime>8</reloadTime></Gun_Host></guns></Turret_Host></turrets0><physics><detailed><chassis><Chassis_Host><grounds>4</grounds></Chassis_Host></chassis></detailed></physics></root>'
        data={'list.xml':listing,'Host.xml':vehicle,'components/chassis.xml':'<root><ids><Chassis_Host>1</Chassis_Host></ids></root>','components/turrets.xml':'<root><ids><Turret_Host>2</Turret_Host></ids></root>','components/guns.xml':'<root><ids><Gun_Host>3</Gun_Host></ids><shared><Gun_Host><shots/></Gun_Host></shared></root>'}
        if siege:
            data['list.xml']=listing.replace('mediumTank HD','mediumTank HD siegeMode')
            data['Host.xml']=vehicle.replace('</root>','<siege_mode>enabled</siege_mode></root>')
            data['Host_siege_mode.xml']='<root><chassis><Chassis_Host/></chassis><turrets0><Turret_Host><guns><Gun_Host>shared</Gun_Host></guns></Turret_Host></turrets0></root>'
        with zipfile.ZipFile(packages/'scripts.pkg','w') as z:
            for name,xml in data.items():z.writestr(prefix+name,xml)
        return ClientSources(root),prefix
    def test_clone_preserves_base_and_own_text(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);s,prefix=self.fixture(root);result=clone_host(s,'uk','Host','NewTank',display_name='新车',level=5,health=500)
            self.assertEqual(result['listing'].find('Host/id').text,'10');self.assertEqual(len(result['component_ids']),2)
            v=result['vehicle_xml'];ch=v.find('chassis')[0].tag
            self.assertIsNotNone(v.find('physics/detailed/chassis/'+ch))
            self.assertEqual(v.find('hull/armor/armor_1').text,'50')
            self.assertEqual(v.find('turrets0')[0].find('guns/Gun_Host').text,'shared')
            self.assertEqual(v.findtext('hull/maxHealth'),'500')
            self.assertEqual(result['registries']['chassis'].find('ids/Chassis_Host').text,'1')
            self.assertEqual(result['listing'].findtext('NewTank/shortUserString'),'新车')
            self.assertIn('earn_crystals',result['listing'].findtext('NewTank/tags'))
            for raw in result['files'].values():ET.fromstring(raw)
            with self.assertRaises(ValueError):clone_host(s,'uk','Host','Host')
    def test_clone_copies_and_remaps_siege_mode_sidecar(self):
        with tempfile.TemporaryDirectory() as d:
            s,prefix=self.fixture(Path(d),siege=True)
            result=clone_host(s,'uk','Host','NewTank')
            path=prefix+'NewTank_siege_mode.xml'
            self.assertIn(path,result['files'])
            sidecar=ET.fromstring(result['files'][path])
            chassis=result['vehicle_xml'].find('chassis')[0].tag
            turret=result['vehicle_xml'].find('turrets0')[0].tag
            self.assertIsNotNone(sidecar.find('chassis/'+chassis))
            self.assertIsNotNone(sidecar.find('turrets0/'+turret))
            self.assertIsNone(sidecar.find('chassis/Chassis_Host'))
            self.assertIsNone(sidecar.find('turrets0/Turret_Host'))
    def test_siege_mode_marker_without_sidecar_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            s,prefix=self.fixture(Path(d),siege=True)
            with zipfile.ZipFile(s.scripts,'r') as z:members={n:z.read(n) for n in z.namelist() if n!=prefix+'Host_siege_mode.xml'}
            replacement=s.scripts.with_suffix('.tmp')
            with zipfile.ZipFile(replacement,'w') as z:
                for n,raw in members.items():z.writestr(n,raw)
            replacement.replace(s.scripts);s=ClientSources(Path(d))
            with self.assertRaisesRegex(ValueError,'siegeMode'):
                clone_host(s,'uk','Host','NewTank')
    def test_level_range_includes_eleven(self):
        with tempfile.TemporaryDirectory() as d:
            s,prefix=self.fixture(Path(d))
            for level in (1,10,11):
                result=clone_host(s,'uk','Host','Tier'+str(level),level=level)
                entry=result['listing'].find('Tier'+str(level))
                self.assertEqual(entry.findtext('level'),str(level))
                if level>=10:self.assertIn('earn_crystals',entry.findtext('tags').split())
            for level in (0,12):
                with self.assertRaises(ValueError):clone_host(s,'uk','Host','Outside',level=level)
    def test_cross_tier_uses_registration_tags_without_changing_modules(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);s,prefix=self.fixture(root);listing=s.xml(prefix+'list.xml',True)
            donor=ET.SubElement(listing,'SameTier');ET.SubElement(donor,'id').text='12';ET.SubElement(donor,'level').text='5';ET.SubElement(donor,'tags').text='mediumTank HD tankRammer_class2_user improvedVentilation_class2_user'
            loose=root/'res_mods'/'2.3.1.2'/prefix/'list.xml';loose.parent.mkdir(parents=True);loose.write_bytes(ET.tostring(listing))
            result=clone_host(s,'uk','Host','CrossTier',level=5,vehicle_class='mediumTank')
            self.assertIn('tankRammer_class2_user',result['listing'].findtext('CrossTier/tags').split())
            self.assertIsNotNone(result['vehicle_xml'].find('turrets0')[0].find('guns/Gun_Host'))
            self.assertEqual(result['host'],'Host')
    def test_new_vehicle_removes_collector_purchase_gate_only_from_clone(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);s,prefix=self.fixture(root);listing=s.xml(prefix+'list.xml',True)
            listing.find('Host/tags').text+=' collectorVehicle'
            ET.SubElement(listing.find('Host'),'notInShop').text='true'
            loose=root/'res_mods'/'2.3.1.2'/prefix/'list.xml';loose.parent.mkdir(parents=True);loose.write_bytes(ET.tostring(listing))
            result=clone_host(s,'uk','Host','DirectBuy',price=1000,level=1,vehicle_class='mediumTank')
            self.assertIn('collectorVehicle',result['listing'].findtext('Host/tags').split())
            self.assertIsNotNone(result['listing'].find('Host/notInShop'))
            entry=result['listing'].find('DirectBuy')
            self.assertNotIn('collectorVehicle',entry.findtext('tags').split());self.assertIn('secret',entry.findtext('tags').split())
            self.assertIsNone(entry.find('notInShop'));self.assertEqual(entry.findtext('price'),'1000');self.assertEqual(len(entry.find('price')),0)
    def test_package_directory_index_refreshes_after_archive_update(self):
        with tempfile.TemporaryDirectory() as d:
            s,prefix=self.fixture(Path(d));self.assertTrue(s.archive_contains(s.scripts,prefix+'Host.xml'))
            self.assertFalse(s.archive_contains(s.scripts,'new_resource.txt'))
            with zipfile.ZipFile(s.scripts,'a') as z:z.writestr('new_resource.txt',b'added')
            self.assertTrue(s.archive_contains(s.scripts,'new_resource.txt'));self.assertEqual(s.read('new_resource.txt')[0],b'added')
    def test_overlay_union_preserves_mods(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);s,prefix=self.fixture(root);mods=root/'mods'/'2.3.1.2';mods.mkdir(parents=True)
            with zipfile.ZipFile(mods/'addon.wotmod','w') as z:
                z.writestr('res/'+prefix+'list.xml','<root><ModVehicle><id>11</id><tags>heavyTank</tags></ModVehicle></root>')
            s=ClientSources(root);result=clone_host(s,'uk','Host','NewTank')
            self.assertIsNotNone(result['listing'].find('Host'));self.assertIsNotNone(result['listing'].find('ModVehicle'))
    def test_export_isolated(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);s,prefix=self.fixture(root);before=(s.scripts).read_bytes()
            result=export_clone(s,'uk','Host','NewTank',root/'output')
            self.assertTrue(Path(result['package']['path']).is_file());self.assertEqual(s.scripts.read_bytes(),before)
            self.assertFalse(result['game_tested'])
    def test_packed_text_and_namespace_normalization(self):
        class Reader:
            def read(self,stream):
                r=ET.Element('root');ns=ET.SubElement(r,'xmlns:xmlref');ns.text='http://bwt/xmlref'
                a=ET.SubElement(r,'tags');a.text='^radioman';b=ET.SubElement(r,'notInShop');b.text='1';g=ET.SubElement(r,'gun');g.text='^shared';ET.SubElement(g,'reloadTime').text='8'
                self.type_map={id(a):5,id(b):4,id(g):5};return r
        with patch('tank_workshop.native._BW',SimpleNamespace(Reader=Reader)):
            root=parse_xml(b'\x45\x4e\xa1\x62',item_defs=True)
            self.assertEqual(root.get('xmlns:xmlref'),'http://bwt/xmlref');self.assertEqual(root.findtext('tags'),'radioman');self.assertEqual(root.findtext('notInShop'),'true');self.assertEqual(root.findtext('gun'),'shared')
            ET.fromstring(ET.tostring(root))

if __name__=='__main__':unittest.main()
