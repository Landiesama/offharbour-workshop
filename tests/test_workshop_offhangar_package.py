"""Exercise the exact compiled entry point shipped in the runtime package."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from tank_workshop.offhangar_package import ENTRY, MOD_PATH, PACKAGE, PY27, build


BOOT = '''
import importlib, sys, types
sys.path.insert(0, 'res/scripts/client')
from gui.mods import offhangar2 as host
entry = importlib.import_module('gui.mods.' + sys.argv[1])
assert entry.init() is False
host.VERSION = '5.24'
for name in ('BigWorld', 'Math', 'ResMgr', 'vehicle_systems', 'vehicle_systems.tankStructure'):
    sys.modules[name] = types.ModuleType(name)
sys.modules['vehicle_systems'].__path__ = []
structure = sys.modules['vehicle_systems.tankStructure']
structure.TankPartNames = type('Parts', (), {'TURRET': 'turret'})
for name in ('battle_server', 'mechanics', 'shooting', 'turret'):
    setattr(host, name, types.ModuleType(name))
stock = lambda: 'stock'
server = host.battle_server
server._handlers = {'vehicle_shoot': stock}
server.register = server._handlers.__setitem__
host.shooting._onVehicleShoot = stock
host.turret.publishServerGunAngles = lambda vehicle, rotator: 'angles'
assert entry.init() is True
installed = server._handlers['vehicle_shoot']
assert installed is not stock
assert entry.init() is True
assert server._handlers['vehicle_shoot'] is installed
sys.modules['BigWorld'].player = lambda: None
assert installed() == 'stock'
'''


@unittest.skipUnless(PY27.is_file(), 'embedded Python 2.7 is required')
class OffhangarPackageTests(unittest.TestCase):
    def test_compiled_candidate_entry_registers_on_exact_host_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            package = Path(build(root/'Runtime.wotmod')['path'])
            with ZipFile(package) as archive:
                self.assertIsNone(archive.testzip())
                pyc = [n for n in archive.namelist() if n.endswith('.pyc')]
                self.assertEqual(len(pyc), 5)
                self.assertTrue(all(n.startswith('res/'+MOD_PATH.as_posix()+'/') for n in pyc))
                self.assertTrue(all(archive.read(n).startswith(b'\x03\xf3\x0d\x0a') for n in pyc))
                archive.extractall(root)
            mods = root/'res'/MOD_PATH
            self.assertTrue((mods/PACKAGE/'__init__.pyc').is_file())
            for path in (mods.parent, mods):
                (path/'__init__.py').touch()
            (mods/'offhangar2.py').write_text("VERSION = '5.21.25'\n", encoding='ascii')
            subprocess.run([str(PY27), '-B', '-c', BOOT, ENTRY], cwd=root, check=True)
