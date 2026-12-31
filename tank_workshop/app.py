"""Desktop scene editor for WoT assembly projects."""
import copy,json,re,sys,traceback
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QAction,QKeySequence
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QFormLayout,QHBoxLayout,QTreeWidget,QTreeWidgetItem,QDockWidget,QDoubleSpinBox,QLineEdit,QComboBox,QCheckBox,QPushButton,QFileDialog,QMessageBox,QInputDialog,QPlainTextEdit,QLabel,QTabWidget,QSpinBox,QMenu,QDialog,QStackedWidget)
from .viewport import Viewport,configure_gl
from .core import Scene
from .i18n import trs, initialize_language, get_language, set_language, save_language
from .prerequisites import PREREQUISITES, check_and_install
from .app_settings import detect_client_version, load_client_settings, save_client_settings
from .qt_i18n import install_qt_standard_translations, install_qt_translation
install_qt_translation()

ROOT=(Path(sys.executable).resolve().parent if getattr(sys,'frozen',False)
      else Path(__file__).resolve().parent.parent)
SAMPLE=Path(r'G:\Builders Workshop\Blender Source File\02_通用三维文件\Tanks\Mark_V.zip')
ROLES=['mesh','hull','chassis','turret','gun','muzzle','attachment','track_left','track_right','wheel','collision','physics','trigger','empty']


def instance_world_position(instance):
    """Absolute placement recorded by the part wizard for one instance.

    The wizard keeps the delta the user dragged (position) next to the
    world_position it drew; older callers only carry a delta, so fall through.
    """
    for key in ('world_position','position'):
        value=instance.get(key)
        if value:return [float(v) for v in value]
    return [0.0,0.0,0.0]


def instance_transform(instance):
    """(world position, rotation degrees, scale) of one assembly instance."""
    return (instance_world_position(instance),
            [float(v) for v in instance.get('rotation_deg') or (0.0,0.0,0.0)],
            [float(v) for v in instance.get('scale') or (1.0,1.0,1.0)])


def role_instance_position(instances,role):
    """World position of the first instance of a role, or None."""
    for instance in instances or []:
        if instance.get('role')==role:return instance_world_position(instance)
    return None


def import_assembly_instances(scene,sources,instances,cache_root):
    """Import every wizard instance as its own nodes, keeping its transform.

    Duplicates are real copies: each instance gets its own nodes tagged with
    instance_id, placed at the world transform the wizard preview showed.
    """
    from .component_library import import_part
    imported=[]
    for index,instance in enumerate(instances or []):
        part=instance.get('part')
        if not part:continue
        position,rotation_deg,scale=instance_transform(instance)
        tag='%02d_%s' % (index,instance.get('instance_id') or 'part')
        nodes=import_part(scene,sources,part,Path(cache_root)/re.sub(r'[^A-Za-z0-9_.-]+','-',str(tag)))
        for node in nodes:
            node.position=list(position)
            node.rotation=list(rotation_deg)
            node.scale=list(scale)
            node.settings.update(instance_id=str(instance.get('instance_id') or ''),
                                 assembly_role=str(instance.get('role') or ''))
        imported.extend(nodes)
    return imported

class Window(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle(trs('WoT 坦克工坊 · 开发版'));self.resize(1500,950)
        self.scene=Scene();self.project=None;self.history=[];self.future=[];self.loading=False;self.weapon_poses={};self.dirty=False;self._docks_fixed=False;self.compatibility_inventory=None;self.workbench_category=None;self.workbench_step=0
        self.scene.settings.update(export_normal_sign=-1,normal_conversion_rule='wot_N_only_v1')
        from .gui_presets import apply_gui_preset
        apply_gui_preset(self.scene)
        self.viewport=Viewport();self.viewport.allow_local_rotation=True;self.setCentralWidget(self.viewport);self.viewport.picked.connect(self.pick)
        self.viewport.setToolTip(self.viewport.toolTip()+'\nR → Z：世界Z；R → Z → Z：本地Z（X/Y同理）；多选使用最后选中对象的本地轴')
        self.viewport.extended_picked.connect(lambda uid:self.pick(uid,extend=True))
        self.viewport.add_requested.connect(self.show_add_menu)
        self.pivot_drag=False
        self.viewport.drag_started.connect(lambda uid:self.snapshot())
        self.viewport.translated.connect(lambda uid,pos:self.guard(lambda:self.translate_from_view(uid,pos)))
        self.viewport.drag_finished.connect(lambda uid:self.selection())
        self.viewport.context_requested.connect(self.parent_menu_at)
        self.transform_session=None
        self.viewport.transform_requested.connect(lambda mode:self.guard(lambda:self.begin_keyboard_transform(mode)))
        self.viewport.transform_updated.connect(self.update_keyboard_transform)
        self.viewport.transform_finished.connect(self.finish_keyboard_transform)
        self.tree=QTreeWidget();self.tree.setHeaderLabels(['组件 / 零件','类型'])
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.setColumnWidth(0,240);self.tree.header().setStretchLastSection(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu);self.sel_order=[]
        self.tree.installEventFilter(self);self.tree.viewport().installEventFilter(self)
        self.tree.itemSelectionChanged.connect(self.selection);self.tree.itemClicked.connect(self.activate_tree_item);self.dock_left=self.dock('场景与父子级',self.tree,Qt.DockWidgetArea.LeftDockWidgetArea)
        self.viewport.selection_cleared.connect(self.tree.clearSelection)
        from .mirror_sidebar import MirrorSidebar
        self.mirror_sidebar = MirrorSidebar(self.viewport, lambda: self.scene, self.selected_ids,
            self.commit_mirror, active_getter=lambda: self.active_id())
        self.viewport.mirror_requested.connect(self.mirror_sidebar.open_for_selection)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumHeight(150);self.log.setMinimumHeight(110)
        self.dock_log=self.dock('操作记录与验证',self.log,Qt.DockWidgetArea.BottomDockWidgetArea)
        self.tabs=QTabWidget();self.dock_right=self.dock('对象与工程属性',self.tabs,Qt.DockWidgetArea.RightDockWidgetArea)
        self.build_properties();self.build_vehicle();self.build_menus()
        self.tabs.setMinimumWidth(300);self.dock_left.setMinimumWidth(240);self.dock_right.setMinimumWidth(340)
        self.viewport.setMinimumWidth(320)
        self.statusBar().showMessage('X 左右 / Y 向上 / Z 前后 · 光照预设为近似，尚未完成 WoT shader 对照校准')
        self.update_title()
        self._build_workbench_shell()
        self.prerequisite_status=QLabel('')
        self.prerequisite_status.setObjectName('prerequisite_status')
        self.statusBar().addPermanentWidget(self.prerequisite_status)
        self.prerequisite_report=None
        self.log.appendPlainText('开发工作台：支持对象装配。完整游戏车辆导出与 Havok 编码逐项验收；候选资源不等于已验证成品车。')
        QTimer.singleShot(0,self.refresh_client_inventory)
    def open_project_from_home(self):
        path, _ = QFileDialog.getOpenFileName(self, trs('打开已有工坊工程'), str(ROOT / 'projects'), trs('工坊工程') + ' (*.wotproj *.json)')
        if not path:
            return False
        if self.dirty and QMessageBox.question(self, trs('打开工程'),
                trs('放弃当前未保存修改，打开所选工程？')) != QMessageBox.StandardButton.Yes:
            return False
        self.open_project(path)
        return True

    def _build_workbench_shell(self):
        from .workbench import WorkbenchBar, WorkbenchHome, TankModelSourcePage, AircraftTypePage
        current = self.takeCentralWidget()
        self._editor_view = current
        self._central_stack = QStackedWidget(self)
        self._home_page = WorkbenchHome(self)
        self._central_stack.addWidget(self._home_page)
        self._central_stack.addWidget(self._editor_view)
        self._tank_source_page = TankModelSourcePage(self)
        self._central_stack.addWidget(self._tank_source_page)
        self._tank_source_page.source_selected.connect(lambda source: self.guard(lambda: self.start_tank_project(source)))
        self._tank_source_page.home_requested.connect(self.enter_home)
        self._tank_source_page.resume_requested.connect(lambda: self.enter_workbench('tank', editing=True))
        self._aircraft_type_page = AircraftTypePage(self)
        self._central_stack.addWidget(self._aircraft_type_page)
        self._aircraft_type_page.home_requested.connect(self.enter_home)
        self._aircraft_type_page.aircraft_selected.connect(lambda kind: self.guard(lambda: self.choose_aircraft_type(kind)))
        self.setCentralWidget(self._central_stack)
        self._home_page.workbench_selected.connect(lambda key: self.guard(lambda: self.choose_workbench(key)))
        self._home_page.open_project_requested.connect(lambda: self.guard(self.open_project_from_home))
        self._home_page.language_requested.connect(self.change_language)
        self.workbench_bar = None
        self.menuBar().setVisible(False)
        self.legacy_toolbar.setVisible(False)
        for dock in (self.dock_left, self.dock_right, self.dock_log):
            dock.setVisible(False)
        self._central_stack.setCurrentWidget(self._home_page)
        self.setWindowTitle(trs('WoT 载具工坊'))

    def enter_home(self):
        self.workbench_category = None
        self.menuBar().setVisible(False)
        self.legacy_toolbar.setVisible(False)
        if self.workbench_bar:
            self.removeToolBar(self.workbench_bar)
            self.workbench_bar.deleteLater()
            self.workbench_bar = None
        for dock in (self.dock_left, self.dock_right, self.dock_log):
            dock.setVisible(False)
        self._central_stack.setCurrentWidget(self._home_page)
        self.setWindowTitle(trs('WoT 载具工坊'))

    def change_language(self):
        from .language_dialog import choose_language
        code = choose_language(self, current=get_language(), first_run=False)
        if not code:
            return False
        set_language(code)
        try:
            save_language(code)
        except OSError:
            QMessageBox.warning(self, trs('语言已保存'), trs('语言设置写入失败，本次会话仍使用所选语言。'))
        else:
            QMessageBox.information(self, trs('语言已保存'), trs('界面语言将在下次启动时生效。'))
        return True

    def choose_workbench(self, key):
        if key == 'tank':
            return self.show_tank_sources()
        if key == 'ship_external':
            if self.scene.nodes and self.scene.settings.get('workbench_category') == 'ship_external':
                self.enter_workbench('ship_external', editing=True)
                return True
            if self.dirty and QMessageBox.question(self, trs('新建船舶工程'),
                    trs('放弃当前未保存修改，创建船舶工程？')) != QMessageBox.StandardButton.Yes:
                return False
            return self.start_ship_external()
        if key != 'helicopter_external':
            raise ValueError('未知工坊：' + str(key))
        return self.show_aircraft_types()

    def show_aircraft_types(self):
        self.enter_home()
        self._central_stack.setCurrentWidget(self._aircraft_type_page)
        self.setWindowTitle(trs('WoT 飞机工坊 · 选择机型'))

    def choose_aircraft_type(self, kind):
        if kind == 'fixed_wing':
            if self.scene.nodes and self.scene.settings.get('workbench_category') == 'fixed_wing_external':
                return self.enter_workbench('fixed_wing_external', editing=True)
            if self.dirty and QMessageBox.question(self, trs('新建固定翼工程'),
                    trs('放弃当前未保存修改，创建固定翼模型工程？')) != QMessageBox.StandardButton.Yes:
                return False
            return self.start_fixed_wing_external()
        if kind != 'helicopter':
            return False
        key = 'helicopter_external'
        settings = self.scene.settings
        is_aircraft = (settings.get('workbench_category') == 'helicopter_external' or
                       'helicopter' in settings or 'z10me_ground' in settings)
        if self.scene.nodes and is_aircraft:
            return self.enter_workbench(key, editing=True)
        if self.dirty and QMessageBox.question(self, trs('新建飞机工程'),
                trs('放弃当前未保存修改，创建新飞机工程？')) != QMessageBox.StandardButton.Yes:
            return False
        if not self.start_helicopter_external():
            return False
        self.enter_workbench(key, editing=True)
        self.select_workbench_step(0)
        return True

    def show_tank_sources(self):
        self.enter_home()
        self._tank_source_page.resume_button.setVisible(bool(self.scene.nodes) and
            not any(key in self.scene.settings for key in ('helicopter', 'z10me_ground')) and
            self.scene.settings.get('workbench_category') not in ('helicopter_external', 'fixed_wing_external', 'ship_external'))
        self._central_stack.setCurrentWidget(self._tank_source_page)
        self.setWindowTitle(trs('WoT 坦克工坊 · 选择模型来源'))

    def start_tank_project(self, source):
        if source not in ('combine', 'obj'):
            raise ValueError('未知模型来源：' + str(source))
        if self.dirty and QMessageBox.question(self, trs('新建坦克工程'),
                trs('放弃当前未保存修改，创建新坦克工程？')) != QMessageBox.StandardButton.Yes:
            return False
        if not self.start_linear_workflow(source=source, model_only=True):
            return False
        if self.project is not None:
            return True
        self.scene.settings['model_source'] = self.scene.settings.get('workflow', {}).get('source', source)
        self.enter_workbench('tank', editing=True)
        self.select_workbench_step(0)
        return True

    def enter_workbench(self, key, *, editing=None):
        from .workbench import WORKBENCHES, WorkbenchBar, normalize_workbench, workbench_spec
        key = normalize_workbench(key)
        if key not in WORKBENCHES and key != 'fixed_wing_external':
            raise ValueError('未知制作工作台：' + str(key))
        if editing is None:
            editing = self.project is not None
        if key == 'tank':
            if not editing and not self.scene.nodes:
                return self.show_tank_sources()
            editing = True
        self.mirror_sidebar.cancel()
        if self.workbench_bar:
            self.removeToolBar(self.workbench_bar)
            self.workbench_bar.deleteLater()
        self.workbench_category = key
        self.workbench_step = 0
        self.scene.settings['workbench_category'] = key
        self.workbench_bar = WorkbenchBar(key, self, editing=editing)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.workbench_bar)
        self.workbench_bar.step_selected.connect(lambda index: self.guard(lambda: self.select_workbench_step(index)))
        self.workbench_bar.next_requested.connect(lambda: self.guard(self.next_workbench_step))
        self.workbench_bar.home_requested.connect(self.enter_home)
        self.workbench_bar.bind_save(lambda: self.guard(self.save))
        self.workbench_bar.undo_button.clicked.connect(lambda: self.guard(self.undo))
        self.workbench_bar.redo_button.clicked.connect(lambda: self.guard(self.redo))
        self.workbench_bar.bind_export(lambda: self.guard(self.review_current_workbench))
        if key == 'fixed_wing_external':
            self.workbench_bar.export_button.setText(trs('游戏导出（待接入）'))
            self.workbench_bar.export_button.setEnabled(False)
            self.workbench_bar.next_button.setVisible(False)
        self.workbench_bar.set_step(0)
        self.menuBar().setVisible(False)
        self.legacy_toolbar.setVisible(False)
        for dock in (self.dock_left, self.dock_right, self.dock_log):
            dock.setVisible(True)
        self._central_stack.setCurrentWidget(self._editor_view)
        for index in range(self.tabs.count()):
            self.tabs.setTabVisible(index, key != 'helicopter_external' or index not in (1, 2, 4))
        if key in ('fixed_wing_external', 'ship_external'):
            self.tabs.setCurrentIndex(0)
            self.dock_right.hide()
        elif key == 'helicopter_external':
            self.tabs.setCurrentIndex(0)
        self.update_title()
        self.log.appendPlainText('进入工作台：' + workbench_spec(key)['title'])
        if not editing and not self.scene.nodes:
            QTimer.singleShot(0, lambda: self.guard(lambda: self.start_category_project(key)))

    def select_workbench_step(self, index):
        if not self.workbench_bar:
            return
        self.workbench_step = max(0, min(index, self.workbench_bar.step_count - 1))
        self.workbench_bar.set_step(self.workbench_step)
        self.log.appendPlainText('工作台步骤：%d' % (self.workbench_step + 1))
        if not self.scene.nodes:
            return
        if self.workbench_category == 'fixed_wing_external':
            if self.workbench_step == 1:
                return self.open_fixed_wing_gear_test()
            if self.workbench_step == 2:
                return self.open_fixed_wing_roll_test()
            self.viewport.frame_all()
            return
        if self.workbench_category == 'ship_external':
            return self.edit_ship_section(self.workbench_step)
        if self.workbench_category == 'helicopter_external':
            return self.edit_helicopter_section(self.workbench_step)
        return self.edit_existing_project_section(self.workbench_step)

    def open_fixed_wing_gear_test(self, *, auto_play=False):
        if self.workbench_category != 'fixed_wing_external':
            raise ValueError('先打开固定翼工程。')
        from .landing_gear_editor import run_landing_gear_test
        if self.workbench_bar:
            self.workbench_step = 1
            self.workbench_bar.set_step(1)
        return run_landing_gear_test(self, auto_play=auto_play)

    def open_fixed_wing_roll_test(self, *, auto_play=False):
        if self.workbench_category != 'fixed_wing_external':
            raise ValueError('先打开固定翼工程。')
        from .fixed_wing_roll_editor import run_roll_pivot_editor
        if self.workbench_bar:
            self.workbench_step = 2
            self.workbench_bar.set_step(2)
        return run_roll_pivot_editor(self, auto_play=auto_play)

    def open_sail_preview(self, *, auto_play=True):
        if not self.scene.nodes:
            raise ValueError('先打开包含帆布绑定的船舶工程。')
        from .sail_preview_dialog import run_sail_preview
        return run_sail_preview(self, auto_play=auto_play)

    def edit_ship_section(self, index):
        if index == 3:
            from .design_workflow import run_armor_stage
            return run_armor_stage(self, show_intro=False, load_native=False)
        if index == 5:
            return self.review_ship()
        from .ship_editor import run_ship_editor
        section = {0:'model', 1:'water', 2:'weapons', 4:'modules'}[index]
        return run_ship_editor(self, section)

    def review_current_workbench(self):
        if self.workbench_category == 'ship_external':
            return self.review_ship()
        if self.workbench_category == 'helicopter_external':
            return self.review_helicopter()
        return self.review_design()

    def review_ship(self):
        from .ship_workflow import validate_ship
        report = validate_ship(self.scene)
        dialog = QDialog(self)
        dialog.setObjectName('ship_review_dialog')
        dialog.setWindowTitle('船舶工坊 · 检查与导出')
        dialog.resize(760, 560)
        layout = QVBoxLayout(dialog)
        text = QPlainTextEdit(dialog)
        text.setReadOnly(True)
        text.setPlainText(report['text'])
        layout.addWidget(text)
        row = QHBoxLayout()
        save = QPushButton('保存船舶工程', dialog)
        save.clicked.connect(lambda: self.guard(self.save))
        export = QPushButton('导出船舶设计包', dialog)
        export.setEnabled(report['ok'])
        exported = []
        def finish():
            result = self.export_ship_design()
            if result:
                exported.append(result)
                dialog.accept()
        export.clicked.connect(lambda: self.guard(finish))
        close = QPushButton('返回编辑', dialog)
        close.clicked.connect(dialog.reject)
        for button in (save, export, close):
            row.addWidget(button)
        layout.addLayout(row)
        try:
            dialog.exec()
            return bool(exported)
        finally:
            dialog.deleteLater()

    def export_ship_design(self, output_dir=None):
        from datetime import datetime
        from .ship_workflow import export_ship_project
        from .vehicle_setup import filename_stem_from_display
        if output_dir is None:
            parent = QFileDialog.getExistingDirectory(self, '选择船舶设计包输出父目录', str(ROOT))
            if not parent:
                return False
            name = self.scene.settings.get('vehicle', {}).get('display_name', '船舶')
            output_dir = Path(parent) / (filename_stem_from_display(name) + '_ship_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        result = export_ship_project(self.scene, output_dir)
        self.log.appendPlainText('船舶设计包已导出：' + str(result))
        QMessageBox.information(self, '船舶设计包已导出', str(result) + '\n包含工程、航行配置与检查报告。')
        return result

    def start_ship_external(self, path=None, display=None):
        from .ship_workflow import import_ship_model
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, '导入船舶外部模型', str(ROOT / '模型参考'), '模型 (*.obj *.zip)')
            if not path:
                return False
        if display is None:
            display, accepted = QInputDialog.getText(self, '船舶工程', '船舶名称', text=Path(path).stem)
            if not accepted or not display.strip():
                return False
        scene, report = import_ship_model(path, display)
        self.mirror_sidebar.cancel()
        self.scene = scene
        self.project = None
        self.history = []; self.future = []; self.sel_order = []
        self.weapon_poses = {}; self.rig_state = None
        for key, value in scene.settings.get('vehicle', {}).items():
            if key in self.vehicle:
                self.vehicle[key].setText(str(value))
        self.host_vehicle.clear()
        self.dirty = True
        self.refresh()
        self.enter_workbench('ship_external', editing=True)
        self.viewport.frame_all()
        self.log.appendPlainText('船舶模型已导入：' + display + '；六步船舶编辑流程已就绪。')
        return True

    def edit_helicopter_section(self, index):
        if index in (0, 1, 2, 3):
            from .helicopter_editor import run_helicopter_editor
            return run_helicopter_editor(self, ('model', 'rotors', 'flight', 'effects')[index])
        if index == 4:
            from .existing_project_editor import run_existing_project_editor
            return run_existing_project_editor(self, 'weapons')
        if index == 5:
            from .design_workflow import run_armor_stage
            return run_armor_stage(self, show_intro=False)
        if index == 6:
            return self.review_helicopter()

    def review_helicopter(self):
        from .helicopter_config import default_config, validate_config
        config = validate_config(default_config(self.scene), self.scene)
        missing = [label for key, label in (('main_rotor', '主旋翼'), ('tail_rotor', '尾桨'))
                   if not config[key].get('node_id')]
        if missing:
            raise ValueError('先在主旋翼与尾桨中绑定：' + '、'.join(missing))
        from .helicopter_review import run_helicopter_review
        return run_helicopter_review(self)

    def edit_existing_project_section(self, index):
        if index in (0, 1, 2):
            from .existing_project_editor import run_existing_project_editor
            return run_existing_project_editor(self, ('model', 'weapons', 'mobility')[index])
        if index == 3:
            from .design_workflow import run_armor_stage
            return run_armor_stage(self, show_intro=False)
        if index == 4:
            from .internal_modules_dialog import run_internal_modules_stage
            return run_internal_modules_stage(self)
        if index == 5:
            self.tabs.setCurrentIndex(5)
            self.dock_right.show()
            return
        if index == 6:
            return self.review_design()

    def next_workbench_step(self):
        if self.workbench_category == 'fixed_wing_external':
            return
        if not self.scene.nodes:
            raise ValueError('先完成当前工作台的模型导入或组件装配。')
        if self.workbench_step >= self.workbench_bar.step_count - 1:
            return self.review_current_workbench()
        self.select_workbench_step(self.workbench_step + 1)

    def start_category_project(self, key):
        if key == 'ship_external':
            return self.start_ship_external()
        if key == 'fixed_wing_external':
            return self.start_fixed_wing_external()
        if key == 'tank_component':
            return self.start_tank_project('combine')
        if key == 'tank_external':
            return self.start_tank_project('obj')
        if key == 'tank':
            return self.show_tank_sources()
        return self.start_helicopter_external()

    def start_fixed_wing_external(self, path=None, display=None):
        from .fixed_wing import import_fixed_wing_model
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, '导入固定翼外部模型',
                str(ROOT / '模型参考'), '模型 (*.obj *.zip)')
            if not path:
                return False
        if display is None:
            display, accepted = QInputDialog.getText(self, '固定翼工程', '飞机名称', text=Path(path).stem)
            if not accepted or not display.strip():
                return False
        scene = import_fixed_wing_model(path, display)
        self.mirror_sidebar.cancel()
        self.scene = scene
        self.project = None
        self.history = []; self.future = []; self.sel_order = []
        self.weapon_poses = {}; self.rig_state = None
        self.dirty = True
        self.refresh()
        self.enter_workbench('fixed_wing_external', editing=True)
        self.viewport.frame_all()
        self.log.appendPlainText('固定翼模型已导入：%s；当前阶段：机体模型。' % display)
        return True

    def start_helicopter_external(self):
        from .vehicle_setup import default_vehicle_settings
        display, ok = QInputDialog.getText(self, '直升机身份', '直升机名称', text='新直升机')
        if not ok or not display.strip():
            return False
        path, _ = QFileDialog.getOpenFileName(self, '导入直升机外部模型', '', '模型 (*.obj *.zip)')
        if not path:
            return False
        values = default_vehicle_settings(display.strip())
        values.update({'nation':'china','class':'lightTank','level':'10'})
        scene = Scene()
        scene.settings.update(vehicle=values, workbench_category='helicopter_external',
                              workflow={'mode':'new','source':'obj','step':'external_model'},
                              export_normal_sign=-1, normal_conversion_rule='wot_N_only_v1')
        imported = scene.import_zip(path) if path.lower().endswith('.zip') else scene.import_obj(path)
        for node in imported:
            node.settings['aircraft_role'] = 'airframe'
        self.scene = scene
        self.project = None
        self.history=[]; self.future=[]; self.dirty=True
        self.refresh(); self.viewport.frame_all(); self.update_title()
        self.log.appendPlainText('直升机外部模型已导入：%s' % path)
        return True

    def dock(self,name,widget,area):
        dock=QDockWidget(name,self);dock.setWidget(widget);self.addDockWidget(area,dock);return dock
    def action(self,menu,title,fn,key=None):
        a=QAction(title,self);a.triggered.connect(lambda _=False:self.guard(fn))
        if key:a.setShortcut(QKeySequence(key))
        menu.addAction(a);return a
    def guard(self,fn):
        try:return fn()
        except Exception as e:
            detail=traceback.format_exc();self.log.appendPlainText(detail)
            print(detail,file=sys.stderr,flush=True)
            QMessageBox.critical(self,'操作未完成',str(e))
    def build_menus(self):
        f=self.menuBar().addMenu('文件')
        self.save_actions = []
        for title,fn,key in [('新建',self.new,'Ctrl+N'),('打开工程',self.open_project,'Ctrl+O'),('保存工程',self.save,'Ctrl+S'),('另存工程',lambda:self.save(True),'Ctrl+Shift+S'),('导入 OBJ / ZIP / 静态 WoT 模型',self.import_file,'Ctrl+I'),('导入 Mark_V 案例',lambda:self.import_file(str(SAMPLE)),None),('Mark_V 快速装配（名称规则）',self.rig_mark_v,None),('导出装配 OBJ',self.export_obj,None)]:
            action = self.action(f,title,fn,key)
            if key in ('Ctrl+S', 'Ctrl+Shift+S'):
                action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
                self.addAction(action)
                self.save_actions.append(action)
        self.action(f,'从已有坦克添加部件',self.import_component_library)
        self.action(f,'更新原生部件预览（保留坐标）',self.refresh_native_preview)
        e=self.menuBar().addMenu('编辑')
        self.undo_action = self.action(e,'撤销',self.undo,'Ctrl+Z')
        self.redo_action = self.action(e,'重做',self.redo,'Ctrl+Y')
        self.redo_action.setShortcuts([QKeySequence('Ctrl+Y'), QKeySequence('Ctrl+Shift+Z')])
        # Hidden menu actions have no active shortcut widget in the workbench shell.
        # Register the same actions on the window; native text editors retain their
        # ShortcutOverride handling, and modal dialogs keep their own undo stacks.
        for action in (self.undo_action, self.redo_action):
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            self.addAction(action)
        self.action(e,'删除所选',self.delete,'Delete')
        a=self.menuBar().addMenu('装配与挂点')
        for title,fn in [('所选建立组件组',self.group),('创建 Empty',self.empty),('以最后选择为父级（Ctrl+P）',self.parent_to_active),('解除父级（保持世界位置）',self.unparent),('移动轴心（保持子物体位置）',self.pivot),('来源轴向与单位转换',self.convert_axes)]:self.action(a,title,fn,('Ctrl+P' if title.startswith('以最后选择') else None))
        self.action(a,'添加空物体转轴（Shift+A）',self.show_add_menu)
        self.action(a,'设置转轴（最后选中的空物体）',self.set_rotation_pivot)
        self.action(a,'检查 WoT 转轴映射',self.check_pivot_mapping)
        v=self.menuBar().addMenu('视图')
        self.action(v,'本地预览：车库光照（近似）',lambda:self.mode('hangar'));self.action(v,'本地预览：战斗光照（近似）',lambda:self.mode('battle'))
        self.action(v,'聚焦全部',self.viewport.frame_all,'F');self.action(v,'线框开关',self.wire)
        self.action(v,'透视 / 正交',self.ortho)
        self.action(v,'移动轴：世界 / 局部',self.toggle_gizmo_space)
        self.action(v,'移动轴：部件 / 仅Empty轴心',self.toggle_pivot_drag)
        for title,yaw,pitch in [('前视',0,0),('后视',180,0),('左视',-90,0),('右视',90,0),('顶视',0,89)]:
            self.action(v,title,lambda y=yaw,p=pitch:self.angle(y,p))
        for title,index in [('炮塔与火炮',1),('履带与底盘',2),('材质与贴图',3),('Havok与装甲',4),('车辆数据',5)]:
            m=self.menuBar().addMenu(title);self.action(m,'打开属性面板',lambda i=index:self.tabs.setCurrentIndex(i))
        r=self.menuBar().addMenu('原版资源');self.action(r,'浏览 PKG / wotmod 内容',self.package_browser)
        self.action(r,'游戏原生画面对照：车库',lambda:self.show_game_render('hangar'))
        self.action(r,'游戏原生画面对照：战斗',lambda:self.show_game_render('battle'))
        self.action(r,'战斗挂点：炮塔与火炮的战斗位置…',self.edit_battle_mount)
        self.action(r,'修复原生预览纹理绑定（保留自定义）',self.repair_native_materials)
        tools=self.menuBar().addMenu('工具')
        self.action(tools,'船舶帆布布料与收放预览',self.open_sail_preview)
        x=self.menuBar().addMenu('导出与验证');self.action(x,'检查当前工程',self.validate);self.action(x,'模型加载诊断（闪退排查）',self.show_load_diagnostics)
        self.action(x,'管理已有模组：卸载组合中的车包',self.manage_installed_mods)
        self.action(x,'坦克表现与装甲设计',self.edit_armor_design)
        self.action(x,'检查与导出步骤',self.review_design)
        self.action(x,'导出静态模型资源候选',self.export_candidate)
        self.action(x,'按 TAP 规则打包资源目录',self.package_staging)
        self.action(x,'导出已编译机制散件到 res_mods',self.export_scripts)
        self.action(x,'能力与验收状态',self.capabilities)
        bar=self.addToolBar('旧版编辑工具');bar.setMovable(False);self.legacy_toolbar=bar
        for text,fn in [('导入',self.import_file),('分组',self.group),('Empty',self.empty),('添加转轴',self.show_add_menu),('设置转轴',self.set_rotation_pivot),('设置父级',self.parent_to_active),('车库',lambda:self.mode('hangar')),('战斗',lambda:self.mode('battle')),('聚焦',self.viewport.frame_all),('保存',self.save)]:
            a=QAction(text,self);a.triggered.connect(lambda checked=False,f=fn:self.guard(f));bar.addAction(a)
        bar.addSeparator();self.workflow_label=QLabel('  外观装配 → 装甲设计 → 检查与导出  ');bar.addWidget(self.workflow_label)
        self.workflow_next=QPushButton('下一步：设计表现 →');self.workflow_next.setObjectName('workflow_next_button');self.workflow_next.clicked.connect(lambda:self.guard(self.next_design_step));bar.addWidget(self.workflow_next)
    def next_design_step(self):
        if not self.scene.nodes:raise ValueError('先导入并装配坦克外观。')
        from .design_workflow import run_armor_stage,run_review_stage
        if self.scene.settings.get('workflow_stage')=='armor_done':return run_review_stage(self)
        result=run_armor_stage(self)
        self.update_workflow_step()
        return result
    def show_game_render(self,mode='hangar'):
        from .game_render_view import GameRenderDialog
        root=self.client_root.text().strip()
        if not root:
            QMessageBox.information(self,trs('选择 WoT 客户端目录'),trs('请先在“车辆”页选择 WoT 客户端目录。'))
            return None
        return GameRenderDialog(self,client_root=root,mode=mode).exec()
    def update_battle_mount_state(self):
        if not hasattr(self,'battle_follow'):
            return
        follow=self.battle_follow.isChecked()
        for spins in self.battle_spins.values():
            for spin in spins:
                spin.setEnabled(not follow)
        self.battle_note.setText('默认跟随车库：炮塔/火炮战斗位置取导出后的车库挂点。'
                                 if follow else
                                 '单独设定：下列数值写入战斗挂点，导出时为这台独立新车生成私有视觉资源。')
    def read_battle_mount(self):
        from .battle_mount_dialog import BattleMountDialog
        from .vehicles import ClientSources
        source=ClientSources(self.client_root.text().strip(),self.client_version.text())
        host=self.host_vehicle.currentText().strip()
        if not host:raise ValueError('先选择原版宿主车辆。')
        dialog=BattleMountDialog(self,self.scene,source,self.vehicle['nation'].text(),host)
        for key,spins in self.battle_spins.items():
            for spin,value in zip(spins,dialog.status_values.get(key,[])):
                spin.setValue(float(value))
        self.log.appendPlainText('战斗挂点当前值：'+dialog.status_label.text().replace('\n','；'))
    def save_battle_mount(self):
        if self.battle_follow.isChecked():
            self.scene.settings.pop('battle_mount',None)
            self.mark_dirty()
            self.log.appendPlainText('战斗坐标：跟随车库（默认），战斗与车库使用同一挂点。')
            return None
        payload={'separate':True}
        for key,spins in self.battle_spins.items():
            payload[key]=[spin.value() for spin in spins]
        self.snapshot();self.scene.settings['battle_mount']=payload;self.mark_dirty()
        self.log.appendPlainText('战斗坐标：单独设定 '+json.dumps({k:v for k,v in payload.items() if k!='separate'},ensure_ascii=False))
        return payload
    def edit_battle_mount(self):
        from .battle_mount_dialog import show_battle_mount
        self.snapshot()
        result=show_battle_mount(self)
        if result is None:
            return None
        self.mark_dirty()
        self.log.appendPlainText('战斗挂点：'+(json.dumps(result,ensure_ascii=False) if result else '未修改，沿用原版共享视觉资源。'))
        return result
    def apply_validated_gui_preset(self):
        from .gui_presets import apply_gui_preset
        self.snapshot()
        report=apply_gui_preset(self.scene)
        self.mark_dirty();self.refresh()
        self.log.appendPlainText('应用已验证GUI预设：'+json.dumps(report,ensure_ascii=False))
        return report
    def apply_chassis_settings(self):
        from .chassis_settings import configure_physical_chassis
        enabled,offset=self.chassis_settings.values()
        self.snapshot()
        report=configure_physical_chassis(self.scene,enabled,offset)
        self.mark_dirty();self.refresh()
        self.log.appendPlainText('物理底盘与上装高度：'+json.dumps(report,ensure_ascii=False))
        return report
    def repair_native_materials(self):
        from .native import reload_native_material_maps
        self.snapshot()
        report=reload_native_material_maps(self.scene,list(self.scene.nodes))
        if report['updated']:self.mark_dirty();self.refresh_view();self.selection()
        self.log.appendPlainText('原生预览纹理绑定修复：'+json.dumps(report,ensure_ascii=False))
        return report
    def edit_armor_design(self):
        if not self.scene.nodes:raise ValueError('先导入并装配坦克外观。')
        from .design_workflow import run_armor_stage
        result=run_armor_stage(self);self.update_workflow_step();return result
    def review_design(self):
        if self.workbench_category == 'ship_external':
            return self.review_ship()
        from .design_workflow import run_review_stage
        return run_review_stage(self)
    def update_workflow_step(self):
        if hasattr(self,'workflow_next'):
            done=self.scene.settings.get('workflow_stage')=='armor_done'
            self.workflow_next.setText('下一步：检查与导出 →' if done else '下一步：设计表现 →')
    def page(self,title):
        from PySide6.QtWidgets import QScrollArea
        w=QWidget();form=QFormLayout(w);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        area=QScrollArea();area.setWidgetResizable(True);area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        area.setWidget(w);self.tabs.addTab(area,title);return form
    def spin(self,lo=-100000,hi=100000,value=0):
        s=QDoubleSpinBox();s.setRange(lo,hi);s.setDecimals(5);s.setSingleStep(.01);s.setValue(value);return s
    def build_properties(self):
        f=self.page('变换');self.name=QLineEdit();f.addRow('名称',self.name)
        self.role=QComboBox();self.role.addItems(ROLES);f.addRow('类型',self.role)
        self.visible=QCheckBox('显示');self.visible.setChecked(True);f.addRow(self.visible)
        self.transforms={}
        for field,label in [('position','位置 m'),('rotation','旋转 °'),('scale','缩放')]:
            sp=[]
            for axis in 'XYZ':
                s=self.spin(value=1 if field=='scale' else 0);s.setDecimals(4);s.setMinimumWidth(80)
                f.addRow(f'{label} {axis}',s);sp.append(s)
            self.transforms[field]=sp
        b=QPushButton('应用对象属性');b.clicked.connect(lambda:self.guard(self.apply));f.addRow(b)
        f.addRow(QLabel('战斗坐标（车库改动后战斗原因而不变：战斗读部件视觉里的挂点）'))
        self.battle_follow=QCheckBox('战斗坐标与车库一致（默认）');self.battle_follow.setChecked(True)
        f.addRow(self.battle_follow)
        self.battle_spins={'turret_joint':[],'gun_joint':[]}
        for key,label in [('turret_joint','战斗炮塔'),('gun_joint','战斗火炮')]:
            row=QWidget();layout=QHBoxLayout(row);layout.setContentsMargins(0,0,0,0)
            for axis in 'XYZ':
                s=self.spin();s.setDecimals(6);s.setMinimumWidth(72);layout.addWidget(s);self.battle_spins[key].append(s)
            f.addRow(trs(label)+' X/Y/Z',row)
        row=QWidget();layout=QHBoxLayout(row);layout.setContentsMargins(0,0,0,0)
        read=QPushButton('读取当前战斗值');read.clicked.connect(lambda:self.guard(self.read_battle_mount));layout.addWidget(read)
        save=QPushButton('保存战斗坐标');save.clicked.connect(lambda:self.guard(self.save_battle_mount));layout.addWidget(save)
        f.addRow(row)
        self.battle_follow.stateChanged.connect(lambda _s:self.update_battle_mount_state())
        self.battle_note=QLabel('默认跟随车库：炮塔/火炮战斗位置取导出后的车库挂点。取消勾选可单独设定。')
        self.battle_note.setWordWrap(True);f.addRow(self.battle_note)
        self.update_battle_mount_state()
        self.world_label=QLabel('选择对象后显示世界坐标');self.world_label.setWordWrap(True);f.addRow(self.world_label)
        self.pivot_info=QLabel('转轴：Shift+A 添加，模型先选、空物体最后选。');self.pivot_info.setWordWrap(True);f.addRow(self.pivot_info)
        b=QPushButton('设置转轴（最后选中的空物体）');b.clicked.connect(lambda:self.guard(self.set_rotation_pivot));f.addRow(b)
        f.addRow(QLabel('局部坐标相对父级；轴心编辑使用菜单独立操作。'))
        f=self.page('武器');self.weapon={}
        for key,label,default in [('yaw_min','水平下限 °',-180),('yaw_max','水平上限 °',180),
                                  ('pitch_min','俯角 °（向下，正数）',10),('pitch_max','仰角 °（向上，正数）',20),
                                  ('rotation_speed','转速 °/s',30),('reload','装填 s',8),('recoil','后坐 m',.2),('volley_delay','齐射间隔 s',.1)]:
            s=self.spin(0,90,default) if key in ('pitch_min','pitch_max') else self.spin(value=default)
            f.addRow(label,s);self.weapon[key]=s
        self.pitch_write_label=QLabel();self.pitch_write_label.setObjectName('pitch_write_label');self.pitch_write_label.setWordWrap(True)
        f.addRow('XML 写入值',self.pitch_write_label)
        self.weapon['pitch_min'].valueChanged.connect(self.update_pitch_write_label)
        self.weapon['pitch_max'].valueChanged.connect(self.update_pitch_write_label)
        note=QLabel('俯角/仰角按正数填写；写盘时按 WoT 下正约定取反：minPitch = −仰角，maxPitch = −俯角。\n原文写进车辆 XML 的 guns 块，guns.xml 的共享值会被车辆值覆盖。')
        note.setWordWrap(True);f.addRow(note)
        self.update_pitch_write_label()
        self.control=QComboBox();self.control.addItems(['main','independent','follow','fixed','ai']);f.addRow('控制方式',self.control)
        self.firegroup=QLineEdit('main');f.addRow('射击组',self.firegroup)
        self.yaw_preview=self.spin(-180,180);self.pitch_preview=self.spin(-90,90)
        f.addRow('预览偏航 °',self.yaw_preview);f.addRow('预览俯仰 °',self.pitch_preview)
        self.recoil_preview=self.spin(0,1,0);f.addRow('后坐预览 0–1',self.recoil_preview)
        self.yaw_preview.valueChanged.connect(self.update_weapon_preview);self.pitch_preview.valueChanged.connect(self.update_weapon_preview);self.recoil_preview.valueChanged.connect(self.update_weapon_preview)
        b=QPushButton('复位全部武器预览');b.clicked.connect(self.reset_weapon_preview);f.addRow(b)
        b=QPushButton('检查全车武器装配');b.clicked.connect(lambda:self.guard(self.check_weapon_rig));f.addRow(b)
        b=QPushButton('导出武器装配配置 JSON');b.clicked.connect(lambda:self.guard(self.export_weapon_rig));f.addRow(b)
        b=QPushButton('保存武器配置');b.clicked.connect(lambda:self.guard(self.save_weapon));f.addRow(b)
        b=QPushButton('检查成品俯仰（反读 wotmod）');b.setObjectName('check_mod_pitch_button');b.clicked.connect(lambda:self.guard(self.check_mod_pitch));f.addRow(b)
        note=QLabel('动作预览用于绑定检查；独立副炮运行脚本仍需对应导出适配。');note.setWordWrap(True);f.addRow(note)
        f=self.page('履带')
        from .chassis_settings import ChassisSettingsWidget
        self.chassis_settings=ChassisSettingsWidget(self)
        self.chassis_settings.apply_requested.connect(lambda:self.guard(self.apply_chassis_settings))
        f.addRow(self.chassis_settings)
        self.gui_preset_status=QLabel();self.gui_preset_status.setWordWrap(True);self.gui_preset_status.setObjectName('gui_preset_status');f.addRow(self.gui_preset_status)
        preset_button=QPushButton('应用已验证预设（保留手动设置）');preset_button.setObjectName('apply_validated_gui_preset');preset_button.clicked.connect(lambda:self.guard(self.apply_validated_gui_preset));f.addRow(preset_button)
        self.track_mode=QComboBox();self.track_mode.addItems(['static','uv_scroll','physical']);f.addRow('履带方式',self.track_mode)
        self.track_speed=self.spin(value=1);f.addRow('UV滚动速度',self.track_speed)
        self.wheel_radius=self.spin(.001,100,.4);f.addRow('轮半径 m',self.wheel_radius)
        self.track_reverse=QCheckBox('反向');f.addRow(self.track_reverse)
        b=QPushButton('保存履带配置');b.clicked.connect(lambda:self.guard(self.save_track));f.addRow(b)
        b=QPushButton('转换履带贴图（99A通道）');b.clicked.connect(lambda:self.guard(self.convert_track));f.addRow(b)
        b=QPushButton('应用履带材质名');b.clicked.connect(lambda:self.guard(self.apply_track_names));f.addRow(b)
        note=QLabel('通道按99A/UML已核实结论：ANM R=遮罩、G=255-源法线G、B=0、A=源法线R；此Y翻转属于WT源约定。AO写G，GMM R光泽/G金属。输出DXT5完整mipmap。');note.setWordWrap(True);f.addRow(note)
        f=self.page('材质');self.texture=QLineEdit();f.addRow('AM / 漫反射',self.texture)
        b=QPushButton('选择 AM 贴图');b.clicked.connect(self.choose_texture);f.addRow(b)
        self.material_maps={}
        for slot,label in [('normal','法线 ANM / RGB'),('gmm','GMM（R光泽/G金属/B涂装）'),('ao','AO'),('detail','细节图（可选）')]:
            row=QWidget();layout=QHBoxLayout(row);layout.setContentsMargins(0,0,0,0);entry=QLineEdit();button=QPushButton('选择');layout.addWidget(entry);layout.addWidget(button)
            button.clicked.connect(lambda checked=False,e=entry:self.choose_map(e));self.material_maps[slot]=entry;f.addRow(label,row)
        self.normal_encoding=QComboBox();self.normal_encoding.addItems(['rgb','ga','anm']);f.addRow('输入法线：RGB / 旧GA / 99A ANM',self.normal_encoding)
        self.normal_flip=QCheckBox('反转法线 Y 通道');f.addRow(self.normal_flip)
        self.ao_channel=QComboBox();self.ao_channel.addItems(['R','G']);f.addRow('AO 来源通道',self.ao_channel)
        self.roughness=self.spin(0,1,.55);self.metallic=self.spin(0,1,0);f.addRow('粗糙度（无GMM时）',self.roughness);f.addRow('金属度（无GMM时）',self.metallic)
        self.alpha_test=QCheckBox('启用透明裁切');f.addRow(self.alpha_test)
        self.alpha=self.spin(0,1,.1);f.addRow('裁切阈值',self.alpha)
        b=QPushButton('应用所选对象材质');b.clicked.connect(lambda:self.guard(self.save_material));f.addRow(b)
        b=QPushButton('检查贴图各通道');b.clicked.connect(lambda:self.guard(self.inspect_material));f.addRow(b)
        b=QPushButton('转换GA/AO并导出DDS');b.clicked.connect(lambda:self.guard(self.convert_material));f.addRow(b)
        self.diagnostic=QComboBox();self.diagnostic.addItems(['完整材质','法线方向','粗糙度','AO']);self.diagnostic.currentIndexChanged.connect(self.material_diagnostic);f.addRow('诊断显示',self.diagnostic)
        note=QLabel('ANM：A=X、G=Y，Y反转仅按源约定勾选。GMM：R=光泽、G=金属度；无图时光泽=1−粗糙度。导出DXT1/5及完整mipmap；预览BRDF为近似。');note.setWordWrap(True);f.addRow(note)
        f=self.page('碰撞');self.armor=self.spin(0,10000,100);f.addRow('装甲厚度 mm',self.armor)
        self.zone=QLineEdit('armor_1');f.addRow('装甲区域',self.zone)
        b=QPushButton('导入装甲 OBJ');b.clicked.connect(lambda:self.guard(lambda:self.import_file(collision=True)));f.addRow(b)
        b=QPushButton('保存装甲标注');b.clicked.connect(lambda:self.guard(self.save_armor));f.addRow(b)
        b=QPushButton('OBJ→Havok 状态');b.clicked.connect(self.havok_status);f.addRow(b)
        b=QPushButton('绑定完整三分支物理输入');b.setObjectName('bind_collision_geometry_recipe');b.clicked.connect(lambda:self.guard(self.bind_collision_geometry_recipe));f.addRow(b)
        b=QPushButton('导出碰撞修补（合入现有车包）');b.setObjectName('export_complete_collision_package');b.clicked.connect(lambda:self.guard(self.export_collision_havok));f.addRow(b)
        b=QPushButton('检查Havok（只读）');b.clicked.connect(lambda:self.guard(self.inspect_havok));f.addRow(b)
        note=QLabel('完整碰撞制作：绑定四组件物理输入 → 同时重建 collision/physics/trigger → 根图清理与读回 → 合入现有车包。几何变化后重建输入；厚度和模块语义逐面保留。只读按钮单独检查容器结构。');note.setWordWrap(True);f.addRow(note)
    def build_vehicle(self):
        f=self.page('车辆');self.vehicle={}
        self.client_root=QLineEdit('')
        f.addRow('WoT 客户端目录',self.client_root)
        b=QPushButton('选择客户端目录');b.clicked.connect(self.choose_client);f.addRow(b)
        self.client_version=QLineEdit('2.3.1.2');f.addRow('客户端版本',self.client_version)
        saved_root,saved_version=load_client_settings()
        if saved_root:self.client_root.setText(saved_root)
        if saved_version:self.client_version.setText(saved_version)
        elif saved_root:
            detected=detect_client_version(saved_root)
            if detected:self.client_version.setText(detected)
        self.client_root.editingFinished.connect(lambda:self.guard(self.apply_client_root))
        self.client_version.editingFinished.connect(self.refresh_client_inventory)
        self.client_version.editingFinished.connect(lambda:self.guard(self.remember_client_settings))
        self.client_version.editingFinished.connect(lambda:self.guard(self.ensure_prerequisites))
        self.compatibility_inventory_label=QLabel('模组目录：等待扫描');self.compatibility_inventory_label.setWordWrap(True);self.compatibility_inventory_label.setObjectName('compatibility_inventory_status');f.addRow('兼容扫描',self.compatibility_inventory_label)
        from .vehicle_setup import make_vehicle_fields,FIELD_LABELS
        self.vehicle=make_vehicle_fields()
        for key,label in FIELD_LABELS.items():f.addRow(label,self.vehicle[key])
        b=QPushButton('保存车辆参数');b.clicked.connect(lambda:self.guard(self.save_vehicle));f.addRow(b)
        self.host_vehicle=QComboBox();self.host_vehicle.setEditable(True);f.addRow('基础物理模板（只读）',self.host_vehicle)
        b=QPushButton('管理已有模组：拆分组合 / 卸载车包');b.setObjectName('manage_installed_mods_button');b.clicked.connect(lambda:self.guard(self.manage_installed_mods));f.addRow(b)
        b=QPushButton('检查并自动安装前置模组');b.setObjectName('install_prerequisites_button');b.clicked.connect(lambda:self.guard(self.install_prerequisites));f.addRow(b)
        b=QPushButton('检查已装模组：ID / 包路径冲突');b.setObjectName('installed_id_inventory_button');b.clicked.connect(lambda:self.guard(self.show_id_inventory));f.addRow(b)
        b=QPushButton('加载此国家车辆目录');b.clicked.connect(lambda:self.guard(self.load_catalog));f.addRow(b)
        self.export_normal_rule=QComboBox();self.export_normal_rule.setObjectName('export_normal_rule')
        self.export_normal_rule.addItem('WoT光照转换：反转N，保留T/B（已实测）',-1)
        self.export_normal_rule.addItem('兼容旧工程：保持源N',1)
        self.export_normal_rule.currentIndexChanged.connect(self.save_export_normal_rule)
        f.addRow('导出法线规则',self.export_normal_rule)
        self.gun_export_normal_rule=QComboBox();self.gun_export_normal_rule.setObjectName('gun_export_normal_rule')
        for label,sign in [('默认：反转炮管顶点法线',0),('保留炮管顶点法线',1)]:
            self.gun_export_normal_rule.addItem(label,sign)
        self.gun_export_normal_rule.setToolTip('仅用于重建的火炮模型；调整顶点 N，保留贴图、切线、索引与碰撞。')
        self.gun_export_normal_rule.currentIndexChanged.connect(self.save_gun_export_normal_rule)
        f.addRow('炮管光影修正',self.gun_export_normal_rule)
        note=QLabel('新工程默认采用已验收的 OBJ 法线转换；仅改变导出顶点 N，位置、UV、T/B、索引和贴图不变。部件库导入的原生网格保留游戏法线，避免重复反转。已有工程按保存设置加载，未记录规则的旧工程使用验收默认。');note.setWordWrap(True);f.addRow(note)
        b=QPushButton('检查四组件');b.clicked.connect(lambda:self.guard(self.check_component_plan));f.addRow(b)
        b=QPushButton('加载诊断：骨架 / 材质 / 几何');b.setObjectName('load_diagnostics_button');b.clicked.connect(lambda:self.guard(self.show_load_diagnostics));f.addRow(b)
        b=QPushButton('导出单个 .wotmod（TAP 兼容）');b.clicked.connect(lambda:self.guard(self.export_tap));f.addRow(b)
        note=QLabel('导出位置仅生成一个 .wotmod，不附带工坊程序、脚本散件、安装器或构建目录。构建与诊断保存在内部缓存。若客户端或本地库检测到 TAP，则执行兼容检查与必要整合；两处均无 TAP 时按普通包导出。TAP 既有运行模块按来源与哈希原样保留，不生成新增脚本。特殊武器或多炮塔的额外脚本机制仍需运行适配。新车使用独立名称和注册 ID；secret 隐藏登记使用现有 nosecrettanks 与 offline_limiter_remover 前置。');note.setWordWrap(True);f.addRow(note)
        for entry in self.vehicle.values():
            signal=entry.currentIndexChanged if isinstance(entry,QComboBox) else entry.valueChanged if isinstance(entry,QSpinBox) else entry.textEdited
            signal.connect(lambda *args:self.mark_dirty() if not self.loading else None)
    def save_export_normal_rule(self,*args):
        if self.loading:return
        value=self.export_normal_rule.currentData()
        if self.scene.settings.get('export_normal_sign',1)==value:return
        self.snapshot();self.scene.settings['export_normal_sign']=value
        self.scene.settings['normal_conversion_rule']='wot_N_only_v1' if value==-1 else 'source_N_legacy'
        self.log.appendPlainText('导出法线规则：'+self.export_normal_rule.currentText()+'；只作用于导出资源，源网格保持不变。')
    def save_gun_export_normal_rule(self,*args):
        if self.loading:return
        value=self.gun_export_normal_rule.currentData()
        if value==self.scene.settings.get('gun_export_normal_sign',0):return
        self.snapshot()
        if value:self.scene.settings['gun_export_normal_sign']=value
        else:self.scene.settings.pop('gun_export_normal_sign',None)

    def sync_export_normal_rule(self,default=-1):
        value=self.scene.settings.get('export_normal_sign',default)
        self.export_normal_rule.blockSignals(True);self.export_normal_rule.setCurrentIndex(self.export_normal_rule.findData(value));self.export_normal_rule.blockSignals(False)
        combo=self.gun_export_normal_rule
        combo.blockSignals(True)
        combo.setCurrentIndex(max(0,combo.findData(self.scene.settings.get('gun_export_normal_sign',0))))
        combo.blockSignals(False)
    def selected_ids(self):return [i.data(0,Qt.ItemDataRole.UserRole) for i in self.tree.selectedItems()]
    def current(self):
        ids=self.selected_ids()
        if not ids:raise ValueError('先选择一个对象。')
        return self.scene.nodes[self.active_id()]
    def snapshot(self):
        # Mesh arrays are immutable during assembly; preserve references instead of copying 25MB geometry per edit.
        self.history.append((copy.deepcopy(self.scene.nodes),copy.deepcopy(self.scene.materials),copy.deepcopy(getattr(self.scene,'settings',{}))))
        self.history=self.history[-60:];self.future.clear();self.mark_dirty()
    def undo(self):
        self.mirror_sidebar.cancel()
        if self.transform_session is not None:
            self.viewport.finish_transform(False)
            self.refresh()
            return
        if not self.history:return
        self.future.append((copy.deepcopy(self.scene.nodes),copy.deepcopy(self.scene.materials),copy.deepcopy(getattr(self.scene,'settings',{}))))
        self.scene.nodes,self.scene.materials,self.scene.settings=self.history.pop();self.mark_dirty();self.refresh()
    def redo(self):
        self.mirror_sidebar.cancel()
        if self.transform_session is not None:
            self.viewport.finish_transform(False)
            self.refresh()
            return
        if not self.future:return
        self.history.append((copy.deepcopy(self.scene.nodes),copy.deepcopy(self.scene.materials),copy.deepcopy(getattr(self.scene,'settings',{}))))
        self.scene.nodes,self.scene.materials,self.scene.settings=self.future.pop();self.mark_dirty();self.refresh()
    def refresh(self):
        ids=set(self.selected_ids());self.loading=True;self.tree.clear();items={}
        for uid,n in self.scene.nodes.items():
            label=n.name.split(' [')[0]
            i=QTreeWidgetItem([label,n.role]);i.setData(0,Qt.ItemDataRole.UserRole,uid);i.setToolTip(0,n.name);items[uid]=i
        for uid,n in self.scene.nodes.items():
            if n.parent in items:items[n.parent].addChild(items[uid])
            else:self.tree.addTopLevelItem(items[uid])
            if uid in ids:items[uid].setSelected(True)
        self.tree.expandToDepth(1);self.loading=False;self.refresh_view();self.selection();self.update_workflow_step()
        self.sync_export_normal_rule()
        if hasattr(self,'chassis_settings'):self.chassis_settings.load_scene(self.scene)
        if hasattr(self,'gui_preset_status'):
            from .gui_presets import preset_status
            self.gui_preset_status.setText(preset_status(self.scene))
    def refresh_view(self,*args):
        items=[];sel=set(self.selected_ids())
        from .weapons import preview_matrices
        matrices=preview_matrices(self.scene,self.weapon_poses)
        def world(uid):return matrices[uid]
        for uid,n in self.scene.nodes.items():
            visible=n.visible;p=n.parent
            while p:
                visible=visible and self.scene.nodes[p].visible;p=self.scene.nodes[p].parent
            item={'id':uid,'matrix':world(uid),'visible':visible,'empty':not n.mesh_id,'pivot_axes':n.settings.get('rotation_pivot',{}).get('axes',list('XYZ'))}
            if n.mesh_id:
                mesh=self.scene.meshes[n.mesh_id];mat=self.scene.materials.get(mesh.material)
                color=getattr(mat,'diffuse',(.65,.67,.59)) if mat else (.65,.67,.59)
                texture=n.settings.get('preview_texture') or (getattr(mat,'diffuse_map',None) if mat else None)
                if n.role in ('collision','physics','trigger'):color=(.25,.8,.55);texture=None
                item.update(positions=mesh.positions,normals=mesh.normals,uvs=mesh.uvs,indices=mesh.indices,color=color,texture=str(texture) if texture else None,alpha_cutoff=n.settings.get('alpha_cutoff',.1),material_maps=n.settings.get('material_maps',{}),material_settings=n.settings.get('material_settings',{}),source_model=n.settings.get('source_model',''),collision=n.role in ('collision','physics','trigger'))
            items.append(item)
        self.viewport.gizmo_enabled=not any(abs(float(value))>1e-8 for pose in self.weapon_poses.values() for value in pose.values())
        self.viewport.selected=sel;self.viewport.active=self.active_id() if sel else None;self.viewport.set_items(items)
    def selection(self):
        if self.loading:return
        ids=self.selected_ids()
        keep=[uid for uid in self.sel_order if uid in ids]
        self.sel_order=keep+[uid for uid in ids if uid not in keep]
        self.loading=True
        if ids:
            n=self.scene.nodes[self.active_id()];self.name.setText(n.name);self.role.setCurrentText(n.role);self.visible.setChecked(n.visible)
            for key,spins in self.transforms.items():
                for s,v in zip(spins,getattr(n,key)):s.setValue(float(v))
            self.world_label.setText('世界位置：'+', '.join(f'{v:.5f}' for v in self.scene.world_matrix(n.uuid)[:3,3]))
            pivot=n.settings.get('rotation_pivot')
            self.pivot_info.setText('转轴：'+('/'.join(pivot['axes'])+'；用途：'+{'gun':'火炮俯仰 X','turret':'炮塔偏航 Y','custom':'自定义（仅编辑）','unbound':'尚未绑定'}.get(pivot.get('purpose','unbound'),'尚未绑定') if pivot else '普通对象；模型先选、空物体最后选。'))
            defaults={'yaw_min':-180,'yaw_max':180,'pitch_min':-10,'pitch_max':20,'rotation_speed':30,'reload':8,'recoil':.2,'volley_delay':.1}
            weapon=n.settings.get('weapon',{})
            for key,s in self.weapon.items():
                if key in ('pitch_min','pitch_max'):continue
                s.setValue(weapon.get(key,defaults[key]))
            self.set_pitch_values(weapon.get('pitch_min',defaults['pitch_min']),weapon.get('pitch_max',defaults['pitch_max']))
            self.update_pitch_write_label()
            self.control.setCurrentText(weapon.get('control','main'));self.firegroup.setText(weapon.get('fire_group','main'))
            from .weapons import ancestor
            turret=ancestor(self.scene,n.uuid,'turret');gun=ancestor(self.scene,n.uuid,'gun')
            self.yaw_preview.setValue(self.weapon_poses.get(turret,{}).get('yaw',0));self.pitch_preview.setValue(self.weapon_poses.get(gun,{}).get('pitch',0));self.recoil_preview.setValue(self.weapon_poses.get(gun,{}).get('recoil',0))
            track=n.settings.get('track',{});self.track_mode.setCurrentText(track.get('mode','static'));self.track_speed.setValue(track.get('uv_speed',1));self.wheel_radius.setValue(track.get('radius',.4));self.track_reverse.setChecked(track.get('reverse',False))
            armor=n.settings.get('armor',{});self.zone.setText(armor.get('zone','armor_1'));self.armor.setValue(armor.get('thickness',100))
            self.alpha.setValue(n.settings.get('alpha_cutoff',.1))
            material=self.scene.materials.get(self.scene.meshes[n.mesh_id].material) if n.mesh_id else None
            self.texture.setText(n.settings.get('preview_texture') or getattr(material,'diffuse_map',''))
            maps=n.settings.get('material_maps',{});cfg=n.settings.get('material_settings',{})
            for slot,entry in self.material_maps.items():entry.setText(maps.get(slot,''))
            self.normal_encoding.setCurrentText(cfg.get('normal_encoding','rgb'));self.normal_flip.setChecked(cfg.get('flip_normal_y',False))
            self.ao_channel.setCurrentText(cfg.get('ao_channel','R'));self.alpha_test.setChecked(cfg.get('alpha_test',False))
            self.roughness.setValue(cfg.get('roughness',.55));self.metallic.setValue(cfg.get('metallic',0))
        from PySide6.QtGui import QBrush,QColor
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        active=self.active_id() if ids else None;iterator=QTreeWidgetItemIterator(self.tree)
        while iterator.value():
            item=iterator.value();uid=item.data(0,Qt.ItemDataRole.UserRole)
            item.setForeground(0,QBrush(QColor('#ffe19a' if uid==active else '#d17b32')) if uid in ids else QBrush())
            iterator+=1
        self.loading=False;self.refresh_view()
    def activate_tree_item(self,item,column=0):
        uid=item.data(0,Qt.ItemDataRole.UserRole)
        if item.isSelected():
            self.sel_order=[u for u in self.sel_order if u!=uid]+[uid];self.selection()
    def active_id(self):
        ids=self.selected_ids()
        if not ids:raise ValueError('先选择对象。')
        for uid in reversed(self.sel_order):
            if uid in ids:return uid
        return ids[-1]
    def parent_menu_at(self,global_pos):
        ids=self.selected_ids()
        if not ids:return
        menu=QMenu(self);menu.addAction('镜像…').triggered.connect(lambda:self.guard(self.mirror_sidebar.open_for_selection));menu.addAction('设置转轴（活动空物体）').triggered.connect(lambda:self.guard(self.set_rotation_pivot));parent_menu=menu.addMenu('父级')
        for uid in ids:
            node=self.scene.nodes[uid]
            act=parent_menu.addAction(f'{node.name.split(" [")[0]}  [{node.role}]');act.setData(uid)
        parent_menu.triggered.connect(lambda action:self.guard(lambda:self.parent_to(action.data())))
        menu.addSeparator();menu.addAction('解除父级（保持世界位置）').triggered.connect(lambda:self.guard(self.unparent))
        if len(ids)>1:menu.addAction('以最后选择的为父级（Ctrl+P）').triggered.connect(lambda:self.guard(self.parent_to_active))
        menu.exec(global_pos)
    def tree_menu(self,pos):
        item=self.tree.itemAt(pos)
        if item is not None and not item.isSelected():
            self.tree.clearSelection();item.setSelected(True)
        self.parent_menu_at(self.tree.viewport().mapToGlobal(pos))
    def commit_mirror(self, candidate):
        self.snapshot()
        self.scene.nodes = candidate.nodes
        self.scene.settings = candidate.settings
        self.refresh()
        self.log.appendPlainText('镜像已应用；支持撤销。')

    def parent_to(self,parent_uid):
        ids=[uid for uid in self.selected_ids() if uid!=parent_uid]
        if not ids:raise ValueError('至少还要选一个子对象。')
        parent=self.scene.nodes[parent_uid]
        if any(self.is_ancestor(uid,parent_uid) for uid in ids):raise ValueError('不能把对象挂到自己的子级下面。')
        self.snapshot()
        for uid in ids:self.scene.reparent(uid,parent_uid,True)
        self.refresh();self.log.appendPlainText(f'{len(ids)} 个对象 → 父级 {parent.name.split(" [")[0]}（保持世界位置）')
    def is_ancestor(self,ancestor_uid,uid):
        parent=self.scene.nodes[uid].parent
        while parent:
            if parent==ancestor_uid:return True
            parent=self.scene.nodes[parent].parent
        return False
    def parent_to_active(self):
        self.parent_to(self.active_id())
    def pick(self,uid,extend=False):
        from PySide6.QtCore import QItemSelectionModel
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        self.tree.blockSignals(True)
        if not extend:self.tree.clearSelection();self.sel_order=[]
        it=QTreeWidgetItemIterator(self.tree)
        while it.value():
            item=it.value()
            if item.data(0,Qt.ItemDataRole.UserRole)==uid:
                item.setSelected(not item.isSelected() if extend else True)
                if item.isSelected():
                    self.sel_order=[u for u in self.sel_order if u!=uid]+[uid]
                    self.tree.setCurrentItem(item,0,QItemSelectionModel.SelectionFlag.NoUpdate)
                self.tree.scrollToItem(item);break
            it+=1
        self.tree.blockSignals(False);self.selection()
    def eventFilter(self,obj,event):
        from PySide6.QtCore import QEvent
        if event.type()==QEvent.Type.MouseButtonPress and obj is self.tree.viewport() and event.button()==Qt.MouseButton.LeftButton and event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            item=self.tree.itemAt(event.position().toPoint())
            if item:self.pick(item.data(0,Qt.ItemDataRole.UserRole),extend=True)
            return True
        if event.type()==QEvent.Type.KeyPress and obj in (self.tree,self.tree.viewport()):
            if event.key()==Qt.Key.Key_A and event.modifiers()==Qt.KeyboardModifier.ShiftModifier:
                self.show_add_menu();return True
            if event.key() in (Qt.Key.Key_G,Qt.Key.Key_R) and event.modifiers()==Qt.KeyboardModifier.NoModifier:
                self.viewport.keyPressEvent(event);return True
        return super().eventFilter(obj,event)
    def begin_keyboard_transform(self,mode):
        if self.transform_session is not None:return
        if self.weapon_poses and any(any(v for v in pose.values()) for pose in self.weapon_poses.values()):
            self.statusBar().showMessage('先复位武器预览，再变换对象。');return
        ids=self.selected_ids()
        if not ids:
            self.statusBar().showMessage('先选中对象，再按 G 或 R。');return
        roots=[]
        for uid in ids:
            parent=self.scene.nodes[uid].parent
            while parent and parent not in ids:parent=self.scene.nodes[parent].parent
            if not parent:roots.append(uid)
        worlds={uid:self.scene.world_matrix(uid).copy() for uid in roots}
        pivot=np.mean([self.scene.world_matrix(uid)[:3,3] for uid in ids],axis=0)
        self.transform_session={'worlds':worlds,'pivot':pivot,'nodes':copy.deepcopy(self.scene.nodes),'materials':copy.deepcopy(self.scene.materials),'settings':copy.deepcopy(self.scene.settings),'dirty':self.dirty,'message':self.statusBar().currentMessage(),'changed':False}
        self.viewport.begin_transform(mode,pivot)
    def update_keyboard_transform(self,payload):
        if payload.get('mode')=='S':return
        from .core import decompose
        state=self.transform_session
        if state is None:return
        delta=np.eye(4)
        if payload['mode']=='G':delta[:3,3]=payload['translation']
        else:
            axis=np.asarray(payload['vector']);x,y,z=axis;cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
            angle=np.radians(payload['degrees']);rotation=np.eye(3)+np.sin(angle)*cross+(1-np.cos(angle))*(cross@cross)
            delta[:3,:3]=rotation;delta[:3,3]=state['pivot']-rotation@state['pivot']
        try:
            changes={}
            for uid,world in state['worlds'].items():
                node=self.scene.nodes[uid];target=delta@world
                if node.parent:target=np.linalg.inv(self.scene.world_matrix(node.parent))@target
                changes[uid]=decompose(target)
        except ValueError as error:
            self.statusBar().showMessage(str(error)+'；Esc 取消。');return
        for uid,values in changes.items():
            node=self.scene.nodes[uid];node.position,node.rotation,node.scale=values
        state['changed']=not np.allclose(delta,np.eye(4),atol=1e-10)
        if state['changed']:self.mark_dirty()
        self.selection()
        axis=payload['axis'];label='视图平面' if axis is None else ('本地 ' if payload.get('space')=='local' else '世界 ')+'XYZ'[axis]
        value=payload['text'] or (f"{payload['degrees']:.2f}°" if payload['mode']=='R' else f"{np.linalg.norm(payload['translation']):.4f} m")
        self.statusBar().showMessage(f"{payload['mode']} {label}  {value} ｜ X/Y/Z 锁轴，旋转时再按同轴切换世界/本地，数值输入，左键/Enter 确认，右键/Esc 取消")
    def finish_keyboard_transform(self,confirm):
        state=self.transform_session
        if state is None:return
        self.transform_session=None
        if confirm and state['changed']:
            self.history.append((state['nodes'],state['materials'],state['settings']));self.history=self.history[-60:];self.future.clear();self.mark_dirty()
        else:
            self.scene.nodes=state['nodes'];self.dirty=state['dirty'];self.update_title()
        self.selection();self.statusBar().showMessage(state['message'])
    def toggle_gizmo_space(self):
        self.viewport.gizmo_local=not self.viewport.gizmo_local;self.viewport.update();self.log.appendPlainText('移动轴：'+('局部坐标' if self.viewport.gizmo_local else '世界坐标'))
    def toggle_pivot_drag(self):
        self.pivot_drag=not self.pivot_drag;self.log.appendPlainText('移动轴模式：'+('仅Empty轴心，保持子对象世界位置' if self.pivot_drag else '移动整个部件'))
    def translate_from_view(self,uid,world_position):
        node=self.scene.nodes[uid]
        try:
            if self.pivot_drag:self.scene.move_pivot(uid,world_position)
            else:
                world=np.array([*world_position,1.])
                local=np.linalg.inv(self.scene.world_matrix(node.parent))@world if node.parent else world
                node.position=local[:3].tolist()
            for spin,value in zip(self.transforms['position'],node.position):spin.setValue(float(value))
            self.refresh_view()
        except Exception:
            self.viewport.drag_axis=None;raise
    def apply(self):
        n=self.current();values={key:[s.value() for s in spins] for key,spins in self.transforms.items()}
        if any(abs(v)<1e-8 for v in values['scale']):raise ValueError('缩放值应非零。')
        self.snapshot();n.name=self.name.text().strip() or n.name;n.role=self.role.currentText();n.visible=self.visible.isChecked()
        for key,vector in values.items():setattr(n,key,vector)
        self.refresh()
    def pitch_values(self):
        """Depression/elevation spins -> editor (pitch_min, pitch_max)."""
        return -self.weapon['pitch_min'].value(), self.weapon['pitch_max'].value()
    def set_pitch_values(self, pitch_min, pitch_max):
        self.weapon['pitch_min'].setValue(max(0.0, -float(pitch_min)))
        self.weapon['pitch_max'].setValue(max(0.0, float(pitch_max)))
    def update_pitch_write_label(self,*_):
        from .pitch_limits import to_wot
        pitch_min,pitch_max=self.pitch_values()
        wot_min,wot_max=to_wot((pitch_min,pitch_max))
        self.pitch_write_label.setText(
            f"minPitch = {wot_min:g}（仰角 {pitch_max:g}°）   maxPitch = {wot_max:g}（俯角 {-pitch_min:g}°）")
    def update_weapon_preview(self,*args):
        if self.loading:return
        from .weapons import ancestor
        ids=self.selected_ids()
        if not ids:return
        turret=ancestor(self.scene,self.active_id(),'turret');gun=ancestor(self.scene,self.active_id(),'gun')
        if turret:self.weapon_poses.setdefault(turret,{})['yaw']=self.yaw_preview.value()
        if gun:self.weapon_poses.setdefault(gun,{}).update(pitch=self.pitch_preview.value(),recoil=self.recoil_preview.value())
        self.refresh_view()
    def reset_weapon_preview(self):
        self.weapon_poses.clear();self.loading=True
        self.yaw_preview.setValue(0);self.pitch_preview.setValue(0);self.recoil_preview.setValue(0)
        self.loading=False;self.refresh_view()
    def check_weapon_rig(self):
        from .weapons import inspect_rig
        report=inspect_rig(self.scene)
        self.log.appendPlainText(json.dumps(report,ensure_ascii=False,indent=2))
        if report['errors']:raise ValueError('\n'.join(report['errors']))
        QMessageBox.information(self,'装配检查通过',f"{len(report['turrets'])} 个偏航组件，{len(report['guns'])} 个炮耳组件。\n父子级、炮口及参数检查通过；运行适配尚未完成。")
    def export_weapon_rig(self):
        from .weapons import export_rig
        path,_=QFileDialog.getSaveFileName(self,'导出武器装配配置','','武器配置 (*.json)')
        if path:
            report=export_rig(self.scene,path);self.log.appendPlainText(f"已导出 {len(report['turrets'])} 组武器装配配置；runtime_adapter=pending。")
    def save_weapon(self):
        n=self.current();data={k:s.value() for k,s in self.weapon.items()}
        data['pitch_min'],data['pitch_max']=self.pitch_values()
        if data['yaw_min']>data['yaw_max']:raise ValueError('水平下限大于上限。')
        from .weapons import weapon_settings
        data.update(control=self.control.currentText(),fire_group=self.firegroup.text())
        candidate=copy.deepcopy(n);candidate.settings['weapon']=data;weapon_settings(candidate)
        self.snapshot();n.settings['weapon']=data
        if n.role=='gun' and data.get('control','main')=='main':
            # Keep both layers identical so a wizard value cannot shadow this edit.
            self.scene.settings['gun_pitch_limits']={'min_pitch':data['pitch_min'],'max_pitch':data['pitch_max']}
        if n.role=='turret' and data['control']=='main':
            limits=self.scene.settings.setdefault('turret_limits',{})
            low,high=data['yaw_min'],data['yaw_max']
            limits.update(yaw_min=low,yaw_max=high,full_rotation=(low,high)==(-180,180))
        self.refresh_view();self.log.appendPlainText(
            '已保存武器配置：'+n.name+f"（俯角 {-data['pitch_min']}° / 仰角 {data['pitch_max']}°）")
    def resolve_region_conflicts(self, conflicts):
        """One native armor block = one thickness. Ask once, then retry export."""
        from PySide6.QtWidgets import QComboBox, QDialogButtonBox
        dialog=QDialog(self);dialog.setObjectName('armor_region_conflict_dialog')
        dialog.setWindowTitle('原生装甲区域冲突')
        outer=QVBoxLayout(dialog)
        hint=QLabel('原生一块装甲（armor/键）在 Havok 里只有一个受击体，只能有一个厚度与类别。\n'
                    '下面每个冲突区域各选一个统一值，之后整块按该值导出。')
        hint.setWordWrap(True);outer.addWidget(hint)
        form=QFormLayout();boxes={}
        for conflict in conflicts:
            for row in conflict.as_dicts():
                key=row['role']+'/'+row['armor_key']
                if key in boxes:continue
                box=QComboBox(dialog);box.setObjectName('armor_region_choice_'+row['armor_key'])
                values=[r for r in conflict.as_dicts() if r['armor_key']==row['armor_key']]
                for value in values:
                    box.addItem(f"{value['thickness']:g} mm（{value['category']}，{value['faces']} 面）",
                                float(value['thickness']))
                box.addItem(f"最大值 {max(v['thickness'] for v in values):g} mm",
                            max(v['thickness'] for v in values))
                box.addItem(f"最小值 {min(v['thickness'] for v in values):g} mm",
                            min(v['thickness'] for v in values))
                boxes[key]=box
                form.addRow(key+' 统一厚度',box)
        outer.addLayout(form)
        buttons=QDialogButtonBox(dialog)
        buttons.addButton('统一并重新导出',QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton('取消',QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
        outer.addWidget(buttons)
        try:
            if dialog.exec()!=QDialog.DialogCode.Accepted:return False
            chosen={key:box.currentData() for key,box in boxes.items()}
        finally:
            dialog.deleteLater()
        self.snapshot()
        uniform=dict(self.scene.settings.get('armor_native_region_uniform') or {})
        uniform.update(chosen);self.scene.settings['armor_native_region_uniform']=uniform
        self.mark_dirty()
        for key,value in chosen.items():
            self.log.appendPlainText(f'原生装甲 {key} 统一为 {value:g} mm，重新导出。')
        return True
    def check_mod_pitch(self):
        from .pitch_limits import describe_mod_pitch
        path,_=QFileDialog.getOpenFileName(self,'选择要检查的 wotmod','','模组 (*.wotmod)')
        if not path:return
        report=describe_mod_pitch(path)
        for error in report['errors']:self.log.appendPlainText('读取失败：'+error['file']+' → '+error['error'])
        for vehicle in report['vehicles']:
            for gun in vehicle['guns']:
                limits=gun['limits']
                if limits is None:
                    self.log.appendPlainText(f"{vehicle['file']} | {gun['gun']}：缺少成对的 minPitch/maxPitch")
                else:
                    self.log.appendPlainText(
                        f"{vehicle['file']} | {gun['gun']}：俯角 {-limits['min_pitch']:g}° / 仰角 {limits['max_pitch']:g}°"
                        f"（XML minPitch {limits['wot_min_pitch']:g} / maxPitch {limits['wot_max_pitch']:g}，"
                        f"采样 {limits['min_samples']}/{limits['max_samples']}）")
        self.log.appendPlainText('成品俯仰反读完成：%d 个车辆定义。' % len(report['vehicles']))
    def apply_track_names(self):
        from .tracks import assign_material_names
        self.snapshot();assigned=assign_material_names(self.scene);self.refresh_view()
        self.log.appendPlainText('履带材质名：'+json.dumps(assigned,ensure_ascii=False))
    def convert_track(self):
        from .tracks import build_track_material
        picks={}
        for key,label in [('color','履带颜色 _c'),('normal','履带法线 _n_n'),('mask','履带遮罩 _c_a'),('ao','履带AO _ao_ao')]:
            path,_=QFileDialog.getOpenFileName(self,'选择%s贴图'%label,'','图片 (*.png *.jpg *.tga *.dds)')
            if not path:return
            picks[key]=path
        base=QFileDialog.getExistingDirectory(self,'选择履带贴图输出父目录')
        if not base:return
        report=build_track_material(picks,Path(base)/('track_textures_'+self.vehicle['name'].text().strip()))
        self.log.appendPlainText(json.dumps(report,ensure_ascii=False,indent=2))
        QMessageBox.information(self,'履带贴图已生成',f"AM/ANM/AO/GMM 已输出到\n{Path(base)}\nANM R=遮罩、G=255-法线G；GMM 为常量初值。")
    def save_track(self):
        n=self.current();self.snapshot();n.settings['track']={'mode':self.track_mode.currentText(),'uv_speed':self.track_speed.value(),'radius':self.wheel_radius.value(),'reverse':self.track_reverse.isChecked()}
    def save_armor(self):
        n=self.current();self.snapshot();n.settings['armor']={'zone':self.zone.text(),'thickness':self.armor.value()};n.role='collision';self.refresh()
    def material_values(self):
        maps={'am':self.texture.text().strip(),**{k:e.text().strip() for k,e in self.material_maps.items()}}
        for key,p in maps.items():
            if p and not Path(p).is_file():raise ValueError(key+'贴图文件不存在。')
        cfg={'normal_encoding':self.normal_encoding.currentText(),'flip_normal_y':self.normal_flip.isChecked(),'ao_channel':self.ao_channel.currentText(),'roughness':self.roughness.value(),'metallic':self.metallic.value(),'alpha_test':self.alpha_test.isChecked()}
        return maps,cfg
    def save_material(self):
        self.current();maps,cfg=self.material_values();self.snapshot()
        for uid in self.selected_ids():
            n=self.scene.nodes[uid];n.settings.update(preview_texture=maps['am'],alpha_cutoff=self.alpha.value(),material_maps=copy.deepcopy(maps),material_settings=copy.deepcopy(cfg))
        self.refresh_view()
    def choose_map(self,entry):
        p,_=QFileDialog.getOpenFileName(self,'选择贴图','','贴图 (*.png *.jpg *.jpeg *.dds *.tga *.bmp)')
        if p:entry.setText(p)
    def inspect_material(self):
        from .materials import inspect_texture
        maps,cfg=self.material_values();report={k:inspect_texture(p) for k,p in maps.items() if p}
        self.log.appendPlainText(json.dumps(report,ensure_ascii=False,indent=2))
        QMessageBox.information(self,'贴图通道检查','各通道最小值、最大值、均值和标准差已输出到操作记录。')
    def material_diagnostic(self,index):
        self.viewport.diagnostic=index;self.viewport.update()
    def convert_material(self):
        from .materials import convert_material
        self.current();maps,cfg=self.material_values()
        base=QFileDialog.getExistingDirectory(self,'选择材质输出父目录')
        if not base:return
        import time
        out=Path(base)/('material_'+time.strftime('%Y%m%d_%H%M%S'))
        report=convert_material(maps,out,**cfg)
        self.snapshot()
        for uid in self.selected_ids():
            node=self.scene.nodes[uid];node.settings['material_maps']=copy.deepcopy(report['files']);node.settings['preview_texture']=report['files'].get('am','')
            node.settings['material_settings']={**cfg,'normal_encoding':'anm','flip_normal_y':False,'ao_channel':'G'};node.settings['alpha_cutoff']=self.alpha.value()
        self.refresh();self.log.appendPlainText('转换材质：'+str(out)+'；ANM AG / GMM光泽金属，DXT1/5完整mipmap。')
    def choose_texture(self):
        p,_=QFileDialog.getOpenFileName(self,'选择贴图','','贴图 (*.png *.jpg *.dds *.tga *.bmp)')
        if p:self.texture.setText(p)
    def choose_client(self):
        path=QFileDialog.getExistingDirectory(self,'选择WoT客户端目录',self.client_root.text())
        if not path:return
        if not (Path(path)/'res'/'packages'/'scripts.pkg').is_file():
            QMessageBox.warning(self,trs('选择 WoT 客户端目录'),trs('所选目录不是有效的 WoT 客户端（缺少 res/packages/scripts.pkg）。'))
            return
        self.apply_client_root(path)

    def set_client_root(self,root,*,remember=True):
        root=str(root or '').strip()
        self.client_root.setText(root)
        if root:
            detected=detect_client_version(root)
            if detected:self.client_version.setText(detected)
        if remember:self.remember_client_settings()
        return root

    def remember_client_settings(self):
        return save_client_settings(self.client_root.text().strip(),self.client_version.text().strip())

    def apply_client_root(self,root=None):
        root=self.set_client_root(self.client_root.text() if root is None else root)
        self.refresh_client_inventory()
        self.ensure_prerequisites()
        return root
    def load_catalog(self):
        from .vehicles import ClientSources
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            sources=ClientSources(self.client_root.text(),self.client_version.text());nation=self.vehicle['nation'].text().strip();catalog=sources.catalog(nation)
            self.host_vehicle.clear()
            for entry in catalog:self.host_vehicle.addItem(entry['name'],entry)
            matching=[i for i,entry in enumerate(catalog) if entry['level']==self.vehicle['level'].text() and self.vehicle['class'].text() in entry.get('tags','').split() and 'secret' not in entry.get('tags','').split()]
            if matching:self.host_vehicle.setCurrentIndex(matching[0])
            self.log.appendPlainText(f'{nation}：已合并 {len(catalog)} 个车辆条目；优先匹配同等级同类别的只读模板。')
        finally:QApplication.restoreOverrideCursor()
    def check_component_plan(self):
        from .assembly_export import component_plan
        plan=component_plan(self.scene)
        self.log.appendPlainText('主组件检查通过：'+json.dumps({role:len(ids) for role,ids in plan['objects'].items()},ensure_ascii=False))
    def export_host_clone(self,bind_scene=False):
        from .vehicles import ClientSources,export_clone
        if bind_scene:
            from .assembly_export import component_plan,export_bound_vehicle
            component_plan(self.scene)
        values=self.vehicle_values()
        source=ClientSources(self.client_root.text(),self.client_version.text());host=self.host_vehicle.currentText().strip()
        if not host:raise ValueError('选择原版宿主车辆。')
        base=QFileDialog.getExistingDirectory(self,'选择注册包输出父目录')
        if not base:return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            options=dict(display_name=values['display_name'],level=int(values['level']),vehicle_class=values['class'],price=int(values['price']),health=int(values['health']))
            if bind_scene:report=export_bound_vehicle(self.scene,source,values['nation'],host,values['name'],Path(base)/values['name'],**options)
            else:
                if 'vehicle_health' in self.scene.settings:
                    options['vehicle_health']=self.scene.settings['vehicle_health']
                report=export_clone(source,values['nation'],host,values['name'],Path(base)/values['name'],**options)
            self.log.appendPlainText(json.dumps(report,ensure_ascii=False,indent=2))
            message='已生成场景四组件、炮口与装配挂点、车辆定义和wotmod。\n碰撞与物理仍继承宿主，履带为静态视觉；尚未进行游戏加载验证。' if bind_scene else '已生成宿主克隆、独立组件ID、合并清单与wotmod。\n模型与物理继承宿主；未进行游戏加载验证。'
            QMessageBox.information(self,'车辆候选已生成',message)
        finally:QApplication.restoreOverrideCursor()
    def refresh_client_inventory(self):
        root=self.client_root.text().strip();version=self.client_version.text().strip()
        if not root:
            self.compatibility_inventory=None
            self.compatibility_inventory_label.setText('模组目录：未设置客户端路径')
            return None
        try:
            from .vehicles import ClientSources
            from .compatibility_check import attach_tap_library,scan_client_inventory
            source=ClientSources(root,version)
            source.include_tap_library=True
            attach_tap_library(source)
            snapshot=scan_client_inventory(source)
            self.compatibility_inventory=snapshot
            counts=snapshot['id_inventory'].get('counts',{})
            pc=snapshot['path_inventory'].get('counts',{})
            tap_count=len(snapshot.get('tap',{}).get('packages') or [])
            watermark_count=len(snapshot.get('watermarked_packages') or [])
            self.compatibility_inventory_label.setText(
                f"已扫描 {pc.get('packages',0)} 包；资源路径冲突 {pc.get('conflicts',0)}；"
                f"ID 冲突 {len(snapshot['id_inventory'].get('conflicts',[]))}；TAP {tap_count}；"
                f"工坊坦克标记 {watermark_count}；ID 记录 {counts.get('records',0)}")
            return snapshot
        except Exception as exc:
            self.compatibility_inventory=None
            self.compatibility_inventory_label.setText('模组扫描失败：'+str(exc))
            return None
    def ensure_prerequisites(self, *, notify=False):
        root=self.client_root.text().strip()
        version=self.client_version.text().strip() or '2.3.1.2'
        try:
            report=check_and_install(root,version)
        except Exception as exc:
            report={'status':'error','client_root':root,'version':version,'mods_dir':'',
                    'present':[],'installed':[],'variants':{},'checked':[],'bundled_dir':'',
                    'errors':[{'name':'*','error':str(exc)}]}
        self.prerequisite_report=report
        self._render_prerequisite_status(report)
        self.log.appendPlainText('前置模组检查：'+json.dumps(report,ensure_ascii=False))
        if notify:
            lines=['状态：'+str(report.get('status')),
                   '目标：'+str(report.get('mods_dir') or report.get('client_root') or '未找到客户端'),
                   '已存在：'+', '.join(report.get('present') or []) if report.get('present') else '已存在：无',
                   '本次安装：'+', '.join(report.get('installed') or []) if report.get('installed') else '本次安装：无']
            if report.get('variants'):
                lines.append('同名变体：'+', '.join('%s → %s'%(k,v) for k,v in report['variants'].items()))
            if report.get('errors'):
                lines.append('错误：'+'; '.join('%s: %s'%(e.get('name'),e.get('error')) for e in report['errors']))
            QMessageBox.information(self,'前置模组','\n'.join(lines))
        return report

    def install_prerequisites(self):
        return self.ensure_prerequisites(notify=True)

    def _render_prerequisite_status(self,report):
        status=report.get('status');total=len(PREREQUISITES)
        ready=len(report.get('present') or [])+len(report.get('installed') or [])
        if status=='ok':
            base=trs('前置模组：已自动安装') if report.get('installed') else trs('前置模组：已就绪')
            text='%s (%d/%d)'%(base,ready,total)
        elif status=='no_client':text=trs('前置模组：未选择客户端')
        elif status=='invalid_client':text=trs('前置模组：客户端路径无效')
        else:text='%s (%d/%d)'%(trs('前置模组：检查失败'),ready,total)
        self.prerequisite_status.setText(text)
        self.prerequisite_status.setToolTip(json.dumps(report,ensure_ascii=False,indent=2))

    def bind_client_inventory(self,source):
        from .compatibility_check import attach_tap_library,_snapshot_matches,scan_client_inventory
        source.include_tap_library=True
        attach_tap_library(source)
        snapshot=self.compatibility_inventory
        if not _snapshot_matches(source,snapshot):
            snapshot=scan_client_inventory(source)
            self.compatibility_inventory=snapshot
        source.compatibility_inventory=snapshot
        counts=snapshot['path_inventory'].get('counts',{})
        watermark_count=len(snapshot.get('watermarked_packages') or [])
        self.log.appendPlainText(f"兼容库存：复用启动扫描 {counts.get('packages',0)} 包、{len(snapshot['id_inventory'].get('records',[]))} 条 ID、{watermark_count} 个工坊坦克标记包；包清单变化时已重扫。")
        return snapshot
    def manage_installed_mods(self):
        from .mod_manager_dialog import ModManagerDialog
        mods=Path(self.client_root.text().strip())/'mods'/self.client_version.text().strip()
        if not mods.is_dir():raise ValueError('模组目录不存在：'+str(mods))
        dialog=ModManagerDialog(mods,self)
        dialog.exec()
        if dialog.changed:
            self.refresh_client_inventory()
            self.log.appendPlainText('已更新组合模组；旧包备份和新组合路径见管理窗口记录。')

    def show_id_inventory(self):
        from .vehicles import ClientSources
        from .id_inventory_dialog import show_id_inventory
        sources=ClientSources(self.client_root.text(),self.client_version.text())
        return show_id_inventory(self,sources,nation=self.vehicle['nation'].text())
    def show_load_diagnostics(self):
        from .load_diagnostics import show_diagnostics
        from .vehicles import ClientSources
        source=None
        if self.client_root.text().strip():source=ClientSources(self.client_root.text(),self.client_version.text())
        record=self.scene.settings.get('last_export',{})
        resource=record.get('resource')
        if resource and not Path(resource).is_dir():resource=None
        vehicle_rel=record.get('vehicle_rel') or ('scripts/item_defs/vehicles/'+self.vehicle['nation'].text()+'/'+self.host_vehicle.currentText().strip()+'.xml' if self.host_vehicle.currentText().strip() else None)
        return show_diagnostics(self,scene=self.scene,sources=source,resource=resource,vehicle_rel=vehicle_rel,runtime_feedback=self.scene.settings.get('runtime_feedback'))
    def export_tap(self):
        if self.workbench_category == 'ship_external':
            return self.export_ship_design()
        from .vehicles import ClientSources
        from .tap import export_tap
        values=self.vehicle_values()
        source=ClientSources(self.client_root.text(),self.client_version.text());host=self.host_vehicle.currentText().strip()
        if hasattr(self,'bind_client_inventory'):
            tap_library=self.bind_client_inventory(source).get('tap_library_package')
        else:
            from .compatibility_check import attach_tap_library
            tap_library=attach_tap_library(source)
        if tap_library:self.log.appendPlainText('TAP 未在当前 mods 目录激活；将用库版 TAP 1.7 做兼容整合：'+tap_library)
        if not host:raise ValueError('选择原版宿主车辆。')
        from .vehicle_setup import filename_stem_from_display
        suggested_name=filename_stem_from_display(values['display_name'])+'.wotmod'
        mods_dir=Path(self.client_root.text())/'mods'/self.client_version.text()
        default_name=suggested_name;serial=2
        while (mods_dir/default_name).exists():
            default_name=Path(suggested_name).stem+'_new'+str(serial)+Path(suggested_name).suffix;serial+=1
        dialog_path=str(mods_dir/default_name) if mods_dir.is_dir() else suggested_name
        output_file,_=QFileDialog.getSaveFileName(self,'导出单个 TAP 兼容 wotmod',dialog_path,'WoT 模组 (*.wotmod)')
        if not output_file:return
        output_parent=Path(output_file).parent
        while (output_parent/default_name).exists():
            default_name=Path(default_name).stem+'_new'+str(serial)+Path(default_name).suffix;serial+=1
        output_file=str(output_parent/default_name)
        from .delivery import new_export_build_dir,publish_wotmod_only
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.log.appendPlainText('导出前兼容性检查：刷新本地模组，扫描ID与资源路径；存在冲突时先整合，再复核拟安装方案。')
            from .armor_native_export import NativeRegionConflict
            resolved = False
            while True:
                build_dir=new_export_build_dir()
                try:
                    report=export_tap(self.scene,source,values['nation'],host,values['name'],build_dir,version=self.client_version.text(),display_name=values['display_name'],level=int(values['level']),vehicle_class=values['class'],price=int(values['price']),health=int(values['health']))
                except NativeRegionConflict as conflict:
                    if resolved or not self.resolve_region_conflicts([conflict]):
                        raise
                    resolved = True
                    continue
                except ValueError as error:
                    if hasattr(error,'report'):
                        from .compatibility_check import summary_text
                        self.log.appendPlainText(summary_text(error.report))
                    raise
                break
            from .compatibility_check import summary_text
            self.log.appendPlainText('导出前扫描：\n'+summary_text(report['compatibility_preflight']))
            self.log.appendPlainText('兼容性复核（按安装方案）：\n'+summary_text(report['compatibility_check']))
            from .load_diagnostics import diagnose_export,report_json
            delivery=report['delivery'];work=Path(delivery['work_dir']);debug=Path(delivery['debug_dir'])
            resource=work/'data'/'staging'/'res'
            vehicle_rel='scripts/item_defs/vehicles/'+values['nation']+'/'+values['name']+'.xml'
            self.scene.settings['last_export']={'resource':str(resource),'vehicle_rel':vehicle_rel,'wotmod':report['wotmod']['path'],'delivery':delivery['install']}
            if report.get('provider')=='native_source':
                from .native_assembly import diagnose_native_export
                findings=diagnose_native_export(report,source)
                self.scene.settings['last_export']['native_manifest']=str(work/'data'/'native_manifest.json')
            else:findings=diagnose_export(resource,vehicle_rel,sources=source,runtime_feedback=self.scene.settings.get('runtime_feedback'))
            gun_checks=[f for f in findings if f.code.startswith('gun.')]
            if gun_checks:
                self.log.appendPlainText('火炮/炮口特效导出检查：\n'+'\n'.join(f'[{f.status}] {f.code}：{f.reason}' for f in gun_checks))
            diagnostic_path=debug/'load_diagnostics.json';diagnostic_path.write_text(report_json(findings),encoding='utf-8')
            failures=sum(f.status=='fail' for f in findings);warnings=sum(f.status=='warning' for f in findings)
            self.mark_dirty();self.log.appendPlainText(delivery['install_hint']);self.log.appendPlainText(f'加载诊断：{failures}项失败，{warnings}项提示；{diagnostic_path}')
            if failures:raise ValueError(delivery['install_hint']+f'\n候选已生成，但加载诊断发现{failures}项失败。打开「加载诊断」查看具体路径和处理方法；此包尚不适合部署。中间产物：{delivery["work_dir"]}；报告：{delivery["debug_dir"]}')
            from .delivery import (installed_load_conflicts,supersede_contained_packages,
                                   update_delivery_package_path,apply_superset_load_order)
            candidate_path=Path(report['wotmod']['path'])
            combined_name=(report.get('compatibility') or {}).get('combined_filename')
            if combined_name:
                output_file=str(Path(output_file).with_name(combined_name))
            named_candidate=candidate_path.with_name(Path(output_file).name)
            if named_candidate!=candidate_path:
                if named_candidate.exists():raise ValueError('内部构建文件名已存在，未覆盖：'+str(named_candidate))
                candidate_path.replace(named_candidate)
                update_delivery_package_path(report,named_candidate)
            mods_dir=Path(self.client_root.text())/'mods'/self.client_version.text()
            load=supersede_contained_packages(report['wotmod']['path'],mods_dir,
                                              reserved_dirs=[Path(output_file).parent]) if mods_dir.is_dir() else {'strategy':'no_conflict','contained':[],'unresolved':[],'package':report['wotmod']['path']}
            if load.get('unresolved'):
                names='；'.join(Path(item['package']).name for item in load['unresolved'])
                raise ValueError('检测到不能由最终包完整覆盖的客户端冲突，尚未写入 mods：'+names)
            if load.get('package'):
                update_delivery_package_path(report,load['package'])
            apply_superset_load_order(report,load)
            output_file=str(Path(output_file).with_name(Path(report['wotmod']['path']).name))
            if Path(output_file).exists():raise ValueError('最终单包文件名已存在，未覆盖原文件：'+output_file)
            report=publish_wotmod_only(report,output_file,require_tap=False)
            retirement={}
            if Path(output_file).resolve().parent==mods_dir.resolve():
                from .package_installation import retire_absorbed_packages
                from .gun_effect_installation import synchronize_loose_gun_effects
                from .vehicle_registry_installation import synchronize_vehicle_registries
                report['delivery']['vehicle_registry_installation']=synchronize_vehicle_registries(
                    output_file,ClientSources(self.client_root.text(),self.client_version.text()),
                    values['nation'],values['name'],Path(self.client_root.text())/'backups'/'workshop_absorbed')
                report['delivery']['gun_effect_installation']=synchronize_loose_gun_effects(
                    output_file,Path(self.client_root.text()),self.client_version.text(),
                    Path(self.client_root.text())/'backups'/'workshop_absorbed')
                retirement=retire_absorbed_packages(output_file,mods_dir,
                    Path(self.client_root.text())/'backups'/'workshop_absorbed')
                report['delivery']['retired_packages']=retirement
                report['delivery']['disable_before_install']=[]
            from .gun_export_checks import check_vehicle_guns, loose_registry_path
            import zipfile
            installed_source=ClientSources(self.client_root.text(),self.client_version.text())
            with zipfile.ZipFile(output_file) as exported_archive, installed_source.batch():
                exported_members=set(exported_archive.namelist())
                def read_gun_resource(rel):
                    member='res/'+rel
                    return exported_archive.read(member) if member in exported_members else installed_source.read(rel)
                gun_checks=check_vehicle_guns(read_gun_resource,vehicle_rel,
                           loose_registry=loose_registry_path(installed_source))
            findings=[f for f in findings if not f.code.startswith('gun.')]+gun_checks
            diagnostic_path.write_text(report_json(findings),encoding='utf-8')
            report['gun_effect_checks']=[f.to_dict() for f in gun_checks]
            if gun_checks:
                self.log.appendPlainText('交付后火炮特效复核：\n'+'\n'.join(f'[{f.status}] {f.code}：{f.reason}' for f in gun_checks))
            if any(f.status=='fail' for f in gun_checks):
                raise ValueError('交付后火炮特效检查失败，请查看加载诊断：'+str(diagnostic_path))
            load_conflicts=installed_load_conflicts(report['wotmod']['path'],mods_dir) if mods_dir.is_dir() else []
            report['delivery']['installed_load_conflicts']=load_conflicts
            report['delivery']['load_order']=load
            delivery=report['delivery']
            self.scene.settings['last_export']['wotmod']=report['wotmod']['path']
            self.scene.settings['last_export']['delivery']=delivery['install']
            (debug/'tap_manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            self.log.appendPlainText(json.dumps(report,ensure_ascii=False,indent=2))
            details='仅交付一个 .wotmod；不附带工坊程序、脚本散件或安装器。'
            inherited=delivery.get('inherited_program_members',[])
            if inherited:details+=f'\n包内原样保留 {len(inherited)} 个既有依赖模块，来源及哈希已核验。'
            barrel_runtime=report.get('barrel_runtime') or {}
            if barrel_runtime.get('config'):
                details+=f"\n多炮管：逐炮参数已打包；逐炮俯仰与直击伤害需另装 Offhangar2 {barrel_runtime['required_offhangar_version']} 多炮管运行时候选包，待实机验收。"
            if report.get('unsupported_mechanisms'):details+='\n车辆包未附带的脚本机制：'+'、'.join(report['unsupported_mechanisms'])
            checked=report['compatibility_check']
            tap=checked.get('tap') or {}
            superseded=load.get('strategy')=='superset_loads_first'
            lines=[delivery['install_hint'],
                   '兼容性：已通过；整合包自动前置，完整包含冲突包内容。' if superseded else ('兼容性：已通过拟安装方案复核（须先移出下列旧包，再安装；并非可与旧包同时放入）。' if delivery['disable_before_install'] else '兼容性：已通过本地已装模组复核，无需移出旧包。')]
            if tap.get('detected'):
                if superseded:
                    lines.append(f"TAP 兼容：已并入 {int(tap.get('merged') or 0)} 个 TAP 包，校验 {len(tap.get('verified_members') or [])} 个注册表成员哈希；冲突旧包应备份移出 mods，单靠前置命名仍会产生拒载记录。")
                else:
                    lines.append(f"TAP 兼容：已并入 {int(tap.get('merged') or 0)} 个 TAP 包，校验 {len(tap.get('verified_members') or [])} 个注册表成员哈希一致；安装前移出 {len(tap.get('disable_before_install') or [])} 个旧包")
            else:
                lines.append('TAP 兼容：未检测到 TAP，按普通包导出')
            if gun_checks:
                lines.append(f"火炮/炮口特效检查：{sum(f.status=='pass' for f in gun_checks)} 项通过，{sum(f.status=='warning' for f in gun_checks)} 项提示（共享登记、炮声、粒子、炮口挂点）。")
                lines.extend(f.reason for f in gun_checks if f.status=='warning')
            fx_install=delivery.get('gun_effect_installation') or {}
            if fx_install.get('updated'):
                lines.append('已备份并同步客户端高优先级炮口效果表。')
            management=report.get('component_management') or {}
            if management:
                if management.get('manageable',True):
                    lines.append('车包管理：已保存拆分来源，可在「管理已有模组」中选择保留车辆。')
                else:
                    lines.append('车包管理：'+str(management.get('reason') or '拆分来源尚未核实'))
            if watermark_sources:=((report.get('compatibility') or {}).get('watermarked_packages') or []):
                lines.append(f"赛博水印合并：已吸收 {len(watermark_sources)} 个历史工坊坦克包；成品保留该水印供后续合并识别。")
            lines.extend([
                   f"已扫描模组：{report['compatibility_preflight']['package_count']} 个；拟安装资源冲突：{checked['counts']['resource_conflicts']} 项",
                   f"安装位置：{delivery['install_into']}",f"内部构建缓存（不随包交付）：{delivery['work_dir']}",f"内部诊断缓存（不随包交付）：{delivery['debug_dir']}"])
            if load.get('strategy')=='superset_loads_first':
                lines.insert(0,f"交付包完整包含 {len(load['contained'])} 个冲突旧包；旧包须备份移出活动 mods，避免客户端拒载提示。")
            if retirement.get('backups'):
                lines.insert(0,f"已校验备份并停用 {len(retirement['backups'])} 个旧包；活动包重叠为 0。备份：{retirement['backup_dir']}")
            elif load.get('unresolved'):
                lines.insert(0,'这些已装包与新包有重叠且不含于新包，客户端会忽略其一，需先移出：')
                lines.extend(f"{Path(item['package']).name}（重叠 {item['shared_paths']} 个 res/ 成员）" for item in load['unresolved'])
            disabled=delivery['disable_before_install']
            if disabled and load.get('strategy')!='superset_loads_first':
                details+='\n已生成兼容整合包；安装前备份并移出以下旧包：\n'+'\n'.join(Path(p).name for p in disabled)
                lines.insert(0,'客户端会忽略成员路径重叠的另一个包；整合包已把这些旧包并入，先移出它们：')
                lines.extend(Path(p).name for p in disabled)
            QMessageBox.information(self,'TAP 导出完成','\n'.join(lines)+f"\n\n{details}\n隐藏登记：secret\n前置：nosecrettanks.wotmod + offline_limiter_remover.wotmod\n未做游戏加载验收。")
            return True
        finally:QApplication.restoreOverrideCursor()
    def vehicle_values(self):
        from .vehicle_setup import validate_vehicle_settings
        values={key:entry.text().strip() for key,entry in self.vehicle.items()}
        errors=validate_vehicle_settings(values)
        if errors:raise ValueError('\n'.join(errors))
        return values
    def save_vehicle(self):
        values=self.vehicle_values();self.snapshot()
        self.scene.settings['vehicle']=values
        self.scene.settings['client']={'root':self.client_root.text(),'version':self.client_version.text(),'host':self.host_vehicle.currentText()}
        self.log.appendPlainText('车辆参数与数据源已保存到工程。')
    def group(self):
        ids=self.selected_ids()
        if not ids:raise ValueError('选择需要组成组件的零件。')
        name,ok=QInputDialog.getText(self,'建立组件','组件名称',text='TurretGroup')
        if ok:self.snapshot();n=self.scene.group(ids,name);self.refresh();self.pick(n.uuid)
    def build_add_menu(self):
        menu=QMenu('添加',self);menu.setObjectName('add_object_menu')
        axes_menu=menu.addMenu('空物体转轴')
        for axes,label in [('X','X 轴'),('Y','Y 轴'),('Z','Z 轴'),('XYZ','全部轴 XYZ')]:
            action=axes_menu.addAction(label);action.setData(axes)
            action.triggered.connect(lambda checked=False,a=axes:self.guard(lambda:self.add_axis_empty(a)))
        return menu
    def show_add_menu(self):
        from PySide6.QtGui import QCursor
        if self.transform_session is not None:return
        self._add_menu=self.build_add_menu();self._add_menu.popup(QCursor.pos())
    def add_axis_empty(self,axes):
        from .pivots import create_axis_empty
        self.snapshot();node=create_axis_empty(self.scene,axes);self.refresh();self.pick(node.uuid)
        self.log.appendPlainText('已添加 '+node.name+'；用 G/XYZ 放置，先选模型再 Shift 选此空物体，点击设置转轴。')
        return node
    def set_rotation_pivot(self,purpose=None):
        from .pivots import bind_rotation_pivot
        uid=self.active_id();pivot=self.scene.nodes[uid]
        if pivot.mesh_id:raise ValueError('最后选中的活动物体应是空物体转轴。')
        if purpose is None:
            labels=['火炮俯仰（WoT X轴）','炮塔偏航（WoT Y轴）','自定义转轴（仅编辑，尚无游戏运行映射）']
            axes=pivot.settings.get('rotation_pivot',{}).get('axes',list('XYZ'))
            index=1 if axes==['Y'] else (2 if axes==['Z'] else 0)
            choice,ok=QInputDialog.getItem(self,'设置转轴','选择对应的游戏组件',labels,index,False)
            if not ok:return
            purpose=('gun','turret','custom')[labels.index(choice)]
        dirty=self.dirty;history=list(self.history);future=list(self.future);self.snapshot()
        try:report=bind_rotation_pivot(self.scene,self.selected_ids(),uid,purpose)
        except Exception:
            self.history=history;self.future=future;self.dirty=dirty;self.update_title();self.refresh();raise
        self.weapon_poses.clear();self.refresh();self.pick(uid)
        self.log.appendPlainText('转轴绑定完成（模型和炮口世界位置保持）：'+json.dumps(report,ensure_ascii=False))
        return report
    def check_pivot_mapping(self):
        from .pivots import mapping_report
        report=mapping_report(self.scene)
        self.log.appendPlainText(json.dumps(report,ensure_ascii=False,indent=2))
        QMessageBox.information(self,'WoT转轴映射检查','\n'.join(report['errors']+report['warnings']) if report['errors'] else '标准轴与位置检查通过；游戏内加载尚待验证。\n'+'\n'.join(report['warnings']))
    def empty(self):
        name,ok=QInputDialog.getText(self,'创建 Empty','挂点名称',text='TurretPivot')
        if ok:self.snapshot();n=self.scene.add_empty(name);self.refresh();self.pick(n.uuid)
    def reparent(self):
        ids=self.selected_ids()
        if not ids:raise ValueError('先选择子对象。')
        candidates=[n for n in self.scene.nodes.values() if n.uuid not in ids]
        labels=[n.name+' ['+n.uuid[:8]+']' for n in candidates]
        choice,ok=QInputDialog.getItem(self,'设置父级','父对象',labels,0,False)
        if ok:
            self.snapshot();parent=candidates[labels.index(choice)].uuid
            try:
                for uid in ids:self.scene.reparent(uid,parent,True)
            except Exception:self.undo();raise
            self.refresh()
    def unparent(self):
        self.snapshot()
        for uid in self.selected_ids():self.scene.reparent(uid,None,True)
        self.refresh()
    def pivot(self):
        n=self.current();pos=self.scene.world_matrix(n.uuid)[:3,3]
        text,ok=QInputDialog.getText(self,'编辑轴心','新的世界坐标 X Y Z（米），保持子物体位置',text=' '.join(str(v) for v in pos))
        if ok:
            values=[float(v) for v in text.replace(',',' ').split()]
            if len(values)!=3:raise ValueError('请输入三个坐标。')
            self.snapshot();self.scene.move_pivot(n.uuid,values);self.refresh()
    def convert_axes(self):
        ids=self.selected_ids() or [n.uuid for n in self.scene.nodes.values() if not n.parent]
        if not ids:raise ValueError('先导入模型。')
        options=['保持当前轴向（Y向上、Z前后）','X为车长，绕Y旋转 +90°','X为车长，绕Y旋转 -90°','Z向上，绕X旋转 -90°']
        choice,ok=QInputDialog.getItem(self,'来源轴向','将所选根对象放入转换组，不改原始网格',options,0,False)
        if not ok:return
        factor,ok=QInputDialog.getDouble(self,'来源单位','转为米的缩放倍率',1,.000001,100000,6)
        if not ok:return
        self.snapshot();node=self.scene.group(ids,'SourceAxis_Conversion',center=False)
        node.rotation=[-90,0,0] if options.index(choice)==3 else [0,90 if options.index(choice)==1 else -90 if options.index(choice)==2 else 0,0]
        node.scale=[factor]*3;self.refresh();self.pick(node.uuid);self.viewport.frame_all()
    def delete(self):
        ids=set(self.selected_ids())
        if not ids:return
        if QMessageBox.question(self,'删除对象','删除所选对象及其子对象？')!=QMessageBox.StandardButton.Yes:return
        self.snapshot()
        while True:
            extra={n.uuid for n in self.scene.nodes.values() if n.parent in ids}
            if extra<=ids:break
            ids|=extra
        for uid in ids:self.scene.nodes.pop(uid,None)
        self.refresh()
    def mark_dirty(self):
        self.dirty=True
        if not getattr(self,'suppress_title',False):self.update_title()
    def update_title(self):
        vehicle=self.scene.settings.get('vehicle',{})
        name=self.project.name if self.project else (vehicle.get('display_name') or trs('未命名工程'))
        brand = trs('WoT 船舶工坊' if self.workbench_category == 'ship_external' else
                 'WoT 固定翼工坊' if self.workbench_category == 'fixed_wing_external' else
                 'WoT 飞机工坊' if self.workbench_category == 'helicopter_external' else 'WoT 坦克工坊')
        self.setWindowTitle(('* ' if self.dirty else '')+brand+' · '+name)
    def closeEvent(self,event):
        if not self.dirty or getattr(self,'force_close',False) or not self.scene.nodes:
            event.accept();return
        answer=QMessageBox.question(self,trs('退出'),trs('工程有未保存修改，保存后退出？'),QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
        if answer==QMessageBox.StandardButton.Cancel:event.ignore();return
        if answer==QMessageBox.StandardButton.Save:
            self.save()
            if self.dirty:event.ignore();return
        event.accept()
    def wizard_sources(self):
        from .vehicles import ClientSources
        root=self.client_root.text().strip()
        if not root or not (Path(root)/'res/packages/scripts.pkg').is_file():
            root=QFileDialog.getExistingDirectory(self,'选择WoT客户端：用于只读准备车辆底层')
            if not root:raise ValueError('尚未选择客户端；工程未创建。')
            self.set_client_root(root)
            self.ensure_prerequisites()
        source=ClientSources(root,self.client_version.text())
        from .compatibility_check import attach_tap_library
        tap_library=attach_tap_library(source)
        if tap_library:self.log.appendPlainText('客户端未安装完整 TAP；已从本地库加载 TAP 1.7 用于兼容检查：'+tap_library)
        return source
    def prepare_wizard_base(self,values):
        from .project_bootstrap import prepare_vehicle_base
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:return prepare_vehicle_base(self.wizard_sources(),values)
        finally:QApplication.restoreOverrideCursor()
    def new(self):
        self.show_tank_sources()
        return True
    def start_linear_workflow(self, *, source=None, model_only=False):
        from .startup_wizard import StartupWizard
        dialog=StartupWizard(self,prepare_base=self.prepare_wizard_base,source=source)
        if model_only:
            dialog.new_button.click()
        while dialog.exec()==QDialog.DialogCode.Accepted:
            payload=dialog.result_payload()
            if model_only:
                payload['model_only'] = True
            try:
                if self.apply_startup_payload(payload):return True
            except Exception as error:
                self.log.appendPlainText(traceback.format_exc());QMessageBox.critical(self,'工程准备未完成',str(error))
        return False
    def apply_startup_payload(self,payload,obj_path=None,parts=None,instances=None,pivot_settings=None):
        pivot_settings=copy.deepcopy(pivot_settings or payload.get('pivot_settings') or {})
        pitch_limits={}
        turret_limits={}
        gun_performance=copy.deepcopy(payload.get('gun_performance') or {})
        chassis_performance=copy.deepcopy(payload.get('chassis_performance') or {})
        mobility_performance=copy.deepcopy(payload.get('mobility_performance') or {})
        armor_stage_requested=bool(payload.get('armor_stage_requested',False))
        if payload['mode']=='edit_project':
            path,_=QFileDialog.getOpenFileName(self,'选择要修改的坦克工程',str(ROOT/'projects'),'工坊工程 (*.wotproj *.json)')
            if not path:return False
            self.open_project(path);return True
        if payload['mode']=='new':
            values=payload['vehicle'];prepared=payload.get('prepared_base')
            if not prepared or prepared.get('status')!='prepared':raise ValueError('先完成国家、等级和车型的底层准备，再进入编辑器。')
        else:
            values=None;prepared=None
        source=payload.get('source','combine')
        sources=None;native_source=bool(payload.get('native_source',False))
        if source=='combine' or payload['mode']=='edit_vehicle':
            sources=self.wizard_sources()
            if parts is None:
                from .part_wizard import PartAssemblyWizard
                wizard=PartAssemblyWizard(self,sources,nation=values['nation'] if values else 'uk',
                    model_only=bool(payload.get('model_only', False)))
                if wizard.exec()!=QDialog.DialogCode.Accepted:return False
                parts=wizard.selected_parts;sources=wizard.sources;native_source=wizard.native_source_checkbox.isChecked()
                hidden_turret=bool(wizard.skip_turret and any(p['role']=='gun' for p in parts))
                hidden_offsets=wizard._offsets if hidden_turret else None
                # Every placed instance, copies included, with its placement.
                instances=wizard.assembly_instances
                pivot_settings=copy.deepcopy(getattr(wizard,'pivot_settings',{}) or {})
                pitch_limits=dict(getattr(wizard,'pitch_limits',{}) or {})
                turret_limits=dict(getattr(wizard,'turret_limits',{}) or {})
                gun_performance=copy.deepcopy(getattr(wizard,'gun_performance',{}) or {})
                chassis_performance=copy.deepcopy(getattr(wizard,'chassis_performance',{}) or {})
                mobility_performance=copy.deepcopy(getattr(wizard,'mobility_performance',{}) or {})
                armor_stage_requested=bool(getattr(wizard,'armor_stage_requested',False))
                self.client_root.setText(str(sources.root));self.client_version.setText(sources.version)
                self.remember_client_settings();self.ensure_prerequisites()
                if values is not None:prepared=self.prepare_wizard_base(values)
            if not parts:raise ValueError('先选择要导入的车辆部件。')
            if values is None:
                from .vehicle_setup import default_vehicle_settings
                first=parts[0];nation=first.get('source_nation',first.get('nation','uk'));vehicle=first.get('source_vehicle',first.get('vehicle',''))
                entry=next(v for v in sources.catalog(nation) if v['name']==vehicle)
                values=default_vehicle_settings(vehicle+' 编辑副本');values.update(nation=nation,level=entry['level'],**{'class':next((c for c in ('lightTank','mediumTank','heavyTank','AT-SPG','SPG') if c in entry['tags'].split()),'mediumTank')})
                prepared=self.prepare_wizard_base(values)
        elif obj_path is None:
            obj_path,_=QFileDialog.getOpenFileName(self,'选择你的OBJ模型','','模型 (*.obj *.zip)')
            if not obj_path:return False
        if native_source:
            if payload.get('turret_mode','single')!='single':raise ValueError('原生换炮通路当前使用单炮塔；多炮塔请使用独立装配工程。')
            grouped={role:[p for p in parts if p['role']==role] for role in ('chassis','hull','turret','gun')}
            if any(len(p)!=1 for p in grouped.values()):raise ValueError('原生换炮请选择一个底盘、一个车体、一个炮塔和一门主炮。')
            hull_part=grouped['hull'][0]
            if any(grouped[r][0]['vehicle']!=hull_part['vehicle'] or grouped[r][0]['nation']!=hull_part['nation'] for r in ('chassis','turret')):raise ValueError('当前原生换炮需保留同一辆车的底盘、车体和炮塔；只更换主炮。')
            if values['nation']!=hull_part['nation'] or grouped['gun'][0]['nation']!=values['nation']:raise ValueError('当前原生换炮使用同国家车辆与主炮。')
            from .project_bootstrap import prepare_vehicle_base
            prepared=prepare_vehicle_base(sources,values,preferred_host=hull_part['vehicle'])
            host_definition=sources.xml('scripts/item_defs/vehicles/'+values['nation']+'/'+hull_part['vehicle']+'.xml')
            values['health']=host_definition.findtext('hull/maxHealth',values['health'])
        if prepared.get('name'):
            values['name']=prepared['name']
        scene=Scene();scene.settings.update(vehicle=values,client={'root':self.client_root.text(),'version':self.client_version.text(),'host':prepared['host']},prepared_base=prepared,export_normal_sign=-1,normal_conversion_rule='wot_N_only_v1',workflow={'mode':payload['mode'],'source':source,'turret_mode':payload.get('turret_mode','single'),'step':'edit_and_bind'})
        if pitch_limits:scene.settings['gun_pitch_limits']=pitch_limits
        if turret_limits:scene.settings['turret_limits']=turret_limits
        if gun_performance:
            from .gun_performance import validate_performance
            scene.settings['gun_performance']=validate_performance(gun_performance)
        if chassis_performance:
            from .chassis_performance import validate_chassis_performance
            validate_chassis_performance(chassis_performance)
            scene.settings['chassis_performance']=chassis_performance
        if mobility_performance:
            from .mobility_performance import validate_mobility_performance
            scene.settings['mobility_performance']={'version':1,**validate_mobility_performance(mobility_performance)}
        if pivot_settings:scene.settings['wizard_pivots']=copy.deepcopy(pivot_settings)
        if source=='obj':
            imported=scene.import_zip(obj_path) if str(obj_path).lower().endswith('.zip') else scene.import_obj(obj_path)
        else:
            from datetime import datetime
            cache=ROOT/'artifacts'/'component_library'/datetime.now().strftime('%Y%m%d_%H%M%S_%f');imported=[]
            if native_source:
                from .native_preview import build_native_preview
                preview=build_native_preview(scene,sources,parts,cache);imported=preview['nodes']
                scene.settings.update(native_parts=copy.deepcopy(parts),native_pitch_policy='host',native_preview_notes=preview['preview_notes'],native_mounts=preview['mounts'])
            elif instances:
                imported=import_assembly_instances(scene,sources,instances,cache)
                scene.settings['assembly_instances']=copy.deepcopy(instances)
            else:
                from .component_library import import_part
                for index,part in enumerate(parts):imported.extend(import_part(scene,sources,part,cache/str(index)))
        if locals().get('hidden_turret') and not pivot_settings:
            from .hidden_turret import attach_hidden_turret
            gun_nodes=[n for n in imported if n.role=='gun']
            if gun_nodes:
                offsets=hidden_offsets or {}
                position=list(offsets.get('turret') or [0,0,0])
                if instances:
                    # Gun nodes already sit at the wizard's absolute placement; the
                    # wrapper becomes their parent, so re-express them locally first.
                    for node in gun_nodes:
                        node.position=[float(node.position[i])-float(position[i]) for i in range(3)]
                attach_hidden_turret(scene,gun_nodes,position)
                self.log.appendPlainText('无炮塔坦克：已建立隐形炮座，主炮挂在该位置。')
        self.create_workflow_structure(scene,payload.get('turret_mode','single'),imported)
        from .gui_presets import apply_gui_preset
        apply_gui_preset(scene)
        self.scene=scene;self.project=None;self.history=[];self.future=[];self.sel_order=[];self.weapon_poses={};self.rig_state=None
        for key,value in values.items():self.vehicle[key].setText(str(value))
        self.host_vehicle.clear();self.host_vehicle.setEditText(prepared['host']);self.sync_export_normal_rule(-1)
        self.dirty=True;self.refresh();self.update_title();self.viewport.frame_all();self.tabs.setCurrentIndex(1)
        self.log.appendPlainText('底层准备完成：'+prepared['host']+'；'+prepared['note'])
        if native_source:
            self.log.appendPlainText('原生换炮：游戏直接读取原模型、骨架、材质与碰撞，不导出预览网格。')
            for note in scene.settings.get('native_preview_notes',[]):self.log.appendPlainText(note)
        self.log.appendPlainText('下一步：把模型零件绑定到车体/底盘/炮塔/火炮组，放置炮塔Y轴与火炮X轴转轴，再检查四组件。')
        if payload.get('turret_mode')=='multi':self.log.appendPlainText('已建立两个独立炮塔装配组；可继续添加。多炮塔运行机制尚待适配，普通单包导出不会冒充多炮塔成品。')
        if armor_stage_requested and not payload.get('model_only', False):
            from .design_workflow import run_armor_stage
            if run_armor_stage(self,show_intro=False):
                from .internal_modules_dialog import run_internal_modules_stage
                self.guard(lambda:run_internal_modules_stage(self))
                self.show_wizard_finish()
        return True
    def show_wizard_finish(self):
        dialog=QDialog(self)
        dialog.setObjectName('wizard_finish_dialog')
        dialog.setWindowTitle('制作向导 · 装甲编辑完成')
        layout=QHBoxLayout(dialog)
        save_export=QPushButton('保存与导出',dialog)
        save_export.setObjectName('wizard_save_export')
        save_export.setDefault(True)
        edit=QPushButton('进入主编辑器',dialog)
        edit.setObjectName('wizard_enter_editor')
        layout.addWidget(save_export);layout.addWidget(edit)

        def finish():
            if self.save() and self.export_tap():
                dialog.accept()

        save_export.clicked.connect(lambda:self.guard(finish))
        edit.clicked.connect(dialog.accept)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
    def create_workflow_structure(self,scene,turret_mode,imported):
        instances=scene.settings.get('assembly_instances') or []
        chassis=scene.add_empty('底盘组件');chassis.role='chassis'
        hull=scene.add_empty('车体组件');hull.role='hull'
        mounts=scene.settings.get('native_mounts',{})
        # Mounts describe the native preview's own layout. A wizard assembly already
        # carries the placement the user built, so mounts must not move it: the group
        # empties follow the instances instead, and every reparent keeps world pose.
        use_mounts=bool(mounts) and not instances
        if use_mounts:
            chassis.position=list(mounts.get('chassis',(0,0,0)));hull.position=list(mounts.get('hull',(0,0,0)))
        elif instances:
            position=role_instance_position(instances,'chassis')
            if position is not None:chassis.position=list(position)
            position=role_instance_position(instances,'hull')
            if position is not None:hull.position=list(position)
        groups={'chassis':chassis,'hull':hull}
        for number in range(2 if turret_mode=='multi' else 1):
            turret=scene.add_empty('炮塔转轴 '+str(number+1));turret.role='turret';turret.settings['rotation_pivot']={'axes':['Y'],'purpose':'turret'}
            gun=scene.add_empty('火炮俯仰 '+str(number+1));gun.role='gun';gun.settings['rotation_pivot']={'axes':['X'],'purpose':'gun'}
            turret.settings['weapon']={'control':'main' if number==0 else 'independent'};gun.settings['weapon']={'control':'main' if number==0 else 'independent'}
            muzzle=scene.add_empty('炮口标记 '+str(number+1));muzzle.role='muzzle'
            if use_mounts:
                turret.position=list(mounts.get('turret',(0,0,0)));gun.position=list(mounts.get('gun',(0,0,0)));muzzle.position=list(mounts.get('muzzle',mounts.get('gun',(0,0,0))))
            elif instances:
                position=role_instance_position(instances,'turret')
                if position is not None:turret.position=list(position)
                position=role_instance_position(instances,'gun')
                if position is not None:
                    gun.position=list(position);muzzle.position=list(position)
            scene.reparent(turret.uuid,hull.uuid,True);scene.reparent(gun.uuid,turret.uuid,True);scene.reparent(muzzle.uuid,gun.uuid,True)
            if number==0:groups.update(turret=turret,gun=gun)
        gun_instances=[item for item in instances if item.get('role')=='gun']
        gun_groups={}
        if turret_mode=='single' and len(gun_instances)>1:
            from .multibarrel import create_barrel_groups
            gun_groups=create_barrel_groups(scene,groups,gun_instances,imported)
        for node in imported:
            role=node.settings.get('assembly_role') or node.role
            if role in groups:
                target=gun_groups.get(node.settings.get('instance_id'),groups[role])
                node.role='mesh';scene.reparent(node.uuid,target.uuid,True)
        if scene.settings.get('wizard_pivots'):
            from .workflow_pivots import apply_workflow_pivots
            scene.settings['wizard_pivot_application']=apply_workflow_pivots(scene,groups)
    def refresh_native_preview(self):
        from .refresh_native_preview import refresh_native_preview
        from datetime import datetime
        if not self.scene.settings.get('native_parts'):raise ValueError('当前工程没有原生部件来源。')
        self.snapshot();sources=self.wizard_sources()
        result=refresh_native_preview(self.scene,sources,ROOT/'artifacts'/'preview_refresh'/datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        self.mark_dirty();self.refresh();self.viewport.frame_all()
        self.log.appendPlainText('原生预览更新：'+json.dumps(result,ensure_ascii=False))
        return result
    def import_component_library(self):
        from .component_library import ComponentLibraryDialog,import_part
        from datetime import datetime
        sources=self.wizard_sources();dialog=ComponentLibraryDialog(self,sources,initial_nation=self.vehicle['nation'].text())
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        sources=dialog.sources
        self.snapshot();cache=ROOT/'artifacts'/'component_library'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        try:
            for index,part in enumerate(dialog.selected_parts):
                for node in import_part(self.scene,sources,part,cache/str(index)):node.role='mesh'
        except Exception:self.undo();raise
        self.refresh();self.viewport.frame_all()
    def import_file(self,path=None,collision=False):
        if not path:path,_=QFileDialog.getOpenFileName(self,'导入模型','','模型 (*.obj *.zip *.model)')
        if not path:return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.snapshot()
            try:
                if str(path).lower().endswith('.model'):
                    from .native import import_static_model
                    nodes=import_static_model(self.scene,path)
                else:nodes=self.scene.import_zip(path) if str(path).lower().endswith('.zip') else self.scene.import_obj(path)
            except Exception:
                # Roll back a partial import so the scene never keeps half-loaded geometry.
                self.history and self.undo()
                raise
            if collision:
                for n in nodes:n.role='collision'
            self.mark_dirty();self.refresh();self.viewport.frame_all();self.log.appendPlainText(f'导入 {path}：{len(nodes)} 个对象。')
        finally:QApplication.restoreOverrideCursor()
    def save(self,save_as=False):
        path=str(self.project) if self.project and not save_as else ''
        model_project = self.scene.settings.get('workbench_category') in ('fixed_wing_external', 'ship_external')
        values = dict(self.scene.settings.get('vehicle', {})) if model_project else self.vehicle_values()
        if not path:
            from .vehicle_setup import filename_stem_from_display
            stem=filename_stem_from_display(values['display_name'])
            path,_=QFileDialog.getSaveFileName(self,'保存工程',str(ROOT/'projects'/(stem+'.wotproj')),'工坊工程 (*.wotproj)')
            if path:
                selected=Path(path)
                target=selected.with_name(stem+'.wotproj')
                path=str(target)
        if path:
            target=Path(path)
            if target.exists() and (self.project is None or target.resolve()!=self.project.resolve()):
                QMessageBox.warning(self,'工程名已存在',f'不会覆盖已有工程：{target.name}。请使用另一个坦克名或选择新文件名。')
                return
            self.scene.settings['vehicle']=values
            if not model_project:
                self.scene.settings['client']={'root':self.client_root.text(),'version':self.client_version.text(),'host':self.host_vehicle.currentText()}
            self.scene.save(path);self.project=target;self.dirty=False;self.update_title();self.log.appendPlainText('保存工程：'+path)
            return True
        return False
    def open_project(self,path=None):
        if not path:path,_=QFileDialog.getOpenFileName(self,'打开工程',str(ROOT/'projects'),'工坊工程 (*.wotproj *.json)')
        if path:
            self.scene=Scene.load(path);self.project=Path(path);self.history=[];self.future=[]
            values=self.scene.settings.get('vehicle',{})
            for key,entry in self.vehicle.items():
                if key in values:entry.setText(str(values[key]))
            client=self.scene.settings.get('client',{})
            if 'root' in client:self.client_root.setText(client['root'])
            if 'version' in client:self.client_version.setText(client['version'])
            self.host_vehicle.clear();self.host_vehicle.setEditText(client.get('host',''))
            self.sync_export_normal_rule(-1)
            self.dirty=False;self.refresh();self.update_title();self.viewport.frame_all()
            category = self.scene.settings.get('workbench_category')
            if 'ship' in self.scene.settings or category == 'ship_external':
                category = 'ship_external'
            elif 'fixed_wing' in self.scene.settings or self.scene.settings.get('workflow', {}).get('aircraft_type') == 'fixed_wing':
                category = 'fixed_wing_external'
            elif 'helicopter' in self.scene.settings or 'z10me_ground' in self.scene.settings:
                category = 'helicopter_external'
            from .workbench import normalize_workbench
            if category != 'helicopter_external':
                origin = {'tank_component': 'combine', 'tank_external': 'obj'}.get(category)
                if origin is None:
                    origin = self.scene.settings.get('workflow', {}).get('source')
                if origin is None and self.scene.settings.get('external_model_import'):
                    origin = 'obj'
                if origin:
                    self.scene.settings.setdefault('model_source', origin)
            category = normalize_workbench(category)
            if category not in ('tank', 'helicopter_external', 'fixed_wing_external', 'ship_external'):
                category = 'tank'
            self.enter_workbench(category, editing=True)
    def rig_mark_v(self):
        from .presets import rig
        self.snapshot();report=rig(self.scene);self.rig_state=report
        self.log.appendPlainText(json.dumps(report,ensure_ascii=False,indent=2))
        self.refresh();self.viewport.frame_all()
        self.tabs.setCurrentIndex(1)
        QMessageBox.information(self,'快速装配完成',f"{len(report['stations'])} 个炮塔站：底盘{report['chassis_parts']}件、车体{report['hull_parts']}件、机枪{report['mg_parts']}件。\n炮塔/炮耳/炮口已建Empty，参数为缺省值，请用武器面板核对射界与炮口位置。")
    def export_obj(self):
        path,_=QFileDialog.getSaveFileName(self,'导出装配OBJ','','OBJ (*.obj)')
        if path:self.scene.export_obj(path);self.log.appendPlainText('导出装配 OBJ：'+path)
    def mode(self,value):self.viewport.mode=value;self.viewport.update()
    def wire(self):self.viewport.wire=not self.viewport.wire;self.viewport.update()
    def ortho(self):self.viewport.ortho=not self.viewport.ortho;self.viewport.update()
    def angle(self,yaw,pitch):self.viewport.yaw=yaw;self.viewport.pitch=pitch;self.viewport.update()
    def validate(self):
        issues=[];tri=0
        for n in self.scene.nodes.values():
            try:
                m=self.scene.world_matrix(n.uuid)
                if not np.isfinite(m).all():issues.append(n.name+': 非有限变换')
            except Exception as e:issues.append(n.name+': '+str(e))
            if n.mesh_id:
                mesh=self.scene.meshes[n.mesh_id];tri+=len(mesh.indices)
                if mesh.indices.size and (mesh.indices.min()<0 or mesh.indices.max()>=len(mesh.positions)):issues.append(n.name+': 索引越界')
                if not np.isfinite(mesh.positions).all():issues.append(n.name+': 非有限顶点')
        self.log.appendPlainText(f'工程检查：{len(self.scene.nodes)} 对象，{tri:,} 三角形，{len(issues)} 项问题。\n'+'\n'.join(issues))
        QMessageBox.information(self,'工程结构检查', '\n'.join(issues) if issues else f'结构检查通过：{tri:,} 三角形。\n此检查不代表游戏加载或渲染验收。')
    def inspect_havok(self):
        from .havok import inspect
        path,_=QFileDialog.getOpenFileName(self,'选择 Havok 文件','','Havok (*.havok);;所有文件 (*)')
        if not path:return
        report=inspect(path);self.log.appendPlainText(json.dumps(report,ensure_ascii=False,indent=2))
        types=len(report['type_histogram'])
        QMessageBox.information(self,'Havok 只读检查',f"SDK {report['sdk_version']}\n段：{', '.join(report['tag0_sections'])}\nITEM 条目 {report['item_entries']}（非零 {report['nonzero_entries']}），类型 {types} 种\nDATA {report['data_bytes']} 字节\n\n只读：不解释碰撞几何，不生成 Havok。")
    def havok_status(self):QMessageBox.information(self,'OBJ → Havok','SDK20200200 完整碰撞链路已接入：逐面装甲与模块绑定 → 四组件局部坐标 → collision / physics / trigger → 根图压缩与独立读回 → 合入现有车辆单包。\n先绑定完整三分支物理输入。输入清单绑定当前局部几何哈希；几何改变后需要重建凸分解。导出只写新文件，实机结果单独验收。')
    def bind_collision_geometry_recipe(self):
        path,_=QFileDialog.getOpenFileName(self,'绑定四组件完整物理输入清单','','物理输入清单 (*.json)')
        if not path:return
        recipe=json.loads(Path(path).read_text(encoding='utf-8-sig'))
        if recipe.get('schema')!='workshop.complete_collision_geometry.v1' or set(recipe.get('components',{}))!={'hull','chassis','turret','gun'}:
            raise ValueError('请选择包含四个主组件的完整三分支物理输入清单。')
        self.snapshot();self.scene.settings['collision_geometry_recipe']=str(Path(path).resolve());self.mark_dirty()
        self.log.appendPlainText('已绑定完整物理输入：'+path+'；导出时核对每个局部网格与Havok哈希。')
    def export_collision_havok(self):
        from .collision_workflow import export_collision_package
        base,_=QFileDialog.getOpenFileName(self,'选择要修补的现有车辆完整包','','车辆包 (*.wotmod)')
        if not base:return
        recipe=self.scene.settings.get('collision_geometry_recipe')
        if not recipe:
            recipe,_=QFileDialog.getOpenFileName(self,'选择四组件完整物理输入清单','','物理输入清单 (*.json)')
            if not recipe:return
        output,_=QFileDialog.getSaveFileName(self,'导出新的完整车辆单包（不写入客户端）',Path(base).name,'车辆包 (*.wotmod)')
        if not output:return
        if not output.lower().endswith('.wotmod'):output+='.wotmod'
        diagnostic=Path(output).with_suffix('.collision.json')
        if diagnostic.exists():raise ValueError('诊断文件已存在，请使用新输出名称。')
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            sources=self.wizard_sources()
            with sources.batch():report=export_collision_package(self.scene,sources,base,output,geometry_recipe=recipe)
            diagnostic.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        finally:QApplication.restoreOverrideCursor()
        self.log.appendPlainText(json.dumps(report,ensure_ascii=False,indent=2))
        ready=report.get('installation',{}).get('ready',False)
        QMessageBox.information(self,'碰撞单包已生成','输出：'+output+'\n四组件三分支已核验；原包、水上脚本与当前工程保持。\n'+('安装时用此文件替换原同车包，旧包先备份移出 mods。' if ready else '兼容报告中仍有重名资源；安装前按报告完成整合。')+'\n实机接地、顶推、受击结果独立记录。')
    def capabilities(self):QMessageBox.information(self,'当前能力','已实现：OBJ/ZIP、静态WoT模型读取、对象层级、移动轴、Empty、动作预览、工程保存、OBJ导出。\n材质支持AM/normal/GMM/AO，视口光照BRDF尚待WoT对照。\n可生成宿主克隆包和单主炮塔四组件场景绑定候选。\n碰撞OBJ可经完整物理输入重建三分支并合入同车单包；任意SDK编码、动态履带及其他车型实机验收仍按各自状态。')
    def package_browser(self):
        from .packages import inspect_package,extract_package
        from PySide6.QtWidgets import QDialog
        path,_=QFileDialog.getOpenFileName(self,'读取游戏包','','游戏包 (*.pkg *.wotmod *.zip)')
        if not path:return
        entries=inspect_package(path)
        dialog=QDialog(self);dialog.setWindowTitle('原包资源浏览');dialog.resize(950,650)
        layout=QVBoxLayout(dialog);search=QLineEdit();search.setPlaceholderText('筛选车辆名称或资源路径');layout.addWidget(search)
        tree=QTreeWidget();tree.setHeaderLabels(['包内路径','字节']);tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection);layout.addWidget(tree)
        for entry in entries:
            if not entry['directory']:tree.addTopLevelItem(QTreeWidgetItem([entry['name'],str(entry['size'])]))
        tree.setColumnWidth(0,720)
        def filter_items(text):
            for k in range(tree.topLevelItemCount()):
                item=tree.topLevelItem(k);item.setHidden(text.casefold() not in item.text(0).casefold())
        search.textChanged.connect(filter_items)
        button=QPushButton('导出所选资源到空目录');layout.addWidget(button)
        def extract():
            names=[i.text(0) for i in tree.selectedItems()]
            if not names:raise ValueError('先选择包内资源。')
            out=QFileDialog.getExistingDirectory(dialog,'选择空输出目录')
            if out:
                count=extract_package(path,out,names);self.log.appendPlainText(f'解包 {count} 项到 {out}')
                QMessageBox.information(dialog,'解包完成',f'已导出 {count} 项。')
        button.clicked.connect(lambda:self.guard(extract));dialog.exec()
    def export_candidate(self):
        from .exporter import export_scene_candidate
        base=QFileDialog.getExistingDirectory(self,'选择导出父目录（将创建新候选目录）')
        if not base:return
        name,ok=QInputDialog.getText(self,'静态资源候选','ASCII资源名称',text='Mark_V_Candidate')
        if not ok:return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result=export_scene_candidate(self.scene,Path(base)/name,name)
            from .delivery import verify_installable_package
            checked=verify_installable_package(result['package']['path']) if result['package'] else None
            self.log.appendPlainText(json.dumps({**result['package'],'package_check':checked},ensure_ascii=False,indent=2))
            QMessageBox.information(self,'候选已导出',f"已导出 {len(result['objects'])} 个静态部件。\n包：{result['package']['path']}\n中间物：{Path(base)/name/'staging'}；清单：{Path(base)/name/'candidate_manifest.json'}\n成员全部位于res/，根上有meta.xml。\n无车辆注册、多武器运行控制与完整WoT材质，详见candidate_manifest.json。")
        finally:QApplication.restoreOverrideCursor()
    def export_scripts(self):
        from .exporter import export_sidecar
        source=QFileDialog.getExistingDirectory(self,'选择版本目录内容（如 scripts 子目录的父目录）')
        if not source:return
        output=QFileDialog.getExistingDirectory(self,'选择发布父目录')
        if not output:return
        version,ok=QInputDialog.getText(self,'目标游戏版本','res_mods 版本目录',text='2.3.1.2')
        if not ok:return
        result=export_sidecar(source,output,version);self.log.appendPlainText(json.dumps(result,ensure_ascii=False,indent=2))
        QMessageBox.information(self,'散件导出完成','已复制并校验Python2.7字节码标识。字节码标识检查不等于游戏运行验证。')
    def package_staging(self):
        from .exporter import pack_wotmod
        from .delivery import INSTALL_HINT,verify_installable_package
        staging=QFileDialog.getExistingDirectory(self,'选择资源目录（res目录或其父目录）')
        if not staging:return
        path,_=QFileDialog.getSaveFileName(self,'保存wotmod','','WoT模组 (*.wotmod)')
        if not path:return
        result=pack_wotmod(staging,path);details=verify_installable_package(path)
        self.log.appendPlainText(json.dumps({**result,'package_check':details},ensure_ascii=False,indent=2))
        QMessageBox.information(self,'打包完成',INSTALL_HINT+str(Path(path).resolve())+'\nZIP_STORED包已读回CRC验证；成员全部位于res/，根上有meta.xml，无ZIP64本地头。资源目录必须自行包含完整车辆注册数据。')

def main():
    configure_gl();app=QApplication(sys.argv);app.setStyle('Fusion')
    app.setStyleSheet('''
QMainWindow,QWidget { background:#24282e; color:#dde2e9; }
QLineEdit,QDoubleSpinBox,QComboBox,QTreeWidget,QPlainTextEdit { background:#191d23; color:#e5e9ef; }
QPushButton { padding:6px; background:#39434f; border:1px solid #526171; border-radius:3px; }
QPushButton:hover { background:#456782; }
QPushButton:checked { background:#2878a5; border-color:#79c3e8; }
QToolBar#workbench_bar { spacing:4px; padding:5px; background:#1b2026; border-bottom:1px solid #526171; }
QLabel#workbench_heading { font-size:30px; font-weight:600; color:#f0f4f8; }
QLabel#workbench_intro { font-size:15px; color:#aebbc8; }
QFrame#workbench_card { background:#2d353e; border:1px solid #4d5b68; border-radius:5px; min-height:220px; }
QLabel#workbench_card_title { font-size:19px; font-weight:600; color:#f0f4f8; }
QLabel#workbench_card_subtitle { color:#c0cad4; }
QLabel#workbench_card_steps { color:#82c7e8; line-height:1.4; }
QLabel#workbench_note { color:#8d9aa7; }
QMenu::item:selected { background:#456782; }
QTreeWidget::item:selected { background:#365e81; }
''')
    initialize_language()
    install_qt_standard_translations(app)
    w=Window()
    w.ensure_prerequisites()
    w.show()
    if '--project' not in sys.argv:
        w.enter_home()
    if '--sample' in sys.argv:QTimer.singleShot(250,lambda:w.guard(lambda:w.import_file(str(SAMPLE))))
    if '--project' in sys.argv:
        index=sys.argv.index('--project')
        project_path=sys.argv[index+1] if index+1<len(sys.argv) else ''
        # Bind the path now: later argument parsing reuses the ``index`` name.
        if project_path:QTimer.singleShot(250,lambda path=project_path:w.guard(lambda:w.open_project(path)))
    if '--tank-section' in sys.argv:
        index=sys.argv.index('--tank-section')
        section=sys.argv[index+1] if index+1<len(sys.argv) else 'internal'
        steps={'model':0,'weapons':1,'mobility':2,'armor':3,'internal':4,'vehicle':5,'review':6}
        target=int(section) if section.isdigit() else steps.get(section,4)
        def open_tank_section():
            if not w.scene.nodes:
                raise ValueError('先打开坦克工程。')
            if w.workbench_category!='tank':w.enter_workbench('tank',editing=True)
            return w.select_workbench_step(target)
        QTimer.singleShot(1400,lambda:w.guard(open_tank_section))
    if '--sail-preview' in sys.argv:
        QTimer.singleShot(1600, lambda: w.guard(w.open_sail_preview))
    if '--ship-section' in sys.argv:
        ship_index = sys.argv.index('--ship-section')
        ship_section = sys.argv[ship_index+1] if ship_index+1 < len(sys.argv) else 'model'
        ship_steps = {'model':0, 'water':1, 'weapons':2, 'armor':3, 'modules':4, 'review':5}
        def open_ship_section():
            if w.workbench_category != 'ship_external':
                raise ValueError('先打开船舶工程。')
            return w.select_workbench_step(ship_steps.get(ship_section, 0))
        QTimer.singleShot(1400, lambda: w.guard(open_ship_section))
    if '--helicopter-section' in sys.argv:
        section_index = sys.argv.index('--helicopter-section')
        section_name = sys.argv[section_index + 1] if section_index + 1 < len(sys.argv) else 'rotors'
        def open_helicopter_section():
            from .helicopter_editor import run_helicopter_editor
            if not w.scene.nodes:
                raise ValueError('先打开直升机工程。')
            w.enter_workbench('helicopter_external', editing=True)
            return run_helicopter_editor(w, section_name)
        QTimer.singleShot(1200, lambda: w.guard(open_helicopter_section))
    if '--fixed-wing-gear-test' in sys.argv:
        QTimer.singleShot(1200, lambda: w.guard(lambda: w.open_fixed_wing_gear_test(auto_play='--gear-auto' in sys.argv)))
    if '--fixed-wing-roll-test' in sys.argv:
        QTimer.singleShot(1200, lambda: w.guard(lambda: w.open_fixed_wing_roll_test(auto_play='--roll-auto' in sys.argv)))
    if '--smoke' in sys.argv:
        def capture():
            out=ROOT/'artifacts';out.mkdir(exist_ok=True);w.grab().save(str(out/'workbench.png'));app.quit()
        QTimer.singleShot(10000,capture)
    return app.exec()

if __name__=='__main__':sys.exit(main())
