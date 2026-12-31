"""Wizard pivot handoff: Empty origin edits must not translate neutral meshes."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from copy import deepcopy
from pathlib import Path
import tempfile,unittest
import xml.etree.ElementTree as ET
import numpy as np
from tank_workshop.core import Scene
from tank_workshop.app import Window
from tank_workshop.weapons import preview_matrices
from tank_workshop.workflow_pivots import apply_workflow_pivots


def build_scene(folder,hidden=False):
    obj=Path(folder)/'triangle.obj';obj.write_text('v 0 0 0\nv 0 0 2\nv 1 1 1\nf 1 2 3\n')
    s=Scene();instances=[];imported=[]
    for role,position in [('chassis',[0,0,0]),('hull',[0,1,0]),('turret',[0,2,0]),('gun',[0,2.5,1])]:
        if hidden and role=='turret':continue
        n=s.import_obj(obj)[0];n.role=role;n.position=list(position)
        n.settings['instance_id']=role+'-1';n.scale=[1.2,1.2,1.2]
        instances.append({'role':role,'world_position':list(position),'instance_id':role+'-1'})
        imported.append(n)
    s.settings['assembly_instances']=instances
    s.settings['wizard_pivots']={'turret':{'world_position':[0,1.8,-.3],'axis':'Y','instance_id':None if hidden else 'turret-1','hidden':hidden},
                                 'gun':{'world_position':[.1,2.3,.5],'axis':'X','instance_id':'gun-1'}}
    s.settings['gun_pitch_limits']={'min_pitch':-30,'max_pitch':90}
    s.settings['turret_limits']={'yaw_min':-12 if hidden else -180,'yaw_max':12 if hidden else 180,'full_rotation':not hidden}
    return s,imported


class WorkflowPivotTests(unittest.TestCase):
    def test_real_group_creation_keeps_all_mesh_world_poses(self):
        with tempfile.TemporaryDirectory() as folder:
            s,imported=build_scene(folder);before={n.uuid:s.world_matrix(n.uuid).copy() for n in imported};geometry={k:v.positions.copy() for k,v in s.meshes.items()}
            Window.create_workflow_structure(None,s,'single',imported)
            self.assertEqual(s.settings['wizard_pivot_application']['status'],'empty_pivots_applied')
            for n in imported:np.testing.assert_allclose(s.world_matrix(n.uuid),before[n.uuid],atol=1e-12)
            for k,m in s.meshes.items():np.testing.assert_array_equal(m.positions,geometry[k])
            for role in ('turret','gun'):
                group=next(n for n in s.nodes.values() if n.role==role)
                self.assertIsNone(group.mesh_id)
                np.testing.assert_allclose(s.world_matrix(group.uuid)[:3,3],s.settings['wizard_pivots'][role]['world_position'])

    def test_hidden_turret_uses_own_empty_without_moving_gun(self):
        with tempfile.TemporaryDirectory() as folder:
            s,imported=build_scene(folder,hidden=True);gun=next(n for n in imported if n.role=='gun');before=s.world_matrix(gun.uuid).copy()
            Window.create_workflow_structure(None,s,'single',imported)
            turrets=[n for n in s.nodes.values() if n.role=='turret'];self.assertEqual(len(turrets),1);self.assertTrue(turrets[0].settings['hidden_turret'])
            np.testing.assert_allclose(s.world_matrix(gun.uuid),before,atol=1e-12)
            np.testing.assert_allclose(s.world_matrix(turrets[0].uuid)[:3,3],[0,1.8,-.3])

    def test_saved_pivots_and_limits_drive_editor_animation(self):
        with tempfile.TemporaryDirectory() as folder:
            s,imported=build_scene(folder);before={n.uuid:s.world_matrix(n.uuid).copy() for n in imported};gun_mesh=next(n for n in imported if n.role=='gun')
            Window.create_workflow_structure(None,s,'single',imported)
            gun=next(n for n in s.nodes.values() if n.role=='gun');turret=next(n for n in s.nodes.values() if n.role=='turret')
            self.assertEqual(gun.settings['weapon']['pitch_max'],90)
            self.assertEqual(gun.settings['weapon']['pitch_min'],-30)
            path=Path(folder)/'pivots.wotproj';s.save(path);again=Scene.load(path)
            self.assertEqual(again.settings['wizard_pivots'],s.settings['wizard_pivots'])
            np.testing.assert_allclose(again.world_matrix(gun_mesh.uuid),before[gun_mesh.uuid],atol=1e-12)
            from tank_workshop.part_wizard import pitch_rotation,yaw_rotation
            expected=yaw_rotation([0,1.8,-.3],45)@pitch_rotation([.1,2.3,.5],20)@before[gun_mesh.uuid]
            actual=preview_matrices(again,{gun.uuid:{'pitch':20},turret.uuid:{'yaw':45}})[gun_mesh.uuid]
            np.testing.assert_allclose(actual,expected,atol=1e-12)

    def test_invalid_later_pivot_prevents_earlier_pivot_movement(self):
        with tempfile.TemporaryDirectory() as folder:
            s,imported=build_scene(folder);settings=s.settings.pop('wizard_pivots');Window.create_workflow_structure(None,s,'single',imported)
            before={uid:s.world_matrix(uid).copy() for uid in s.nodes};settings['gun']['world_position']=[0,float('nan'),0];s.settings['wizard_pivots']=settings
            groups={n.role:n for n in s.nodes.values() if n.role in ('turret','gun')}
            with self.assertRaisesRegex(ValueError,'有限'):apply_workflow_pivots(s,groups)
            for uid,matrix in before.items():np.testing.assert_allclose(s.world_matrix(uid),matrix,atol=1e-12)

    def test_unmodified_legacy_scene_does_not_gain_pivot_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            s,imported=build_scene(folder);s.settings.pop('wizard_pivots');Window.create_workflow_structure(None,s,'single',imported)
            self.assertNotIn('wizard_pivot_application',s.settings)

    def test_scene_bound_export_uses_empty_pivots_for_joints(self):
        import test_workshop_vehicles as fixtures
        from tank_workshop.assembly_export import export_bound_vehicle
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);s,imported=build_scene(root);Window.create_workflow_structure(None,s,'single',imported)
            sources,prefix=fixtures.VehicleTests().fixture(root/'client')
            report=export_bound_vehicle(s,sources,'uk','Host','PivotEmptyProof',root/'export')
            res=root/'export/staging/res';vehicle=ET.parse(res/(prefix+'PivotEmptyProof.xml')).getroot()
            np.testing.assert_allclose([float(v) for v in vehicle.findtext('hull/turretPositions/turret').split()],[0,.8,-.3])
            np.testing.assert_allclose([float(v) for v in vehicle.find('turrets0')[0].findtext('gunPosition').split()],[.1,.5,.8])
            visual=ET.parse(res/report['models']['turret'].replace('.model','.visual_processed')).getroot()
            joint=next(n for n in visual.iter('node') if n.findtext('identifier')=='HP_gunJoint')
            np.testing.assert_allclose([float(v) for v in joint.findtext('transform/row3').split()],[.1,.5,.8])

if __name__=='__main__':unittest.main()
