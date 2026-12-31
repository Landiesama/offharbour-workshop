import unittest,tempfile,zipfile
from pathlib import Path
import numpy as np
from tank_workshop.core import Scene,compose
from tank_workshop.packages import extract_package

class CoreTests(unittest.TestCase):
    def test_reparent_pivot_roundtrip(self):
        s=Scene();p=s.add_empty('parent');p.position=[3,2,1];p.rotation=[0,35,0]
        c=s.add_empty('child');c.position=[-2,4,6];c.rotation=[10,20,30]
        before=s.world_matrix(c.uuid).copy();s.reparent(c.uuid,p.uuid)
        np.testing.assert_allclose(s.world_matrix(c.uuid),before,atol=1e-8)
        s.move_pivot(p.uuid,[9,8,7]);np.testing.assert_allclose(s.world_matrix(c.uuid),before,atol=1e-8)
        with self.assertRaises(ValueError):s.reparent(p.uuid,c.uuid)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'x.wotproj';s.settings={'vehicle':{'name':'Test'}};s.save(path);q=Scene.load(path)
            np.testing.assert_allclose(q.world_matrix(c.uuid),before,atol=1e-8);self.assertEqual(q.settings,s.settings)
    def test_negative_indices_and_uv(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'x.obj';path.write_text('o sample\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nf -4/-4 -3/-3 -2/-2 -1/-1\n')
            s=Scene();nodes=s.import_obj(path);m=s.meshes[nodes[0].mesh_id];self.assertEqual(len(m.indices),2);self.assertEqual(len(m.uvs),4)
            np.testing.assert_allclose(m.normals,[[0,0,1]]*4)
            s.export_obj(Path(d)/'round.obj');q=Scene();q.import_obj(Path(d)/'round.obj');self.assertEqual(sum(len(m.indices) for m in q.meshes.values()),2)
    def test_zip_single_case_insensitive_obj(self):
        with tempfile.TemporaryDirectory() as d:
            z=Path(d)/'x.zip'
            with zipfile.ZipFile(z,'w') as f:f.writestr('x.obj','v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
            s=Scene();self.assertEqual(len(s.import_zip(z)),1)
    def test_group_center_keeps_world_positions(self):
        s=Scene();a=s.add_empty('a');a.position=[2,0,0];b=s.add_empty('b');b.position=[4,0,0]
        before={n.uuid:s.world_matrix(n.uuid) for n in (a,b)};group=s.group([a.uuid,b.uuid],'turret')
        np.testing.assert_allclose(group.position,[3,0,0])
        for node in (a,b):np.testing.assert_allclose(s.world_matrix(node.uuid),before[node.uuid])
    def test_zip_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            z=Path(d)/'x.zip'
            with zipfile.ZipFile(z,'w') as f:f.writestr('../escape.txt','bad')
            with self.assertRaises(ValueError):extract_package(z,Path(d)/'out')
            self.assertFalse((Path(d)/'escape.txt').exists())
    def test_shear_rejected_transactionally(self):
        s=Scene();p=s.add_empty('p');p.scale=[2,1,1];p.rotation=[0,0,45];c=s.add_empty('c');before=compose(c).copy()
        with self.assertRaises(ValueError):s.reparent(c.uuid,p.uuid)
        self.assertIsNone(c.parent);np.testing.assert_equal(compose(c),before)

if __name__=='__main__':unittest.main()
