"""A native track merge must never reset the user's vehicle assembly."""
import unittest
import xml.etree.ElementTree as ET
from tank_workshop.chassis_fragment import merge_chassis_fragment

class ChassisFragmentTests(unittest.TestCase):
    def test_merge_changes_only_whitelisted_fields_and_keeps_input(self):
        original=ET.fromstring('<New><chassis><Custom><hullPosition>0 .970778917 0</hullPosition><health>777</health><models><undamaged>old.model</undamaged></models></Custom></chassis><hull><maxHealth>2400</maxHealth></hull><turrets0><CustomTurret><gunPosition>0 8 1</gunPosition></CustomTurret></turrets0></New>')
        before=ET.tostring(original)
        fragment=ET.fromstring('<Other><models><undamaged>private.model</undamaged></models><physicalTracks><trackPair><segmentLength>1.2</segmentLength></trackPair></physicalTracks></Other>')
        fixed=merge_chassis_fragment(original,fragment)
        self.assertEqual(ET.tostring(original),before)
        self.assertEqual(fixed.findtext('chassis/Custom/models/undamaged'),'private.model')
        self.assertEqual(fixed.findtext('chassis/Custom/hullPosition'),'0 .970778917 0')
        self.assertEqual(fixed.findtext('chassis/Custom/health'),'777')
        self.assertEqual(ET.tostring(fixed.find('hull')),ET.tostring(original.find('hull')))
        self.assertEqual(ET.tostring(fixed.find('turrets0')),ET.tostring(original.find('turrets0')))
        self.assertIsNotNone(fixed.find('chassis/Custom/physicalTracks'))
    def test_wheeled_chassis_clears_old_host_tracks_and_keeps_combat_stats(self):
        original = ET.fromstring('<New><chassis><C><health>777</health><hullPosition>0 1 0</hullPosition>'
            '<tracks/><trackNodes/><splineDesc/><physicalTracks/><trackThickness>0.1</trackThickness>'
            '<wheels><old/></wheels></C></chassis></New>')
        fragment = ET.fromstring('<Source><models><undamaged>private.model</undamaged></models>'
            '<wheels><wheel><name>Wheel</name><nonTrack>true</nonTrack>'
            '<steeringProcessor>true</steeringProcessor></wheel></wheels><groundNodes/></Source>')
        before = ET.tostring(original)
        merged = merge_chassis_fragment(original, fragment)
        ch = merged.find('chassis/C')
        for tag in ('tracks', 'trackNodes', 'splineDesc', 'physicalTracks', 'trackThickness'):
            self.assertIsNone(ch.find(tag))
        self.assertEqual(ch.findtext('health'), '777')
        self.assertEqual(ch.findtext('hullPosition'), '0 1 0')
        self.assertEqual(ch.findtext('wheels/wheel/steeringProcessor'), 'true')
        self.assertEqual(ET.tostring(original), before)

    def test_unrelated_fragment_stats_rejected(self):
        vehicle=ET.fromstring('<New><chassis><Custom/></chassis></New>')
        for tag in ('hullPosition','health','price','armor'):
            with self.subTest(tag=tag),self.assertRaisesRegex(ValueError,'未授权覆盖字段'):
                merge_chassis_fragment(vehicle,ET.fromstring('<C><%s>0</%s></C>'%(tag,tag)))
    def test_ambiguous_chassis_rejected(self):
        with self.assertRaisesRegex(ValueError,'一套明确'):
            merge_chassis_fragment(ET.fromstring('<New><chassis><One/><Two/></chassis></New>'),ET.fromstring('<C/>'))

if __name__=='__main__':unittest.main()
