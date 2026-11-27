"""Synthetic first-draft handoff counterexamples, not actual media acceptance."""
import copy
import unittest
from test_first_draft import inputs
import first_draft as draft
import column_contract as columns
import production_contract as production
import text_contract
import workflow_contract as workflow


class GenerationHandoffTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]

    def compose(self):
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        return draft.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_missing_environment_basis_rejected_before_candidate(self):
        self.scene['environment'].pop('basis')
        with self.assertRaisesRegex(ValueError, 'ENVIRONMENT'):
            self.compose()

    def test_environment_unknown_fields_and_embedded_declaration_rejected(self):
        self.scene['environment']['made_up'] = 'not a contract field'
        with self.assertRaisesRegex(ValueError, 'ENVIRONMENT'):
            self.compose()
        self.scene['environment'].pop('made_up')
        self.scene['environment'].update(kind='embedded', resource_id='phone', label='照片内环境')
        with self.assertRaisesRegex(ValueError, 'ENVIRONMENT'):
            self.compose()

    def test_candidate_environment_keeps_pending_selection(self):
        self.r['items'][0]['selection'] = 'candidate'
        result = self.compose()
        shot = result['segments'][0]['shots'][0]
        self.assertEqual(self.r['items'][0]['selection'], 'candidate')
        items = {r['id']: r for r in self.r['items']}
        self.assertIn('COLUMN_ENVIRONMENT_NOT_ADOPTED', [x[0] for x in columns._environment_errors(shot, items)])

    def test_state_values_keep_each_structural_owner(self):
        self.scene['initial_state']['a']['hands'] = '双手空着'
        self.scene['initial_state']['b']['hands'] = '双手空着'
        raw = self.scene['events'][0]['shots'][0]
        raw['visible_ids'].append('b')
        raw['visibility']['offscreen_ids'] = []
        raw['photography']['composition'] = ['Image1004与imageA双人上半身，同框可辨两人双手']
        result = self.compose()
        state = result['segments'][0]['continuation']['state']
        self.assertIn('Ana：双手空着', state)
        self.assertIn('Beto：双手空着', state)
        self.assertEqual(state.count('双手空着'), 2)

    def test_existing_owner_code_is_not_repeated_and_other_person_is_not_owner(self):
        self.scene['initial_state']['a']['hands'] = 'Image1004右手持手机'
        self.assertNotIn('Ana：Image1004', self.compose()['segments'][0]['shots'][0]['picture'])
        self.scene['initial_state']['a']['hands'] = '接住Beto递来的手机'
        self.assertIn('Ana：接住Beto', self.compose()['segments'][0]['shots'][0]['picture'])

    def test_concrete_continuation_uses_actual_first_purpose(self):
        self.p['config']['segment_max'] = 3
        result = self.compose()
        self.assertEqual(len(result['segments']), 2)
        self.assertIn('回应门外访客', result['segments'][0]['continuation']['reason'])
        self.assertIn('查看原消息', result['segments'][1]['continuation']['reason'])
        self.assertNotEqual(result['segments'][0]['continuation']['reason'], result['segments'][1]['continuation']['reason'])

    def test_explicit_continuation_override_is_preserved(self):
        self.plan['continuations'] = {'EP01_A': {'use': False, 'reason': '开篇直接取门内答话，未指定尾帧。'}}
        self.assertEqual(self.compose()['segments'][0]['continuation']['reason'], '开篇直接取门内答话，未指定尾帧。')

    def test_internal_note_in_inherited_state_is_rejected(self):
        self.scene['initial_state']['a']['state'] = '左臂仍保护；候选图差异待核'
        with self.assertRaisesRegex(ValueError, 'INTERNAL_WORK_TEXT'):
            self.compose()

    def test_literal_pending_word_and_unrendered_purpose_are_not_scanned(self):
        self.scene['events'][1]['shots'][0]['purpose'] = '内部待核备注，只用于未进入段首的用途说明'
        self.scene['events'][1]['shots'][0]['picture'] = '屏幕原文：“待核”。'
        self.assertEqual(len(self.compose()['segments'][0]['shots']), 2)

    def test_same_string_object_cannot_hide_rendered_internal_note(self):
        shot=self.scene['events'][1]['shots'][0]
        shot['purpose']=shot['picture']='图像差异待核'
        with self.assertRaisesRegex(ValueError,'INTERNAL_WORK_TEXT'):
            self.compose()

    def test_rendered_fixed_opening_is_checked_without_scanning_source_speech(self):
        self.p['config']['fixed_opening']='审核记录待核'
        with self.assertRaisesRegex(ValueError,'INTERNAL_WORK_TEXT'):
            self.compose()
        self.p['config']['fixed_opening']='现代写实；9:16。'
        self.b['story_units'][0]['text']='待核。'
        self.scene['events'][0]['shots'][0]['speech'][0]['end']=3
        self.assertTrue(self.compose()['segments'])

    def test_compose_uses_shared_gap_rule_without_changing_authored_windows(self):
        first=self.scene['events'][0]['shots'][0]
        second=self.scene['events'][1]['shots'][0]
        first['speech'][0].update(end=3,window_end=2.32)
        second['speech']=[dict(first['speech'][0],start=3,end=len(self.b['story_units'][0]['text']),window_start=.08,window_end=2.4)]
        self.scene['events']=[{'unit_ids':['u1','u2'],'shots':[first,second]}]
        result=self.compose()
        self.assertEqual(result['segments'][0]['shots'][1]['speech'][0]['window_start'],.08)
        first['speech'][0]['end']=8;second['speech'][0]['start']=8
        with self.assertRaisesRegex(ValueError,'IN_SENTENCE_GAP'):
            self.compose()

    def test_generated_coarse_includes_offscreen_person(self):
        result = self.compose()
        self.assertIn('b', result['coarse_segments'][0]['people'])
        self.assertEqual(workflow.coarse_appearances(result), workflow.actual_appearances(result))
        self.assertEqual(result['appearances']['status'], 'pending')
        self.assertTrue(result['appearances']['entities'])

    def test_outside_scope_coarse_is_preserved_without_relabeling(self):
        self.b['story_units'].append({'id': 'outside', 'episode': '02', 'type': 'action', 'text': 'Otra escena.'})
        outside = {'id': 'source-scene-2', 'episode': '02', 'people': ['b'], 'basis': 'Synthetic outside-scope inventory'}
        self.b['coarse_segments'] = [copy.deepcopy(outside)]
        result = self.compose()
        self.assertEqual(result['coarse_segments'][0], outside)
        self.assertEqual(workflow.coarse_appearances(result)['b'], ['source-scene-2', 'EP01_A'])

    def test_conflicting_coarse_episode_rejected(self):
        self.b['story_units'].append({'id': 'outside', 'episode': '02', 'type': 'action', 'text': 'Otra escena.'})
        self.b['coarse_segments'] = [{'id': 'EP01_Z', 'episode': '02', 'people': ['b']}]
        with self.assertRaisesRegex(ValueError, 'COARSE'):
            self.compose()

    def test_legal_outside_coarse_identifier_is_accepted_but_review_stays_pending(self):
        self.b['story_units'].append({'id':'outside','episode':'02','type':'action','text':'Otra escena.'})
        self.b['coarse_segments']=[{'id':'unrendered-scene','episode':'02','people':['b']}]
        result=self.compose()
        self.assertEqual(result['appearances']['status'],'pending')
        result['appearances'].update(status='reviewed',reviewer='SYNTHETIC only',basis='SYNTHETIC full-source test',coverage='full_adopted_script')
        for row in result['appearances']['entities']:row['basis']='SYNTHETIC classification only'
        errors=[]
        workflow.validate_appearances(self.p,self.r,result,self.n,'draft',lambda *x:errors.append(x),lambda *x:None)
        self.assertFalse(errors)

    def test_unmanned_transition_segment_does_not_invent_people(self):
        self.b['story_units']=self.b['story_units'][:1]
        self.scene['source_ids']=['u1']
        first=self.scene['events'][0]
        empty=self.scene['events'][1]['shots'][0]
        empty.update(duration=.8,purpose='无人过渡，交代窗外夜色',picture='窗外夜色，无人入画。',
                     transition='接门内回应收声后的安静，切看窗外夜色。',
                     size='中全景',visible_ids=[],visibility={'partial_ids':[],'offscreen_ids':[],'mouth_visible_ids':[]},
                     resource_ids=[],speech=[],action_ids=[],action_phases=[],changes={},source_literal_spans=[],empty_purpose='transition')
        empty.pop('action_seconds')
        empty['photography'].update(composition=['窗外夜色'],camera_pos='窗侧',body='pan',direction='沿窗边向外摇')
        self.scene['events']=[first,{'unit_ids':['u1'],'shots':[empty]}]
        self.p['config']['segment_max']=2.4
        result=self.compose()
        self.assertEqual(result['coarse_segments'][1]['people'],[])
        self.assertEqual(len(result['segments']),2)

    def test_coarse_scope_episode_changes_subject_but_basis_does_not(self):
        self.b['coarse_segments'] = [{'id': 'scene', 'episode': '01', 'people': ['a'], 'basis': 'one'}]
        old = workflow.appearance_subject(self.p, self.b)
        self.b['coarse_segments'][0]['basis'] = 'two'
        self.assertEqual(old, workflow.appearance_subject(self.p, self.b))
        self.b['coarse_segments'][0]['episode'] = '02'
        self.assertNotEqual(old, workflow.appearance_subject(self.p, self.b))

    def test_no_coarse_rows_keep_legacy_appearance_subject(self):
        for rows in (None, []):
            with self.subTest(rows=rows):
                self.b['coarse_segments']=rows
                expected=workflow.hashed({'script':self.p.get('sources',{}).get('script'),
                    'names':self.p.get('sources',{}).get('names'),'scope':self.p.get('target_episodes'),
                    'appearances':workflow.coarse_appearances(self.b)})
                self.assertEqual(workflow.appearance_subject(self.p,self.b),expected)

    def test_changed_construction_dependencies_reject_stale_plan(self):
        for kind in ('coarse_people','coarse_episode','pauses','target','contract'):
            with self.subTest(kind=kind):
                p,r,b,n,plan=inputs()
                b['story_units'].append({'id':'outside','episode':'02','type':'action','text':'Otra escena.'})
                b['coarse_segments']=[{'id':'outside-scene','episode':'02','people':['a'],'basis':'SYNTHETIC'}]
                old=draft.input_subject(p,r,b,n)
                plan['input_sha256']=old
                if kind=='coarse_people':b['coarse_segments'][0]['people']=['b']
                elif kind=='coarse_episode':b['coarse_segments'][0]['episode']='01'
                elif kind=='pauses':b['speech_pauses']={'u1':'源句说明前短暂停顿，检查时复核'}
                elif kind=='target':p['target_episodes']=['01','02']
                else:p['workflow_contract_version']='1.6.6-a'
                self.assertNotEqual(draft.input_subject(p,r,b,n),old)
                before=copy.deepcopy((p,r,b,n,plan))
                with self.assertRaisesRegex(ValueError,'DRAFT_INPUT_CHANGED'):
                    draft.compose(p,r,b,n,plan)
                self.assertEqual((p,r,b,n,plan),before)

    def test_review_bookkeeping_does_not_invalidate_construction(self):
        old=draft.input_subject(self.p,self.r,self.b,self.n)
        self.plan['input_sha256']=old
        self.b['reviews']={'SYNTHETIC':{'status':'pending','basis':'changed annotation only'}}
        self.assertEqual(draft.input_subject(self.p,self.r,self.b,self.n),old)
        result=draft.compose(self.p,self.r,self.b,self.n,self.plan)
        self.assertEqual(result['reviews'],{})


class SpeechGapTests(unittest.TestCase):
    def batch(self, text, stop, pause=None):
        result = {'story_units': [{'id': 'u', 'episode': '01', 'type': 'dialogue', 'speaker': 'a', 'text': text}],
                  'segments': [{'id': 'EP01_A', 'episode': '01', 'shots': [
                      {'duration': 2, 'speech': [{'unit_id': 'u', 'start': 0, 'end': stop, 'window_start': 0, 'window_end': 1.92}]},
                      {'duration': 2, 'speech': [{'unit_id': 'u', 'start': stop, 'end': len(text), 'window_start': .08, 'window_end': 2}]}]}]}
        if pause is not None:
            result['speech_pauses'] = {'u': pause}
        return result

    def test_inner_sentence_gap_remains_error_but_sentence_gap_is_legal(self):
        errors = production.speech_gap_findings(self.batch('La infección ha afectado al sistema nervioso.', 24))
        self.assertIn('UNEXPLAINED_IN_SENTENCE_GAP', [x['code'] for x in errors])
        self.assertEqual(production.speech_gap_findings(self.batch('Sí. Estoy aquí.', 3)), [])

    def test_word_split_not_waived_by_pause_note(self):
        findings = production.speech_gap_findings(self.batch('Hola mundo.', 2, '停顿发生在词中并不合法'))
        self.assertTrue(any(x['level'] == 'error' for x in findings))

    def test_ambiguous_abbreviation_is_not_false_complete_or_error(self):
        for text,stop in [('Dr. Varela está aquí.',3),('Mrs. Jones arrived.',4),('Wait... come here.',7),('Value 3.14 remains.',8),('The U.S. supplier arrived.',8)]:
            with self.subTest(text=text):
                findings=production.speech_gap_findings(self.batch(text,stop))
                self.assertTrue(any(x['code']=='SPEECH_GAP_SENTENCE_REVIEW_REQUIRED' and x['level']=='warning' for x in findings))
                self.assertFalse(any(x['level']=='error' for x in findings))

    def test_continuous_speech_does_not_need_pause_record(self):
        b = self.batch('La infección ha afectado al sistema nervioso.', 24)
        a, z = b['segments'][0]['shots']; a['speech'][0]['window_end'] = 2; z['speech'][0]['window_start'] = 0
        self.assertEqual(production.speech_gap_findings(b), [])


class SpaceCueTests(unittest.TestCase):
    def test_hand_and_gaze_departure_do_not_imply_body_movement(self):
        for value in ('右手已离开桌面','视线离开纸页','右手放下书后离开箱口','他放下包',
                      '他的视线已从纸页离开','目光缓缓离开纸页','镜头缓缓离开门框'):
            with self.subTest(value=value):
                self.assertFalse(text_contract._state_change_cue({'picture':value}))

    def test_body_motion_still_reminded_with_hand_in_same_sentence(self):
        for value in ('他放下包后起身','他转身离开','手掌离开桌面，他起身离开房间','手持文件的他离开房间',
                      '手持文件的他已从桌边离开','视线离开纸页，他起身离开'):
            with self.subTest(value=value):
                self.assertTrue(text_contract._state_change_cue({'picture':value}))

    def test_camera_from_phrase_cannot_swallow_visible_body_departure(self):
        for actor in ('Ana','Image1004','安娜'):
            with self.subTest(actor=actor):
                self.assertTrue(text_contract._state_change_cue({'picture':'镜头从侧面拍到'+actor+'离开房间'}))
        for value in ('镜头从窗边缓缓离开门框','目光从看台离开','镜头从摄影机旁离开','视线从跟前的纸页离开',
                      '镜头从侧面拍到Ana右手离开桌面','镜头从侧面拍到Ana视线离开纸页','镜头从侧面拍到Ana静立',
                      '镜头从侧面拍到Ana没有离开','镜头从侧面拍到Ana准备离开','屏幕原文：“Ana离开房间”。'):
            with self.subTest(value=value):
                self.assertFalse(text_contract._state_change_cue({'picture':value}))


if __name__ == '__main__':
    unittest.main()
