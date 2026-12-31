"""Portable Workshop entry point and explicit frozen-release diagnostics.

Normal launches enter tank_workshop.app.main unchanged. Diagnostics use synthetic
models in a temporary directory, suppress client inventory scans, and never open
or modify live projects or a game installation. Run the desktop screenshot mode
separately: offscreen checks are not evidence of OpenGL rendering.
"""
from pathlib import Path
import hashlib
import json
import os
import sys
import traceback

sys.dont_write_bytecode = True
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

GUI_IMPORTS = (
    'tank_workshop.app', 'tank_workshop.workbench', 'tank_workshop.design_workflow',
    'tank_workshop.ship_workflow', 'tank_workshop.ship_editor',
    'tank_workshop.helicopter_editor', 'tank_workshop.helicopter_config',
    'tank_workshop.landing_gear_editor', 'tank_workshop.fixed_wing_roll_editor',
    'tank_workshop.internal_modules', 'tank_workshop.internal_modules_dialog',
    'tank_workshop.internal_module_frames', 'tank_workshop.armor_editor',
    'tank_workshop.armor_export', 'tank_workshop.armor_binding',
    'tank_workshop.collision_workflow', 'tank_workshop.collision_geometry',
    'tank_workshop.collision_package', 'tank_workshop.native',
    'tank_workshop.native_assembly', 'tank_workshop.delivery',
    'tank_workshop.package_integration', 'tank_workshop.tap',
    'tank_workshop.water_config', 'tank_workshop.gun_sound_catalog',
    'tank_workshop.i18n', 'tank_workshop.language_dialog', 'tank_workshop.qt_i18n',
    'tank_workshop.prerequisites', 'tank_workshop.app_settings',
    'imageio_ffmpeg',
)


def _sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path, data):
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.read_bytes()  # Observe previous diagnostic output before replacement.
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def _argument(flag):
    index = sys.argv.index(flag)
    if index + 1 >= len(sys.argv):
        raise ValueError(flag + ' requires an output path')
    return Path(sys.argv[index + 1]).resolve()


def _report(kind):
    from datetime import datetime, timezone
    return {'schema': 'workshop.release.' + kind + '.v1', 'passed': False,
            'created_utc': datetime.now(timezone.utc).isoformat(),
            'frozen': bool(getattr(sys, 'frozen', False)), 'executable': sys.executable,
            'support_root': str(getattr(sys, '_MEIPASS', 'source checkout')),
            'python': sys.version, 'checks': {}, 'errors': [],
            'client_scans_performed': False, 'game_writes_performed': False,
            'game_runtime_validated': False, 'opengl_rendering_validated': False}


def release_check(destination):
    """Exercise the actual bundled imports, compiler, Window and ship design API."""
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    os.environ.setdefault('QT_OPENGL', 'software')
    import importlib
    import io
    import tempfile
    import zipfile
    from copy import deepcopy
    from unittest.mock import patch
    import xml.etree.ElementTree as ET
    result = _report('check')
    app = window = dialog = None
    try:
        for name in GUI_IMPORTS:
            module = importlib.import_module(name)
            result['checks']['import:' + name] = {'passed': True, 'file': str(getattr(module, '__file__', ''))}
        import numpy as np
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication, QDialog
        from tank_workshop import app as app_module
        from tank_workshop.core import Scene
        from tank_workshop.native import packed_module
        from tank_workshop.tap import compile_py2, PY27, PY2_MAGIC
        from tank_workshop.workbench import WorkbenchCard, WORKBENCHES, SHIP_EDIT_STEPS
        from tank_workshop.ship_workflow import import_ship_model, export_ship_project, validate_ship
        from tank_workshop.ship_editor import ShipEditor
        from tank_workshop.gun_sound_catalog import TOOLS
        import imageio_ffmpeg
        packed = packed_module()
        packed_source = ET.fromstring('<root><probe>portable-release</probe></root>')
        packed_bytes = packed.pack_full(packed_source, {})
        packed_loaded = packed.Reader().read(io.BytesIO(packed_bytes))
        assert packed_loaded.findtext('probe') == 'portable-release'
        result['checks']['packed_module'] = {'passed': True, 'file': str(packed.__file__), 'roundtrip': True}
        ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe())
        assert ffmpeg.is_file()
        audio_files = [TOOLS / 'wwiser.pyz', TOOLS / 'vgmstream/vgmstream-cli.exe', ffmpeg]
        assert all(path.is_file() for path in audio_files)
        result['checks']['audio_resources'] = {'passed': True, 'files': [str(p) for p in audio_files]}
        app_module.configure_gl()
        app = QApplication.instance() or QApplication(['Workshop release check'])
        app.setQuitOnLastWindowClosed(False)
        app.setStyle('Fusion')
        assert app.platformName() == 'offscreen'
        from tank_workshop import i18n as language_module
        from tank_workshop.language_dialog import LanguageDialog
        probe = LanguageDialog(None, current='en')
        assert list(probe.radios) == list(language_module.LANGUAGE_CODES)
        assert probe.selected_language() == 'en'
        probe.deleteLater()
        language_module.set_language('zh_CN')
        result['checks']['language_choices'] = {
            'passed': True, 'codes': list(language_module.LANGUAGE_CODES),
            'titles': [language_module.text_for(code, '坦克工坊') for code in language_module.LANGUAGE_CODES],
            'first_run_dialog': True,
        }
        from PySide6.QtWidgets import QLabel
        from tank_workshop import qt_i18n as translation_boundary
        catalog_path = Path(language_module.__file__).with_name('translations.json')
        assert catalog_path.is_file(), catalog_path
        samples = {code: language_module.text_for(code, '坦克名称')
                   for code in ('en', 'ru', 'fr')}
        assert samples == {
            'en': 'Tank name', 'ru': 'Название танка', 'fr': 'Nom du char',
        }, samples
        assert language_module.text_for('en', '炮塔与火炮') == 'Turret & Gun'
        assert language_module.text_for('ru', '管理已有模组 · 拆分组合 / 卸载车包').startswith('Управление')
        language_module.set_language('en')
        label = QLabel('炮塔')
        assert label.text() == 'Turret', label.text()
        label.deleteLater()
        assert language_module.translate_text(' 等 3 处') == ' etc. (3 locations)'
        language_module.set_language('ru')
        label = QLabel('坦克名称')
        assert label.text() == 'Название танка', label.text()
        label.deleteLater()
        language_module.set_language('fr')
        label = QLabel('检查并自动安装前置模组')
        assert label.text() == 'Vérifier et installer automatiquement les mods prérequis', label.text()
        label.deleteLater()
        loaded = translation_boundary.install_qt_standard_translations(app, 'fr')
        result['checks']['translations'] = {
            'passed': True, 'catalog': str(catalog_path), 'samples': samples,
            'template_runtime': True, 'qt_boundary': True,
            'qt_standard_translations': bool(loaded),
        }
        language_module.set_language('zh_CN')
        with tempfile.TemporaryDirectory(prefix='workshop_release_check_') as temporary:
            scratch = Path(temporary)
            # First-run language selection: a mocked dialog is answered once,
            # the choice is persisted, and the second launch never prompts.
            app_prior_quit = app.quitOnLastWindowClosed()
            app.setQuitOnLastWindowClosed(True)
            def choose_ru(*args, **kwargs):
                # The first-run dialog must not arm quit-on-last-window-closed,
                # otherwise the main window never stays open after selection.
                assert app.quitOnLastWindowClosed() is False
                return 'ru'
            with patch.dict(os.environ, {'WOT_WORKSHOP_CONFIG_DIR': str(scratch / 'config')}):
                with patch('tank_workshop.language_dialog.choose_language',
                           side_effect=choose_ru) as chooser:
                    assert language_module.initialize_language() == 'ru'
                    assert chooser.call_args.kwargs['first_run'] is True
                assert app.quitOnLastWindowClosed() is True
                assert language_module.saved_language() == 'ru'
                with patch('tank_workshop.language_dialog.choose_language',
                           side_effect=AssertionError('language dialog repeated')):
                    assert language_module.initialize_language() == 'ru'
            app.setQuitOnLastWindowClosed(app_prior_quit)
            language_module.set_language('zh_CN')
            result['checks']['language_first_run'] = {
                'passed': True, 'saved': 'ru', 'second_launch_prompted': False,
                'quit_flag_guarded': True,
                'languages': list(language_module.LANGUAGE_CODES),
            }
            blocked = scratch / 'blocked_settings'
            blocked.write_text('not a directory', encoding='utf-8')
            fallback = scratch / 'fallback_settings' / 'settings.json'
            with patch('tank_workshop.i18n.config_candidates',
                       return_value=[blocked / 'settings.json', fallback]):
                written = language_module.save_preferences({'language': 'fr'})
                assert written == fallback and language_module.saved_language() == 'fr'
            result['checks']['language_preferences_fallback'] = {
                'passed': True, 'wrote_to_fallback': True,
                'path': str(fallback),
            }
            # Prerequisite resources: bundled, hash-verified, auto-installed
            # into an empty fake client exactly once.
            from tank_workshop import prerequisites
            bundled = prerequisites.bundled_status()
            assert all(row['exists'] and row['hash_ok'] for row in bundled), bundled
            fake_client = scratch / 'fake_client'
            (fake_client / 'res' / 'packages').mkdir(parents=True)
            (fake_client / 'res' / 'packages' / 'scripts.pkg').write_bytes(b'probe')
            (fake_client / 'mods' / '2.3.1.2').mkdir(parents=True)
            first = prerequisites.check_and_install(fake_client, '2.3.1.2')
            second = prerequisites.check_and_install(fake_client, '2.3.1.2')
            target_dir = fake_client / 'mods' / '2.3.1.2'
            assert first['status'] == 'ok' and sorted(first['installed']) == sorted(prerequisites.PREREQUISITES)
            assert second['status'] == 'ok' and second['installed'] == [] and sorted(second['present']) == sorted(prerequisites.PREREQUISITES)
            assert all((target_dir / name).is_file() for name in prerequisites.PREREQUISITES)
            assert all((target_dir / name).read_bytes() == (prerequisites.resource_dir() / name).read_bytes()
                       for name in prerequisites.PREREQUISITES)
            result['checks']['prerequisites'] = {
                'passed': True, 'bundled': bundled, 'first_install': first['installed'],
                'second_install': second['installed'], 'second_present': second['present'],
                'duplicate_prevented': True,
            }
            # Client folder is user-selected and remembered; there is no
            # machine-specific default and the version is read from version.xml.
            (fake_client / 'version.xml').write_text(
                '<version.xml><version> v.2.3.1.2 #921 </version></version.xml>', encoding='utf-8')
            from tank_workshop import app_settings
            with patch.dict(os.environ, {'WOT_WORKSHOP_CONFIG_DIR': str(scratch / 'client_config')}):
                assert app_settings.load_client_settings() == ('', '')
                assert app_settings.detect_client_version(fake_client) == '2.3.1.2'
                assert app_settings.save_client_settings(str(fake_client), '2.3.1.2')
                assert app_settings.load_client_settings() == (str(fake_client), '2.3.1.2')
                saved_client = json.loads((scratch / 'client_config' / 'settings.json').read_text(encoding='utf-8'))
                assert saved_client == {'client_root': str(fake_client), 'client_version': '2.3.1.2'}, saved_client
            result['checks']['client_selection'] = {
                'passed': True, 'default_client_root': '', 'detected_version': '2.3.1.2',
                'saved_and_reloaded': True,
            }
            # Force every Scene.load and exporter scratch directory below our test root.
            prior_temp = tempfile.tempdir
            tempfile.tempdir = str(scratch)
            try:
                source = scratch / 'release_probe.py'
                source.write_text('from __future__ import print_function\nVALUE = 42\n', encoding='ascii')
                bytecode = scratch / 'release_probe.pyc'
                compiled = compile_py2(source, bytecode)
                assert bytecode.read_bytes()[:4] == PY2_MAGIC
                result['checks']['compile_py2'] = {'passed': True, 'compiler': str(PY27), 'bytes': compiled['bytes'], 'sha256': compiled['sha256'], 'magic': PY2_MAGIC.hex()}
                with patch.object(app_module.Window, 'refresh_client_inventory', lambda self: None):
                    window = app_module.Window()
                    app.processEvents()
                    window.enter_home()
                    assert not window.isVisible()
                    assert hasattr(window._home_page, 'language_button')
                    keys = [card.key for card in window._home_page.findChildren(WorkbenchCard)]
                    expected = ['tank', 'helicopter_external', 'ship_external']
                    assert keys == expected and list(WORKBENCHES) == expected, keys
                    assert len(SHIP_EDIT_STEPS) == 6
                    result['checks']['window_home_cards'] = {'passed': True, 'keys': keys, 'titles': [WORKBENCHES[key]['title'] for key in keys], 'ship_steps': list(SHIP_EDIT_STEPS), 'top_level_shown': False}
                    # A tiny new tetrahedron with two named components; never a saved user model.
                    model = scratch / 'release_ship.obj'
                    model.write_text('o release_hull\nv -1 0 -2\nv 1 0 -2\nv 0 1 2\nv 0 -1 0\nf 1 3 2\nf 1 2 4\nf 2 3 4\nf 3 1 4\n', encoding='utf-8')
                    scene, imported = import_ship_model(model, 'Release Ship Probe')
                    assert imported['ok'] and imported['triangles'] == 4
                    snapshot = deepcopy(scene.settings)
                    project = scratch / 'release_ship.wotproj'
                    scene.save(project)
                    loaded = Scene.load(project)
                    assert loaded.settings == snapshot
                    assert set(loaded.nodes) == set(scene.nodes) and set(loaded.meshes) == set(scene.meshes)
                    for key in scene.meshes:
                        for field in ('positions', 'normals', 'uvs', 'indices'):
                            assert np.array_equal(getattr(scene.meshes[key], field), getattr(loaded.meshes[key], field))
                    assert validate_ship(loaded)['ok']
                    archive_path = export_ship_project(loaded, scratch / 'exported_ship')
                    with zipfile.ZipFile(archive_path) as archive:
                        assert archive.testzip() is None
                        assert 'ship_config.json' in archive.namelist() and 'report.json' in archive.namelist()
                        export_report = json.loads(archive.read('report.json'))
                        assert export_report['ok'] and export_report['project_readback_verified']
                        assert export_report['game_runtime_validated'] is False
                        assert any(name.endswith('.wotproj') for name in archive.namelist())
                        assert any(name.endswith('.obj') for name in archive.namelist())
                        assert not any(name.endswith('.wotmod') for name in archive.namelist())
                        export_names = archive.namelist()
                    assert loaded.settings == snapshot
                    result['checks']['ship_import_save_reopen_export'] = {'passed': True, 'objects': len(loaded.nodes), 'triangles': imported['triangles'], 'zip_members': export_names, 'zip_sha256': _sha(archive_path), 'game_runtime_validated': False, 'source_settings_unchanged': True}
                    window.scene = loaded
                    window.enter_workbench('ship_external', editing=True)
                    assert window.workbench_category == 'ship_external'
                    dialog = ShipEditor(window, section='water')
                    assert dialog.tabs.count() == 6
                    original = deepcopy(loaded.settings)
                    QTimer.singleShot(0, dialog.reject)
                    code = dialog.exec()
                    assert code == int(QDialog.DialogCode.Rejected)
                    assert not dialog.committed and loaded.settings == original
                    result['checks']['ship_editor_cancel'] = {'passed': True, 'sections': dialog.tabs.count(), 'result': 'rejected', 'source_settings_unchanged': True, 'platform': app.platformName()}
                    dialog.deleteLater()
                    dialog = None
                    window.force_close = True
                    window.close()
                    window.deleteLater()
                    window = None
                    app.processEvents()
            finally:
                tempfile.tempdir = prior_temp
        result['passed'] = True
    except BaseException as exc:
        result['errors'].append({'type': type(exc).__name__, 'message': str(exc), 'traceback': traceback.format_exc()})
    finally:
        if dialog is not None:
            dialog.reject()
        if window is not None:
            window.force_close = True
            window.close()
        _write_json(destination, result)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result['passed'] else 1


def release_screenshot(destination):
    """Show the real Windows Qt window and capture its visible homepage."""
    from unittest.mock import patch
    result = _report('screenshot')
    app = window = None
    try:
        if os.environ.get('QT_QPA_PLATFORM', '').lower() in ('offscreen', 'minimal'):
            raise ValueError('Desktop screenshot requires the real Windows Qt platform')
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from tank_workshop import app as app_module
        from tank_workshop.workbench import WorkbenchCard, WORKBENCHES
        app_module.configure_gl()
        app = QApplication.instance() or QApplication(['Workshop release screenshot'])
        app.setStyle('Fusion')
        if app.platformName() != 'windows':
            raise ValueError('Expected Windows Qt desktop platform; got ' + app.platformName())
        with patch.object(app_module.Window, 'refresh_client_inventory', lambda self: None):
            window = app_module.Window()
            window.enter_home()
            window.show()
            def capture():
                try:
                    assert window.isVisible()
                    cards = window._home_page.findChildren(WorkbenchCard)
                    keys = [card.key for card in cards]
                    assert keys == ['tank', 'helicopter_external', 'ship_external']
                    assert all(card.isVisible() for card in cards)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    if destination.exists():
                        destination.read_bytes()
                    image = window.grab()
                    if image.isNull() or not image.save(str(destination), 'PNG'):
                        raise ValueError('Window screenshot could not be saved')
                    result['checks']['desktop_homepage'] = {'passed': True, 'keys': keys,
                        'titles': [WORKBENCHES[key]['title'] for key in keys],
                        'all_cards_visible': True, 'platform': app.platformName(),
                        'width': image.width(), 'height': image.height(),
                        'file': str(destination), 'sha256': _sha(destination)}
                    result['passed'] = True
                except BaseException as exc:
                    result['errors'].append({'type': type(exc).__name__, 'message': str(exc), 'traceback': traceback.format_exc()})
                finally:
                    window.force_close = True
                    window.close()
                    app.quit()
            QTimer.singleShot(1200, capture)
            app.exec()
    except BaseException as exc:
        result['errors'].append({'type': type(exc).__name__, 'message': str(exc), 'traceback': traceback.format_exc()})
    finally:
        if window is not None:
            window.force_close = True
            window.close()
        _write_json(destination.with_suffix('.png.json'), result)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if result['passed'] else 1


def main():
    # gun_sound_catalog invokes sys.executable + bundled wwiser.pyz; preserve
    # that CLI contract when sys.executable is this frozen executable.
    if len(sys.argv) > 1 and sys.argv[1].lower().endswith('.pyz'):
        import runpy
        archive = Path(sys.argv[1]).resolve()
        if not archive.is_file():
            raise FileNotFoundError(archive)
        sys.argv = sys.argv[1:]
        runpy.run_path(str(archive), run_name='__main__')
        return 0
    if '--release-check' in sys.argv:
        return release_check(_argument('--release-check'))
    if '--release-screenshot' in sys.argv:
        return release_screenshot(_argument('--release-screenshot'))
    from tank_workshop.app import main as app_main
    return app_main()


if __name__ == '__main__':
    raise SystemExit(main())
