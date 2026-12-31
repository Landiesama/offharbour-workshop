"""J5 autocannon tests: structural isolation, native fields and byte preservation."""
import copy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import zipfile
import xml.etree.ElementTree as ET
from tank_workshop.j5_weapon_build import (build_overlay, build_package, PREFIX, DONOR_PREFIX,
    DONOR, DONOR_GUN, NAME, GUN, APPEARANCE)
from tank_workshop.native_assembly import _signature


def xml(value): return ET.fromstring(value)


class Sources:
    def __init__(self):
        self.gun = xml('<%s><effects>shot</effects><reloadEffect>reload</reloadEffect><reloadTime>17</reloadTime><maxAmmo>1024</maxAmmo><clip><count>64</count><rate>1200</rate></clip><autoShoot><groupSize>1</groupSize><shotDispersionPerShot>0.0625</shotDispersionPerShot></autoShoot><models><undamaged>donor.model</undamaged></models><prefabs><main>donor.prefab</main></prefabs><shots><AP><piercingPower>192 178</piercingPower><speed>800</speed></AP><APCR><piercingPower>247 232</piercingPower><speed>1000</speed></APCR><HE><piercingPower>50 50</piercingPower><speed>720</speed></HE></shots></%s>' % (DONOR_GUN,DONOR_GUN))
        self.shells = xml('<root><AP><id>1</id><kind>ARMOR_PIERCING</kind><damage><armor>12</armor></damage><effects>apfx</effects></AP><APCR><id>2</id><kind>ARMOR_PIERCING_CR</kind><damage><armor>12</armor></damage></APCR><HE><id>3</id><kind>HIGH_EXPLOSIVE</kind><mechanics>MODERN</mechanics><explosionRadius>0</explosionRadius><damage><armor>28</armor><devices>14</devices></damage><dynamicEffects><effect><name>hefx</name></effect></dynamicEffects></HE></root>')
    def xml(self,path,merged=False):
        if path==DONOR_PREFIX+DONOR+'.xml':
            return xml('<root><turrets0><T><guns><%s>shared</%s></guns><multiGun><gun><gunNode>G_L</gunNode></gun></multiGun></T></turrets0></root>'%(DONOR_GUN,DONOR_GUN))
        if path==DONOR_PREFIX+'components/guns.xml':
            r=xml('<root><ids/><shared/></root>');r.find('shared').append(copy.deepcopy(self.gun));return r
        if path==DONOR_PREFIX+'components/shells.xml': return copy.deepcopy(self.shells)
        if path==PREFIX+'components/guns.xml': return xml('<root><ids><Original>11</Original><Z10>65534</Z10></ids><shared/></root>')
        if path==PREFIX+'components/shells.xml': return xml('<root><Old><id>65534</id><kind>ARMOR_PIERCING</kind></Old></root>')
        if path.endswith('gun_effects.xml') or path.endswith('gun_reload_effects.xml'): return xml('<root><shot/><reload/></root>')
        raise FileNotFoundError(path)


class J5WeaponTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir='artifacts/J5_machinegun_research')
        self.addCleanup(self.temp.cleanup)
        self.package=Path(self.temp.name)/'source.wotmod'
        self.vehicle = ('<?xml version="1.0"?><'+NAME+'><turrets0><T><guns><Original><models><undamaged>j5.model</undamaged></models><pitchLimits><minPitch>0</minPitch></pitchLimits><turretYawLimits>0 0</turretYawLimits><shots><Old/></shots></Original></guns></T></turrets0><unrelated>keep exact</unrelated></'+NAME+'>').encode()
        self.guns=b'<root><ids><Original>11</Original><Z10>65534</Z10></ids><shared><Original><effects>old</effects></Original><Z10><autoShoot><groupSize>5</groupSize></autoShoot></Z10></shared></root>'
        self.shells=b'<root><Old><id>65534</id><kind>ARMOR_PIERCING</kind></Old></root>'
        self.listing=('<root><'+NAME+'><id>123</id><tags>AT-SPG</tags></'+NAME+'><Ch_Z10ME><tags>autocannon</tags></Ch_Z10ME></root>').encode()
        self.members={'res/'+PREFIX+NAME+'.xml':self.vehicle,'res/'+PREFIX+'components/guns.xml':self.guns,'res/'+PREFIX+'components/shells.xml':self.shells,'res/'+PREFIX+'list.xml':self.listing,'res/vehicles/j5.model':b'plane\x00binary','res/runtime.pyc':b'bytecode','res/Z10.xml':b'Z10 retained'}
        with zipfile.ZipFile(self.package,'w') as z:
            for name,raw in self.members.items():z.writestr(name,raw)
        self.sources=Sources()
    def test_native_mechanism_and_appearance(self):
        overlay,report=build_overlay(self.package,self.sources)
        gun=xml(overlay[PREFIX+NAME+'.xml']).find('turrets0/*/guns/*')
        donor=self.sources.gun
        for field in ('clip','autoShoot','reloadTime','effects','reloadEffect','maxAmmo'):
            self.assertEqual(_signature(gun.find(field)),_signature(donor.find(field)))
        self.assertEqual(gun.findtext('models/undamaged'),'j5.model')
        self.assertIsNone(gun.find('prefabs'))
        self.assertIsNone(gun.find('dualGun'))
        self.assertEqual(gun.tag,GUN)
        self.assertEqual(gun.text.strip(),'shared')
        self.assertEqual(report['gun_id'],65533)
        self.assertEqual(xml(overlay[PREFIX+'list.xml']).findtext(NAME+'/tags'),'AT-SPG autocannon')
    def test_he_only_tuning_and_unique_ids(self):
        overlay,report=build_overlay(self.package,self.sources)
        shells=xml(overlay[PREFIX+'components/shells.xml'])
        gun=xml(overlay[PREFIX+'components/guns.xml']).find('shared/'+GUN)
        identifiers=[]
        for shot,row in zip(gun.findall('shots/*'),report['shells']):
            shell=shells.find(shot.tag); identifiers.append(int(shell.findtext('id')))
            expected=copy.deepcopy(self.sources.shells.find(row['source']))
            expected.tag=shell.tag;expected.find('id').text=shell.findtext('id')
            if row['he']:
                expected.find('explosionRadius').text='3'
                self.assertEqual(shot.findtext('piercingPower'),'200 200')
            else:
                self.assertEqual(shot.findtext('piercingPower'),self.sources.gun.findtext('shots/'+row['source']+'/piercingPower'))
            self.assertEqual(_signature(shell),_signature(expected))
        self.assertIsNone(report['he_damage'])
        self.assertEqual(len(set(identifiers)),3)
        self.assertNotIn(65534,identifiers)
    def test_he_damage_modern_impacts_and_default_preservation(self):
        donor = self.sources.shells.find('HE')
        for index, impact in enumerate(('blastWave', 'shellFragments', 'armorSpalls')):
            donor.append(xml('<%s><damage><armor>28</armor><devices>%s</devices></damage>'
                             '<radius>%s</radius></%s>' % (impact, 15+index, 2+index, impact)))
        baseline, default_report = build_overlay(self.package, self.sources)
        scene = SimpleNamespace(settings={'j5_weapon': {'he_damage': 50}})
        original_settings = copy.deepcopy(scene.settings)
        original_donor = _signature(self.sources.shells)
        overlay, report = build_overlay(self.package, self.sources, scene)
        self.assertEqual(report['he_damage'], 50.)
        self.assertIsNone(default_report['he_damage'])
        self.assertEqual(scene.settings, original_settings)
        self.assertEqual(_signature(self.sources.shells), original_donor)
        shell_path = PREFIX+'components/shells.xml'
        for path in baseline:
            if path != shell_path:
                self.assertEqual(overlay[path], baseline[path])
        expected = xml(baseline[shell_path])
        actual = xml(overlay[shell_path])
        he_name = next(row['name'] for row in report['shells'] if row['he'])
        self.assertEqual(actual.findtext(he_name+'/mechanics'), 'MODERN')
        paths = ('damage/armor', 'blastWave/damage/armor',
                 'shellFragments/damage/armor', 'armorSpalls/damage/armor')
        for path in paths:
            self.assertEqual(expected.findtext(he_name+'/'+path), '28')
            self.assertEqual(actual.findtext(he_name+'/'+path), '50')
            expected.find(he_name+'/'+path).text = '50'
        # Full comparison retains all devices, AP/APCR, radii and other shell data;
        # byte equality above retains penetration, groupSize and flight controls.
        self.assertEqual(_signature(actual), _signature(expected))
        # The simpler native fixture has no optional impact blocks: don't add any.
        for impact in ('blastWave', 'shellFragments', 'armorSpalls'):
            donor.remove(donor.find(impact))
        simple, _ = build_overlay(self.package, self.sources, scene)
        simple_he = xml(simple[shell_path]).find(he_name)
        self.assertEqual(simple_he.findtext('damage/armor'), '50')
        self.assertEqual(simple_he.findtext('damage/devices'), '14')
        for impact in ('blastWave', 'shellFragments', 'armorSpalls'):
            self.assertIsNone(simple_he.find(impact))

    def test_he_damage_rejects_nonpositive_and_nonfinite_values(self):
        for value in (0, -1, True, None, 'invalid', float('nan'), float('inf'), -float('inf')):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'he_damage'):
                build_overlay(self.package, self.sources,
                    SimpleNamespace(settings={'j5_weapon': {'he_damage': value}}))

    def test_existing_registry_bytes_and_other_package_members(self):
        out=Path(self.temp.name)/'candidate.wotmod'
        report=build_package(self.package,out,self.sources)
        changed={'res/'+p for p in report['changed_resources']}
        with zipfile.ZipFile(out) as z:
            for n,raw in self.members.items():
                if n not in changed:self.assertEqual(z.read(n),raw)
            gunraw=z.read('res/'+PREFIX+'components/guns.xml')
            self.assertIn(b'<Z10><autoShoot><groupSize>5</groupSize></autoShoot></Z10>',gunraw)
            self.assertIn(b'<Original>11</Original>',gunraw)
            self.assertIn(b'<Old><id>65534</id><kind>ARMOR_PIERCING</kind></Old>',z.read('res/'+PREFIX+'components/shells.xml'))
        overlay,second=build_overlay(out,self.sources)
        self.assertEqual(second['gun_id'],report['gun_id'])
        self.assertEqual(second['shells'],report['shells'])
        self.assertEqual(len(xml(overlay[PREFIX+'components/guns.xml']).findall('shared/'+GUN)),1)
    def test_scene_parameters_no_mutation_and_invalid_numbers(self):
        scene=SimpleNamespace(settings={'j5_weapon':{'he_penetration':201,'explosion_radius':4}})
        original=copy.deepcopy(scene.settings)
        _,report=build_overlay(self.package,self.sources,scene)
        self.assertEqual((report['he_penetration'],report['explosion_radius']),(201,4))
        self.assertEqual(scene.settings,original)
        for value in (-1,float('nan'),True):
            with self.assertRaises(ValueError):build_overlay(self.package,self.sources,he_penetration=value)
    def test_five_kilometre_range_preserves_ballistics_and_ids(self):
        overlay, report = build_overlay(self.package, self.sources, max_distance=5000)
        vehicle = xml(overlay[PREFIX+NAME+'.xml'])
        gun = vehicle.find('turrets0/*/guns/*')
        shared = xml(overlay[PREFIX+'components/guns.xml']).find('shared/'+GUN)
        self.assertEqual(report['max_distance'], 5000.)
        for shot, same, donor in zip(gun.findall('shots/*'), shared.findall('shots/*'), self.sources.gun.findall('shots/*')):
            self.assertEqual(shot.findtext('maxDistance'), '5000')
            self.assertEqual(_signature(shot), _signature(same))
            self.assertEqual(shot.findtext('speed'), donor.findtext('speed'))
            self.assertEqual(shot.findtext('gravity'), donor.findtext('gravity'))
        out=Path(self.temp.name)/'fivekm.wotmod'
        built=build_package(self.package,out,self.sources,max_distance=5000)
        repeated, rebuilt=build_overlay(out,self.sources,max_distance=5000)
        self.assertEqual(built['gun_id'], rebuilt['gun_id'])
        self.assertEqual(built['shells'], rebuilt['shells'])
        self.assertEqual(xml(repeated[PREFIX+NAME+'.xml']).findtext('turrets0/*/guns/*/shots/*/maxDistance'),'5000')

    def test_range_setting_and_invalid_values(self):
        settings={'j5_weapon':{'he_penetration':200,'explosion_radius':3,'max_distance':5000}}
        scene=SimpleNamespace(settings=copy.deepcopy(settings))
        overlay, report=build_overlay(self.package,self.sources,scene)
        self.assertEqual(scene.settings,settings)
        self.assertEqual(report['max_distance'],5000.)
        for value in (0,-1,True,float('nan'),float('inf')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_overlay(self.package,self.sources,max_distance=value)

    def test_existing_eight_second_trace_budget_reaches_five_km(self):
        # Straight up is the shortest path at fixed time under gravity. All
        # other initial directions cover at least this much path in 8 seconds.
        for speed in (720.,800.,1000.):
            travelled=sum(speed*.02-9.81*(tick+.5)*.02*.02 for tick in range(400))
            self.assertGreater(travelled,5000.)

    def test_missing_effect_fails(self):
        self.sources.gun.find('effects').text='missing'
        with self.assertRaisesRegex(ValueError,'missing effects'):build_overlay(self.package,self.sources)
    def test_stage_hook_and_export_ordering(self):
        from tank_workshop.j5_weapon_build import stage_runtime_weapon
        files={n[4:]:raw for n,raw in self.members.items() if n.startswith('res/')}
        vehicle=xml(self.vehicle)
        scene=SimpleNamespace(settings={'j5_weapon':{'he_penetration':200,'explosion_radius':3}})
        report=stage_runtime_weapon(scene,self.sources,vehicle,files,'china',NAME)
        self.assertTrue(report['applied'])
        self.assertEqual(vehicle.find('turrets0/*/guns/*').tag,GUN)
        self.assertEqual(xml(files[PREFIX+NAME+'.xml']).find('turrets0/*/guns/*').tag,GUN)
        self.assertFalse(stage_runtime_weapon(SimpleNamespace(settings={}),self.sources,vehicle,files,'china',NAME)['applied'])
        for module in ('assembly_export.py','native_assembly.py'):
            text=(Path('tank_workshop')/module).read_text(encoding='utf-8')
            performance=text.index('performance_report' + ('=' if module=='assembly_export.py' else ' =') + 'apply_gun_performance' if module=='assembly_export.py' else 'performance_report = apply_gun_performance')
            hook=text.index('j5_weapon_report',performance)
            pack=text.index('package' + ('=' if module=='assembly_export.py' else ' =') + 'pack_wotmod' if module=='assembly_export.py' else 'package = pack_wotmod',hook)
            self.assertLess(performance,hook);self.assertLess(hook,pack)

    def test_optional_actual_gun_arcs_and_turret_speed(self):
        from tank_workshop.j5_weapon_build import build_resource_overlay
        files = {n[4:]: raw for n, raw in self.members.items() if n.startswith('res/')}
        vehicle = xml(self.vehicle)
        turret = vehicle.find('turrets0/*')
        ET.SubElement(turret, 'rotationSpeed').text = '1'
        host = turret.find('guns/*')
        ET.SubElement(host, 'staticTurretYaw').text = '0'
        host.find('pitchLimits/minPitch').text = '0 0 0.25 0 1 0'
        ET.SubElement(host.find('pitchLimits'), 'maxPitch').text = '0 0 0.5 0 1 0'
        files[PREFIX+NAME+'.xml'] = ET.tostring(vehicle)
        ET.SubElement(self.sources.gun, 'rotationSpeed').text = '43.75'
        scene = SimpleNamespace(settings={'j5_weapon': {
            'gun_yaw_limit_degrees': 5, 'gun_pitch_limit_degrees': 5,
            'turret_rotation_speed_degrees': 20, 'max_distance': 5000}})
        before, settings = copy.deepcopy(files), copy.deepcopy(scene.settings)
        overlay, report = build_resource_overlay(files, self.sources, scene)
        self.assertEqual(files, before)
        self.assertEqual(scene.settings, settings)
        gun = xml(overlay[PREFIX+NAME+'.xml']).find('turrets0/*/guns/*')
        shared = xml(overlay[PREFIX+'components/guns.xml']).find('shared/'+GUN)
        for actual in (gun, shared):
            self.assertEqual(actual.findtext('turretYawLimits'), '-5 5')
            self.assertIsNone(actual.find('staticTurretYaw'))
            self.assertEqual(actual.findtext('pitchLimits/minPitch'), '0 -5 1 -5')
            self.assertEqual(actual.findtext('pitchLimits/maxPitch'), '0 5 1 5')
            self.assertEqual(actual.findtext('rotationSpeed'), '43.75')
        self.assertEqual(xml(overlay[PREFIX+NAME+'.xml']).findtext('turrets0/*/rotationSpeed'), '20')
        self.assertEqual(set(overlay), {PREFIX+NAME+'.xml', PREFIX+'components/guns.xml',
                                     PREFIX+'components/shells.xml', PREFIX+'list.xml'})
        self.assertIn(b'<Z10><autoShoot><groupSize>5</groupSize></autoShoot></Z10>', overlay[PREFIX+'components/guns.xml'])
        for field in ('models', 'clip', 'autoShoot', 'effects', 'shots', 'maxAmmo'):
            baseline, _ = build_resource_overlay(files, self.sources, max_distance=5000)
            original = xml(baseline[PREFIX+NAME+'.xml']).find('turrets0/*/guns/*')
            self.assertEqual(_signature(gun.find(field)), _signature(original.find(field)))
        rebuilt_files = dict(files, **overlay)
        scene.settings['j5_weapon'].pop('max_distance')
        repeated, rebuilt = build_resource_overlay(rebuilt_files, self.sources, scene)
        self.assertEqual(report['gun_id'], rebuilt['gun_id'])
        self.assertEqual(report['shells'], rebuilt['shells'])
        self.assertEqual(len(xml(repeated[PREFIX+'components/guns.xml']).findall('shared/'+GUN)), 1)
        for shot in xml(repeated[PREFIX+NAME+'.xml']).findall('turrets0/*/guns/*/shots/*'):
            self.assertEqual(shot.findtext('maxDistance'), '5000')

    def test_arc_defaults_and_bounds(self):
        baseline, _ = build_overlay(self.package, self.sources)
        names = ('gun_yaw_limit_degrees', 'gun_pitch_limit_degrees', 'turret_rotation_speed_degrees')
        explicit, _ = build_overlay(self.package, self.sources,
            SimpleNamespace(settings={'j5_weapon': dict.fromkeys(names)}))
        self.assertEqual(baseline, explicit)
        for name, maximum in zip(names, (180, 90, 360)):
            for value in (-1, maximum+1, True, float('nan'), float('inf')):
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    build_overlay(self.package, self.sources,
                        SimpleNamespace(settings={'j5_weapon': {name: value}}))
        with self.assertRaises(ValueError):
            build_overlay(self.package, self.sources, SimpleNamespace(settings={
                'j5_weapon': {'turret_rotation_speed_degrees': 0}}))
        for value in (0, 5):
            output, _ = build_overlay(self.package, self.sources, SimpleNamespace(settings={
                'j5_weapon': {'gun_yaw_limit_degrees': value, 'gun_pitch_limit_degrees': value}}))
            self.assertIsNotNone(xml(output[PREFIX+NAME+'.xml']).find('turrets0/*/guns/*/pitchLimits/maxPitch'))

    def test_native_pitch_parser_accepts_full_revolution(self):
        import math
        source = Path('artifacts/gun_performance_native_sources/vehicles.py')
        if not source.is_file():
            self.skipTest('native source evidence is not present')
        text = source.read_text(encoding='utf-8')
        start = text.index('def _readGunPitchConstraints(')
        stop = text.index('\ndef ', start+4)
        def wrong(*args):
            raise ValueError('native invalid pitch curve')
        native_xml = SimpleNamespace(
            readTupleOfFloats=lambda ctx, section, field: tuple(map(float, section.findtext(field).split())),
            raiseWrongSection=wrong)
        namespace = dict(_xml=native_xml, pi=math.pi, radians=math.radians,
                         xrange=range, cachedFloatTuple=tuple)
        exec(text[start:stop], namespace)
        read = namespace['_readGunPitchConstraints']
        overlay, _ = build_overlay(self.package, self.sources, SimpleNamespace(settings={
            'j5_weapon': {'gun_pitch_limit_degrees': 5}}))
        pitch = xml(overlay[PREFIX+NAME+'.xml']).find('turrets0/*/guns/*/pitchLimits')
        for field, degrees in (('minPitch', -5), ('maxPitch', 5)):
            curve = read(None, pitch, field)
            self.assertEqual(curve, ((0, math.radians(degrees)), (2*math.pi, math.radians(degrees))))
        pitch.find('minPitch').text = '0 -5 360 -5'
        with self.assertRaises(ValueError):
            read(None, pitch, 'minPitch')

    def test_input_never_overwritten(self):
        with self.assertRaises(ValueError):build_package(self.package,self.package,self.sources)

if __name__=='__main__':unittest.main()
