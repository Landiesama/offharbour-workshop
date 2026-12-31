"""Open the Workshop and land on step 8 (armor / Havok) for one project."""
import sys
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from tank_workshop.viewport import configure_gl
from tank_workshop.app import Window
from tank_workshop import design_workflow


def main():
    project = Path(sys.argv[1]).resolve()
    configure_gl()
    app = QApplication(sys.argv[:1])
    app.setStyle('Fusion')
    app.setStyleSheet('QMainWindow,QWidget{background:#24282e;color:#dde2e9} '
                      'QLineEdit,QDoubleSpinBox,QComboBox,QTreeWidget,QPlainTextEdit{background:#191d23;color:#e5e9ef} '
                      'QPushButton{padding:6px;background:#39434f} '
                      'QMenu::item:selected{background:#456782} QTreeWidget::item:selected{background:#365e81}')
    window = Window()
    window.show()
    window.open_project(str(project))
    window.enter_workbench(window.scene.settings.get('workbench_category') or 'tank_component')

    def stage():
        try:
            design_workflow.run_armor_stage(window, show_intro='--intro' in sys.argv)
        except Exception as exc:
            print('[havok-editor] %r' % (exc,))

    QTimer.singleShot(1200, stage)
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
