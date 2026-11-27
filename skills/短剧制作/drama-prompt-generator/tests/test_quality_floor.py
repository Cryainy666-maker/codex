"""Synthetic coverage/staleness/isolation controls; no semantic or media acceptance."""
import copy
import shutil
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, w
from synthetic_quality import approve_synthetic_quality
import quality_contract as qc


class QualityFloorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='quality-floor-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root/'fixture')
        self.f.reviews()
        self.path = w.resolve(self.f.b['reviews']['continuity']['evidence'], self.f.pp.parent)
        self.report = w.load(self.path)
    def tearDown(self): self.tmp.cleanup()
    def bind(self):
        w.write(self.path, self.report)
        self.f.b['reviews']['continuity']['evidence'] = w.ref(self.path, self.f.pp.parent)
        self.f.save()
    def errors(self): self.bind(); return self.f.errors('delivery')
    def row(self): return self.report['quality']['segments'][0]
    def ledger(self):
        q = w.review_ledger(self.f.pp)
        q.update(status='pass', reviewer=self.report['reviewer'])
        for row in q['items']:
            for value in row['checks'].values():
                value.update(status='pass', reason='SYNTHETIC source-field contract control, not geometry review')
        approve_synthetic_quality(q['quality'])
        return q
    def refresh(self, previous=None): return w.review_ledger(self.f.pp, previous or self.report)

    def test_positive_legacy_fixture_has_all_six_and_range(self): self.assertEqual(self.errors(), set())
    def test_positive_compact_ledger(self): self.report=self.ledger(); self.assertEqual(self.errors(), set())
    def test_missing_quality_legacy_blocked(self):
        self.report.pop('quality'); self.assertIn('QUALITY_REVIEW_REQUIRED', self.errors())
    def test_missing_quality_compact_blocked(self):
        self.report=self.ledger(); self.report.pop('quality'); self.assertIn('QUALITY_REVIEW_REQUIRED', self.errors())
    def test_quality_pending_template_never_approved(self):
        q=w.review_ledger(self.f.pp)['quality']
        self.assertTrue(all(v=='pending' for r in q['segments'] for v in r['checks'].values()))
        self.assertTrue(all(r['status']=='pending' for r in q['episodes']))
    def test_one_fail_not_hidden_by_other_pass(self):
        self.row()['checks']['action']='fail';self.assertIn('QUALITY_SEGMENT_UNRESOLVED',self.errors())
    def test_one_pending_not_hidden_by_episode_pass(self):
        self.row()['checks']['wording']='pending';self.assertIn('QUALITY_SEGMENT_UNRESOLVED',self.errors())
    def test_na_not_accepted_for_any_universal_quality(self):
        self.row()['checks']['sound_rhythm']='not_applicable';self.assertIn('QUALITY_SEGMENT_UNRESOLVED',self.errors())
    def test_missing_dimension(self):
        self.row()['checks'].pop('story');self.assertIn('QUALITY_CRITERIA_COVERAGE_MISMATCH',self.errors())
    def test_missing_segment(self):
        self.report['quality']['segments'].pop();self.assertIn('QUALITY_COVERAGE_OR_ORDER_MISMATCH',self.errors())
    def test_duplicate_segment(self):
        self.report['quality']['segments'].append(copy.deepcopy(self.row()));self.assertIn('QUALITY_COVERAGE_OR_ORDER_MISMATCH',self.errors())
    def test_reordered_segment(self):
        self.report['quality']['segments'].reverse();self.assertIn('QUALITY_COVERAGE_OR_ORDER_MISMATCH',self.errors())
    def test_missing_episode(self):
        self.report['quality']['episodes']=[];self.assertIn('QUALITY_COVERAGE_OR_ORDER_MISMATCH',self.errors())
    def test_episode_pending(self):
        self.report['quality']['episodes'][0]['status']='pending';self.assertIn('QUALITY_EPISODE_READTHROUGH_UNRESOLVED',self.errors())
    def test_generic_observation(self):
        self.row()['observation']='通过';self.assertIn('QUALITY_OBSERVATION_REQUIRED',self.errors())
    def test_empty_episode_observation(self):
        self.report['quality']['episodes'][0]['observation']='';self.assertIn('QUALITY_OBSERVATION_REQUIRED',self.errors())
    def test_open_issue_cannot_be_laundered(self):
        self.row()['issues']=[{'status':'open','resolution':'unresolved synthetic wording conflict'}]
        self.assertIn('QUALITY_ISSUES_UNRESOLVED',self.errors())
    def test_resolved_issue_history_is_allowed(self):
        self.row()['issues']=[{'status':'resolved','resolution':'SYNTHETIC correction: retained actual source phrase and repaired the conflicting hand description'}]
        self.assertEqual(self.errors(),set())
    def test_anchor_relabel_without_review_fails(self):
        self.row()['anchor_refs'][0]['subject_sha256']='0'*64;self.assertIn('QUALITY_SUBJECT_STALE',self.errors())
    def test_episode_cannot_claim_complete_script(self):
        self.report['quality']['episodes'][0]['coverage']='full_episode';self.assertIn('QUALITY_SUBJECT_STALE',self.errors())
    def test_first_mid_last_cannot_replace_all_range(self):
        self.report['quality']['episodes'][0]['segment_ids']=[];self.assertIn('QUALITY_SUBJECT_STALE',self.errors())
    def test_missing_independent_quality_function(self):
        self.f.b['reviews']['independent']['functions']=[f for f in self.f.b['reviews']['independent']['functions'] if f['id']!='quality']
        self.assertIn('INDEPENDENT_QUALITY_COVERAGE_MISSING',self.errors())
    def test_refresh_unchanged_fail_preserved_root_pending(self):
        old=self.ledger();old['quality']['segments'][0]['checks']['story']='fail'
        new=self.refresh(old)
        self.assertEqual(new['status'],'pending');self.assertEqual(new['quality']['segments'][0]['checks']['story'],'fail')
        self.assertEqual(len(new['quality']['refresh']['recheck']),0)
    def test_change_segment_invalidates_dependent_quality_and_readthrough(self):
        old=self.ledger();self.f.b['segments'][0]['shots'][0]['picture']+='；指尖沿纸边停住。';self.f.save()
        q=self.refresh(old)['quality'];self.assertIn('segment:EP01_A',q['refresh']['recheck'])
        self.assertEqual(q['episodes'][0]['status'],'pending')
    def test_wrong_task_or_drama_quality_identity_blocked(self):
        self.report['quality']['project_id']='colonel-old';self.report['quality']['task_identity']='other task'
        self.assertIn('QUALITY_CONTEXT_STALE_OR_WRONG',self.errors())
    def test_rule_change_resets_findings(self):
        old=self.ledger();old['policy_fingerprint']='0'*64
        self.assertTrue(all(v=='pending' for r in self.refresh(old)['quality']['segments'] for v in r['checks'].values()))
    def test_quality_rule_tamper_resets_even_if_parent_identity_matches(self):
        old=self.ledger();old['quality']['policy_fingerprint']='0'*64
        self.assertTrue(self.refresh(old)['quality']['refresh']['recheck'])
    def test_copied_task_path_does_not_retain_approvals(self):
        old=self.ledger();dest=self.root/'copied';shutil.copytree(self.f.root,dest)
        q=w.review_ledger(dest/'task/project.json',old)['quality']
        self.assertTrue(all(v=='pending' for r in q['segments'] for v in r['checks'].values()))
    def test_no_recognized_sample_is_explicit_none_not_fake_approval(self):
        self.assertEqual(self.report['quality']['standard']['reference'],{'status':'none'})
        self.assertEqual(self.errors(),set())
    def test_adopted_sample_without_adoption_evidence_blocked(self):
        self.f.p['quality_reference']={'status':'adopted','sample':w.ref(self.f.evidence,self.f.pp.parent),'adopted_by':'synthetic actor','basis':'Synthetic reference control, not actual user acceptance'}
        self.f.save();self.f.reviews();self.report=w.load(self.path)
        self.assertIn('FILE_REF_REQUIRED',self.errors())
    def test_pending_reference_does_not_become_adopted(self):
        self.f.p['quality_reference']={'status':'pending'};self.f.save();self.f.reviews();self.report=w.load(self.path)
        self.assertIn('QUALITY_REFERENCE_PENDING_OR_INVALID',self.errors())
    def test_sample_actual_bytes_changed_not_just_declaration(self):
        sample=self.f.sources/'sample.txt';sample.write_text('SYNTHETIC sample one',encoding='utf-8')
        self.f.p['quality_reference']={'status':'adopted','sample':w.ref(sample,self.f.pp.parent),
            'adoption_evidence':w.ref(self.f.evidence,self.f.pp.parent),'adopted_by':'SYNTHETIC actor',
            'basis':'Synthetic selected clarity example, not actual human approval'}
        self.f.save();old=self.ledger();sample.write_text('SYNTHETIC sample changed',encoding='utf-8')
        q=self.refresh(old)['quality'];self.assertTrue(q['refresh']['recheck'])
    def test_valid_single_segment_has_one_comparison_and_scoped_coverage(self):
        # Tests quality schema only; removing a script segment is not an adopted-story pass.
        self.f.b['segments']=self.f.b['segments'][:1];self.f.save()
        q=qc.template(w,self.f.pp,w.continuity_targets(self.f.pp))
        self.assertEqual(q['episodes'][0]['comparison_ids'],['EP01_A'])
        self.assertEqual(q['episodes'][0]['coverage'],'task_adopted_segments_only')
    def test_short_static_or_long_description_not_rejected_by_word_count(self):
        self.row()['observation']='SYNTHETIC: source response uses a still shot; paper, speaker, holding state and words remain clear.'
        self.assertEqual(self.errors(),set())
    def test_extra_dimension_cannot_hide_required_set(self):
        self.row()['checks']['average']='pass';self.assertIn('QUALITY_CRITERIA_COVERAGE_MISMATCH',self.errors())
    def test_unrelated_later_segment_retains_earlier_quality(self):
        base=copy.deepcopy(self.f.b['segments'][1])
        for letter in 'CDEF':
            seg=copy.deepcopy(base);seg.update(id='EP01_'+letter,label=letter)
            for sh in seg['shots']:sh['speech']=[];sh['action_ids']=[]
            self.f.b['segments'].append(seg)
        previous=None
        for seg in self.f.b['segments']:
            for i,sh in enumerate(seg['shots']):sh['continuity']['from']=previous;previous=w.shot_key(seg,i)
        self.f.save();old=self.ledger()
        self.f.b['segments'][4]['shots'][0]['picture']+='；指尖停在纸边。';self.f.save()
        q=self.refresh(old)['quality']
        self.assertIn('segment:EP01_A',q['refresh']['retained'])
        self.assertIn('segment:EP01_E',q['refresh']['recheck'])
        self.assertIn('episode:01',q['refresh']['recheck'])
    def test_other_episode_readthrough_can_be_reused(self):
        # Keep a real gap from adjacent segments to isolate actual dependencies.
        base=copy.deepcopy(self.f.b['segments'][1])
        for ep,letter in [('01','C'),('02','A'),('02','B'),('02','C')]:
            seg=copy.deepcopy(base);seg.update(id='EP'+ep+'_'+letter,episode=ep,label=letter)
            if ep=='02' and letter=='A':seg['continuation']['state']='Inés在门内，右手持纸。'
            for sh in seg['shots']:sh['speech']=[];sh['action_ids']=[]
            self.f.b['segments'].append(seg)
        self.f.save();old=self.ledger();self.f.b['segments'][0]['shots'][0]['picture']+='；纸边停住。';self.f.save()
        q=self.refresh(old)['quality'];self.assertIn('episode:02',q['refresh']['retained'])
        self.assertIn('episode:01',q['refresh']['recheck'])
    def test_tailframe_dependency_change_invalidates_consumer(self):
        base=copy.deepcopy(self.f.b['segments'][1])
        for letter in 'CDEF':
            seg=copy.deepcopy(base);seg.update(id='EP01_'+letter,label=letter)
            for sh in seg['shots']:sh['speech']=[];sh['action_ids']=[]
            self.f.b['segments'].append(seg)
        self.f.b['segments'][-1]['continuation'].update(use=True,**{'from':'EP01_A'})
        self.f.save();old=self.ledger()
        self.f.b['segments'][0]['shots'][-1]['continuity']['end_state']+='；指尖在纸边。';self.f.save()
        self.assertIn('segment:EP01_F',self.refresh(old)['quality']['refresh']['recheck'])
    def test_quality_standard_actual_file_changes_global_subject(self):
        sample=self.f.sources/'quality.txt';sample.write_text('SYNTHETIC style one',encoding='utf-8')
        self.f.p['quality_reference']={'status':'adopted','sample':w.ref(sample,self.f.pp.parent),
            'adoption_evidence':w.ref(self.f.evidence,self.f.pp.parent),'adopted_by':'SYNTHETIC actor',
            'basis':'Synthetic source-byte dependency control, not real adoption'}
        self.f.save();before=w.snapshot(self.f.pp);sample.write_text('SYNTHETIC style two',encoding='utf-8')
        self.assertNotEqual(before,w.snapshot(self.f.pp))
    def test_production_never_imports_synthetic_approval_helper(self):
        for p in (w.PACKAGE/'scripts').glob('*.py'):
            self.assertNotIn('synthetic_quality',p.read_text(encoding='utf-8'))


if __name__=='__main__':unittest.main()
