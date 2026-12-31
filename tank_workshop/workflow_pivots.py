"""Carry wizard Empty pivots into editable component groups without moving meshes."""
from copy import deepcopy
import numpy as np


def _target(entry, role):
    if not isinstance(entry, dict):
        raise ValueError(role+'转轴设置应为坐标字典。')
    try:
        position=np.asarray(entry.get('world_position'),dtype=float)
    except (TypeError,ValueError) as error:
        raise ValueError(role+'转轴需要三个有限世界坐标。') from error
    if position.shape!=(3,) or not np.isfinite(position).all():
        raise ValueError(role+'转轴需要三个有限世界坐标。')
    axis={'turret':'Y','gun':'X'}[role]
    if entry.get('axis',axis)!=axis:
        raise ValueError(role+'转轴方向应为 '+axis+'。')
    return position


def apply_workflow_pivots(scene, groups):
    """Retarget the main turret/gun Empties after geometry has been parented.

    ``groups`` maps component role to its Empty Node. Scene.move_pivot preserves
    direct children's world pose, so all descendants keep their neutral geometry.
    A turret retarget is performed before its nested gun retarget. Unrelated
    component copies and all mesh arrays remain untouched.
    """
    settings=scene.settings.get('wizard_pivots') or {}
    if not settings:return {'status':'unchanged','changes':[]}
    pending=[]
    for role in ('turret','gun'):
        if role not in settings:continue
        position=_target(settings[role],role)
        node=groups.get(role)
        if node is None or node.uuid not in scene.nodes or node.mesh_id or node.role!=role:
            raise ValueError(role+'转轴应绑定到对应角色的空物体。')
        pending.append((role,node,position))
    # The native-reference exporter intentionally leaves original model contents
    # untouched; a custom pivot additionally needs a private visual rebind.
    # Do not silently imply that a geometry-preserving retarget exported there.
    if scene.settings.get('native_parts'):
        for role,node,target in pending:
            if not np.allclose(scene.world_matrix(node.uuid)[:3,3],target,atol=1e-6,rtol=0):
                raise ValueError('自定义转轴需要自由装配导出；请关闭“原生换炮”后应用转轴。')
    matrices={uid:scene.world_matrix(uid).copy() for uid in scene.nodes}
    mesh_ids={uid:node.mesh_id for uid,node in scene.nodes.items() if node.mesh_id}
    old_nodes=deepcopy(scene.nodes)
    changes=[]
    try:
        for role,node,position in pending:
            before=scene.world_matrix(node.uuid)[:3,3].copy()
            scene.move_pivot(node.uuid,position.tolist())
            node.settings['wizard_pivot']=deepcopy(settings[role])
            node.settings['rotation_pivot']={'axes':[{'turret':'Y','gun':'X'}[role]],'purpose':role}
            if role=='turret' and settings[role].get('hidden'):
                node.settings['hidden_turret']=True
            changes.append({'role':role,'empty_id':node.uuid,'before_world_position':before.tolist(),
                            'world_position':position.tolist()})
        for uid,mesh_id in mesh_ids.items():
            if scene.nodes[uid].mesh_id!=mesh_id or not np.allclose(scene.world_matrix(uid),matrices[uid],atol=1e-9,rtol=0):
                raise ValueError('转轴调整改变了模型装配位置：'+scene.nodes[uid].name)
        # Source slider ranges live on the main component groups as well as the
        # project metadata; weapon preview uses these groups after the wizard.
        gun_limits=scene.settings.get('gun_pitch_limits') or {}
        turret_limits=scene.settings.get('turret_limits') or {}
        for role,node,_ in pending:
            if role=='gun' and gun_limits:
                low=float(gun_limits['min_pitch']);high=float(gun_limits['max_pitch'])
                if not np.isfinite([low,high]).all() or not -90<=low<=high<=90:
                    raise ValueError('火炮俯仰限值无效。')
                node.settings.setdefault('weapon',{}).update(pitch_min=low,pitch_max=high)
            if role=='turret' and turret_limits:
                low=float(turret_limits['yaw_min']);high=float(turret_limits['yaw_max'])
                if not np.isfinite([low,high]).all() or not -180<=low<=high<=180:
                    raise ValueError('炮塔旋转限值无效。')
                node.settings.setdefault('weapon',{}).update(yaw_min=low,yaw_max=high)
                if 'rotation_speed' in turret_limits:
                    from .turret_performance import turret_rotation_speed
                    node.settings['weapon']['rotation_speed']=turret_rotation_speed(scene)
    except Exception:
        scene.nodes=old_nodes
        raise
    return {'status':'empty_pivots_applied','changes':changes,
            'neutral_mesh_world_matrices_preserved':True,'mesh_arrays_modified':False}
