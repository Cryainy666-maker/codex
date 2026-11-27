import hashlib
import json
import math
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import pauses


class PauseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'original.wav'
        self.output = self.root / '紧凑.wav'
        self.report = self.root / 'measurement.json'
        self.rate = 8000

    def pcm(self, segments, channels=1, bits=16):
        data = bytearray()
        for milliseconds, values in segments:
            for i in range(self.rate * milliseconds // 1000):
                for value in values:
                    value = value if i % 2 else -value
                    if bits == 8:
                        data.append(value + 128)
                    else:
                        data.extend(value.to_bytes(bits//8, 'little', signed=True))
        with wave.open(str(self.source), 'wb') as handle:
            handle.setparams((channels, bits//8, self.rate, 0, 'NONE', 'not compressed'))
            handle.writeframes(data)
        return bytes(data)

    def cli(self, verb, *args, ok=True):
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', pauses.__file__, verb,
                                 '--wav', str(self.source), *map(str,args)],
                                capture_output=True, encoding='utf-8', timeout=30)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return json.loads(result.stdout) if ok else result.stderr

    def test_cli_preserves_quiet_breath_and_both_stereo_channels_byte_for_byte(self):
        pcm = self.pcm([(200,(0,4500)),(1300,(0,0)),(150,(0,1)),(1350,(0,0)),(200,(4300,-4300))], 2)
        original = self.source.read_bytes()
        analysis = self.cli('analyze')
        self.assertEqual(list(self.root.iterdir()), [self.source])
        self.assertEqual(analysis['source_wav'], str(self.source.resolve()))
        self.assertEqual(analysis['source_sha256'], hashlib.sha256(original).hexdigest())
        self.assertEqual(len(analysis['pauses']), 1)
        pause = analysis['pauses'][0]
        self.assertEqual((pause['position'], pause['start_seconds'], pause['end_seconds']), ('internal', .2, 3.0))
        self.assertEqual([(s['start_seconds'],s['end_seconds']) for s in pause['removable_ranges']],
                         [(.42,1.28),(1.87,2.78)])
        self.assertEqual(analysis['potential_saving_seconds'], 1.77)
        receipt = self.cli('compact', '--output', self.output, '--report', self.report,
                           '--expect-sha256', analysis['source_sha256'], '--range', '1.87:2.78', '--range', '.42:1.28')
        self.assertEqual(receipt['protocol'], 'narration-compact/1')
        self.assertEqual((receipt['saved_seconds'],receipt['actual_seconds']), (1.77, 1.43))
        self.assertEqual(receipt['output_sha256'], hashlib.sha256(self.output.read_bytes()).hexdigest())
        self.assertEqual(json.loads(self.report.read_bytes()), receipt)
        self.assertEqual(self.source.read_bytes(), original)
        with wave.open(str(self.output),'rb') as out:
            self.assertEqual(out.getparams()[:4], (2,2,self.rate,11440))
            actual = out.readframes(out.getnframes())
        c1,c2 = receipt['cuts']
        self.assertEqual(actual, pcm[:c1['start_frame']*4] + pcm[c1['end_frame']*4:c2['start_frame']*4]
                         + pcm[c2['end_frame']*4:])

    def test_refuses_breath_clicks_edges_and_overlapping_selections(self):
        self.pcm([(200,(4000,)),(700,(0,)),(10,(1,)),(900,(0,)),(200,(5000,))])
        for cuts in (['.5:1.25'], ['.2:.45'], ['.44:.58','.47:.65'], ['0:20'], ['nan:1'], []):
            with self.subTest(cuts=cuts), self.assertRaises(ValueError):
                pauses.run('compact', self.source, output=self.output, ranges=cuts)
            self.assertFalse(self.output.exists())

    def test_lead_tail_and_all_quiet_are_reported_separately(self):
        self.pcm([(1050,(0,)),(200,(1234,)),(300,(0,)),(220,(2500,)),(1200,(0,))])
        analysis = pauses.run('analyze', self.source)
        self.assertEqual([p['position'] for p in analysis['pauses']], ['leading','trailing'])
        self.pcm([(1800,(0,))])
        analysis = pauses.run('analyze', self.source)
        self.assertEqual((analysis['status'], analysis['potential_saving_seconds']), ('quiet_entire_file', 0))
        self.assertEqual(analysis['pauses'][0]['position'],'entire_file')
        self.pcm([(200,(2500,)),(1600,(1,)),(200,(2500,))])
        analysis = pauses.run('analyze', self.source)
        self.assertEqual((analysis['status'], analysis['potential_saving_seconds']), ('analyzed', 0))
        self.assertEqual(len(analysis['pauses']), 1)
        self.assertEqual(analysis['pauses'][0]['removable_ranges'], [])

    def test_reviewed_noise_is_opt_in_and_does_not_bridge_a_quiet_breath(self):
        rng = random.Random(703)
        samples = bytearray()
        for i in range(self.rate*4):
            t = i / self.rate
            left = rng.randint(-8,8)
            right = rng.randint(-7,7)
            if t < .2 or t >= 3.8:
                left += round(4000*math.sin(2*math.pi*200*t))
            if 1.7 < t < 2.3:
                # Only the left channel breathes. Its peak remains below the quiet scan threshold.
                envelope = math.sin(math.pi*(t-1.7)/.6)
                left += round(22*envelope*math.sin(2*math.pi*113*t))
            samples.extend(struct.pack('<hh',left,right))
        with wave.open(str(self.source),'wb') as out:
            out.setparams((2,2,self.rate,0,'NONE',''))
            out.writeframes(samples)
        analysis = self.cli('analyze')
        pause = analysis['pauses'][0]
        self.assertEqual((pause['position'], analysis['potential_saving_seconds']), ('internal', 0))
        choices = pause['reviewable_room_tone_ranges']
        self.assertTrue(any(c['start_seconds'] <= .6 < .95 <= c['end_seconds'] for c in choices))
        self.assertTrue(any(c['start_seconds'] > 2.2 for c in choices))
        self.assertFalse(any(c['start_seconds'] < 2 < c['end_seconds'] for c in choices))
        self.assertGreater(analysis['reviewed_room_tone_saving_seconds'], 1)
        self.cli('compact','--output',self.output,'--range','.6:.95',ok=False)
        self.cli('compact','--output',self.output,'--reviewed-room-tone','--range','1.5:2.5',ok=False)
        self.cli('compact','--output',self.output,'--reviewed-room-tone','--range','.2:.5',ok=False)
        receipt = self.cli('compact','--output',self.output,'--reviewed-room-tone','--range','.6:.95')
        self.assertEqual(receipt['saved_seconds'], .35)
        self.assertEqual(receipt['cuts'][0]['mode'], 'reviewed_room_tone')
        with wave.open(str(self.output),'rb') as out:
            self.assertEqual(out.readframes(out.getnframes()), samples[:4800*4]+samples[7600*4:])

    def test_rising_low_noise_alone_cannot_be_adopted_as_room_tone(self):
        self.pcm([(200,(4500,))]+[(100,(n,)) for n in range(1,23)]+[(200,(4500,))])
        result=pauses.run('analyze', self.source)
        self.assertEqual(result['reviewed_room_tone_saving_seconds'], 0)
        with self.assertRaisesRegex(ValueError,'稳定底噪'):
            pauses.run('compact',self.source,output=self.output,ranges=['.65:1.35'],reviewed_room_tone=True)

    def test_original_derivative_and_existing_files_are_never_replaced(self):
        self.pcm([(250,(8000,)), (1500,(0,)), (250,(8000,))])
        source_bytes = self.source.read_bytes()
        with self.assertRaisesRegex(ValueError, '指纹'):
            pauses.run('compact', self.source, output=self.output, ranges=['.5:.9'], expected_sha256='0'*64)
        for output, report in ((self.source,None),(self.output,self.output),(self.output,self.source)):
            with self.assertRaisesRegex(ValueError, '新文件'):
                pauses.run('compact', self.source, output=output, ranges=['.5:.9'], report=report)
            self.assertFalse(self.output.exists())
        self.report.write_text('reserved')
        with self.assertRaisesRegex(ValueError,'新文件'):
            pauses.run('compact',self.source,output=self.output,ranges=['.5:.9'],report=self.report)
        pauses.run('compact',self.source,output=self.output,ranges=['.5:.9'])
        with self.assertRaisesRegex(ValueError,'新文件'):
            pauses.run('compact',self.source,output=self.output,ranges=['.5:.9'])
        renamed = self.root / 'renamed-original.wav'
        shutil.copyfile(self.output, renamed)
        with self.assertRaisesRegex(ValueError,'派生版'):
            pauses.run('compact',renamed,output=self.root/'third.wav',ranges=['.5:.6'])
        self.assertEqual(self.report.read_text(),'reserved')
        self.assertEqual(self.source.read_bytes(), source_bytes)

    def test_uncompressed_integer_and_float_files_keep_sample_format(self):
        for bits in (8, 24, 32):
            with self.subTest(bits=bits):
                self.pcm([(160,(1 << (bits-3),)),(1200,(0,)),(160,(1 << (bits-3),))],bits=bits)
                result=pauses.run('compact', self.source, output=self.root/f'{bits}.wav', ranges=['.5:.8'])
                with wave.open(result['output_wav'], 'rb') as out:
                    self.assertEqual(out.getsampwidth(),bits//8)
                    self.assertEqual(out.getnframes(),9760)
        codec=struct.pack('<HHIIHH',3,1,self.rate,self.rate*4,4,32)
        frames=struct.pack('<f',.5)*1600+b'\0'*38400+struct.pack('<f',-.25)*1600
        body=b'WAVE'+pauses._chunk(b'fmt ',codec)+pauses._chunk(b'data',frames)
        self.source.write_bytes(b'RIFF'+struct.pack('<I',len(body))+body)
        result=pauses.run('compact', self.source, output=self.output, ranges=['.5:.8'])
        self.assertEqual(result['actual_seconds'],1.3)
        self.assertIn(pauses._chunk(b'fmt ',codec),self.output.read_bytes())
        self.assertIn(pauses._chunk(b'fact',struct.pack('<I',10400)),self.output.read_bytes())

    def test_explicit_window_compacts_a_short_pause_without_changing_the_voices(self):
        raw = self.pcm([(2100,(5000,)),(730,(0,)),(2000,(4000,))])
        self.assertEqual(self.cli('analyze')['pauses'], [])
        analysis = self.cli('analyze','--target-seconds','4.45')
        self.assertEqual(analysis['target_window']['status'], 'digital_silence_candidates_may_fit')
        receipt = self.cli('compact','--output',self.output,'--target-seconds','4.45',
                           '--range','2.275:2.655')
        self.assertEqual((receipt['actual_seconds'],receipt['saved_seconds']), (4.45,.38))
        self.assertEqual(receipt['target_window']['status'],'within_target')
        with wave.open(str(self.output),'rb') as actual:
            cut = receipt['cuts'][0]
            self.assertEqual(actual.readframes(actual.getnframes()),
                             raw[:2*cut['start_frame']] + raw[2*cut['end_frame']:])
        self.assertAlmostEqual(len(raw) / (2*self.rate) - receipt['actual_seconds'], .38)

    def test_explicit_window_fails_when_safe_pauses_are_too_short(self):
        self.pcm([(8820,(5000,)),(5280,(0,)),(8820,(4000,))])
        r = self.cli('analyze','--target-seconds','15.072')
        self.assertEqual(r['source_seconds'],22.92)
        self.assertEqual(r['target_window']['status'],'pause_candidates_insufficient')
        self.assertEqual(r['target_window']['remaining_if_all_digital_cuts_seconds'],17.94)
        detail = self.cli('compact','--output',self.output,'--report',self.report,
                          '--target-seconds','15.072','--range','8.97:13.95',ok=False)
        self.assertIn('超过目标',detail)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.report.exists())
        self.assertEqual(self.cli('analyze','--target-seconds','30.048')['target_window']['status'],'within_target')

    def test_timing_preserves_low_breath_samples_and_validates_target(self):
        self.pcm([(200,(4500,)),(450,(0,)),(50,(1,)),(450,(0,)),(300,(4500,))])
        analysis=self.cli('analyze','--target-seconds','1.3')
        self.assertTrue(analysis['pauses'][0]['removable_ranges'])
        self.cli('compact','--output',self.output,'--target-seconds','1.3','--range','.5:.8',ok=False)
        self.assertFalse(self.output.exists())
        for target in ('nan','inf','0','-1'):
            self.assertIn('有限的正数',self.cli('analyze','--target-seconds',target,ok=False))
        self.pcm([(1400,(0,))])
        self.assertEqual(self.cli('analyze','--target-seconds','2')['target_window']['status'],'no_audible_recording')

    def test_corrupt_input_and_failed_report_do_not_leave_derivative(self):
        self.source.write_bytes(b'not audio')
        with self.assertRaises(ValueError):
            pauses.run('analyze', self.source)
        self.pcm([(200,(4000,)), (1400,(0,)), (200,(4000,))])
        original = self.source.read_bytes()
        with self.assertRaises(OSError):
            pauses.run('compact',self.source,output=self.output,ranges=['.5:.8'],
                       report=self.root/'missing'/'result.json')
        self.assertFalse(self.output.exists())
        self.assertEqual(self.source.read_bytes(), original)
        def change_source(*args):
            self.source.write_bytes(original+b'changed')
            return native(*args)
        native=pauses._compact
        with mock.patch.object(pauses,'_compact',side_effect=change_source), self.assertRaisesRegex(ValueError,'读取期间'):
            pauses.run('compact',self.source,output=self.output,ranges=['.5:.8'])
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()

