"""Controller routing, scope and restart checks. The native skill validates the contents."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_controller import c


class PromptSegmentReview(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.batch = self.put('batch.json', {'segments':[{'id':'EP01_A', 'episode':'01'}]})
        self.project = self.put('project.json', {'protocol':'prompt-generation/1', 'project_id':'test',
            'config':{'shot_design_contract':'ten-column/1'}, 'batch':self.batch})
        self.s = {'project_id':'test', 'paused':False, 'project_root':str(self.root), 'freeze':None}
        self.row = dict(id='EP01_A', episode='01', subject_sha256='1' * 64,
                        missing_roles=['author','main','partner'], status='pending')
        self.ep = dict(id='01', episode='01', subject_sha256='2' * 64,
            missing_roles=['author','main','partner'], status='waiting_segments',
            segment_ids=['EP01_A'], coverage='full_episode')
        self.review = dict(protocol=c.PROMPT_REVIEW_PROTOCOL,status='pending',segments=[self.row],episodes=[self.ep])
        self.queue = dict(status='REVIEW_QUEUE_CURRENT',creative_review=self.review)
        self.call = mock.patch.object(c, 'prompt_review_cli', return_value=self.queue).start()
        mock.patch.object(c, 'check_prompt_source').start()
        self.addCleanup(mock.patch.stopall)
        self.task = dict(scope='segment', id='EP01_A', role='author', owner='Writer',
                         prompt_project=self.project, subject_sha256=self.row['subject_sha256'])

    def put(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data), encoding='utf8')
        return {'path':str(path),'sha256':c.digest(path)}

    def claim(self, data=None):
        return c.prompt_review_command(self.s, 'prompt-review-claim', data or self.task)

    def test_single_segment_forwards_only_current_explicit_author_plan(self):
        segment=self.put('new-segment.json',{'id':'EP01_A'})
        author=self.put('author.json',{'scenes':[]})
        data=dict(prompt_project=self.project,input=segment,id='EP01_A')
        project=Path(self.project['path'])
        command=(self.s,project,'segment-submit','--input',segment['path'],'--segment','EP01_A')
        c.prompt_review_command(self.s,'prompt-segment-submit',data)
        self.call.assert_called_once_with(*command)
        self.call.reset_mock()
        c.prompt_review_command(self.s,'prompt-segment-submit',dict(data,author_plan=author))
        self.call.assert_called_once_with(*command,'--author-plan',author['path'])
        self.call.reset_mock()
        self.put('author.json',{'scenes':['changed']})
        with self.assertRaisesRegex(ValueError,'FILE_MISSING_OR_CHANGED'):
            c.prompt_review_command(self.s,'prompt-segment-submit',dict(data,author_plan=author))
        self.call.assert_not_called()

    def test_claim_first_segment_retry_and_changed_subject(self):
        a = self.claim()
        self.s = json.loads(json.dumps(self.s))
        self.assertEqual(self.claim()['claim_id'], a['claim_id'])
        self.assertEqual(c.prompt_review_status(self.s, Path(self.project['path']))['claims'][0]['owner'], 'Writer')
        with self.assertRaisesRegex(ValueError,'ALREADY_CLAIMED'):
            self.claim(dict(self.task,owner='Other'))
        with self.assertRaisesRegex(ValueError,'DISTINCT_REVIEWERS'):
            self.claim(dict(self.task,role='main'))
        self.row['subject_sha256'] = '3' * 64
        self.assertEqual(c.prompt_review_status(self.s, Path(self.project['path']))['claims'], [])
        with self.assertRaisesRegex(ValueError,'NOT_PENDING'):
            self.claim()
        newer = self.claim(dict(self.task, subject_sha256=self.row['subject_sha256']))
        self.assertNotEqual(a['claim_id'], newer['claim_id'])

    def test_receive_only_claimed_scope_and_release(self):
        a = self.claim()
        receipt = dict(self.task, reviewer='Writer',status='pass',project_id='test')
        x = dict(owner='Writer', claim_id=a['claim_id'], receipt=self.put('receipt.json',dict(receipt,id='other')))
        with self.assertRaisesRegex(ValueError,'SCOPE_MISMATCH'):
            c.prompt_review_command(self.s,'prompt-review-submit',x)
        with self.assertRaisesRegex(ValueError,'NOT_HELD'):
            c.prompt_review_command(self.s,'prompt-review-release',dict(x,owner='Other'))
        alternate = self.put('other-project.json',c.read(self.project['path']))
        with self.assertRaisesRegex(ValueError,'PROJECT_MISMATCH'):
            c.prompt_review_command(self.s,'prompt-review-submit',dict(x,prompt_project=alternate))
        self.call.return_value = {'status':'REVIEW_RECEIPT_SAVED'}
        x['receipt'] = self.put('receipt.json',receipt)
        result = c.prompt_review_command(self.s,'prompt-review-submit',x)
        self.assertEqual(result['verdict'],'pass')
        self.assertEqual(self.s['prompt_review_claims'],{})

    def test_episode_cannot_be_claimed_until_segments_reviewed(self):
        task = dict(self.task, scope='episode',id='01',subject_sha256=self.ep['subject_sha256'],owner='Reader')
        with self.assertRaisesRegex(ValueError,'SEGMENTS_AWAITING_REVIEW'):
            self.claim(task)
        self.row.update(status='reviewed', missing_roles=[])
        self.ep.update(status='pending')
        self.assertEqual(self.claim(task)['id'],'01')

    def test_multiple_prompt_projects_remain_discoverable_after_holds_are_released(self):
        first=self.claim()
        alternate=self.put('other-project.json',c.read(self.project['path']))
        second=self.claim(dict(self.task,prompt_project=alternate))
        self.assertNotEqual(first['claim_id'],second['claim_id'])
        for row in (first,second):
            c.prompt_review_command(self.s,'prompt-review-release',row)
        self.assertEqual(self.s['prompt_review_projects'],[self.project['path'],alternate['path']])

    def test_technical_only_or_partial_coverage_not_accepted_as_episode_delivery(self):
        p = Path(self.project['path'])
        with self.assertRaisesRegex(ValueError,'CREATIVE_REVIEW_REQUIRED'):
            c.verify_prompt_creative(p, {'status':'NATIVE_DELIVERY_CURRENT'})
        self.review['status']='reviewed'
        self.ep.update(status='reviewed',missing_roles=[])
        rep = {'creative_review':self.review}
        with self.assertRaisesRegex(ValueError,'segments:EP01_A'):
            c.verify_prompt_creative(p,rep)
        self.row.update(status='reviewed',missing_roles=[])
        c.verify_prompt_creative(p,rep)
        c.require_prompt_episodes(rep,['1'])
        partial=copy.deepcopy(rep); partial['creative_review']['episodes'][0]['coverage']='task_segments_only'
        with self.assertRaisesRegex(ValueError,'INCOMPLETE:01'):
            c.require_prompt_episodes(partial,['01'])
        missing=copy.deepcopy(rep); missing['creative_review']['segments']=[]
        with self.assertRaisesRegex(ValueError,'SCOPE_MISMATCH'):
            c.verify_prompt_creative(p,missing)
        # An authentic historical nine-column project keeps its technical readback route.
        legacy=self.put('legacy.json',dict(project_id='test',config={}))
        c.verify_prompt_creative(Path(legacy['path']),{'status':'NATIVE_DELIVERY_CURRENT'})

    def test_historical_ten_column_read_cannot_be_used_to_register_an_official_render(self):
        p = Path(self.project['path'])
        out = self.root / '00_提示词.html'
        out.write_text('synthetic historical text',encoding='utf8')
        state = self.put('native-state.json',{})
        export = {'path':str(out),'sha256':c.digest(out)}
        render = dict(prompt_project=self.project,prompt_export=export,prompt_state=state)
        report = dict(status='NATIVE_DELIVERY_CURRENT',project_id='test',html_path=str(out),
                      html_sha256=export['sha256'],project_sha256=c.digest(p),state_sha256=state['sha256'])
        old_pin = {'producer_file':self.project,'execution_manifest':{'sha256':'1'*64}}
        self.s['modules'] = {'prompt':{'execution_manifest':{'sha256':'2'*64}}}
        verified = mock.Mock(returncode=0,stdout=json.dumps(report),stderr='')
        with mock.patch.object(c,'native_prompt_execution',return_value=(old_pin,{})), \
                mock.patch.object(c,'native_delivery_snapshot',return_value='unchanged'), \
                mock.patch.object(c.subprocess,'run',return_value=verified):
            result=c.verify_native_render(self.s,render,existing=True,archive_read=True)
            self.assertEqual(result['creative_status'],'not_revalidated')
            self.assertNotIn('render_id',result)
            with self.assertRaisesRegex(ValueError,'CREATIVE_REVIEW_REQUIRED'):
                c.verify_native_render(self.s,render,existing=True)
            self.s['modules']['prompt']['execution_manifest']=old_pin['execution_manifest']
            with self.assertRaisesRegex(ValueError,'FROZEN_EXISTING_PROMPT_REQUIRED'):
                c.verify_native_render(self.s,render,existing=True,archive_read=True)

    def test_project_render_binds_workflow_output_and_first_draft_requirement(self):
        self.s['modules']={}
        export=self.root/'00_提示词.html'
        export.write_text('synthetic copyable prompt',encoding='utf8')
        preview=self.root/'01_预览.html'
        preview.write_text('synthetic preview only',encoding='utf8')
        project=Path(self.project['path'])
        source=dict(prompt_project=self.project,prompt_export={'path':str(export),'sha256':c.digest(export)},
                    prompt_state=self.batch,renderer_file=self.batch)
        flow=dict(id='storyboard',outputs=[str(preview)],first_check_timing='after_draft',source_requirement='FIRST')
        req=dict(id='FIRST',workflows=['storyboard'],target=str(preview))
        def store():
            self.put('执行约束.json',dict(workflows=[flow],requirements=[req]))
        store()
        with mock.patch.object(c,'creation_gate'), mock.patch.object(c,'intake',return_value={'source_kind':'script'}):
            with self.assertRaisesRegex(ValueError,'GOVERNANCE_OUTPUT_MISMATCH'):
                c.execute(self.s,'project-render',source)
            flow['outputs']=[str(export)]
            store()
            with self.assertRaisesRegex(ValueError,'REQUIREMENT_TARGET_MISMATCH'):
                c.execute(self.s,'project-render',source)
            req['target']=str(export)
            flow.pop('source_requirement')
            store()
            with self.assertRaisesRegex(ValueError,'GOVERNANCE_SOURCE_REQUIREMENT_REQUIRED'):
                c.execute(self.s,'project-render',source)
            flow['source_requirement']='FIRST'
            store()
            with mock.patch.object(c,'native_prompt_execution',side_effect=ValueError('REACHED_NATIVE_VERIFY')):
                with self.assertRaisesRegex(ValueError,'REACHED_NATIVE_VERIFY'):
                    c.execute(self.s,'project-render',source)
        bound=c.prompt_governance_binding(self.s,project,export,None)
        self.assertEqual(bound['requirement'],'FIRST')
        self.assertEqual(bound['workflow'],'storyboard')
        flow['first_check_timing']='before_work'
        flow.pop('source_requirement')
        store()
        with self.assertRaisesRegex(ValueError,'FILE_MISSING_OR_CHANGED'):
            c.verify_prompt_target(project,export,bound)
        self.assertEqual(c.prompt_governance_binding(self.s,project,export,None)['requirement'],'FIRST')
