"""Attachment frames for both rigged scenes and flat component OBJ imports.

Virtual frames are preview data only: the project graph and mesh payloads stay
unchanged. Flat imports use the actual vehicle's component mounts, never a
mesh's often-zero origin or a guessed bounding-box center.
"""
import numpy as np

from .weapons import preview_matrices, transform


_NAMES = {'hull': '车体', 'chassis': '底盘', 'turret': '炮塔', 'gun': '火炮'}


def attachment_context(scene, vehicle=None):
    """Return (parts, pose_provider) with stable UUID or component:* keys.

    Existing empty rigs retain their UUIDs and ordinary weapon preview. A flat
    role may consist of many mesh chunks; these share one virtual component.
    The legacy 'hull' fallback remains world-aligned to preserve saved positions.
    """
    groups = {role: [n for n in scene.nodes.values()
                     if n.role == role and not n.mesh_id] for role in _NAMES}
    hull = groups['hull'][0] if groups['hull'] else None
    parts = {'hull': ('车体', 'hull', hull.uuid if hull else None)}
    for role in ('chassis', 'turret', 'gun'):
        for node in groups[role]:
            parts[node.uuid] = (_NAMES[role] + ' · ' + node.name, role, node.uuid)
    flat = {role for role in ('chassis', 'turret', 'gun')
            if not groups[role] and any(n.role == role and n.mesh_id
                                       for n in scene.nodes.values())}
    origins = {}
    needed = flat | ({'turret'} if 'gun' in flat else set())
    mounts = scene.settings.get('native_mounts', {})
    if needed:
        if vehicle is not None:
            from .collision_workflow import component_origins
            origins = component_origins(vehicle)
        elif all(role in mounts for role in needed):
            origins = {role: np.asarray(value, dtype=float) for role, value in mounts.items()}
        else:
            raise ValueError('平面组件工程缺少实际车辆挂点：先加载本车车辆定义或绑定组件转轴。')
        for role in needed:
            value = np.asarray(origins[role], dtype=float)
            if value.shape != (3,) or not np.isfinite(value).all():
                raise ValueError('组件挂点应为三个有限数值：' + role)
            origins[role] = value
    for role in ('chassis', 'turret', 'gun'):
        if role in flat:
            key = 'component:' + role
            parts[key] = (_NAMES[role] + ' · 组件挂点', role, key)

    def posed(poses):
        actual = {key: value for key, value in poses.items() if key in scene.nodes}
        result = preview_matrices(scene, actual)
        base = {key: matrix.copy() for key, matrix in result.items()}
        neutral = preview_matrices(scene, {})
        frames = {}
        if 'chassis' in flat:
            frames['chassis'] = transform(origins['chassis'], [0, 0, 0])
        if 'turret' in flat:
            yaw = float(poses.get('component:turret', {}).get('yaw', 0))
            if not np.isfinite(yaw):
                raise ValueError('炮塔预览角度应为有限数值。')
            frames['turret'] = transform(origins['turret'], [0, yaw, 0])
        if 'gun' in flat:
            pitch = float(poses.get('component:gun', {}).get('pitch', 0))
            if not np.isfinite(pitch):
                raise ValueError('火炮预览角度应为有限数值。')
            if 'turret' in frames:
                turret_frame = frames['turret']
            elif len(groups['turret']) == 1:
                turret_frame = result[groups['turret'][0].uuid]
            elif not groups['turret']:
                turret_frame = transform(origins['turret'], [0, 0, 0])
            else:
                raise ValueError('多个炮塔转轴与未绑定火炮并存：先将火炮归属到对应炮塔。')
            frames['gun'] = (turret_frame
                             @ transform(origins['gun'] - origins['turret'], [-pitch, 0, 0]))
        deltas = {role: frame @ np.linalg.inv(transform(origins[role], [0, 0, 0]))
                  for role, frame in frames.items()}
        # Descendants of a flat component inherit its preview even when their own
        # role is just 'mesh'. Select the nearest flat component exactly once.
        for node in scene.nodes.values():
            owner = node
            while owner is not None:
                if owner.role in flat and owner.mesh_id:
                    inherited = (base[owner.parent] @ np.linalg.inv(neutral[owner.parent])
                                 if owner.parent else np.eye(4))
                    result[node.uuid] = deltas[owner.role] @ np.linalg.inv(inherited) @ base[node.uuid]
                    break
                owner = scene.nodes[owner.parent] if owner.parent else None
        for role, frame in frames.items():
            result['component:' + role] = frame
        return result

    return parts, posed
