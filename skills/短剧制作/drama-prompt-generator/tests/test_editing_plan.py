"""TEST FIXTURE: designed cuts, legal holds, state handoff and actual exports.

These fixtures do not prove pixels, real adoption, human review or video quality.
"""
import copy
import unittest
import test_production_contract as support
from test_workflow import w


class EditingTests(unittest.TestCase):
    setUp=support.ProductionTests.setUp
    tearDown=support.ProductionTests.tearDown
    flat=support.ProductionTests.flat
    save=support.ProductionTests.save
    codes=support.ProductionTests.codes
    ledger=support.ProductionTests.ledger
    write_ledger=support.ProductionTests.write_ledger
    oracle=support.ProductionTests.oracle
    triads=support.ProductionTests.triads
    export=support.ProductionTests.export
    state_pair=support.ProductionTests.state_pair
    chain=support.ProductionTests.chain

    def bridge(self):
        self.f.synthetic_auto_production=True;self.f.direct_tail();self.f.synthetic_auto_production=False
        self.triads();self.assertEqual(self.codes(),set())

    def test_K01_cut_plan_required_before_build(self):
        c=self.f.b['segments'][1]['continuation'];self.assertEqual(self.codes(),set())
        c.pop('edit_plan');self.assertIn('BOUNDARY_EDIT_PLAN_REQUIRED',self.codes())
        self.assertEqual(w.build(self.f.pp,self.root/'missing_plan')['status'],'BLOCKED')
        self.triads();self.assertEqual(self.codes(),set())

    def test_K02_tail_brief_continue_then_real_cut_is_legal_and_emitted(self):
        self.bridge();out=self.export('bridge')
        text=(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn('切镜安排：段首先承接前镜',text)
        self.assertIn('本段首次切镜在分镜02',text)
        self.assertIn('延续前镜，承接动作与状态，不重演已完成动作',text);self.assertIn('切镜至本镜取景',text)
        self.assertIn('当前仅为文字计划',text);self.assertNotIn('已采纳视频末帧',text)
        self.assertNotIn('EP01_B/shot02',text)
        report=w.load(out/'03_源事实_连续摄影_变更保护.json')
        self.assertEqual(report['editing_plan'][0]['first_cut_target'],'EP01_B/shot02')
        self.assertEqual(report['camera_units'][1]['seconds'],2.6)

    def test_K03_direct_tail_cannot_start_at_incompatible_cut(self):
        c=self.f.b['segments'][1]['continuation'];c.update(use=True,**{'from':'EP01_A'});self.triads()
        codes=self.codes();self.assertIn('DIRECT_TAIL_START_REQUIRES_CONTINUATION',codes)
        self.assertIn('DIRECT_TAIL_START_FRAME_INCOMPATIBLE',codes)
        c.update(use=False,**{'from':None},reason='改从新角度观察持纸反应，保右手和已完成动作')
        self.assertEqual(self.codes(),set())

    def test_K04_cut_preserves_required_state_without_repeating_action(self):
        prev,cur=self.state_pair({'paper.holder':'ines','approach.phase':'completed','contact':'none'})
        self.assertEqual(self.codes(),set())
        cur['state_facts']['start']['approach.phase']='starting';self.oracle(cur,start=cur['state_facts']['start']);self.triads()
        self.assertIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',self.codes())
        cur['state_facts']['start']['approach.phase']='completed';self.oracle(cur,start=cur['state_facts']['start']);self.triads()
        self.assertEqual(self.codes(),set())

    def test_K05_declared_first_cut_and_entry_must_match_shots(self):
        c=self.f.b['segments'][1]['continuation'];self.assertEqual(self.codes(),set())
        for field,value in [('entry_relation','continue'),('first_cut_target','EP01_B/shot02'),('first_cut_target','EP99_Z/shot09')]:
            with self.subTest(field=field,value=value):
                original=c['edit_plan'][field];c['edit_plan'][field]=value
                self.assertIn('BOUNDARY_EDIT_PLAN_MISMATCH',self.codes());c['edit_plan'][field]=original
        self.assertEqual(self.codes(),set())

    def test_K06_tail_alone_is_not_a_cut_or_hold_purpose(self):
        self.bridge();edit=self.f.b['segments'][1]['continuation']['edit_plan']
        for reason in ('因为用了尾帧','继续沿用同一机位','because of the tail frame'):
            edit['reason']=reason;self.assertIn('BOUNDARY_EDIT_PURPOSE_REQUIRED',self.codes())
        edit['reason']='先保留已接稳纸张的手势，再切听者反应';self.assertEqual(self.codes(),set())

    def test_K07_three_segments_do_not_reset_camera_duration(self):
        self.chain();self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',self.codes())
        self.f.p['config']['camera_policy']['max_seconds']=4.2;self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',self.codes())
        self.f.p['config']['camera_policy']['max_seconds']=3
        for n,s in enumerate(self.f.b['segments'][1:3],1):
            p=s['shots'][0]['photography'];p.update(relation='cut',unit_id='title-is-not-cut-'+str(n))
        self.triads();codes=self.codes()
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',codes);self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',codes)

    def test_K08_no_cut_in_short_segment_is_legal_not_forced_to_cut(self):
        self.chain(count=2,seconds=1.3);c=self.f.b['segments'][1]['continuation']
        self.assertIsNone(c['edit_plan']['first_cut_target']);self.assertEqual(self.codes(),set())
        out=self.export('short_hold');text=(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn('本段暂不切镜，仍按整条连续镜头累计时长',text)
        c['edit_plan']['first_cut_target']='EP01_B/shot01';self.assertIn('BOUNDARY_EDIT_PLAN_MISMATCH',self.codes())

    def test_K09_edit_plan_change_invalidates_review_and_cross_field_anchor(self):
        self.f.reviews();self.assertEqual(self.codes('delivery'),set())
        c=self.f.b['segments'][1]['continuation'];c['edit_plan']['reason']='保留已完成持纸，切至面部反应以承接问句'
        self.assertIn('CONTINUITY_REVIEW_MISSING_OR_STALE',self.codes('delivery'))
        self.f.reviews();self.assertEqual(self.codes('delivery'),set())
        path=w.resolve(self.f.b['reviews']['continuity']['evidence'],self.f.pp.parent);review=w.load(path)
        for row in review['items']:
            row['checks']['axis']['checked_text'].pop('segment.edit_plan',None)
        w.write(path,review);self.f.b['reviews']['continuity']['evidence']=w.ref(path,self.f.pp.parent)
        self.assertIn('CONTINUITY_EDIT_PLAN_EVIDENCE_REQUIRED',self.codes('delivery'))

    def test_K10_emitted_cut_purpose_cannot_inject_work_paths_or_bgm(self):
        edit=self.f.b['segments'][1]['continuation']['edit_plan']
        for reason in ('D:/work/private.txt','添加BGM烘托切镜'):
            edit['reason']=reason;self.assertTrue(self.codes())
        edit['reason']='不要添加BGM；在原纸张动作完成后切反应';self.assertEqual(self.codes(),set())

    def test_K11_actual_cut_instruction_tamper_is_not_saved_by_rehash(self):
        self.bridge();out=self.export('actual_tamper');p=out/'第01集/B段/提示词.txt'
        p.write_text(p.read_text(encoding='utf-8').replace('切镜至本镜取景','继续相同机位不切镜'),encoding='utf-8')
        manifest=w.load(out/'manifest.json');manifest['files']=[w.ref(w.resolve(r,out),out) for r in manifest['files']];w.write(out/'manifest.json',manifest)
        self.assertTrue(w.verify_export(self.f.pp,out)['errors'])

    def test_K12_template_leaves_editing_undecided_and_task_unchanged(self):
        self.save();before=w.digest(self.f.bp);data=w.pending_template(self.f.p,self.f.b)
        edit=data['editing'][0]['edit_plan']
        self.assertIsNone(edit['entry_relation']);self.assertIsNone(edit['first_cut_target']);self.assertEqual(edit['reason'],'')
        self.assertEqual(before,w.digest(self.f.bp))

    def test_K13_cut_and_continue_must_match_explicit_transition_text(self):
        self.bridge();sh=self.f.b['segments'][1]['shots'][0]
        sh['transition']='直接切至新角度';self.triads()
        self.assertIn('CONTINUE_TRANSITION_CLAIMS_CUT',self.codes())
        sh['transition']='不切至新角度，保持已经完成的持纸状态';self.triads();self.assertEqual(self.codes(),set())
        cut=self.f.b['segments'][1]['shots'][1];cut['transition']='不切镜，延续前镜';self.triads()
        self.assertIn('CUT_TRANSITION_CLAIMS_CONTINUATION',self.codes())

    def test_root_negated_continue_does_not_block_a_real_cut(self):
        sh=self.f.b['segments'][1]['shots'][0]
        for transition in ('不要延续前镜取景，切至纸张反应','不再继续前镜，切到听者反应'):
            sh['transition']=transition;self.triads();self.assertEqual(self.codes(),set())
        sh['transition']='不要延续前镜取景，但后面继续前镜';self.triads()
        self.assertIn('CUT_TRANSITION_CLAIMS_CONTINUATION',self.codes())

    def test_independent_reason_approval_placeholders_cannot_replace_cut_purpose(self):
        edit=self.f.b['segments'][1]['continuation']['edit_plan']
        for reason in ('pass',' PASS. ','通过。','全部通过！','OK.','待定','n/a'):
            with self.subTest(reason=reason):
                edit['reason']=reason;self.assertIn('BOUNDARY_EDIT_PURPOSE_REQUIRED',self.codes())
        edit['reason']='通过门口后切看已接稳的纸张，保持原右手';self.assertEqual(self.codes(),set())

    def test_independent_negated_direct_and_hard_cut_do_not_become_positive_cuts(self):
        self.bridge();sh=self.f.b['segments'][1]['shots'][0]
        for transition in ('不要直接切，保持当前取景连续。','不要硬切，承接当前人物动作。','无需再切镜，保已完成持纸。','Do not cut to another angle; retain the completed handoff.'):
            with self.subTest(transition=transition):
                sh['transition']=transition;self.triads();self.assertEqual(self.codes(),set())
        sh['transition']='不要直接切，随后硬切至新角度';self.triads()
        self.assertIn('CONTINUE_TRANSITION_CLAIMS_CUT',self.codes())


if __name__=='__main__':unittest.main()
