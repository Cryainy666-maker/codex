"""Current creation/display controls; synthetic, no platform or media approval."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w
from test_presentation104 import current_fixture
from test_first_draft import inputs, d
import prompt_presentation as display
import fixed_export
from production_contract import tail_source_errors


class OptionalContinuationDisplay(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='continuation-display-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.f = Fixture(self.root/'fixture')
        current_fixture(self.f)

    def render(self, index=0):
        return w.render_segment(dict(self.f.p, _path=str(self.f.pp)), self.f.r,
                                self.f.b, self.f.b['segments'][index])

    def adopt(self):
        self.f.p['config']['continuation_display_version'] = 2

    def test_new_init_explicitly_adopts_compact_without_deciding_segments(self):
        result = w.init_task(self.root/'new', self.f.pid, self.f.script, self.f.name_file,
                             self.f.handoff, self.f.evidence, language='es', code_scheme='legacy/1', speech_output=w.GENERATED_SPEECH)
        project = w.load(Path(result['project']))
        self.assertEqual(display.continuation_display_version(project), 2)
        self.assertEqual(w.load(w.resolve(project['batch'],Path(result['project']).parent))['segments'], [])

    def test_absent_and_one_preserve_complete_old_text(self):
        self.f.p['config'].pop('continuation_display_version',None)
        before = self.render()
        self.assertIn('不使用上一段尾帧；',before)
        self.f.p['config']['continuation_display_version'] = 1
        self.assertEqual(self.render(),before)
        self.adopt()
        self.assertNotEqual(self.render(),before)
        self.f.p['config'].pop('continuation_display_version')
        self.assertEqual(self.render(),before)

    def test_flag_is_typed_and_current_contract_only(self):
        for value in (True,False,None,'2',0,3,[],{}):
            with self.subTest(value=value):
                self.f.p['config']['continuation_display_version']=value
                with self.assertRaisesRegex(ValueError,'CONTINUATION_DISPLAY_VERSION_INVALID'):
                    self.render()
        self.adopt();self.f.p['workflow_contract_version']='1.6.5-a'
        with self.assertRaisesRegex(ValueError,'CONTINUATION_DISPLAY_REQUIRES_CURRENT_CONTRACT'):
            display.continuation_display_version(self.f.p)

    def test_unused_is_short_and_keeps_actual_state_and_fields(self):
        self.adopt()
        c=self.f.b['segments'][0]['continuation'];before=copy.deepcopy(c)
        text=self.render()
        self.assertIn('\n延续画面：不使用尾帧\n',text)
        self.assertNotIn(c['reason'],text)
        self.assertIn('衔接：开篇',text)
        self.assertEqual(c,before)

    def test_segment_opening_instruction_can_reference_later_defined_visual_subject(self):
        self.adopt()
        names=w.load(self.f.name_file)
        names['later']={'name':'Julia','voice':'自然中音'}
        w.write(self.f.name_file,names)
        self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        original=next(r for r in self.f.r['items'] if r.get('kind')=='character')
        later=dict(copy.deepcopy(original),id='later_actor',entity_id='later',code='Image1098',name='Julia')
        self.f.r['items'].append(later)
        seg=self.f.b['segments'][0]
        seg['shots'][-1]['visible_ids'].append('later')
        seg['shots'][-1]['resource_ids'].append('later_actor')
        seg['continuation']['edit_plan']={'reason':'先看纸面证据，后续切到Julia的反应'}
        self.f.save()
        before=copy.deepcopy(seg['shots'][0]['visible_ids'])
        text=self.render()
        self.assertIn('段首安排：先看纸面证据，后续切到Image1098的反应',text)
        self.assertEqual(seg['shots'][0]['visible_ids'],before)
        self.assertNotIn('later',before)

    def test_hidden_internal_reason_is_not_visual_copy_but_edit_instruction_still_is(self):
        self.adopt()
        reason='Narradora 仅提供旁白声音，本镜另取证据，作者明确不需要直接尾帧输入'
        seg=self.f.b['segments'][0]
        seg['continuation']['reason']=reason
        self.assertIn('延续画面：不使用尾帧',self.render())
        self.assertNotIn(reason,self.render())
        self.f.save()
        errors=w.check(self.f.pp)['errors']
        self.assertFalse([e for e in errors if ':continuation.reason' in e.get('where','')])
        files=w.compile_export(self.f.pp)
        self.assertIn(reason,files['00_提示词.html']['text'])
        self.f.p['config']['continuation_display_version']=1
        with self.assertRaisesRegex(ValueError,'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
            self.render()
        self.adopt()
        for bad in ('',None,12):
            seg['continuation']['reason']=bad
            with self.assertRaisesRegex(ValueError,'CONTINUATION_REQUIRED'):
                self.render()
            self.f.save()
            self.assertTrue(any(e['code']=='CONTINUATION_REQUIRED' and e.get('where')==seg['id']
                                for e in w.check(self.f.pp)['errors']))
        self.bridge()
        self.f.b['segments'][1]['continuation']['edit_plan']['reason']=reason
        with self.assertRaisesRegex(ValueError,'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
            self.render(1)

    def test_unknown_is_not_converted_during_render_or_export(self):
        self.adopt()
        c=self.f.b['segments'][0]['continuation']
        for value in (None,'false',0):
            c['use']=value;before=copy.deepcopy(c)
            with self.assertRaisesRegex(ValueError,'CONTINUATION_DECISION_REQUIRED'):
                self.render()
            self.assertEqual(c,before)
        c.pop('use')
        self.f.save()
        with self.assertRaisesRegex(ValueError,'CONTINUATION_DECISION_REQUIRED'):
            w.compile_export(self.f.pp)
        self.assertNotIn('use',self.f.b['segments'][0]['continuation'])

    def test_false_with_source_still_fails_existing_guard(self):
        c=self.f.b['segments'][1]['continuation']
        c.update(use=False,**{'from':'EP01_A'})
        self.adopt()
        self.assertEqual(tail_source_errors(c,['EP01_A']),['NONCONTINUATION_HAS_SOURCE'])
        self.f.save()
        self.assertIn('NONCONTINUATION_HAS_SOURCE',{e['code'] for e in w.check(self.f.pp)['errors']})

    def bridge(self):
        self.f.direct_tail()
        current_fixture(self.f)
        self.adopt()

    def test_continue_without_tail_stays_continue_and_keeps_later_cut(self):
        self.bridge()
        seg=self.f.b['segments'][1]
        seg['continuation'].update(use=False,**{'from':None},reason='明确不用直接尾帧，既有持物由真实状态链接住')
        before=copy.deepcopy(seg)
        text=self.render(1)
        self.assertIn('延续画面：不使用尾帧',text)
        self.assertIn('延续前镜，承接动作与状态，不重演已完成动作',text)
        self.assertIn('转场：直接切，转看已有证据\n',text)
        self.assertNotIn('切镜至本镜取景；直接切',text)
        self.assertEqual(seg,before)
        self.assertEqual(seg['shots'][0]['photography']['relation'],'continue')
        self.assertEqual(seg['shots'][1]['photography']['relation'],'cut')

    def test_planned_tail_can_have_later_cut_and_keeps_opening_instruction(self):
        self.bridge()
        seg=self.f.b['segments'][1]
        seg['continuation'].update(status='planned')
        seg['continuation']['edit_plan']['reason']='先接住持纸末态，再在下一镜切到人物答话'
        text=self.render(1)
        self.assertIn('延续画面：计划使用第01集A段视频末帧；实际采用与引用待核',text)
        self.assertIn('段首安排：先接住持纸末态，再在下一镜切到人物答话',text)
        self.assertIn('转场：直接切，转看已有证据\n',text)
        self.assertNotIn('切镜至本镜取景；直接切',text)
        self.assertNotIn('已采纳视频末帧',text)

    def test_html_copy_details_overview_and_record_share_actual_selection(self):
        self.adopt();self.f.save()
        files=w.compile_export(self.f.pp)
        html=files['00_提示词.html']['text']
        self.assertIn('<th>尾帧引用</th>',html)
        self.assertNotIn('<th>尾帧来源</th>',html)
        self.assertEqual(html.count('<details><summary>段首与尾帧详情</summary>'),len(self.f.b['segments']))
        seg=self.f.b['segments'][0]
        p=dict(self.f.p,_path=str(self.f.pp))
        rows=fixed_export._rows(w,self.f.pp,self.f.rp,p,self.f.r,self.f.b,seg)
        record=fixed_export._record(w,p,self.f.r,self.f.b,seg,rows)
        self.assertEqual(record['continuation']['reason'],seg['continuation']['reason'])
        self.assertEqual(record['continuation']['rendered'],'不使用尾帧')
        self.assertIn('opening_and_cuts',record['continuation'])
        parsed=fixed_export._HTML();parsed.feed(html)
        self.assertEqual(parsed.pre['prompt-'+seg['id']],record['prompt'])

    def test_existing_html_stays_expanded_when_not_adopted(self):
        self.f.p['config'].pop('continuation_display_version',None);self.f.save()
        before=w.compile_export(self.f.pp)['00_提示词.html']['text']
        self.assertIn('<th>尾帧来源</th>',before)
        self.assertNotIn('<summary>段首与尾帧详情</summary>',before)
        self.f.p['config']['continuation_display_version']=1;self.f.save()
        self.assertEqual(w.compile_export(self.f.pp)['00_提示词.html']['text'],before)


class ExistingPackingDecisions(unittest.TestCase):
    def test_real_compose_hidden_reason_and_emitted_edit_instruction_follow_display(self):
        p,r,b,n,plan=inputs()
        n['narrator']={'name':'Narradora','role':'series_narrator','voice':'自然中音'}
        p['config'].update(continuation_display_version=2,segment_max=3)
        plan['construction_contract']=d.CURRENT_CONSTRUCTION_CONTRACT
        reason='Narradora 仅提供旁白声音，本镜另取证据，作者明确不需要直接尾帧输入'
        def decide():
            plan['input_sha256']=d.input_subject(p,r,b,n,construction_contract=plan['construction_contract'])
            preview=d.compose(p,r,b,n,plan,preview=True)
            plan['packing_sha256']=d.packing_subject(plan,preview['segments'])
            plan['continuations']={s['id']:{'use':False,'reason':reason} for s in preview['segments']}
            return preview
        preview=decide()
        final=d.compose(p,r,b,n,plan)
        self.assertEqual(len(final['segments']),2)
        self.assertTrue(all(s['continuation']['reason']==reason for s in final['segments']))
        second=preview['segments'][1]
        plan['continuations'][second['id']]['edit_plan']=dict(second['continuation']['edit_plan'],reason=reason)
        with self.assertRaisesRegex(ValueError,'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
            d.compose(p,r,b,n,plan)
        p['config']['continuation_display_version']=1
        decide()
        with self.assertRaisesRegex(ValueError,'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
            d.compose(p,r,b,n,plan)

    def test_actual_compose_still_requires_packing_and_explicit_decision(self):
        p,r,b,n,plan=inputs()
        p['config']['continuation_display_version']=2
        plan['construction_contract']=d.CURRENT_CONSTRUCTION_CONTRACT
        plan['input_sha256']=d.input_subject(p,r,b,n,construction_contract=plan['construction_contract'])
        preview=d.compose(p,r,b,n,plan,preview=True)
        self.assertTrue(all(s['continuation']['use'] is None for s in preview['segments']))
        with self.assertRaisesRegex(ValueError,'DRAFT_PACKING_PREVIEW_CHANGED'):
            d.compose(p,r,b,n,plan)
        plan['packing_sha256']=d.packing_subject(plan,preview['segments'])
        with self.assertRaisesRegex(ValueError,'DRAFT_CONTINUATION_DECISIONS_REQUIRED'):
            d.compose(p,r,b,n,plan)
        plan['continuations']={s['id']:{'use':False,'reason':'本段首镜以已设计房内取景开始，作者明确无直接尾帧视觉需求'} for s in preview['segments']}
        final=d.compose(p,r,b,n,plan)
        self.assertTrue(all(s['continuation']['use'] is False for s in final['segments']))
        plan['continuations'][preview['segments'][0]['id']]['use']=None
        with self.assertRaisesRegex(ValueError,'DRAFT_CONTINUATION_REASON_REQUIRED'):
            d.compose(p,r,b,n,plan)

    def test_scene_names_do_not_add_generation_boundaries_or_reset_ranges(self):
        events=[]
        for scope in ('办公室','走廊','车内','办公室'):
            events.append({'episode':'01','shots':[{'duration':2,'speech':[]}],
                'constraints':scope+'约束','global_scene':scope+'光照','sound':scope+'声场'})
        groups=d._pack_events_v2(events,{},30)
        self.assertEqual(len(groups),1)
        self.assertEqual(d._range_text(groups[0],'global_scene'),'镜01：办公室光照；镜02：走廊光照；镜03：车内光照；镜04：办公室光照')
        self.assertIn('镜03：车内声场',d._range_text(groups[0],'sound'))
        events[-1]['episode']='02'
        self.assertEqual(len(d._pack_events_v2(events,{},30)),2)
        events[-1]['episode']='01'
        self.assertEqual(len(d._pack_events_v2(events,{},4)),2)


if __name__=='__main__':unittest.main()
