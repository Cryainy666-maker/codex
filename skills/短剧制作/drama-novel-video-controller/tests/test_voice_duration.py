import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import controller as c
import voice_library as v

class VoiceDurationTests(unittest.TestCase):
    def test_source_video_accepts_short_sample_and_existing_ten_seconds(self):
        for frames in (120, 144, 192, 240, 241):
            streams = [{'codec_type':'video','duration_ts':frames,'time_base':'1/24','avg_frame_rate':'24/1'}]
            with self.subTest(frames=frames), patch.object(v, 'probe_media', return_value=streams):
                self.assertAlmostEqual(v.source_duration(Path(__file__), Path(__file__)), frames / 24)

    def test_source_video_rejects_over_maximum_and_keeps_audio_maximum(self):
        streams = [{'codec_type':'video','duration_ts':242,'time_base':'1/24','avg_frame_rate':'24/1'}]
        with patch.object(v, 'probe_media', return_value=streams), self.assertRaises(ValueError):
            v.source_duration(Path(__file__), Path(__file__))
        for seconds in (6, 10):
            with patch.object(v, 'verify_voice_media', return_value={'duration_seconds':seconds}):
                self.assertEqual(v.measure(Path(__file__), v.SAMPLE_CONTRACT, Path(__file__), Path(__file__))['duration_seconds'], seconds)
        with patch.object(v, 'verify_voice_media', return_value={'duration_seconds':10.04}), self.assertRaises(ValueError):
            v.measure(Path(__file__), v.SAMPLE_CONTRACT, Path(__file__), Path(__file__))

    def test_professional_reservation_fingerprint_accepts_current_planned_length(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            def write(name, value):
                p = base / name
                p.write_text(json.dumps(value), encoding='utf8')
                return {'path':str(p), 'sha256':c.digest(p)}
            prompt = write('prompt.txt', 'SYNTHETIC voice prompt')
            row = {'id':'voice_person','eligible_image_ids':['person_image']}
            data = {'source_image_id':'person_image','voice_prompt':prompt}
            for seconds in (5, 6, 8, 10, 4, 11, True):
                resource = write('resources.json', {'voice_routes':[{'id':'voice_person','design':{
                    'mode':'sample_prompt','description':'SYNTHETIC','target_seconds':seconds,
                    'sample_lines':['SYNTHETIC first.', 'SYNTHETIC second.'],
                    'video':{'contract':'voice-video/2'}}}]})
                project = write('project.json', {'resources':resource})
                state = {'freeze':{'mode':'professional','prompt_project':project}}
                with self.subTest(seconds=seconds), patch.object(c, 'check_review', return_value={'file':{'sha256':'1'*64}}):
                    if type(seconds) in (int, float) and 5 <= seconds <= 10:
                        self.assertEqual(len(c.authoritative_design(state, row, 'voice', data)), 64)
                    else:
                        with self.assertRaises(ValueError):
                            c.authoritative_design(state, row, 'voice', data)


    def test_imported_audio_has_searchable_profile_and_stable_id(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            audio = base / 'provided.mp3'
            audio.write_bytes(b'synthetic library test')
            evidence = base / 'review.txt'
            evidence.write_text('SYNTHETIC review fixture', encoding='utf8')
            audio_ref = v.file_ref(audio)
            data = dict(sample_contract=v.SAMPLE_CONTRACT, file=audio_ref, language='English',
                        accent='American', mode='dialogue', description='clear and low',
                        emotion='relaxed', gender='female', age_range='25–35',
                        source={'kind':'provided_audio','project_id':'example','audio':audio_ref},
                        auditory_review={'status':'pass','subject_sha256':audio_ref['sha256'],
                                         'reviewer':'SYNTHETIC','scope':'fixture','evidence':v.file_ref(evidence)})
            with patch.object(v, 'measure', return_value={'duration_seconds':5.8}), patch.object(v, 'source_duration') as probe_video:
                first = v.add(base/'library', data, None, None)
                again = v.add(base/'library', dict(data, source=dict(data['source'], project_id='other')), None, None)
                self.assertEqual(first, again)
                self.assertEqual(first['id'], audio_ref['sha256'])
                self.assertEqual(Path(first['file']['path']).read_bytes(), audio.read_bytes())
                self.assertEqual(v.search(base/'library', ['American','female','25–35'])[0]['id'], first['id'])
                self.assertEqual(v.search(base/'library', ['Australian']), [])
                probe_video.assert_not_called()
                with self.assertRaisesRegex(ValueError, 'CURRENT_LISTENING_REVIEW'):
                    v.add(base/'library', dict(data, auditory_review={'status':'pending'}), None, None)
                missing = dict(data)
                missing.pop('age_range')
                with self.assertRaisesRegex(ValueError, 'LISTENING_PROFILE_REQUIRED'):
                    v.add(base/'library', missing, None, None)
                generated = dict(missing, source={'kind':'generated_video','project_id':'example'})
                with self.assertRaisesRegex(ValueError, 'LISTENING_PROFILE_REQUIRED'):
                    v.add(base/'library', generated, None, None)
                video = base/'video.mp4'
                video.write_bytes(b'SYNTHETIC source video')
                legacy = {key:value for key,value in data.items() if key not in v.LISTENING_FIELDS}
                legacy['source'] = {'project_id':'example','task_id':'synthetic','video':v.file_ref(video),
                                    'prompt':v.file_ref(evidence)}
                probe_video.return_value = 6
                old = v.add(base/'old-library', legacy, None, None)
                self.assertEqual(old['source_video_seconds'], 6)
                self.assertEqual(v.search(base/'old-library', ['English'])[0]['id'], old['id'])
                other = base/'wrong.mp3'
                other.write_bytes(b'other audio')
                with self.assertRaisesRegex(ValueError, 'PROVIDED_AUDIO_MISMATCH'):
                    v.add(base/'library', dict(data, source=dict(data['source'], audio=v.file_ref(other))), None, None)

    def test_archive_index_search_get_and_file_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            library = base / 'library'
            library.mkdir()
            rows = []
            for filename, code, payload in (
                    ('one.mp3', 'Audio1001', b'first'),
                    ('two.mp3', 'Audio1002', b'second'),
                    ('no-id.wav', '', b'third'),
                    ('bad.mp3', 'Audio9999', b'wrong digest'),
                    ('../outside.mp3', 'Audio9998', b'outside'),
                    ('missing.mp3', 'Audio9997', None)):
                media = library / filename
                if payload is not None:
                    media.write_bytes(payload)
                rows.append({'语种':'西语', '年龄性别':'女生', '项目':'原剧',
                             '角色':'同名角色', '来源':f'原档/{code}Role.mp3' if code else '原档/角色.wav',
                             '库内路径':filename, 'SHA256':c.digest(media) if payload is not None else 'b'*64,
                             '时长秒':'4.064', '分类依据':'已有归档索引'})
            rows[3]['SHA256'] = 'a'*64
            index = library / v.ARCHIVE_INDEX
            with index.open('w', encoding='utf-8-sig', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            fingerprint = c.digest(index)
            matches = v.search(library, ['西语', '同名角色'])
            self.assertEqual([row['id'] for row in matches], [row['SHA256'] for row in rows[:3]])
            self.assertEqual(len(v.search(library, ['audio1001', '原剧'])), 1)
            self.assertEqual(v.search(library, ['Audio100']), [])
            self.assertEqual(matches[2]['audio_codes'], [])
            self.assertEqual(matches[0]['availability'], 'candidate')
            self.assertEqual(v.get(library, matches[0]['id']), matches[0])
            self.assertEqual(c.digest(index), fingerprint)
            with self.assertRaisesRegex(ValueError, 'VOICE_LIBRARY_ENTRY_NOT_FOUND'):
                v.get(library, rows[3]['SHA256'])

if __name__ == '__main__':
    unittest.main()

