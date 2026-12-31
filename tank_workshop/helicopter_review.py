"""Helicopter profile review and explicit Z10 candidate export."""
from pathlib import Path
import tempfile
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QFileDialog, QMessageBox
from .helicopter_config import default_config, validate_config


def run_helicopter_review(parent):
    config = validate_config(default_config(parent.scene), parent.scene)
    dialog = QDialog(parent)
    dialog.setObjectName('helicopter_review')
    dialog.setWindowTitle('直升机检查与导出')
    dialog.resize(680, 460)
    layout = QVBoxLayout(dialog)
    lines = ['直升机专属配置']
    for key, label in (('main_rotor', '主旋翼'), ('tail_rotor', '尾桨')):
        rotor = config[key]
        node = parent.scene.nodes.get(rotor.get('node_id'))
        lines.append('%s：%s；%s 轴；%g 转/秒' % (label, node.name if node else '待绑定', rotor['axis'], rotor['speed_rps']))
    flight = config['flight']
    lines.extend(['yaw：%g °/s' % flight['yaw_rate_deg_s'],
                  'pitch：%g °/s，极限 ±%g °' % (flight['pitch_rate_deg_s'], flight['pitch_limit_deg']),
                  'roll：%g °/s，极限 ±%g °' % (flight['roll_rate_deg_s'], flight['roll_limit_deg']),
                  '工程保存包含旋翼绑定、轴心和飞行控制参数。',
                  'Z10 候选导出包含配置后的旋翼与飞行运行脚本；游戏内表现仍需实测。'])
    label = QLabel('\n\n'.join(lines)); label.setWordWrap(True); layout.addWidget(label)
    save = QPushButton('保存当前工程'); save.clicked.connect(lambda: parent.guard(parent.save)); layout.addWidget(save)
    export = QPushButton('导出 Z10 飞行候选包')
    vehicle = parent.scene.settings.get('vehicle', {})
    is_z10 = vehicle.get('name') == 'Ch_Z10ME'
    export.setEnabled(is_z10)
    if not is_z10:
        export.setToolTip('此导出器使用 Z10 的载具注册和运行时识别；当前工程可保存，其他载具导出需配置对应构建器。')
    def build():
        folder = QFileDialog.getExistingDirectory(dialog, '选择新的候选包输出目录')
        if not folder:
            return
        import datetime
        output = Path(folder) / ('helicopter_' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        client = parent.client_root.text().strip() or parent.scene.settings.get('client', {}).get('root')
        if not client:
            raise ValueError('先设置客户端目录，用于读取 Z10 基础资源。')
        from .z10me_build import build as build_z10
        from .helicopter_config import apply_config
        from copy import deepcopy
        candidate = deepcopy(parent.scene)
        apply_config(candidate, config)
        with tempfile.TemporaryDirectory(prefix='helicopter_export_') as scratch:
            path = Path(scratch) / 'candidate.wotproj'
            candidate.save(path)
            package = build_z10(path, output, client)
        parent.log.appendPlainText('直升机候选包：' + str(package))
        QMessageBox.information(dialog, '候选包已导出', str(package))
    export.clicked.connect(lambda: parent.guard(build)); layout.addWidget(export)
    close = QPushButton('返回直升机工作台'); close.clicked.connect(dialog.accept); layout.addWidget(close)
    return dialog.exec()
