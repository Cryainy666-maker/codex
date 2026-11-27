"""Controller plan binding: synthetic files only, never real adoption or media review."""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

import test_novel_parallel139
from test_firstdraft_readiness_recovery import confirm
from test_workflow import png
import first_draft as d
import fixed_export as fx
import prompt_workflow as w
import workflow_contract as wc
import column_contract as cc
import sound_decisions as sd


class ControllerImages(unittest.TestCase):
    def setUp(self):
        test_novel_parallel139.NovelParallel.setUp(self)
        self.pp, self.p, self.rp, self.r, self.bp, self.b = w.read_task(self.cp)
        self.r['pending_images'] = [
            {'id': 'lead-image', 'entity_id': 'a', 'state_id': 'base', 'kind': 'character', 'code': 'C1',
             'name': 'Ana', 'short_name': 'Ana', 'version': 'v01', 'planned_extension': '.png',
             'proposed_filename': 'C1_Ana_v01.png', 'selection': 'pending', 'file': None, 'usage': ['episode:01']},
            {'id': 'other-image', 'entity_id': 'b', 'state_id': 'base', 'kind': 'character', 'code': 'C2',
             'name': 'Beto', 'short_name': 'Beto', 'version': 'v01', 'planned_extension': '.png',
             'proposed_filename': 'C2_Beto_v01.png', 'selection': 'pending', 'file': None, 'usage': ['episode:01']}]
        self.req = {'id': 'REQ1', 'prompt_resource_id': 'lead-image', 'entity_id': 'a', 'state_id': 'base',
                    'formal_prompt_code': 'C1', 'kind': 'character', 'role_tier': 'lead', 'producer': 'user',
                    'disposition': 'pending', 'resource_ids': [], 'episodes': ['01']}
        self.asset_resources = self.root / 'asset-resources.json'
        w.write(self.asset_resources, {'protocol': 'drama-flow/1', 'project_id': self.p['project_id'], 'requirements': [self.req], 'items': []})
        self.asset_project = self.root / 'asset-project.json'
        w.write(self.asset_project, {'protocol': 'drama-flow/1', 'project_id': self.p['project_id'],
            'settings': {'novel_direct_profile': '1', 'image_code_schema': 'compact/1'},
            'sources': [{'id': 'script', 'sha256': w.digest(self.script)}], 'resources': w.ref(self.asset_resources, self.root)})
        self.r['code_design'] = w.code_template(self.p, self.r, self.pp.parent)
        w.save_task(self.pp, self.p, self.rp, self.r, self.bp, self.b)

    def cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(Path(w.__file__)), *map(str, args)],
                                text=True, encoding='utf8', capture_output=True, timeout=30)
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def bind(self, name='bind.json'):
        return self.cli('asset-plan-bind', '--project', self.pp, '--asset-project', self.asset_project,
                        '--out', self.root / name, '--yes')

    def current(self):
        pp, p, rp, r, bp, b = w.read_task(self.pp)
        p['_path'] = str(pp)
        return pp, p, rp, r, bp, b

    def test_cli_binding_single_actor_and_voice_are_separate(self):
        self.bind()
        _, p, _, r, _, b = self.current()
        names = w.load(self.names)
        confirm(p, b, people=['a', 'b'])
        # Both source episodes must have a coarse scope, even when this fixture's second is empty.
        b['coarse_segments'].append({'id': 'EP02_A', 'episode': '02', 'people': ['a']})
        b['appearances'] = wc.appearance_template(p, b)
        b['appearances'].update(status='reviewed', coverage='full_adopted_script', reviewer='synthetic', basis='Synthetic source and segments reviewed')
        for row in b['appearances']['entities']: row['basis'] = 'Synthetic source occurrence reviewed'
        # Actor b is single and remains forbidden; actor a is repeated for this source.
        failures = wc.appearance_readiness(p, r, b, names)
        self.assertIn(('SINGLE_SEGMENT_MUST_NOT_REQUEST_IMAGE', 'b'), failures)
        b['coarse_segments'][1]['people'] = []
        b['story_units'] = [x for x in b['story_units'] if x['episode'] == '01']
        # Synthetic source scope now puts both characters in exactly one segment.
        b['appearances'] = wc.appearance_template(p, b)
        b['appearances'].update(status='reviewed', coverage='full_adopted_script', reviewer='synthetic', basis='Synthetic source and segments reviewed')
        for row in b['appearances']['entities']: row['basis'] = 'Synthetic source occurrence reviewed'
        b['coarse_segments'] = b['coarse_segments'][:1]
        b['appearances']['subject_sha256'] = wc.appearance_subject(p, b)
        failures = wc.appearance_readiness(p, r, b, names)
        self.assertIn(('SINGLE_SEGMENT_MUST_NOT_REQUEST_IMAGE', 'b'), failures)
        self.assertNotIn(('SINGLE_SEGMENT_MUST_NOT_REQUEST_IMAGE', 'a'), failures)
        voice = wc.voice_routes_template({'items': [], 'voice_routes': [{'id': 'v', 'entity_id': 'a', 'state': 'unclassified', 'description': 'synthetic voice'}]}, b, names, video=True)['voice_routes'][0]
        self.assertEqual((voice['state'], voice['code'], voice['design']['mode']), ('described', None, 'description_only'))
        summary = fx._image_summary(r, names, {}, {}, [], batch=b, project=p)
        self.assertIn('C1_Ana_v01.png', summary)
        self.assertNotIn('C2_Beto_v01.png', summary)
        with self.assertRaisesRegex(ValueError, 'REQUIRES_IMAGE'):
            d._classified_visible_bindings(['a'], [], {}, wc.appearance_map(b), p, r)
        d._classified_visible_bindings(['a'], ['lead-image'], {}, wc.appearance_map(b), p, r)

    def test_cli_rejects_wrong_identity_code_and_stale_plan(self):
        original = w.load(self.asset_resources)
        for key, value in [('entity_id', 'b'), ('state_id', 'wrong'), ('formal_prompt_code', 'C9'), ('producer', 'system')]:
            data = copy.deepcopy(original); data['requirements'][0][key] = value
            bad_resources = self.root / (key + '.json'); w.write(bad_resources, data)
            plan = w.load(self.asset_project); plan['resources'] = w.ref(bad_resources, self.root)
            bad_plan = self.root / (key + '-project.json'); w.write(bad_plan, plan)
            self.cli('asset-plan-bind', '--project', self.pp, '--asset-project', bad_plan,
                     '--out', self.root / (key + '-result.json'), '--yes', ok=False)
        self.bind()
        w.write(self.asset_resources, dict(original, requirements=[]))
        result = self.cli('check', '--project', self.pp, '--stage', 'plan', ok=False)
        self.assertIn('CONTROLLER_ASSET_PLAN_RESOURCES_CHANGED', result.stdout)

    def test_major_supporting_uses_same_actual_requirement_exception(self):
        data = w.load(self.asset_resources)
        data['requirements'][0]['role_tier'] = 'major_supporting'
        w.write(self.asset_resources, data)
        plan = w.load(self.asset_project); plan['resources'] = w.ref(self.asset_resources, self.root)
        w.write(self.asset_project, plan)
        self.bind()
        _, p, _, r, _, b = self.current()
        self.assertEqual(wc.controller_image_requirements(p, r)['lead-image']['role_tier'], 'major_supporting')
        b['story_units'] = [unit for unit in b['story_units'] if unit['episode'] == '01']
        confirm(p, b, people=['a', 'b'])
        self.assertNotIn(('SINGLE_SEGMENT_MUST_NOT_REQUEST_IMAGE', 'a'), wc.appearance_readiness(p, r, b, w.load(self.names)))
        self.assertIn(('SINGLE_SEGMENT_MUST_NOT_REQUEST_IMAGE', 'b'), wc.appearance_readiness(p, r, b, w.load(self.names)))

    def test_rebind_preserves_unmodified_code_and_appearance_signatures(self):
        self.bind()
        _, p, _, r, _, b = self.current()
        old_codes = wc.code_subject(p, r, self.pp.parent)
        old_appearance = wc.appearance_subject(p, b)
        next_resources = self.root / 'asset-resources-v2.json'
        data = w.load(self.asset_resources); data['requirements'][0]['planned_version'] = 'v02'; w.write(next_resources, data)
        next_plan = self.root / 'asset-project-v2.json'
        plan = w.load(self.asset_project); plan['resources'] = w.ref(next_resources, self.root); w.write(next_plan, plan)
        self.cli('asset-plan-bind', '--project', self.pp, '--asset-project', next_plan,
                 '--out', self.root / 'rebind.json', '--yes')
        _, p, _, r, _, b = self.current()
        self.assertEqual(old_codes, wc.code_subject(p, r, self.pp.parent))
        self.assertEqual(old_appearance, wc.appearance_subject(p, b))
        changed = copy.deepcopy(r); changed['pending_images'][0]['state_id'] = 'changed'
        self.assertNotEqual(old_codes, wc.code_subject(p, changed, self.pp.parent))
        changed_batch = copy.deepcopy(b); changed_batch['coarse_segments'] = [{'id': 'EP01_A', 'episode': '01', 'people': ['a']}]
        self.assertNotEqual(old_appearance, wc.appearance_subject(p, changed_batch))

    def test_cli_first_image_add_preserves_planned_identity(self):
        self.bind()
        source = self.root / 'synthetic-customer.png'
        source.write_bytes(png((40, 50, 60)))
        self.cli('asset-add', '--project', self.pp, '--kind', 'character', '--entity-id', 'a',
                 '--state-id', 'base', '--name', 'Ana', '--file', source, '--version', 'v01', '--yes')
        _, p, _, r, _, _ = self.current()
        item = next(x for x in r['items'] if x.get('id') == 'lead-image')
        self.assertEqual((item['entity_id'], item['state_id'], item['code']), ('a', 'base', 'C1'))
        self.assertEqual(wc.controller_image_requirements(p, r)['lead-image']['id'], 'REQ1')
        self.assertEqual(source.read_bytes(), w.resolve(item['file'], self.pp.parent).read_bytes())

    def test_consumer_snapshots_scope_plan_changes_and_reject_bad_source(self):
        self.bind()
        pp, p, rp, r, bp, b = w.read_task(self.pp)
        b['segments'] = [{'id': 'EP01_' + label, 'episode': '01', 'label': label,
                          'shots': [{'resource_ids': ['lead-image'] if i == 0 else [],
                                     'context_resource_ids': [], 'speech': [], 'action_ids': [],
                                     'visible_ids': ['a'] if i == 0 else []}]}
                         for i, label in enumerate('ABCD')]
        w.save_task(pp, p, rp, r, bp, b)
        before_a = w.snapshot(pp, 'EP01_A'); before_d = w.snapshot(pp, 'EP01_D')
        code_before = wc.code_subject(p, r, pp.parent); appearance_before = wc.appearance_subject(p, b)
        newer_resources = self.root / 'scoped-resources.json'
        data = w.load(self.asset_resources); data['requirements'][0]['planned_version'] = 'v02'; w.write(newer_resources, data)
        newer_plan = self.root / 'scoped-project.json'; plan = w.load(self.asset_project)
        plan['resources'] = w.ref(newer_resources, self.root); w.write(newer_plan, plan)
        self.cli('asset-plan-bind', '--project', pp, '--asset-project', newer_plan,
                 '--out', self.root / 'scoped-bind.json', '--yes')
        _, p, _, r, _, b = w.read_task(pp)
        self.assertNotEqual(before_a, w.snapshot(pp, 'EP01_A'))
        self.assertEqual(before_d, w.snapshot(pp, 'EP01_D'))
        self.assertEqual(code_before, wc.code_subject(p, r, pp.parent))
        self.assertEqual(appearance_before, wc.appearance_subject(p, b))
        newer_resources.write_text('changed bytes', encoding='utf8')
        with self.assertRaisesRegex(ValueError, 'CONTROLLER_ASSET_PLAN_RESOURCES_CHANGED'):
            w.snapshot(pp, 'EP01_D')

    def test_cli_missing_image_compose_then_add_and_export(self):
        source = self.root / 'one-script.json'
        raw = w.load(self.script); raw['episodes'] = raw['episodes'][:1]; w.write(source, raw)
        source_map = self.root / 'one-map.json'
        mapping = w.load(self.map); mapping['script_sha256'] = w.digest(source)
        mapping['entries'][0]['beat_pointers'] = ['/episodes/0/scenes/0/beats/0', '/episodes/0/scenes/0/beats/1']
        w.write(source_map, mapping)
        task = self.root / 'one-task'; project_path = task / 'project.json'
        from synthetic_intake import make as synthetic_intake
        intake = synthetic_intake(self.novel, self.p['project_id'], 'es', kind='novel')
        self.cli('novel-init', '--speech-output', 'generated/1', '--novel', self.novel, '--script', source, '--source-map', source_map,
                 '--project-id', self.p['project_id'], '--names', self.names, '--assets', self.assets,
                 '--decision', self.decision, '--out', task, '--production-language', 'es', '--workflow-intake', intake)
        pp, p, rp, r, bp, b = w.read_task(project_path)
        _, proto_r, _, names, proto_plan = self.prototype
        r['pending_images'] = [dict(item, name={'actor': 'Ana', 'room': '房间', 'phone': '手机'}[item['id']],
                                   state_id='source', version='v01', selection='pending', file=None, usage=[])
                               for item in proto_r['items']]
        # Existing controller fixture keeps its adopted legacy timing.
        # This multi-sentence single-window fixture is v2; v3 strictness has separate tests.
        p.pop('speech_presentation_contract', None)
        p.pop('narration_cue_contract', None)
        p.pop('distinct_shot_contract', None)
        p['config']['presentation_version'] = 2
        p['config'].pop('timing_profile', None)
        p['config'].pop('visual_rhythm_profile', None)
        p['config'].update(language='Español internacional', setting='test', shot_min=1.2, shot_max=3, segment_max=30)
        route = r['voice_routes'][0]
        route.update(id='voice_a', state='described', code=None, resource_id=None, modes=['dialogue'],
                     description='本人自然中音', design={'mode': 'description_only', 'description': '本人自然中音'})
        w.save_task(pp, p, rp, r, bp, b)
        req = dict(self.req, prompt_resource_id='actor', state_id='source')
        asset_resources = self.root / 'one-asset-resources.json'
        w.write(asset_resources, {'protocol': 'drama-flow/1', 'project_id': self.p['project_id'], 'requirements': [req], 'items': []})
        asset_project = self.root / 'one-asset-project.json'
        w.write(asset_project, {'protocol': 'drama-flow/1', 'project_id': self.p['project_id'],
            'settings': {'novel_direct_profile': '1', 'image_code_schema': 'compact/1'},
            'sources': [{'id': 'script', 'sha256': w.digest(source)}], 'resources': w.ref(asset_resources, self.root)})
        self.cli('asset-plan-bind', '--project', pp, '--asset-project', asset_project, '--out', self.root / 'one-bind.json', '--yes')
        pp, p, rp, r, bp, b = w.read_task(pp)
        b['coarse_segments'] = [{'id': 'EP01_A', 'episode': '01', 'people': ['a', 'b']}]
        b['appearances'] = wc.appearance_template(p, b)
        b['appearances'].update(status='reviewed', coverage='full_adopted_script', reviewer='synthetic', basis='Synthetic full source reviewed')
        for row in b['appearances']['entities']: row['basis'] = 'Synthetic source occurrence reviewed'
        r['code_design'] = wc.code_template(p, r, pp.parent)
        r['code_design'].update(status='reviewed', reviewer='synthetic', basis='Synthetic code identities reviewed')
        w.save_task(pp, p, rp, r, bp, b)
        self.cli('compose-context', '--project', pp, '--report', self.root / 'one-context.json')
        plan = copy.deepcopy(proto_plan); scene = plan['scenes'][0]; scene['episode'] = '01'
        ids = [u['id'] for u in b['story_units'] if u['episode'] == '01']; scene['source_ids'] = ids
        for old, new in zip(('u1', 'u2'), ids):
            for event in scene['events']:
                event['unit_ids'] = [new if x == old else x for x in event['unit_ids']]
                for shot in event['shots']:
                    if 'action_ids' in shot: shot['action_ids'] = [new if x == old else x for x in shot['action_ids']]
                    for sp in shot.get('speech', []):
                        if sp['unit_id'] == old: sp.update(unit_id=new, voice_id='voice_a')
                    for span in shot.get('source_literal_spans', []):
                        if span['unit_id'] == old: span['unit_id'] = new
        plan['input_sha256'] = d.input_subject(p, r, b, names, construction_contract=plan['construction_contract'])
        plan_file = self.root / 'one-plan.json'; w.write(plan_file, plan)
        candidate = self.root / 'one-candidate.json'
        self.cli('compose', '--project', pp, '--plan', plan_file, '--out', candidate)
        actual = w.load(candidate)
        self.assertTrue(actual['segments'])
        self.assertTrue(any('actor' in shot.get('resource_ids', []) for seg in actual['segments'] for shot in seg['shots']))
        w.save_task(pp, p, rp, r, bp, actual)
        image = self.root / 'C1_Ana_v01.png'; image.write_bytes(png((70, 80, 90)))
        review = {kind: {'status': 'pass', 'reviewer': 'SYNTHETIC', 'subject_sha256': w.digest(image),
                         'evidence': w.ref(self.decision, self.root)} for kind in ('technical', 'visual')}
        item = {'id': 'MEDIA1', 'entity_id': 'a', 'state_id': 'source', 'kind': 'character', 'code': 'ASSET1',
                'name': 'Ana', 'version': 'v01', 'selection': 'adopted', 'file': w.ref(image, self.root),
                'usage': ['episode:01'], 'reviews': review}
        delivered_req = dict(req, resource_ids=['MEDIA1'], short_name='Ana', adopted_character_name='Ana',
                             planned_version='v01', planned_extension='.png')
        handoff = self.root / 'synthetic-handoff.json'
        w.write(handoff, {'protocol': 'drama-flow/1', 'project_id': self.p['project_id'], 'mode': 'production',
            'project': {'project_id': self.p['project_id'], 'settings': {'image_code_schema': 'compact/1'},
                        'sources': [{'id': 'script', 'sha256': w.digest(source)}]},
            'resources': {'items': [item], 'requirements': [delivered_req]},
            'report': {'status': 'STRUCTURE_PASS', 'errors': [], 'technical_inspections': [
                {'requirement_id': 'REQ1', 'resource_id': 'MEDIA1', 'format': 'PNG', 'decoded': True, 'subject_sha256': w.digest(image)}]}})
        rebind_map = self.root / 'synthetic-rebind-map.json'
        w.write(rebind_map, {'protocol': 'prompt-asset-rebind-map/1', 'project_id': self.p['project_id'],
                            'mappings': [{'prompt_resource_id': 'actor', 'old_asset_resource_id': None, 'new_asset_resource_id': 'MEDIA1'}]})
        self.cli('asset-rebind', '--project', pp, '--assets', handoff, '--mapping', rebind_map,
                 '--out', self.root / 'synthetic-rebind.json', '--yes')
        _, p, rp, r, bp, actual = w.read_task(pp)
        self.assertEqual(next(x for x in r['items'] if x.get('id') == 'actor')['code'], 'C1')
        self.assertEqual(r['voice_routes'][0]['state'], 'described')
        p['adoption'] = {'version': 'SYNTHETIC', 'basis': 'Synthetic test fixture only, no human approval'}
        p['config']['target_readers'] = ['spain', 'latin-america']
        p['config']['camera_policy'].update(status='reviewed', max_seconds=3, reviewer='SYNTHETIC',
            reason='Synthetic camera policy for program test', source=w.ref(self.decision, pp.parent))
        r['code_design'] = wc.code_template(p, r, pp.parent)
        r['code_design'].update(status='reviewed', reviewer='SYNTHETIC', basis='Synthetic mapping checked for tests')
        actual['appearances'] = wc.appearance_template(p, actual)
        actual['appearances'].update(status='reviewed', coverage='full_adopted_script', reviewer='SYNTHETIC',
                                     basis='Synthetic single segment source coverage')
        for row in actual['appearances']['entities']: row['basis'] = 'Synthetic occurrence in complete source'
        for seg in actual['segments']:
            for shot in seg['shots']:
                shot['photography']['design_review'] = {'status': 'reviewed', 'reviewer': 'SYNTHETIC',
                    'reason': 'Synthetic fixture design only, no real review',
                    'subject_sha256': cc.design_subject(shot, cc._items(r), sound_context=wc.segment_sound_context(p, actual, seg))}
        w.save_task(pp, p, rp, r, bp, actual)
        for route_name, relative in w.ROUTES.items():
            excerpt = next(line for line in (w.PACKAGE / relative).read_text(encoding='utf-8-sig').splitlines() if len(line) >= 10)
            w.register_read(pp, route_name, excerpt, 'SYNTHETIC program fixture only')
        sound = sd.template(w, pp); sound.update(status='pass', pending=[])
        sound['author']['reviewer'] = 'SYNTHETIC author'
        for row in sound['author']['coverage']:
            row.update(decision='natural_only', reason='SYNTHETIC natural door sound retained for test scene')
        sound['author']['nodes'] = []
        sound['decision_sha256'] = sd.decision_subject(sound)
        review = sound['review']; review.update(status='pass', reviewer='SYNTHETIC independent reviewer',
            source_sha256=sound['source_sha256'], decision_sha256=sound['decision_sha256'],
            observation='SYNTHETIC fixture compared the scene and its sound decision; no listening')
        for key in ('author_initial', 'source_initial', 'discussion'):
            evidence = self.root / ('synthetic-sound-' + key + '.txt')
            evidence.write_text('SYNTHETIC test only', encoding='utf8'); review[key] = w.ref(evidence, pp.parent)
        for group, rows in sd.subjects(w, pp, sound).items():
            review[group] = [dict(row, status='pass', observation='SYNTHETIC sound decision checked for program test') for row in rows]
        ledger = w.continuity_template(pp); ledger['quality']['sound_decisions'] = sound
        ledger_path = self.root / 'synthetic-ledger.json'; w.write(ledger_path, ledger)
        self.cli('review-bind', '--project', pp, '--review', ledger_path, '--yes')
        # The actual fixed export compiler is exercised without claiming delivery approval.
        compiled = w.compile_export(pp)
        self.assertIn('C1', compiled['00_提示词.html']['text'])
        self.cli('build', '--project', pp, '--out', self.root / 'one-export')


if __name__ == '__main__':
    unittest.main()
