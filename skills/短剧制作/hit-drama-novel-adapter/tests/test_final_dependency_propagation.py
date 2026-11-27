"""A terminal record must bind the current dependencies of required reviews."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import unittest

SPEC=importlib.util.spec_from_file_location('final_dependency_fixture',Path(__file__).with_name('test_adaptation_workflow.py'))
fixture=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fixture)
w=fixture.w


class FinalDependencyTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.WorkflowTests()
        self.f.setUp()

    def tearDown(self):
        self.f.tearDown()

    def scoped_final(self,stage='design'):
        self.f.p['scope']['required_reviews']=[{'stage':stage,'kind':'independent_consensus'}]
        consensus=self.f.create_review(kind='independent_consensus',stage=stage,rid='Required')
        final=self.f.create_review(kind='final_check',stage=stage,rid='Terminal')
        return consensus,final

    def complete(self):
        for stage in ('analysis','design','draft'):
            for kind in ('process_before','process_after','independent_consensus'):
                self.f.create_review(kind=kind,stage=stage,rid=stage+'-'+kind)
        return self.f.create_review(kind='final_check',stage='delivery',rid='Terminal')

    def test_classification_change_stales_required_consensus_and_terminal(self):
        consensus,final=self.scoped_final()
        self.f.p['substantive_points'][3]['kind']='preference'
        self.assertIn('REVIEW_STALE',self.f.review_errors(consensus))
        self.assertIn('REVIEW_STALE',self.f.review_errors(final))

    def test_changed_key_question_stales_terminal(self):
        _,final=self.scoped_final()
        self.f.p['substantive_points'][2]['question']='Is the current source recognition and proof sequence actually consistent?'
        self.assertIn('REVIEW_STALE',self.f.review_errors(final))

    def test_added_acceptance_point_stales_terminal(self):
        _,final=self.scoped_final()
        self.f.p['substantive_points'].append({'id':'Another','stage':'design','function_id':'proof-continuity','question':'Is the adopted final recognition cue supported?','blocking':False})
        self.assertIn('REVIEW_STALE',self.f.review_errors(final))

    def test_later_stage_classification_does_not_stale_analysis_terminal(self):
        _,final=self.scoped_final(stage='analysis')
        self.f.p['substantive_points'][3]['kind']='preference'
        self.assertEqual(self.f.review_errors(final),set())

    def test_unrequired_earlier_review_change_does_not_stale_design_terminal(self):
        self.f.create_review(kind='independent_consensus',stage='analysis',rid='Unrequired')
        _,final=self.scoped_final()
        self.f.p['substantive_points'][1]['kind']='preference'
        self.assertEqual(self.f.review_errors(final),set())

    def test_adding_unrequired_review_does_not_stale_terminal(self):
        _,final=self.scoped_final()
        self.f.create_review(kind='independent_consensus',stage='analysis',rid='Unrequired')
        self.assertEqual(self.f.review_errors(final),set())

    def test_pre_binding_final_stales_but_unchanged_process_and_consensus_reuse(self):
        original=w.projection

        def earlier_projection(*args,**kwargs):
            result=original(*args,**kwargs)
            for entry in result.get('preceding_reviews',[]):
                entry.pop('current_fingerprint',None)
            return result

        try:
            w.projection=earlier_projection
            before=self.f.create_review(kind='process_before',stage='design',rid='Before')
            after=self.f.create_review(kind='process_after',stage='design',rid='After')
            consensus,final=self.scoped_final()
        finally:
            w.projection=original
        frozen={p:p.read_bytes() for p in (self.f.root/'reviews').glob('*.json')}
        for record in (before,after,consensus):
            self.assertEqual(self.f.review_errors(record),set())
        self.assertIn('REVIEW_STALE',self.f.review_errors(final))
        for path,data in frozen.items():
            self.assertEqual(path.read_bytes(),data)

    def test_status_cannot_show_terminal_current_after_required_point_change(self):
        final=self.complete()
        self.assertEqual(w.check(self.f.p,self.f.path,'delivery')['status'],'RECORDS_CURRENT')
        self.f.p['substantive_points'][3]['kind']='preference'
        self.f.save()
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            w.main(['status',str(self.f.path)])
        status=json.loads(output.getvalue())
        current=next(r for r in status['reviews'] if r['id']==final['id'])
        self.assertFalse(current['current'])
        self.assertIn('REVIEW_STALE',{e['code'] for e in current['errors']})

    def test_new_actual_consensus_and_terminal_restore_complete_delivery(self):
        final=self.complete()
        self.f.p['substantive_points'][3]['kind']='preference'
        self.assertEqual(w.check(self.f.p,self.f.path,'delivery')['status'],'FAIL')
        self.f.create_review(kind='independent_consensus',stage='design',rid='Rechecked-design')
        fresh=self.f.create_review(kind='final_check',stage='delivery',rid='Rechecked-terminal')
        self.assertEqual(self.f.review_errors(fresh),set())
        self.assertIn('REVIEW_STALE',self.f.review_errors(final))
        self.assertEqual(w.check(self.f.p,self.f.path,'delivery')['status'],'RECORDS_CURRENT')


if __name__=='__main__':
    unittest.main()
