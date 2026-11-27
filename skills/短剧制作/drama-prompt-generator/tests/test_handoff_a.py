"""Synthetic A-variant controls; no real image/model/geometry approval."""
import copy
import html
import re
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture,w


class HandoffATests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='handoff-a-')
        self.root=Path(self.tmp.name);self.f=Fixture(self.root/'fixture')
    def tearDown(self):self.tmp.cleanup()
    def data(self,seg=None):
        self.f.save();self.f.p['_path']=str(self.f.pp)
        return w.handoff_data(self.f.p,self.f.r,self.f.b,seg or self.f.b['segments'][1])
    def text(self,seg=None):
        self.f.save();self.f.p['_path']=str(self.f.pp)
        return w.render_segment(self.f.p,self.f.r,self.f.b,seg or self.f.b['segments'][1])
    def add_temporary_pair(self):
        f=self.f
        f.names.update(courier={'name':'OldCourier','direct_description':'imageA 灰衣快递员','voice':'短促中音'},
                       guard={'name':'NewGuard','direct_description':'imageA 蓝衣守卫','voice':'低音稳重'})
        w.write(f.name_file,f.names);f.p['sources']['names']=w.ref(f.name_file,f.pp.parent)
        a,b=f.b['segments'];a['shots'][-1]['visible_ids'].append('courier')
        b['shots'][0]['visible_ids'].append('guard')
        a['shots'][-1]['continuity']['end_state']='OldCourier站在门外，右手松开信封；Inés仍持纸。'
        f.save();return a,b
    def test_nine_fields_order_for_each_shot_and_all_exports(self):
        f=self.f;out=self.root/'export';r=w.build(f.pp,out)
        self.assertEqual(r['status'],'DRAFT_EXPORT_WRITTEN',r)
        expected=['衔接','转场','镜头','运镜','站位','画面','音效','旁白','对白']
        for seg in f.b['segments']:
            folder=out/'第01集'/(seg['label']+'段');text=(folder/'提示词.txt').read_text(encoding='utf-8')
            for part in re.split(r'\n分镜\d{2} ',text)[1:]:
                fields=[line.split('：')[0] for line in part.splitlines() if '：' in line and line.split('：')[0] in expected]
                self.assertEqual(fields,expected)
            self.assertIn(html.escape(text),(folder/'提示词.html').read_text(encoding='utf-8'))
            self.assertIn(html.escape(text),(out/'第01集/00_本集提示词.html').read_text(encoding='utf-8'))
        self.assertEqual(w.verify_export(f.pp,out)['errors'],[])
    def test_opening_uses_source_start_without_fictional_predecessor(self):
        a=self.f.b['segments'][0];self.assertIn('衔接：开篇，无上一镜；本镜起态：仍持证据，右手未松',self.text(a))
    def test_opening_cannot_use_nonopening_derived_marker(self):
        self.f.b['segments'][0]['continuation']['state']=w.STATE_MARKER
        self.f.save();self.assertIn('A_OPENING_STATE_REQUIRED',self.f.errors())
        result=w.build(self.f.pp,self.root/'not-allowed')
        self.assertEqual(result['status'],'BLOCKED');self.assertFalse((self.root/'not-allowed').exists())
    def test_partial_continued_scene_does_not_claim_no_previous_shot(self):
        seg = self.f.b['segments'][0]
        first = seg['shots'][0]
        source = self.f.b['story_units'][0]
        first.setdefault('source_context_ids', []).append(source['id'])
        source['scene_heading_zh'] = '六楼住户门口（承接上集）'
        self.assertIn('衔接：开篇，无上一镜；本镜起态：', self.text(seg))
        self.f.p.setdefault('config', {})['shot_design_contract'] = w.shot_design.CONTRACT
        self.assertTrue(self.data(seg)['texts'][id(first)].startswith('承接原剧本前场；本镜起态：'))
        source['scene_heading_zh'] = '新一天的门口'
        self.assertTrue(self.data(seg)['texts'][id(first)].startswith('开篇，无上一镜；本镜起态：'))

    def test_within_segment_previous_result_is_used_without_replay(self):
        a=self.f.b['segments'][0];a['shots'][0]['continuity']['end_state']='Inés已经站稳，右手持纸。'
        t=self.text(a);self.assertIn('衔接：上一镜末态：Image1001已经站稳，右手持纸。',t)
    def test_boundary_uses_actual_last_shot(self):
        a,b=self.f.b['segments'];a['shots'][0]['continuity']['end_state']='Inés坐着。'
        a['shots'][-1]['continuity']['end_state']='Inés站在门内，右手持纸。'
        self.assertIn('衔接：上一镜末态：Image1001站在门内，右手持纸。',self.text(b))
    def test_tailframe_source_does_not_override_narrative_predecessor(self):
        a,b=self.f.b['segments'];a['shots'][-1]['continuity']['end_state']='Inés坐着，右手持纸。'
        b['shots'][-1]['continuity']['end_state']='Inés已经站稳，右手持纸。'
        c=copy.deepcopy(b);c.update(id='EP01_C',label='C');c['continuation'].update(use=True,**{'from':a['id']})
        for i,s in enumerate(c['shots']):s['continuity']['from']='EP01_B/shot02' if i==0 else 'EP01_C/shot01'
        self.f.b['segments'].append(c)
        t=self.text(c);self.assertIn('计划使用第01集A段',t)
        self.assertIn('衔接：上一镜末态：Image1001已经站稳',t)
    def test_wrong_from_is_rejected_even_though_renderer_derives_true_previous(self):
        self.f.b['segments'][1]['shots'][0]['continuity']['from']='EP01_A/shot01'
        self.f.save();self.assertIn('SHOT_CONTINUITY_PREDECESSOR_WRONG',self.f.errors())
    def test_legacy_free_state_is_rejected_and_not_silently_exported(self):
        self.f.b['segments'][1]['continuation']['state']='左手空着，站在窗外'
        self.f.save();self.assertIn('A_LEGACY_STATE_MUST_MIGRATE',self.f.errors())
        self.assertNotIn('左手空着，站在窗外',self.text())
    def test_header_does_not_duplicate_incoming_state(self):
        t=self.text();header=t.split('分镜01')[0]
        self.assertNotIn('右手未松',header);self.assertNotIn(w.STATE_MARKER,header)
        self.assertIn('人物起态见首镜衔接',header)
    def test_global_environment_rejects_known_character_but_accepts_environment(self):
        b=self.f.b['segments'][1];b['global_scene']='夜间木门，Inés站在左侧';self.f.save()
        self.assertIn('A_GLOBAL_SCENE_CHARACTER_REFERENCE',self.f.errors())
        b['global_scene']='夜间木门，门外有窄台阶';self.f.save();self.assertEqual(self.f.errors(),set())
    def test_alias_collision_is_mapped_by_entity_and_not_counted_as_current_appearance(self):
        a,b=self.add_temporary_pair();d=self.data(b);text=d['texts'][id(b['shots'][0])]
        self.assertIn('imageB站在门外',text);self.assertNotIn('imageA站在门外',text)
        t=self.text(b);self.assertIn('NewGuard=imageA 蓝衣守卫',t)
        self.assertIn('OldCourier=imageB 灰衣快递员',t);self.assertIn('上镜承接参考（不表示本镜出镜）',t)
        self.assertIn('不据此声明本镜在场或出镜',w.mapping_text(d['rows']))
        self.assertIn('不据此声明本镜在场或出镜',w.mapping_html(d['rows'],{}))
        self.assertNotIn('courier',b['shots'][0]['visible_ids'])
        appearances={x['entity_id']:x for x in self.f.b['appearances']['entities']}
        self.assertEqual(appearances['courier']['segments'],[a['id']])
    def test_alias_reserves_all_segment_visible_aliases_and_whole_tokens(self):
        a,b=self.add_temporary_pair();self.f.names['other']={'name':'Other','direct_description':'imageB 白衣访客','voice':'清楚中音'}
        w.write(self.f.name_file,self.f.names);self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        b['shots'][-1]['visible_ids'].append('other');a['shots'][-1]['continuity']['end_state']+='；imageAlpha是墙上原有标记。'
        d=self.data(b);t=d['texts'][id(b['shots'][0])]
        self.assertIn('imageC站在门外',t);self.assertIn('imageAlpha',t)
    def test_undefined_source_alias_is_blocked(self):
        self.f.b['segments'][0]['shots'][-1]['continuity']['end_state']='imageZ仍握纸。'
        self.f.save();self.assertIn('HANDOFF_SOURCE_CODE_UNDEFINED',self.f.errors())
    def test_source_segment_alias_stays_defined_when_previous_shot_is_cropped(self):
        a,b=self.add_temporary_pair()
        a['shots'][-1]['visible_ids'].remove('courier')
        a['shots'][0]['visible_ids'].append('courier')
        a['shots'][-1]['visibility']['offscreen_ids']=['courier']
        a['shots'][-1]['continuity']['end_state']='imageA已从旁门离开；Inés右手持纸。'
        self.f.save();self.assertEqual(self.f.errors(),set())
        self.assertIn('imageB已从旁门离开',self.data(b)['texts'][id(b['shots'][0])])
        self.assertNotIn('courier',b['shots'][0]['visible_ids'])
        # A defined source-segment alias is allowed; a never-defined alias remains an error.
        a['shots'][-1]['continuity']['end_state']='imageZ已从旁门离开；Inés右手持纸。'
        self.f.save();self.assertIn('HANDOFF_SOURCE_CODE_UNDEFINED',self.f.errors())
        a['shots'][-1]['continuity']['end_state']='imageA已从旁门离开；Inés右手持纸。'
        self.f.names['other_courier']={'name':'OtherCourier','direct_description':'imageA 蓝衣快递员','voice':'低音'}
        w.write(self.f.name_file,self.f.names);self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        a['shots'][0]['visible_ids'].append('other_courier')
        self.f.save();self.assertIn('HANDOFF_SOURCE_ALIAS_AMBIGUOUS',self.f.errors())
    def test_prior_only_prop_is_defined_as_history_and_exported(self):
        a,b=self.f.b['segments'];a['shots'][-1]['continuity']['end_state']='Inés仍持Prop3001。'
        for s in b['shots']:s['resource_ids'].remove('r3')
        d=self.data(b);r=next(r for r in d['rows'] if r['code']=='Prop3001')
        self.assertEqual(r['reference_role'],'handoff');self.assertEqual(r['resource_id'],'r3')
        self.assertIn('上镜承接参考（不表示本镜出镜）：evidence=Prop3001',self.text(b))
    def test_scene_change_and_ellipsis_render_different_state_cues(self):
        b=self.f.b['segments'][1]
        cases = {'scene_change':'换场前的上一镜末态（本镜按新场站位重建）',
                 'ellipsis':'省时前的上一镜末态（核对省去过程后仍然有效的状态）'}
        for mode, prefix in cases.items():
            with self.subTest(mode=mode):
                b['shots'][0]['continuity']['mode']=mode
                self.assertTrue(self.data(b)['texts'][id(b['shots'][0])].startswith(prefix))
    def test_new_episode_is_an_opening_not_previous_episode_inheritance(self):
        b=self.f.b['segments'][1];b['episode']='02';b['id']='EP02_A';b['label']='A'
        b['continuation']['state']='黎明初态，右手持纸';b['shots'][0]['continuity'].update(mode='opening',**{'from':None})
        text=self.data(b)['texts'][id(b['shots'][0])]
        self.assertEqual(text,'开篇，无上一镜；本镜起态：黎明初态，右手持纸')
    def test_owner_headers_incoming_and_source_are_mandatory_evidence(self):
        self.f.reviews();q=w.resolve(self.f.b['reviews']['continuity']['evidence'],self.f.pp.parent)
        report=w.load(q);row=next(r for r in report['items'] if r['target'].startswith('boundary:'))
        targets={x['target']:x for x in w.continuity_targets(self.f.pp)};target=targets[row['target']]
        self.assertEqual(target['fields']['previous.segment.global_scene'],self.f.b['segments'][0]['global_scene'])
        for key in ('current.incoming','current.incoming_origin','previous.segment.constraints','next.segment.global_scene'):
            for domain in ('continuity','position'):
                mutated=copy.deepcopy(report);r=next(r for r in mutated['items'] if r['target']==row['target'])
                r['checks'][domain]['checked_text'].pop(key)
                w.write(q,mutated);self.f.b['reviews']['continuity']['evidence']=w.ref(q,self.f.pp.parent);self.f.save()
                self.assertIn('CONTINUITY_CROSS_FIELD_EVIDENCE_REQUIRED',self.f.errors('delivery'))
    def test_predecessor_change_invalidates_next_local_fingerprint_and_reviews(self):
        self.f.reviews();before=w.snapshot(self.f.pp,'EP01_B')
        self.f.b['segments'][0]['shots'][-1]['continuity']['end_state']='Inés右手持纸，目光移向门。';self.f.save()
        self.assertNotEqual(before,w.snapshot(self.f.pp,'EP01_B'))
        self.assertIn('CONTINUITY_REVIEW_MISSING_OR_STALE',self.f.errors('delivery'))
    def test_program_records_do_not_prove_semantic_consistency(self):
        self.f.b['segments'][1]['shots'][0]['space']='Inés仍在门内，纸在左手'
        self.f.save();self.f.reviews();r=w.check(self.f.pp,'delivery')
        self.assertEqual(r['errors'],[]);self.assertFalse(r['semantic_verified_by_tool'])
        # A real reviewer must mark the known right->left contradiction fail.
        q=w.resolve(self.f.b['reviews']['continuity']['evidence'],self.f.pp.parent);report=w.load(q)
        row=next(x for x in report['items'] if x['target']=='shot:EP01_B/shot01')
        row['checks']['hands'].update(status='fail',reason='Synthetic hand contradiction; no adopted transfer to left hand')
        w.write(q,report);self.f.b['reviews']['continuity']['evidence']=w.ref(q,self.f.pp.parent);self.f.save()
        self.assertIn('CONTINUITY_FINDING_UNRESOLVED',self.f.errors('delivery'))

if __name__=='__main__':unittest.main()
