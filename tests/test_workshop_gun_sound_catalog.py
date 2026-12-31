import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from tank_workshop.gun_sound_catalog import scan_gun_sounds,_media_from_bank,_media_from_pck,_graphs


class CatalogTests(unittest.TestCase):
    def test_names_keep_all_aliases_and_pc_npc(self):
        xml=ET.fromstring('<root><shot_small><shotSound><wwsoundPC>wpn_small_PC</wwsoundPC><wwsoundNPC>wpn_small_NPC</wwsoundNPC></shotSound></shot_small><shot_custom><shotSound><wwsoundPC>custom_PC</wwsoundPC><wwsoundNPC>custom_NPC</wwsoundNPC></shotSound></shot_custom><visual/></root>')
        rows=scan_gun_sounds(SimpleNamespace(xml=lambda *args:xml))
        self.assertEqual([row['key'] for row in rows],['shot_small','shot_custom'])
        self.assertEqual(rows[1]['npc'],'custom_NPC')

    def test_bnk_didx_extracts_exact_media_and_rejects_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            raw=b'RIFFtest'
            def chunk(name,data):return name+struct.pack('<I',len(data))+data
            bank=chunk(b'DIDX',struct.pack('<III',42,0,len(raw)))+chunk(b'DATA',raw)
            _media_from_bank(bank,Path(directory))
            self.assertEqual((Path(directory)/'42.wem').read_bytes(),raw)
            with self.assertRaises(ValueError):_media_from_bank(bank[:-1],Path(directory))

    def test_pck_stream_table_extracts_exact_media(self):
        with tempfile.TemporaryDirectory() as directory:
            header=b'AKPK'+struct.pack('<IIIIII',0,1,20,4,24,4)+b'\0'*20+b'\0'*4
            payload=b'RIFFabcd';offset=len(header)+4+20
            data=header+struct.pack('<I',1)+struct.pack('<IIIII',23,1,len(payload),offset,0)+payload
            _media_from_pck(data,Path(directory))
            self.assertEqual((Path(directory)/'23.wem').read_bytes(),payload)

    def test_graph_names_casefold_not_substring(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'txtp').mkdir()
            for name in ('wpn_huge_PC {r}','wpn_huge_dual_PC {r}'):(root/'txtp'/(name+'.txtp')).write_text('test')
            result=_graphs(root,'wpn_huge_pc')
            self.assertEqual(len(result),1)
            self.assertEqual(result[0].name,'wpn_huge_PC {r}.txtp')


if __name__=='__main__':unittest.main()
