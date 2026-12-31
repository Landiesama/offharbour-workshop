"""Optional bass bank schema and periodic PCM DSP regressions."""
import struct
import tempfile
import unittest
import wave
from pathlib import Path
import numpy as np
from tank_workshop import j5_audio_bank as bank


def records(raw):
    hirc = dict(bank.chunks(raw))[b'HIRC']
    pos = 4
    result = {}
    for _ in range(struct.unpack_from('<I', hirc)[0]):
        kind, size = struct.unpack_from('<BI', hirc, pos)
        body = hirc[pos+5:pos+5+size]
        result[struct.unpack_from('<I', body)[0]] = (kind, body)
        pos += 5 + size
    assert pos == len(hirc)
    return result


class BassBankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.base = bank.build(output=cls.root/'base')
        cls.bass = bank.build(output=cls.root/'bass', bass=True)
        cls.original = records(Path(cls.base['bank']).read_bytes())
        cls.extended = records(Path(cls.bass['bank']).read_bytes())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_original_four_sounds_and_sniper_event_unchanged(self):
        for ident, (kind, body) in self.original.items():
            if kind == 2 or ident == bank.fnv('j5_jet_sniper'):
                self.assertEqual(self.extended[ident], (kind, body))
        self.assertEqual(self.base['voice_policy']['persistent_voices'], 4)
        self.assertEqual(self.bass['voice_policy']['persistent_voices'], 7)
        external = self.extended[bank.fnv('j5_jet_external')][1]
        self.assertEqual(external[4], 6)

    def test_fixed_pitch_gain_and_virtual_policy(self):
        for label, gain in [('bass', .18), ('sub', .12), ('rumble', .30)]:
            body = self.extended[bank.fnv('j5_jet_'+label+'_sound')][1]
            self.assertEqual(struct.unpack_from('<H', body, 74)[0], 1)
            ident, kind, accum, param, _, scaling, count = struct.unpack_from('<IBBBIBH', body, 76)
            self.assertEqual(ident, bank.fnv('j5_jet_'+label+'_gain'))
            self.assertEqual((kind, accum, param, scaling, count), (0, 2, 0, 2, 2))
            self.assertEqual(struct.unpack_from('<ffI', body, 90), (0., -1., 4))
            self.assertEqual(struct.unpack_from('<ffI', body, 102), (1., 0., 4))
            self.assertNotIn(struct.pack('<I', bank.fnv('j5_jet_pitch')), body)
            self.assertTrue(body[66] & 0x10)
            self.assertEqual((body[67], body[70]), (1, 0))
            self.assertEqual(struct.unpack_from('<i', body, 38)[0], 0)
            self.assertAlmostEqual(struct.unpack_from('<f', body, 34)[0], 20*np.log10(gain), places=5)

    def test_derived_pcm_lowpass_headroom_and_seam(self):
        for entry in self.bass['sources'][4:]:
            self.assertFalse(entry['pcm_unchanged'])
            self.assertTrue(entry['derived'])
            self.assertLessEqual(entry['peak'], .600001)
            with wave.open(entry['source'], 'rb') as stream:
                rate = stream.getframerate()
                samples = np.frombuffer(stream.readframes(stream.getnframes()), dtype='<i2')/32768.
            power = np.abs(np.fft.rfft(samples))**2
            freq = np.fft.rfftfreq(len(samples), 1/rate)
            self.assertLess(power[freq > 1000].sum()/power.sum(), .0001)
            self.assertLess(abs(samples[-1]-samples[0]), .025)
            self.assertLess(abs(samples.mean()), .0001)


    def test_rumble_is_broadband_low_and_audible(self):
        entry = self.bass['sources'][6]
        self.assertTrue(entry['synthetic'])
        self.assertGreaterEqual(entry['rms'], .15)
        self.assertLessEqual(entry['rms'], .20)
        self.assertLessEqual(entry['peak'], .500001)
        with wave.open(entry['source'], 'rb') as stream:
            rate = stream.getframerate()
            samples = np.frombuffer(stream.readframes(stream.getnframes()), dtype='<i2') / 32768.
        power = np.abs(np.fft.rfft(samples)) ** 2
        freq = np.fft.rfftfreq(len(samples), 1. / rate)
        self.assertLess(power[(freq < 25.) | (freq > 140.)].sum()/power.sum(), 1e-6)
        self.assertLess(power.max()/power.sum(), .025)

    def test_actual_throttle_gain_peak_bounds(self):
        peaks = []
        for row in self.bass['sources']:
            with wave.open(row['source'], 'rb') as stream:
                samples = np.frombuffer(stream.readframes(stream.getnframes()), dtype='<i2') / 32768.
            peaks.append(row['gain'] * float(np.max(np.abs(samples))))
        for throttle in (.5, .75, 1.):
            bass_gain = max(0., (throttle - .5)/.5)
            sub_gain = max(0., (throttle - .9)/.1)
            external_gain = 1. - .2*bass_gain
            bound = sum(peaks[:3])*external_gain + peaks[4]*bass_gain + peaks[5]*sub_gain + peaks[6]*bass_gain
            self.assertLess(bound, 1.)


if __name__ == '__main__':
    unittest.main()
