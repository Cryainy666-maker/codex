"""Synthetic only; no actual footage or real review."""
import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from synthetic_preflight_fixture import video_preflight, ref, write, adoption

spec=importlib.util.spec_from_file_location('unified_remake',Path(__file__).resolve().parents[1]/'scripts/unified_remake.py')
u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)

class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-preflight-');self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.f=video_preflight(self.root)
    def read(self,path):return json.loads(path.read_text(encoding='utf-8'))
    def check(self,action='prompt'):return u.validate_preflight(self.f['project'],self.f['adoption'],action)
    def rebuild(self):
        f=self.f;f['adoption'],f['record']=adoption(self.root,f['pid'],f['analysis'],f['script'],f['manuscript'],[f['video'],f['manuscript']],f['auth'],f['scope'],f['intake'])
    def test_no_batch_or_side_effects(self):
        before={str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        result=self.check();self.assertEqual(result['script_sha256'],ref(self.f['manuscript'])['sha256'])
        self.assertFalse(result['full_sentence_coverage_verified']);self.assertFalse(result['prompt_map_checked'])
        after={str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before,after)
    def test_asset_or_voice_uses_its_actual_goal(self):
        with tempfile.TemporaryDirectory() as t:
            f=video_preflight(Path(t),action='asset_plan');self.assertEqual(u.validate_preflight(f['project'],f['adoption'],'asset_plan')['status'],'PASS')
        with tempfile.TemporaryDirectory() as t:
            f=video_preflight(Path(t),action='voice');self.assertEqual(u.validate_preflight(f['project'],f['adoption'],'voice')['status'],'PASS')
        with self.assertRaises(ValueError):self.check('asset_plan')
    def test_missing_script_parent_or_changed_video(self):
        script=self.read(self.f['script']);script['parent_maps']=[];write(self.f['script'],script);self.rebuild()
        with self.assertRaisesRegex(ValueError,'ANALYSIS_PARENT_REQUIRED'):self.check()
        self.f=video_preflight(self.root/'other');self.f['video'].write_text('changed',encoding='utf-8')
        with self.assertRaises(ValueError):self.check()
    def test_missing_primary_and_stale_manuscript(self):
        script=self.read(self.f['script']);script['adopted_script']=ref(self.f['video']);write(self.f['script'],script);self.rebuild()
        with self.assertRaisesRegex(ValueError,'SCRIPT_MANUSCRIPT_MISMATCH'):self.check()
        self.f=video_preflight(self.root/'other');self.f['manuscript'].write_text('changed',encoding='utf-8')
        with self.assertRaises(ValueError):self.check()
    def replace_manuscript(self,value):
        write(self.f['manuscript'],value);intake=self.read(self.f['intake']);intake['sources'][1]={**ref(self.f['manuscript']),'role':'derived'};write(self.f['intake'],intake)
        project=self.read(self.f['project']);project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        script=self.read(self.f['script']);script['adopted_script']=ref(self.f['manuscript']);write(self.f['script'],script);self.rebuild()
    def test_empty_script_or_missing_script_unit_cannot_pass_by_rehash(self):
        self.replace_manuscript({'episodes':[]})
        with self.assertRaisesRegex(ValueError,'MANUSCRIPT_EMPTY'):self.check()
        self.f=video_preflight(self.root/'extra-unit');value=self.read(self.f['manuscript']);value['episodes'][0]['scenes'][0]['beats'].append({'type':'action','speaker':'','text':'SYNTHETIC omitted action.'})
        self.replace_manuscript(value)
        with self.assertRaisesRegex(ValueError,'MANUSCRIPT_UNIT_COVERAGE_MISMATCH'):self.check()
    def test_foreign_script_unit_cannot_pass_by_rehash(self):
        script=self.read(self.f['script']);script['entries'][0]['unit_ids']=['EP01_S01_B999'];write(self.f['script'],script);self.rebuild()
        with self.assertRaisesRegex(ValueError,'MANUSCRIPT_UNIT_COVERAGE_MISMATCH'):self.check()

    def test_source_episode_does_not_imply_production_scope(self):
        scope=dict(self.f['scope']);scope.pop('production_episodes');scope['episodes']=['2']
        intake=self.read(self.f['intake']);intake['scope']=scope;intake['paywall']['scan']['scope']=scope;write(self.f['intake'],intake)
        project=self.read(self.f['project']);project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        with self.assertRaisesRegex(ValueError,'INTAKE_PRODUCTION_EPISODES_REQUIRED'):self.check()
        scope['production_episodes']=['1'];self.f['scope']=scope;intake['scope']=scope;intake['paywall']['scan']['scope']=scope;write(self.f['intake'],intake)
        project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project);self.rebuild()
        self.assertEqual(self.check()['status'],'PASS')

    def test_two_shots_cannot_be_truncated(self):
        script=self.read(self.f['script']);script['entries'][0]['source_shots'][0]['end']=1;write(self.f['script'],script);self.rebuild()
        with self.assertRaisesRegex(ValueError,'SOURCE_SHOT_MISMATCH'):self.check()
    def test_independent_review_identity_and_order(self):
        record=self.read(self.f['adoption']);r=Path(record['stages']['analysis']['reviews']['buddy']['path']);review=self.read(r);review['reviewer']='synthetic-main';write(r,review)
        record['stages']['analysis']['reviews']['buddy']=ref(r);write(self.f['adoption'],record)
        with self.assertRaisesRegex(ValueError,'INDEPENDENT_REVIEWERS_REQUIRED'):self.check()
        self.rebuild();record=self.read(self.f['adoption']);r=Path(record['stages']['script']['reviews']['discussion']['path']);review=self.read(r);review['created_at']='2025-12-31T23:59:00+00:00';write(r,review)
        record['stages']['script']['reviews']['discussion']=ref(r);write(self.f['adoption'],record)
        with self.assertRaisesRegex(ValueError,'REVIEW_ORDER_INVALID'):self.check()
    def test_partial_prompt_map_unit_must_come_from_script(self):
        prompt=self.root/'partial-map.json';f=self.f
        mapping={'protocol':'remake-source-map/1','project_id':f['pid'],
                 'parent_maps':[{**ref(f['analysis']),'role':'source_map'},{**ref(f['script']),'role':'source_map'}],
                 'entries':[{'id':'partial','source_event_ids':['script-event-1'],'unit_ids':['EP01_S01_B001']}]}
        write(prompt,mapping);project=self.read(f['project']);project['remake']={'protocol':'remake-routing/1','source_map':ref(prompt)};write(f['project'],project)
        self.assertTrue(self.check()['prompt_map_checked'])
        mapping['entries'][0]['unit_ids']=['foreign'];write(prompt,mapping);project['remake']['source_map']=ref(prompt);write(f['project'],project)
        with self.assertRaisesRegex(ValueError,'PARTIAL_PROMPT_UNIT_INVALID'):self.check()

    def test_readonly_reuses_unchanged_adoption_after_authorization_change(self):
        intake=self.read(self.f['intake']);intake['goals']=['video'];intake['authorization']['actions']=['video']
        extra=write(self.root/'SYNTHETIC-extra-derived.txt','SYNTHETIC derived');intake['sources'].append({**ref(extra),'role':'derived'})
        write(self.f['intake'],intake);project=self.read(self.f['project']);project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        self.assertEqual(self.check('analyze')['status'],'PASS')
        with self.assertRaises(ValueError):self.check('prompt')

    def test_paywall_sensitive_script_requires_current_paywall(self):
        record=self.read(self.f['adoption']);stage=record['stages']['script'];stage['paywall_sensitive']=True
        for phase in ('author','main','buddy'):
            path=Path(stage['reviews'][phase]['path']);review=self.read(path);review['paywall_sensitive']=True;write(path,review);stage['reviews'][phase]=ref(path)
        path=Path(stage['reviews']['discussion']['path']);discussion=self.read(path);discussion['paywall_sensitive']=True
        for phase in ('author','main','buddy'):discussion[phase+'_initial']=stage['reviews'][phase]
        write(path,discussion);stage['reviews']['discussion']=ref(path);write(self.f['adoption'],record)
        self.assertEqual(self.check('analyze')['status'],'PASS')
        intake=self.read(self.f['intake']);intake['paywall']={'status':'pending'};write(self.f['intake'],intake)
        project=self.read(self.f['project']);project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        with self.assertRaisesRegex(ValueError,'HISTORICAL_INTAKE_CONTENT_CHANGED'):self.check('analyze')

    def test_voice_still_requires_current_accent(self):
        f=video_preflight(self.root/'voice-domain',action='voice');intake=self.read(f['intake']);del intake['localization']['accent'];write(f['intake'],intake)
        project=self.read(f['project']);project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        with self.assertRaisesRegex(ValueError,'INTAKE_ACCENT_REQUIRED'):u.validate_preflight(f['project'],f['adoption'],'voice')

    def test_analysis_history_can_precede_new_derived_script(self):
        record=self.read(self.f['adoption']);stage=record['stages']['analysis'];snapshot=Path(stage['intake_snapshot']['path'])
        historic=self.read(snapshot);historic['sources']=[row for row in historic['sources'] if row['role']!='derived'];historic['goals']=['script'];historic['authorization']['actions']=['script'];write(snapshot,historic)
        stage['intake_snapshot']=ref(snapshot);digest=stage['intake_snapshot']['sha256']
        for phase in ('author','main','buddy'):
            path=Path(stage['reviews'][phase]['path']);review=self.read(path);review['intake_sha256']=digest;review['sources']=[ref(self.f['video'])];write(path,review);stage['reviews'][phase]=ref(path)
        path=Path(stage['reviews']['discussion']['path']);discussion=self.read(path);discussion['intake_sha256']=digest
        for phase in ('author','main','buddy'):discussion[phase+'_initial']=stage['reviews'][phase]
        write(path,discussion);stage['reviews']['discussion']=ref(path);write(self.f['adoption'],record)
        before=self.f['adoption'].read_bytes();self.assertEqual(self.check()['status'],'PASS');self.assertEqual(before,self.f['adoption'].read_bytes())

    def test_empty_partial_map_does_not_invent_units(self):
        f=self.f;prompt=self.root/'partial-empty.json'
        mapping={'protocol':'remake-source-map/1','project_id':f['pid'],
                 'parent_maps':[{**ref(f['analysis']),'role':'source_map'},{**ref(f['script']),'role':'source_map'}],'entries':[]}
        write(prompt,mapping);project=self.read(f['project']);project['remake']={'protocol':'remake-routing/1','source_map':ref(prompt)};write(f['project'],project)
        self.assertTrue(self.check()['prompt_map_checked'])

    def test_old_review_subject_rejected_after_rehash(self):
        record=self.read(self.f['adoption']);r=Path(record['stages']['analysis']['reviews']['main']['path']);review=self.read(r)
        review['subject_sha256']='0'*64;write(r,review);record['stages']['analysis']['reviews']['main']=ref(r);write(self.f['adoption'],record)
        with self.assertRaisesRegex(ValueError,'PROFESSIONAL_REVIEW_REQUIRED'):self.check()

if __name__=='__main__':unittest.main()
