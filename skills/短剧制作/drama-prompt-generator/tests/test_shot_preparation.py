"""Shared author/compose projection; structural controls, never content acceptance."""
import contextlib
import copy
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from test_first_draft import inputs, synthetic_intake
import first_draft as draft
import prompt_workflow as pw
VisualReferenceError = pw.VisualReferenceError


class ShotPreparationTests(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.scene=self.plan['scenes'][0]
        self.raw=self.scene['events'][0]['shots'][0]
        self.items={r['id']:r for r in self.r['items']}

    def prepare(self):
        return draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene)

    def test_same_current_fields_are_used_by_actual_compose(self):
        before=copy.deepcopy((self.raw,self.scene['initial_state']))
        view=self.prepare()
        shot=draft.compose(self.p,self.r,self.b,self.n,self.plan)['segments'][0]['shots'][0]
        for field in ('purpose','space','picture','visible_ids','visibility'):
            self.assertEqual(view[field],shot[field])
        self.assertEqual(view['end_state'],shot['continuity']['end_state'])
        for key,value in view['photography'].items():self.assertEqual(value,shot['photography'][key])
        self.assertEqual((self.raw,self.scene['initial_state']),before)
        view['state_facts']['end']['a']['hands']='view mutation'
        self.assertNotEqual(self.raw['changes']['a']['hands'],'view mutation')

    def test_abbreviated_code_is_refused_before_state_advancement_or_compose(self):
        self.raw['picture']='Image1004/2站在门内。'
        before=copy.deepcopy((self.raw,self.scene['initial_state']))
        with self.assertRaisesRegex(VisualReferenceError,'VISUAL_REFERENCE_SHORTHAND_REQUIRES_COMPLETE_IDENTITY'):
            self.prepare()
        with self.assertRaisesRegex(VisualReferenceError,'VISUAL_REFERENCE_SHORTHAND_REQUIRES_COMPLETE_IDENTITY'):
            draft.compose(self.p,self.r,self.b,self.n,self.plan)
        self.assertEqual((self.raw,self.scene['initial_state']),before)

    def test_projection_exposes_old_purpose_and_full_direction_without_semantic_autofix(self):
        self.raw['purpose']='旧用途：仍在门内等待'
        self.raw['picture']='Image1004已在走廊门外站定。'
        self.raw['photography'].update(body='dolly_in',direction='旧方向：跟随人从椅边走到门口')
        first=self.prepare()
        self.assertEqual(first['purpose'],'旧用途：仍在门内等待')
        self.assertIn('走廊门外',first['picture'])
        self.assertIn('跟随人',first['photography']['direction'])
        self.raw['purpose']='看清关闭的房门与来客距离'
        self.raw['photography']['direction']='向桌面收齐的纸叠短推'
        second=self.prepare()
        self.assertNotIn('旧用途',second['photography']['reason'])
        self.assertNotIn('跟随人',second['photography']['direction'])

    def test_other_person_state_is_not_cleared_or_automatically_moved_offscreen(self):
        self.scene['initial_state']['b']['hands']='同一单页留在桌上，右手已松开'
        self.raw['changes']['a']['hands']='双手持同一单页'
        first=self.prepare()
        self.assertIn('留在桌上',first['state_facts']['end']['b']['hands'])
        self.raw['changes']['b']={'hands':'右手空着，已松开'}
        second=self.prepare()
        self.assertEqual(second['state_facts']['end']['b']['hands'],'右手空着，已松开')
        self.assertEqual(second['visibility'],self.raw['visibility'])

    def test_static_delta_and_legitimate_follow_direction_are_preserved(self):
        self.raw['changes']={}
        self.raw['photography'].update(body='dolly_in',direction='跟随当前正在走向门的人')
        view=self.prepare()
        self.assertEqual(view['state_facts']['start'],view['state_facts']['end'])
        self.assertIn('正在走向门',view['photography']['direction'])

    def test_purpose_is_explicit_and_current_bindings_are_displayed_without_adoption(self):
        self.items['actor'].update(state_id='working',selection='pending',file=None)
        view=self.prepare()
        actor=next(row for row in view['bindings'] if row['id']=='actor')
        self.assertEqual(actor['code'],'Image1004')
        self.assertEqual(actor['selection'],'pending')
        self.assertIsNone(actor['file'])
        self.raw['purpose']=None
        with self.assertRaisesRegex(ValueError,'DRAFT_SHOT_TEXT_REQUIRED'):self.prepare()

    def test_actual_writer_template_runs_the_same_preparation_and_displays_real_source(self):
        text=(Path(__file__).resolve().parents[1]/'assets/write-plan.md').read_text(encoding='utf-8')
        code=next(block.split('```',1)[0] for block in text.split('```python\n')[1:]
                  if block.startswith('from first_draft import prepare_shot\n'))
        self.raw['speech'][0].update(source_unit={'text':'untrusted optional shadow'},fragment='shadow text')
        scope={'raw':self.raw,'row':self.raw,'current':self.scene['initial_state'],'names':self.n,'items':self.items,'scene':self.scene,'previous_camera':None,
               'units':{u['id']:u for u in self.b['story_units']},'batch':self.b,'event':{'unit_ids':['u1'],'shots':[]},
               'project':self.p,'project_path':Path('current-project.json'),'resources':self.r}
        output=io.StringIO()
        with contextlib.redirect_stdout(output):exec(compile(code,'assets/write-plan.md','exec'),scope)
        view=json.loads(output.getvalue())
        self.assertEqual(view['source_speech'][0]['source_unit'],self.b['story_units'][0])
        self.assertEqual(view['source_speech'][0]['fragment'],self.b['story_units'][0]['text'])
        self.assertEqual(view['source_speech'][0]['performance'],self.raw['speech'][0]['performance'])
        self.assertEqual(view['speech_timing'][0]['timing']['count'],3)
        self.assertEqual(view['source_actions'],[])
        self.assertEqual(view['state_changes'],self.raw['changes'])
        self.assertEqual(view['photography'],self.prepare()['photography'])
        self.assertEqual(scope['current'],self.scene['initial_state'])
        scope['event']={'shots':[]}
        commit=next(block.split('```',1)[0] for block in text.split('```python\n')[1:]
                    if block.startswith('# writer-commit: next tool invocation\n'))
        exec(compile(commit,'assets/write-plan.md:commit','exec'),scope)
        self.assertEqual(scope['current'],view['state_facts']['end'])
        self.assertEqual(scope['event']['shots'],[self.raw])

    def test_actual_writer_context_unpacks_planning_items_and_keeps_problem_guard(self):
        from test_first_draft_cli import synthetic_inventory, synthetic_codes
        text=(Path(__file__).resolve().parents[1]/'assets/write-plan.md').read_text(encoding='utf-8')
        code=next(block.split('```',1)[0] for block in text.split('```python\n')[1:]
                  if block.startswith('# writer-context: current inputs\n'))
        self.r['pending_images']=[dict(id='pending',entity_id='extra',kind='character',code='Image1009',file=None)]
        synthetic_inventory(self.p,self.b,[{'id':'EP01_A','episode':'01','people':['a','b']}])
        synthetic_codes(self.p,self.r,Path('.'))
        scope={'resources':self.r,'batch':self.b,'project':self.p,'names':self.n,'project_path':Path('current-project.json')};before=copy.deepcopy((self.r,self.b))
        exec(compile(code,'assets/write-plan.md:context','exec'),scope)
        self.assertIsInstance(scope['items'],dict)
        self.assertEqual(scope['items']['pending']['selection'],'pending')
        self.assertIsNone(scope['items']['pending']['file'])
        self.assertEqual(scope['units'],{u['id']:u for u in self.b['story_units']})
        draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,scope['items'],self.scene,units=scope['units'])
        self.assertEqual((self.r,self.b),before)
        self.r['pending_images'][0]['code']='Image1004'
        with self.assertRaisesRegex(ValueError,'DRAFT_PENDING_IMAGES'):
            exec(compile(code,'assets/write-plan.md:context','exec'),{'resources':self.r,'batch':self.b})

    def test_current_source_actions_and_explicit_delta_are_read_together(self):
        self.raw['action_ids']=['u2']
        self.raw['source_actions']=[{'unit_id':'u2','source_unit':{'text':'shadow action'}}]
        units={u['id']:u for u in self.b['story_units']}
        units['u2']['text']='Ana站起；Beto仍看着她。'
        self.scene['initial_state']['b']['gaze']='看向蹲下的Ana'
        view=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=units)
        self.assertEqual(view['source_actions'],[{'unit_id':'u2','source_unit':units['u2']}])
        self.assertEqual(view['state_changes'],self.raw['changes'])
        self.assertEqual(view['state_facts']['end']['b']['gaze'],'看向蹲下的Ana')
        self.assertNotIn('b',view['state_changes'])
        view['source_actions'][0]['source_unit']['text']='preview mutation'
        view['state_changes']['a']['hands']='preview mutation'
        self.assertEqual(units['u2']['text'],'Ana站起；Beto仍看着她。')
        self.assertNotEqual(self.raw['changes']['a']['hands'],'preview mutation')

    def test_unknown_action_is_visible_as_unknown_and_still_rejected_by_compose(self):
        self.raw['action_ids']=['unknown-action']
        units={u['id']:u for u in self.b['story_units']}
        view=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=units)
        self.assertEqual(view['source_actions'],[{'unit_id':'unknown-action','source_unit':None}])
        with self.assertRaisesRegex(ValueError,'DRAFT_ACTION_SOURCE'):
            draft.compose(self.p,self.r,self.b,self.n,self.plan)

    def test_action_context_follows_current_project_source_and_selection(self):
        self.raw['action_ids']=['u2']
        units={u['id']:u for u in self.b['story_units']}
        first=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=units)
        replacement=copy.deepcopy(units)
        replacement['u2']['text']='新剧来客在门外接过信封。'
        second=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=replacement)
        self.assertNotEqual(first['source_actions'],second['source_actions'])
        self.assertEqual(second['source_actions'][0]['source_unit'],replacement['u2'])
        self.raw['action_ids']=[]
        empty=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=replacement)
        self.assertEqual(empty['source_actions'],[])
        self.assertIsNone(self.prepare()['source_actions'])

    def test_explicit_gaze_clear_and_unchanged_state_are_not_inferred(self):
        self.scene['initial_state']['a']['gaze']='看向门外访客'
        self.raw['changes']={'a':{'gaze':None}}
        view=self.prepare()
        self.assertEqual(view['state_changes'],{'a':{'gaze':None}})
        self.assertNotIn('gaze',view['state_facts']['end']['a'])
        self.assertEqual(view['state_facts']['start']['a']['gaze'],'看向门外访客')
        self.raw['changes']={}
        static=self.prepare()
        self.assertEqual(static['state_changes'],{})
        self.assertEqual(static['state_facts']['start'],static['state_facts']['end'])

    def test_scene_reference_and_empty_space_are_shared_with_compose(self):
        self.b['story_units'][0]['type']='vo'
        self.raw.update(visible_ids=[],resource_ids=[],context_resource_ids=['actor'],changes={},
            visibility={'partial_ids':[],'offscreen_ids':['a','b'],'mouth_visible_ids':[]},empty_purpose='establishing')
        self.raw['photography']['composition']=['关闭的门与桌面，无人入画']
        self.scene['empty_space']='房内门边的固定陈设，无人入镜'
        self.plan['input_sha256']=draft.input_subject(self.p,self.r,self.b,self.n)
        view=self.prepare()
        shot=draft.compose(self.p,self.r,self.b,self.n,self.plan)['segments'][0]['shots'][0]
        self.assertEqual(view['space'],shot['space'])
        self.assertEqual(view['space'],self.scene['empty_space'])
        self.assertEqual(view['resource_ids'],shot['resource_ids'])
        self.assertEqual(view['resource_ids'],['room'])
        self.assertEqual(view['bindings'][0]['code'],'Scene2007')

    def test_cli_preserves_existing_visual_exception_location(self):
        error=pw.VisualReferenceError('VISUAL_NAME_WITHOUT_CURRENT_DEFINITION','EP02_A/shot03:lens/framing','医生')
        output=io.StringIO()
        with patch.object(draft,'run',side_effect=error),patch('sys.argv',[
                'prompt_workflow.py','compose-context','--project','synthetic-project.json']),contextlib.redirect_stdout(output):
            self.assertEqual(pw.main(),1)
        detail=json.loads(output.getvalue())['errors'][0]
        self.assertEqual(detail['code'],'COMMAND_FAILED')
        self.assertEqual(detail['detail_code'],error.code)
        self.assertEqual(detail['where'],error.where)
        self.assertEqual(detail['name'],'医生')
        self.assertIn('不要',detail['hint'])

    def test_current_speech_attention_uses_source_slice_and_real_window(self):
        self.b['story_units'][0]['text']='One two three four five six seven eight nine ten.'
        self.raw['duration']=3
        self.raw['speech'][0].update(start=0,end=len(self.b['story_units'][0]['text']),
            window_start=0,window_end=1,fragment='shadow',source_unit={'text':'shadow'})
        view=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,
            units={u['id']:u for u in self.b['story_units']})
        timing=view['speech_timing'][0]['timing']
        self.assertEqual((timing['count'],timing['seconds'],timing['rate']),(10,1,10))
        self.assertEqual(timing['attention']['code'],'SPEECH_RATE_SUSPICIOUS')
        self.assertEqual(self.raw['duration'],3)
        self.assertEqual(view['speech'][0]['performance'],self.raw['speech'][0]['performance'])

    def test_short_word_window_is_preparation_only_and_uses_actual_source(self):
        unit = self.b['story_units'][0]
        units = {row['id']: row for row in self.b['story_units']}
        cases = [
            ('es-MX', '¿Podía? ', .1, .14, True), ('en-US', 'Hello.', .1, .3, True),
            ('es', 'consentirme.', 0, .16, True), ('es', 'Me ', 0, .06, True),
            ('es', 'Hola.', 0, .21, False), ('es', 'Hola 3', 0, .04, False),
            ('es', '¿?', 0, .04, False), ('es', 'Hola.', 0, None, False),
            ('zh', '您好。', 0, .04, False), (None, 'Me', 0, .04, False),
        ]
        for language, source, start, end, expected in cases:
            with self.subTest(language=language, source=source, end=end):
                project = dict(self.p)
                intake = synthetic_intake(Path(project['sources']['script']['path']),
                                          project['project_id'], language or 'es')
                project['workflow_intake'] = {'path':str(intake),'sha256':pw.digest(intake)}
                if language is None:
                    project.pop('production_language', None)
                else:
                    project['production_language'] = language
                unit['text'] = source + ' More words follow.'
                speech = self.raw['speech'][0]
                speech.update(start=0, end=len(source), window_start=start, window_end=end,
                              fragment='shadow')
                original = copy.deepcopy(self.raw)
                view = draft.prepare_shot(self.raw, self.scene['initial_state'], self.n, self.items,
                    self.scene, project=project, units=units)
                row = view['speech_timing'][0]
                hint = row.get('short_word_window')
                self.assertEqual(hint is not None, expected)
                if hint:
                    self.assertEqual((hint['text'], hint['seconds'], hint['status']),
                                     (source.strip(), round(end-start, 6), 'review_only'))
                    self.assertIsNone(row['timing']['attention'])
                    self.assertEqual(view['source_speech'][0]['source_unit']['text'], unit['text'])
                self.assertEqual(self.raw, original)

    def test_speech_attention_keeps_old_no_source_and_invalid_window_boundaries(self):
        self.assertNotIn('speech_timing',self.prepare())
        units={u['id']:u for u in self.b['story_units']}
        for start,end in ((0,0),(2,1),(0,float('inf'))):
            with self.subTest(window=(start,end)):
                self.raw['speech'][0].update(window_start=start,window_end=end)
                view=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=units)
                self.assertIsNone(view['speech_timing'][0]['timing'])
        self.raw['speech'][0].update(unit_id=['invalid'],window_start=0,window_end=1)
        view=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=units)
        self.assertIsNone(view['speech_timing'][0]['timing'])

    def test_same_shot_overlap_reverse_and_containment_have_no_timing(self):
        units={u['id']:u for u in self.b['story_units']}
        seed=copy.deepcopy(self.raw['speech'][0]);length=len(units['u1']['text'])
        for windows,valid in [([(0,1),(.5,.9)],False), ([(1,2),(0,.5)],False),
                              ([(0,2),(.5,1)],False), ([(0,1),(1,2)],True)]:
            with self.subTest(windows=windows):
                self.raw['speech']=[dict(seed,start=a,end=b,window_start=wa,window_end=wb)
                    for (a,b),(wa,wb) in zip([(0,4),(4,length)],windows)]
                view=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=units)
                self.assertIsNotNone(view['speech_timing'][0]['timing'])
                if valid:self.assertIsNotNone(view['speech_timing'][1]['timing'])
                else:self.assertIsNone(view['speech_timing'][1]['timing'])

    def test_invalid_prior_source_or_window_does_not_poison_later_timing(self):
        seed=copy.deepcopy(self.raw['speech'][0])
        for defect in ('span','unknown','type','episode','window'):
            with self.subTest(defect=defect):
                units={u['id']:copy.deepcopy(u) for u in self.b['story_units']}
                first=dict(seed,start=0,end=4,window_start=0,window_end=2)
                if defect=='span':first['end']=999
                elif defect=='unknown':first['unit_id']='unknown'
                elif defect=='type':units['u1']['type']='action'
                elif defect=='episode':units['u1']['episode']='02'
                else:first['window_end']=3
                units['other']={'id':'other','episode':'01','type':'dialogue','speaker':'a','text':'One two.'}
                second=dict(seed,unit_id='other',start=0,end=8,window_start=.1,window_end=.8)
                self.raw['speech']=[first,second]
                view=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=units)
                self.assertIsNone(view['speech_timing'][0]['timing'])
                self.assertIsNotNone(view['speech_timing'][1]['timing'])

    def test_uncountable_valid_window_still_occupies_time_and_invalid_window_does_not_move_tail(self):
        units={u['id']:copy.deepcopy(u) for u in self.b['story_units']}
        units['u1']['text']='——'
        units['other']={'id':'other','episode':'01','type':'dialogue','speaker':'b','text':'One two.'}
        seed=copy.deepcopy(self.raw['speech'][0])
        self.raw['speech']=[dict(seed,start=0,end=2,window_start=0,window_end=1.5),
            dict(seed,unit_id='other',start=0,end=4,window_start=.5,window_end=1),
            dict(seed,unit_id='other',start=4,end=8,window_start=1.5,window_end=2.3)]
        view=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=units)
        self.assertIsNone(view['speech_timing'][0]['timing'])
        self.assertIsNone(view['speech_timing'][1]['timing'])
        self.assertIsNotNone(view['speech_timing'][2]['timing'])

    def test_preparation_preserves_strict_window_type_and_float_bounds(self):
        units={u['id']:u for u in self.b['story_units']}
        class FloatSubclass(float):pass
        for wa,wb in ((0,2.4+.5e-7),(-.5e-7,1),(1,1),(FloatSubclass(0),1)):
            with self.subTest(window=(wa,wb)):
                self.raw['speech'][0].update(window_start=wa,window_end=wb)
                view=draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,units=units)
                self.assertIsNone(view['speech_timing'][0]['timing'])

    def add_reference(self, identity, name, code):
        self.n[identity]={'name':name}
        self.items[identity]={'id':identity,'entity_id':identity,'kind':'character','code':code,
                              'selection':'pending','file':None}

    def test_inherited_gaze_is_resolved_before_writer_advances_without_auto_context(self):
        self.add_reference('c','Cora','Image1009')
        self.scene['initial_state']['a']['gaze']='望向Cora'
        before=copy.deepcopy((self.raw,self.scene['initial_state']))
        with self.assertRaises(VisualReferenceError) as caught:self.prepare()
        self.assertEqual(caught.exception.name,'Cora')
        self.assertEqual(caught.exception.where,'s1/preparation:picture')
        self.assertEqual((self.raw,self.scene['initial_state']),before)
        self.raw['context_resource_ids']=['c']
        view=self.prepare()
        self.assertIn('望向Image1009',view['visual_preview']['picture'])
        self.assertEqual(view['visible_ids'],['a'])
        self.assertEqual(view['visibility']['offscreen_ids'],['b'])
        self.assertEqual(view['state_facts']['end']['a']['gaze'],'望向Cora')

    def test_preparation_resolves_only_actual_final_visual_fields(self):
        self.add_reference('c','Cora','Image1009')
        for field in ('picture','lens/framing','camera','state_usage.actor'):
            with self.subTest(field=field):
                raw=copy.deepcopy(self.raw)
                if field=='picture':raw['picture']='Ana看向Cora'
                elif field=='lens/framing':raw['photography']['composition']=['Ana面部，Cora画外']
                elif field=='camera':raw['photography'].update(body='pan',direction='由门侧摇向Cora方向')
                else:raw['state_usage']={'actor':'仅身份，Cora位于画外'}
                before=copy.deepcopy(raw)
                with self.assertRaises(VisualReferenceError) as caught:
                    draft.prepare_shot(raw,self.scene['initial_state'],self.n,self.items,self.scene)
                self.assertEqual(caught.exception.where,'s1/preparation:'+field)
                self.assertEqual(raw,before)
                raw['context_resource_ids']=['c']
                view=draft.prepare_shot(raw,self.scene['initial_state'],self.n,self.items,self.scene)
                self.assertIn('Image1009',view['visual_preview'][field])

    def test_start_and_end_targets_both_need_explicit_current_scope(self):
        self.add_reference('c','Cora','Image1009')
        self.add_reference('e','Eva','Image1010')
        self.scene['initial_state']['a']['gaze']='望向Cora'
        self.raw['changes']['a']['gaze']='望向Eva'
        self.raw['context_resource_ids']=['c']
        with self.assertRaises(VisualReferenceError) as caught:self.prepare()
        self.assertEqual(caught.exception.where,'s1/preparation:continuity.end_state')
        self.assertEqual(caught.exception.name,'Eva')
        self.raw['context_resource_ids'].append('e')
        view=self.prepare()
        self.assertIn('Image1009',view['visual_preview']['picture'])
        self.assertIn('Image1010',view['visual_preview']['continuity.end_state'])

    def test_legal_voice_direction_does_not_require_visual_listener_binding(self):
        self.add_reference('c','Cora','Image1009')
        self.raw['speech'][0]['performance']='仅Cora听见的内心声，轻声但坚定'
        view=self.prepare()
        self.assertEqual(view['speech'],self.raw['speech'])
        self.assertEqual(view['context_resource_ids'],[])
        self.raw['speech'][0]['performance']='看向@unknown低声说'
        with self.assertRaisesRegex(VisualReferenceError,'UNRESOLVED_VISUAL_PLACEHOLDER'):self.prepare()

    def test_temporary_partial_pending_and_ambiguous_references_keep_existing_scope(self):
        self.raw['picture']='Ana回应Beto'
        self.raw['visibility']['partial_ids']=['a']
        self.raw['visibility']['mouth_visible_ids']=[]
        view=self.prepare()
        self.assertIn('Image1004回应imageA',view['visual_preview']['picture'])
        temporary=next(row for row in view['bindings'] if row.get('entity_id')=='b')
        self.assertEqual((temporary['name'],temporary['code'],temporary['file']),('Beto','imageA',None))
        self.assertEqual(temporary['selection'],'文字描述，无独立文件')
        self.assertEqual(view['visibility']['partial_ids'],['a'])
        self.items['actor'].update(file=None,selection='pending')
        self.assertIn('Image1004',self.prepare()['visual_preview']['picture'])
        self.items['second']=dict(self.items['actor'],id='second',code='Image1011')
        self.raw['context_resource_ids']=['second']
        with self.assertRaisesRegex(VisualReferenceError,'AMBIGUOUS'):self.prepare()

    def test_literal_is_prepared_once_and_foreign_event_still_rejects(self):
        raw=self.scene['events'][1]['shots'][0]
        units={u['id']:u for u in self.b['story_units']}
        current=self.prepare()['state_facts']['end']
        view=draft.prepare_shot(raw,current,self.n,self.items,self.scene,units=units)
        self.assertIn('Confirmo, Ana.',view['visual_preview']['picture'])
        self.assertEqual(view['visual_preview']['picture'].count('Confirmo, Ana.'),1)
        result=draft.compose(self.p,self.r,self.b,self.n,self.plan)
        self.assertEqual(result['segments'][0]['shots'][1]['picture'],view['picture'])
        raw['picture']='屏幕写着“Hola, Ana';raw['source_literal_spans']=[]
        with self.assertRaisesRegex(ValueError,'VISUAL_LITERAL_BOUNDARY_REQUIRED'):
            draft.prepare_shot(raw,current,self.n,self.items,self.scene,units=units)
        raw['picture']='手机在手';raw['source_literal_spans']=[dict(unit_id='u1',start=0,end=3,label='屏幕')]
        with self.assertRaisesRegex(ValueError,'DRAFT_LITERAL_SOURCE_SPAN'):
            draft.compose(self.p,self.r,self.b,self.n,self.plan)

    def test_actual_writer_snippet_missing_dependency_never_advances_current(self):
        self.add_reference('c','Cora','Image1009')
        self.scene['initial_state']['a']['gaze']='看向Cora'
        template=(Path(__file__).resolve().parents[1]/'assets/write-plan.md').read_text(encoding='utf-8')
        code=next(block.split('```',1)[0] for block in template.split('```python\n')[1:]
                  if block.startswith('from first_draft import prepare_shot\n'))
        current=copy.deepcopy(self.scene['initial_state'])
        scope=dict(raw=self.raw,row=self.raw,current=current,names=self.n,items=self.items,scene=self.scene,previous_camera=None,
                   units={u['id']:u for u in self.b['story_units']},batch=self.b,event={'unit_ids':['u1'],'shots':[]},
                   project=self.p,project_path=Path('current-project.json'),resources=self.r)
        with self.assertRaises(VisualReferenceError),contextlib.redirect_stdout(io.StringIO()):
            exec(compile(code,'actual write-plan snippet','exec'),scope)
        self.assertIs(scope['current'],current)
        self.assertEqual(current,self.scene['initial_state'])

    def test_explicit_other_person_gaze_update_closes_expired_target_activity(self):
        self.raw['picture']='Ana合上文件夹，抬眼看Beto。'
        self.scene['initial_state']['b'].update(gaze='看着正在读的Ana',hands='双手空着')
        stale=self.prepare()
        self.assertEqual(stale['state_facts']['end']['b']['gaze'],'看着正在读的Ana')
        self.raw['changes']['b']={'gaze':'看向Ana'}
        corrected=self.prepare()
        self.assertEqual(corrected['state_facts']['end']['b']['gaze'],'看向Ana')
        self.assertEqual(corrected['state_facts']['end']['b']['hands'],'双手空着')
        self.assertEqual(corrected['visible_ids'],self.raw['visible_ids'])
        self.assertNotIn('reviews',corrected)


if __name__=='__main__':unittest.main()
