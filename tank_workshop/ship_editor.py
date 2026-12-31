"""Transactional six-section Qt editor for offline ship designs."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from xml.etree.ElementTree import Element

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
    QScrollArea, QSpinBox, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget)

from .viewport import Viewport
from .ship_workflow import (CREW_ROLES, ROLE_AXES, ROLE_LABELS, ROLES, RUNTIME_NOTICE,
    apply_ship_config, default_ship_config, export_ship_project, import_ship_model,
    ship_attachment_context, ship_binding, validate_ship, validate_ship_config)
from .water_config import RANGES
from .vehicle_setup import FIELD_LABELS, make_vehicle_fields, validate_vehicle_settings

SECTIONS = {'model': 0, 'hull': 0, 'water': 1, 'navigation': 1, 'mobility': 1,
            'weapons': 2, 'armor': 3, 'modules': 4, 'review': 5, 'export': 5}
WATER_LABELS = {'draft_m': '吃水 / runtime draft', 'enter_depth_m': '接管水深',
    'max_speed_kmh': '水面限速 (km/h)', 'accel_m_s2': '加速度 (m/s²)',
    'drag_m_s2': '滑行阻力 (m/s²)', 'turn_deg_s': '转向速度 (°/s)',
    'buoyancy_max': '最大浮力 / 平衡浮力', 'probe_front_m': '前探针距离 (m)',
    'probe_rear_m': '后探针距离 (m)', 'probe_half_width_m': '探针半宽 (m)',
    'probe_y_m': '探针高度 (m)', 'heave_damp_s': '升沉阻尼',
    'angular_damp_s': '角阻尼', 'bank_deg': '静态横摇 (°)'}
WEAPON_LABELS = [('caliber_mm', '设计口径 (mm)', 1, 2000),
    ('reload_s', '设计装填时间 (s)', .01, 3600), ('ammo_count', '设计载弹量', 0, 100000),
    ('yaw_min_deg', '最小偏航 (°)', -180, 180), ('yaw_max_deg', '最大偏航 (°)', -180, 180),
    ('pitch_min_deg', '最小俯仰 (°)', -90, 90), ('pitch_max_deg', '最大俯仰 (°)', -90, 90),
    ('yaw_speed_deg_s', '偏航转速 (°/s)', .01, 360),
    ('pitch_speed_deg_s', '俯仰转速 (°/s)', .01, 360)]
CREW_LABELS = {'commander': '舰长', 'gunner': '炮手', 'driver': '舵手',
               'loader': '装填手', 'radioman': '通信兵'}


class ShipEditor(QDialog):
    def __init__(self, parent, section='model', *, scene=None):
        super().__init__(parent)
        self.owner = parent
        self.original_scene = scene if scene is not None else parent.scene
        self.scene = deepcopy(self.original_scene)
        self.config = default_ship_config(self.scene)
        self.committed = False
        self._loading = True
        self._binding_edit_id = None
        self.setObjectName('ship_editor')
        self.setWindowTitle('船舶工坊 · 离线设计')
        self.resize(1280, 800)
        root = QVBoxLayout(self)
        body = QHBoxLayout()
        root.addLayout(body, 1)
        self.tabs = QTabWidget(self)
        self.tabs.setObjectName('ship_sections')
        self.tabs.setMinimumWidth(470)
        self.tabs.setMaximumWidth(630)
        body.addWidget(self.tabs)
        self.preview = Viewport(self)
        self.preview.setObjectName('ship_preview')
        self.preview.gizmo_enabled = False
        self.preview.picked.connect(self._pick)
        self.preview.extended_picked.connect(lambda uid: self._pick(uid, True))
        body.addWidget(self.preview, 1)
        self.status = QLabel(self)
        self.status.setObjectName('ship_status')
        self.status.setWordWrap(True)
        self._model_page()
        self._water_page()
        self._weapons_page()
        self._armor_page()
        self._modules_page()
        self._review_page()
        root.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply |
                                   QDialogButtonBox.StandardButton.Cancel, self)
        self.apply_button = buttons.button(QDialogButtonBox.StandardButton.Apply)
        self.apply_button.setText('应用到当前工程')
        self.apply_button.setObjectName('ship_apply')
        self.apply_button.clicked.connect(self.apply)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self._loading = False
        self._refresh_tree()
        self._refresh_bindings()
        self._refresh_preview()
        self.preview.frame_all()
        self.tabs.currentChanged.connect(self._section_changed)
        self.enter_section(section)

    def _page(self, label):
        page = QWidget(self)
        layout = QVBoxLayout(page)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, label)
        return layout

    def _spin(self, name, value, low, high, decimals=3):
        field = QDoubleSpinBox(self)
        field.setObjectName(name)
        field.setDecimals(decimals)
        field.setRange(low, high)
        field.setValue(float(value))
        return field

    def _button(self, label, callback, name):
        button = QPushButton(label, self)
        button.setObjectName(name)
        button.clicked.connect(callback)
        return button

    def _model_page(self):
        layout = self._page('船体与挂点')
        vehicle = deepcopy(self.scene.settings.get('vehicle') or {})
        vehicle['display_name'] = self.config['vessel_name']
        self.vehicle_fields = make_vehicle_fields(vehicle, self)
        self.vehicle = self.vehicle_fields
        self.vessel_name = self.vehicle_fields['display_name']
        self.vessel_name.setObjectName('ship_vessel_name')
        form = QFormLayout()
        for key, label in FIELD_LABELS.items():
            form.addRow('船舶名称' if key == 'display_name' else label, self.vehicle_fields[key])
        layout.addLayout(form)
        self.tree = QTreeWidget(self)
        self.tree.setObjectName('ship_hierarchy')
        self.tree.setHeaderLabels(['对象 / 原层级', '原角色'])
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.itemSelectionChanged.connect(self._model_selection)
        self.tree.setMinimumHeight(180)
        layout.addWidget(self.tree)
        self.transform_fields = {}
        transforms = QFormLayout()
        for key, title in [('position', '局部位置 XYZ (m)'), ('rotation', '局部旋转 XYZ (°)'),
                           ('scale', '局部缩放 XYZ')]:
            row = QWidget(self)
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            controls = []
            for axis in 'XYZ':
                field = self._spin('ship_' + key + '_' + axis.lower(), 1 if key == 'scale' else 0, -100000, 100000)
                field.valueChanged.connect(self._edit_transform)
                controls.append(field)
                line.addWidget(field)
            self.transform_fields[key] = controls
            transforms.addRow(title, row)
        layout.addLayout(transforms)
        layout.addWidget(self._button('添加 OBJ / ZIP（保留对象与材质）', self.import_model, 'ship_import'))
        self.binding_list = QListWidget(self)
        self.binding_list.setObjectName('ship_bindings')
        self.binding_list.setMinimumHeight(95)
        self.binding_list.currentItemChanged.connect(self._select_binding)
        layout.addWidget(self.binding_list)
        bindings = QFormLayout()
        self.binding_name = QLineEdit(self)
        self.binding_name.setObjectName('ship_binding_name')
        self.binding_role = QComboBox(self)
        self.binding_role.setObjectName('ship_binding_role')
        for role in ROLES:
            self.binding_role.addItem(ROLE_LABELS[role], role)
        self.binding_role.currentIndexChanged.connect(self._binding_role_changed)
        self.binding_parent = QComboBox(self)
        self.binding_parent.setObjectName('ship_binding_parent')
        self.binding_axis = QComboBox(self)
        self.binding_axis.addItems(list('XYZ'))
        self.binding_axis.setCurrentText('Y')
        self.binding_axis.setObjectName('ship_binding_axis')
        bindings.addRow('挂点名称', self.binding_name)
        bindings.addRow('船舶角色（另存设置）', self.binding_role)
        bindings.addRow('父挂点', self.binding_parent)
        bindings.addRow('旋转轴', self.binding_axis)
        row = QWidget(self)
        xyz = QHBoxLayout(row)
        xyz.setContentsMargins(0, 0, 0, 0)
        self.pivot_fields = []
        for axis in 'XYZ':
            field = self._spin('ship_pivot_' + axis.lower(), 0, -100000, 100000)
            xyz.addWidget(QLabel(axis, self))
            xyz.addWidget(field)
            self.pivot_fields.append(field)
        bindings.addRow('明确输入世界轴心 (m)', row)
        self.pivot_confirmed = QCheckBox('确认上述轴心由我指定（不推测网格原点）', self)
        self.pivot_confirmed.setObjectName('ship_pivot_confirmed')
        bindings.addRow(self.pivot_confirmed)
        layout.addLayout(bindings)
        controls = QHBoxLayout()
        controls.addWidget(self._button('绑定 / 更新所选对象', self.bind_selection, 'ship_bind_selection'))
        controls.addWidget(self._button('新挂点', self.new_binding, 'ship_new_binding'))
        controls.addWidget(self._button('删除挂点', self.remove_binding, 'ship_remove_binding'))
        layout.addLayout(controls)
        note = QLabel('挂点仅保存在 ship.bindings；原 Node.role、网格、材质与层级保持原语义。'
                      '多炮塔 / 火炮通过明确的父挂点建立跟随关系。', self)
        note.setWordWrap(True)
        layout.addWidget(note)

    def _water_page(self):
        layout = self._page('航行与浮力')
        note = QLabel(RUNTIME_NOTICE, self)
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        self.waterline = self._spin('ship_waterline_y_m', self.config['waterline_y_m'], -100000, 100000)
        form.addRow('离线水线 Y（模型世界坐标 m）', self.waterline)
        self.waterline.valueChanged.connect(self._refresh_preview)
        self.show_waterline = QCheckBox('显示真实网格水线交线 / 探针位置', self)
        self.show_waterline.setObjectName('ship_show_waterline')
        self.show_waterline.setChecked(True)
        self.show_waterline.toggled.connect(self._refresh_preview)
        form.addRow(self.show_waterline)
        self.water_fields = {}
        for key, (low, high) in RANGES.items():
            field = self._spin('ship_water_' + key, self.config['water'][key], low, high, 5 if key == 'substep_s' else 3)
            self.water_fields[key] = field
            field.valueChanged.connect(self._refresh_preview)
            form.addRow(WATER_LABELS.get(key, key), field)
        layout.addLayout(form)
        layout.addStretch()

    def _weapons_page(self):
        layout = self._page('舰载武器')
        text = QLabel('选择模型对象，在船体与挂点页明确炮塔偏航轴和舰炮俯仰轴。'
                      '下方参数为离线武器设计；姿态预览按明确父挂点跟随。', self)
        text.setWordWrap(True)
        layout.addWidget(text)
        row = QHBoxLayout()
        row.addWidget(self._button('绑定炮塔', lambda: self.prepare_binding('turret'), 'ship_bind_turret'))
        row.addWidget(self._button('绑定舰炮', lambda: self.prepare_binding('gun'), 'ship_bind_gun'))
        layout.addLayout(row)
        form = QFormLayout()
        self.weapon_fields = {}
        for key, label, low, high in WEAPON_LABELS:
            field = self._spin('ship_weapon_' + key, self.config['weapon_defaults'][key], low, high,
                               0 if key == 'ammo_count' else 3)
            self.weapon_fields[key] = field
            form.addRow(label, field)
        self.preview_binding = QComboBox(self)
        self.preview_binding.setObjectName('ship_preview_binding')
        self.preview_binding.currentIndexChanged.connect(self._refresh_preview)
        self.preview_angle = self._spin('ship_preview_angle', 0, -360, 360)
        self.preview_angle.valueChanged.connect(self._refresh_preview)
        form.addRow('挂点姿态预览', self.preview_binding)
        form.addRow('预览偏航 / 俯仰 / 桨角 (°)', self.preview_angle)
        layout.addLayout(form)
        layout.addWidget(self._button('预览归零', lambda: self.preview_angle.setValue(0), 'ship_pose_reset'))
        layout.addStretch()

    def _armor_page(self):
        layout = self._page('装甲与碰撞')
        form = QFormLayout()
        self.armor_thickness = self._spin('ship_armor_thickness', self.config['armor']['default_thickness_mm'], 0, 2000)
        form.addRow('新导入碰撞面的初始厚度 (mm)', self.armor_thickness)
        layout.addLayout(form)
        self.collision_summary = QLabel(self)
        self.collision_summary.setWordWrap(True)
        layout.addWidget(self.collision_summary)
        layout.addWidget(self._button('导入专用碰撞 OBJ', self.import_collision, 'ship_import_collision'))
        layout.addWidget(self._button('编辑碰撞面厚度 / 分类 / 位置', self.edit_armor, 'ship_edit_armor'))
        note = QLabel('碰撞与外观分开选择；装甲面属于设计数据。'
                      '导出设计包保留逐面参数，尚无船舶 compound solids 或游戏碰撞构建配方。', self)
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()

    def _modules_page(self):
        layout = self._page('乘员与模块')
        form = QFormLayout()
        self.crew_counts = {}
        for role in CREW_ROLES:
            field = QSpinBox(self)
            field.setObjectName('ship_crew_' + role)
            field.setRange(0, 20)
            field.setValue(sum(seat['role'] == role for seat in self.config['crew']))
            self.crew_counts[role] = field
            form.addRow(CREW_LABELS[role] + '人数', field)
        layout.addLayout(form)
        note = QLabel('耐久为船舶设计值，不来自宿主车辆。位置以所选船体 / 炮塔 / 舰炮挂点的局部坐标保存。'
                      '没有船体挂点时明确使用世界 XYZ 基准；先在模型页指定所需轴心。', self)
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(self._button('编辑模块耐久、乘员位置与跟随预览', self.edit_modules, 'ship_edit_modules'))
        self.module_summary = QLabel(self)
        self.module_summary.setWordWrap(True)
        layout.addWidget(self.module_summary)
        layout.addStretch()

    def _review_page(self):
        layout = self._page('检查与导出')
        self.review_text = QPlainTextEdit(self)
        self.review_text.setObjectName('ship_review_text')
        self.review_text.setReadOnly(True)
        layout.addWidget(self.review_text, 1)
        layout.addWidget(self._button('重新检查当前设计', self.review, 'ship_validate'))
        self.include_obj = QCheckBox('附带 OBJ / MTL 与可用贴图', self)
        self.include_obj.setChecked(True)
        layout.addWidget(self.include_obj)
        layout.addWidget(self._button('导出离线可编辑设计 ZIP', self.export_project, 'ship_export_design'))
        note = QLabel('设计包含 .wotproj、配置、检查报告；尚未进行游戏运行验证。'
                      '输出到新目录，客户端资源保持只读。取消编辑不撤回已经明确导出的独立设计包。', self)
        note.setWordWrap(True)
        layout.addWidget(note)

    def enter_section(self, section):
        if section not in SECTIONS:
            raise ValueError('未知船舶编辑分区：' + str(section))
        self.tabs.setCurrentIndex(SECTIONS[section])
        self._section_changed(self.tabs.currentIndex())

    def _section_changed(self, index):
        if index == 5:
            self.review()
        self._refresh_preview()

    def _refresh_tree(self):
        self._loading = True
        selected = set(self.selected_ids())
        self.tree.clear()
        items = {}
        for uid, node in self.scene.nodes.items():
            item = QTreeWidgetItem([node.name, node.role])
            item.setData(0, Qt.ItemDataRole.UserRole, uid)
            items[uid] = item
        for uid, node in self.scene.nodes.items():
            if node.parent in items:
                items[node.parent].addChild(items[uid])
            else:
                self.tree.addTopLevelItem(items[uid])
            items[uid].setSelected(uid in selected)
        self.tree.expandToDepth(1)
        self._loading = False

    def selected_ids(self):
        return [item.data(0, Qt.ItemDataRole.UserRole) for item in self.tree.selectedItems()]

    def _pick(self, uid, extend=False):
        if uid not in self.scene.nodes:
            return
        if not extend:
            self.tree.clearSelection()
        for item in self.tree.findItems('', Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive):
            if item.data(0, Qt.ItemDataRole.UserRole) == uid:
                item.setSelected(True)
                self.tree.scrollToItem(item)
                break

    def _model_selection(self):
        if self._loading:
            return
        ids = self.selected_ids()
        if ids:
            self._loading = True
            node = self.scene.nodes[ids[-1]]
            for key, fields in self.transform_fields.items():
                for field, value in zip(fields, getattr(node, key)):
                    field.setValue(value)
            self._loading = False
        self._refresh_preview()

    def _edit_transform(self):
        if self._loading:
            return
        ids = self.selected_ids()
        if ids:
            node = self.scene.nodes[ids[-1]]
            for key, fields in self.transform_fields.items():
                setattr(node, key, [field.value() for field in fields])
            self._refresh_preview()

    def _binding_role_changed(self):
        self.binding_axis.setCurrentText(ROLE_AXES[self.binding_role.currentData()])

    def _refresh_bindings(self):
        current = self.preview_binding.currentData()
        self.binding_list.blockSignals(True)
        self.binding_parent.blockSignals(True)
        self.preview_binding.blockSignals(True)
        self.binding_list.clear()
        self.binding_parent.clear()
        self.binding_parent.addItem('世界坐标（无父挂点）', None)
        self.preview_binding.clear()
        self.preview_binding.addItem('中立姿态', None)
        for binding in self.config['bindings']:
            text = '%s · %s · %d 个对象' % (ROLE_LABELS[binding['role']], binding['name'], len(binding['node_ids']))
            item = QListWidgetItem(text, self.binding_list)
            item.setData(Qt.ItemDataRole.UserRole, binding['id'])
            self.binding_parent.addItem(text, binding['id'])
            self.preview_binding.addItem(text, binding['id'])
        self.preview_binding.setCurrentIndex(max(0, self.preview_binding.findData(current)))
        self.binding_list.blockSignals(False)
        self.binding_parent.blockSignals(False)
        self.preview_binding.blockSignals(False)
        self.new_binding()
        self._refresh_summaries()

    def _select_binding(self, current, previous=None):
        if current is None:
            return
        key = current.data(Qt.ItemDataRole.UserRole)
        binding = next(b for b in self.config['bindings'] if b['id'] == key)
        self._binding_edit_id = key
        self.binding_name.setText(binding['name'])
        self.binding_role.setCurrentIndex(self.binding_role.findData(binding['role']))
        self.binding_axis.setCurrentText(binding['axis'])
        self.binding_parent.setCurrentIndex(max(0, self.binding_parent.findData(binding['parent_id'])))
        for field, value in zip(self.pivot_fields, binding['pivot_world_m']):
            field.setValue(value)
        self.pivot_confirmed.setChecked(True)
        self.tree.clearSelection()
        for item in self.tree.findItems('', Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive):
            item.setSelected(item.data(0, Qt.ItemDataRole.UserRole) in binding['node_ids'])

    def new_binding(self):
        self._binding_edit_id = None
        self.binding_name.clear()
        self.binding_parent.setCurrentIndex(0)
        self.pivot_confirmed.setChecked(False)
        self.binding_list.clearSelection()

    def prepare_binding(self, role):
        self.new_binding()
        self.binding_role.setCurrentIndex(self.binding_role.findData(role))
        self.enter_section('model')

    def bind_selection(self):
        if not self.pivot_confirmed.isChecked():
            self.status.setText('先确认所填世界轴心，再建立挂点。')
            return False
        try:
            config = self._values()
            pose_sign = next((binding.get('pose_sign', 1) for binding in config['bindings']
                              if binding['id'] == self._binding_edit_id), 1)
            self.config = ship_binding(self.scene, self.binding_role.currentData(), self.selected_ids(),
                [field.value() for field in self.pivot_fields], name=self.binding_name.text().strip() or None,
                parent_id=self.binding_parent.currentData(), axis=self.binding_axis.currentText(),
                pose_sign=pose_sign, binding_id=self._binding_edit_id, config=config)
        except (ValueError, KeyError, TypeError) as exc:
            self.status.setText(str(exc))
            return False
        self._refresh_bindings()
        self._refresh_preview()
        self.status.setText('明确轴心与组件绑定已写入本次编辑副本。')
        return True

    def remove_binding(self):
        key = self._binding_edit_id
        if not key:
            self.status.setText('先选择要删除的挂点。')
            return False
        if any(binding.get('parent_id') == key for binding in self.config['bindings']):
            self.status.setText('先重新绑定或删除子挂点。')
            return False
        self.config['bindings'] = [binding for binding in self.config['bindings'] if binding['id'] != key]
        for marker, attachment in list(self.config['modules']['attachments'].items()):
            if attachment == 'ship:' + key:
                self.config['modules']['attachments'][marker] = 'hull'
        self._refresh_bindings()
        self._refresh_preview()
        return True

    def _values(self):
        result = deepcopy(self.config)
        result['vessel_name'] = self.vessel_name.text()
        result['water'].update({key: field.value() for key, field in self.water_fields.items()})
        result['waterline_y_m'] = self.waterline.value()
        result['weapon_defaults'].update({key: int(field.value()) if key == 'ammo_count' else field.value()
                                           for key, field in self.weapon_fields.items()})
        result['armor']['default_thickness_mm'] = self.armor_thickness.value()
        crew, keys = [], set()
        for role, field in self.crew_counts.items():
            saved = [seat for seat in result['crew'] if seat['role'] == role]
            for index in range(field.value()):
                crew.append(deepcopy(saved[index]) if index < len(saved) else {'role': role, 'duties': ''})
                keys.add(role + str(index + 1))
        result['crew'] = crew
        modules = result['modules']
        modules['crew_positions'] = {key: value for key, value in modules['crew_positions'].items() if key in keys}
        modules['attachments'] = {key: value for key, value in modules['attachments'].items()
                                  if not key.startswith('crew:') or key[5:] in keys}
        return result

    def build_candidate(self):
        self.vehicle_fields['level'].interpretText()
        vehicle = deepcopy(self.scene.settings.get('vehicle') or {})
        vehicle.update({key: field.text().strip() for key, field in self.vehicle_fields.items()})
        errors = validate_vehicle_settings(vehicle)
        if errors:
            raise ValueError('\n'.join(errors))
        candidate = deepcopy(self.scene)
        candidate.settings['vehicle'] = vehicle
        apply_ship_config(candidate, self._values())
        return candidate

    def preview_matrices(self):
        _, provider = ship_attachment_context(self.scene, self._values())
        key = self.preview_binding.currentData()
        poses = {}
        if key:
            binding = next(b for b in self.config['bindings'] if b['id'] == key)
            name = 'pitch' if binding['role'] == 'gun' else 'angle' if binding['role'] == 'propeller' else 'yaw'
            poses['ship:' + key] = {name: self.preview_angle.value()}
        return provider(poses)

    def _refresh_preview(self, *args):
        if self._loading:
            return
        try:
            matrices = self.preview_matrices()
            items = []
            for uid, node in self.scene.nodes.items():
                visible, ancestor = node.visible, node.parent
                seen = set()
                while ancestor in self.scene.nodes and ancestor not in seen:
                    seen.add(ancestor)
                    visible = visible and self.scene.nodes[ancestor].visible
                    ancestor = self.scene.nodes[ancestor].parent
                item = dict(id=uid, matrix=matrices[uid], visible=visible, empty=not node.mesh_id)
                if node.mesh_id:
                    mesh = self.scene.meshes[node.mesh_id]
                    material = self.scene.materials.get(mesh.material)
                    item.update(positions=mesh.positions, normals=mesh.normals, uvs=mesh.uvs,
                        indices=mesh.indices, color=getattr(material, 'diffuse', (.60, .65, .68)),
                        texture=node.settings.get('preview_texture') or getattr(material, 'diffuse_map', None),
                        material_maps=node.settings.get('material_maps', {}),
                        material_settings=node.settings.get('material_settings', {}),
                        alpha_cutoff=node.settings.get('alpha_cutoff', .1),
                        collision=node.role in ('collision', 'physics', 'trigger'))
                items.append(item)
            if self.tabs.currentIndex() == 1 and self.show_waterline.isChecked():
                from .waterline_marker import contour, quad_item
                triangles = []
                for item in items:
                    if item['empty'] or item.get('collision') or not item['visible']:
                        continue
                    matrix = item['matrix']
                    points = item['positions'] @ matrix[:3, :3].T + matrix[:3, 3]
                    triangles.append(points[item['indices']])
                quads = contour(np.concatenate(triangles), self.waterline.value()) if triangles else None
                if quads is not None:
                    item = quad_item('ship:waterline', quads, (.15, .95, 1.))
                    item['indices'] = item['indices'].reshape(-1, 3)
                    items.append(item)
                from .internal_modules_dialog import marker_mesh
                water = self._values()['water']
                for side in (-1, 1):
                    for end in ('front', 'rear'):
                        point = [side * water['probe_half_width_m'], water['probe_y_m'],
                                 water['probe_front_m'] if end == 'front' else -water['probe_rear_m']]
                        marker = marker_mesh('ship:probe:%s:%d' % (end, side), 'probe', np.eye(4), point)
                        marker['viewport_label'] = '浮力探针'
                        items.append(marker)
            self.preview.selected = set(self.selected_ids())
            self.preview.active = next(iter(self.preview.selected), None)
            self.preview.set_items(items)
        except (ValueError, TypeError, KeyError, np.linalg.LinAlgError) as exc:
            self.status.setText(str(exc))

    def import_model(self):
        path, _ = QFileDialog.getOpenFileName(self, '添加船舶 OBJ / ZIP', '', '模型 (*.obj *.zip)')
        if not path:
            return False
        try:
            imported, _ = import_ship_model(path)
            self.scene.nodes.update(imported.nodes)
            self.scene.meshes.update(imported.meshes)
            self.scene.materials.update(imported.materials)
            self.scene._temporary.extend(imported._temporary)
        except (OSError, ValueError, KeyError) as exc:
            self.status.setText(str(exc))
            return False
        self._refresh_tree()
        self._refresh_preview()
        self.preview.frame_all()
        return True

    def import_collision(self):
        path, _ = QFileDialog.getOpenFileName(self, '导入船舶专用碰撞 OBJ', '', '碰撞 OBJ (*.obj)')
        if not path:
            return False
        try:
            from .design_workflow import collision_obj_surfaces
            surfaces = collision_obj_surfaces(path)
            for surface in surfaces:
                surface['thickness'] = [self.armor_thickness.value()] * len(surface['indices'])
            self.scene.settings['armor_surfaces'] = surfaces
            self.scene.settings['armor_design'] = {'schema': 1, 'overrides': {}}
        except (ValueError, OSError, KeyError) as exc:
            self.status.setText(str(exc))
            return False
        self._refresh_summaries()
        return True

    def edit_armor(self):
        if not self.scene.settings.get('armor_surfaces'):
            self.status.setText('先导入专用碰撞 OBJ，再逐面编辑厚度与分类。')
            return False
        from .armor_editor import ArmorEditorDialog
        working = self.build_candidate()
        dialog = ArmorEditorDialog(self, working, surfaces=working.settings['armor_surfaces'])
        dialog.setWindowTitle('船舶 · 离线碰撞面设计')
        dialog.native_button.hide()
        dialog.obj_button.hide()
        dialog.native_export.setChecked(False)
        dialog.native_export.hide()
        dialog.save_status_label.setText('厚度、分类与位置保存在离线工程；游戏物理写出尚待对应船舶配方。')
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
            self.scene = working
        finally:
            dialog.deleteLater()
        self._refresh_summaries()
        return True

    def edit_modules(self):
        from .internal_modules_dialog import InternalModulesDialog
        try:
            candidate = self.build_candidate()
            config = candidate.settings['ship']
            parts, provider = ship_attachment_context(candidate, config)
        except (ValueError, TypeError, KeyError) as exc:
            self.status.setText(str(exc))
            return False
        crew = []
        for seat in config['crew']:
            element = Element(seat['role'])
            element.text = seat.get('duties', '')
            crew.append(element)
        saved = config['modules']
        health = saved['health']
        references = [item for item in self.preview.items if item['id'] in candidate.nodes]
        dialog = InternalModulesDialog(self, health, crew, saved, references=references,
                                       parts=parts, pose_provider=provider)
        dialog.setWindowTitle('船舶 · 乘员与模块设计（独立于客户端）')
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
            values = dialog.values()
            updated = deepcopy(saved)
            updated['health'].update(values['health'])
            for field in ('positions', 'crew_positions', 'attachments'):
                updated[field] = values[field]
            config['modules'] = updated
            self.config = validate_ship_config(config, self.scene)
        finally:
            dialog.deleteLater()
        self._refresh_summaries()
        return True

    def _refresh_summaries(self):
        self.collision_summary.setText('专用碰撞表面：%d；逐面装甲修改：%d。' %
            (len(self.scene.settings.get('armor_surfaces') or []),
             sum(len(faces) for faces in self.scene.settings.get('armor_design', {}).get('overrides', {}).values())))
        modules = self.config['modules']
        self.module_summary.setText('模块位置 %d · 乘员位置 %d · 跟随记录 %d。\n设计耐久：%s' %
            (len(modules['positions']), len(modules['crew_positions']), len(modules['attachments']),
             '；'.join('%s %d/%d' % (key, *values) for key, values in modules['health'].items())))

    def review(self):
        try:
            report = validate_ship(self.build_candidate())
            self.review_text.setPlainText(report['text'])
            return report
        except (ValueError, KeyError, TypeError) as exc:
            self.review_text.setPlainText(str(exc))
            return {'ok': False, 'errors': [str(exc)]}

    def export_project(self):
        folder = QFileDialog.getExistingDirectory(self, '选择设计包父目录（自动新建独占子目录）')
        if not folder:
            return False
        try:
            candidate = self.build_candidate()
            output = Path(folder) / ('ship_design_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
            archive = export_ship_project(candidate, output, include_obj=self.include_obj.isChecked())
            self.status.setText('离线设计包：' + str(archive))
            return archive
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.status.setText(str(exc))
            return False

    def apply(self):
        if getattr(self.owner, 'scene', self.original_scene) is not self.original_scene:
            self.status.setText('当前工程已切换，请重新打开船舶编辑器。')
            return False
        try:
            candidate = self.build_candidate()
            report = validate_ship(candidate)
            if not report['ok']:
                self.status.setText('\n'.join(report['errors']))
                return False
        except (ValueError, TypeError, KeyError, np.linalg.LinAlgError) as exc:
            self.status.setText(str(exc))
            return False
        if hasattr(self.owner, 'snapshot'):
            self.owner.snapshot()
        target = self.original_scene
        target.nodes, target.meshes = candidate.nodes, candidate.meshes
        target.materials, target.settings = candidate.materials, candidate.settings
        target._temporary = candidate._temporary
        if hasattr(self.owner, 'mark_dirty'):
            self.owner.mark_dirty()
        if hasattr(self.owner, 'refresh'):
            self.owner.refresh()
        self.committed = True
        super().accept()
        return True


def run_ship_editor(parent, section='model'):
    dialog = ShipEditor(parent, section)
    try:
        dialog.exec()
        return dialog.committed
    finally:
        dialog.deleteLater()
