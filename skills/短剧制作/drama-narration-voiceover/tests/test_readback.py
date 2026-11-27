import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import readback


class ReadbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.wav = self.root / '句子.wav'
        with wave.open(str(self.wav), 'wb') as audio:
            audio.setparams((1, 2, 8000, 0, 'NONE', ''))
            audio.writeframes(b'\x00\x00' * 800)
        self.row = dict(id='EP01:42-58', language='es', text='El niño no salió.',
                        unit_id='EP01', episode='01', speaker_ids=['Ana'], source_range=[42,58],
                        wav=self.wav.name, wav_sha256=readback.file_sha(self.wav))
        self.table = self.root / '剪辑表.json'
        self.save()

    def save(self):
        self.table.write_text(json.dumps({'protocol':'narration-edit/1','project_id':'fixture',
                                          'rows':[self.row]}, ensure_ascii=False), encoding='utf8')

    def check(self, transcript=None, uncertain=None, human=None):
        engine = None if transcript is None else lambda path, lang: (transcript, uncertain or [])
        return readback.review_table(self.table, human=human, transcribe=engine)['rows'][0]

    def test_unicode_is_canonical_but_meaningful_differences_remain(self):
        self.assertEqual(readback.differences('¿El niño salió?', 'EL nin\u0303o salio\u0301.'), [])
        self.assertEqual(readback.differences('I’m here.','I\'m here!'), [])
        for expected, actual, flag in (
                ('El año terminó.', 'El ano terminó.', 'check_accent_or_spelling'),
                ('Él vive aquí.', 'El vive aquí.', 'check_accent_or_spelling'),
                ('Ana no llegó.', 'Ana llegó.', 'negation'),
                ("I didn't go.", 'I did go.', 'negation'),
                ("We're ready.", 'Were ready.', 'apostrophe_or_contraction'),
                ('Costó 30,50.', 'Costó 3,50.', 'number'),
                ('Son doce.', 'Son dos.', 'number'),
                ('I saw María.', 'I saw Marina.', 'possible_name'),
                ('I remember her name.', 'I remember her name, her name.', 'repetition'),
                ('One blue door.', 'One blue.', 'sentence_end')):
            with self.subTest(expected=expected):
                self.assertIn(flag, [f for d in readback.differences(expected,actual) for f in d['flags']])

    def test_words_match_is_distinct_from_listening_and_low_confidence(self):
        row = self.check('El niño no salió.')
        self.assertEqual(row['status'], 'transcript_match')
        self.assertNotIn('human', row)
        self.assertEqual(self.check('El niño no salió.', [{'heard':'niño'}])['status'], 'needs_listening')
        self.assertEqual(self.check('')['status'], 'needs_listening')
        self.assertEqual(self.check()['issues'][0]['code'], 'local_asr_unavailable')
        row = self.check('El niño salió.')
        self.assertIn('negation', row['issues'][0]['flags'])
        self.assertEqual(row['issues'][0]['expected'], 'no')

    def test_listener_decision_is_bound_to_current_sentence_owner_and_wav(self):
        pending = self.check('El niño salió.')
        human = {'protocol':'narration-listening/1','project_id':'fixture','rows':[{
            'id':self.row['id'], 'review_key':pending['review_key'], 'verdict':'match',
            'reviewer':'synthetic listener', 'note':'SYNTHETIC: heard the negation'}]}
        reviewed = self.check('El niño salió.', human=human)
        self.assertEqual(reviewed['status'], 'human_match')
        self.assertEqual(reviewed['issues'][0]['code'], 'words_differ')
        human['rows'][0]['verdict'] = 'mismatch'
        self.assertEqual(self.check(human=human)['status'], 'human_mismatch')
        self.row['speaker_ids'] = ['Eva']
        self.save()
        self.assertEqual(self.check(human=human)['issues'][-1]['code'], 'stale_listening_record')
        self.row['speaker_ids'] = ['Ana']
        self.row['text'] = 'El niño salió.'
        self.save()
        self.assertEqual(self.check(human=human)['status'], 'needs_listening')
        self.row['wav_sha256'] = '0' * 64
        self.save()
        self.assertEqual(self.check(human=human)['status'], 'audio_unavailable')

    def test_broken_missing_or_changing_wav_never_passes(self):
        def change(path, language):
            path.write_bytes(b'incomplete take')
            return self.row['text'], []
        row = readback.review_table(self.table, transcribe=change)['rows'][0]
        self.assertEqual(row['status'], 'audio_unavailable')
        self.assertNotIn('review_key', row)
        self.row['wav_sha256'] = hashlib.sha256(self.wav.read_bytes()).hexdigest()
        self.save()
        self.assertEqual(self.check()['issues'][0]['code'], 'unreadable_wav')
        self.row['wav'] = None
        self.save()
        self.assertEqual(self.check()['issues'][0]['code'], 'missing_wav')

    def test_one_bad_asr_row_does_not_break_the_batch(self):
        with patch.object(readback, 'local_engine', return_value=lambda path, lang: (_ for _ in ()).throw(TypeError('unsupported decoder'))):
            self.assertEqual(self.check()['issues'][0]['code'], 'transcription_failed')

    def test_manual_and_table_inputs_are_scoped(self):
        with self.assertRaises(ValueError):
            self.check(human={'protocol':'narration-listening/1','project_id':'other','rows':[]})
        data = readback.load_json(self.table)
        data['rows'].append(dict(self.row,id='second'))
        self.table.write_text(json.dumps(data), encoding='utf8')
        self.assertEqual([r['id'] for r in readback.review_table(self.table, ids=['second'])['rows']], ['second'])
        with self.assertRaises(ValueError):
            readback.review_table(self.table, ids=['missing'])
        data['rows'].append(self.row)
        self.table.write_text(json.dumps(data), encoding='utf8')
        with self.assertRaises(ValueError):
            readback.review_table(self.table)


if __name__ == '__main__':
    unittest.main()
