import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from tank_workshop.project_bootstrap import prepare_vehicle_base
from tank_workshop.vehicle_setup import default_vehicle_settings

class Source:
    def __init__(self,catalog,broken=()):self.entries=catalog;self.broken=set(broken);self.reads=[]
    def catalog(self,nation):return self.entries
    def xml(self,ref):
        name=ref.rsplit('/',1)[-1][:-4]
        if name in self.broken:raise FileNotFoundError(ref)
        return ET.fromstring('<root><chassis><Ch><models><undamaged>models/'+name+'_ch.model</undamaged></models></Ch></chassis><hull><models><undamaged>models/'+name+'_h.model</undamaged></models></hull><turrets0><Tu><models><undamaged>models/'+name+'_t.model</undamaged></models></Tu></turrets0></root>')
    def read(self,ref):
        self.reads.append(ref)
        if ref.endswith('.model'):return (b'<root><nodefullVisual>models/base</nodefullVisual></root>','fixture')
        return (b'<root><node><identifier>Scene Root</identifier><node><identifier>HP_joint</identifier></node></node></root>','fixture')

def entry(name,level=5,tags='mediumTank HD'):return {'name':name,'level':str(level),'tags':tags}

class BootstrapTests(unittest.TestCase):
    def values(self):
        v=default_vehicle_settings('test');v.update(nation='uk',level='5',**{'class':'mediumTank'});return v
    @patch('tank_workshop.project_bootstrap.clone_host',return_value={'vehicle_id':403})
    def test_exact_identity_wins_and_dry_run_receives_real_export_values(self,clone):
        result=prepare_vehicle_base(Source([entry('Heavy',5,'heavyTank'),entry('Near',4),entry('Exact')]),self.values())
        self.assertEqual(result['host'],'Exact');self.assertTrue(result['exact_match']);self.assertEqual(result['hierarchy_nodes']['chassis'],2)
        self.assertEqual(clone.call_args.args[2],'Exact');self.assertEqual(clone.call_args.kwargs['vehicle_class'],'mediumTank')
        self.assertTrue(result['strategy']['inherit_chassis_hull_hierarchy']);self.assertEqual(result['status'],'prepared')
    @patch('tank_workshop.project_bootstrap.clone_host',return_value={'vehicle_id':403})
    def test_missing_exact_uses_explicit_near_template(self,clone):
        result=prepare_vehicle_base(Source([entry('Missing'),entry('Near',4)],broken=['Missing']),self.values())
        self.assertEqual(result['host'],'Near');self.assertFalse(result['exact_match']);self.assertIn('最近',result['note'])
    @patch('tank_workshop.project_bootstrap.clone_host',return_value={'vehicle_id':403})
    def test_secret_templates_not_selected(self,clone):
        result=prepare_vehicle_base(Source([entry('Secret',5,'mediumTank secret'),entry('Normal',4)]),self.values());self.assertEqual(result['host'],'Normal')
    @patch('tank_workshop.project_bootstrap.clone_host')
    def test_rejects_invalid_identity_before_sources(self,clone):
        v=self.values();v['level']='12'
        with self.assertRaises(ValueError):prepare_vehicle_base(Source([]),v)
        clone.assert_not_called()
    @patch('tank_workshop.project_bootstrap.clone_host',return_value={'vehicle_id':403})
    def test_existing_requested_name_gets_unique_internal_vehicle_name(self,clone):
        source=Source([entry('test'),entry('Near',4)])
        result=prepare_vehicle_base(source,self.values())
        self.assertEqual(result['requested_name'],'test')
        self.assertEqual(result['name'],'test_TW2')
        self.assertTrue(result['name_adjusted'])
        self.assertEqual(clone.call_args.args[3],'test_TW2')

    def test_empty_sources_never_claim_prepared(self):
        with self.assertRaisesRegex(ValueError,'没有'):prepare_vehicle_base(Source([]),self.values())

if __name__=='__main__':unittest.main()
