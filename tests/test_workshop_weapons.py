import unittest,tempfile,copy
from pathlib import Path
import numpy as np
from tank_workshop.core import Scene
from tank_workshop.weapons import inspect_rig,preview_matrices,export_rig,weapon_settings

class WeaponTests(unittest.TestCase):
    def rig(self):
        s=Scene();parts=[]
        for i in range(2):
            t=s.add_empty('turret'+str(i));t.role='turret';t.position=[i*3,1,0];t.settings['weapon']={'control':'main' if i==0 else 'independent'}
            g=s.add_empty('gun'+str(i));g.role='gun';g.position=[0,0,1];s.reparent(g.uuid,t.uuid,False)
            m=s.add_empty('muzzle'+str(i));m.role='muzzle';m.position=[0,0,2];s.reparent(m.uuid,g.uuid,False)
            parts.append((t,g,m))
        return s,parts
    def test_independent_axes_elevation_and_recoil(self):
        s,p=self.rig();before=copy.deepcopy(s.nodes);t,g,m=p[0];other=p[1][2]
        neutral=s.world_matrix(m.uuid);mat=preview_matrices(s,{t.uuid:{'yaw':90},g.uuid:{'pitch':20,'recoil':1}})
        self.assertGreater(mat[m.uuid][1,3],neutral[1,3]);self.assertGreater(mat[m.uuid][0,3],1)
        np.testing.assert_allclose(mat[other.uuid],s.world_matrix(other.uuid))
        self.assertEqual(s.nodes,before)
        # A turret ignores pitch, a gun ignores yaw. Positive elevation raises +Z.
        np.testing.assert_allclose(preview_matrices(s,{t.uuid:{'pitch':30},g.uuid:{'yaw':90}})[m.uuid],neutral)
    def test_clamp_and_follow(self):
        s,p=self.rig();t,g,m=p[0];t.settings['weapon'].update(yaw_min=-30,yaw_max=30)
        mat=preview_matrices(s,{t.uuid:{'yaw':90}});expected=preview_matrices(s,{t.uuid:{'yaw':30}})
        np.testing.assert_allclose(mat[m.uuid],expected[m.uuid])
        second=p[1];second[0].settings['weapon']={'control':'follow'};second[1].settings['weapon']={'control':'follow'}
        follow=preview_matrices(s,{t.uuid:{'yaw':25},g.uuid:{'pitch':10}})
        np.testing.assert_allclose(follow[m.uuid][:3,:3],follow[second[2].uuid][:3,:3])
    def test_report_muzzle_local_and_project_roundtrip(self):
        s,p=self.rig();report=inspect_rig(s);self.assertFalse(report['errors']);self.assertEqual(len(report['turrets']),2)
        self.assertEqual(report['guns'][0]['muzzles'][0]['gun_local_matrix'][2][3],2)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'rig.json';export_rig(s,path)
            with self.assertRaises(ValueError):export_rig(s,path)
            project=Path(d)/'rig.wotproj';s.save(project);q=Scene.load(project)
            self.assertEqual(inspect_rig(q),report)
    def test_invalid_ownership_main_and_parameters(self):
        s,p=self.rig();p[1][0].settings['weapon']['control']='main';self.assertTrue(inspect_rig(s)['errors'])
        p[0][1].settings['weapon']={'reload':-1}
        with self.assertRaises(ValueError):weapon_settings(p[0][1])
        p[0][1].settings['weapon']={'yaw_min':float('nan')}
        with self.assertRaises(ValueError):weapon_settings(p[0][1])
        s.nodes.pop(p[1][2].uuid);self.assertTrue(any('muzzle' in e for e in inspect_rig(s)['errors']))
if __name__=='__main__':unittest.main()
