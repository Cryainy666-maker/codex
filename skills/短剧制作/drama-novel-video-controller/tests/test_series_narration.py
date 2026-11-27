"""Exercise series dispatch through the controller and native prompt/voice CLIs."""
import json
from pathlib import Path
import unittest

import test_narration_handoff as fixture


class SeriesNarrationTests(unittest.TestCase):
    def run_cli(self, script, *args, ok=True):
        if script == fixture.CONTROLLER and args[0] == 'init':
            setup = json.loads(Path(args[-1]).read_bytes())
            intake_file = Path(setup['workflow_intake']['path'])
            intake = json.loads(intake_file.read_bytes())
            if self._testMethodName == 'test_silent_episode_requires_review_of_all_gaps':
                source = json.loads(self.script.read_bytes())
                source[1]['scenes'][0]['beats'] = [{'type':'action','text':'The hand stops.'},
                                                   {'type':'action','text':'The door opens.'}]
                setup['source'] = fixture.ref(fixture.write(self.script, source))
                intake['sources'][0].update(setup['source'])
                intake['paywall']['scan']['sources'] = [setup['source']]
            intake['scope']['production_episodes'] = ['01', '02']
            intake['paywall']['scan']['scope'] = intake['scope']
            setup['workflow_intake'] = fixture.ref(fixture.write(intake_file, intake))
            fixture.write(Path(args[-1]), setup)
        return fixture.NarrationHandoffTests.run_cli(self, script, *args, ok=ok)

    def setUp(self):
        fixture.NarrationHandoffTests.setUp(self)
        self.downloads = self.project.parent.parent
        self.master = self.downloads / 'master.json'
        self.voice_cli = fixture.SKILLS / 'drama-narration-voiceover/scripts/narration.py'
        self.layout = self.project.parent / 'script-master-layout.json'
        project = json.loads(self.project.read_bytes())
        batch = json.loads((self.project.parent / project['batch']['path']).read_bytes())
        units = batch['story_units']
        self.groups = [{'episode': int(r['episode']), 'segment': 'B' if int(r['episode']) == 1 else 'A',
                        'unit_ids': [r['id']]} for r in units if '/scenes/2/' in r['source_pointer'] or int(r['episode']) == 2]
        visual_source = fixture.write(self.downloads / 'visuals.json', {'description':'A clock is visible.'})
        visuals = [dict(unit_id=r['id'], description='A clock is visible.', source=fixture.ref(visual_source),
                        locator='synthetic visual observation') for r in units if r['type'] != 'action']
        fixture.write(self.layout, {'schema':'script-master-layout/1','project_id':self.project_id,
                                    'script_sha256':fixture.ref(self.script)['sha256'],'segments':self.groups,
                                    'visuals':visuals})
        self.run_cli(fixture.PROMPT, 'script-master', '--project', self.project, '--episodes', '1,2', '--out', self.master)
        master = json.loads(self.master.read_bytes())
        self.review = fixture.write(self.downloads/'review.json', {
            'project_id':self.project_id, 'snapshot_id':master['snapshot'], 'episodes':[1, 2],
            'author':'synthetic writer', 'reviewer':'synthetic reviewer', 'observation':'fixture scope checked',
            'open_issues':[], 'evidence':fixture.ref(self.downloads/'route-message.json')})
        self.freeze_data = dict(prompt_project=fixture.ref(self.project), master=fixture.ref(self.master),
                                review=fixture.ref(self.review))
        self.voices = fixture.write(self.downloads/'voices.json', {
            'project_id':self.project_id, 'voices':{'cronista':{'es':'voice-one'},'nora':{'es':'voice-two'}}})
        self.decision = fixture.write(self.downloads/'approval.json', {
            'project_id':self.project_id, 'action':'narrate', 'snapshot_id':master['snapshot'], 'episodes':['01','02'],
            'voices_sha256':fixture.ref(self.voices)['sha256'], 'languages':['es'],
            'allow_paid':False, 'budget_millicredits':0, 'user_decision':'SYNTHETIC TEST ONLY',
            'evidence':fixture.ref(self.downloads/'route-message.json')})
        self.execution = dict(model='fixture', reasoning_effort='test', spawn_call_id='fixture',
                              spawn_evidence=fixture.ref(self.downloads/'route-message.json'))

    def ctl(self, cmd, data=None, ok=True):
        return self.run_cli(fixture.CONTROLLER, cmd, '--root', self.root,
                            '--data', fixture.write(self.data, data or {}), ok=ok)

    def authorize(self):
        return self.ctl('series-authorize', dict(voices=fixture.ref(self.voices), decision=fixture.ref(self.decision)))

    def claim(self, ep, owner, ok=True):
        return self.ctl('series-claim', dict(episode=ep, owner=owner, execution=self.execution, actual_runtime_slots=9), ok=ok)

    def test_new_timing_preserves_adopted_master_for_both_voice_routes(self):
        self.assertEqual(json.loads(self.project.read_bytes())['config']['timing_profile'], 'fast-narration/2')
        self.assertEqual(self.ctl('series-freeze', self.freeze_data)['status'], 'SCRIPT_MASTER_FROZEN')
        handoff = self.ctl('narration-handoff', dict(prompt_project=fixture.ref(self.project)))
        self.assertEqual(handoff['status'], 'NARRATION_HANDOFF_READY')
        original = json.loads(self.master.read_bytes())
        self.assertEqual([r['text'] for r in handoff['post_narration']['sentences']],
                         [r['text'] for r in original['rows'] if r['type'] in ('vo', 'os')])

        generated = self.downloads / 'generated'
        self.run_cli(fixture.PROMPT, 'init', '--out', generated, '--project-id', self.project_id,
                     '--script', self.script, '--names', self.downloads/'names.json',
                     '--assets', self.downloads/'assets.json', '--decision', self.downloads/'synthetic_intake_evidence.txt',
                     '--production-language', 'es', '--workflow-intake', self.downloads/'synthetic_intake.json',
                     '--speech-output', 'generated/1', '--episode', '01', '--episode', '02')
        project = generated/'project.json'
        data = json.loads(project.read_bytes())
        self.assertEqual(data['config']['timing_profile'], 'fast-narration/2')
        self.assertEqual(data['narration_cue_contract'], 'sentence-onset/2')
        (generated/self.layout.name).write_bytes(self.layout.read_bytes())
        master_path = self.downloads/'generated-master.json'
        self.run_cli(fixture.PROMPT, 'script-master', '--project', project, '--episodes', '1,2', '--out', master_path)
        master = json.loads(master_path.read_bytes())
        self.assertEqual(master['rows'], original['rows'])
        review = json.loads(self.review.read_bytes())
        review['snapshot_id'] = master['snapshot']
        result = self.ctl('series-freeze', dict(prompt_project=fixture.ref(project), master=fixture.ref(master_path),
            review=fixture.ref(fixture.write(self.downloads/'generated-review.json', review))))
        self.assertEqual(result['narration'], 'generated_with_video')
        self.assertEqual(self.ctl('narration-handoff', dict(prompt_project=fixture.ref(project)))['status'],
                         'NARRATION_NOT_EXTERNAL')

    def test_native_freeze_distinct_workers_and_zero_audio_handoff(self):
        self.assertEqual(self.ctl('series-freeze', self.freeze_data)['status'], 'SCRIPT_MASTER_FROZEN')
        self.claim('01', 'voice-one', ok=False)
        auth = self.authorize()
        work = auth['work']
        self.run_cli(self.voice_cli, 'prepare', '--work', work, '--scope', auth['scope']['path'],
                     '--voices', auth['voices']['path'], '--handoff', auth['handoff']['path'])
        claim1 = self.claim('01', 'voice-one')
        self.ctl('claim', dict(episode='01', phase='creative', team='prompt', owner='storyboard',
                               execution=self.execution, actual_runtime_slots=9, resources=[]))
        self.run_cli(self.voice_cli, 'export', '--work', work, '--claim', claim1['claim'], '--claim-id',
                     claim1['claim_id'], '--out', self.downloads/'ep01-pending.json')
        unfinished = self.ctl('series-status')['episodes'][0]
        self.assertEqual(unfinished['narration'], 'needs_recording')
        self.assertTrue(unfinished['issues'][0]['text'])
        self.assertIsNone(unfinished['receipt'])
        self.claim('01', 'other', ok=False)
        self.claim('02', 'voice-one', ok=False)
        claim2 = self.claim('02', 'voice-two')
        self.ctl('pause')
        self.claim('01', 'voice-one', ok=False)
        receipt = self.downloads/'ep02-receipt.json'
        args = ('export', '--work', work, '--claim', claim2['claim'], '--claim-id', claim2['claim_id'],
                '--out', receipt)
        self.run_cli(self.voice_cli, *args, ok=False)
        self.ctl('resume')
        result = self.run_cli(self.voice_cli, *args)
        self.assertEqual(result['series_episode']['status'], 'no_narration')
        self.ctl('series-receive', dict(episode='02', owner='voice-two', claim_id=claim2['claim_id'], receipt=fixture.ref(receipt)))
        self.assertEqual(self.ctl('series-status')['episodes'][1]['narration'], 'no_narration')
        self.run_cli(self.voice_cli, *args, ok=False)
        # The active worker survives a retry of the same authorization and freeze.
        self.authorize()
        self.ctl('series-freeze', self.freeze_data)
        self.assertEqual(self.claim('01','voice-one')['claim_id'], claim1['claim_id'])
        self.ctl('series-release', dict(episode='01', owner='voice-one',claim_id=claim1['claim_id']))
        self.assertNotEqual(self.claim('01','replacement')['claim_id'], claim1['claim_id'])

    def test_silent_episode_requires_review_of_all_gaps(self):
        hints = json.loads(self.master.read_bytes())['speech_coverage_hints']
        self.assertEqual({row['kind'] for row in hints}, {'consecutive_actions', 'episode_without_speech'})
        self.assertIn('SPEECH_COVERAGE_REVIEW', str(self.ctl('series-freeze', self.freeze_data, ok=False)))
        review = json.loads(self.review.read_bytes())
        notes = [dict(row, resolution='existing_speech_spans', speech_unit_ids=['from-another-episode'],
                      note='Synthetic review') for row in hints]
        review['speech_coverage_notes'] = notes
        self.freeze_data['review'] = fixture.ref(fixture.write(self.review, review))
        self.assertIn('EXISTING_SPEECH_UNITS', str(self.ctl('series-freeze', self.freeze_data, ok=False)))
        review['speech_coverage_notes'] = [dict(row, resolution='one_shot', note='One take follows the door.') for row in hints]
        self.freeze_data['review'] = fixture.ref(fixture.write(self.review, review))
        self.ctl('series-freeze', self.freeze_data)
        self.assertEqual(self.ctl('series-status')['episodes'][1]['narration'], 'single_silent_shot')

    def test_refuses_mismatched_review_scope_and_disallows_source_change(self):
        reviewed = json.loads(self.review.read_bytes())
        self.freeze_data['review'] = fixture.ref(fixture.write(self.review, dict(reviewed, reviewer=reviewed['author'])))
        self.assertIn('INDEPENDENT_REVIEW', str(self.ctl('series-freeze', self.freeze_data, ok=False)))
        self.freeze_data['review'] = fixture.ref(fixture.write(self.review, reviewed))
        self.ctl('series-freeze', self.freeze_data)
        decision = json.loads(self.decision.read_bytes())
        for updates in (dict(action='post'), dict(episodes=['03']), dict(languages=['en']),
                        dict(allow_paid=True, budget_millicredits=0), dict(user_decision='absent')):
            fixture.write(self.decision, dict(decision, **updates))
            self.ctl('series-authorize', dict(voices=fixture.ref(self.voices), decision=fixture.ref(self.decision)), ok=False)
        fixture.write(self.decision, decision)
        self.authorize()
        project = json.loads(self.project.read_bytes())
        project['config']['storyboard_fixture'] = 'unrelated visual work'
        fixture.write(self.project, project)
        self.claim('01','voice')
        project['config']['speech_output'] = 'generated/1'
        fixture.write(self.project, project)
        self.assertIn('SOURCE_CHANGED', str(self.claim('01','voice',ok=False)))
        self.assertEqual(self.ctl('series-status')['episodes'][0]['narration'],'source_changed')


if __name__ == '__main__':
    unittest.main()
