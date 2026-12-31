"""Blue editor defaults do not prove native device bindings were rewritten."""
import unittest
from copy import deepcopy
from unittest.mock import patch
import xml.etree.ElementTree as ET
from tank_workshop.armor_native_export import prepare_native_armor,NativeArmorExportError,_native_kind
from tank_workshop.hit_categories import migrate_hit_categories
import test_workshop_armor_native_export as fixtures

class ArmorNativeDefaultTests(unittest.TestCase):
    def test_role_default_is_separate_from_native_binding(self):
        sources=fixtures.Sources();body=fixtures.decoded(b'')['meshes'][0]
        for role in ('chassis','gun'):
            visual=dict(body,provenance='havok',role=role,thickness=[120,120],armor_types=['armor','armor'])
            self.assertEqual(migrate_hit_categories([visual])[0]['armor_types'],['armor','armor'])
            region=fixtures.component('Component',role).find('armor/armor_1')
            self.assertEqual(_native_kind(sources,body,role,region),'armor')
        track=dict(body,shape_name='s_leftTrack',provenance='havok',role='chassis',thickness=[20,20],armor_types=['armor','armor'])
        self.assertEqual(migrate_hit_categories([track])[0]['armor_types'],['special_module','special_module'])
    def test_unbound_blue_default_never_becomes_a_native_module(self):
        """A GUI default cannot publish a module claim; it degrades and warns."""
        scene,_,nodes,plan=fixtures.setup_scene();sources=fixtures.Sources();vehicle=fixtures.target_xml();before=ET.tostring(vehicle)
        body=fixtures.decoded(b'')['meshes'][0]
        scene.settings['armor_surfaces']=[dict(body,id='gun-default',provenance='havok',role='gun',instance_id='gun',source_part=deepcopy(nodes['gun'].settings['source_part']),armor_types=['special_module']*2,thickness=[120]*2)]
        with patch('tank_workshop.armor_native_export.transform_havok',side_effect=fixtures.writer),patch('tank_workshop.armor_native_export.decode_havok_mesh',side_effect=fixtures.decoded):
            report=prepare_native_armor(scene,sources,'ussr','BlueDefault',vehicle,plan)
        self.assertTrue(report['exportable'])
        rows=report['unbound_default_modules']
        self.assertEqual((rows[0]['role'],rows[0]['reason']),('gun','no_native_module_binding'))
        self.assertTrue(any('外部模块' in warning for warning in report['warnings']))
        gun_armor=report['vehicle_xml'].find('turrets0/Turret/guns/Gun/armor/armor_1')
        self.assertIsNone(gun_armor.find('extra'))
        self.assertEqual(ET.tostring(vehicle),before)

if __name__=='__main__':unittest.main()
