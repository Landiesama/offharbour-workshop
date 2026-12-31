import unittest,tempfile
from pathlib import Path
import numpy as np
from tank_workshop.core import Scene
from tank_workshop.presets import rig
from tank_workshop.weapons import inspect_rig
from tank_workshop.assembly_export import component_plan

OBJ='''v 0 0 0
v 1 0 0
v 0 1 0
f 1 2 3
'''

class PresetTests(unittest.TestCase):
    def flat_scene(self,root):
        path=root/'p.obj';path.write_text(OBJ)
        s=Scene()
        for name in ('vehicle#track_l_1','vehicle#wheel_l_01_2','vehicle#bone_turret_01_3','vehicle#bone_gun_01_4','vehicle#gun_barrel_01_5','vehicle#bone_turret_02_6','vehicle#bone_gun_02_7','vehicle#gun_barrel_02_8','vehicle#mg_01_9','vehicle#hatch_01_10'):
            node=s.import_obj(path)[0];node.name=name;node.position=[0,1,0] if 'turret' in name else [0,0,0]
        return s
    def test_rig_builds_stations_and_passes_inspection(self):
        with tempfile.TemporaryDirectory() as d:
            s=self.flat_scene(Path(d));report=rig(s)
            self.assertEqual(len(report['stations']),2)
            self.assertEqual(report['chassis_parts'],2)
            for station in report['stations']:
                turret=s.nodes[station['turret']];gun=s.nodes[station['gun']];muzzle=s.nodes[station['muzzle']]
                self.assertEqual(turret.role,'turret');self.assertEqual(gun.role,'gun');self.assertEqual(muzzle.role,'muzzle')
                self.assertEqual(gun.parent,turret.uuid);self.assertEqual(muzzle.parent,gun.uuid)
                np.testing.assert_allclose(s.world_matrix(muzzle.uuid)[:3,3],station['muzzle_position'],atol=1e-6)
            self.assertFalse(inspect_rig(s)['errors'])
            plan=component_plan(s)
            self.assertEqual([b['fire'] for b in plan['barrels']],['HP_gunFire','HP_gunFire_2'])
            self.assertEqual(len(plan['roots']['turrets']),2)
            self.assertEqual(plan['roots']['hull'],[u for u,n in s.nodes.items() if n.role=='hull'][0])
    def test_rig_preserves_original_world_geometry(self):
        with tempfile.TemporaryDirectory() as d:
            s=self.flat_scene(Path(d));before={uid:s.world_matrix(uid).copy() for uid in s.nodes}
            rig(s)
            for uid,matrix in before.items():np.testing.assert_allclose(s.world_matrix(uid),matrix,atol=1e-6)
    def test_rig_rejects_preexisting_hierarchy(self):
        with tempfile.TemporaryDirectory() as d:
            s=self.flat_scene(Path(d))
            first=next(iter(s.nodes.values()));second=list(s.nodes.values())[1];s.reparent(second.uuid,first.uuid,False)
            with self.assertRaisesRegex(ValueError,'平铺'):
                rig(s)
    def test_rig_rejects_missing_turret(self):
        with tempfile.TemporaryDirectory() as d:
            s=self.flat_scene(Path(d))
            for node in s.nodes.values():
                if 'bone_turret' in node.name:node.name='renamed'
            with self.assertRaisesRegex(ValueError,'bone_turret'):
                rig(s)

if __name__=='__main__':unittest.main()
