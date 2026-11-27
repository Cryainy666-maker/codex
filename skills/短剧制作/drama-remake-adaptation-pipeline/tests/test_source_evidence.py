import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('source_evidence', HERE / 'scripts' / 'source_evidence.py')
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)
WORK = Path(os.environ.get('SOURCE_EVIDENCE_TEST_WORK') or tempfile.gettempdir())
TOOLS = Path(os.environ.get('FFMPEG_SKILL_SCRIPTS') or HERE.parent / 'ffmpeg-skill' / 'scripts')


class CoverageTests(unittest.TestCase):
    def test_interval_faults_and_rounding(self):
        meta = {'duration': 2.0, 'time_base': '1/10240'}
        source.coverage([(0, 1), (1, 2)], [], meta)
        source.coverage([(0, 0.5), (1, 2)], [(0.5, 1)], meta)
        for spans, code in [([(0.1, 2)], 'GAP'), ([(0, .5), (.6, 2)], 'GAP'),
                            ([(0, 1.9)], 'GAP'), ([(0, 1.1), (1, 2)], 'OVERLAP'),
                            ([(0, 2), (0, 2)], 'OVERLAP'), ([(0, 2.1)], 'INVALID'),
                            ([(False, 2)], 'INVALID'), ([(0, float('nan'))], 'INVALID')]:
            with self.subTest(spans=spans), self.assertRaisesRegex(ValueError, code):
                source.coverage(spans, [], meta)

    def test_legacy(self):
        self.assertEqual(source.validate_source_evidence({}, 'x')['status'], 'LEGACY_UNVERIFIED')
        self.assertEqual(source.validate_source_evidence({}, 'x')['files'], [])
        with self.assertRaisesRegex(ValueError, 'SOURCE_EVIDENCE_REQUIRED'):
            source.validate_source_evidence({}, 'x', required=True)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe') and TOOLS.is_dir(), 'FFmpeg tools required')
class MediaIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = WORK / ('run-' + uuid.uuid4().hex[:10]); cls.root.mkdir(parents=True)
        cls.video = cls.root / 'source.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=160x120:rate=10:duration=2',
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-n', str(cls.video)], check=True)
        cls.map_path = cls.root / 'map.json'
        cls.mapping = {'protocol': 'remake-source-map/1', 'project_id': 'synthetic', 'entries': [
            {'id': 'event1', 'source_shots': [
                {'id': 'shot1', 'video': source.ref(cls.video), 'start': 0, 'end': 1},
                {'id': 'shot2', 'video': source.ref(cls.video), 'start': 1, 'end': 2}]}]}
        cls.map_path.write_text(json.dumps(cls.mapping), encoding='utf-8')
        cls.out = cls.root / 'evidence-v01'
        cls.result = source.prepare(cls.map_path, cls.out, TOOLS)
        cls.mapping['source_evidence'] = cls.result['source_evidence']

    def test_preparation_and_validation(self):
        result = source.validate_source_evidence(self.mapping, self.map_path, project_id='synthetic',
            expected_videos=[source.ref(self.video)], required=True)
        self.assertEqual(result['status'], 'PASS')
        self.assertFalse(result['content_review_performed'])
        self.assertIn(str(self.video.resolve()), result['files'])
        self.assertAlmostEqual(result['videos'][0]['duration'], 2.0)
        self.assertEqual(json.loads(self.map_path.read_text())['entries'], self.mapping['entries'])
        with self.assertRaisesRegex(ValueError, 'SOURCE_EVIDENCE_OUTPUT_EXISTS'):
            source.prepare(self.map_path, self.out, TOOLS)

    def test_evidence_and_shot_tampering(self):
        changed = copy.deepcopy(self.mapping)
        changed['entries'][0]['source_shots'][0]['end'] = .8
        with self.assertRaisesRegex(ValueError, 'SELECTED_CLIPS_MISMATCH'):
            source.validate_source_evidence(changed, self.map_path, required=True)
        with self.assertRaisesRegex(ValueError, 'VIDEO_DUPLICATE'):
            source.validate_source_evidence(self.mapping, self.map_path,
                expected_videos=[source.ref(self.video), source.ref(self.video)], required=True)

    def test_exclusions_need_real_decision(self):
        changed = copy.deepcopy(self.mapping)
        changed['entries'][0]['source_shots'][1]['start'] = 1.2
        evidence = json.loads(Path(changed['source_evidence']['path']).read_text(encoding='utf-8'))
        decision = self.root / 'decision.txt'
        decision.write_text('Synthetic decision: exclude 1.0 to 1.2 seconds.', encoding='utf-8')
        evidence['videos'][0]['exclusions'] = [{'start': 1, 'end': 1.2, 'reason': 'synthetic', 'decision': source.ref(decision)}]
        evidence_path = self.root / 'excluded-evidence.json'
        evidence_path.write_text(json.dumps(evidence), encoding='utf-8')
        changed['source_evidence'] = source.ref(evidence_path)
        self.assertEqual(source.validate_source_evidence(changed, self.map_path, required=True)['status'], 'PASS')
        decision.write_text('changed', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'REF_MISSING_OR_CHANGED'):
            source.validate_source_evidence(changed, self.map_path, required=True)

    def test_cli_prepares_new_version(self):
        cmd = [sys.executable, str(HERE / 'scripts' / 'source_evidence.py'), 'prepare', '--map', str(self.map_path),
               '--work', str(self.root), '--version', 'cli-v01', '--shot-id', 'shot2', '--ffmpeg-skill-scripts', str(TOOLS)]
        done = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', check=True)
        result = json.loads(done.stdout)
        self.assertFalse(result['reviewed'])
        changed = copy.deepcopy(self.mapping); changed['source_evidence'] = result['source_evidence']
        self.assertEqual(source.validate_source_evidence(changed, self.map_path, required=True)['status'], 'PASS')
        self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)

    def test_vfr_frame_times(self):
        vfr = self.root / 'vfr.mkv'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=160x120:rate=10:duration=2',
                        '-vf', "setpts='if(lt(N,10),N/(10*TB),(1+(N-10)/5)/TB)'", '-fps_mode', 'vfr',
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-n', str(vfr)], check=True)
        result = source.probe_video(vfr)
        self.assertEqual(result['duration_basis'], 'decoded_tail_pts')
        self.assertGreater(result['duration'], 2.5)
        self.assertLess(result['duration'], 3.1)

    def test_excluded_entire_video_and_path_alias(self):
        other = self.root / 'other.mp4'; shutil.copyfile(self.video, other)
        result = source.prepare(self.map_path, self.root / 'with-extra-v01', TOOLS, extra_videos=[other])
        evidence_path = Path(result['source_evidence']['path'])
        evidence = json.loads(evidence_path.read_text(encoding='utf-8'))
        decision = self.root / 'entire-exclusion.txt'
        decision.write_text('Synthetic: exclude this whole video.', encoding='utf-8')
        evidence['videos'][1]['exclusions'] = [{'start': 0, 'end': 2, 'reason': 'synthetic', 'decision': source.ref(decision)}]
        new_path = self.root / 'with-extra-decided.json'
        new_path.write_text(json.dumps(evidence), encoding='utf-8')
        changed = copy.deepcopy(self.mapping); changed['source_evidence'] = source.ref(new_path)
        result = source.validate_source_evidence(changed, self.map_path,
            expected_videos=[source.ref(self.video), source.ref(other)], required=True)
        self.assertEqual(result['videos'][1]['exclusion_count'], 1)
        alias = self.root / 'hardlink.mp4'; os.link(self.video, alias)
        with self.assertRaisesRegex(ValueError, 'VIDEO_DUPLICATE'):
            source.validate_source_evidence(self.mapping, self.map_path,
                expected_videos=[source.ref(self.video), source.ref(alias)], required=True)


if __name__ == '__main__':
    unittest.main()
