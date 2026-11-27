"""Real state/file/version checks against synthetic user excerpts, never creative acceptance."""
import contextlib
import copy
import io
import json
import unittest
import test_adaptation_workflow as base

w = base.w


class InterviewTests(unittest.TestCase):
    def setUp(self):
        self.f = base.WorkflowTests()
        self.f.setUp()
        self.p, self.path, self.root = self.f.p, self.f.path, self.f.root

    def tearDown(self):
        self.f.tearDown()

    def decision(self):
        return self.p['character_interview']['decisions'][0]

    def result(self, stage='design'):
        return w.check(self.p, self.path, stage, include_reviews=False)

    def errors(self):
        return {e['code'] for e in self.result()['errors']}

    def test_fresh_default_requires_real_interview(self):
        p = w.template('new-drama', 'New drama')
        self.assertIs(p['scope']['character_interview_required'], True)
        c = w.Check(p, self.path, 'design'); c.interview()
        self.assertIn('INTERVIEW_EMPTY', {e['code'] for e in c.errors})

    def test_missing_record_blocks_design_not_analysis(self):
        self.p.pop('character_interview')
        self.assertIn('INTERVIEW_REQUIRED', self.errors())
        self.assertEqual(self.result('analysis')['errors'], [])

    def test_pending_decision_blocks_even_if_top_settled(self):
        self.decision()['state'] = 'pending'
        self.assertIn('INTERVIEW_PENDING', self.errors())

    def test_recommendation_never_counts_as_answer(self):
        d = self.decision()
        d['recommendation'] = d.pop('answer_text')
        self.assertIn('INTERVIEW_ANSWER', self.errors())

    def test_actual_asked_question_and_answer_pass(self):
        self.assertEqual(self.result()['errors'], [])
        self.assertEqual(self.result()['interview_status'], 'records_current')

    def test_provided_answer_reused_without_reasking(self):
        d = self.decision(); d['origin'] = 'provided'; d.pop('question_text')
        d['source']['start_line'] = 3
        self.assertEqual(self.errors(), set())

    def test_scoped_delegation_is_separate(self):
        d = self.decision(); d['origin'] = d['state'] = 'delegated'; d.pop('question_text')
        d['answer_text'] = 'You may choose the bride temperament within the existing plot.'
        self.f.write('inputs/delegation.txt', 'SYNTHETIC DELEGATION FOR TEST ONLY\n'+d['answer_text']+'\n')
        d['source'] = {'path':'inputs/delegation.txt','sha256':w.file_hash(self.root/'inputs/delegation.txt'),'start_line':2,'end_line':2}
        self.assertEqual(self.errors(), set())
        d['state'] = 'answered'
        self.assertIn('INTERVIEW_STATE', self.errors())

    def test_whole_file_match_outside_declared_window_rejected(self):
        self.decision()['source'].update(start_line=1, end_line=1)
        self.assertIn('INTERVIEW_ANSWER', self.errors())

    def test_wrong_question_rejected_even_with_correct_answer(self):
        self.decision()['question_text'] = 'Make the sister a gangster instead?'
        self.assertIn('INTERVIEW_QUESTION', self.errors())

    def test_answer_only_window_cannot_stand_for_asked_pair(self):
        self.decision()['source'].update(start_line=3, end_line=3)
        self.assertIn('INTERVIEW_QUESTION', self.errors())

    def test_line_zero_or_out_of_range_rejected(self):
        self.decision()['source'].update(start_line=0, end_line=300)
        self.assertIn('INTERVIEW_LOCATOR', self.errors())

    def test_source_bytes_drift_is_detected(self):
        p = self.root/'inputs/user-decisions.txt'
        p.write_text(p.read_text(encoding='utf-8')+'Changed source\n',encoding='utf-8')
        self.assertIn('FILE_DRIFT', self.errors())

    def test_source_change_invalidates_design_but_not_analysis(self):
        a=w.fingerprint(self.p,self.path,'analysis'); d=w.fingerprint(self.p,self.path,'design')
        p=self.root/'inputs/user-decisions.txt'; p.write_text(p.read_text(encoding='utf-8')+'changed\n',encoding='utf-8')
        self.assertEqual(a,w.fingerprint(self.p,self.path,'analysis'))
        self.assertNotEqual(d,w.fingerprint(self.p,self.path,'design'))

    def test_changed_answer_invalidates_design_review(self):
        self.f.create_review(stage='design')
        self.decision()['application'] += ' A revised application.'
        c=w.Check(self.p,self.path,'design'); c.review(self.p['reviews'][-1])
        self.assertTrue(c.errors)

    def test_target_must_exist_and_match_current_design(self):
        self.decision()['targets'][0]['pointer']='/design/characters/nonexistent'
        self.assertIn('INTERVIEW_APPLICATION',self.errors())

    def test_target_cannot_point_to_its_own_claim(self):
        self.decision()['targets'][0]['pointer']='/character_interview/status'
        self.assertIn('INTERVIEW_APPLICATION',self.errors())

    def test_target_value_drift_requires_application_review(self):
        self.p['design']['characters']['decision']='An unrelated revised identity scheme.'
        self.assertIn('INTERVIEW_APPLICATION_DRIFT',self.errors())

    def test_legacy_result_explicitly_readonly_not_current_design(self):
        self.p['scope'].pop('character_interview_required'); self.p.pop('character_interview')
        before=copy.deepcopy(self.p); r=self.result()
        self.assertEqual(r['status'],'LEGACY_READONLY')
        self.assertEqual(r['validation_mode'],'legacy_readonly')
        self.assertFalse(r['current_design_release'])
        self.assertEqual(self.p,before)

    def test_legacy_batch_cannot_aggregate_into_current_status(self):
        self.p['scope'].pop('character_interview_required'); self.p.pop('character_interview'); self.f.save()
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            code=w.main(['batch',str(self.path),'--stage','design'])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue())['status'],'LEGACY_READONLY')

    def test_false_without_current_scope_basis_is_rejected(self):
        self.p['scope']['character_interview_required']=False
        self.assertTrue(self.errors())

    def test_scope_exemption_needs_real_quote_and_reason(self):
        self.p['scope']['character_interview_required']=False
        self.f.write('inputs/local-scope.txt','SYNTHETIC USER SCOPE\nFix this typo only; do not change any character setting.\n')
        self.p['scope']['character_interview_exemption']={'reason':'The test task is spelling-only without character design.','answer_text':'Fix this typo only; do not change any character setting.',
            'source':{'path':'inputs/local-scope.txt','sha256':w.file_hash(self.root/'inputs/local-scope.txt'),'start_line':2,'end_line':2}}
        self.assertEqual(self.result()['interview_status'],'not_applicable_recorded')
        self.assertFalse(self.errors())

    def test_interview_cli_is_scoped_not_whole_design(self):
        self.p['original_events']=[]; self.f.save()
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            code=w.main(['interview-check',str(self.path)])
        r=json.loads(out.getvalue()); self.assertEqual(code,0)
        self.assertEqual(r['status'],'INTERVIEW_RECORDS_CURRENT')
        self.assertFalse(r['current_design_release'])
        self.assertTrue(r['interview_decisions_ready'])
        self.assertIn('no source-analysis',r['meaning'])

    def test_cli_missing_record_is_failure_without_mutation(self):
        self.p.pop('character_interview'); self.f.save(); before=self.path.read_bytes()
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            code=w.main(['interview-check',str(self.path)])
        self.assertEqual(code,1)
        self.assertEqual(before,self.path.read_bytes())


if __name__=='__main__':
    unittest.main()
