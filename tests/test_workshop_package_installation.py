import tempfile
import unittest
import zipfile
from pathlib import Path
from tank_workshop.package_installation import retire_absorbed_packages
from tank_workshop.delivery import installed_load_conflicts


def pack(path,files):
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('meta.xml','<root/>')
        for name in files:z.writestr('res/'+name,b'x')
    return path


class InstallationTests(unittest.TestCase):
    def test_retire_contained_package_without_losing_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);mods=root/'mods';mods.mkdir()
            old=pack(mods/'old.wotmod',['a']);final=pack(mods/'A+B.wotmod',['a','b'])
            result=retire_absorbed_packages(final,mods,root/'backups')
            self.assertFalse(old.exists())
            self.assertTrue(Path(result['backups'][0]['backup']).exists())
            self.assertEqual(installed_load_conflicts(final,mods),[])

    def test_partial_containment_leaves_original_untouched(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);mods=root/'mods';mods.mkdir()
            old=pack(mods/'old.wotmod',['a','c']);final=pack(mods/'final.wotmod',['a','b'])
            with self.assertRaisesRegex(ValueError,'完整包含'):retire_absorbed_packages(final,mods,root/'backups')
            self.assertTrue(old.is_file())


if __name__=='__main__':unittest.main()
