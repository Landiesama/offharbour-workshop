import math
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

from tank_workshop.mobility_dynamics import DEFAULT_SOURCE, MobilityDynamics, load_mobility_source
from tank_workshop.mobility_performance import apply_mobility_performance, validate_mobility_performance


VEHICLE = '''<Tank>
    <speedLimits><forward>60</forward><backward>20</backward></speedLimits>
    <hull><weight>20000</weight></hull>
    <chassis><C><weight>5000</weight><terrainResistance>1 2 3</terrainResistance>
        <brakeForce>30000</brakeForce><maxClimbAngle>25</maxClimbAngle></C></chassis>
    <engines><E>shared</E></engines>
    <fuelTanks><F><weight>200</weight></F></fuelTanks>
    <radios><R><weight>50</weight></R></radios>
    <turrets0><T><weight>3000</weight><guns><G><weight>1000</weight></G></guns></T></turrets0>
    <physics><detailed><engines><E><smplEnginePower>630</smplEnginePower><smplFwMaxSpeed>60</smplFwMaxSpeed></E></engines>
        <chassis><C><grounds><soft><rollingFriction>.2</rollingFriction></soft>
        <firm><rollingFriction>.07</rollingFriction></firm><medium><rollingFriction>.1</rollingFriction></medium>
        </grounds></C></chassis></detailed></physics>
</Tank>'''
ENGINES = '<engines><shared><E><power>600</power><weight>750</weight></E></shared></engines>'


class Source:
    def __init__(self):
        self.entries = {
            'xx/Tank.xml': VEHICLE,
            'xx/components/engines.xml': ENGINES,
            'xx/Donor.xml': '<Tank><turrets0><DT><guns><DG><weight>2000</weight></DG></guns></DT></turrets0></Tank>',
        }

    def xml(self, rel, merged=False):
        return ET.fromstring(self.entries[rel.removeprefix('scripts/item_defs/vehicles/')])


def settings(**overrides):
    return dict(version=1, forward=60, backward=20, **overrides)


def scene(**overrides):
    return SimpleNamespace(settings={'mobility_performance': settings(**overrides)})


class MobilitySourceTest(unittest.TestCase):
    def test_parts_and_host_engine_mass(self):
        chosen = [{'role': 'hull', 'nation': 'xx', 'vehicle': 'Tank'},
                  {'role': 'gun', 'nation': 'xx', 'vehicle': 'Donor', 'label': 'DG'}]
        result = load_mobility_source(Source(), chosen)
        self.assertEqual(result['mass_kg'], 31000)
        self.assertEqual(result['power_hp'], 600)
        self.assertEqual(result['smpl_power'], 630)
        self.assertEqual(result['rolling'], (.07, .1, .2))
        self.assertEqual(result['terrain_resistance'], (1, 2, 3))
        self.assertEqual(result['notes'], [])

    def test_missing_data_returns_documented_defaults(self):
        result = load_mobility_source(Source(), [], nation='xx', host='Missing')
        for key, value in DEFAULT_SOURCE.items():
            self.assertEqual(result[key], value)
        self.assertTrue(result['notes'])


class MobilityDynamicsTest(unittest.TestCase):
    def test_power_mass_and_terrain_change_speed(self):
        def trial(terrain=0, **factors):
            model = MobilityDynamics(DEFAULT_SOURCE)
            return [model.step(.025, settings(**factors), terrain=terrain) for _ in range(160)][-1]

        baseline = trial()
        self.assertGreater(trial(power_factor=1.5)['speed_kmh'], baseline['speed_kmh'])
        self.assertLess(trial(mass_factor=1.5)['speed_kmh'], baseline['speed_kmh'])
        self.assertLess(trial(terrain=2)['reachable_speed_kmh'], baseline['reachable_speed_kmh'])
        self.assertLess(trial(terrain_factor=2)['reachable_speed_kmh'], baseline['reachable_speed_kmh'])
        self.assertEqual(trial(climb_angle=2)['speed_kmh'], 0)
        self.assertGreater(baseline['distance_delta_m'], 0)

    def test_reversal_and_braking_stop_without_overshoot(self):
        model = MobilityDynamics(DEFAULT_SOURCE)
        options = settings()
        for _ in range(4):
            model.step(1, options)
        first = model.step(.02, options, reverse=True)
        self.assertGreater(first['signed_speed_kmh'], 0)
        self.assertLess(first['acceleration_mps2'], 0)
        for _ in range(4):
            backwards = model.step(1, options, reverse=True)
        self.assertLess(backwards['signed_speed_kmh'], 0)
        self.assertLess(backwards['distance_delta_m'], 0)
        self.assertEqual(model.step(1, options, braking=True)['speed_kmh'], 0)
        model.reset()
        self.assertEqual(model.distance_m, 0)
        self.assertEqual(model.step(math.nan, options)['speed_kmh'], 0)


class MobilityExportTest(unittest.TestCase):
    def test_legacy_and_validation(self):
        vehicle = ET.fromstring('<Tank />')
        report = apply_mobility_performance(scene(), vehicle)
        self.assertEqual(report['paths'], ['speedLimits/forward', 'speedLimits/backward'])
        self.assertEqual(vehicle.findtext('speedLimits/backward'), '20')
        for value in (False, 0, math.inf, math.nan, 6):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_mobility_performance(settings(power_factor=value))

    def test_local_overrides_and_exact_total_mass(self):
        vehicle = ET.fromstring(VEHICLE)
        engines = ET.fromstring(ENGINES)
        report = apply_mobility_performance(
            scene(power_factor=1.5, mass_factor=1.1, terrain_factor=.5, brake_factor=1.2, climb_angle=32),
            vehicle, registries={'engines': engines})
        self.assertEqual(vehicle.findtext('engines/E'), 'shared')
        self.assertEqual(vehicle.findtext('engines/E/power'), '900')
        self.assertEqual(engines.findtext('shared/E/power'), '600')
        self.assertEqual(vehicle.findtext('physics/detailed/engines/E/smplEnginePower'), '945')
        self.assertEqual(vehicle.findtext('physics/detailed/engines/E/smplFwMaxSpeed'), '60')
        self.assertEqual(vehicle.findtext('hull/weight'), '23000')
        self.assertAlmostEqual(report['details']['mass_kg'], 33000)
        self.assertEqual(vehicle.findtext('chassis/C/terrainResistance'), '0.5 1 1.5')
        self.assertEqual(vehicle.findtext('physics/detailed/chassis/C/grounds/firm/rollingFriction'), '0.035')
        self.assertEqual(vehicle.findtext('chassis/C/brakeForce'), '36000')
        self.assertEqual(vehicle.findtext('chassis/C/maxClimbAngle'), '32')

    def test_materializes_remapped_shared_chassis_without_mutating_registry(self):
        vehicle = ET.fromstring(VEHICLE)
        chassis = vehicle.find('chassis/C')
        chassis.clear()
        chassis.tag = 'Private'
        chassis.text = 'shared'
        ET.SubElement(chassis, 'unlocks').text = 'local unlocks'
        vehicle.find('physics/detailed/chassis/C').tag = 'Private'
        chassis_registry = ET.fromstring(
            '<chassis><shared><C><weight>5000</weight><rotationSpeed>29</rotationSpeed>'
            '<terrainResistance>1 2 3</terrainResistance><brakeForce>30000</brakeForce>'
            '<models><undamaged>base.model</undamaged></models></C></shared></chassis>')
        source = Source()
        source.entries['xx/Tank.xml'] = '<Tank><chassis><C>shared</C></chassis></Tank>'
        registries = {'chassis': chassis_registry, 'engines': ET.fromstring(ENGINES)}
        before = ET.tostring(chassis_registry)
        report = apply_mobility_performance(
            scene(terrain_factor=2, brake_factor=1.2, climb_angle=32, mass_factor=1.1),
            vehicle, registries=registries, sources=source, nation='xx', host='Tank')
        self.assertEqual(report['details']['materialized_chassis'], 'Private')
        self.assertAlmostEqual(report['details']['mass_kg'], 33000)
        self.assertEqual(vehicle.findtext('chassis/Private/terrainResistance'), '2 4 6')
        self.assertEqual(vehicle.findtext('chassis/Private/brakeForce'), '36000')
        self.assertEqual(vehicle.findtext('chassis/Private/maxClimbAngle'), '32')
        self.assertEqual(vehicle.findtext('chassis/Private/rotationSpeed'), '29')
        self.assertEqual(vehicle.findtext('chassis/Private/models/undamaged'), 'base.model')
        self.assertEqual(vehicle.findtext('chassis/Private/unlocks'), 'local unlocks')
        self.assertEqual(vehicle.findtext('physics/detailed/chassis/Private/grounds/firm/rollingFriction'), '0.14')
        self.assertEqual(ET.tostring(chassis_registry), before)

    def test_invalid_detailed_ground_leaves_shared_reference_intact(self):
        vehicle = ET.fromstring(VEHICLE)
        chassis = vehicle.find('chassis/C')
        chassis.clear()
        chassis.text = 'shared'
        firm = vehicle.find('physics/detailed/chassis/C/grounds/firm')
        firm.remove(firm.find('rollingFriction'))
        table = ET.fromstring('<chassis><shared><C><terrainResistance>1 2 3</terrainResistance></C></shared></chassis>')
        original = ET.tostring(vehicle), ET.tostring(table)
        with self.assertRaisesRegex(ValueError, 'rollingFriction'):
            apply_mobility_performance(scene(terrain_factor=2), vehicle, registries={'chassis': table})
        self.assertEqual((ET.tostring(vehicle), ET.tostring(table)), original)

    def test_changed_forward_updates_only_existing_detailed_forward_caps(self):
        vehicle = ET.fromstring(VEHICLE)
        engines = vehicle.find('physics/detailed/engines')
        engines.find('E/smplFwMaxSpeed').text = '58'
        other = ET.SubElement(engines, 'Other')
        ET.SubElement(other, 'smplBkMaxSpeed').text = '18'
        apply_mobility_performance(scene(), vehicle)
        self.assertEqual(engines.findtext('E/smplFwMaxSpeed'), '58')
        revised = scene()
        revised.settings['mobility_performance'].update(forward=68, backward=25)
        apply_mobility_performance(revised, vehicle)
        self.assertEqual(engines.findtext('E/smplFwMaxSpeed'), '68')
        self.assertEqual(other.findtext('smplBkMaxSpeed'), '18')
        self.assertIsNone(other.find('smplFwMaxSpeed'))
        self.assertIsNone(engines.find('E/smplBkMaxSpeed'))

    def test_missing_dependency_and_negative_hull_leave_xml_intact(self):
        vehicle = ET.fromstring(VEHICLE)
        before = ET.tostring(vehicle)
        with self.assertRaisesRegex(ValueError, 'engines/E/power'):
            apply_mobility_performance(scene(power_factor=2), vehicle)
        with self.assertRaisesRegex(ValueError, '车体重量为负'):
            apply_mobility_performance(scene(mass_factor=.1), vehicle, registries={'engines': ET.fromstring(ENGINES)})
        self.assertEqual(ET.tostring(vehicle), before)


if __name__ == '__main__':
    unittest.main()
