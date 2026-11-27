"""SYNTHETIC public CLI controls for local repair; not human or media review."""
import copy
import json
import subprocess
import sys
import unittest

import test_segment_replacement as segment_fixture
from test_workflow import w
import column_patch
from first_draft import _header_shots_subject
from segment_reflow import _header_values, derive_header


class LocalHeaderAuthorRepair(unittest.TestCase):
    def setUp(self):
        self.fixture = segment_fixture.SegmentReplacement()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f = self.fixture.f
        self.f.read()
        for segment in self.f.b['segments']:
            for shot in segment['shots']:
                shot['visibility']['mouth_visible_ids'] = ['ines']
        # Existing synthetic fixture's known-good initial header, not an author API.
        segment = self.f.b['segments'][1]
        segment['header_context'] = {
            'protocol': 'shot-header-context/1',
            'shots_sha256': _header_shots_subject(segment['shots']),
            'values': [{key: segment.get(key, '') for key in ('constraints', 'global_scene', 'sound')}
                       for _ in segment['shots']],
        }
        _header_values(segment)
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.read()

    def cli(self, label, *args):
        code, report = self.fixture.cli(*args)
        print('SYNTHETIC_PUBLIC_CLI ' + json.dumps({'label': label, 'args': list(map(str, args)),
            'exit_code': code, 'report': report}, ensure_ascii=False), flush=True)
        return code, report

    def make_picture_patch(self):
        self.f.read()
        shot = self.f.b['segments'][1]['shots'][0]
        data = {'protocol': 'prompt-column-patch/1', 'project_id': self.f.p['project_id'],
            'before': column_patch.generation(w, self.f.pp),
            'shots': [{'target': 'EP01_B/shot01', 'before_sha256': w.object_hash(shot),
                'set': {'picture': shot['picture'] + '右手仍握着同一张纸。'},
                'fact_mapping': 'SYNTHETIC: 保留同一右手持纸、声句、动作及末态。'}]}
        path = self.fixture.root / 'picture-patch.json'
        w.write(path, data)
        return path

    def segment_preview(self, label):
        code, template = self.cli(label + '-template', 'segment-replace', '--project', self.f.pp,
            '--segment', 'EP01_A')
        self.assertEqual(code, 0, template)
        template.update(reason='SYNTHETIC source-preserving local repair',
            source=w.ref(self.fixture.auth, self.f.pp.parent))
        self.fixture.insert_silent(template)
        self.fixture.write_patch(template)
        return self.cli(label + '-preview', 'segment-replace', '--project', self.f.pp,
            '--segment', 'EP01_A', '--patch', self.fixture.patch_file)

    def test_picture_edit_keeps_valid_header_for_following_segment_repair(self):
        before = self.fixture.files()
        code, baseline = self.segment_preview('before-column')
        self.assertEqual(code, 0, baseline)
        self.assertEqual(before, self.fixture.files())
        patch = self.make_picture_patch()
        backup = self.fixture.root / 'column-backup.json'
        code, preview = self.cli('column-preview', 'column-apply', '--project', self.f.pp,
            '--patch', patch, '--backup', backup)
        self.assertEqual((code, preview['status']), (0, 'COLUMN_PATCH_PREVIEW_NOT_WRITTEN'))
        self.assertEqual(before, self.fixture.files())
        code, applied = self.cli('column-apply', 'column-apply', '--project', self.f.pp,
            '--patch', patch, '--backup', backup, '--yes')
        self.assertEqual((code, applied['status']), (0, 'COLUMN_PATCH_APPLIED_NOT_REVIEWED'))
        after = self.fixture.files()
        code, result = self.segment_preview('after-column')
        self.assertEqual(code, 0, result)
        self.assertEqual(result['status'], 'SEGMENT_PATCH_PREVIEW_NOT_WRITTEN')
        self.assertEqual(after, self.fixture.files())

    def test_mouth_visible_leaf_batch_changes_only_explicit_leaf(self):
        self.f.read()
        before = self.fixture.files()
        old = copy.deepcopy(self.f.b['segments'][1]['shots'])
        rows = [{'target': 'EP01_B/shot%02d' % i, 'before_sha256': w.object_hash(shot),
                 'set': {'visibility.mouth_visible_ids': []},
                 'fact_mapping': 'SYNTHETIC: 两镜画面均不见嘴；只修可见嘴集合。'}
                for i, shot in enumerate(old, 1)]
        patch = self.fixture.root / 'mouth-patch.json'
        w.write(patch, {'protocol': 'prompt-column-patch/1', 'project_id': self.f.p['project_id'],
                        'before': column_patch.generation(w, self.f.pp), 'shots': rows})
        backup = self.fixture.root / 'mouth-backup.json'
        code, preview = self.cli('mouth-preview', 'column-apply', '--project', self.f.pp,
            '--patch', patch, '--backup', backup)
        self.assertEqual(code, 0, preview)
        self.assertEqual(preview['status'], 'COLUMN_PATCH_PREVIEW_NOT_WRITTEN')
        self.assertEqual(before, self.fixture.files())
        code, applied = self.cli('mouth-apply', 'column-apply', '--project', self.f.pp,
            '--patch', patch, '--backup', backup, '--yes')
        self.assertEqual((code, applied['status']), (0, 'COLUMN_PATCH_APPLIED_NOT_REVIEWED'))
        self.f.read()
        for earlier, later in zip(old, self.f.b['segments'][1]['shots']):
            expected = copy.deepcopy(earlier)
            expected['visibility']['mouth_visible_ids'] = []
            self.assertEqual(later, expected)

    def test_column_patch_rejects_preexisting_stale_header_without_write(self):
        self.f.b['segments'][1]['header_context']['shots_sha256'] = '0' * 64
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.read()
        patch = self.make_picture_patch()
        before = self.fixture.files()
        backup = self.fixture.root / 'stale-backup.json'
        code, result = self.cli('stale-header-column-apply', 'column-apply', '--project', self.f.pp,
            '--patch', patch, '--backup', backup, '--yes')
        self.assertNotEqual(code, 0, result)
        self.assertIn('HEADER_CONTEXT_STALE', str(result))
        self.assertEqual(before, self.fixture.files())
        self.assertFalse(backup.exists())

    def test_public_prepare_twelve_authored_header_values_preview_apply_restore(self):
        self.f.read()
        segment = self.f.b['segments'][0]
        segment['header_context'] = {'protocol': 'shot-header-context/1',
            'shots_sha256': _header_shots_subject(segment['shots']),
            'values': [{key: segment.get(key, '') for key in ('constraints', 'global_scene', 'sound')}
                       for _ in segment['shots']]}
        _header_values(segment)
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.read()
        before = self.fixture.files()
        code, item = self.cli('author-template', 'segment-replace', '--project', self.f.pp, '--segment', 'EP01_A')
        self.assertEqual(code, 0, item)
        item.update(reason='SYNTHETIC twelve-shot bounded authoring', source=w.ref(self.fixture.auth, self.f.pp.parent))
        for _ in range(10):
            self.fixture.insert_silent(item)
            item['replacement']['shots'][1]['duration'] = .4
        self.fixture.write_patch(item)
        values = [{'constraints': 'SYNTHETIC constraint ' + ('A' if i < 6 else 'B'),
                   'global_scene': 'SYNTHETIC scene ' + ('left' if i < 6 else 'right'),
                   'sound': 'SYNTHETIC sound ' + ('soft' if i < 6 else 'quiet')}
                  for i in range(12)]
        values_file = self.fixture.root / 'authored-header-values.json'
        w.write(values_file, values)
        prepared = self.fixture.root / 'prepared-patch.json'
        args = ['segment-prepare', '--project', self.f.pp, '--segment', 'EP01_A',
                '--patch', self.fixture.patch_file, '--header-values', values_file, '--report', prepared]
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(w.PACKAGE / 'scripts/prompt_workflow.py'),
            *map(str,args)], capture_output=True, text=True, encoding='utf8', cwd=self.fixture.root)
        print('SYNTHETIC_PUBLIC_CLI ' + json.dumps({'label':'twelve-shot-prepare', 'args':list(map(str,args)),
            'exit_code':result.returncode, 'stdout':result.stdout, 'stderr':result.stderr}, ensure_ascii=False), flush=True)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertEqual(before, self.fixture.files())
        prepared_patch = w.load(prepared)
        self.assertEqual(prepared_patch['status'], 'SEGMENT_PATCH_PREPARED_NOT_REVIEWED')
        self.assertEqual(prepared_patch['replacement']['header_context']['values'], values)
        self.assertEqual(len(prepared_patch['replacement']['shots']), 12)
        code, preview = self.cli('twelve-shot-preview', 'segment-replace', '--project', self.f.pp,
            '--segment', 'EP01_A', '--patch', prepared)
        self.assertEqual((code, preview['status']), (0, 'SEGMENT_PATCH_PREVIEW_NOT_WRITTEN'))
        self.assertEqual(before, self.fixture.files())
        backup = self.fixture.root / 'twelve-backup.json'
        code, applied = self.cli('twelve-shot-apply', 'segment-replace', '--project', self.f.pp,
            '--segment', 'EP01_A', '--patch', prepared, '--backup', backup, '--yes')
        self.assertEqual((code, applied['status']), (0, 'SEGMENT_PATCH_APPLIED_NOT_REVIEWED'))
        self.f.read()
        self.assertEqual(self.f.b['segments'][0]['header_context']['values'], values)
        self.assertEqual(self.f.b['segments'][1]['shots'][0]['continuity']['from'], 'EP01_A/shot12')
        code, restored = self.cli('twelve-shot-restore', 'column-restore', '--project', self.f.pp,
            '--backup', backup, '--yes')
        self.assertEqual((code, restored['status']), (0, 'COLUMN_RESTORED_NOT_REVIEWED'))
        self.assertEqual(before, self.fixture.files())

    def test_multiscene_header_values_survive_picture_and_ambiguous_sound_is_rejected(self):
        self.f.read()
        segment = self.f.b['segments'][1]
        values = copy.deepcopy(_header_values(segment))
        values[0].update(global_scene='SYNTHETIC 场景甲', sound='SYNTHETIC 声甲')
        values[1].update(global_scene='SYNTHETIC 场景乙', sound='SYNTHETIC 声乙')
        derive_header(segment, values)  # Synthetic fixture setup only.
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.read()
        before = self.fixture.files()
        patch = self.make_picture_patch()
        backup = self.fixture.root / 'multi-picture-backup.json'
        code, applied = self.cli('multi-picture', 'column-apply', '--project', self.f.pp,
                                 '--patch', patch, '--backup', backup, '--yes')
        self.assertEqual(code, 0, applied)
        self.f.read()
        self.assertEqual(_header_values(self.f.b['segments'][1]), values)
        code, restored = self.cli('multi-picture-restore', 'column-restore', '--project', self.f.pp,
                                  '--backup', backup, '--yes')
        self.assertEqual(code, 0, restored)
        self.assertEqual(self.fixture.files(), before)
        self.f.read()
        segment = self.f.b['segments'][1]
        sound_patch = self.fixture.root / 'ambiguous-sound.json'
        w.write(sound_patch, {'protocol':'prompt-column-patch/1', 'project_id':self.f.p['project_id'],
            'before':column_patch.generation(w,self.f.pp), 'segments':[{'id':segment['id'],
                'before_sha256':w.object_hash(segment), 'set':{'sound':'SYNTHETIC 泛化声音'}}]})
        bad_backup = self.fixture.root / 'ambiguous-backup.json'
        code, result = self.cli('ambiguous-sound', 'column-apply', '--project', self.f.pp,
                                '--patch', sound_patch, '--backup', bad_backup, '--yes')
        self.assertNotEqual(code, 0, result)
        self.assertIn('COLUMN_PATCH_SOUND_PER_SHOT_REQUIRED', str(result))
        self.assertEqual(before, self.fixture.files())
        self.assertFalse(bad_backup.exists())

    def test_uniform_sound_and_shot_change_share_transaction_and_restore(self):
        self.f.read()
        segment = self.f.b['segments'][1]; shot=segment['shots'][0]
        old_values = copy.deepcopy(_header_values(segment)); before=self.fixture.files()
        patch=self.fixture.root/'sound-and-picture.json'; backup=self.fixture.root/'sound-picture-backup.json'
        w.write(patch, {'protocol':'prompt-column-patch/1', 'project_id':self.f.p['project_id'],
            'before':column_patch.generation(w,self.f.pp),
            'segments':[{'id':segment['id'],'before_sha256':w.object_hash(segment),
                         'set':{'sound':'SYNTHETIC 同场新声音'}}],
            'shots':[{'target':'EP01_B/shot01','before_sha256':w.object_hash(shot),
                      'set':{'picture':shot['picture']+'手部保持原状。'}, 'fact_mapping':'SYNTHETIC 位置不变。'}]})
        code, result=self.cli('sound-picture', 'column-apply','--project',self.f.pp,
                              '--patch',patch,'--backup',backup,'--yes')
        self.assertEqual(code,0,result)
        self.f.read()
        expected=[dict(row,sound='SYNTHETIC 同场新声音') for row in old_values]
        self.assertEqual(_header_values(self.f.b['segments'][1]),expected)
        code, result=self.cli('sound-picture-restore','column-restore','--project',self.f.pp,'--backup',backup,'--yes')
        self.assertEqual(code,0,result)
        self.assertEqual(before,self.fixture.files())

    def test_mouth_leaf_invalid_values_and_full_visibility_are_atomic(self):
        self.f.read()
        shot=self.f.b['segments'][1]['shots'][0]; before=self.fixture.files()
        for index, fields in enumerate(({'visibility.mouth_visible_ids':['ghost']},
                {'visibility.mouth_visible_ids':['ines','ines']}, {'visibility.mouth_visible_ids':'ines'},
                {'visibility':{'partial_ids':[],'offscreen_ids':[],'mouth_visible_ids':[]}})):
            patch=self.fixture.root/('bad-mouth-%d.json'%index); backup=self.fixture.root/('bad-mouth-%d.backup'%index)
            w.write(patch, {'protocol':'prompt-column-patch/1','project_id':self.f.p['project_id'],
                'before':column_patch.generation(w,self.f.pp),'shots':[{'target':'EP01_B/shot01',
                    'before_sha256':w.object_hash(shot),'set':fields,'fact_mapping':'SYNTHETIC test'}]})
            code, result=self.cli('bad-mouth-%d'%index,'column-apply','--project',self.f.pp,
                                  '--patch',patch,'--backup',backup,'--yes')
            self.assertNotEqual(code,0,result)
            self.assertEqual(before,self.fixture.files())
            self.assertFalse(backup.exists())

    def test_prepare_rejects_missing_values_stale_inputs_and_source_damage(self):
        cases=('missing-values','generation','subject','authorization','scope','speech',
               'speaker','window','actions','boundary')
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                code, item = self.cli('guard-template-'+case, 'segment-replace', '--project', self.f.pp,
                                      '--segment', 'EP01_A')
                self.assertEqual(code,0,item)
                item.update(reason='SYNTHETIC guard case',source=w.ref(self.fixture.auth,self.f.pp.parent))
                seg=item['replacement']; first=seg['shots'][0]
                values=[{key:seg.get(key,'') for key in ('constraints','global_scene','sound')}
                        for _ in seg['shots']]
                if case=='missing-values':values.pop()
                elif case=='generation':item['before']['batch.json']='0'*64
                elif case=='subject':item['before_segment_sha256']='0'*64
                elif case=='authorization':item['source']['sha256']='0'*64
                elif case=='scope':seg['id']='EP01_B'
                elif case=='speech':first['speech'][0]['end']-=1
                elif case=='speaker':first['speech'][0]['voice_id']='SYNTHETIC-wrong-voice'
                elif case=='window':first['speech'][0]['window_end']-=.1
                elif case=='actions':first['action_ids']=[]
                elif case=='boundary':first['state_facts']['start']={'wrong':{}}
                patch=self.fixture.root/('guard-%d.json'%index)
                value_file=self.fixture.root/('guard-values-%d.json'%index)
                report=self.fixture.root/('guard-report-%d.json'%index)
                w.write(patch,item);w.write(value_file,values)
                before=self.fixture.files()
                code, result=self.cli('guard-'+case,'segment-prepare','--project',self.f.pp,
                    '--segment','EP01_A','--patch',patch,'--header-values',value_file,'--report',report)
                self.assertNotEqual(code,0,result)
                self.assertEqual(before,self.fixture.files())
                self.assertFalse(report.exists())

    def test_prepare_rejects_stale_current_and_following_headers(self):
        for index, location in enumerate(('current','following')):
            with self.subTest(location=location):
                self.f.read()
                segment=self.f.b['segments'][0 if location=='current' else 1]
                old_header=copy.deepcopy(segment.get('header_context'))
                segment['header_context']={'protocol':'shot-header-context/1','shots_sha256':'0'*64,
                    'values':[{key:segment.get(key,'') for key in ('constraints','global_scene','sound')}
                              for _ in segment['shots']]}
                w.save_task(self.f.pp,self.f.p,self.f.rp,self.f.r,self.f.bp,self.f.b)
                self.f.read()
                code,item=self.cli('header-template-'+location,'segment-replace','--project',self.f.pp,
                                   '--segment','EP01_A')
                self.assertEqual(code,0,item)
                item.update(reason='SYNTHETIC header guard',source=w.ref(self.fixture.auth,self.f.pp.parent))
                if location=='following':self.fixture.insert_silent(item)
                seg=item['replacement']
                values=[{key:seg.get(key,'') for key in ('constraints','global_scene','sound')} for _ in seg['shots']]
                patch=self.fixture.root/('stale-header-%d.json'%index)
                value_file=self.fixture.root/('stale-header-values-%d.json'%index)
                report=self.fixture.root/('stale-header-report-%d.json'%index)
                w.write(patch,item);w.write(value_file,values);before=self.fixture.files()
                code,result=self.cli('stale-header-'+location,'segment-prepare','--project',self.f.pp,
                    '--segment','EP01_A','--patch',patch,'--header-values',value_file,'--report',report)
                self.assertNotEqual(code,0,result)
                self.assertIn('HEADER_CONTEXT_STALE',str(result))
                self.assertEqual(before,self.fixture.files());self.assertFalse(report.exists())
                self.f.read()
                segment=self.f.b['segments'][0 if location=='current' else 1]
                if old_header is None:segment.pop('header_context')
                else:segment['header_context']=old_header
                w.save_task(self.f.pp,self.f.p,self.f.rp,self.f.r,self.f.bp,self.f.b)
if __name__ == '__main__':
    unittest.main()
