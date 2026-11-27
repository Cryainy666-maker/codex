import copy
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('novel_direct', Path(__file__).resolve().parents[1] / 'scripts' / 'novel_direct.py')
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)

class NovelDirectTests(unittest.TestCase):
    def setUp(self):
        self.p={'settings':{'novel_direct_profile':'1','image_code_schema':'compact/1','review_policy':{'mode':'two_reviewers'}},'sources':[{'id':'S'}]}
        self.o={'id':'SC1','entity_id':'ROOM','location_alias':'客厅','alias_scope':'别墅A','source_id':'S','source_locator':'第1场','time_of_day':'day','time_basis':'explicit','time_evidence':'原文日景'}
        self.r={'id':'R1','kind':'scene','entity_id':'ROOM','state_id':'DAY','time_of_day':'day','source_ids':['S'],'scene_occurrence_ids':['SC1'],'producer':'system','disposition':'reuse','resource_ids':[],'prompt_resource_id':'PROMPT1','formal_prompt_code':'S1','short_name':'客厅','planned_version':'v01','planned_extension':'.png'}
        self.data={'asset_intake':{'scene_occurrences':[self.o]},'requirements':[self.r],'items':[]}
    def codes(self,action='plan',selected=None):
        errors=[]
        def issue(code,where,message,pending=False):
            if not (pending and action=='plan'): errors.append(code)
        mod.validate_novel_direct(self.p,self.data,action,selected,issue,lambda *a:None)
        return set(errors)
    def media(self,id='I1',sha='a'*64):
        return {'id':id,'kind':'scene','entity_id':'ROOM','file':{'path':'S1_客厅_v01.png','sha256':sha},'version':'v01','reviews':{'visual':{'status':'pass'}},'provenance':{'operation':'import'},'novel_direct_review':{'status':'pass','observed':True,'observation':'Saw doors and windows','author':'A','independent_reviewer':'B','file_sha256':sha,'evidence':{'path':'review.txt','sha256':'f'*64}}}
    def test_aliases_same_entity_and_scoped_different_room(self):
        other=dict(self.o,id='SC2',location_alias='会客厅');self.data['asset_intake']['scene_occurrences'].append(other);self.r['scene_occurrence_ids'].append('SC2')
        self.assertEqual(self.codes(),set())
        other.update(id='SC3',location_alias='客厅',alias_scope='别墅B',entity_id='OTHER');self.r['scene_occurrence_ids'].remove('SC2');self.data['requirements'].append(dict(self.r,id='R2',entity_id='OTHER',scene_occurrence_ids=['SC3'],prompt_resource_id='PROMPT2',formal_prompt_code='S2'))
        self.assertEqual(self.codes(),set())
        other['alias_scope']='别墅A';self.assertIn('NOVEL_SCENE_ALIAS_COLLISION',self.codes())
    def test_only_day_only_night_and_two_states(self):
        self.assertEqual(self.codes(),set())
        self.o.update(time_of_day='night',time_evidence='夜景');self.r['time_of_day']='night';self.assertEqual(self.codes(),set())
        self.o.update(time_of_day='day');self.r['time_of_day']='day';night=dict(self.o,id='SC2',time_of_day='night');self.data['asset_intake']['scene_occurrences'].append(night);self.data['requirements'].append(dict(self.r,id='R2',state_id='NIGHT',time_of_day='night',scene_occurrence_ids=['SC2'],prompt_resource_id='PROMPT2',formal_prompt_code='S2'))
        self.assertEqual(self.codes(),set())
    def test_unknown_is_plannable_but_cannot_generate(self):
        self.o.update(time_of_day='unknown',time_basis='unknown');self.r['time_of_day']='unknown'
        self.assertEqual(self.codes(),set());self.assertIn('NOVEL_SCENE_TIME_PENDING',self.codes('pre_generate',['R1']))
    def test_missing_occurrence_state_blocked(self):
        self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2',time_of_day='night'))
        self.assertIn('NOVEL_SCENE_COVERAGE',self.codes())
    def test_existing_image_reuse_does_not_need_parent(self):
        self.data['items'].append(self.media());self.r['resource_ids']=['I1'];self.assertEqual(self.codes('deliver'),set())
    def test_parent_must_be_input_and_identity_lock(self):
        self.r.update(disposition='variant',parent_resource_id='P',plan={'inputs':[],'identity_lock_resource_ids':[]});self.data['items'].append(self.media('P'))
        self.assertIn('NOVEL_SCENE_PARENT_REQUIRED',self.codes('pre_generate',['R1']))
        self.r['plan']={'inputs':[{'resource_id':'P'}],'identity_lock_resource_ids':['P']};self.assertNotIn('NOVEL_SCENE_PARENT_REQUIRED',self.codes('pre_generate',['R1']))
    def test_structure_drift_or_boolean_alone_is_blocked(self):
        parent=self.media('P');child=self.media('C','b'*64);self.data['items']=[parent,child];self.r.update(disposition='variant',parent_resource_id='P',resource_ids=['C'],plan={'inputs':[{'resource_id':'P'}],'identity_lock_resource_ids':['P']})
        child['structure_review']={'status':'pass','observed':True,'observation':'Doors and stairs align','parent_sha256':'a'*64,'file_sha256':'b'*64,'evidence':{'path':'x','sha256':'f'*64}}
        self.assertEqual(self.codes('deliver'),set());child['structure_review']['parent_sha256']='0'*64;self.assertIn('NOVEL_SCENE_STRUCTURE_REVIEW',self.codes('deliver'))
        child['structure_review']={'status':'pass','observed':True};self.assertIn('NOVEL_SCENE_STRUCTURE_REVIEW',self.codes('deliver'))
    def test_user_major_characters_cannot_generate(self):
        self.data['asset_intake']['scene_occurrences']=[];self.r.update(kind='character',role_tier='major_supporting',producer='user',formal_prompt_code='C1',short_name='Emma常服',adopted_character_name='Emma');self.assertIn('NOVEL_USER_GENERATION_FORBIDDEN',self.codes('pre_generate',['R1']))
        self.r['role_tier']='lead';self.r['producer']='system';self.assertIn('NOVEL_USER_CHARACTER_OWNER',self.codes())
    def test_null_time_basis_evidence_is_rejected(self):
        self.o['time_evidence']=None;self.assertIn('NOVEL_SCENE_TIME_EVIDENCE',self.codes())
    def test_different_times_cannot_share_same_state(self):
        self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2',time_of_day='night'))
        self.data['requirements'].append(dict(self.r,id='R2',time_of_day='night',scene_occurrence_ids=['SC2'],prompt_resource_id='PROMPT2',formal_prompt_code='S2'))
        self.assertIn('NOVEL_SCENE_STATE_TIME_COLLISION',self.codes())
    def test_prompt_id_is_required_unique_even_without_image(self):
        self.r['prompt_resource_id']='';self.assertIn('NOVEL_PROMPT_RESOURCE_REQUIRED',self.codes())
        self.r['prompt_resource_id']='PROMPT1';self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2'))
        self.data['requirements'].append(dict(self.r,id='R2',scene_occurrence_ids=['SC2'],formal_prompt_code='S2'))
        self.assertIn('NOVEL_PROMPT_RESOURCE_DUPLICATE',self.codes())
    def test_local_names_require_selected_and_check_declared_collisions_globally(self):
        other={'id':'R2','kind':'character','disposition':'pending'};self.data['requirements'].append(other)
        self.assertNotIn('NOVEL_FILENAME_INVALID',self.codes('plan',['R1']))
        self.assertNotIn('NOVEL_PROMPT_RESOURCE_REQUIRED',self.codes('plan',['R1']))
        self.assertIn('NOVEL_PROMPT_RESOURCE_REQUIRED',self.codes())
        short=self.r.pop('short_name');self.assertIn('NOVEL_FILENAME_INVALID',self.codes('plan',['R1']));self.r['short_name']=short
        for key,code in [('prompt_resource_id','NOVEL_PROMPT_RESOURCE_DUPLICATE'),('formal_prompt_code','NOVEL_FORMAL_CODE_DUPLICATE')]:
            other[key]=self.r[key];self.assertIn(code,self.codes('plan',['R1']));other.pop(key)
        other.update(kind='scene',formal_prompt_code='S1',short_name=short,planned_version='v01',planned_extension='.png')
        self.assertIn('NOVEL_FILENAME_COLLISION',self.codes('plan',['R1']))
    def test_safe_planned_filename_and_bad_components(self):
        self.assertEqual(mod.planned_filename(self.r),'S1_客厅_v01.png')
        for field,bad in [('short_name','../evil'),('short_name','NUL'),('short_name','带_下划线'),('formal_prompt_code','CON'),('formal_prompt_code','X:Y'),('planned_version','v00'),('planned_version','v1'),('planned_extension','.PNG'),('planned_extension','../png')]:
            with self.subTest(field=field,bad=bad):
                saved=self.r[field];self.r[field]=bad;self.assertIn('NOVEL_FILENAME_INVALID',self.codes());self.r[field]=saved
    def test_actual_filename_and_version_must_match_plan(self):
        image=self.media();self.data['items']=[image];self.r['resource_ids']=['I1'];self.assertEqual(self.codes('deliver'),set())
        image['file']['path']='wrong.jpg';self.assertIn('NOVEL_FILENAME_MISMATCH',self.codes('deliver'))
        image['file']['path']='S1_客厅_v01.png';image['version']='v02';self.assertIn('NOVEL_FILENAME_MISMATCH',self.codes('deliver'))
    def test_optional_planned_code_cannot_disagree(self):
        self.r['planned_code']='S9999';self.assertIn('NOVEL_PROMPT_CODE_MISMATCH',self.codes())
        self.r['planned_code']='S1';self.assertNotIn('NOVEL_PROMPT_CODE_MISMATCH',self.codes())
    def test_compact_kind_and_adopted_character_name(self):
        self.assertEqual(mod.planned_filename(self.r),'S1_客厅_v01.png')
        self.r['formal_prompt_code']='Scene2001';self.assertIn('NOVEL_FILENAME_INVALID',self.codes())
        self.r.update(kind='character',formal_prompt_code='C1',short_name='小明常服',adopted_character_name='小明')
        self.assertEqual(mod.planned_filename(self.r),'C1_小明常服_v01.png')
        self.r.update(short_name='Emma常服',adopted_character_name='Emma');self.assertEqual(mod.planned_filename(self.r),'C1_Emma常服_v01.png')
        self.r['short_name']='EmmaCasual';self.assertIn('NOVEL_FILENAME_INVALID',self.codes())
        self.r['short_name']='Alice常服';self.assertIn('NOVEL_FILENAME_INVALID',self.codes())
    def test_formal_code_cannot_be_reused_with_a_different_short_name(self):
        self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2'))
        self.data['requirements'].append(dict(self.r,id='R2',scene_occurrence_ids=['SC2'],prompt_resource_id='PROMPT2',short_name='大厅'))
        self.assertIn('NOVEL_FORMAL_CODE_DUPLICATE',self.codes())
    def test_chinese_punctuation_and_exact_adopted_name(self):
        self.r.update(kind='character',formal_prompt_code='C1',short_name='María José常服（冬）',adopted_character_name='María José')
        self.assertEqual(mod.planned_filename(self.r),'C1_María José常服（冬）_v01.png')
        self.r.update(kind='scene',formal_prompt_code='S1',short_name='客厅（白天）');self.assertEqual(mod.planned_filename(self.r),'S1_客厅（白天）_v01.png')
    def test_chinese_content_required_except_adopted_name(self):
        self.r['short_name']='123';self.assertIn('NOVEL_FILENAME_INVALID',self.codes())
        self.r.update(kind='character',formal_prompt_code='C1',short_name='Emma123',adopted_character_name='Emma')
        self.assertIn('NOVEL_FILENAME_INVALID',self.codes())
        self.r['short_name']='Emma';self.assertEqual(mod.planned_filename(self.r),'C1_Emma_v01.png')
    def test_decoded_format_must_match_extension(self):
        report=[{'requirement_id':'R1','resource_id':'I1','format':'PNG'}]
        self.assertEqual(mod.validate_decoded_formats(self.data,report),[])
        report[0]['format']='JPEG';self.assertEqual(mod.validate_decoded_formats(self.data,report)[0]['code'],'NOVEL_IMAGE_FORMAT_MISMATCH')
    def test_case_insensitive_filename_collision_is_blocked(self):
        self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2'))
        self.data['requirements'].append(dict(self.r,id='R2',scene_occurrence_ids=['SC2'],prompt_resource_id='PROMPT2',formal_prompt_code='S1'))
        self.assertIn('NOVEL_FILENAME_COLLISION',self.codes())
    def test_profile_off_keeps_only_novel_constraints_disabled(self):
        self.p['settings'].clear();self.r.update(kind='character',role_tier='lead',producer='system')
        self.data['asset_intake']={};self.assertEqual(self.codes('pre_generate'),set())
    def test_profile_off_still_checks_scene_inventory(self):
        self.p['settings'].clear();self.data['asset_intake']={}
        self.assertIn('NOVEL_SCENES_REQUIRED',self.codes('pre_generate'))
    def test_visual_skip_and_nonindependent_review_blocked(self):
        image=self.media();self.data['items']=[image];self.r['resource_ids']=['I1'];image['reviews']['visual']['status']='skipped';self.assertIn('NOVEL_VISUAL_REVIEW_REQUIRED',self.codes('deliver'))
        image['reviews']['visual']['status']='pass';image['novel_direct_review']['independent_reviewer']='A';self.assertIn('NOVEL_VISUAL_REVIEW_REQUIRED',self.codes('deliver'))


class PublicCheckerIntegrationTests(unittest.TestCase):
    def test_profile_gate_reaches_public_checker(self):
        import tempfile
        from tests.test_asset_intake import Fixture, a
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-novel-check-') as tmp:
            f=Fixture(Path(tmp));f.p['settings']['novel_direct_profile']='1';f.p['settings']['image_code_schema']='compact/1'
            f.r['asset_intake']['scene_occurrences']=[]
            f.seal();report=a.check(f.pp,'plan')
            self.assertIn('NOVEL_SCENE_MAPPING',{x['code'] for x in report['errors']})


class DefaultSceneTimeTests(unittest.TestCase):
    """Default routing uses synthetic declarations, never actual story/media claims."""
    def setUp(self):
        self.p={'settings':{},'sources':[{'id':'S'}]}
        self.o={'id':'SC1','entity_id':'ROOM','location_alias':'客厅','alias_scope':'SYNTHETIC house','source_id':'S','source_locator':'SYNTHETIC design','time_of_day':'day','time_basis':'explicit','time_evidence':'SYNTHETIC daytime design request'}
        self.r={'id':'R1','kind':'scene','entity_id':'ROOM','state_id':'DAY','time_of_day':'day','source_ids':['S'],'scene_occurrence_ids':['SC1']}
        self.data={'asset_intake':{'scene_occurrences':[self.o]},'requirements':[self.r],'items':[]}
    def result(self, action='plan', selected=None):
        errors,warnings=[],[]
        def issue(code,where,message,pending=False):
            (warnings if pending and action=='plan' else errors).append(code)
        mod.validate_novel_direct(self.p,self.data,action,selected,issue,lambda *args:None)
        return set(errors),set(warnings)
    def test_space_not_applicable_needs_valid_basis_and_evidence(self):
        self.o.update(time_of_day='not_applicable',time_basis='inferred',time_evidence='SYNTHETIC deep-space scene')
        self.r['time_of_day']='not_applicable'
        self.assertEqual(self.result('deliver'),(set(),set()))
        self.o['time_evidence']='';self.assertIn('NOVEL_SCENE_TIME_EVIDENCE',self.result()[0])
        self.o.update(time_evidence='space',time_basis='not_applicable');self.assertIn('NOVEL_SCENE_TIME',self.result()[0])
        self.o['time_basis']='unknown';self.assertIn('NOVEL_SCENE_TIME',self.result()[0])
    def test_not_applicable_conflicts_with_known_time_same_state(self):
        self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2',time_of_day='not_applicable',time_basis='inferred'))
        self.data['requirements'].append(dict(self.r,id='R2',time_of_day='not_applicable',scene_occurrence_ids=['SC2']))
        self.assertIn('NOVEL_SCENE_STATE_TIME_COLLISION',self.result('deliver')[0])
    def test_unknown_describe_only_deliver_without_image_and_with_evidence(self):
        self.o.update(time_of_day='unknown',time_basis='unknown',time_evidence='SYNTHETIC source leaves time unspecified')
        self.r.update(time_of_day='unknown',disposition='describe',resource_ids=[],reason='SYNTHETIC source specifies no separate image')
        self.assertEqual(self.result('deliver'),(set(),set()))
        self.assertIn('NOVEL_SCENE_TIME_PENDING',self.result('pre_generate',['R1'])[0])
        self.r['resource_ids']=['I1'];self.assertIn('NOVEL_SCENE_TIME_PENDING',self.result('deliver')[0])
        self.r['resource_ids']=[];self.r['reason']='';self.assertIn('NOVEL_SCENE_TIME_PENDING',self.result('deliver')[0])
        self.r['reason']='No image';self.o['time_evidence']='';self.assertIn('NOVEL_SCENE_TIME_PENDING',self.result('deliver')[0])
        self.o['time_evidence']='unknown in source';self.r['disposition']='reuse';self.assertIn('NOVEL_SCENE_TIME_PENDING',self.result('deliver')[0])
    def test_default_checks_known_time_and_both_required_states(self):
        self.assertEqual(self.result('pre_generate',['R1']),(set(),set()))
        self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2',time_of_day='night'))
        self.data['requirements'].append(dict(self.r,id='R2',state_id='NIGHT',time_of_day='night',scene_occurrence_ids=['SC2']))
        self.assertEqual(self.result('deliver'),(set(),set()))
    def test_legacy_scene_missing_inventory_is_pending_then_blocked(self):
        self.data['asset_intake']={};self.r.pop('scene_occurrence_ids')
        errors,warnings=self.result()
        self.assertEqual(errors,set());self.assertIn('NOVEL_SCENES_REQUIRED',warnings)
        self.assertIn('NOVEL_SCENES_REQUIRED',self.result('pre_generate',['R1'])[0])
        self.assertIn('NOVEL_SCENES_REQUIRED',self.result('deliver')[0])
    def test_unknown_is_plannable_but_scene_generation_and_handoff_block(self):
        self.o.update(time_of_day='unknown',time_basis='unknown');self.r['time_of_day']='unknown'
        self.assertEqual(self.result(),(set(),set()))
        self.assertIn('NOVEL_SCENE_TIME_PENDING',self.result('pre_generate',['R1'])[0])
        self.assertIn('NOVEL_SCENE_TIME_PENDING',self.result('deliver')[0])
    def test_basis_mapping_and_shared_state_conflicts_are_checked_by_default(self):
        self.o['time_evidence']='';self.assertIn('NOVEL_SCENE_TIME_EVIDENCE',self.result()[0])
        self.o['time_evidence']='SYNTHETIC source';self.r['time_of_day']='night'
        self.assertIn('NOVEL_SCENE_STATE_MISMATCH',self.result()[0])
        self.r['time_of_day']='day'
        self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2',time_of_day='night'))
        self.data['requirements'].append(dict(self.r,id='R2',time_of_day='night',scene_occurrence_ids=['SC2']))
        self.assertIn('NOVEL_SCENE_STATE_TIME_COLLISION',self.result()[0])
    def test_default_aliases_and_missing_coverage(self):
        self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2',entity_id='OTHER'))
        self.assertIn('NOVEL_SCENE_ALIAS_COLLISION',self.result()[0])
        self.assertIn('NOVEL_SCENE_COVERAGE',self.result()[0])
    def test_non_scene_tasks_do_not_gain_inventory_or_novel_constraints(self):
        self.data['asset_intake']={};self.r.update(kind='character',role_tier='lead',producer='system')
        self.assertEqual(self.result('pre_generate'),(set(),set()))
        self.assertEqual(self.result('deliver'),(set(),set()))
    def test_local_prop_is_not_blocked_by_unrelated_unknown_scene(self):
        self.o.update(time_of_day='unknown',time_basis='unknown');self.r['time_of_day']='unknown'
        self.data['requirements'].append({'id':'P1','kind':'prop'})
        self.assertEqual(self.result('pre_generate',['P1']),(set(),set()))
        self.assertIn('NOVEL_SCENE_TIME_PENDING',self.result('deliver')[0])
    def test_local_scene_ignores_independent_scene_gaps_but_full_scope_checks_them(self):
        self.data['requirements'].append({'id':'R2','kind':'scene','entity_id':'OTHER','state_id':'UNKNOWN','time_of_day':'unknown'})
        self.assertEqual(self.result('pre_generate',['R1']),(set(),set()))
        self.assertIn('NOVEL_SCENE_MAPPING',self.result('deliver')[0])
    def test_local_scene_still_checks_conflicting_same_state_peer(self):
        self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2',time_of_day='night'))
        self.data['requirements'].append(dict(self.r,id='R2',time_of_day='night',scene_occurrence_ids=['SC2']))
        self.assertIn('NOVEL_SCENE_STATE_TIME_COLLISION',self.result('pre_generate',['R1'])[0])
    def test_local_scene_occurrence_coverage_checks_all_requirement_states_and_entities(self):
        for entity,state in [('ROOM','DAY'),('ROOM','NIGHT'),('OTHER','DAY')]:
            with self.subTest(entity=entity,state=state):
                self.data['requirements'].append(dict(self.r,id='R2',entity_id=entity,state_id=state))
                self.assertIn('NOVEL_SCENE_COVERAGE',self.result('pre_generate',['R1'])[0])
                self.assertIn('NOVEL_SCENE_COVERAGE',self.result('deliver')[0])
                self.data['requirements'].pop()
    def test_local_scene_ignores_unrelated_unknown_occurrence(self):
        self.data['asset_intake']['scene_occurrences'].append(dict(self.o,id='SC2',entity_id='OTHER',location_alias='别处',time_of_day='unknown',time_basis='unknown'))
        self.data['requirements'].append(dict(self.r,id='R2',entity_id='OTHER',state_id='UNKNOWN',time_of_day='unknown',scene_occurrence_ids=['SC2']))
        self.assertEqual(self.result('pre_generate',['R1']),(set(),set()))
        self.assertIn('NOVEL_SCENE_TIME_PENDING',self.result('deliver')[0])
    def test_local_scene_catches_related_alias_collision_without_other_time_gates(self):
        other=dict(self.o,id='SC2',entity_id='OTHER',time_of_day='unknown',time_basis='unknown')
        self.data['asset_intake']['scene_occurrences'].append(other)
        self.data['requirements'].append({'id':'R2','kind':'scene','entity_id':'OTHER','state_id':'UNKNOWN','time_of_day':'unknown'})
        errors,warnings=self.result('pre_generate',['R1'])
        self.assertEqual(errors,{'NOVEL_SCENE_ALIAS_COLLISION'});self.assertEqual(warnings,set())
        other['entity_id']='ROOM'
        self.assertEqual(self.result('pre_generate',['R1']),(set(),set()))
    def test_malformed_local_mapping_reports_error_instead_of_crashing(self):
        self.r['scene_occurrence_ids']=5
        self.assertIn('NOVEL_SCENE_MAPPING',self.result('pre_generate',['R1'])[0])
    def test_public_plan_and_asset_flow_apply_default_time_checks(self):
        import tempfile
        from tests.test_asset_intake import Fixture,a,asset_flow
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-default-time-') as tmp:
            f=Fixture(Path(tmp));f.r['requirements'][0]['time_of_day']='night';f.seal()
            self.assertIn('NOVEL_SCENE_STATE_MISMATCH',{x['code'] for x in a.check(f.pp,'plan')['errors']})
            self.assertIn('NOVEL_SCENE_STATE_MISMATCH',{x['code'] for x in asset_flow.check_assets(f.pp,'plan')['errors']})


if __name__=='__main__': unittest.main()
