import tempfile,unittest
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop.animation_binding import bind_template_animation,OPTIONAL_STATIC_CHASSIS

class Sources:
    def read(self,path):return b'present'
    def xml(self,path):
        if path.endswith('.model'):return ET.fromstring('<root><nodefullVisual>native/Part</nodefullVisual></root>')
        return ET.fromstring('<root><node><identifier>Scene Root</identifier><node><identifier>V</identifier></node><node><identifier>WD_L0</identifier></node><node><identifier>WD_R0</identifier></node><node><identifier>HP_Track_Exhaus_1</identifier></node></node></root>')

class AnimationBindingTests(unittest.TestCase):
    def test_static_binding_keeps_real_nodes_and_closes_missing_track_materials(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);blocks={};models={}
            for role in ('chassis','hull'):
                block=ET.fromstring('<part><models><undamaged>native/Part.model</undamaged></models><wheels><drivingWheels>WD_L0 WD_R0</drivingWheels></wheels></part>')
                blocks[role]=block;models[role]=role+'.model'
                for key in OPTIONAL_STATIC_CHASSIS:ET.SubElement(block,key)
                (root/(role+'.visual_processed')).write_text('<root><node><identifier>Scene Root</identifier><node><identifier>HP_gunFire_extra</identifier></node></node><renderSet><node>Scene Root</node></renderSet></root>')
            report=bind_template_animation(Sources(),blocks,root,models,{'hull':np.array([0,1,0]),'turret':np.array([0,2,0])},False)
            for role in models:
                visual=ET.parse(root/(role+'.visual_processed')).getroot();names={n.findtext('identifier') for n in visual.iter('node') if n.find('identifier') is not None}
                self.assertTrue({'WD_L0','WD_R0','HP_Track_Exhaus_1','HP_gunFire_extra'}<=names)
                self.assertIsNotNone(blocks[role].find('wheels'))
            self.assertTrue(all(blocks['chassis'].find(k) is None for k in OPTIONAL_STATIC_CHASSIS))
            visual=ET.parse(root/'chassis.visual_processed').getroot()
            v=next(n for n in visual.iter('node') if n.findtext('identifier')=='V')
            self.assertEqual(v.findtext('transform/row3'),'0 1 0')
            self.assertEqual(report['chassis']['status'],'inherited_template_nodes')

if __name__=='__main__':unittest.main()
