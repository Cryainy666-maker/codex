"""SYNTHETIC whole-task redesign without a historical plan; no media approval."""
import contextlib
import io
import json
import os
import shutil
import unittest
from pathlib import Path

import test_first_draft_cli as fixtures
from batch_runtime import atomic_text

pw, d = fixtures.pw, fixtures.d


def command(*args):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = pw.main(list(map(str, args)))
    return code, json.loads(output.getvalue())


class NoPlanRedesignTests(unittest.TestCase):
    def setUp(self):
        self.fixture = f = fixtures.FirstDraftCliTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.root = f.root
        code, result = f.command()
        self.assertEqual(code, 0, result)
        old_path = self.root / 'candidate.json'
        f.b = pw.load(old_path)
        old_path.rename(self.root / 'legacy-batch.json')
        fixtures.synthetic_inventory(f.p, f.b, f.b['coarse_segments'])
        # Missing prop is an actual pending row, retaining its registered identity.
        phone = next(row for row in f.r['items'] if row['id'] == 'phone')
        f.r['items'].remove(phone)
        f.r['pending_images'] = [dict(phone, selection='pending')]
        f.r['project_id'] = f.b['project_id'] = f.p['project_id']
        fixtures.synthetic_codes(f.p, f.r, self.root)
        pw.save_task(self.root / 'project.json', f.p, self.root / 'resources.json',
                     f.r, self.root / 'batch.json', f.b)
        (self.root / 'plan.json').unlink()
        del f.plan
        self.assertFalse((self.root / 'plan.json').exists())
        self.previous = pw.review_ledger(self.root / 'project.json')
        pw.write(self.root / 'legacy-ledger.json', self.previous)
        self.before = f.containers()
        code, self.context = command('compose-context', '--project', self.root / 'project.json')
        self.assertEqual(code, 0, self.context)
        pw.write(self.root / 'new-context.json', self.context)
        self.plan = self.fresh_design()

    def tearDown(self):
        # Optional persistent evidence belongs outside the skill package.
        if os.environ.get('NO_PLAN_ARTIFACTS'):
            destination = Path(os.environ['NO_PLAN_ARTIFACTS']) / self._testMethodName
            shutil.copytree(self.root, destination)

    def fresh_design(self):
        """Author new raw choices from current units, never reconstruct old raw."""
        f = self.fixture
        units = f.b['story_units']
        spoken, screen = units
        scene = {'id': 'new-source-design', 'episode': '01',
            'source_ids': [u['id'] for u in units],
            'basis': 'SYNTHETIC new design from the current two source units; not recovered history',
            'environment': {'kind': 'scene', 'resource_id': 'room', 'basis': '当前源房内'},
            'description': '白天房内，木门敞开，窗光照亮门内墙面。',
            'soundscape': '安静房间，现场短答清楚，无配乐。',
            'initial_state': {'a': {'space': 'Image1004站在敞门内侧。',
                'hands': 'Image1004右手自然垂放，左手将Prop3008竖持在胸前。'},
                'b': {'space': 'imageA站在敞门外侧，面向Image1004。'}},
            'events': [{'unit_ids': [u['id'] for u in units], 'shots': []}]}
        views = [
            ('中景', '房内门侧', 1.3, 3, 50, 'Image1004半身与敞门同框',
             ['a'], [], ['b'], ['a'], ['actor', 'phone'],
             '让门内短答有明确发声主体', 'Image1004保持持手机的站姿，平静回应门外的imageA。', 2.4),
            ('特写', '手机斜上方', 1.2, .8, 85, 'Prop3008屏幕与Image1004左手，脸嘴在画外',
             ['a'], ['a'], ['b'], [], ['actor', 'phone'],
             '看清源中手机屏幕原字', 'Image1004左手保持竖持Prop3008，屏幕原字清楚。', 1.8),
            ('中景', '门内向敞门', 1.4, 2.8, 35, 'Image1004侧身与门外imageA正面同框',
             ['a', 'b'], [], [], ['a', 'b'], ['actor', 'phone'],
             '回到两人现有距离，保留短答后的静听', 'Image1004与imageA保持门内外站姿，安静相对，双方闭口。', 2.1)]
        transitions = ['开篇：Image1004在敞门内侧持Prop3008回应门外的imageA。',
            'Image1004的门内短答收声后，切看同一左手竖持的Prop3008屏幕原字。',
            '看过Prop3008屏幕后切回敞门内外的Image1004与imageA，双方保持原站姿静听。']
        raws = []
        for i, (size, pos, height, distance, lens, composition, visible, partial,
                offscreen, mouth, refs, purpose, picture, seconds) in enumerate(views):
            raws.append({'duration': seconds, 'purpose': purpose, 'picture': picture,
                'transition': transitions[i],
                'sfx': '无', 'size': size, 'visible_ids': visible,
                'visibility': {'partial_ids': partial, 'offscreen_ids': offscreen,
                               'mouth_visible_ids': mouth}, 'resource_ids': refs,
                'photography': {'body': 'dolly_in' if i == 1 else 'fixed',
                    'optics': 'none', 'time_mode': 'normal',
                    'relation': 'opening' if i == 0 else 'cut', 'camera_pos': pos,
                    'camera_angle': '俯视' if i == 1 else '平视',
                    'camera_height_m': height, 'camera_distance_m': distance,
                    'lens_mm': lens, 'aperture': 4, 'dof': '中景深', 'composition': [composition]},
                'changes': {}, 'action_phases': [], 'action_seconds': 0 if i == 1 else 1.5,
                'speech': [{'unit_id': spoken['id'], 'start': 0, 'end': len(spoken['text']),
                    'window_start': .1, 'window_end': 2.1, 'voice_id': f.r['voice_routes'][0]['id'],
                    'performance': '自然短答后平静说明，句末收声'}] if i == 0 else [],
                **({'action_ids': [screen['id']], 'source_literal_spans': [{
                    'unit_id': screen['id'], 'start': screen['text'].index('Confirmo'),
                    'end': len(screen['text']), 'label': '屏幕原字'}]} if i == 1 else {})})
        event = scene['events'][0]
        prepared = d.prepare_window(raws, scene['initial_state'], f.n, scene,
            project=f.p, root=self.root, resources=f.r, batch=f.b, event=event,
            previous_camera=None, previous_graphic_frame=None,
            action_history={}, accepted_prefix=[])
        self.assertEqual(len(prepared['views']), 3)
        self.assertEqual(event['shots'], [])
        for raw, view in zip(prepared['shots'], prepared['views']):
            self.assertIn(raw['picture'], view['picture'])
            self.assertIsInstance(view['visual_preview'], dict)
        self.assertIn('Prop3008', prepared['views'][1]['visual_preview']['picture'])
        pw.write(self.root / 'new-prepare.json', prepared)
        # Synthetic author accepts these raw choices; no content-review PASS is added.
        event['shots'].extend(prepared['shots'])
        return {'project_id': f.p['project_id'],
            'construction_contract': d.CURRENT_CONSTRUCTION_CONTRACT,
            'input_sha256': self.context['input_sha256'], 'scenes': [scene]}

    def preview_and_save(self):
        path = self.root / 'new-plan.json'
        pw.write(path, self.plan)
        code, packing = command('compose-context', '--project', self.root / 'project.json',
                                 '--plan', path)
        self.assertEqual(code, 0, packing)
        pw.write(self.root / 'new-packing.json', packing)
        self.assertEqual(len(packing['segments']), 1)
        self.plan['packing_sha256'] = packing['packing_sha256']
        self.plan['continuations'] = {packing['segments'][0]['id']: {
            'use': False, 'reason': '新设计首段，从敞门内外现有站姿起拍，无前段尾帧。'}}
        pw.write(path, self.plan)
        return path

    def construct(self, path):
        return command('compose', '--project', self.root / 'project.json', '--plan', path,
                       '--out', self.root / 'new-candidate.json')

    def test_valid_old_photography_review_cannot_change_packing_identity(self):
        import copy
        import column_contract as columns
        from workflow_contract import segment_sound_context
        path=self.preview_and_save()
        code,result=self.construct(path)
        self.assertEqual(code,0,result)
        candidate=pw.load(self.root/'new-candidate.json')
        (self.root/'new-candidate.json').rename(self.root/'first-recompose.json')
        items=d.planning_items(self.fixture.r)[0]
        for segment in candidate['segments']:
            sound=segment_sound_context(self.fixture.p,candidate,segment)
            for shot in segment['shots']:
                shot['photography']['design_review']={'status':'reviewed','reviewer':'SYNTHETIC prior author',
                    'reason':'SYNTHETIC identical design explicitly reviewed',
                    'subject_sha256':columns.design_subject(shot,items,sound_context=sound)}
        fixtures.synthetic_inventory(self.fixture.p,candidate,candidate['coarse_segments'])
        pw.save_task(self.root/'project.json',self.fixture.p,self.root/'resources.json',self.fixture.r,self.root/'batch.json',candidate)
        pp,project,rp,resources,bp,batch=pw.read_task(self.root/'project.json')
        project['_path']=str(pp)
        self.plan['input_sha256']=d.input_subject(project,resources,batch,self.fixture.n,construction_contract=self.plan['construction_contract'])
        path=self.preview_and_save()
        code,result=self.construct(path)
        self.assertEqual(code,0,result)
        actual=pw.load(self.root/'new-candidate.json')
        self.assertTrue(all(s['photography']['design_review']['status']=='reviewed' for seg in actual['segments'] for s in seg['shots']))
        plan_subject=d.packing_subject(self.plan,actual['segments'])
        invalid=copy.deepcopy(actual)
        invalid['segments'][0]['shots'][0]['photography']['design_review']['subject_sha256']='0'*64
        self.assertEqual(plan_subject,d.packing_subject(self.plan,invalid['segments']))
        errors=columns.findings(project,resources,invalid,require_adopted=True)
        self.assertTrue(any(e['code']=='COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE' for e in errors))

    def test_packing_still_binds_all_non_review_shot_facts(self):
        import copy
        segment={'id':'EP01_A','episode':'01','global_scene':'room','sound':'source sound',
            'shots':[{'duration':2.0,'picture':'original process','photography':{'camera_pos':'left'},
                      'speech':[{'unit_id':'line','voice_id':'voice','start':0,'end':5,'window_start':0,'window_end':2}]}]}
        plan={'input_sha256':'current-input'};original=d.packing_subject(plan,[segment])
        for field,value in [('duration',2.1),('picture','changed process')]:
            altered=copy.deepcopy(segment);altered['shots'][0][field]=value
            self.assertNotEqual(original,d.packing_subject(plan,[altered]))
        for field,value in [('voice_id','different_voice'),('window_end',1.8),('unit_id','different_source')]:
            altered=copy.deepcopy(segment);altered['shots'][0]['speech'][0][field]=value
            self.assertNotEqual(original,d.packing_subject(plan,[altered]))
        altered=copy.deepcopy(segment);altered['shots'][0]['photography']['camera_pos']='right'
        self.assertNotEqual(original,d.packing_subject(plan,[altered]))
        altered=copy.deepcopy(segment);altered['sound']='different sound'
        self.assertNotEqual(original,d.packing_subject(plan,[altered]))

    def test_whole_task_redesign_runs_native_chain_without_old_plan(self):
        path = self.preview_and_save()
        code, receipt = self.construct(path)
        self.assertEqual(code, 0, receipt)
        self.assertEqual(receipt['status'], 'RECOMPOSE_CANDIDATE_NOT_REVIEWED')
        self.assertFalse(receipt['quality_verified_by_tool'])
        self.assertFalse(receipt['media_verified'])
        pw.write(self.root / 'new-construct.json', receipt)
        self.assertEqual(self.before, self.fixture.containers())
        candidate = pw.load(self.root / 'new-candidate.json')
        self.assertEqual(candidate['story_units'], self.fixture.b['story_units'])
        self.assertEqual(sum(len(s['shots']) for s in self.fixture.b['segments']), 2)
        self.assertEqual(sum(len(s['shots']) for s in candidate['segments']), 3)
        self.assertEqual(candidate['segments'][0]['shots'][-1]['visible_ids'], ['a', 'b'])
        self.assertFalse(candidate['reviews'])
        for seg in candidate['segments']:
            for shot in seg['shots']:
                self.assertNotEqual(shot['photography'].get('design_review', {}).get('status'), 'reviewed')
        # Adopt only into this isolated SYNTHETIC task after proving originals unchanged.
        pw.write(self.root / 'batch.json', candidate)
        code, sync = command('sync', '--project', self.root / 'project.json')
        self.assertEqual(code, 0, sync)
        pp, p, rp, r, bp, current = pw.read_task(self.root / 'project.json')
        p['_path'] = str(pp)
        rendered = {s['id']: pw.render_segment(p, r, current, s) for s in current['segments']}
        for sid, text in rendered.items():
            atomic_text(self.root / (sid + '.txt'), text, fresh=True)
            self.assertIn('Confirmo, Ana.', text)
            self.assertNotIn('待补', text)
        draft = pw.check(pp, 'draft')
        pw.write(self.root / 'new-draft.json', draft)
        ledger = pw.review_ledger(pp, self.previous)
        pw.write(self.root / 'new-ledger.json', ledger)
        self.assertTrue(ledger['refresh']['recheck'])
        self.assertTrue(all(check['status'] == 'pending'
                            for row in ledger['items'] for check in row['checks'].values()))
        self.assertTrue(all(status == 'pending'
                            for row in ledger['quality']['segments'] for status in row['checks'].values()))
        self.assertTrue(all(row['status'] == 'pending' for row in ledger['quality']['episodes']))
        self.assertEqual(pw.load(self.root / 'legacy-ledger.json'), self.previous)
        compiled = pw.compile_export(pp)
        self.assertEqual(list(compiled), ['00_提示词.html'])
        atomic_text(self.root / '00_提示词.html', compiled['00_提示词.html']['text'], fresh=True)
        self.assertIn('待补', compiled['00_提示词.html']['text'])
        release = pw.check(pp, 'delivery')
        pw.write(self.root / 'new-delivery-blocked.json', release)
        self.assertTrue(release['errors'])  # No invented approvals to force release.

    def test_changed_current_input_rejects_new_plan(self):
        path = self.preview_and_save()
        p = pw.load(self.root / 'project.json')
        p['config']['fixed_opening'] = 'SYNTHETIC current config changed after plan'
        pw.write(self.root / 'project.json', p)
        code, result = self.construct(path)
        self.assertEqual(code, 1, result)
        self.assertIn('DRAFT_INPUT_CHANGED', str(result))
        self.assertFalse((self.root / 'new-candidate.json').exists())
        pw.write(self.root / 'expected-rejection.json', result)

    def test_missing_full_source_coverage_rejects_partial_plan(self):
        self.plan['scenes'][0]['events'][0]['shots'] = self.plan['scenes'][0]['events'][0]['shots'][:1]
        path = self.root / 'partial-plan.json'
        pw.write(path, self.plan)
        code, result = self.construct(path)
        self.assertEqual(code, 1, result)
        self.assertIn('COVERAGE', str(result))
        self.assertFalse((self.root / 'new-candidate.json').exists())
        self.assertEqual(self.before, self.fixture.containers())
        pw.write(self.root / 'expected-rejection.json', result)

    def test_existing_candidate_is_never_overwritten(self):
        path = self.preview_and_save()
        out = self.root / 'new-candidate.json'
        out.write_bytes(b'SYNTHETIC preserve existing artifact')
        code, result = self.construct(path)
        self.assertEqual(code, 1, result)
        self.assertEqual(out.read_bytes(), b'SYNTHETIC preserve existing artifact')
        self.assertEqual(self.before, self.fixture.containers())
        pw.write(self.root / 'expected-rejection.json', result)


if __name__ == '__main__':
    unittest.main()
