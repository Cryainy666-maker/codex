"""SYNTHETIC generation-use limits, not source/media/human acceptance."""
import copy, contextlib, io, json, re, unittest
from pathlib import Path
from test_first_draft import inputs, d, pw
import test_first_draft_cli as cli
import workflow_contract as wc


def codes(project,resources,root):
    resources['code_design']=wc.code_template(project,resources,root)
    resources['code_design'].update(status='reviewed',reviewer='SYNTHETIC code fixture',basis='SYNTHETIC exact current image/entity/state mapping')


def description(route,sample=False):
    route.update(state='described',code=None,resource_id=None)
    route['design']={'mode':'sample_prompt','description':route['description'],'target_seconds':4,
                    'sample_lines':['Hola.','Aquí.'],'timing_status':'estimated_unverified'} if sample else {
                    'mode':'description_only','description':route['description']}


class GenerationUseLimits(unittest.TestCase):
    def fixture(self):
        f=cli.FirstDraftCliTests('test_actual_cli_initializes_renderer_path_and_preserves_sources');f.setUp();self.addCleanup(f.doCleanups)
        description(f.r['voice_routes'][0]);return f

    def save(self,f,coarse=None,status='reviewed'):
        pw.write(f.root/'names.json',f.n);f.p['sources']['names']=pw.ref(f.root/'names.json',f.root)
        f.p['sources']['script']=pw.ref(f.root/'source.json',f.root)
        try:
            pw.require_prompt_intake(f.p, f.root)
        except ValueError as exc:
            assert any(code in str(exc) for code in ('INTAKE_FILE_CHANGED', 'INTAKE_PROJECT_ID_MISMATCH', 'INTAKE_SOURCE_MISMATCH'))
            from synthetic_intake import make as synthetic_intake
            import uuid
            record=synthetic_intake(f.root/'source.json', f.p['project_id'], f.p.get('production_language','es'), tag='-'+uuid.uuid4().hex)
            f.p['workflow_intake']=pw.ref(record,f.root)
        cli.synthetic_inventory(f.p,f.b,coarse or f.b['coarse_segments'])
        codes(f.p,f.r,f.root);f.r['code_design']['status']=status
        pw.write(f.root/'resources.json',f.r);pw.write(f.root/'batch.json',f.b)
        f.p['resources']=pw.ref(f.root/'resources.json',f.root);f.p['batch']=pw.ref(f.root/'batch.json',f.root);pw.write(f.root/'project.json',f.p)
        f.plan['input_sha256']=d.context(f.p,f.r,f.b,f.n,construction_contract=f.plan['construction_contract'])['input_sha256'];f.save_plan()

    def recurring(self,pending=False):
        f=self.fixture();raw=pw.load(f.root/'source.json')
        raw.append({'episode':2,'scenes':[{'id':'later','beats':[{'type':'action','speaker':'','text':'Ana espera.'}]}]})
        pw.write(f.root/'source.json',raw);f.b['story_units']=pw.normalize_script(raw,f.n)
        f.n['a']['direct_description']='imageB 成年女性，深色短发，灰色日常上衣'
        actor=f.r['items'].pop(1)
        if pending:f.r['pending_images']=[dict(actor,file=None,selection='pending')]
        else:
            def replace(x):
                if isinstance(x,str):return x.replace('Image1004','imageB')
                if isinstance(x,list):return [replace(v) for v in x]
                if isinstance(x,dict):return {k:replace(v) for k,v in x.items()}
                return x
            f.plan=replace(f.plan)
            for event in f.plan['scenes'][0]['events']:
                event['shots'][0]['resource_ids']=[rid for rid in event['shots'][0]['resource_ids'] if rid!='actor']
        description(f.r['voice_routes'][0],sample=True)
        self.save(f,[{'id':'EP01_A','episode':'01','people':['a','b']},{'id':'EP02_A','episode':'02','people':['a']}]);return f

    def prepare(self,f,resources=True):
        sc=f.plan['scenes'][0];ev=sc['events'][0];raw=ev['shots'][0];items,errors=wc.planning_items(f.r);self.assertEqual(errors,[])
        return d.prepare_shot(raw,sc['initial_state'],f.n,items,sc,units={u['id']:u for u in f.b['story_units']},
            previous_camera=None,event=ev,batch=f.b,project=f.p,**({'resources':f.r} if resources else {}))

    def assert_blocked(self,f,error):
        before=f.containers();code,result=f.command('--report',str(f.root/'report.json'))
        self.assertEqual(code,1,result);self.assertIn(error,str(result));self.assertEqual(before,f.containers())
        self.assertFalse((f.root/'candidate.json').exists());self.assertFalse((f.root/'report.json').exists())

    def test_recurring_visible_direct_only_refuses_real_cli_and_prepare(self):
        f=self.recurring();self.assert_blocked(f,'RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING')
        with self.assertRaisesRegex(ValueError,'RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING'):self.prepare(f)
        self.assertTrue(self.prepare(f,resources=False)['visible_ids'])

    def test_correct_pending_person_image_with_no_file_is_valid(self):
        f=self.recurring(pending=True);self.assertTrue(self.prepare(f)['visible_ids'])
        code,result=f.command();self.assertEqual(code,0,result)
        self.assertFalse(result['media_verified']);self.assertEqual(f.p['target_episodes'],['01'])

    def test_recurring_voice_only_offscreen_real_cli_needs_no_person_image(self):
        f=self.recurring();source=pw.load(f.root/'source.json')
        source[0]['scenes'][0]['beats']=source[0]['scenes'][0]['beats'][:1]
        source[0]['scenes'][0]['beats'][0]['type']='offscreen'
        pw.write(f.root/'source.json',source);f.b['story_units']=pw.normalize_script(source,f.n)
        sc=f.plan['scenes'][0];sc['source_ids']=[f.b['story_units'][0]['id']];sc['events']=sc['events'][:1]
        ev=sc['events'][0];raw=ev['shots'][0]
        raw.update(visible_ids=[],visibility={'partial_ids':[],'offscreen_ids':['a'],'mouth_visible_ids':[]},
            resource_ids=[],context_resource_ids=[],picture='空置门口与窗光保持，声音来自画外。',
            purpose='用空门口承载真实画外回应',empty_purpose='establishing',changes={},action_phases=[],sfx='无')
        raw.pop('action_seconds',None);raw['photography']['composition']=['空置门口与窗光']
        self.save(f,[{'id':'EP01_A','episode':'01','people':['a']},{'id':'EP02_A','episode':'02','people':['a']}])
        code,result=f.command();self.assertEqual(code,0,result)
        shot=pw.load(f.root/'candidate.json')['segments'][0]['shots'][0]
        self.assertEqual(shot['visible_ids'],[]);self.assertFalse(any(x.get('kind')=='character' for x in f.r['items']))

    def test_unknown_classification_remains_low_level_preview_not_auto_recurring(self):
        f=self.recurring();f.b['appearances']['status']='pending'
        self.assertTrue(self.prepare(f)['visible_ids'])

    def test_renamed_project_and_person_keep_same_visible_recurring_rule(self):
        for project,name in (('harbor','Marta'),('desert','Yusuf')):
            f=self.recurring();f.p['project_id']=project;f.plan['project_id']=project;f.n['a']['name']=name
            source=pw.load(f.root/'source.json');source[1]['scenes'][0]['beats'][0]['text']=name+' espera.'
            pw.write(f.root/'source.json',source);f.b['story_units']=pw.normalize_script(source,f.n)
            self.save(f)
            self.assert_blocked(f,'RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING')

    def test_wrong_person_or_context_only_image_does_not_satisfy_visible_binding(self):
        f=self.recurring(pending=True);sc=f.plan['scenes'][0];raw=sc['events'][0]['shots'][0]
        raw['resource_ids'].remove('actor');raw['context_resource_ids']=['actor']
        with self.assertRaisesRegex(ValueError,'RECURRING_VISIBLE_PERSON'):self.prepare(f)
        f.r['pending_images'][0]['entity_id']='b';raw['context_resource_ids']=[]
        with self.assertRaisesRegex(ValueError,'RECURRING_VISIBLE_PERSON'):self.prepare(f)

    def test_single_sample_design_refuses_used_route_but_description_only_is_valid(self):
        f=self.fixture();description(f.r['voice_routes'][0],True);self.save(f)
        self.assert_blocked(f,'SINGLE_SEGMENT_VOICE_MUST_NOT_REQUEST_SAMPLE')
        with self.assertRaisesRegex(ValueError,'SINGLE_SEGMENT_VOICE_MUST_NOT_REQUEST_SAMPLE'):self.prepare(f)
        description(f.r['voice_routes'][0]);self.save(f)
        code,result=f.command();self.assertEqual(code,0,result)

    def test_single_audio_placeholder_refuses_with_same_existing_predicate(self):
        f=self.fixture();f.r['voice_routes'][0].update(state='pending',code='Audio1001');self.save(f)
        self.assert_blocked(f,'SINGLE_SEGMENT_VOICE_DESCRIPTION_ONLY')

    def test_true_single_visible_person_can_use_existing_image_or_text(self):
        pictured=self.fixture();self.save(pictured);self.assertEqual(pictured.command()[0],0)
        textual=self.recurring()
        source=pw.load(textual.root/'source.json')[:1];pw.write(textual.root/'source.json',source)
        textual.b['story_units']=pw.normalize_script(source,textual.n);description(textual.r['voice_routes'][0])
        self.save(textual,[{'id':'EP01_A','episode':'01','people':['a','b']}])
        code,result=textual.command();self.assertEqual(code,0,result)
        self.assertFalse(any(x.get('kind')=='character' for x in textual.r['items']))

    def test_known_sample_fields_refuse_even_in_description_only_design(self):
        for key in ('video','sample_video','narration_sample'):
            with self.subTest(key=key):
                f=self.fixture();f.r['voice_routes'][0]['design'][key]=None;self.save(f)
                self.assert_blocked(f,'SINGLE_SEGMENT_VOICE_MUST_NOT_REQUEST_SAMPLE')
                with self.assertRaisesRegex(ValueError,'SINGLE_SEGMENT_VOICE_MUST_NOT_REQUEST_SAMPLE'):self.prepare(f)
                errors=[]
                checked=copy.deepcopy(f.b)
                checked['segments']=[{'id':'EP01_A','shots':[{'speech':[{'voice_id':f.r['voice_routes'][0]['id']}]}]}]
                wc.validate_voices(f.r,checked,f.n,'draft',lambda *x:errors.append(x),lambda *x:None,project=f.p)
                self.assertIn('SINGLE_SEGMENT_VOICE_MUST_NOT_REQUEST_SAMPLE',str(errors))

    def test_omitted_design_and_description_only_with_unrelated_note_are_valid(self):
        for design in (None,{'mode':'description_only','description':'温暖轻声','note':'sample_video is only a comment'}):
            with self.subTest(design=design):
                f=self.fixture()
                if design is None:f.r['voice_routes'][0].pop('design',None)
                else:f.r['voice_routes'][0]['design']=design
                self.save(f);self.assertEqual(f.command()[0],0)

    def test_unused_single_old_sample_route_does_not_block(self):
        f=self.fixture();unused=dict(f.r['voice_routes'][0],id='unused',entity_id='b');description(unused,True);f.r['voice_routes'].append(unused);self.save(f)
        self.assertEqual(f.command()[0],0)

    def test_stable_narrator_keeps_its_sample_exception(self):
        f=self.fixture();f.n['a']['role']='series_narrator';description(f.r['voice_routes'][0],True);self.save(f)
        self.assertEqual(f.command()[0],0)

    def test_pending_code_map_refuses_cli_and_actual_writer_context(self):
        f=self.fixture();self.save(f,status='pending');self.assertEqual(f.command(context=True)[0],0)
        self.assert_blocked(f,'IMAGE_CODE_DESIGN_REQUIRED')
        block=next(x for x in re.findall(r'```python\n(.*?)\n```',(Path(__file__).parents[1]/'assets/write-plan.md').read_text('utf-8'),re.S) if '# writer-context:' in x)
        scope=dict(project=f.p,project_path=f.root/'project.json',resources=f.r,batch=f.b,names=f.n)
        with self.assertRaisesRegex(ValueError,'IMAGE_CODE_DESIGN_REQUIRED'):exec(compile(block,'official writer-context','exec'),scope)

    def test_source_guard_precedes_pending_code_map(self):
        f=self.fixture();self.save(f,status='pending');(f.root/'source.json').write_text('[]','utf-8')
        self.assert_blocked(f,'INTAKE_FILE_CHANGED')

    def test_true_source_graphic_zero_code_table_is_valid_real_cli(self):
        from test_source_graphic import graphic_inputs
        f=self.fixture();f.p,f.r,f.b,f.n,f.plan=graphic_inputs()
        source=[{'episode':1,'production_language':'en','title_en':'Title','title_zh':'片名',
            'scenes':[{'id':'title','heading_en':'TITLE','beats':[{'type':'action','en':u['text'],'zh':'合成片名动作'} for u in f.b['story_units']]}]}]
        normalized=pw.normalize_script(source,f.n,language='en')
        mapping=dict(zip([u['id'] for u in f.b['story_units']],[u['id'] for u in normalized]))
        def remap(x):
            if isinstance(x,str):return mapping.get(x,x)
            if isinstance(x,list):return [remap(v) for v in x]
            if isinstance(x,dict):return {k:remap(v) for k,v in x.items()}
            return x
        f.plan=remap(f.plan);f.b['story_units']=normalized;pw.write(f.root/'source.json',source)
        self.save(f,[{'id':'EP01_A','episode':'01','people':[]}],status='pending')
        code,result=f.command();self.assertEqual(code,0,result)
        self.assertEqual(wc.image_rows(f.r),[])

    def test_old_valid_render_is_byte_identical(self):
        f=self.recurring(pending=True)
        before=d.compose(f.p,f.r,f.b,f.n,f.plan)
        f.p['_path']=str(f.root/'project.json')
        expected=pw.render_segment(f.p,f.r,before,before['segments'][0])
        code,result=f.command();self.assertEqual(code,0,result)
        actual=pw.load(f.root/'candidate.json');self.assertEqual(pw.render_segment(f.p,f.r,actual,actual['segments'][0]),expected)


class ZeroCodeApplicability(unittest.TestCase):
    def errors(self,resources):
        errors=[];wc.validate_codes({},resources,Path('.'),lambda *x:errors.append(x));return errors

    def test_no_current_images_and_no_actual_bindings_need_no_human_record(self):
        for r in ({'items':[]},{'items':[],'code_design':{}},{'items':[],'code_design':{'status':'pending','bindings':[]}},
                  {'items':[{'kind':'audio','id':'v','file':None}],'code_design':{'bindings':[]}},
                  {'items':[{'kind':'scene','selection':'retained'}],'code_design':{'bindings':[]}}):
            with self.subTest(r=r):self.assertEqual(self.errors(r),[])

    def test_null_non_dict_and_residual_or_malformed_bindings_are_not_exempt(self):
        for plan in (None,[],{'bindings':None},{'bindings':{}},{'bindings':['old']},{'bindings':[{'resource_id':'old','code':'Image9999'}]}):
            with self.subTest(plan=plan):self.assertTrue(self.errors({'items':[],'code_design':plan}))

    def test_any_current_visual_kind_even_file_null_still_requires_mapping(self):
        for kind in ('scene','prop','character','animal'):
            with self.subTest(kind=kind):self.assertIn('IMAGE_CODE_DESIGN_REQUIRED',str(self.errors({'items':[{'id':'x','kind':kind,'file':None}],'code_design':{'bindings':[]}})))


if __name__=='__main__':unittest.main()
