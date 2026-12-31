"""Generated catalogue and Qt-boundary translation across the whole main shell."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QComboBox, QDialogButtonBox, QDockWidget,
    QFormLayout, QGroupBox, QLabel, QLineEdit, QListWidget, QMenu,
    QPlainTextEdit, QPushButton, QStatusBar, QTabWidget, QTableWidget,
    QTreeWidget, QWidget,
)

from tank_workshop import i18n
from tank_workshop.app import Window
from tank_workshop.qt_i18n import _translate_filter

CJK = re.compile('[\u4e00-\u9fff]')
CATALOG_PATH = Path(__file__).resolve().parent.parent / 'tank_workshop' / 'translations.json'


class TranslationRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        i18n.set_language('zh_CN')
        self.addCleanup(i18n.set_language, 'zh_CN')
        self.addCleanup(i18n._TRANSLATION_CACHE.clear)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.environment = patch.dict(os.environ, {'WOT_WORKSHOP_CONFIG_DIR': self.directory.name})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        i18n._TRANSLATION_CACHE.clear()

    def window(self):
        refresh = patch.object(Window, 'refresh_client_inventory', lambda self: None)
        refresh.start()
        self.addCleanup(refresh.stop)
        window = Window()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        window.force_close = True
        window.enter_home()
        return window

    def test_catalog_covers_strings_and_templates_without_chinese_leftovers(self):
        data = json.loads(CATALOG_PATH.read_text(encoding='utf-8'))
        strings = data['strings']
        templates = data['templates']
        self.assertGreater(len(strings), 2000)
        self.assertGreater(len(templates), 100)
        for source, values in strings.items():
            self.assertEqual(set(values), {'en', 'ru', 'fr'}, source)
            for target in values.values():
                self.assertTrue(target and target.strip(), source)
                self.assertFalse(CJK.search(target), (source, target))
        for template in templates:
            count = len(template['segments']) - 1
            for language in ('en', 'ru', 'fr'):
                target = template['translations'][language]
                self.assertEqual(set(re.findall(r'\{(\d+)\}', target)),
                                 {str(index) for index in range(count)}, template['segments'])
                self.assertFalse(CJK.search(target), (template['segments'], target))

    def test_widget_boundaries_translate_labels_buttons_menus_and_items(self):
        i18n.set_language('en')
        label = QLabel('炮塔与火炮')
        self.assertEqual(label.text(), 'Turret & Gun')
        button = QPushButton('保存')
        self.assertEqual(button.text(), 'Save')
        group = QGroupBox('内部模块')
        self.assertEqual(group.title(), 'Internal Modules')
        menu = QMenu('文件')
        self.assertEqual(menu.title(), 'File')
        combo = QComboBox()
        combo.addItems(['完整材质', '法线方向', '粗糙度', 'AO'])
        self.assertEqual([combo.itemText(i) for i in range(combo.count())],
                         ['Complete Material', 'Normal Direction', 'Roughness', 'AO'])
        form_host = QWidget()
        form = QFormLayout(form_host)
        form.addRow('客户端版本', QLabel('x'))
        self.assertIn('Client version', [label.text() for label in form_host.findChildren(QLabel)])
        tree = QTreeWidget()
        tree.setHeaderLabels(['组件 / 零件', '类型'])
        self.assertEqual(tree.headerItem().text(0), 'Components / Parts')
        self.assertEqual(tree.headerItem().text(1), 'Type')
        listing = QListWidget()
        listing.addItem('车体')
        self.assertEqual(listing.item(0).text(), 'Hull')
        table = QTableWidget(1, 1)
        table.setHorizontalHeaderLabels(['侧别'])
        self.assertEqual(table.horizontalHeaderItem(0).text(), 'Side')
        i18n.set_language('ru')
        self.assertEqual(QLabel('侧别').text(), 'Сторона')
        i18n.set_language('en')
        status = QStatusBar()
        status.showMessage('前置模组：已就绪')
        self.assertEqual(status.currentMessage(), 'Prerequisites: ready')
        log = QPlainTextEdit()
        log.appendPlainText('前置模组：已就绪')
        self.assertEqual(log.toPlainText(), 'Prerequisites: ready')
        box = QDialogButtonBox()
        custom = box.addButton('关闭预览', QDialogButtonBox.ButtonRole.RejectRole)
        self.assertEqual(custom.text(), 'Close Preview')
        self.assertEqual(_translate_filter('工坊工程 (*.wotproj)'), 'Workshop projects (*.wotproj)')

    def test_runtime_template_translation(self):
        data = json.loads(CATALOG_PATH.read_text(encoding='utf-8'))
        template = data['templates'][0]
        segments = template['segments']
        markers = ['VAL%d' % index for index in range(len(segments) - 1)]
        source = segments[0] + ''.join(marker + segment for marker, segment in zip(markers, segments[1:]))
        for language in ('en', 'ru', 'fr'):
            i18n.set_language(language)
            expected = template['translations'][language]
            for index, marker in enumerate(markers):
                expected = expected.replace('{%d}' % index, marker)
            self.assertEqual(i18n.translate_text(source), expected)

    def test_phrase_fallback_for_composite_labels(self):
        i18n.set_language('en')
        self.assertEqual(i18n.translate_text('炮塔 火炮'), 'Turret Gun')
        i18n.set_language('ru')
        result = i18n.translate_text('炮塔 火炮')
        self.assertNotIn('炮塔', result)
        self.assertNotIn('火炮', result)

    def test_main_window_has_no_untranslated_chinese_text(self):
        for language in ('en', 'ru', 'fr'):
            with self.subTest(language=language):
                i18n.set_language(language)
                i18n._TRANSLATION_CACHE.clear()
                window = self.window()
                texts = []
                for widget in window.findChildren(QWidget):
                    if isinstance(widget, QLabel):
                        texts.append(widget.text())
                    if isinstance(widget, QAbstractButton):
                        texts.append(widget.text())
                    if isinstance(widget, QGroupBox):
                        texts.append(widget.title())
                    if isinstance(widget, QTabWidget):
                        texts.extend(widget.tabText(i) for i in range(widget.count()))
                    if isinstance(widget, QDockWidget):
                        texts.append(widget.windowTitle())
                    if isinstance(widget, QLineEdit):
                        texts.append(widget.placeholderText())
                    if isinstance(widget, QComboBox):
                        texts.extend(widget.itemText(i) for i in range(widget.count()))
                    if isinstance(widget, QTreeWidget):
                        header = widget.headerItem()
                        texts.extend(header.text(i) for i in range(widget.columnCount()))
                    if isinstance(widget, QListWidget):
                        texts.extend(widget.item(i).text() for i in range(widget.count()))
                    if isinstance(widget, QPlainTextEdit):
                        texts.append(widget.toPlainText())
                for action in window.findChildren(QAction):
                    texts.append(action.text())
                    texts.append(action.toolTip())
                texts.append(window.windowTitle())
                leftovers = sorted({text for text in texts if text and CJK.search(text)})
                self.assertEqual(leftovers, [], language)


if __name__ == '__main__':
    unittest.main()
