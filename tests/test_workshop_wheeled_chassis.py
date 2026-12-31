"""Wheeled tanks: real tyre radius, wheel-only motion, and HP armor classification."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
import xml.etree.ElementTree as ET
from tank_workshop.chassis_motion_preview import _wheel_definitions
from tank_workshop.hit_categories import classify_hit_surface


def chassis(wheel_xml, tracks=False):
    root=ET.fromstring('<Chassis><wheels>'+wheel_xml+'</wheels></Chassis>')
    if tracks:ET.SubElement(ET.SubElement(root,'tracks'),'trackPair')
    return root


class WheeledChassisTests(unittest.TestCase):
    def test_wheeled_tyre_radius_comes_from_geometry_block(self):
        wheels=('<wheel><isLeft>true</isLeft><name>WD_L0</name><nonTrack>true</nonTrack>'
                '<geometry><radius>0.608</radius><width>0.335</width></geometry>'
                '<armor><wheel>5</wheel></armor></wheel>'
                '<wheel><isLeft>false</isLeft><name>WD_R0</name>'
                '<geometry><radius>0.608</radius></geometry></wheel>')
        found=_wheel_definitions(chassis(wheels))
        self.assertEqual(found,{'WD_L0':('left',0.608),'WD_R0':('right',0.608)})
    def test_tracked_chassis_keeps_direct_radius(self):
        wheels=('<wheel><isLeft>true</isLeft><name>W_L0</name><radius>0.34</radius></wheel>'
                '<wheel><isLeft>false</isLeft><name>W_R0</name><radius>0.34</radius></wheel>')
        self.assertEqual(_wheel_definitions(chassis(wheels,tracks=True)),
                         {'W_L0':('left',0.34),'W_R0':('right',0.34)})
    def test_missing_radius_still_rejected(self):
        with self.assertRaises(ValueError):_wheel_definitions(chassis('<wheel><isLeft>true</isLeft><name>W_L0</name></wheel>'))
    def test_wheeled_armor_body_stays_hp_armor(self):
        # Real F107 Chassis.havok exposes s_armor_9, not a track body.
        wheeled=dict(provenance='havok',role='chassis',shape_name='s_armor_9')
        value=classify_hit_surface(wheeled)
        self.assertEqual(value['category'],'armor');self.assertTrue(value['vehicle_hp_damage'])
        track=classify_hit_surface(dict(provenance='havok',role='chassis',shape_name='s_leftTrack'))
        self.assertEqual(track['category'],'special_module')

if __name__=='__main__':unittest.main()
