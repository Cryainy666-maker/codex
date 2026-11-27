"""Synthetic rendered speech/lip-sync controls; actual audio remains unverified."""
import copy
import tempfile
import unittest
from pathlib import Path
from test_workflow167 import fixed_fixture, w
from test_first_draft import inputs
import test_source_text_tail as support


class PartialDialogue167Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-lips-')
        self.f = fixed_fixture(Path(self.tmp.name) / 'task')
        self.seg = self.f.b['segments'][1]
        self.shot = self.seg['shots'][0]

    def tearDown(self):
        self.tmp.cleanup()

    def first(self):
        self.f.p['_path'] = str(self.f.pp)
        return w.render_segment(self.f.p, self.f.r, self.f.b, self.seg).split('分镜01', 1)[1].split('分镜02', 1)[0]

    def test_partial_speaker_keeps_source_voice_and_words_without_muting(self):
        self.shot['visibility']['partial_ids'] = ['ines']
        self.shot['visibility']['mouth_visible_ids'] = []
        old = copy.deepcopy(self.shot['speech'])
        text = self.first()
        self.assertIn('现场对白', text)
        self.assertIn('Esa no es mi firma.', text)
        self.assertIn('口部在画外的真实发言者不补口型、不因切镜停声', text)
        self.assertNotIn('画内人物不说话', text)
        self.assertEqual(self.shot['speech'], old)

    def test_visible_speaker_and_partial_second_speaker_are_not_mutually_muted(self):
        source_sp = copy.deepcopy(self.f.b['segments'][0]['shots'][0]['speech'][0])
        unit = next(u for u in self.f.b['story_units'] if u['id'] == source_sp['unit_id'])
        unit['type'] = 'dialogue'
        source_sp.update(start=0, end=len(unit['text']))
        self.shot['speech'].append(source_sp)
        self.shot['visible_ids'] = ['ines', 'narrator']
        self.shot['visibility'].update(partial_ids=['narrator'], mouth_visible_ids=['ines'])
        text = self.first()
        self.assertIn('仅Image1001对口型', text)
        self.assertIn('Esa no es mi firma.', text)
        self.assertIn('La puerta no se abrió.', text)
        self.assertIn('对白按对白栏连续发声', text)
        self.assertNotIn('其余画内人物不说话', text)

    def test_fully_offscreen_speech_retains_original_mode(self):
        unit = next(u for u in self.f.b['story_units'] if u['id'] == self.shot['speech'][0]['unit_id'])
        unit['type'] = 'offscreen'
        self.shot['visible_ids'] = []
        self.shot['visibility'] = {'partial_ids': [], 'offscreen_ids': ['ines'], 'mouth_visible_ids': []}
        text = self.first()
        self.assertIn('画外现场对白', text)
        self.assertIn('Esa no es mi firma.', text)
        self.assertNotIn('仅Image1001对口型', text)

    def test_narration_inner_voice_keep_rules_and_no_speech_does_not_forbid_actions(self):
        self.seg = self.f.b['segments'][0]
        unit = next(u for u in self.f.b['story_units'] if u['id'] == self.seg['shots'][0]['speech'][0]['unit_id'])
        for mode in ('vo', 'os'):
            unit['type'] = mode
            text = self.first()
            self.assertIn(w.narration_mouth(self.f.p)[1:-1], text)
            self.assertNotIn('全部原声源按对白栏', text)
        self.seg = self.f.b['segments'][1]
        self.seg['shots'][0]['speech'] = []
        self.assertIn('画内人物与动物不说台词、不做台词口型', self.first())
        self.assertNotIn('不张嘴',self.first())

    def test_sourced_nonverbal_actions_survive_without_inventing_speech(self):
        self.shot['speech']=[]
        for picture in ('Image1001笑出声，身体随笑声轻颤。','Image1001叹一口气。','Image1001嘴保持闭合，安静看门。'):
            self.shot['picture']=picture
            before=copy.deepcopy((self.f.b['story_units'],self.shot))
            text=self.first()
            self.assertIn(picture,text)
            self.assertNotIn('不张嘴',text)
            self.assertIn('不做台词口型',text)
            self.assertEqual((self.f.b['story_units'],self.shot),before)

    def test_animal_call_keeps_action_without_new_audio_or_dialogue(self):
        self.shot['speech']=[]
        animal=next(r for r in self.f.r['items'] if r['id']=='r1')
        animal['kind']='animal'
        self.shot['picture']='Image1001发出低沉兽鸣，抬头看向门。'
        before=copy.deepcopy(self.f.r['voice_routes'])
        text=self.first()
        self.assertIn(self.shot['picture'],text)
        self.assertNotIn('不张嘴',text)
        self.assertNotIn('现场对白',text)
        self.assertEqual(self.f.r['voice_routes'],before)

    def test_legacy_no_speech_rule_remains_byte_compatible(self):
        self.f.p['workflow_contract_version']='1.6.5-a';self.shot['speech']=[]
        self.assertIn('画内人物不说话、不张嘴、不对口型',self.first())

    def test_legacy_contract_render_stays_unchanged_for_partial_dialogue(self):
        self.f.p['workflow_contract_version'] = '1.6.5-a'
        self.shot['visibility'].update(partial_ids=['ines'], mouth_visible_ids=[])
        text = self.first()
        self.assertIn('画内人物不说话、不张嘴、不对口型', text)
        self.assertNotIn('全部原声源按对白栏', text)


class DialogueNaturalActions(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.scene=self.plan['scenes'][0]
        self.raw=self.scene['events'][0]['shots'][0]
        self.b['story_units']=self.b['story_units'][:1]
        self.scene['source_ids']=['u1']
        self.scene['events']=self.scene['events'][:1]
        self.b['story_units'][0].update(type='offscreen',speaker='b')
        self.r['voice_routes'][0]['entity_id']='b'
        self.scene['initial_state']['a'].update(space='Ana坐在桌旁。',hands='右手持勺，左手在碗边。')
        self.raw.update(picture='Ana低头用勺吃饭，没有朝门外的说话者转头。',changes={},action_phases=[],
                        purpose='画外原话继续，观众看见进食',action_seconds=1.2,sfx='无')
        self.raw['photography']['composition']=['Ana用餐的面部与碗，Beto在画外']

    def render(self):
        return support.SourceTextTailTests().render(self.p,self.r,self.b,self.n,self.plan)

    def test_offscreen_live_speech_does_not_force_visible_eater_mouth_closed(self):
        _,body=self.render()
        self.assertIn('Image1004低头用勺吃饭',body)
        self.assertIn('画外现场对白',body)
        self.assertNotIn('画内可见嘴部保持闭合',body)
        self.assertIn('自然非语言动作与发声按本镜设计执行',body)
        self.assertIn('口部在画外的真实发言者不补口型、不因切镜停声',body)

    def test_visible_speaker_remains_only_lip_sync_owner_beside_eating_listener(self):
        self.b['story_units'][0]['type']='dialogue'
        self.raw['visible_ids']=['a','b']
        self.raw['visibility']={'partial_ids':[],'offscreen_ids':[],'mouth_visible_ids':['a','b']}
        self.raw['photography']['composition']=['Beto说话的脸与Ana用餐同框']
        _,body=self.render()
        self.assertIn('仅imageA对口型',body)
        self.assertNotIn('其余画内可见嘴部保持闭合',body)
        self.assertIn('非发言者不说台词',body)

    def test_partial_second_real_speaker_is_not_forbidden_as_a_nonvisible_mouth(self):
        self.b['story_units'][0].update(type='dialogue',text='Sí.')
        other={'id':'u3','episode':'01','type':'offscreen','speaker':'a','text':'Come.'}
        self.b['story_units'].insert(1,other)
        self.scene['source_ids']=['u1','u3']
        self.scene['events'][0]['unit_ids']=['u1','u3']
        self.r['voice_routes'].append(dict(self.r['voice_routes'][0],id='v2',entity_id='a',code='Audio1002'))
        first=self.raw['speech'][0]
        first.update(start=0,end=3,window_start=0,window_end=0.7)
        self.raw['speech'].append(dict(first,unit_id='u3',start=0,end=5,window_start=0.8,window_end=1.5,voice_id='v2'))
        self.raw['visible_ids']=['a','b']
        self.raw['visibility']={'partial_ids':['a'],'offscreen_ids':[],'mouth_visible_ids':['b']}
        self.raw['photography']['composition']=['Beto的脸和Ana握勺的手，Ana口部在画外']
        _,body=self.render()
        self.assertIn('仅imageA对口型',body)
        self.assertIn('对白按对白栏连续发声',body)
        self.assertNotIn('其余画内人物不说台词',body)
        self.assertIn('Come.',body)

    def test_vo_os_natural_action_policy_does_not_become_live_dialogue(self):
        for mode in ('vo','os'):
            with self.subTest(mode=mode):
                self.b['story_units'][0]['type']=mode
                _,body=self.render()
                self.assertIn(w.narration_mouth(self.p)[1:-1],body)
                # Shared natural-action policy belongs in the copied header; inspect the actual shot mode.
                first=body.split('分镜01',1)[1].split('分镜02',1)[0]
                self.assertIn('对白：无',first)
                self.assertNotIn('（现场对白；',first)
                self.assertNotIn('（画外现场对白；',first)
                self.assertIn('Sí. Estoy aquí.',first)
                self.assertNotIn('全部原声源按对白栏',body)



if __name__ == '__main__':
    unittest.main()
