import unittest
from types import SimpleNamespace
import xml.etree.ElementTree as ET

from tank_workshop.pitch_limits import (absolute_pitch_limits, apply_pitch_limits,
                                        apply_pitch_limits_bytes, from_wot,
                                        resolve_pitch_limits, to_wot)


class PitchLimitTests(unittest.TestCase):
    def test_editor_limits_are_mirrored_into_down_positive_curves(self):
        gun = ET.fromstring('<gun><pitchLimits><minPitch>0 -18 1 -18</minPitch>'
                            '<maxPitch>0 6 .3 6 .7 1 1 6</maxPitch></pitchLimits></gun>')
        report = apply_pitch_limits(gun, (-7.5, 14.0))
        self.assertEqual((report['wot_min_pitch'], report['wot_max_pitch']), (-14.0, 7.5))
        self.assertEqual([float(v) for v in gun.findtext('pitchLimits/minPitch').split()],
                         [0, -14, 1, -14])
        self.assertEqual([float(v) for v in gun.findtext('pitchLimits/maxPitch').split()],
                         [0, 7.5, .3, 7.5, .7, 7.5, 1, 7.5])

    def test_gustav_depression_case_writes_positive_max_pitch(self):
        # Archive: 15 degrees of depression is <maxPitch>0 15 1 15</maxPitch>.
        gun = ET.fromstring('<gun><pitchLimits><minPitch>0 -45 1 -45</minPitch>'
                            '<maxPitch>0 0 1 0</maxPitch></pitchLimits></gun>')
        apply_pitch_limits(gun, (-15, 45))
        self.assertEqual(gun.findtext('pitchLimits/maxPitch'), '0 15 1 15')
        self.assertEqual(gun.findtext('pitchLimits/minPitch'), '0 -45 1 -45')

    def test_round_trip_returns_editor_convention(self):
        for limits in ((-8, 51.1), (-10, 20), (-15, 45)):
            gun = ET.fromstring('<gun><pitchLimits><minPitch>0 0 1 0</minPitch>'
                                '<maxPitch>0 0 1 0</maxPitch></pitchLimits></gun>')
            apply_pitch_limits(gun, limits)
            read = absolute_pitch_limits(gun)
            self.assertAlmostEqual(read['min_pitch'], limits[0])
            self.assertAlmostEqual(read['max_pitch'], limits[1])
        self.assertEqual(to_wot((-8, 51.1)), (-51.1, 8))
        self.assertEqual(from_wot(-51.1, 8), (-8, 51.1))

    def test_explicit_gun_edit_wins_over_wizard_value(self):
        gun = SimpleNamespace(settings={'weapon': {'pitch_min': -9, 'pitch_max': 22}})
        scene = SimpleNamespace(settings={'gun_pitch_limits': {'min_pitch': -12, 'max_pitch': 25}})
        self.assertEqual(resolve_pitch_limits(scene, gun), (-9, 22))
        gun.settings['weapon'] = {'control': 'main'}
        self.assertEqual(resolve_pitch_limits(scene, gun), (-12, 25))
        scene.settings.clear()
        self.assertIsNone(resolve_pitch_limits(scene, gun))

    def test_rejects_invalid_ranges_and_malformed_curves(self):
        with self.assertRaises(ValueError):
            resolve_pitch_limits(SimpleNamespace(settings={'gun_pitch_limits': {
                'min_pitch': 20, 'max_pitch': -5}}))
        gun = ET.fromstring('<gun><pitchLimits><minPitch>0 -1 1</minPitch>'
                            '<maxPitch>0 5 1 5</maxPitch></pitchLimits></gun>')
        with self.assertRaisesRegex(ValueError, 'minPitch'):
            apply_pitch_limits(gun, (-5, 10))

    def test_adds_curve_when_source_has_no_limits(self):
        gun = ET.fromstring('<gun/>')
        apply_pitch_limits(gun, (-6, 17))
        self.assertEqual(gun.findtext('pitchLimits/minPitch'), '0 -17 1 -17')
        self.assertEqual(gun.findtext('pitchLimits/maxPitch'), '0 6 1 6')

    def test_sidecar_untouched_when_it_declares_no_limits(self):
        sidecar = b'<root><turrets0><Turret><guns><Gun>shared</Gun></guns></Turret></turrets0></root>'
        raw, touched = apply_pitch_limits_bytes(sidecar, (-5, 10))
        self.assertEqual(raw, sidecar)
        self.assertEqual(touched, [])
        with_limits = (b'<root><turrets0><Turret><guns><Gun>shared<pitchLimits>'
                       b'<minPitch>-1</minPitch><maxPitch>2</maxPitch></pitchLimits></Gun></guns>'
                       b'</Turret></turrets0></root>')
        raw, touched = apply_pitch_limits_bytes(with_limits, (-5, 10))
        self.assertEqual(touched, ['Gun'])
        self.assertIn(b'<maxPitch>5</maxPitch>', raw)
        self.assertIn(b'<minPitch>-10</minPitch>', raw)
