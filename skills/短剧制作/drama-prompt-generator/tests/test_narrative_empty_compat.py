"""Synthetic source/caller regressions; no human or media approval is implied."""
import copy
from pathlib import Path
import tempfile
import unittest

from test_workflow import Fixture, w
from test_first_draft import inputs
import first_draft as draft
import sound_decisions as sd
import workflow_contract as wc


class SourceIndexCompatibilityTests(unittest.TestCase):
    def test_titles_follow_project_normalization_and_real_source_changes_still_reject(self):
        with tempfile.TemporaryDirectory(prefix='source-index-compat-') as folder:
            f = Fixture(Path(folder)/'fixture')
            f.raw[0]['title_es'] = 'Un título real del guion sintético'
            w.write(f.script, f.raw)
            f.p['sources']['script'] = w.ref(f.script, f.pp.parent)
            from synthetic_intake import rebind_changed
            rebind_changed(f.p, f.pp.parent)
            f.p['config']['sound_decision_contract'] = {'protocol':sd.PROTOCOL,'scope':{'type':'task'}}
            for version in ('1.6.5-a','1.6.7-a'):
                with self.subTest(version=version):
                    f.p['workflow_contract_version'] = version
                    f.b['story_units'] = w.normalize_script(f.raw, f.names, w.fixed_export.enabled(f.p))
                    f.save()
                    ctx = sd.context(w, f.pp)
                    self.assertEqual(len(ctx['source']['units']), 4)
                    self.assertNotIn('ADOPTED_SCRIPT_INDEX_CHANGED', f.errors())
                    self.assertTrue(draft.run(w,f.pp)['input_sha256'])
                    self.assertEqual(w._annotation_adopted_sources(f.p,f.names,f.pp.parent),
                                     {u['id']:[u] for u in f.b['story_units']})
                    f.read(); f.b['story_units'][0]['text'] += ' falsificado'; f.save()
                    with self.assertRaisesRegex(ValueError, 'SOUND_ADOPTED_SOURCE_INDEX_CHANGED'):
                        sd.context(w, f.pp)


class NarrativeEmptyTests(unittest.TestCase):
    def setUp(self):
        self.units = {'a': {'id':'a','episode':'01','type':'action','text':'La máquina se detiene.'},
                      'b': {'id':'b','episode':'02','type':'action','text':'La puerta se cierra.'},
                      'd': {'id':'d','episode':'01','type':'dialogue','text':'Estoy aquí.'},
                      'o': {'id':'o','episode':'01','type':'offscreen','text':'Estoy aquí.'},
                      'v': {'id':'v','episode':'01','type':'vo','text':'Cae la noche.'}}
        self.shot = {'visible_ids':[], 'action_ids':['a'], 'speech':[],
                     'duration':2, 'empty_purpose':'prop'}

    def functions(self, shot):
        return wc.empty_shot_function_errors(shot, shot['duration'], units=self.units, episode='01')

    def sequence(self, shot, previous):
        return wc.empty_shot_sequence_errors(shot, previous, units=self.units, episode='01',
                                             at_opening=False, establishing_count=0)

    def test_real_source_action_is_not_a_pure_prop_or_transition_empty(self):
        for tag in (None, 'prop', 'transition', 'establishing'):
            with self.subTest(tag=tag):
                shot = dict(self.shot, empty_purpose=tag)
                self.assertEqual(self.functions(shot), [])
                self.assertEqual(self.sequence(shot, shot), [])
                self.assertTrue(wc.shot_duration_allowed(shot, self.units, 1.2, 3))

    def test_unknown_wrong_type_wrong_episode_and_context_only_do_not_exempt(self):
        cases = [dict(self.shot, action_ids=ids) for ids in (['unknown'],['b'],['d'],['a','unknown'],[{}])]
        cases += [dict(self.shot, action_ids=[],source_context_ids=['a'])]
        for shot in cases:
            with self.subTest(shot=shot):
                self.assertTrue(wc.functional_empty_shot(shot, self.units, episode='01'))

    def test_actual_onsite_speech_is_narrative_but_vo_is_not(self):
        for uid in ('d','o','v','unknown'):
            with self.subTest(uid=uid):
                shot = dict(self.shot, action_ids=[],speech=[{'unit_id':uid}])
                self.assertEqual(not wc.functional_empty_shot(shot, self.units, episode='01'), uid in ('d','o'))

    def test_pure_empty_caps_and_consecutive_pair_still_block(self):
        pure = dict(self.shot, action_ids=[])
        self.assertEqual(self.functions(pure), [])
        pure['duration'] = 1.2
        self.assertEqual(self.functions(pure), [])
        self.assertIn('CONSECUTIVE_EMPTY_SHOTS', self.sequence(pure, pure))
        self.assertEqual(self.sequence(pure, self.shot), [])
        self.assertEqual(self.sequence(self.shot, pure), [])

    def test_narrative_is_still_bound_by_normal_minimum_maximum(self):
        self.assertTrue(wc.shot_duration_allowed(dict(self.shot,duration=.8), self.units,1.2,3))
        for duration in (3.1,True,float('nan')):
            with self.subTest(duration=duration):
                self.assertFalse(wc.shot_duration_allowed(dict(self.shot,duration=duration), self.units,1.2,3))

    def test_cross_episode_predecessor_uses_its_own_source_episode(self):
        pure=dict(self.shot,action_ids=[],empty_purpose='transition',duration=1.2)
        self.assertEqual(wc.empty_shot_sequence_errors(pure,self.shot,units=self.units,episode='02',
            previous_episode='01',at_opening=True,establishing_count=0),[])
        self.assertIn('CONSECUTIVE_EMPTY_SHOTS',wc.empty_shot_sequence_errors(pure,pure,
            units=self.units,episode='02',previous_episode='01',at_opening=True,establishing_count=0))

    def test_native_checker_uses_real_units_not_only_the_visible_list(self):
        with tempfile.TemporaryDirectory(prefix='native-narrative-empty-') as folder:
            f = Fixture(Path(folder)/'fixture')
            sh = f.b['segments'][0]['shots'][0]
            sh.update(visible_ids=[],resource_ids=['r2'],empty_purpose='transition')
            f.save()
            codes = f.errors()
            self.assertNotIn('EMPTY_SHOT_FUNCTION_OR_DURATION', codes)
            sh['action_ids'] = ['unknown']; f.save()
            self.assertNotIn('EMPTY_SHOT_FUNCTION_OR_DURATION', f.errors())

    def test_prepare_and_construct_keep_source_bindings_for_consecutive_narrative(self):
        p,r,b,n,plan = inputs(); scene=plan['scenes'][0]
        scene['empty_space']='无人室内，门与设备保持在原位。'
        b['story_units'][0].update(type='action',speaker='',text='Una chispa cruza la sala.')
        b['story_units'][1].update(text='El equipo emite una alerta.')
        for i,event in enumerate(scene['events']):
            sh=event['shots'][0]
            sh.update(visible_ids=[],visibility={'partial_ids':[],'offscreen_ids':[],'mouth_visible_ids':[]},
                      resource_ids=[],action_ids=['u'+str(i+1)],speech=[],changes={},action_phases=[],
                      action_seconds=1.5,empty_purpose='prop',picture='已有火花穿过无人房间。' if i==0 else '已有设备故障并发出一次警报。')
            sh.pop('source_literal_spans',None)
            sh['photography']['composition']=['无人房间和火花'] if i==0 else ['设备已有故障部位']
            sh['transition']=('开篇：已有火花穿过无人房间。' if i==0 else
                              '接火花穿过的无人房间，切至设备故障警报的声源。')
        units={u['id']:u for u in b['story_units']}
        prepared=draft.prepare_shot(scene['events'][0]['shots'][0],scene['initial_state'],n,
            {x['id']:x for x in r['items']},scene,units=units,project=p)
        self.assertEqual(prepared['visible_ids'],[])
        plan['input_sha256']=draft.input_subject(p,r,b,n)
        result=draft.compose(p,r,b,n,plan)
        shots=[sh for seg in result['segments'] for sh in seg['shots']]
        self.assertEqual([sh['action_ids'] for sh in shots],[['u1'],['u2']])
        self.assertEqual([sh['visible_ids'] for sh in shots],[[],[]])


if __name__=='__main__': unittest.main()
