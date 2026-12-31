"""Translate text at Qt API boundaries.

Most workshop code creates widgets with Chinese literals.  Patching the Python
entry points of the Qt widget classes lets those literals flow through the
translation catalogue without touching any business logic or data values.
The patch is idempotent and only translates display strings; stored project
data, file paths and model values are never rewritten.
"""
from __future__ import annotations

from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractSpinBox, QCheckBox, QComboBox, QCommandLinkButton, QDialogButtonBox,
    QDockWidget, QFileDialog, QFormLayout, QGroupBox, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMenuBar, QMessageBox,
    QPlainTextEdit, QPushButton, QRadioButton, QSpinBox, QDoubleSpinBox, QStatusBar, QTabWidget,
    QTableWidget, QTableWidgetItem, QToolButton, QTreeWidget, QTreeWidgetItem,
    QWidget,
)

from . import i18n

_INSTALLED = False


def _t(value, phrases=True):
    if isinstance(value, str) and value:
        return i18n.translate_text(value, phrases=phrases)
    return value


def _te(value):
    return _t(value, phrases=False)


def _all_strings(args, phrases=True):
    return tuple(_t(value, phrases) if isinstance(value, str) else value for value in args)


def _kwargs(kwargs, keys, phrases=True):
    for key in keys:
        if key in kwargs and isinstance(kwargs[key], str):
            kwargs[key] = _t(kwargs[key], phrases)
    return kwargs


def _translate_filter(value):
    if not isinstance(value, str) or not value:
        return value
    parts = []
    for part in value.split(';;'):
        if '(' in part and part.rstrip().endswith(')'):
            head, rest = part.split('(', 1)
            parts.append(_t(head.strip()) + ' (' + rest)
        else:
            parts.append(_t(part))
    return ';;'.join(parts)


def _patch(cls, name, wrapper):
    setattr(cls, name, wrapper(getattr(cls, name)))


def _constructor_all(original, keyword_names=()):
    def wrapper(self, *args, **kwargs):
        kwargs = _kwargs(kwargs, keyword_names)
        return original(self, *_all_strings(args), **kwargs)
    return wrapper


def _static_strings(original, positions, keyword_names=()):
    def wrapper(*args, **kwargs):
        args = list(args)
        for position in positions:
            if position < len(args) and isinstance(args[position], str):
                args[position] = _t(args[position])
        kwargs = _kwargs(kwargs, keyword_names)
        return original(*args, **kwargs)
    return wrapper


def _translate_item_constructor(original):
    def wrapper(self, *args, **kwargs):
        result = []
        for value in args:
            if isinstance(value, str):
                result.append(_t(value))
            elif isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
                result.append([_t(item) for item in value])
            else:
                result.append(value)
        return original(self, *result)
    return wrapper


def _button_constructor(original):
    def wrapper(self, *args, **kwargs):
        return original(self, *_all_strings(args), **_kwargs(kwargs, ('text', 'description')))
    return wrapper


def _install_widgets():
    # Labels, groups, windows, tooltips.
    _patch(QLabel, '__init__', _constructor_all)
    _patch(QLabel, 'setText', lambda original: lambda self, text: original(self, _t(text)))
    _patch(QWidget, 'setWindowTitle',
           lambda original: lambda self, title: original(self, _te(title)))
    _patch(QWidget, 'setToolTip',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QWidget, 'setWhatsThis',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QWidget, 'setStatusTip',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QGroupBox, '__init__', _constructor_all)
    _patch(QGroupBox, 'setTitle',
           lambda original: lambda self, title: original(self, _t(title)))

    # Buttons.
    _patch(QAbstractButton, 'setText',
           lambda original: lambda self, text: original(self, _t(text)))
    for cls in (QPushButton, QCheckBox, QRadioButton, QToolButton, QCommandLinkButton):
        _patch(cls, '__init__', _button_constructor)

    # Actions and menus.
    _patch(QAction, '__init__', _constructor_all)
    _patch(QAction, 'setText', lambda original: lambda self, text: original(self, _t(text)))
    _patch(QAction, 'setIconText',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QAction, 'setToolTip',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QAction, 'setStatusTip',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QAction, 'setWhatsThis',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QMenu, '__init__', _constructor_all)
    _patch(QMenu, 'setTitle', lambda original: lambda self, title: original(self, _t(title)))
    _patch(QMenu, 'addAction', _menu_add_action)
    _patch(QMenu, 'addMenu', _menu_add_menu)
    _patch(QMenuBar, 'addMenu', _menu_add_menu)

    # Form labels and tabs/docks.
    _patch(QFormLayout, 'addRow', _form_add_row)
    _patch(QTabWidget, 'addTab', _tab_add)
    _patch(QTabWidget, 'insertTab', _tab_insert)
    _patch(QTabWidget, 'setTabText', _tab_set_text)
    _patch(QDockWidget, '__init__', _constructor_all)
    _patch(QMainWindow, 'addToolBar',
           lambda original: lambda self, *args: original(self, *_all_strings(args)))

    # Lists, trees, tables and comboboxes (display values only; no phrase fallback
    # so user object names and filenames stay untouched).
    _patch(QComboBox, 'addItem', _combo_add_item)
    _patch(QComboBox, 'addItems', _combo_add_items)
    _patch(QComboBox, 'insertItem', _combo_insert_item)
    _patch(QComboBox, 'insertItems', _combo_insert_items)
    _patch(QComboBox, 'setItemText', _combo_set_item_text)
    _patch(QListWidget, 'addItem', _list_add_item)
    _patch(QListWidget, 'addItems', _list_add_items)
    _patch(QListWidget, 'insertItem', _list_insert_item)
    _patch(QListWidgetItem, '__init__', _translate_item_constructor)
    _patch(QTreeWidget, 'setHeaderLabels', _tree_headers)
    _patch(QTableWidget, 'setHorizontalHeaderLabels', _table_headers)
    _patch(QTableWidget, 'setVerticalHeaderLabels', _table_headers)
    _patch(QTreeWidgetItem, '__init__', _translate_item_constructor)
    _patch(QTableWidgetItem, '__init__', _translate_item_constructor)
    _patch(QListWidgetItem, 'setText',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QTableWidgetItem, 'setText',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QTreeWidgetItem, 'setText',
           lambda original: lambda self, column, text: original(self, column, _t(text)))

    # Dialogs and message boxes.
    _patch(QMessageBox, '__init__', _constructor_all)
    _patch(QMessageBox, 'setText',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QMessageBox, 'setInformativeText',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QMessageBox, 'setDetailedText',
           lambda original: lambda self, text: original(self, _t(text)))
    for name in ('information', 'warning', 'critical', 'question'):
        _patch(QMessageBox, name, _message_static(name))
    _patch(QMessageBox, 'about', _message_static('about'))
    _patch(QMessageBox, 'aboutQt', _about_qt)

    # Custom button boxes and standard file / input dialogs.
    _patch(QDialogButtonBox, 'addButton', _dialog_button_add)
    for name in ('getOpenFileName', 'getOpenFileNames', 'getSaveFileName'):
        _patch(QFileDialog, name, _file_dialog_static(name))
    _patch(QFileDialog, 'getExistingDirectory', _directory_dialog_static('getExistingDirectory'))
    _patch(QFileDialog, 'getExistingDirectoryUrl', _directory_dialog_static('getExistingDirectoryUrl'))
    for name in ('getText', 'getMultiLineText'):
        _patch(QInputDialog, name, _input_dialog_static(name))
    _patch(QInputDialog, 'getItem', _input_dialog_get_item)
    for name in ('getInt', 'getDouble'):
        _patch(QInputDialog, name, _input_dialog_static(name))

    # Misc text areas and status bar.
    _patch(QLineEdit, 'setPlaceholderText',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QPlainTextEdit, 'appendPlainText',
           lambda original: lambda self, text: original(self, _t(text)))
    _patch(QPlainTextEdit, 'setPlainText',
           lambda original: lambda self, text: original(self, _t(text)))
    for spinbox in (QSpinBox, QDoubleSpinBox):
        _patch(spinbox, 'setSuffix',
               lambda original: lambda self, text: original(self, _t(text)))
        _patch(spinbox, 'setPrefix',
               lambda original: lambda self, text: original(self, _t(text)))
    _patch(QStatusBar, 'showMessage',
           lambda original: lambda self, message, *args: original(self, _t(message), *args))


def _menu_add_action(original):
    def wrapper(self, *args):
        return original(self, *_all_strings(args))
    return wrapper


def _menu_add_menu(original):
    def wrapper(self, *args):
        return original(self, *_all_strings(args))
    return wrapper


def _form_add_row(original):
    def wrapper(self, *args):
        args = list(args)
        if args and isinstance(args[0], str):
            args[0] = _t(args[0])
        return original(self, *args)
    return wrapper


def _tab_add(original):
    def wrapper(self, *args):
        args = list(args)
        if len(args) > 1 and isinstance(args[1], str):
            args[1] = _t(args[1])
        return original(self, *args)
    return wrapper


def _tab_insert(original):
    def wrapper(self, *args):
        args = list(args)
        if len(args) > 2 and isinstance(args[2], str):
            args[2] = _t(args[2])
        return original(self, *args)
    return wrapper


def _tab_set_text(original):
    def wrapper(self, index, text):
        return original(self, index, _t(text))
    return wrapper


def _combo_translate_args(args):
    args = list(args)
    if args and isinstance(args[0], str):
        args[0] = _t(args[0])
    elif len(args) > 1 and isinstance(args[1], str):
        args[1] = _t(args[1])
    return args


def _combo_add_item(original):
    def wrapper(self, *args):
        return original(self, *_combo_translate_args(args))
    return wrapper


def _combo_insert_item(original):
    def wrapper(self, index, *args):
        return original(self, index, *_combo_translate_args(args))
    return wrapper


def _combo_add_items(original):
    def wrapper(self, texts):
        return original(self, [_t(text) if isinstance(text, str) else text for text in texts])
    return wrapper


def _combo_insert_items(original):
    def wrapper(self, index, texts):
        return original(self, index, [_t(text) if isinstance(text, str) else text for text in texts])
    return wrapper


def _combo_set_item_text(original):
    def wrapper(self, index, text):
        return original(self, index, _t(text))
    return wrapper


def _list_add_item(original):
    def wrapper(self, item):
        return original(self, _t(item) if isinstance(item, str) else item)
    return wrapper


def _list_add_items(original):
    def wrapper(self, texts):
        return original(self, [_t(text) if isinstance(text, str) else text for text in texts])
    return wrapper


def _list_insert_item(original):
    def wrapper(self, row, item):
        return original(self, row, _t(item) if isinstance(item, str) else item)
    return wrapper


def _tree_headers(original):
    def wrapper(self, labels):
        return original(self, [_t(label) if isinstance(label, str) else label for label in labels])
    return wrapper


def _table_headers(original):
    def wrapper(self, labels):
        return original(self, [_t(label) if isinstance(label, str) else label for label in labels])
    return wrapper


def _message_static(name):
    def factory(original):
        positions = (1,) if name == 'aboutQt' else (1, 2)

        def wrapper(*args, **kwargs):
            args = list(args)
            for position in positions:
                if position < len(args) and isinstance(args[position], str):
                    args[position] = _t(args[position])
            kwargs = _kwargs(kwargs, ('title', 'text'))
            return original(*args, **kwargs)
        return wrapper
    return factory


def _about_qt(original):
    def wrapper(*args, **kwargs):
        args = list(args)
        if len(args) > 1 and isinstance(args[1], str):
            args[1] = _t(args[1])
        kwargs = _kwargs(kwargs, ('title',))
        return original(*args, **kwargs)
    return wrapper


def _dialog_button_add(original):
    def wrapper(self, *args):
        args = list(args)
        if args and isinstance(args[0], str):
            args[0] = _t(args[0])
        return original(self, *args)
    return wrapper


def _file_dialog_static(name):
    def factory(original):
        def wrapper(*args, **kwargs):
            args = list(args)
            if len(args) > 1 and isinstance(args[1], str):
                args[1] = _t(args[1])
            if len(args) > 3 and isinstance(args[3], str):
                args[3] = _translate_filter(args[3])
            for key in ('caption',):
                if key in kwargs and isinstance(kwargs[key], str):
                    kwargs[key] = _t(kwargs[key])
            if 'filter' in kwargs and isinstance(kwargs['filter'], str):
                kwargs['filter'] = _translate_filter(kwargs['filter'])
            return original(*args, **kwargs)
        return wrapper
    return factory


def _directory_dialog_static(name):
    def factory(original):
        def wrapper(*args, **kwargs):
            args = list(args)
            if len(args) > 1 and isinstance(args[1], str):
                args[1] = _t(args[1])
            kwargs = _kwargs(kwargs, ('caption',))
            return original(*args, **kwargs)
        return wrapper
    return factory


def _input_dialog_static(name):
    def factory(original):
        def wrapper(*args, **kwargs):
            args = list(args)
            for position in (1, 2):
                if position < len(args) and isinstance(args[position], str):
                    args[position] = _t(args[position])
            kwargs = _kwargs(kwargs, ('title', 'label'))
            return original(*args, **kwargs)
        return wrapper
    return factory


def _input_dialog_get_item(original):
    def wrapper(*args, **kwargs):
        args = list(args)
        for position in (1, 2):
            if position < len(args) and isinstance(args[position], str):
                args[position] = _t(args[position])
        if len(args) > 3 and isinstance(args[3], (list, tuple)):
            args[3] = [_t(item) if isinstance(item, str) else item for item in args[3]]
        kwargs = _kwargs(kwargs, ('title', 'label'))
        if 'items' in kwargs and isinstance(kwargs['items'], (list, tuple)):
            kwargs['items'] = [_t(item) if isinstance(item, str) else item for item in kwargs['items']]
        return original(*args, **kwargs)
    return wrapper


_QT_TRANSLATORS = []


def install_qt_standard_translations(app=None, language=None):
    """Load Qt's own base translations for standard buttons and dialogs."""
    from pathlib import Path
    from PySide6.QtCore import QLibraryInfo, QTranslator

    if app is None:
        try:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
        except Exception:
            app = None
    if app is None:
        return False
    for translator in _QT_TRANSLATORS:
        app.removeTranslator(translator)
    _QT_TRANSLATORS.clear()
    locale = language or i18n.get_language()
    if locale == 'en':
        return False
    folders = []
    try:
        folders.append(Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)))
    except Exception:
        pass
    try:
        import PySide6
        folders.append(Path(PySide6.__file__).resolve().parent / 'translations')
    except Exception:
        pass
    loaded = []
    for folder in dict.fromkeys(folders):
        for name in ('qtbase_%s.qm' % locale, 'qt_%s.qm' % locale):
            path = folder / name
            if not path.is_file():
                continue
            translator = QTranslator(app)
            if translator.load(str(path)):
                app.installTranslator(translator)
                _QT_TRANSLATORS.append(translator)
                loaded.append(str(path))
                break
        if loaded:
            break
    return bool(loaded)


def install_qt_translation():
    """Install the Qt text-boundary translation patch once per process."""
    global _INSTALLED
    if _INSTALLED:
        return
    _install_widgets()
    _INSTALLED = True
