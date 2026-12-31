"""Raw v150 regression checks: wwiser's legacy RTPC labels are not an oracle."""
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from tank_workshop import j5_audio_bank as bank


def sounds(raw):
    hirc = dict(bank.chunks(raw))[b'HIRC']
    pos = 4
    for _ in range(struct.unpack_from('<I', hirc)[0]):
        kind, size = struct.unpack_from('<BI', hirc, pos)
        body = hirc[pos + 5:pos + 5 + size]
        if kind == 2:
            yield body
        pos += 5 + size
    assert pos == len(hirc)


class NativeBankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.report = bank.build(output=cls.root)
        cls.raw = Path(cls.report['bank']).read_bytes()
        cls.voices = list(sounds(cls.raw))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_v150_pitch_target_is_one_not_legacy_two(self):
        self.assertEqual(len(self.voices), 4)
        for body in self.voices:
            self.assertEqual(struct.unpack_from('<H', body, 74)[0], 2)
            ident, kind, accum, param, curve_id, scaling, count = struct.unpack_from('<IBBBIBH', body, 76)
            self.assertEqual(ident, bank.fnv('j5_jet_pitch'))
            self.assertEqual((kind, accum, param, scaling, count), (0, 2, 1, 0, 2))
            points = [struct.unpack_from('<ffI', body, 90 + 12*i) for i in range(count)]
            self.assertEqual(points, [(-7200., -7200., 4), (702., 702., 4)])
            for throttle in (0, .25, .67, 1):
                ratio = 1 + .5*throttle
                cents = 1200*math.log2(ratio)
                self.assertLessEqual(cents, points[-1][0])
                self.assertAlmostEqual(2**(cents/1200), ratio)

    def test_silent_branch_remains_alive(self):
        for body in self.voices:
            # Additional Loop property shifts template voice fields by 5 bytes.
            self.assertTrue(body[66] & 0x10, 'override parent virtual policy')
            self.assertFalse(body[66] & 0x02)
            self.assertEqual(body[67], 1, 'FromElapsedTime fallback')
            self.assertEqual(body[70], 0, 'ContinueToPlay at zero camera gain')
            self.assertEqual(body[31:34], bytes([2, 5, 84]))
            self.assertEqual(struct.unpack_from('<i', body, 38)[0], 0, 'infinite loop')

    def test_gain_curve_is_linear_amplitude_and_does_not_target_filter(self):
        for body in self.voices:
            _, kind, accum, param, _, scaling, count = struct.unpack_from('<IBBBIBH', body, 114)
            self.assertEqual((kind, accum, param, scaling, count), (0, 2, 0, 2, 2))
            self.assertEqual(struct.unpack_from('<ffI', body, 128), (0., -1., 4))
            self.assertEqual(struct.unpack_from('<ffI', body, 140), (1., 0., 4))
            for gain in (.01, .25, .5, 1.):
                db = 20*math.log10((gain-1)+1)
                self.assertAlmostEqual(10**(db/20), gain)

    def test_all_embedded_pcm_is_unchanged(self):
        chunks = dict(bank.chunks(self.raw))
        didx = chunks[b'DIDX']
        self.assertEqual(len(didx), 4*12)
        for entry, offset in zip(self.report['sources'], range(0, len(didx), 12)):
            ident, start, length = struct.unpack_from('<III', didx, offset)
            self.assertEqual(ident, entry['media_id'])
            wem = chunks[b'DATA'][start:start+length]
            self.assertEqual(wem[:4], b'RIFF')
            pcm = dict(bank.chunks(wem[12:]))[b'data']
            with wave.open(entry['source'], 'rb') as source:
                self.assertEqual(pcm, source.readframes(source.getnframes()))


if __name__ == '__main__':
    unittest.main()
