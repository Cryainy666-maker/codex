"""Offline regression for the adopted script CLI, separate from generation and media review."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from synthetic_intake import make as synthetic_intake
from test_first_draft import pw


def cli(*args):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        status = pw.main(list(map(str, args)))
    return status, json.loads(output.getvalue())


class ScriptMasterTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.project = self.root / 'work'
        self.source = self.root / 'source.json'
        self.raw = [
            {'episode': 1, 'segment': 'A', 'scenes': [
                {'heading_en': 'Kitchen', 'beats': [
                    {'type':'action', 'en':'Ana puts the cup down.', 'zh':'安娜放下杯子。'},
                    {'type':'vo', 'speaker':'a', 'en':'I waited.  Then I called.'},
                    {'type':'dialogue', 'speaker':'a', 'en':'Hello?'},
                    {'type':'offscreen', 'speaker':'b', 'en':'Hello!'},
                    {'type':'os', 'speaker':'a', 'en':'Was it him?'}]},
                {'segment':'B', 'heading_en':'Hallway', 'beats':[{'type':'os', 'speaker':'b', 'en':'Perhaps.'}]}]},
            {'episode': 2, 'segment':'A', 'scenes': [
                {'heading_en':'At the table', 'beats':[{'type':'dialogue', 'speakers':['a','b'], 'en':'We agree.'}]}]},
            {'episode': 3, 'segment':'A', 'scenes': [
                {'beats':[{'type':'action', 'en':'She leaves.'}]}]}]
        for episode in self.raw:
            episode['production_language'] = 'en'

    def initialize(self, mode=pw.DIALOGUE_ONLY):
        pw.write(self.source, self.raw)
        names = self.root / 'names.json'
        pw.write(names, {'a':{'name':'Ana', 'name_en':'Ana'}, 'b':{'name':'Bo', 'name_en':'Bo'}})
        assets = self.root / 'assets.json'
        pw.write(assets, {'protocol':'prompt-assets/1', 'project_id':'series', 'items':[]})
        language = self.raw[0]['production_language']
        intake = synthetic_intake(self.source, 'series', language)
        status, report = cli('init', '--project-id', 'series', '--out', self.project, '--script', self.source,
            '--names', names, '--assets', assets, '--workflow-intake', intake, '--production-language', language,
            '--decision', self.root/'synthetic_intake_evidence.txt', '--speech-output', mode)
        self.assertEqual(status, 0, report)

    def master(self, episodes='1,2,3', *args):
        return cli('script-master', '--project', self.project, '--episodes', episodes, *args)

    def test_source_order_exact_ranges_all_types_and_old_narration_parity(self):
        self.initialize()
        outfile = self.root / 'master.json'
        status, master = self.master('3,2,1', '--out', outfile)
        self.assertEqual(status, 0, master)
        self.assertEqual(master, pw.load(outfile))
        self.assertEqual(self.master()[1], master)
        self.assertEqual(master['episodes'], [1,2,3])
        self.assertEqual(self.master('1,2,3','--out',outfile)[0], 1)
        self.assertEqual(master, pw.load(outfile))
        self.assertRegex(master['snapshot'], '^[a-f0-9]{64}$')
        rows = master['rows']
        self.assertEqual([r['type'] for r in rows],
                         ['action','vo','vo','dialogue','offscreen','os','os','dialogue','action'])
        self.assertEqual(''.join(r['text'] for r in rows[1:3]), 'I waited.  Then I called.')
        for marker in ['安娜放下杯子。\n【旁白｜Ana】I waited.', '【对白｜Ana、Bo】We agree.',
                       '【画外对白｜Bo】Hello!', '【内心｜Ana】Was it him?', '第3集 A段\nShe leaves.']:
            self.assertIn(marker, master['readable_text'])
        self.assertEqual(rows[6]['description'], 'Hallway')
        status, old = cli('narration-context', '--project', self.project / 'project.json')
        self.assertEqual(status, 0, old)
        self.assertEqual(old['input_sha256'], master['narration_input_sha256'])
        selected = [r for r in rows if r['type'] in ('vo','os')]
        original = old['post_narration']['sentences']
        self.assertEqual(len(selected), len(original))
        for full, expected in zip(selected, original):
            for field in ('unit_id','source_pointer','source_range','text','speaker_ids',
                          'type','break_before','language','segment'):
                self.assertEqual(full[field], expected[field])
        self.assertTrue(selected[2]['break_before'])
        self.assertEqual(self.master('4')[0], 1)
        self.assertEqual(self.master('1,01')[0], 1)
        self.assertIn('OUTPUT_IS_LAYOUT_INPUT', str(self.master('1','--out', self.project/'script-master-layout.json')[1]))
        self.source.write_text('[]', encoding='utf-8')
        self.assertEqual(self.master()[0], 1)

    def test_old_segments_require_real_unit_assignment_and_current_source(self):
        del self.raw[2]['segment']
        self.initialize(pw.GENERATED_SPEECH)
        self.assertEqual(self.master('2')[0], 0)
        self.assertIn('SCRIPT_MASTER_SEGMENT_REQUIRED', str(self.master()[1]))
        path = self.project/'script-master-layout.json'
        project = pw.load(self.project/'project.json')
        layout = {'schema':'script-master-layout/1','project_id':'series',
                  'script_sha256':project['sources']['script']['sha256'],
                  'segments':[{'episode':3,'segment':'A','unit_ids':['EP03_S01_B001']}]}
        pw.write(path, layout)
        status, master = self.master()
        self.assertEqual(status, 0, master)
        self.assertIsNone(master['narration_input_sha256'])
        self.assertEqual(master['rows'][-1]['type'],'action')
        group = layout['segments'][0]
        group['unit_ids'].append('EP03_S01_B001')
        pw.write(path, layout)
        self.assertIn('LAYOUT_UNIT_INVALID', str(self.master()[1]))
        group.update(episode=1,segment='B',unit_ids=['EP01_S01_B001'])
        pw.write(path, layout)
        self.assertIn('LAYOUT_CONFLICT', str(self.master()[1]))
        layout['script_sha256'] = '0' * 64
        pw.write(path, layout)
        self.assertIn('LAYOUT_STALE', str(self.master()[1]))

    def test_segment_reentry_is_rejected(self):
        beats = self.raw[0]['scenes'][0]['beats']
        beats[1]['segment'] = 'B'
        self.initialize()
        self.assertIn('SEGMENT_NONCONTIGUOUS', str(self.master()[1]))

    def test_action_run_hints_span_scene_and_segment_only_within_one_episode(self):
        self.raw[0]['scenes'][0]['beats'].append({'type':'action','en':'She pauses.'})
        self.raw[0]['scenes'][1]['beats'].insert(0, {'type':'action','en':'He turns.'})
        self.raw[0]['scenes'][1]['beats'].extend([{'type':'action','en':'They wait.'},
                                                  {'type':'action','en':'She leaves.'}])
        self.raw[1]['scenes'][0]['beats'].insert(0, {'type':'action','en':'He returns.'})
        self.initialize()
        status, result = self.master()
        self.assertEqual(status, 0, result)
        self.assertEqual(result['speech_coverage_hints'], [
            dict(kind='consecutive_actions', episode=1, unit_ids=['EP01_S01_B006','EP01_S02_B001']),
            dict(kind='consecutive_actions', episode=1, unit_ids=['EP01_S02_B003','EP01_S02_B004']),
            dict(kind='episode_without_speech', episode=3, unit_ids=['EP03_S01_B001'])])
        from production_contract import hashed
        old_content = {k:v for k,v in result.items() if k not in ('snapshot','speech_coverage_hints')}
        self.assertEqual(result['snapshot'], hashed({'master':old_content,
            'source_input':result['narration_input_sha256'], 'remake_sources':None}))
        self.assertEqual(self.master('2')[1]['speech_coverage_hints'], [])

    def test_invalid_segment_cannot_fall_back_to_coarse_labels(self):
        self.raw[0]['scenes'][0]['beats'][1]['segment'] = '?'
        self.initialize()
        self.assertIn('SEGMENT_INVALID', str(self.master()[1]))

    def test_chinese_sentence_beats_remain_exact_and_unresolved_joins_are_flagged(self):
        self.raw = [{'episode': e, 'segment': 'A', 'production_language':'zh', 'scenes':[{'heading_zh':'内景 门厅', 'beats':[
            {'type':'vo','speaker':'a','text':line} for line in lines]}]}
            for e, lines in [(1, ['她到了。','我开了门。']), (2, ['她到了。我开了门。'])]]
        self.initialize()
        status, result = self.master('1')
        self.assertEqual(status, 0, result)
        self.assertEqual([r['text'] for r in result['rows']], ['她到了。','我开了门。'])
        self.assertIn('SENTENCE_UNIT_REVIEW_REQUIRED', str(self.master('2')[1]))

    def test_empty_scene_does_not_reuse_previous_action_and_visual_repair_binds_source(self):
        self.raw[0]['scenes'][1]['heading_en'] = '第2场'
        self.initialize()
        self.assertIn('VISUAL_DESCRIPTION_REQUIRED:EP01_S02_B001', str(self.master()[1]))
        project = pw.load(self.project/'project.json')
        note = self.root/'visual-notes.txt'
        note.write_text('Adopted observation: Bo stands by the stairs.', encoding='utf8')
        visual = {'unit_id':'EP01_S02_B001', 'description':'Bo stands by the stairs.',
                  'source':pw.ref(note, self.project), 'locator':'observation 1'}
        layout = {'schema':'script-master-layout/1','project_id':'series',
                  'script_sha256':project['sources']['script']['sha256'], 'visuals':[visual]}
        pw.write(self.project/'script-master-layout.json', layout)
        status, result = self.master()
        self.assertEqual(status, 0, result)
        recovered = next(r for r in result['rows'] if r['unit_id'] == visual['unit_id'])
        self.assertEqual(recovered['description_source']['source'], visual['source'])
        self.assertIn('Bo stands by the stairs.\n【内心｜Bo】Perhaps.', result['readable_text'])
        note.write_text('Changed observation.', encoding='utf8')
        self.assertIn('VISUAL_SOURCE_CHANGED', str(self.master()[1]))

    def test_broken_source_index_is_not_recreated(self):
        self.initialize()
        path = self.project/'batch.json'
        data = pw.load(path)
        data['story_units'].pop()
        pw.write(path, data)
        self.assertIn('DRAFT_ADOPTED_SOURCE_INDEX_CHANGED', str(self.master()[1]))

    def test_native_novel_and_adopted_video_entry_points(self):
        import test_novel_parallel139 as novel_fixture
        import test_r3_remake_prompt_binding as video_fixture
        for fixture, project_attr, language in [(novel_fixture.NovelParallel, 'cp', 'es'),
                                                 (video_fixture.RemakePromptBinding, 'pp', 'fr')]:
            with self.subTest(language=language):
                case = fixture()
                self.addCleanup(case.doCleanups)
                case.setUp()
                path = getattr(case, project_attr)
                _, project, _, _, _, batch = pw.read_task(path)
                episodes = sorted({int(unit['episode']) for unit in batch['story_units']})
                groups = [{'episode':ep, 'segment':'A', 'unit_ids':[unit['id'] for unit in batch['story_units']
                           if int(unit['episode']) == ep]} for ep in episodes]
                pw.write(path.parent/'script-master-layout.json', {'schema':'script-master-layout/1',
                    'project_id':project['project_id'], 'script_sha256':project['sources']['script']['sha256'],
                    'segments':groups})
                status, result = cli('script-master', '--project', path, '--episodes', ','.join(map(str, episodes)))
                self.assertEqual(status, 0, result)
                self.assertEqual({r['language'] for r in result['rows']}, {language})
                for unit in batch['story_units']:
                    fragments = [r['text'] for r in result['rows'] if r['unit_id'] == unit['id']]
                    self.assertEqual(''.join(fragments), unit['text'])
