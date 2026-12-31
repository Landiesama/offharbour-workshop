"""Self-contained native XML fixtures: no installed client required."""
import copy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from tank_workshop.gun_performance import (apply_gun_performance, defaults_from_source,
                                           validate_performance, KINDS)
from tank_workshop.native_assembly import _signature
from tank_workshop.vehicles import serialize_xml

PREFIX = 'scripts/item_defs/vehicles/ussr/'


class Sources:
    def __init__(self):
        self.guns = ET.fromstring('<root><ids><Old>10</Old></ids><shared><Old><userString>#ussr_105mm_Test</userString><effects>shot_source</effects><models><undamaged>right.model</undamaged></models><reloadTime>8</reloadTime><maxAmmo>45</maxAmmo><clip><count>3</count><rate>30</rate></clip><autoreload><reloadTime>8 9 10</reloadTime></autoreload><shots><AP><piercingPower>175 150</piercingPower><speed>800</speed><gravity>9.81</gravity><maxDistance>720</maxDistance></AP><HE><piercingPower>50 40</piercingPower><speed>600</speed></HE><APCR><piercingPower>200 180</piercingPower><speed>1000</speed></APCR></shots></Old></shared></root>')
        self.gun_effects = ET.fromstring('<root><shot_source><effects><shotSound><wwsoundPC>wpn_source_PC</wwsoundPC><wwsoundNPC>wpn_source_NPC</wwsoundNPC></shotSound><pixie>source_flash</pixie></effects></shot_source><shot_huge><effects><shotSound><wwsoundPC>wpn_huge_PC</wwsoundPC><wwsoundNPC>wpn_huge_NPC</wwsoundNPC></shotSound></effects></shot_huge><shot_large><effects><shotSound><wwsoundPC>wpn_large_PC</wwsoundPC><wwsoundNPC>wpn_large_NPC</wwsoundNPC></shotSound></effects></shot_large><shot_main><effects><shotSound><wwsoundPC>wpn_main_PC</wwsoundPC><wwsoundNPC>wpn_main_NPC</wwsoundNPC></shotSound></effects></shot_main></root>')
        self.shells = ET.Element('root')
        for index, (kind, native) in enumerate(KINDS.items()):
            shell = ET.SubElement(self.shells, kind)
            for key, value in [('id', index + 20), ('kind', native), ('price', 255), ('icon', 'native_icon'), ('effects', 'native_effect')]:
                ET.SubElement(shell, key).text = str(value)
            damage = ET.SubElement(shell, 'damage')
            ET.SubElement(damage, 'armor').text = '240'
            ET.SubElement(damage, 'devices').text = '100'
            if kind == 'HE':
                ET.SubElement(shell, 'explosionRadius').text = '3'
        self.vehicle = ET.fromstring('<Host><turrets0><Turret><guns><Wrong><models><undamaged>wrong.model</undamaged></models></Wrong><Old>shared<reloadTime>12</reloadTime></Old></guns></Turret></turrets0></Host>')

    def xml(self, path, merged=False):
        if path.endswith('components/guns.xml'):
            return copy.deepcopy(self.guns)
        if path.endswith('components/shells.xml'):
            return copy.deepcopy(self.shells)
        if path.endswith('common/gun_effects.xml'):
            return copy.deepcopy(self.gun_effects)
        return copy.deepcopy(self.vehicle)

    def layers(self, path):
        if path.endswith('common/gun_effects.xml'):
            return [(serialize_xml(self.gun_effects), 'fixture')]
        return []


def payload(mode='single', sound_profile='source'):
    return dict(version=1, mode=mode, sound_profile=sound_profile, reload_time=11, clip_size=3, max_ammo=60, burst_interval=2,
                reload_times=[8, 9, 10], shells=[dict(type=t, damage=300+i, penetration=180+i,
                velocity=900+i, module_damage=110+i, price=200+i) for i, t in enumerate(('AP', 'HE', 'APCR'))])


class GunPerformanceTests(unittest.TestCase):
    def setUp(self):
        self.sources = Sources()
        self.vehicle = ET.fromstring('<New><turrets0><Turret><guns><Old>shared<reloadTime>12</reloadTime></Old><Other><reloadTime>99</reloadTime></Other></guns></Turret></turrets0></New>')
        self.files = {PREFIX+'components/shells.xml': serialize_xml(self.sources.shells)}
        self.registries = {'guns': copy.deepcopy(self.sources.guns)}
        self.inventory = dict(occupied={'ussr': {'guns': [65534], 'shells': [65534]}}, errors=[], records=[])
        self.patch = patch('tank_workshop.id_inventory.scan_installed_ids', return_value=self.inventory)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def apply(self, mode='single', sound_profile='source'):
        return apply_gun_performance(SimpleNamespace(settings={'gun_performance': payload(mode, sound_profile)}), self.sources,
                                     'ussr', 'New', self.vehicle, self.files, self.registries)

    def test_sound_profiles_copy_effect_and_replace_only_sound_events(self):
        for profile, expected in (('150_plus', 'wpn_huge_PC'),
                                  ('128_149', 'wpn_large_PC'),
                                  ('105_120', 'wpn_main_PC')):
            with self.subTest(profile=profile):
                self.setUp()
                original_effect = _signature(self.sources.gun_effects.find('shot_source'))
                report = self.apply(sound_profile=profile)
                sound = report['sound']
                self.assertTrue(sound['applied'])
                self.assertEqual(sound['wwsoundPC'], expected)
                gun = self.vehicle.find('turrets0')[0].find('guns')[0]
                effect_key = gun.findtext('effects')
                self.assertEqual(effect_key, sound['private_effect'])
                output = ET.fromstring(self.files['scripts/item_defs/vehicles/common/gun_effects.xml'])
                custom = output.find(effect_key)
                self.assertEqual(custom.findtext('.//shotSound/wwsoundPC'), expected)
                self.assertEqual(custom.findtext('.//effects/pixie'), 'source_flash')
                self.assertEqual(_signature(output.find('shot_source')), original_effect)

    def test_auto_sound_profile_uses_source_gun_caliber(self):
        self.sources.guns.find('shared/Old/userString').text = '#ussr_128mm_Test'
        self.registries['guns'].find('shared/Old/userString').text = '#ussr_128mm_Test'
        report = self.apply(sound_profile='auto')
        self.assertEqual(report['sound']['category'], '128_149')
        self.assertEqual(report['sound']['wwsoundPC'], 'wpn_large_PC')

    def test_auto_category_uses_original_tag_before_private_rename(self):
        old = self.registries['guns'].find('shared/Old')
        old.tag = '_155mm_Test'
        old.remove(old.find('userString'))
        self.vehicle.find('turrets0')[0].find('guns')[0].tag = '_155mm_Test'
        report = self.apply(sound_profile='auto')
        self.assertEqual(report['sound']['category'], '150_plus')
        self.assertEqual(report['sound']['wwsoundPC'], 'wpn_huge_PC')

    def test_sound_failure_is_atomic(self):
        source = self.sources.gun_effects.find('shot_source/effects/shotSound')
        source.remove(source.find('wwsoundNPC'))
        before = (_signature(self.vehicle), copy.deepcopy(self.files), _signature(self.registries['guns']))
        with self.assertRaisesRegex(ValueError, 'wwsoundNPC'):
            self.apply(sound_profile='150_plus')
        self.assertEqual((_signature(self.vehicle), self.files, _signature(self.registries['guns'])), before)

    def test_defaults_exact_overlay_and_autoreload_precedence(self):
        result = defaults_from_source(self.sources, dict(role='gun', nation='ussr', vehicle='Host', label='Old', model='right.model'))
        self.assertEqual(result['reload_time'], 12)
        self.assertEqual(result['max_ammo'], 45)
        self.assertEqual(result['mode'], 'autoreload')
        self.assertEqual([s['type'] for s in result['shells']], ['AP', 'HE', 'APCR'])
        self.assertEqual(result['shells'][0]['penetration_500m'], 150)
        self.assertEqual(result['reload_times'], [8, 9, 10])
        json.dumps(result)

    def test_legacy_payload_inherits_source_total_capacity(self):
        values = payload()
        values.pop('max_ammo')
        apply_gun_performance(SimpleNamespace(settings={'gun_performance': values}), self.sources,
                              'ussr', 'New', self.vehicle, self.files, self.registries)
        private = self.registries['guns'].find('shared/Gun_New_Main')
        self.assertEqual(private.findtext('maxAmmo'), '45')

    def test_three_modes_roundtrip_and_preservation(self):
        for mode in ('single', 'clip', 'autoreload'):
            with self.subTest(mode=mode):
                self.setUp()
                old = _signature(self.sources.guns)
                shell_old = [_signature(s) for s in self.sources.shells]
                other = _signature(self.vehicle.find('turrets0')[0].find('guns')[1])
                report = self.apply(mode)
                gun = self.vehicle.find('turrets0')[0].find('guns')[0]
                self.assertEqual(gun.tag, 'Gun_New_Main')
                self.assertEqual((gun.text or '').strip(), 'shared')
                base = self.registries['guns'].find('shared/Gun_New_Main')
                self.assertIsNotNone(base)
                self.assertEqual(base.findtext('effects'), gun.findtext('effects'))
                self.assertIsNotNone(self.registries['guns'].find('ids/Gun_New_Main'))
                self.assertEqual(_signature(self.registries['guns'].find('shared/Old')), _signature(self.sources.guns.find('shared/Old')))
                self.assertEqual(_signature(self.sources.guns), old)
                self.assertEqual(_signature(self.vehicle.find('turrets0')[0].find('guns')[1]), other)
                self.assertEqual(gun.find('clip') is not None, mode != 'single')
                self.assertEqual(gun.find('autoreload') is not None, mode == 'autoreload')
                self.assertEqual(gun.findtext('maxAmmo'), '60')
                if mode != 'single':
                    self.assertEqual(gun.findtext('clip/count'), '3')
                    self.assertEqual(float(gun.findtext('clip/rate')), 30)
                shells = ET.fromstring(self.files[PREFIX+'components/shells.xml'])
                self.assertEqual([_signature(s) for s in list(shells)[:4]], shell_old)
                self.assertEqual(len({s['id'] for s in report['shells']}), 3)
                self.assertNotIn(65534, [s['id'] for s in report['shells']])
                for i, shot in enumerate(gun.findall('shots/*')):
                    shell = shells.find(shot.tag)
                    self.assertEqual(shell.findtext('kind'), KINDS[payload()['shells'][i]['type']])
                    self.assertEqual(float(shell.findtext('damage/armor')), 300+i)
                    self.assertEqual(float(shell.findtext('damage/devices')), 110+i)
                    self.assertEqual(shot.findtext('piercingPower'), f'{180+i} {180+i}')
                self.assertEqual(gun.findtext('shots/Shell_New_1/gravity'), '9.81')
                self.assertEqual(gun.findtext('shots/Shell_New_1/maxDistance'), '720')
                self.assertFalse(report['game_tested'])
                self.assertTrue(report['originals_preserved'])
                self.assertNotIn('control_parameters_exported', report)
                ET.fromstring(self.files[PREFIX+'New.xml'])

    def test_private_gun_is_applied_to_siege_mode_variant(self):
        path=PREFIX+'New_siege_mode.xml'
        self.files[path]=serialize_xml(ET.fromstring('<root><turrets0><Turret><guns><Old>shared<reloadTime>12</reloadTime></Old></guns></Turret></turrets0></root>'))
        self.apply()
        sidecar=ET.fromstring(self.files[path])
        self.assertEqual(sidecar.findtext('turrets0/Turret/guns/Gun_New_Main/reloadTime'),'11')
        self.assertIsNone(sidecar.find('turrets0/Turret/guns/Old'))

    def test_noop_and_errors_are_atomic(self):
        original = (_signature(self.vehicle), copy.deepcopy(self.files), _signature(self.registries['guns']))
        report = apply_gun_performance(SimpleNamespace(settings={}), None, 'ussr', 'New', self.vehicle, self.files, self.registries)
        self.assertFalse(report['native_data_written'])
        for mutate in (lambda v: v.update(mode='bad'), lambda v: v.update(clip_size=2.5),
                       lambda v: v['shells'][2].update(velocity=float('nan')),
                       lambda v: v.update(mode='autoreload', reload_times=[1])):
            values = payload()
            mutate(values)
            with self.assertRaises(ValueError):
                apply_gun_performance(SimpleNamespace(settings={'gun_performance':values}), self.sources, 'ussr', 'New', self.vehicle, self.files, self.registries)
            self.assertEqual((_signature(self.vehicle), self.files, _signature(self.registries['guns'])), original)

    def test_conflicts_unsupported_and_missing_template_atomic(self):
        for kind in ('gun', 'shell', 'mechanism', 'template'):
            with self.subTest(kind=kind):
                self.setUp()
                if kind == 'gun':
                    ET.SubElement(self.registries['guns'].find('ids'), 'Gun_New_Main').text = '100'
                elif kind == 'shell':
                    self.inventory['records'] = [dict(nation='ussr', kind='shells', name='Shell_New_2')]
                elif kind == 'mechanism':
                    ET.SubElement(self.registries['guns'].find('shared/Old'), 'doubleGun')
                else:
                    values = payload()
                    values['shells'][2]['type'] = 'HEAT'
                    for s in list(self.sources.shells):
                        if s.tag == 'HEAT':
                            self.sources.shells.remove(s)
                    self.files[PREFIX+'components/shells.xml'] = serialize_xml(self.sources.shells)
                before = (_signature(self.vehicle), copy.deepcopy(self.files), _signature(self.registries['guns']))
                with self.assertRaises(ValueError):
                    if kind == 'template':
                        apply_gun_performance(SimpleNamespace(settings={'gun_performance':values}), self.sources, 'ussr', 'New', self.vehicle, self.files, self.registries)
                    else:
                        self.apply()
                self.assertEqual((_signature(self.vehicle), self.files, _signature(self.registries['guns'])), before)

    def test_type_change_uses_matching_native_template(self):
        values = payload('clip')
        values['shells'][0]['type'] = 'HEAT'
        report = apply_gun_performance(SimpleNamespace(settings={'gun_performance':values}), self.sources, 'ussr', 'New', self.vehicle, self.files, self.registries)
        self.assertEqual(report['shells'][0]['template'], 'HEAT')
        self.assertEqual(report['shells'][0]['kind'], 'HOLLOW_CHARGE')

    def test_short_actual_shots_fills_with_audit(self):
        shots = self.sources.guns.find('shared/Old/shots')
        shots.remove(shots[2])
        shots.remove(shots[1])
        result = defaults_from_source(self.sources, dict(role='gun', nation='ussr', vehicle='Host', label='Old', model='right.model'))
        self.assertEqual(len(result['shells']), 3)
        self.assertTrue(result['audit_notes'])


if __name__ == '__main__':
    unittest.main()
