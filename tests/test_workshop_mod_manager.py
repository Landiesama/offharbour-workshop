import json
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from tank_workshop import mod_manager as manager

REG='res/scripts/item_defs/vehicles/uk/list.xml'


def package(path,names,extra=None,marked=True):
    files={REG:('<root>'+''.join('<'+n+'><id>'+str(i)+'</id></'+n+'>' for n,i in names)+'</root>').encode()}
    files.update(extra or {})
    with zipfile.ZipFile(path,'w') as archive:
        archive.writestr('meta.xml','<root><id>tank_workshop.test</id><description>'+('TW-CYBERMARK/1' if marked else '')+'</description></root>')
        for name,raw in files.items():archive.writestr(name,raw)
    return path


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.mods=self.root/'mods';self.mods.mkdir()
        self.store=patch.object(manager,'STORE',self.root/'store');self.store.start();self.addCleanup(self.store.stop)

    def composition(self):
        tap=package(self.root/'TAP.wotmod',[('TAP',1)],{'res/tap.dat':b'tap'},False)
        a=package(self.root/'A.wotmod',[('TAP',1),('A',2)],{'res/a.dat':b'a'})
        fa=package(self.root/'FA.wotmod',[('TAP',1),('A',2)],{'res/a.dat':b'a','res/tap.dat':b'tap'})
        self.assertTrue(manager.record_composition(fa,a,[tap],'A')['manageable'])
        b=package(self.root/'B.wotmod',[('TAP',1),('A',2),('B',3)],{'res/b.dat':b'b'})
        ab=package(self.root/'A+B.wotmod',[('TAP',1),('A',2),('B',3)],{'res/a.dat':b'a','res/b.dat':b'b','res/tap.dat':b'tap'})
        self.assertTrue(manager.record_composition(ab,b,[fa],'B')['manageable'])
        c=package(self.root/'C.wotmod',[('TAP',1),('A',2),('B',3),('C',4)],{'res/c.dat':b'c'})
        final=package(self.mods/'A+B+C.wotmod',[('TAP',1),('A',2),('B',3),('C',4)],
                      {'res/a.dat':b'a','res/b.dat':b'b','res/c.dat':b'c','res/tap.dat':b'tap'})
        self.assertTrue(manager.record_composition(final,c,[ab],'C')['manageable'])
        return final

    def test_remove_b_preserves_a_c_tap_without_resurrection(self):
        final=self.composition()
        plan=manager.prepare_removal(final,['A','C'],self.root/'preview')
        with zipfile.ZipFile(plan['output']) as archive:
            registry=ET.fromstring(archive.read(REG))
            self.assertEqual([child.tag for child in registry],['TAP','A','C'])
            self.assertNotIn('res/b.dat',archive.namelist())
            self.assertEqual(archive.read('res/tap.dat'),b'tap')
        result=manager.apply_removal(plan,self.mods)
        self.assertEqual(Path(result['package']).name,'A+C.wotmod')
        self.assertTrue((Path(result['backup'])/final.name).exists())
        rows=manager.list_managed_packages(self.mods)
        self.assertEqual(rows[0]['components'],['A','C'])

    def test_remove_a_preserves_b_c(self):
        final=self.composition();plan=manager.prepare_removal(final,['B','C'],self.root/'preview')
        with zipfile.ZipFile(plan['output']) as archive:
            registry=ET.fromstring(archive.read(REG))
            self.assertEqual([child.tag for child in registry],['TAP','B','C'])
            self.assertNotIn('res/a.dat',archive.namelist())

    def test_tampered_preview_blocks_apply(self):
        final=self.composition();plan=manager.prepare_removal(final,['A','C'],self.root/'preview')
        with zipfile.ZipFile(plan['output'],'a') as archive:archive.writestr('res/tampered',b'x')
        before=final.read_bytes()
        with self.assertRaisesRegex(ValueError,'变化'):manager.apply_removal(plan,self.mods)
        self.assertEqual(final.read_bytes(),before)

    def test_hash_proven_ancestor_is_backed_up(self):
        import shutil
        final=self.composition()
        old=self.mods/'old_A+B.wotmod';shutil.copyfile(self.root/'A+B.wotmod',old)
        plan=manager.prepare_removal(final,['A','C'],self.root/'preview')
        self.assertIn(str(old.resolve()),plan['affected_packages'])
        result=manager.apply_removal(plan,self.mods)
        self.assertFalse(old.exists())
        self.assertTrue((Path(result['backup'])/old.name).is_file())

    def test_unknown_overlap_and_changed_directory_block(self):
        final=self.composition()
        plan=manager.prepare_removal(final,['A','C'],self.root/'preview')
        package(self.mods/'Unknown.wotmod',[('Other',9)],{'res/b.dat':b'unknown'})
        with self.assertRaisesRegex(ValueError,'目录已变化'):manager.apply_removal(plan,self.mods)
        with self.assertRaisesRegex(ValueError,'来源未核实'):manager.prepare_removal(final,['A','C'],self.root/'preview2')
        self.assertTrue(final.is_file())

    def test_rollback_restores_original(self):
        final=self.composition();plan=manager.prepare_removal(final,['A','C'],self.root/'preview')
        before=final.read_bytes()
        with patch.object(manager.os,'replace',side_effect=OSError('locked')):
            with self.assertRaises(OSError):manager.apply_removal(plan,self.mods)
        self.assertEqual(final.read_bytes(),before)


if __name__=='__main__':unittest.main()
