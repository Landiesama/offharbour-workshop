import struct,tempfile,unittest,glob
from pathlib import Path
from tank_workshop.havok import inspect

def leaf(tag,payload):
    body=payload if isinstance(payload,bytes) else payload.encode('ascii')
    size=len(body)+8
    return struct.pack('>I',size|0x40000000)+tag.encode('ascii')+body

def branch(tag,children):
    body=b''.join(children);size=len(body)+8
    return struct.pack('>I',size)+tag.encode('ascii')+body

def sample(items=((0x1,0,1),(0x6a,16,7),(0x1,4,0))):
    payload=b''.join(struct.pack('<III',flag,offset,count) for flag,offset,count in items)
    return branch('TAG0',[leaf('SDKV',b'20200200\0'),leaf('DATA',b'\0'*64),leaf('TYPE',b'\0'*32),branch('INDX',[leaf('ITEM',payload)])])

class HavokTests(unittest.TestCase):
    def test_container_reads_versions_items_and_histogram(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'x.havok';path.write_bytes(sample())
            report=inspect(path)
            self.assertEqual(report['sdk_version'],'20200200')
            self.assertEqual(report['tag0_sections'],['SDKV','DATA','TYPE','INDX'])
            self.assertEqual(report['item_entries'],3);self.assertEqual(report['nonzero_entries'],2)
            self.assertEqual(report['type_histogram'],{'1':1,'106':1})
            self.assertEqual(report['data_bytes'],64)
            self.assertFalse(report['geometry_decoded']);self.assertFalse(report['writer_available'])
    def test_rejects_bad_layout(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'bad.havok';path.write_bytes(branch('TAG0',[leaf('SDKV',b'1\0'),leaf('DATA',b'\0'*8)]))
            with self.assertRaisesRegex(ValueError,'缺少'):inspect(path)
            path2=Path(d)/'short.havok';path2.write_bytes(b'\x00\x01')
            with self.assertRaises(ValueError):inspect(path2)
            with self.assertRaises(ValueError):inspect(Path(d)/'missing.havok')
    def test_real_samples_if_present(self):
        samples=glob.glob(str(Path(__file__).resolve().parent.parent/'参考源码与素材'/'**'/'*.havok'),recursive=True)
        if not samples:self.skipTest('no local havok sample')
        report=inspect(samples[0])
        self.assertEqual(report['sdk_version'],'20200200')
        self.assertGreater(report['item_entries'],0)

if __name__=='__main__':unittest.main()
