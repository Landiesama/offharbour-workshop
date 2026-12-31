"""Battle turret/gun joints private to the new vehicle; client resources stay read-only."""
import copy
import hashlib
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET

from tank_workshop.battle_mount import apply_battle_turret_joint, battle_turret_joint_visual
from tank_workshop.component_library import list_vehicle_parts
from tank_workshop.native import packed_module, parse_xml
from tank_workshop.native_assembly import export_native_vehicle
from tank_workshop.vehicles import ClientSources

HULL_NORMAL = 'vehicles/russian/R45_IS-7/normal/lod0/Hull.model'
HULL_CRASH = 'vehicles/russian/R45_IS-7/crash/lod0/Hull.model'
TURRET_NORMAL = 'vehicles/russian/R45_IS-7/normal/lod0/Turret_01.model'
TURRET_CRASH = 'vehicles/russian/R45_IS-7/crash/lod0/Turret_01.model'
GUN_NORMAL = 'vehicles/russian/R52_Object_261/normal/lod0/Gun_01.model'


def _packed_visual(nodes, root_tag='root'):
    """Build a packed visual whose node transforms are float32 arrays."""
    root = ET.Element(root_tag)
    transforms = []
    for identifier, row3 in nodes:
        node = ET.SubElement(root, 'node')
        ET.SubElement(node, 'identifier').text = identifier
        transform = ET.SubElement(node, 'transform')
        values = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0] + list(row3)
        transform.text = ' '.join(repr(float(value)) for value in values)
        transforms.append(transform)
    module = packed_module()
    return module.pack_full(root, {id(item): 3 for item in transforms})


def _packed_model(reference):
    root = ET.Element('root')
    ET.SubElement(root, 'materialNames')
    box = ET.SubElement(root, 'visibilityBox')
    ET.SubElement(box, 'min').text = '-1 -1 -1'
    ET.SubElement(box, 'max').text = '1 1 1'
    ET.SubElement(root, 'tank').text = '1'
    ET.SubElement(root, 'nodefullVisual').text = reference
    ET.SubElement(root, 'parent').text = reference + '.lod1'
    ET.SubElement(root, 'extent').text = '32'
    return packed_module().pack_full(root, {})


class Sources:
    """Minimal read-only source layer over an in-memory resource map."""

    def __init__(self, files):
        self.files = {path: bytes(raw) for path, raw in files.items()}
        self.before = {path: hashlib.sha256(raw).hexdigest() for path, raw in self.files.items()}

    def read(self, rel):
        rel = rel.replace('\\', '/')
        if rel not in self.files:
            raise FileNotFoundError(rel)
        return self.files[rel], 'fixture'

    def xml(self, rel, merged=False):
        return parse_xml(self.read(rel)[0])


def _primitives(seed):
    """Stand-in geometry: the client resolves <model>.primitives_processed next to
    the model, so every privatised model must ship one."""
    return b'PRIM' + seed.encode('utf-8') + b'\x00' * 32


def _resources():
    return {
        HULL_NORMAL: _packed_model('vehicles/russian/R45_IS-7/normal/lod0/Hull'),
        HULL_NORMAL[:-len('.model')] + '.primitives_processed': _primitives('hull-normal'),
        HULL_NORMAL[:-len('.model')] + '.visual_processed': _packed_visual(
            [('Scene Root', (0, 0, 0)), ('HP_Fire_1', (0, 0.33634, -1.86371)),
             ('HP_turretJoint', (0, 0.715476, 0.6685))]),
        HULL_CRASH: _packed_model('vehicles/russian/R45_IS-7/crash/lod0/Hull'),
        HULL_CRASH[:-len('.model')] + '.primitives_processed': _primitives('hull-crash'),
        HULL_CRASH[:-len('.model')] + '.visual_processed': _packed_visual(
            [('Scene Root', (0, 0, 0)), ('^lod0', (0, 0, 0)),
             ('HP_turretJoint', (0, 0.715476, 0.6685))]),
        TURRET_NORMAL: _packed_model('vehicles/russian/R45_IS-7/normal/lod0/Turret_01'),
        TURRET_NORMAL[:-len('.model')] + '.primitives_processed': _primitives('turret-normal'),
        TURRET_NORMAL[:-len('.model')] + '.visual_processed': _packed_visual(
            [('Scene Root', (0, 0, 0)), ('HP_gunJoint', (0, 0.20942, 0.8174)),
             ('turret_01', (0, -1.612197, -0.6685))]),
        TURRET_CRASH: _packed_model('vehicles/russian/R45_IS-7/crash/lod0/Turret_01'),
        TURRET_CRASH[:-len('.model')] + '.primitives_processed': _primitives('turret-crash'),
        TURRET_CRASH[:-len('.model')] + '.visual_processed': _packed_visual(
            [('Scene Root', (0, 0, 0)), ('HP_gunJoint', (0, 0.209449, 0.817365)),
             ('turret_01', (0, -1.612168, -0.668535))]),
        GUN_NORMAL: _packed_model('vehicles/russian/R52_Object_261/normal/lod0/Gun_01'),
        GUN_NORMAL[:-len('.model')] + '.visual_processed': _packed_visual(
            [('Scene Root', (0, 0, 0)), ('HP_gunFire', (0, 0.014167, 5.950889))]),
    }


def _vehicle_xml():
    return ET.fromstring(
        '<Sky><hull><maxHealth>2400</maxHealth><models>'
        '<undamaged>' + HULL_NORMAL + '</undamaged>'
        '<destroyed>' + HULL_CRASH + '</destroyed>'
        '<exploded>' + HULL_CRASH + '</exploded><sets/></models>'
        '<turretPositions><turret>0 0.715476 0.668500</turret></turretPositions></hull>'
        '<turrets0><Turret_01><models>'
        '<undamaged>' + TURRET_NORMAL + '</undamaged>'
        '<destroyed>' + TURRET_CRASH + '</destroyed>'
        '<exploded>' + TURRET_CRASH + '</exploded></models>'
        '<guns><Gun_01><models><undamaged>' + GUN_NORMAL + '</undamaged></models>'
        '</Gun_01></guns></Turret_01></turrets0></Sky>')


def _joint(rows_bytes, identifier):
    root = parse_xml(rows_bytes)
    for node in root.iter('node'):
        if (node.findtext('identifier') or '').strip() == identifier:
            return [float(value) for value in node.findtext('transform').split()]
    raise AssertionError('missing ' + identifier)


def _matrix_of(rows_bytes):
    root = parse_xml(rows_bytes)
    return {(node.findtext('identifier') or '').strip(): node.findtext('transform')
            for node in root.iter('node') if node.find('transform') is not None}


class BattleMountTests(unittest.TestCase):
    def apply(self, settings, name='Test_Sky'):
        sources = Sources(_resources())
        vehicle = _vehicle_xml()
        report = apply_battle_turret_joint(SimpleNamespace(settings=settings), vehicle, sources, name)
        return report, vehicle, sources

    def test_equal_request_generates_no_private_files(self):
        for settings in ({}, {'battle_mount': {'turret_joint_y': 0.715476}},
                         {'battle_mount': {'turret_joint': [0, 0.715476, 0.6685]}}):
            with self.subTest(settings=settings):
                report, vehicle, sources = self.apply(settings)
                self.assertFalse(report['enabled'])
                self.assertEqual(report['private_files'], {})
                self.assertEqual(report['private_paths'], [])
                self.assertEqual(vehicle.findtext('hull/models/undamaged'), HULL_NORMAL)
                self.assertEqual({path: hashlib.sha256(raw).hexdigest()
                                  for path, raw in sources.files.items()}, sources.before)

    def test_hull_y_change_is_minimal_bytes_on_both_states(self):
        report, vehicle, sources = self.apply({'battle_mount': {'turret_joint_y': 8.715476}})
        self.assertTrue(report['enabled'])
        private = report['private_files']
        self.assertEqual(sorted(private), [
            'vehicles/russian/Test_Sky/crash/lod0/Hull.model',
            'vehicles/russian/Test_Sky/crash/lod0/Hull.primitives_processed',
            'vehicles/russian/Test_Sky/crash/lod0/Hull.visual_processed',
            'vehicles/russian/Test_Sky/normal/lod0/Hull.model',
            'vehicles/russian/Test_Sky/normal/lod0/Hull.primitives_processed',
            'vehicles/russian/Test_Sky/normal/lod0/Hull.visual_processed'])
        for basis, source in (('normal', HULL_NORMAL), ('crash', HULL_CRASH)):
            visual_source = source[:-len('.model')] + '.visual_processed'
            original = sources.before[visual_source]
            patched = private[visual_source.replace('R45_IS-7', 'Test_Sky')]
            self.assertEqual(len(patched), len(sources.files[visual_source]))
            self.assertEqual(hashlib.sha256(sources.files[visual_source]).hexdigest(),
                             sources.before[visual_source])
            self.assertEqual(_joint(patched, 'HP_turretJoint')[9:12], [0.0, 8.715476, 0.6685])
            original_matrix = _matrix_of(sources.files[visual_source])
            patched_matrix = _matrix_of(patched)
            self.assertEqual(set(original_matrix), set(patched_matrix))
            for identifier, text in original_matrix.items():
                if identifier != 'HP_turretJoint':
                    self.assertEqual(patched_matrix[identifier], text)
            difference = [index for index in range(len(patched))
                          if patched[index] != sources.files[visual_source][index]]
            self.assertEqual(len(difference), 4)
            offset = report['joints']['hull']['variants'][basis]['patch']['matrix_offset']
            self.assertEqual(difference, list(range(offset + 40, offset + 44)))
            self.assertEqual(report['joints']['hull']['variants'][basis]['style'],
                             'preserved_original_flat')
        self.assertEqual(report['joints']['turret']['changed'], False)
        self.assertEqual(vehicle.findtext('hull/models/undamaged'),
                         'vehicles/russian/Test_Sky/normal/lod0/Hull.model')
        self.assertEqual(vehicle.findtext('hull/models/destroyed'),
                         'vehicles/russian/Test_Sky/crash/lod0/Hull.model')
        self.assertEqual(vehicle.findtext('hull/models/exploded'),
                         'vehicles/russian/Test_Sky/crash/lod0/Hull.model')
        self.assertIsNotNone(vehicle.find('hull/models/sets'))
        self.assertEqual(vehicle.findtext('turrets0/Turret_01/models/undamaged'), TURRET_NORMAL)
        self.assertEqual(report['changed_states'], {'hull': ['destroyed', 'exploded', 'undamaged']})
        self.assertEqual(report['source_visual_sha256'],
                         sources.before[HULL_NORMAL[:-len('.model')] + '.visual_processed'])
        self.assertTrue(report['crash_state_private'])
        self.assertTrue(report['joints']['hull']['variants']['crash']['patch']['length_preserved'])

    def test_gun_joint_only_keeps_hull_shared_and_each_file_own_values(self):
        report, vehicle, sources = self.apply({'battle_mount': {'gun_joint_y': 0.5}})
        self.assertTrue(report['enabled'])
        self.assertFalse(report['joints']['hull']['changed'])
        self.assertEqual(report['joints']['hull']['changed_states'], [])
        self.assertEqual(vehicle.findtext('hull/models/undamaged'), HULL_NORMAL)
        self.assertEqual(vehicle.findtext('hull/models/destroyed'), HULL_CRASH)
        self.assertEqual(vehicle.findtext('turrets0/Turret_01/models/undamaged'),
                         'vehicles/russian/Test_Sky/normal/lod0/Turret_01.model')
        self.assertEqual(vehicle.findtext('turrets0/Turret_01/models/destroyed'),
                         'vehicles/russian/Test_Sky/crash/lod0/Turret_01.model')
        normal = report['private_files']['vehicles/russian/Test_Sky/normal/lod0/Turret_01.visual_processed']
        crash = report['private_files']['vehicles/russian/Test_Sky/crash/lod0/Turret_01.visual_processed']
        self.assertEqual(_joint(normal, 'HP_gunJoint')[9:12], [0.0, 0.5, 0.8174])
        self.assertEqual(_joint(crash, 'HP_gunJoint')[9:12], [0.0, 0.5, 0.817365])
        self.assertEqual(len(report['private_files']), 6)
        self.assertEqual(sorted(name for name in report['private_files']
                                if name.endswith('.primitives_processed')),
                         ['vehicles/russian/Test_Sky/crash/lod0/Turret_01.primitives_processed',
                          'vehicles/russian/Test_Sky/normal/lod0/Turret_01.primitives_processed'])
        self.assertIn('vehicles/russian/Test_Sky/crash/lod0/Turret_01.model', report['private_files'])
        crash_original = sources.files[TURRET_CRASH[:-len('.model')] + '.visual_processed']
        self.assertEqual(len(crash), len(crash_original))
        self.assertEqual(len([index for index in range(len(crash))
                              if crash[index] != crash_original[index]]), 4)
        self.assertEqual(report['joints']['turret']['variants']['crash']['before_row3'][1], 0.209449)

    def test_both_joints_and_full_vector_targets(self):
        report, vehicle, _sources = self.apply(
            {'battle_mount': {'turret_joint': [0, 8.715476, 0.6685], 'gun_joint': [0, 0.5, 0.9]}})
        self.assertEqual(len(report['private_files']), 12)
        hull_normal = report['private_files']['vehicles/russian/Test_Sky/normal/lod0/Hull.visual_processed']
        turret_crash = report['private_files']['vehicles/russian/Test_Sky/crash/lod0/Turret_01.visual_processed']
        self.assertEqual(_joint(hull_normal, 'HP_turretJoint')[9:12], [0.0, 8.715476, 0.6685])
        self.assertEqual(_joint(turret_crash, 'HP_gunJoint')[9:12], [0.0, 0.5, 0.9])
        self.assertTrue(report['crash_state_private'])
        self.assertEqual(report['write_style'], 'in_place_float32_minimal_bytes')

    def test_private_models_point_at_private_visuals(self):
        report, _vehicle, _sources = self.apply({'battle_mount': {'turret_joint_y': 8.715476}})
        for path, raw in report['private_files'].items():
            if not path.endswith('.model'):
                continue
            root = parse_xml(raw)
            expected = path[:-len('.model')]
            self.assertEqual(root.findtext('nodefullVisual'), expected)
            self.assertEqual(root.findtext('tank'), '1')
            self.assertEqual(root.findtext('extent'), '32')

    def test_ambiguous_matrix_is_rejected_not_guessed(self):
        sources = Sources(_resources())
        visual = HULL_NORMAL[:-len('.model')] + '.visual_processed'
        sources.files[visual] = _packed_visual(
            [('HP_turretJoint', (0, 0.715476, 0.6685)), ('Dup_Joint', (0, 0.715476, 0.6685))])
        vehicle = _vehicle_xml()
        with self.assertRaisesRegex(ValueError, '命中2处'):
            apply_battle_turret_joint(SimpleNamespace(settings={'battle_mount': {'turret_joint_y': 8.715476}}),
                                      vehicle, sources, 'Test_Sky')
        self.assertEqual(vehicle.findtext('hull/models/undamaged'), HULL_NORMAL)

    def test_read_only_reference_api(self):
        sources = Sources(_resources())
        info = battle_turret_joint_visual(sources, HULL_NORMAL)
        self.assertEqual(info['row3'], [0.0, 0.715476, 0.6685])
        self.assertEqual(info['style'], 'preserved_original_flat')
        self.assertEqual(info['source_visual_sha256'], sources.before[visual := HULL_NORMAL[:-len('.model')]
                                                                        + '.visual_processed'])
        gun = battle_turret_joint_visual(sources, GUN_NORMAL, 'HP_gunFire')
        self.assertEqual(gun['row3'], [0.0, 0.014167, 5.950889])


class BattleMountPackageTests(unittest.TestCase):
    """The private pair must reach the final wotmod with ordinary ZIP32 headers."""

    prefix = 'scripts/item_defs/vehicles/ussr/'

    def fixture(self, root):
        packages = root / 'res' / 'packages'
        packages.mkdir(parents=True)
        resources = _resources()
        data = {
            self.prefix + 'list.xml':
                '<root><Host><id>10</id><level>10</level><tags>heavyTank HD collectorVehicle</tags>'
                '<notInShop>true</notInShop></Host>'
                '<Donor><id>11</id><level>10</level><tags>SPG HD</tags></Donor></root>',
            self.prefix + 'Host.xml':
                '<root><hull><maxHealth>2400</maxHealth><models>'
                '<undamaged>' + HULL_NORMAL + '</undamaged>'
                '<destroyed>' + HULL_CRASH + '</destroyed>'
                '<exploded>' + HULL_CRASH + '</exploded><sets/></models>'
                '<armor><front>150</front></armor></hull>'
                '<engines><Engine>shared</Engine></engines><radios><Radio>shared</Radio></radios>'
                '<chassis><Chassis_Host><models><undamaged>vehicles/russian/Chassis_Host.model</undamaged>'
                '</models><hullPosition>0 1 0</hullPosition></Chassis_Host></chassis>'
                '<turrets0><Turret_Host><models>'
                '<undamaged>' + TURRET_NORMAL + '</undamaged>'
                '<destroyed>' + TURRET_CRASH + '</destroyed>'
                '<exploded>' + TURRET_CRASH + '</exploded></models>'
                '<gunPosition>0 0.7 1.2</gunPosition><guns><Gun_Host>shared'
                '<pitchLimits><min>-6</min><max>18</max><custom>host</custom></pitchLimits>'
                '</Gun_Host></guns></Turret_Host></turrets0><physics><detailed><chassis>'
                '<Chassis_Host><grounds>4</grounds></Chassis_Host></chassis></detailed></physics></root>',
            self.prefix + 'Donor.xml':
                '<root><turrets0><Turret_Donor><gunPosition>0 9 9</gunPosition><guns>'
                '<_180mm_B_1_P>shared<reloadTime>35</reloadTime></_180mm_B_1_P></guns></Turret_Donor>'
                '</turrets0></root>',
            self.prefix + 'components/chassis.xml': '<root><ids><Chassis_Host>1</Chassis_Host></ids><shared/></root>',
            self.prefix + 'components/turrets.xml': '<root><ids><Turret_Host>2</Turret_Host></ids><shared/></root>',
            self.prefix + 'components/guns.xml':
                '<root><ids><Gun_Host>3</Gun_Host><_180mm_B_1_P>4</_180mm_B_1_P></ids>'
                '<shared><Gun_Host><models><undamaged>' + GUN_NORMAL + '</undamaged></models>'
                '<shots><HostShell/></shots></Gun_Host>'
                '<_180mm_B_1_P><models><undamaged>vehicles/russian/DonorGun.model</undamaged></models>'
                '<shots><HE/><AP/></shots><sound>Obj261Sound</sound></_180mm_B_1_P></shared></root>',
            self.prefix + 'components/shells.xml':
                '<root><HostShell><id>20</id></HostShell><HE><id>21</id></HE><AP><id>22</id></AP></root>',
        }
        for name in ('Chassis_Host', 'DonorGun'):
            base = 'vehicles/russian/' + name
            data[base + '.model'] = _packed_model(base)
            data[base + '.visual_processed'] = _packed_visual([('Scene Root', (0, 0, 0))])
            data[base + '.primitives_processed'] = b'native opaque primitives'
        for path in (HULL_NORMAL, HULL_CRASH, TURRET_NORMAL, TURRET_CRASH, GUN_NORMAL):
            data[path[:-len('.model')] + '.primitives_processed'] = b'native opaque primitives'
        data.update(resources)
        with zipfile.ZipFile(packages / 'scripts.pkg', 'w') as archive:
            for rel, raw in data.items():
                archive.writestr(rel, raw)
        sources = ClientSources(root)
        parts = [part for part in list_vehicle_parts(sources, 'ussr', 'Host') if part['role'] != 'gun']
        parts += [part for part in list_vehicle_parts(sources, 'ussr', 'Donor') if part['role'] == 'gun']
        scene = SimpleNamespace(settings={'native_parts': parts}, nodes={})
        return sources, scene

    def export(self, sources, scene, output):
        return export_native_vehicle(scene, sources, 'ussr', 'Host', 'Sky', output,
                                     display_name='IS-7 Sky', level=10, vehicle_class='heavyTank')

    def members(self, package):
        with zipfile.ZipFile(package) as archive:
            return sorted(name for name in archive.namelist() if not name.endswith('/') and name != 'meta.xml')

    def test_private_resources_join_final_package_with_zip32_headers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sources, scene = self.fixture(root)
            before = sources.scripts.read_bytes()
            # Baseline opts out of follow-garage explicitly, so it must stay a
            # pure clone with the shared host visuals and no private members.
            baseline = self.export(
                sources, SimpleNamespace(settings=dict(scene.settings, battle_mount={'separate': True})),
                root / 'base')
            self.assertFalse(baseline['battle_mount']['enabled'])
            self.assertEqual(baseline['battle_mount']['private_files'] if 'private_files' in baseline['battle_mount'] else {}, {})
            baseline_members = self.members(baseline['wotmod']['path'])
            self.assertFalse([name for name in baseline_members if name.startswith('res/vehicles/')])
            changed_scene = SimpleNamespace(
                settings=dict(scene.settings, battle_mount={'separate': True, 'turret_joint_y': 8.715476,
                                                            'gun_joint': [0, 0.5, 0.9]}))
            report = self.export(sources, changed_scene, root / 'out')
            members = self.members(report['wotmod']['path'])
            private = [name for name in members if name.startswith('res/vehicles/russian/Sky/')]
            self.assertEqual(len(private), 12)
            self.assertEqual(len(members), len(baseline_members) + 12)
            self.assertEqual(sources.scripts.read_bytes(), before)
            vehicle = ET.parse(root / 'out' / 'staging' / 'res' / (self.prefix + 'Sky.xml')).getroot()
            turret = vehicle.find('turrets0')[0]
            for state, basis in (('undamaged', 'normal'), ('destroyed', 'crash'), ('exploded', 'crash')):
                self.assertEqual(vehicle.findtext('hull/models/' + state),
                                 'vehicles/russian/Sky/' + basis + '/lod0/Hull.model')
                self.assertEqual(turret.findtext('models/' + state),
                                 'vehicles/russian/Sky/' + basis + '/lod0/Turret_01.model')
            with zipfile.ZipFile(report['wotmod']['path']) as archive, Path(report['wotmod']['path']).open('rb') as raw:
                normal_hull = archive.read('res/vehicles/russian/Sky/normal/lod0/Hull.visual_processed')
                self.assertEqual(_joint(normal_hull, 'HP_turretJoint')[9:12], [0.0, 8.715476, 0.6685])
                crash_turret = archive.read('res/vehicles/russian/Sky/crash/lod0/Turret_01.visual_processed')
                self.assertEqual(_joint(crash_turret, 'HP_gunJoint')[9:12], [0.0, 0.5, 0.9])
                self.assertEqual(parse_xml(archive.read('res/vehicles/russian/Sky/normal/lod0/Hull.model'))
                                 .findtext('nodefullVisual'), 'vehicles/russian/Sky/normal/lod0/Hull')
                for name in private:
                    info = archive.getinfo(name)
                    raw.seek(info.header_offset)
                    header = struct.unpack('<IHHHHHIIIHH', raw.read(30))
                    raw.read(header[9] + header[10])
                    self.assertEqual(header[1], 20)
                    self.assertEqual(header[3], zipfile.ZIP_STORED)
                    self.assertEqual(header[7], info.file_size)
                    self.assertEqual(header[8], info.file_size)
                    self.assertEqual(header[10], 0)
            self.assertEqual(report['resource_policy'], 'existence_only_plus_declared_battle_mount_copy')
            self.assertTrue(report['battle_mount']['crash_state_private'])
            self.assertEqual(report['battle_mount']['private_paths'],
                             sorted(name[len('res/'):] for name in private))


if __name__ == '__main__':
    unittest.main()
