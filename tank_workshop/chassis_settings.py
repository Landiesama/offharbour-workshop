"""Physical chassis settings and visible upper-body placement controls.

Offsets are baked into the editable scene once, by their delta. The exporter
then aligns the private V anchor to that scene's hull origin, compensating its
wheel/skin children. Ground clearance is not inferred from an offline model.
"""
from copy import copy,deepcopy
import numpy as np
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QCheckBox,QDoubleSpinBox,QPushButton
from PySide6.QtCore import Signal


def default_physical_settings(scene):
    if 'physical_chassis' in scene.settings:return False
    if scene.settings.get('native_parts'):return False
    for node in scene.nodes.values():
        part=node.settings.get('source_part') or {}
        if part.get('role')=='chassis' and all(part.get(k) for k in ('nation','vehicle','label','model')):
            scene.settings['physical_chassis']={'enabled':True,'upper_body_offset':[0.,0.,0.]}
            return True
    return False


def configure_physical_chassis(scene,enabled,upper_body_offset):
    """Validate first, move outermost upper-body roots, then commit settings."""
    vector=np.asarray(upper_body_offset,dtype=float)
    if vector.shape!=(3,) or not np.isfinite(vector).all():raise ValueError('上装整体偏移需要三个有限坐标。')
    old=scene.settings.get('physical_chassis') or {}
    before=np.asarray(old.get('upper_body_offset',[0,0,0]),dtype=float)
    delta=vector-before
    cfg=deepcopy(old);cfg.update(enabled=bool(enabled),upper_body_offset=vector.tolist(),anchor_policy='align_scene_preserve_wheels')
    if enabled:
        if scene.settings.get('native_parts'):
            raise ValueError('当前为只引用原资源的换炮工程；缩放物理底盘请使用四步自由装配工程。')
        from .physical_chassis_export import resolve_physical_chassis
        probe=copy(scene);probe.settings=dict(scene.settings,physical_chassis=cfg)
        resolved=resolve_physical_chassis(probe)
    else:resolved={'enabled':False,'status':'explicit_static'}
    upper={'hull','turret','gun','muzzle'}
    roots=[]
    for node in scene.nodes.values():
        if node.role not in upper:continue
        parent=node.parent;has_upper=False
        while parent:
            ancestor=scene.nodes[parent]
            if ancestor.role in upper:has_upper=True;break
            parent=ancestor.parent
        if not has_upper:roots.append(node)
    changes=[]
    if np.any(delta):
        if not roots:raise ValueError('找不到车体/炮塔装配组，未应用上装偏移。')
        for node in roots:
            local_delta=delta if not node.parent else np.linalg.solve(scene.world_matrix(node.parent)[:3,:3],delta)
            changes.append((node,(np.asarray(node.position,dtype=float)+local_delta).tolist()))
    for node,position in changes:node.position=position
    scene.settings['physical_chassis']=cfg
    return {'settings':cfg,'resolved':resolved,'moved_roots':[n.uuid for n,_ in changes],'delta':delta.tolist()}


def physical_chassis_summary(scene):
    cfg=scene.settings.get('physical_chassis')
    if not cfg:return '尚未设置物理底盘；原生底盘自由装配默认保留蒙皮与履带驱动。'
    if not cfg.get('enabled'):return '已显式选择静态底盘；不保留骨骼驱动，履带不会按原生物理运动。'
    from .physical_chassis_export import resolve_physical_chassis
    try:
        resolved=resolve_physical_chassis(scene)
    except ValueError as error:return '物理底盘待调整：'+str(error)
    hulls=[n for n in scene.nodes.values() if n.role=='hull' and not n.mesh_id]
    position='未指定车体组'
    if hulls:
        local=scene.world_matrix(hulls[0].uuid)[:3,3]-np.asarray(resolved['translation'])
        position=' / '.join('%.6f'%v for v in local)+' m'
    return ('原生底盘：%s / %s\n当前统一缩放：%.6g；挂点目标（相对底盘 X/Y/Z）：%s\n'
            '导出对齐原生 V 到车体组，并反补轮系/蒙皮子节点；真实地面离地高度需实机验收。')%(resolved['source_part']['vehicle'],resolved['source_part']['label'],resolved['scale'],position)


class ChassisSettingsWidget(QWidget):
    apply_requested=Signal()
    def __init__(self,parent=None):
        super().__init__(parent);layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self.enabled=QCheckBox('缩放时保留原生物理履带与轮组驱动');self.enabled.setObjectName('preserve_physical_chassis');layout.addWidget(self.enabled)
        note=QLabel('物理底盘：支持单一原生底盘的正统一缩放和平移；不支持的变换会阻止导出，不自动退回静态。\n上装整体偏移同时移动车体、炮塔与主炮，履带和轮子保持原位。');note.setWordWrap(True);layout.addWidget(note)
        row=QHBoxLayout();self.offset=[]
        for axis in 'XYZ':
            row.addWidget(QLabel(axis));spin=QDoubleSpinBox();spin.setRange(-1000,1000);spin.setDecimals(6);spin.setSingleStep(.01);spin.setSuffix(' m');spin.setObjectName('upper_body_offset_'+axis.lower());row.addWidget(spin);self.offset.append(spin)
        layout.addLayout(row)
        self.apply_button=QPushButton('应用物理底盘设置与上装偏移');self.apply_button.setObjectName('apply_physical_chassis');self.apply_button.clicked.connect(self.apply_requested.emit);layout.addWidget(self.apply_button)
        self.status=QLabel();self.status.setWordWrap(True);self.status.setObjectName('physical_chassis_status');layout.addWidget(self.status)
    def load_scene(self,scene):
        cfg=scene.settings.get('physical_chassis') or {}
        self.enabled.setChecked(bool(cfg.get('enabled',False)))
        for spin,value in zip(self.offset,cfg.get('upper_body_offset',[0,0,0])):spin.setValue(float(value))
        self.status.setText(physical_chassis_summary(scene))
    def values(self):return self.enabled.isChecked(),[spin.value() for spin in self.offset]
