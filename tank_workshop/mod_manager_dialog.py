"""Inspect installed Workshop combinations and rebuild selected vehicle packages."""
from pathlib import Path
import tempfile
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication,QComboBox,QDialog,QHBoxLayout,QLabel,
    QListWidget,QListWidgetItem,QPlainTextEdit,QPushButton,QVBoxLayout,QMessageBox)
from . import mod_manager


class ModManagerDialog(QDialog):
    def __init__(self,mods_dir,parent=None):
        super().__init__(parent)
        self.mods_dir=Path(mods_dir).resolve()
        self.changed=False;self.plan=None;self.rows=[];self._temporary=[]
        self.setWindowTitle('管理已有模组 · 拆分组合 / 卸载车包')
        self.resize(780,600)
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel('模组目录：'+str(self.mods_dir)))
        layout.addWidget(QLabel('选择组合包，勾选要保留的车包。先预览重建，关闭客户端后应用；原包自动备份。'))
        self.packages=QComboBox();self.packages.setObjectName('managed_package_selector');layout.addWidget(self.packages)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        self.components=QListWidget();self.components.setObjectName('retained_mod_components');layout.addWidget(self.components)
        self.output=QPlainTextEdit();self.output.setReadOnly(True);layout.addWidget(self.output)
        actions=QHBoxLayout();layout.addLayout(actions)
        self.refresh_button=QPushButton('刷新目录');actions.addWidget(self.refresh_button)
        self.preview_button=QPushButton('预览重建');actions.addWidget(self.preview_button)
        self.apply_button=QPushButton('应用卸载并备份原包');self.apply_button.setEnabled(False);actions.addWidget(self.apply_button)
        close=QPushButton('关闭');actions.addWidget(close)
        close.clicked.connect(self.accept)
        self.refresh_button.clicked.connect(self.refresh)
        self.packages.currentIndexChanged.connect(self.select_package)
        self.components.itemChanged.connect(self.invalidate)
        self.preview_button.clicked.connect(self.preview)
        self.apply_button.clicked.connect(self.apply)
        self.refresh()

    def invalidate(self,*args):
        self.plan=None;self.apply_button.setEnabled(False)

    def refresh(self):
        self.invalidate()
        self.packages.blockSignals(True);self.packages.clear()
        try:
            self.rows=mod_manager.list_managed_packages(self.mods_dir)
            for row in self.rows:self.packages.addItem(Path(row['path']).name)
        except Exception as error:
            self.rows=[];self.output.setPlainText(str(error))
        self.packages.blockSignals(False)
        self.select_package(self.packages.currentIndex())

    def select_package(self,index):
        self.invalidate();self.components.clear()
        if index<0 or index>=len(self.rows):
            self.status.setText('目录中没有可识别的工坊水印包。');self.preview_button.setEnabled(False);return
        row=self.rows[index]
        manageable=row.get('manageable',False)
        self.preview_button.setEnabled(manageable)
        self.status.setText('取消勾选要卸载的车包；TAP 和共享依赖由重建器保留。' if manageable else str(row.get('reason') or '缺少拆分来源，先补齐来源记录。'))
        self.components.blockSignals(True)
        for name in row.get('components',[]):
            if isinstance(name,dict):name=name.get('name',str(name))
            item=QListWidgetItem(str(name));item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked);self.components.addItem(item)
        self.components.blockSignals(False)

    def preview(self):
        self.invalidate()
        index=self.packages.currentIndex()
        if index<0:return
        keep=[self.components.item(i).text() for i in range(self.components.count())
              if self.components.item(i).checkState()==Qt.CheckState.Checked]
        if len(keep)==self.components.count():
            self.output.setPlainText('先取消勾选至少一个要卸载的车包。');return
        if not keep:
            self.output.setPlainText('保留至少一个车包。完整停用组合包请使用客户端模组目录管理。');return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            temporary=tempfile.TemporaryDirectory(prefix='tw_mod_removal_');self._temporary.append(temporary)
            self.plan=mod_manager.prepare_removal(self.rows[index]['path'],keep,Path(temporary.name))
            output=self.plan.get('output') or self.plan.get('path')
            affected=self.plan.get('affected_packages') or self.plan.get('superseded_packages') or []
            affected_text='\n将备份停用：\n'+'\n'.join(str(item) for item in affected) if affected else ''
            self.output.setPlainText('保留：'+'、'.join(keep)+'\n卸载：'+'、'.join(self.plan.get('removed',[]))+
                '\n预览文件：'+str(output)+affected_text+'\n点击应用后备份原包并安装重建组合。'+
                '\n'+'\n'.join(self.plan.get('warnings',[])))
            self.apply_button.setEnabled(True)
        except Exception as error:
            self.output.setPlainText('重建未完成：'+str(error));self.plan=None
        finally:QApplication.restoreOverrideCursor()

    def apply(self):
        if not self.plan:return
        confirmation=QMessageBox.question(self,'确认部分卸载',
            '保留：'+'、'.join(self.plan.get('kept',[]))+'\n卸载：'+'、'.join(self.plan.get('removed',[]))+
            '\n原包将先备份。确认客户端已关闭后应用？',
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if confirmation!=QMessageBox.StandardButton.Yes:return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result=mod_manager.apply_removal(self.plan,self.mods_dir)
            self.changed=True
            if isinstance(result,dict):
                message='部分卸载已应用。\n'+'\n'.join(str(key)+'：'+str(value) for key,value in result.items())
            else:message='部分卸载已应用。\n'+str(result)
            self.output.setPlainText(message)
            self.refresh()
        except Exception as error:
            QMessageBox.critical(self,'部分卸载未完成',str(error))
        finally:QApplication.restoreOverrideCursor()

    def done(self,result):
        for temporary in self._temporary:temporary.cleanup()
        super().done(result)
