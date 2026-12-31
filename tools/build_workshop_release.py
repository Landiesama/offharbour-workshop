"""Build a portable onedir Workshop release, confined to the dated artifact root.

Prepare only: py -3.11 -B tools/build_workshop_release.py --prepare-only
Build/check:  py -3.11 -B tools/build_workshop_release.py --build
No client discovery, project packaging, installation, source edits or broad tests.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import ast
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
import time
import zipfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / 'artifacts/workshop_release_20261230/release_build'
NAME = 'WoT_Workshop_20261230'
LAUNCHER = ROOT / 'tools/workshop_launcher.py'
PY27 = ROOT / '核心工具与脚本/02_核心工具/python27_embed'


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def write_text(path, text):
    path = Path(path).resolve()
    assert path.is_relative_to(BUILD.resolve()), str(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.read_bytes()
    path.write_text(text, encoding='utf-8', newline='\n')


def write_json(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def resource_inventory():
    """Exact source/destination pairs, excluding user projects and old artifacts."""
    files = {}
    def add(path, destination=None):
        path = Path(path).resolve()
        relative = Path(destination) if destination else path.relative_to(ROOT)
        target = relative.as_posix()
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Invalid data destination: ' + target)
        key = target.casefold()
        if key in files:
            if files[key]['source'] != str(path):
                raise ValueError('Duplicate data destination: ' + target)
            return
        files[key] = {'source': str(path), 'destination': target,
                      'bytes': path.stat().st_size, 'sha256': sha(path)}
    package = ROOT / 'tank_workshop'
    for path in sorted(package.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts and path.suffix.lower() not in ('.pyc', '.pyo'):
            add(path)
    add(ROOT / '核心工具与脚本/02_核心工具/bw_pack5.py')
    for required in ('python.exe', 'python27.dll'):
        add(PY27 / required)
    for path in sorted(PY27.iterdir()):
        if path.is_file() and (path.suffix.lower() in ('.dll', '.manifest') or path.name == 'LICENSE.txt'):
            add(path)
    pruned = {'__pycache__', 'doc', 'tools', 'include', 'libs', 'tcl', 'test', 'tests', 'site-packages'}
    for folder in ('DLLs', 'Lib'):
        for path in sorted((PY27 / folder).rglob('*')):
            rel = path.relative_to(PY27)
            if (path.is_file() and not any(part.casefold() in pruned for part in rel.parts)
                    and path.suffix.lower() not in ('.pyc', '.pyo')):
                add(path)
    for path in sorted((ROOT / 'tools/audio').rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            add(path)
    # ffmpeg is required by the normal Wwise preview GUI; no saved sound banks,
    # caches, proprietary source projects, or historical mod packages are copied.
    import imageio_ffmpeg
    ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe()).resolve()
    add(ffmpeg, Path('imageio_ffmpeg/binaries') / ffmpeg.name)
    from PyInstaller.utils.hooks import copy_metadata
    for distribution in ('pyinstaller', 'PySide6', 'shiboken6', 'numpy', 'Pillow', 'PyOpenGL', 'imageio-ffmpeg'):
        for source, destination in copy_metadata(distribution):
            source = Path(source)
            if source.is_dir():
                for item in sorted(source.rglob('*')):
                    if item.is_file():
                        add(item, Path(destination) / item.relative_to(source))
            else:
                add(source, Path(destination) / source.name)
    allowed_wotmods = {
        'tank_workshop/prerequisites/nosecrettanks.wotmod',
        'tank_workshop/prerequisites/offline_limiter_remover.wotmod',
    }
    for row in files.values():
        relative = Path(row['destination'])
        parts = [part.casefold() for part in relative.parts]
        if (relative.suffix.lower() == '.wotproj' or 'projects' in parts
                or (relative.suffix.lower() == '.wotmod' and row['destination'] not in allowed_wotmods)):
            raise ValueError('Tool release must not package project/instance data: ' + row['destination'])
    return sorted(files.values(), key=lambda row: row['destination'].casefold())


def hidden_imports():
    from PyInstaller.utils.hooks import collect_submodules
    names = set(collect_submodules('tank_workshop'))
    names.update(collect_submodules('OpenGL.arrays'))
    names.update(('OpenGL.GL', 'OpenGL.GLU', 'OpenGL.GL.shaders', 'OpenGL.platform.win32',
                  'imageio_ffmpeg', 'unittest.mock', 'runpy', 'xml.etree.ElementTree'))
    # wwiser is an included .pyz launched through this frozen interpreter. Its
    # own code remains in the zipapp; make dynamic stdlib imports available.
    with zipfile.ZipFile(ROOT / 'tools/audio/wwiser.pyz') as archive:
        for name in archive.namelist():
            if not name.endswith('.py'):
                continue
            tree = ast.parse(archive.read(name).decode('utf-8-sig'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    candidates = [item.name for item in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    candidates = [node.module or '']
                else:
                    continue
                for candidate in candidates:
                    top = candidate.split('.')[0]
                    if top in sys.stdlib_module_names and top != 'tkinter':
                        names.add(candidate)
    return sorted(names)


def prepare():
    if not BUILD.resolve().is_relative_to((ROOT / 'artifacts/workshop_release_20261230').resolve()):
        raise ValueError('Unexpected build output root')
    if sys.version_info[:2] != (3, 11):
        raise ValueError('Build requires the installed Python 3.11 environment')
    sys.path.insert(0, str(ROOT))
    resources = resource_inventory()
    hidden = hidden_imports()
    versions = {name: importlib.metadata.version(name) for name in
                ('pyinstaller', 'PySide6', 'shiboken6', 'numpy', 'Pillow', 'PyOpenGL', 'imageio-ffmpeg')}
    source = [{'path': str(p.resolve()), 'bytes': p.stat().st_size, 'sha256': sha(p)}
              for p in sorted((ROOT / 'tank_workshop').rglob('*.py')) if '__pycache__' not in p.parts]
    support = [{'path': str(p.resolve()), 'sha256': sha(p)} for p in (Path(__file__), LAUNCHER)]
    datas = [(row['source'], str(Path(row['destination']).parent)) for row in resources]
    spec = BUILD / 'spec' / (NAME + '.spec')
    text = '# -*- mode: python ; coding: utf-8 -*-\n'
    text += 'a = Analysis(%r, pathex=%r, binaries=[], datas=[], hiddenimports=%r, hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=%r, noarchive=False, optimize=0)\n' % (
        [str(LAUNCHER)], [str(ROOT)], hidden,
        ['PyQt5', 'PyQt6', 'PySide2', 'tkinter', 'matplotlib', 'scipy', 'pandas', 'pytest', 'IPython'])
    # The bundled Python 2.7 compiler and audio tools are independent programs.
    # Append them AFTER Analysis so DLL classification cannot place their old
    # sqlite3.dll in the Python 3.11 application's common DLL search directory.
    text += 'a.datas += %r\n' % [(row['destination'], row['source'], 'DATA') for row in resources]
    text += 'pyz = PYZ(a.pure)\n'
    text += "exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=%r, debug=False, bootloader_ignore_signals=False, strip=False, upx=False, console=True, contents_directory='_internal')\n" % NAME
    text += 'coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=%r)\n' % NAME
    write_text(spec, text)
    write_json(BUILD / 'resource_manifest.json', resources)
    write_json(BUILD / 'source_manifest.json', {'package_source_count': len(source), 'files': source, 'build_support': support})
    write_json(BUILD / 'hiddenimports.json', hidden)
    contract = {'schema': 'workshop.release.build_contract.v1', 'status': 'PREPARED_NOT_BUILT',
        'name': NAME, 'dist': str(BUILD / 'dist' / NAME),
        'executable': str(BUILD / 'dist' / NAME / (NAME + '.exe')), 'layout': 'PyInstaller onedir, console enabled, _internal support tree',
        'launcher': str(LAUNCHER), 'spec': str(spec), 'versions': versions,
        'source_count': len(source), 'datas_count': len(resources), 'datas_bytes': sum(row['bytes'] for row in resources),
        'datas_manifest': str(BUILD / 'resource_manifest.json'), 'source_manifest': str(BUILD / 'source_manifest.json'),
        'hiddenimports_count': len(hidden), 'hiddenimports_manifest': str(BUILD / 'hiddenimports.json'),
        'collection_rule': "collect_submodules('tank_workshop') plus OpenGL dynamic arrays and wwiser stdlib dependencies",
        'required_final_modules': ['tank_workshop.ship_workflow', 'tank_workshop.ship_editor',
                                   'tank_workshop.i18n', 'tank_workshop.language_dialog',
                                   'tank_workshop.qt_i18n', 'tank_workshop.prerequisites',
                                   'tank_workshop.app_settings'],
        'tool_only': True,
        'instance_projects_packaged': False,
        'bundled_prerequisites': ['tank_workshop/prerequisites/nosecrettanks.wotmod',
                                  'tank_workshop/prerequisites/offline_limiter_remover.wotmod'],
        'compiler_pruning': sorted(pruned for pruned in ('Doc', 'Tools', 'include', 'libs', 'tcl', 'test', 'tests', 'site-packages', '__pycache__', '*.pyc', '*.pyo')),
        'normal_gui_external_artifacts_required': [],
        'omitted_private_projects_and_historical_artifacts': True,
        'diagnostics': {'offscreen': ['--release-check', 'PATH.json'],
            'real_desktop': ['--release-screenshot', 'PATH.png'],
            'audio_zipapp': ['PATH_TO_BUNDLED_WWISER.pyz', '--help']},
        'runtime_validated': False, 'opengl_rendering_validated': False,
        'client_scans_or_game_writes': False}
    write_json(BUILD / 'build_contract.json', contract)
    return contract, resources, source, support


def run_logged(args, log_path, *, cwd, env, timeout=None):
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if log_path.exists():
        log_path.read_bytes()
    started = time.monotonic()
    with log_path.open('w', encoding='utf-8') as stream:
        value = subprocess.run([str(arg) for arg in args], cwd=str(cwd), env=env,
                               stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
    return {'command': [str(arg) for arg in args], 'cwd': str(cwd),
            'returncode': value.returncode, 'seconds': round(time.monotonic() - started, 3), 'log': str(log_path)}


def build(contract, resources, source, support):
    for filename in ('ship_workflow.py', 'ship_editor.py', 'i18n.py', 'language_dialog.py', 'qt_i18n.py', 'prerequisites.py', 'app_settings.py'):
        if not (ROOT / 'tank_workshop' / filename).is_file():
            raise FileNotFoundError('Final module required: ' + filename)
    if not (ROOT / 'tank_workshop' / 'translations.json').is_file():
        raise FileNotFoundError('Final module required: translations.json')
    report = {'schema': 'workshop.release.build_report.v1', 'status': 'BUILDING',
        'started_utc': datetime.now(timezone.utc).isoformat(), 'contract': contract,
        'package_source_count': len(source), 'datas_count': len(resources),
        'datas_bytes': sum(row['bytes'] for row in resources), 'commands': [],
        'runtime_validated': False, 'game_writes_performed': False}
    report_path = BUILD / 'build_report.json'
    write_json(report_path, report)
    env = os.environ.copy()
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYINSTALLER_CONFIG_DIR'] = str(BUILD / 'pyinstaller_config')
    env.pop('PYTHONPATH', None)
    try:
        print('Building final onedir bundle; log: ' + str(BUILD / 'pyinstaller.log'), flush=True)
        step = run_logged([sys.executable, '-B', '-m', 'PyInstaller', '--noconfirm',
            '--distpath', BUILD / 'dist', '--workpath', BUILD / 'work', contract['spec']],
            BUILD / 'pyinstaller.log', cwd=ROOT, env=env)
        report['commands'].append(step)
        if step['returncode']:
            raise RuntimeError('PyInstaller failed; inspect ' + step['log'])
        for row in resources:
            if sha(row['source']) != row['sha256']:
                raise ValueError('Source changed during build: ' + row['source'])
        for row in support:
            if sha(row['path']) != row['sha256']:
                raise ValueError('Build support changed during build: ' + row['path'])
        dist = Path(contract['dist'])
        executable = Path(contract['executable'])
        mismatches = []
        for row in resources:
            output = dist / '_internal' / row['destination']
            if not output.is_file() or sha(output) != row['sha256']:
                mismatches.append(str(output))
        if mismatches:
            raise ValueError('Bundled resource readback mismatch: ' + repr(mismatches[:10]))
        report['resources_exact_readback'] = True
        report['source_hashes_unchanged'] = True
        print('Running compiled executable offscreen diagnostic.', flush=True)
        check_env = env.copy()
        check_env['QT_QPA_PLATFORM'] = 'offscreen'
        check_env['QT_OPENGL'] = 'software'
        check = run_logged([executable, '--release-check', BUILD / 'release_check.json'],
            BUILD / 'release_check.log', cwd=dist, env=check_env, timeout=180)
        report['commands'].append(check)
        if check['returncode']:
            raise RuntimeError('Compiled release diagnostic failed; inspect ' + check['log'])
        checked = json.loads((BUILD / 'release_check.json').read_text(encoding='utf-8'))
        if not checked['passed'] or not checked['frozen']:
            raise ValueError('Compiled release diagnostic did not pass as frozen application')
        report['release_check'] = {'path': str(BUILD / 'release_check.json'), 'sha256': sha(BUILD / 'release_check.json'), 'passed': True, 'frozen': True, 'checks': len(checked['checks'])}
        audio = dist / '_internal/tools/audio/wwiser.pyz'
        step = run_logged([executable, audio, '--help'], BUILD / 'wwiser_help.log', cwd=dist, env=env, timeout=60)
        report['commands'].append(step)
        if step['returncode']:
            raise RuntimeError('Frozen audio zipapp dispatcher failed; inspect ' + step['log'])
        report['frozen_audio_zipapp_passed'] = True
        print('Capturing real Qt Windows desktop homepage.', flush=True)
        desktop_env = env.copy()
        desktop_env.pop('QT_QPA_PLATFORM', None)
        desktop_env.pop('QT_OPENGL', None)
        screenshot = run_logged([executable, '--release-screenshot', BUILD / 'release_home.png'],
            BUILD / 'release_screenshot.log', cwd=dist, env=desktop_env, timeout=60)
        report['commands'].append(screenshot)
        if screenshot['returncode']:
            raise RuntimeError('Real desktop screenshot failed; inspect ' + screenshot['log'])
        captured = json.loads((BUILD / 'release_home.png.json').read_text(encoding='utf-8'))
        if not captured['passed'] or captured['checks']['desktop_homepage']['platform'] != 'windows':
            raise ValueError('Real desktop homepage capture did not pass')
        report['desktop_homepage'] = captured['checks']['desktop_homepage']
        dist_files = []
        for path in sorted(dist.rglob('*')):
            if path.is_file():
                dist_files.append({'path': path.relative_to(dist).as_posix(), 'bytes': path.stat().st_size, 'sha256': sha(path)})
        write_json(BUILD / 'dist_manifest.json', dist_files)
        report.update(status='BUILT_AND_CHECKED', completed_utc=datetime.now(timezone.utc).isoformat(),
            executable=str(executable), executable_sha256=sha(executable), executable_bytes=executable.stat().st_size,
            dist=str(dist), dist_file_count=len(dist_files), dist_bytes=sum(row['bytes'] for row in dist_files),
            dist_manifest=str(BUILD / 'dist_manifest.json'),
            source_manifest_sha256=sha(BUILD / 'source_manifest.json'),
            resource_manifest_sha256=sha(BUILD / 'resource_manifest.json'),
            opengl_rendering_validated=False,
            limitation='Real desktop homepage capture verifies visible cards; the offscreen ship check is not a game or OpenGL viewport rendering validation.')
        write_json(report_path, report)
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        return 0
    except BaseException as exc:
        import traceback
        report.update(status='FAILED', error=str(exc), traceback=traceback.format_exc())
        write_json(report_path, report)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare-only', action='store_true')
    mode.add_argument('--build', action='store_true')
    options = parser.parse_args()
    contract, resources, source, support = prepare()
    if options.prepare_only:
        print(json.dumps(contract, ensure_ascii=False, indent=2), flush=True)
        return 0
    return build(contract, resources, source, support)


if __name__ == '__main__':
    raise SystemExit(main())
