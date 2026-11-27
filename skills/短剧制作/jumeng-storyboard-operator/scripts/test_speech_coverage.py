import unittest
import json
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch
from speech_coverage import diagnose, digest, inspect


class CoverageTests(unittest.TestCase):
    def test_unknown_and_empty_are_distinct(self):
        self.assertEqual(diagnose(None, 10, False)['status'], 'UNKNOWN_ASR')
        result = diagnose([], 10, True)
        self.assertEqual(result['recognized_seconds'], 0)
        self.assertEqual(result['unrecognized_intervals'][0]['position'], 'entire')
        self.assertEqual(result['first_vo_status'], 'UNKNOWN_ACTUAL_VOICE_TYPE_MAPPING')
        self.assertEqual(diagnose([], None, True)['status'], 'UNKNOWN_ACTUAL_DURATION')

    def test_full_overlap_clipping_and_tail(self):
        full = diagnose([{'start': -1, 'end': 5}, {'start': 4, 'end': 11}], 10, True)
        self.assertEqual(full['recognized_fraction'], 1)
        self.assertEqual(full['unrecognized_intervals'], [])
        self.assertEqual(len(full['warnings']), 2)
        tail = diagnose([{'start': 0.1, 'end': 9.9}], 10, True)
        self.assertEqual([g['position'] for g in tail['unrecognized_intervals']], ['start', 'end'])
        self.assertEqual(tail['unrecognized_intervals'][-1]['duration'], 0.1)

    def test_micro_gap_does_not_disappear_or_double_count(self):
        result = diagnose([{'start': 1, 'end': 2}, {'start': 2.01, 'end': 3}], 4, True)
        self.assertEqual(result['recognized_seconds'], 1.99)
        self.assertEqual(result['unrecognized_intervals'][1]['duration'], 0.01)

    def test_invalid_and_unknown_type(self):
        self.assertEqual(diagnose([{'start': 3, 'end': 2}], 4, True)['status'], 'UNKNOWN_ASR_INTERVALS')
        self.assertIsNone(diagnose([{'start': 1, 'end': 2}], 4, True)['first_vo_seconds'])
        rows = [{'start': 1, 'end': 2}, {'start': 2, 'end': 3,
                 'actual_speech_type': 'VO', 'actual_speech_type_evidence': 'reviewed actual audio'}]
        self.assertIsNone(diagnose(rows, 4, True)['first_vo_seconds'])
        rows[0].update(actual_speech_type='dialogue', actual_speech_type_evidence='reviewed actual audio')
        self.assertEqual(diagnose(rows, 4, True)['first_vo_seconds'], 2)
        rows[0]['actual_speech_type_evidence'] = ''
        self.assertIsNone(diagnose(rows, 4, True)['first_vo_seconds'])

    def test_inspect_correspondence_and_timing(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            media, report, probe = base / 'media', base / 'asr.json', base / 'ffprobe'
            media.write_bytes(b'media')
            data = {'source': str(media), 'source_sha256': digest(media),
                    'status': 'ASR_ONLY_NOT_EAR_LISTENED', 'segments': [{'start': 1, 'end': 2}],
                    'decoded_duration_seconds': 4, 'settings': {'time_origin': '原素材0秒'}}
            result = {'format': {'duration': '4', 'start_time': '0'},
                      'streams': [{'codec_type': 'audio', 'start_time': '0'}]}
            report.write_text(json.dumps(data), encoding='utf-8')
            with patch('speech_coverage.subprocess.run') as run:
                run.return_value.stdout = json.dumps(result).encode()
                self.assertEqual(inspect(report, probe)['diagnosis']['first_speech_seconds'], 1)
                self.assertEqual(run.call_args.kwargs['timeout'], 30)
                result['format'].pop('start_time')
                run.return_value.stdout = json.dumps(result).encode()
                checked = inspect(report, probe)
                self.assertEqual(checked['actual_format_duration_seconds'], 4)
                self.assertIsNone(checked['format_start_seconds'])
                self.assertEqual(checked['diagnosis']['status'], 'UNKNOWN_ASR_TIME_ALIGNMENT')
                result['format']['start_time'] = '1'
                run.return_value.stdout = json.dumps(result).encode()
                checked = inspect(report, probe)
                self.assertEqual(checked['actual_format_duration_seconds'], 4)
                self.assertEqual(checked['format_start_seconds'], 1)
                self.assertEqual(checked['diagnosis']['status'], 'UNKNOWN_ASR_TIME_ALIGNMENT')
                result['format']['start_time'] = '0'
                result['streams'][0]['start_time'] = '1'
                run.return_value.stdout = json.dumps(result).encode()
                checked = inspect(report, probe)
                self.assertEqual(checked['actual_format_duration_seconds'], 4)
                self.assertEqual(checked['first_audio_start_seconds'], 1)
                self.assertEqual(checked['diagnosis']['status'], 'UNKNOWN_ASR_TIME_ALIGNMENT')
                result['streams'][0].pop('start_time')
                run.return_value.stdout = json.dumps(result).encode()
                checked = inspect(report, probe)
                self.assertEqual(checked['actual_format_duration_seconds'], 4)
                self.assertIsNone(checked['first_audio_start_seconds'])
                self.assertEqual(checked['diagnosis']['status'], 'UNKNOWN_ASR_TIME_ALIGNMENT')
                result['streams'][0]['start_time'] = '0'
                result['format']['duration'] = 'invalid'
                run.return_value.stdout = json.dumps(result).encode()
                checked = inspect(report, probe)
                self.assertIsNone(checked['actual_format_duration_seconds'])
                self.assertEqual(checked['diagnosis']['status'], 'UNKNOWN_ACTUAL_DURATION')
                result['format']['duration'] = '4'
                run.return_value.stdout = json.dumps(result).encode()
                data['decoded_duration_seconds'] = 9
                report.write_text(json.dumps(data), encoding='utf-8')
                self.assertEqual(inspect(report, probe)['diagnosis']['status'], 'UNKNOWN_ASR_TIME_ALIGNMENT')
                data['source_sha256'] = 'incorrect'
                report.write_text(json.dumps(data), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'hash do not match'):
                    inspect(report, probe)
                data['source_sha256'] = digest(media)
                report.write_text(json.dumps(data), encoding='utf-8')
                run.side_effect = subprocess.CalledProcessError(1, 'ffprobe')
                with self.assertRaises(subprocess.CalledProcessError):
                    inspect(report, probe)
                run.side_effect = subprocess.TimeoutExpired('ffprobe', 30)
                with self.assertRaises(subprocess.TimeoutExpired):
                    inspect(report, probe)


if __name__ == '__main__':
    unittest.main()
