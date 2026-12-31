import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import copy,tempfile,unittest
from pathlib import Path
import numpy as np
from PySide6.QtWidgets import QApplication
from tank_workshop.core import Scene
from tank_workshop.chassis_settings import configure_physical_chassis,default_physical_settings,ChassisSettingsWidget

PART={'nation':'ussr','vehicle':'R115_IS-3_auto_S','role':'chassis','label':'Chassis_R115_IS-3_auto_S','model':'vehicles/russian/R115_IS-3_auto/normal/lod0/Chassis.model'}

def fixture():
    scene=Scene();scene.settings['physical_chassis']={'enabled':True,'upper_body_offset':[0,0,0]}
    base=scene.add_empty('底盘组件');base.role='chassis'
    for index in range(2):
        mesh=scene.add_empty('底盘材质'+str(index));mesh.role='mesh';mesh.settings.update(source_part=copy.deepcopy(PART),source_role='chassis',instance_id='chassis-1');mesh.scale=[3,3,3];scene.reparent(mesh.uuid,base.uuid,False)
    hull=scene.add_empty('车体');hull.role='hull';hull.position=[0,.97,0]
    tower=scene.add_empty('炮塔');tower.role='turret';tower.position=[0,.7,0];scene.reparent(tower.uuid,hull.uuid,False)
    gun=scene.add_empty('主炮');gun.role='gun';gun.position=[0,.2,1];scene.reparent(gun.uuid,tower.uuid,False)
    return scene,base,hull,tower,gun

class ChassisSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_move_upper_body_once_without_moving_chassis(self):
        s,base,hull,tower,gun=fixture();before={uid:s.world_matrix(uid).copy() for uid in s.nodes}
        r=configure_physical_chassis(s,True,[0,-.25,0]);self.assertEqual(r['moved_roots'],[hull.uuid])
        for n in (hull,tower,gun):np.testing.assert_allclose(s.world_matrix(n.uuid)[:3,3]-before[n.uuid][:3,3],[0,-.25,0])
        np.testing.assert_allclose(s.world_matrix(base.uuid),before[base.uuid]);pose=s.world_matrix(gun.uuid).copy()
        configure_physical_chassis(s,True,[0,-.25,0]);np.testing.assert_allclose(s.world_matrix(gun.uuid),pose)
        configure_physical_chassis(s,True,[0,0,0]);np.testing.assert_allclose(s.world_matrix(gun.uuid),before[gun.uuid])
    def test_invalid_physical_scale_commits_nothing(self):
        s,base,hull,tower,gun=fixture();next(n for n in s.nodes.values() if n.settings.get('source_role')=='chassis').scale=[3,2,3]
        before=copy.deepcopy(s.settings);pos=list(hull.position)
        with self.assertRaisesRegex(ValueError,'变换不一致|uniform'):
            configure_physical_chassis(s,True,[0,-1,0])
        self.assertEqual(s.settings,before);self.assertEqual(hull.position,pos)
    def test_defaults_only_for_new_native_chassis_and_preserve_explicit_choice(self):
        s,*_=fixture();s.settings.pop('physical_chassis');self.assertTrue(default_physical_settings(s));self.assertTrue(s.settings['physical_chassis']['enabled'])
        s.settings['physical_chassis']['enabled']=False;self.assertFalse(default_physical_settings(s));self.assertFalse(s.settings['physical_chassis']['enabled'])
        empty=Scene();self.assertFalse(default_physical_settings(empty))
    def test_roundtrip_settings_and_widgets(self):
        s,*_=fixture();configure_physical_chassis(s,True,[0,-.4,0])
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'height.wotproj';s.save(p);again=Scene.load(p)
            w=ChassisSettingsWidget();w.load_scene(again);self.assertEqual(w.values(),(True,[0,-.4,0]))
            self.assertIn('3',w.status.text());self.assertIn('挂点目标',w.status.text())
    def test_multiple_material_nodes_count_as_one_chassis(self):
        s,*_=fixture();r=configure_physical_chassis(s,True,[0,0,0]);self.assertEqual(r['resolved']['scale'],3.)
    def test_extra_hull_copies_move_together_under_upper_group(self):
        s,base,hull,tower,gun=fixture()
        for i in range(10):
            n=s.add_empty('车体副本'+str(i));n.role='mesh';s.reparent(n.uuid,hull.uuid,False)
        before={uid:s.world_matrix(uid).copy() for uid in s.nodes};configure_physical_chassis(s,True,[0,.1,0])
        for n in s.nodes.values():
            if n.name.startswith('车体副本'):self.assertAlmostEqual(s.world_matrix(n.uuid)[1,3]-before[n.uuid][1,3],.1)

if __name__=='__main__':unittest.main()
