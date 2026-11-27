"""SYNTHETIC generation-entry/recovery controls; no review or media approval."""
import copy
import contextlib
import io
import json
import re
import unittest
from pathlib import Path
from test_first_draft import inputs, d, pw
import test_first_draft_cli as cli_fixture
import workflow_contract as wc


def confirm(project, batch, people=('a', 'b'), two=False):
    # SYNTHETIC planned segments only, never signed source/production evidence.
    batch['coarse_segments'] = [dict(id=sid, episode='01', people=list(people), basis='SYNTHETIC planned actor scope')
                               for sid in (['EP01_A', 'EP01_B'] if two else ['EP01_A'])]
    batch['appearances'] = wc.appearance_template(project, batch)
    batch['appearances'].update(status='reviewed', coverage='full_adopted_script', reviewer='SYNTHETIC fixture',
                                basis='SYNTHETIC all source actors and intended segments')
    for row in batch['appearances']['entities']: row['basis'] = 'SYNTHETIC source actor scope'


class InventoryReadiness(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        confirm(self.p,self.b)

    def errors(self): return wc.appearance_readiness(self.p,self.r,self.b,self.n)

    def test_existing_image_and_no_fine_shots_are_ready(self):
        self.assertEqual(self.errors(),[]);self.assertEqual(self.b['segments'],[])

    def test_global_and_person_basis_reject_bare_verdicts_keep_specific_short_reasons(self):
        original=copy.deepcopy(self.b)
        for value in ('PASS','O K!','已核对','无问题','全都通过'):
            for target in ('global','row'):
                with self.subTest(value=value,target=target):
                    self.b=copy.deepcopy(original)
                    row=self.b['appearances'] if target=='global' else self.b['appearances']['entities'][0]
                    row['basis']=value
                    self.assertTrue(self.errors())
        self.b=copy.deepcopy(original)
        self.b['appearances'].update(reviewer='PASS',basis='SYNTHETIC: Ana and Beto occur only in EP01_A.')
        self.b['appearances']['entities'][0]['basis']='SYNTHETIC: 通过门槛后人物在EP01_A门内发声。'
        self.assertEqual(self.errors(),[])

    def test_missing_pending_stale_unresolved_and_blank_basis_refuse(self):
        for mutate in (lambda b:b.pop('appearances'),lambda b:b['appearances'].update(status='pending'),
                       lambda b:b['appearances'].update(coverage='unresolved'),
                       lambda b:b['appearances'].update(subject_sha256='0'*64),
                       lambda b:b['appearances'].update(basis=''),
                       lambda b:b['appearances']['entities'][0].update(basis='')):
            with self.subTest(mutate=mutate):
                original=copy.deepcopy(self.b);mutate(self.b)
                self.assertTrue(self.errors());self.b=original

    def test_missing_duplicate_wrong_segments_and_unknown_fields_refuse(self):
        for mutate in (lambda rows:rows.pop(),lambda rows:rows.append(copy.deepcopy(rows[0])),
                       lambda rows:rows[0].update(segments=['EP01_A','EP01_A']),
                       lambda rows:rows[0].update(segments='EP01_A'),
                       lambda rows:rows[0].update(segments=['EP01_B']),
                       lambda rows:rows[0].update(entity_id='unknown')):
            with self.subTest(mutate=mutate):
                original=copy.deepcopy(self.b);mutate(self.b['appearances']['entities'])
                self.assertTrue(self.errors());self.b=original

    def test_single_new_pending_rejects_but_two_planned_segments_remain_valid(self):
        actor=self.r['items'].pop(1);self.r['pending_images']=[dict(actor,file=None)]
        self.assertIn('SINGLE_SEGMENT_MUST_NOT_REQUEST_IMAGE',str(self.errors()))
        confirm(self.p,self.b,two=True)
        self.assertEqual(self.errors(),[])

    def test_other_source_episode_inventory_preserved_without_fine_shots(self):
        self.b['story_units'].append(dict(id='far',episode='02',type='action',speaker='',text='A later actor returns.'))
        self.b['coarse_segments'].append(dict(id='EP02_A',episode='02',people=['a']))
        self.b['appearances']=wc.appearance_template(self.p,self.b)
        self.b['appearances'].update(status='reviewed',coverage='full_adopted_script',reviewer='SYNTHETIC',basis='SYNTHETIC full source')
        for row in self.b['appearances']['entities']:row['basis']='SYNTHETIC full actor'
        actor=self.r['items'].pop(1);self.r['pending_images']=[dict(actor,file=None)]
        self.assertEqual(self.errors(),[])

    def test_missing_source_episode_coarse_refuses(self):
        self.b['story_units'].append(dict(id='far',episode='02',type='action',speaker='',text='Later.'))
        self.b['appearances']['subject_sha256']=wc.appearance_subject(self.p,self.b)
        self.assertTrue(self.errors())

    def test_empty_source_episode_row_is_valid_but_outside_or_conflicting_episode_refuses(self):
        self.b['story_units'].append(dict(id='far',episode='02',type='action',speaker='',text='Empty landscape.'))
        self.b['coarse_segments'].append(dict(id='EP02_A',episode='02',people=[]))
        self.b['appearances']['subject_sha256']=wc.appearance_subject(self.p,self.b)
        self.assertEqual(self.errors(),[])
        for episode in ('03','01'):
            self.b['coarse_segments'][-1]['episode']=episode
            self.assertTrue(self.errors())

    def test_renamed_project_and_person_use_same_pending_rule(self):
        for project, person in (('harbor','marta'),('desert','yusuf')):
            p=dict(self.p,project_id=project)
            b={'story_units':[{'episode':'01'}],'segments':[]}
            confirm(p,b,people=[person])
            r={'pending_images':[{'id':'new','entity_id':person,'kind':'character','file':None}]}
            self.assertIn('SINGLE_SEGMENT_MUST_NOT_REQUEST_IMAGE',str(wc.appearance_readiness(p,r,b,{person:{'name':person}})))
            confirm(p,b,people=[person],two=True)
            self.assertEqual(wc.appearance_readiness(p,r,b,{person:{'name':person}}),[])

    def test_hash_binds_classification_but_not_review_text_or_order(self):
        original=d.input_subject(self.p,self.r,self.b,self.n)
        self.b['appearances'].update(reviewer='another SYNTHETIC reader',basis='SYNTHETIC corrected explanation')
        self.b['appearances']['entities'].reverse()
        self.assertEqual(d.input_subject(self.p,self.r,self.b,self.n),original)
        self.b['appearances']['coverage']='unresolved'
        self.assertNotEqual(d.input_subject(self.p,self.r,self.b,self.n),original)
        self.b['appearances']['coverage']='full_adopted_script'
        self.b['appearances']['entities'][0]['segments'].append('EP01_B')
        self.assertNotEqual(d.input_subject(self.p,self.r,self.b,self.n),original)

    def test_segment_order_is_canonical_but_duplicate_or_wrong_fields_are_not_swallowed(self):
        confirm(self.p,self.b,two=True);original=d.input_subject(self.p,self.r,self.b,self.n)
        for row in self.b['appearances']['entities']:row['segments'].reverse()
        self.assertEqual(d.input_subject(self.p,self.r,self.b,self.n),original)
        self.b['appearances']['entities'][0]['segments'].append('EP01_A')
        self.assertNotEqual(d.input_subject(self.p,self.r,self.b,self.n),original)
        self.assertTrue(self.errors())
        confirm(self.p,self.b)
        row=self.b['appearances']['entities'][0];row['segment_ids']=row.pop('segments')
        self.assertTrue(self.errors())

    def test_legacy_no_inventory_digest_matches_immutable_f56_fixture(self):
        p,r,b,n,plan=inputs()
        self.assertNotIn('appearances',b)
        p.pop('workflow_intake'); p.pop('_path'); p['sources']['script'] = {'path': 'source.json', 'sha256': 'synthetic'}
        self.assertEqual(d.input_subject(p,r,b,n),'3dae4cf7b7242e5f3345884576f7b3589c48456ab838dda7c67e9d9bddb9347d')

    def test_old_plan_rejects_changed_classification_and_low_level_without_inventory_stays_valid(self):
        self.plan['input_sha256']=d.input_subject(self.p,self.r,self.b,self.n)
        self.b['appearances']['coverage']='unresolved'
        with self.assertRaisesRegex(ValueError,'INPUT_CHANGED'):d.compose(self.p,self.r,self.b,self.n,self.plan)
        p,r,b,n,plan=inputs()
        self.assertTrue(d.compose(p,r,b,n,plan)['segments'])

    def test_writer_context_executes_same_readiness(self):
        template=(Path(__file__).parents[1]/'assets/write-plan.md').read_text('utf-8')
        block=next(x for x in re.findall(r'```python\n(.*?)\n```',template,re.S) if '# writer-context:' in x)
        self.assertIn('appearance_readiness',block)
        cli_fixture.synthetic_codes(self.p,self.r,Path('.'))
        scope=dict(project=self.p,project_path=Path('current-project.json'),resources=self.r,batch=self.b,names=self.n)
        exec(compile(block,'actual writer-context','exec'),scope)
        self.b['appearances']['status']='pending'
        with self.assertRaisesRegex(ValueError,'APPEARANCE'):
            exec(compile(block,'actual writer-context','exec'),scope)


class OffscreenRecovery(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.n['b'].pop('direct_description')
        self.r['items'].append(dict(id='b_late',entity_id='b',kind='character',code='Image1099',state_id='late',selection='candidate'))
        self.r['items'].append(dict(id='b_current',entity_id='b',kind='character',code='Image1098',state_id='current',selection='candidate'))
        self.scene=self.plan['scenes'][0];self.raw=self.scene['events'][0]['shots'][0]
        self.raw['visibility']['offscreen_ids']=[]
        self.raw['changes']['b']={'hands':'右手空着停在桌边','gaze':'桌上的展开文件夹'}
        self.scene['initial_state']['b']={'space':'Beto站在桌边','hands':'右手空着','gaze':'桌上文件夹'}

    def prepare(self):
        return d.prepare_shot(self.raw,self.scene['initial_state'],self.n,{x['id']:x for x in self.r['items']},self.scene,
            units={x['id']:x for x in self.b['story_units']},event=self.scene['events'][0],batch=self.b,project=self.p)

    def test_recovery_preserves_guard_and_raw_and_lists_all_candidates_without_choice(self):
        before=copy.deepcopy((self.raw,self.scene['initial_state']))
        with self.assertRaises(d.VisualReferenceError) as caught:self.prepare()
        ex=caught.exception
        self.assertEqual(ex.code,'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION');self.assertEqual(ex.name,'Beto')
        self.assertTrue(ex.where.endswith('continuity.end_state'))
        self.assertIn('保留',ex.recovery['hint'])
        self.assertEqual({x['resource_id'] for x in ex.recovery['context_candidates']},{'b_late','b_current'})
        self.assertEqual((self.raw,self.scene['initial_state']),before)

    def test_explicit_context_keeps_nonvisible_delta_and_no_early_movement(self):
        self.raw['context_resource_ids']=['b_current'];before=copy.deepcopy(self.raw)
        view=self.prepare()
        self.assertEqual(view['state_facts']['end']['b'],dict(self.scene['initial_state']['b'],**self.raw['changes']['b']))
        self.assertNotIn('b',view['visible_ids']);self.assertEqual(self.raw,before)
        self.assertIn('Image1098',view['visual_preview']['continuity.end_state'])
        committed=copy.deepcopy(view['state_facts']['end'])
        self.assertEqual(committed['b']['space'],self.scene['initial_state']['b']['space'])
        self.assertEqual(committed['b']['gaze'],'桌上的展开文件夹')

    def test_picture_missing_name_does_not_offer_changed_identity_recovery(self):
        self.raw['changes'].pop('b');self.raw['picture']='Beto站在桌边。'
        with self.assertRaises(d.VisualReferenceError) as caught:self.prepare()
        self.assertFalse(hasattr(caught.exception,'recovery'))


class RealCliReadiness(unittest.TestCase):
    def fixture(self):
        f=cli_fixture.FirstDraftCliTests('test_actual_cli_initializes_renderer_path_and_preserves_sources');f.setUp()
        self.addCleanup(f.doCleanups);return f

    def save(self,f):
        pw.write(f.root/'batch.json',f.b);f.p['batch']=pw.ref(f.root/'batch.json',f.root)
        pw.write(f.root/'project.json',f.p)

    def test_context_pending_allowed_but_cli_candidate_and_report_zero_half_write(self):
        f=self.fixture();f.b['appearances']['status']='pending';self.save(f)
        before=f.containers()
        self.assertEqual(f.command(context=True)[0],0)
        code,result=f.command('--report',str(f.root/'refused.json'))
        self.assertEqual(code,1,result);self.assertIn('APPEARANCE',str(result))
        self.assertEqual(f.containers(),before)
        self.assertFalse((f.root/'candidate.json').exists());self.assertFalse((f.root/'refused.json').exists())

    def test_input_ready_output_pending_is_not_a_circular_block(self):
        f=self.fixture();before=f.containers()
        code,result=f.command();self.assertEqual(code,0,result)
        candidate=pw.load(f.root/'candidate.json')
        self.assertEqual(candidate['appearances']['status'],'pending');self.assertFalse(result['quality_verified_by_tool'])
        self.assertEqual(f.containers(),before)

    def test_source_drift_precedes_readiness(self):
        f=self.fixture();f.b['appearances']['status']='pending';self.save(f)
        (f.root/'source.json').write_text('[]','utf-8')
        code,result=f.command();self.assertEqual(code,1);self.assertIn('INTAKE_FILE_CHANGED',str(result))

    def test_changed_classification_does_not_rebind_old_plan(self):
        f=self.fixture();old=f.plan['input_sha256']
        f.b['appearances']['coverage']='unresolved';self.save(f)
        self.assertNotEqual(d.input_subject(f.p,f.r,f.b,f.n),old)
        code,result=f.command();self.assertEqual(code,1,result);self.assertFalse((f.root/'candidate.json').exists())
        self.assertEqual(pw.load(f.root/'plan.json')['input_sha256'],old)

    def test_review_explanation_only_keeps_bound_plan_usable(self):
        f=self.fixture();old=f.plan['input_sha256']
        f.b['appearances'].update(reviewer='SYNTHETIC another reader',basis='SYNTHETIC clarified source basis')
        for row in f.b['appearances']['entities']:row['basis']='SYNTHETIC clarified actor basis'
        self.save(f)
        self.assertEqual(d.input_subject(f.p,f.r,f.b,f.n),old)
        code,result=f.command();self.assertEqual(code,0,result)

    def test_bare_basis_cli_refuses_without_half_write_and_same_bound_plan_recovers(self):
        f=self.fixture();bound=f.plan['input_sha256'];original_plan=(f.root/'plan.json').read_bytes()
        f.b['appearances']['basis']='PASS';self.save(f);before=f.containers()
        self.assertEqual(d.input_subject(f.p,f.r,f.b,f.n),bound)
        code,result=f.command('--report',str(f.root/'basis_refusal.json'))
        self.assertEqual(code,1,result);self.assertIn('DRAFT_APPEARANCE_NOT_READY',str(result))
        self.assertEqual(f.containers(),before);self.assertEqual((f.root/'plan.json').read_bytes(),original_plan)
        self.assertFalse((f.root/'candidate.json').exists());self.assertFalse((f.root/'basis_refusal.json').exists())
        f.b['appearances']['basis']='SYNTHETIC: actual source actors Ana and Beto only occur in EP01_A.'
        self.save(f)
        self.assertEqual(d.input_subject(f.p,f.r,f.b,f.n),bound)
        code,result=f.command();self.assertEqual(code,0,result)
        self.assertEqual((f.root/'plan.json').read_bytes(),original_plan)

    def test_actual_cli_recovery_retains_original_error_location_and_all_candidates(self):
        f=self.fixture();f.n['b'].pop('direct_description')
        for rid,code in (('b_current','Image1098'),('b_late','Image1099')):
            f.r['items'].append(dict(id=rid,entity_id='b',kind='character',code=code,state_id=rid,file=None,selection='candidate'))
        f.plan['scenes'][0]['initial_state']['b']={'space':'Beto站在桌边','hands':'右手空着'}
        for event in f.plan['scenes'][0]['events']:
            event['shots'][0]['visibility']['offscreen_ids']=[]
        raw=f.plan['scenes'][0]['events'][0]['shots'][0]
        raw['changes']['b']={'gaze':'桌上展开文件夹'}
        pw.write(f.root/'names.json',f.n);pw.write(f.root/'resources.json',f.r)
        f.p['sources']['names']=pw.ref(f.root/'names.json',f.root)
        f.p['resources']=pw.ref(f.root/'resources.json',f.root)
        cli_fixture.synthetic_inventory(f.p,f.b,f.b['coarse_segments'])
        cli_fixture.synthetic_codes(f.p,f.r,f.root)
        pw.write(f.root/'resources.json',f.r);f.p['resources']=pw.ref(f.root/'resources.json',f.root)
        self.save(f)
        f.plan['input_sha256']=d.input_subject(f.p,f.r,f.b,f.n);f.save_plan()
        before=f.containers();code,result=f.command('--report',str(f.root/'refusal.json'))
        self.assertEqual(code,1,result);detail=result['errors'][0]
        self.assertEqual(detail['detail_code'],'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION')
        self.assertEqual(detail['where'],'s1/preparation:continuity.end_state');self.assertEqual(detail['name'],'Beto')
        self.assertEqual({row['resource_id'] for row in detail['recovery']['context_candidates']},{'b_current','b_late'})
        self.assertEqual(f.containers(),before);self.assertFalse((f.root/'candidate.json').exists())
        self.assertFalse((f.root/'refusal.json').exists())
        raw['context_resource_ids']=['b_current'];f.save_plan()
        code,result=f.command();self.assertEqual(code,0,result)
        candidate=pw.load(f.root/'candidate.json');shot=candidate['segments'][0]['shots'][0]
        self.assertNotIn('b',shot['visible_ids']);self.assertEqual(shot['state_facts']['end']['b']['gaze'],'桌上展开文件夹')


if __name__=='__main__':unittest.main()
