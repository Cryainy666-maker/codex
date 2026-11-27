"""Finite generation contracts; no semantic, media or stable-first certification."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs
from test_source_graphic import graphic_inputs
import first_draft as draft
import prompt_workflow as api
from production_contract import boundary_speech_context


class SourceSoundPackingTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()

    def compose(self):
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        return draft.compose(self.p, self.r, self.b, self.n, self.plan)

    def render(self, batch):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-sound-') as folder:
            root = Path(folder)
            api.write(root/'names.json', self.n)
            self.p['_path'] = str(root/'project.json')
            self.p['sources']['names'] = {'path': 'names.json'}
            self.p['config']['fixed_opening'] = '现代写实；9:16。'
            return api.render_segment(self.p, self.r, batch, batch['segments'][0])

    def split_scene(self, different_environment=False):
        first = self.plan['scenes'][0]
        second = copy.deepcopy(first)
        first['events'] = first['events'][:1]
        first['source_ids'] = ['u1']
        second.update(id='source-ellipsis', reset=True, source_ids=['u2'],
                      basis='源动作明确桌前查看，省略从门边走到桌前。')
        second['events'] = second['events'][1:]
        second['initial_state'] = draft.project_state(first['initial_state'],
            first['events'][0]['shots'][0]['changes'], set(self.n)|{r['id'] for r in self.r['items']})['end']
        second['initial_state']['a'].update(space='门边桌前站定，面向桌面', hands='左手持手机，右手空着')
        self.b['story_units'][1]['text'] = 'At the desk, Ana reads the screen: Confirmo, Ana.'
        shot = second['events'][0]['shots'][0]
        shot['source_literal_spans'][0].update(start=self.b['story_units'][1]['text'].index('Confirmo'),
                                              end=len(self.b['story_units'][1]['text']))
        shot['transition'] = '有源省时，切到桌前已经站定的当下'
        second['soundscape'] = '桌前近声，窗外风声保持远处。'
        if different_environment:
            self.r['items'].append({'id':'hall','code':'Scene2008','kind':'scene','name':'本剧走廊','entity_id':'hall'})
            second['environment'].update(resource_id='hall', basis='当前源桌前位于相邻走廊。')
            second['description'] = '走廊窄窗透入白昼冷光。'
        self.plan['scenes'].append(second)
        return first, second

    def test_language_is_current_config_at_actual_render_and_legacy_stays_literal(self):
        self.p['config']['language'] = '西班牙本土西语'
        result = self.compose()
        original_sound = result['segments'][0]['sound']
        self.assertNotIn('西班牙', original_sound)
        body = self.render(result)
        self.assertIn('实际发声声片：西班牙本土西语', body)
        self.assertIn(original_sound, body)
        self.p['config']['language'] = 'American English'
        self.assertIn('实际发声声片：American English', self.render(result))
        self.assertNotIn('西班牙本土西语', self.render(result))
        legacy = copy.deepcopy(result)
        legacy.pop('construction_contract')
        old = self.render(legacy)
        self.p['config']['language'] = '西班牙本土西语'
        self.assertEqual(old, self.render(legacy))

    def test_old_sound_source_and_missing_construction_are_not_silently_migrated(self):
        scene = self.plan['scenes'][0]
        scene['sound'] = '国际化中性西班牙语；本人声线。'
        with self.assertRaisesRegex(ValueError, 'LEGACY_SOUND_REQUIRES_MIGRATION'):
            self.compose()
        scene.pop('sound')
        self.plan.pop('construction_contract')
        with self.assertRaisesRegex(ValueError, 'CONSTRUCTION_CONTRACT_REQUIRED'):
            self.compose()

    def test_speaking_needs_language_but_missing_audio_does_not_block_text(self):
        for value in ('', ' ', None, [], 3):
            with self.subTest(value=value):
                self.p['config']['language'] = value
                with self.assertRaisesRegex(ValueError, 'SPOKEN_LANGUAGE_REQUIRED'):
                    draft.context(self.p, self.r, self.b, self.n)
                with self.assertRaisesRegex(ValueError, 'SPOKEN_LANGUAGE_REQUIRED'):
                    self.compose()
        self.p['config']['language'] = 'English'
        self.assertTrue(self.compose()['segments'][0]['shots'][0]['speech'])
        self.assertIsNone(self.r['voice_routes'][0].get('resource_id'))

    def test_silent_graphic_without_language_and_nonverbal_physical_sound(self):
        p, r, b, n, plan = graphic_inputs()
        p['config'].pop('language', None)
        plan['input_sha256'] = draft.input_subject(p, r, b, n)
        self.assertEqual(draft.context(p, r, b, n)['construction_contract'], draft.CURRENT_CONSTRUCTION_CONTRACT)
        result = draft.compose(p, r, b, n, plan)
        self.assertEqual(api.segment_sound(p, result, result['segments'][0]), '无声')
        physical = {'construction_contract': draft.CONSTRUCTION_CONTRACT}
        seg = {'sound':'远处风声较轻。',
               'shots':[{'environment':{'kind':'scene'},'speech':[],'sfx':'叶片沙沙声'}]}
        self.assertEqual(api.segment_sound({}, physical, seg), seg['sound'])
        seg['shots'][0]['environment']['kind'] = 'source_graphic'
        with self.assertRaisesRegex(ValueError, 'SOURCE_GRAPHIC_MUST_BE_SILENT'):
            api.segment_sound({}, physical, seg)

    def test_picture_only_nonword_vocal_has_sound_scope_without_new_speech(self):
        for source, picture in (
                ('Ana soltó una risa breve.', 'Image1004发出一声短笑，随后闭合嘴唇。'),
                ('Ana suspiró.', 'Image1004叹出一口气，仍站在原处。'),
                ('Ana dejó escapar un gemido bajo.', 'Image1004发出低低的呻吟，眉心稍收紧。')):
            with self.subTest(source=source):
                self.p, self.r, self.b, self.n, self.plan = inputs()
                scene = self.plan['scenes'][0]
                self.b['story_units'] = [dict(id='u1', episode='01', type='action', speaker='', text=source)]
                scene.update(source_ids=['u1'], soundscape='')
                scene['events'] = scene['events'][:1]
                scene['initial_state']['a'] = dict(space='Image1004站在门内。', hands='双手空着垂在身侧。')
                raw = scene['events'][0]['shots'][0]
                raw.update(purpose='呈现当前源内本人无词表演', picture=picture, sfx='无',
                           changes={}, action_phases=[], action_seconds=1.2, action_ids=['u1'], speech=[])
                voices = copy.deepcopy(self.r['voice_routes'])
                source_units = copy.deepcopy(self.b['story_units'])
                result = self.compose()
                body = self.render(result)
                self.assertIn('声音：自然声音按本镜画面与音效执行。', body)
                self.assertIn(picture, body)
                self.assertIn('音效：无\n旁白：无\n对白：无', body)
                self.assertNotIn('不张嘴', body)
                self.assertNotIn('Audio', body)
                self.assertEqual(result['segments'][0]['shots'][0]['speech'], [])
                self.assertEqual(self.r['voice_routes'], voices)
                self.assertEqual(self.b['story_units'], source_units)

    def test_mixed_scene_empty_sound_range_keeps_picture_vocal_in_scope(self):
        first, second = self.split_scene()
        self.b['story_units'][0].update(type='action', speaker='',
                                       text='Ana cierra la puerta y suelta una risa breve.')
        raw = first['events'][0]['shots'][0]
        raw.update(speech=[], action_ids=['u1'], picture='Image1004合上木门，随后发出一声短笑。', sfx='门轻合')
        first['soundscape'] = ''
        second['soundscape'] = '远处树叶被风吹动。'
        result = self.compose()
        self.assertEqual(len(result['segments']), 1)
        body = self.render(result)
        self.assertIn('镜01：自然声音按本镜画面与音效执行', body)
        self.assertIn('镜02：远处树叶被风吹动。', body)
        self.assertIn('Image1004合上木门，随后发出一声短笑。', body)
        self.assertEqual(result['segments'][0]['shots'][0]['speech'], [])

    def test_same_environment_source_reset_does_not_force_a_generation_segment(self):
        _, second = self.split_scene()
        result = self.compose()
        self.assertEqual(len(result['segments']), 1)
        shot = result['segments'][0]['shots'][1]
        self.assertEqual(shot['state_facts']['start'], second['initial_state'])
        self.assertEqual(shot['continuity']['mode'], 'scene_change')
        self.assertEqual(shot['continuity']['from'], 'EP01_A/shot01')
        self.assertEqual(shot['photography']['relation'], 'cut')
        self.assertEqual(shot['state_reset']['kind'], 'scene_change')
        second['reset'] = False
        with self.assertRaisesRegex(ValueError, 'RESET_NEEDS_SOURCE'):
            self.compose()

    def test_distinct_scene_headers_and_soundscapes_keep_their_real_ranges(self):
        first, second = self.split_scene(different_environment=True)
        first['constraints'] = '只参考室内木门与窗光。'
        second['constraints'] = '只参考走廊窗光与固定陈设。'
        result = self.compose()
        seg = result['segments'][0]
        self.assertIn('镜01：Scene2007', seg['global_scene'])
        self.assertIn('镜02：Scene2008', seg['global_scene'])
        self.assertIn('镜01：只参考室内', seg['constraints'])
        self.assertIn('镜02：只参考走廊', seg['constraints'])
        self.assertIn(first['soundscape'], seg['sound'])
        self.assertIn(second['soundscape'], seg['sound'])

    def test_one_voice_sentence_crosses_actual_environment_without_reset_or_segment_split(self):
        full='I cross the doorway and stop by the window.'
        split=full.index('and')
        self.b['story_units']=[dict(self.b['story_units'][0],type='vo',text=full)]
        first=self.plan['scenes'][0]
        first.update(source_ids=['u1'],description='走廊木门通向室内。')
        first['initial_state']['a'].update(space='Image1004站在门外走廊',hands='双手空着')
        raw=copy.deepcopy(first['events'][0]['shots'][0])
        raw.update(size='中全景',purpose='看见越过门槛进入房间',
            picture='Image1004越过敞开的门槛，在门内停步。',sfx='无',
            changes={'a':{'space':'Image1004已站在室内入口'}},action_phases=[],action_seconds=1.8)
        raw['photography']['camera_pos']='走廊门外斜侧'
        raw['photography']['composition']=['Image1004跨过门槛的全身与敞门']
        raw['visibility']=dict(partial_ids=[],offscreen_ids=[],mouth_visible_ids=[])
        raw['speech']=[dict(raw['speech'][0],start=0,end=split,window_start=0,window_end=2.4)]
        first['events']=[{'unit_ids':['u1'],'shots':[raw]}]
        current=draft.prepare_shot(raw,first['initial_state'],self.n,
            {r['id']:r for r in self.r['items']},first,
            units={u['id']:u for u in self.b['story_units']})['state_facts']['end']
        self.r['items'].append(dict(id='inside',code='Scene2008',kind='scene',name='窗侧房间',entity_id='inside'))
        second=copy.deepcopy(first)
        second.update(id='inside-fragment',reset=False,initial_state=copy.deepcopy(current),
            environment=dict(kind='scene',resource_id='inside',basis='本句人物已跨门进入的房内'),
            description='窗边床与书架，日光进入。')
        last=copy.deepcopy(raw)
        last.update(size='近景',purpose='看见进房后在窗边停定',
            picture='Image1004走到窗边停住。',changes={'a':{'space':'Image1004站在窗边'}},
            speech=[dict(raw['speech'][0],start=split,end=len(full))])
        last['photography'].update(relation='cut',body='dolly_in',camera_pos='房内窗侧',
            camera_distance_m=1.8,lens_mm=70,composition=['Image1004在窗侧停住的上身'])
        second['events']=[{'unit_ids':['u1'],'shots':[last]}]
        self.plan['scenes']=[first,second]
        result=self.compose();seg=result['segments'][0]
        self.assertEqual(len(result['segments']),1)
        self.assertEqual([s['environment']['resource_id'] for s in seg['shots']],['room','inside'])
        self.assertEqual(seg['shots'][1]['state_facts']['start'],current)
        self.assertNotIn('state_reset',seg['shots'][1])
        self.assertEqual(''.join(full[s['start']:s['end']] for sh in seg['shots'] for s in sh['speech']),full)
        body=self.render(result)
        self.assertIn('镜01：Scene2007',body)
        self.assertIn('镜02：Scene2008',body)

    def test_reset_requires_real_cut_and_final_ids_drive_overrides(self):
        _, second = self.split_scene()
        shot = second['events'][0]['shots'][0]
        shot['photography']['relation'] = 'continue'
        with self.assertRaisesRegex(ValueError, 'RESET_REQUIRES_CUT'):
            self.compose()
        shot['photography']['relation'] = 'cut'
        self.plan['continuations'] = {'EP01_B': {'use':False,'reason':'原来场次段号不能盲搬。'}}
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_CONTINUATION_TARGET'):
            self.compose()
        self.p['config']['segment_max'] = 3
        result = self.compose()
        self.assertEqual([s['id'] for s in result['segments']], ['EP01_A','EP01_B'])
        self.assertEqual(result['segments'][1]['continuation']['edit_plan']['first_cut_target'], 'EP01_B/shot01')
        self.assertEqual(result['segments'][1]['shots'][0]['continuity']['from'], 'EP01_A/shot01')
        self.assertEqual([s['id'] for s in result['coarse_segments']], ['EP01_A','EP01_B'])
        self.assertEqual(result['appearances']['status'], 'pending')

    def test_actual_sound_context_changes_design_but_legacy_subject_is_unchanged(self):
        result = self.compose()
        seg = result['segments'][0]
        shot = seg['shots'][0]
        old = api.column_contract.design_subject(shot)
        context = api.segment_sound_context(self.p, result, seg)
        current = api.column_contract.design_subject(shot, sound_context=context)
        self.p['config']['language'] = 'American English'
        self.assertNotEqual(current, api.column_contract.design_subject(shot,
            sound_context=api.segment_sound_context(self.p, result, seg)))
        self.assertEqual(old, api.column_contract.design_subject(shot))
        result.pop('construction_contract')
        self.assertIsNone(api.segment_sound_context(self.p, result, seg))

    def test_sentence_atoms_cross_silent_events_without_splitting_or_clamping(self):
        full = 'I remember every word you once told me.'
        split = full.index('every')
        units = {'u':{'id':'u','text':full,'speaker':'a','type':'vo'}}
        def event(index, speech):
            return {'episode':'01','seconds':2.4,'source_ids':['u'],
                    'shots':[{'duration':2.4,'speech':speech}], 'scene':index}
        events = [event('room-a',[{'unit_id':'u','start':0,'end':split}]),
                  event('room-b',[]),
                  event('room-c',[{'unit_id':'u','start':split,'end':len(full)}])]
        before = copy.deepcopy(events)
        groups = draft._pack_events(events, units, 30)
        self.assertEqual(groups, [events])
        self.assertEqual(events, before)
        with self.assertRaisesRegex(ValueError, 'SENTENCE_ATOM_EXCEEDS_SEGMENT'):
            draft._pack_events(events, units, 6)
        self.assertEqual(events, before)

    def test_ambiguous_sentence_boundary_and_new_episode_keep_existing_policy(self):
        full = 'Dr. Perez returned.'
        units = {'u':{'id':'u','text':full,'speaker':'a','type':'vo'}}
        events = [{'episode':'01','seconds':2.4,'source_ids':['u'],
                   'shots':[{'speech':[{'unit_id':'u','start':a,'end':b}]}]}
                  for a,b in ((0,4),(4,len(full)))]
        groups = draft._pack_events(events, units, 3)
        self.assertEqual(len(groups), 2)
        contexts = boundary_speech_context({'story_units':list(units.values()),
            'segments':[{'id':str(i),'episode':'01','shots':g[0]['shots']} for i,g in enumerate(groups)]})
        self.assertEqual(contexts['1']['status'], 'needs_human_sentence_review')
        events[1]['episode'] = '02'
        self.assertEqual(len(draft._pack_events(events, units, 30)), 2)


if __name__ == '__main__':
    unittest.main()
