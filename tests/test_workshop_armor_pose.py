import unittest
import numpy as np
from tank_workshop.core import Scene,Mesh,uid
from tank_workshop.design_workflow import sync_native_surface_poses

class ArmorPoseTests(unittest.TestCase):
    def test_cached_collision_follows_current_mesh_without_losing_face_edits(self):
        scene=Scene();scene.settings['native_parts']=[{'role':'gun','model':'gun.model'}]
        parent=scene.add_empty('gun group');parent.position=[0,2,3]
        child=scene.add_empty('gun mesh');child.mesh_id='mesh';child.parent=parent.uuid;child.position=[1,0,0];child.settings['source_resource_model']='gun.model'
        body=np.eye(4);body[2,3]=2
        surface={'id':'gun:collision:1','provenance':'havok','body_matrix':body.tolist(),'matrix':np.eye(4).tolist(),'thickness':[500.],'armor_types':['spaced']}
        result=sync_native_surface_poses([surface],scene)
        np.testing.assert_allclose(np.asarray(result[0]['matrix'])[:3,3],[1,2,5]);self.assertEqual(result[0]['thickness'],[500.]);self.assertEqual(result[0]['armor_types'],['spaced'])
    def test_split_part_has_no_silent_collision_pose(self):
        scene=Scene();scene.settings['native_parts']=[{'role':'chassis','model':'chassis.model'}]
        for x in (0,1):
            node=scene.add_empty(str(x));node.mesh_id='mesh';node.position=[x,0,0];node.settings['source_resource_model']='chassis.model'
        with self.assertRaisesRegex(ValueError,'子网格'):sync_native_surface_poses([{'id':'chassis:c','provenance':'havok','body_matrix':np.eye(4).tolist()}],scene)

if __name__=='__main__':unittest.main()
