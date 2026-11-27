"""Existing-shot packing controls; no cadence, geometry or media acceptance."""
import copy
import unittest

from test_first_draft import inputs, d


def example():
    units, before, after = {}, [], []
    def complete(label):
        units[label] = {'id':label,'type':'vo','speaker':'a','text':'A complete statement.'}
        return {'duration':2.4,'marker':label,'speech':[{'unit_id':label,'start':0,'end':21}]}
    for i in range(5):
        before.append(complete('before'+str(i)))
        after.append(complete('after'+str(i)))
    full = 'I remember exactly what you once told me.'
    units['cross'] = {'id':'cross','type':'vo','speaker':'a','text':full}
    points = [0,full.index('exactly'),full.index('you'),len(full)]
    cross = [{'duration':2.4,'marker':'cross'+str(i),
              'speech':[{'unit_id':'cross','start':points[i],'end':points[i+1]}]} for i in range(3)]
    def event(shots, scope):
        return {'episode':'01','seconds':sum(s['duration'] for s in shots),'shots':shots,
                'source_ids':list(units),'global_scene':scope,'constraints':scope+' constraint',
                'sound':scope+' sound','empty_space':scope+' empty'}
    return units, before, cross, after, event


class OversizedPackingTests(unittest.TestCase):
    def test_one_long_event_can_use_existing_complete_sentence_shot_boundaries(self):
        units, before, cross, after, event = example()
        events = [event(before+cross+after,'A')]
        original = copy.deepcopy(events)
        groups = d._pack_events(events,units,30)
        self.assertEqual(len(groups),2)
        self.assertTrue(all(sum(e['seconds'] for e in group)<=30 for group in groups))
        self.assertEqual([s for group in groups for e in group for s in e['shots']], events[0]['shots'])
        self.assertEqual(events,original)

    def test_small_cross_scene_sentence_does_not_drag_unrelated_complete_speech_into_atom(self):
        units, before, cross, after, event = example()
        events = [event(before+cross[:1],'A'),event(cross[1:]+after,'B')]
        self.assertTrue(all(e['seconds']<=30 for e in events))
        groups = d._pack_events(events,units,30)
        self.assertEqual(len(groups),2)
        contexts = d.boundary_speech_context({'story_units':list(units.values()),'segments':[
            {'id':str(i),'episode':'01','shots':[s for e in group for s in e['shots']]}
            for i,group in enumerate(groups)]})
        self.assertFalse(any(c['status'] in ('mid_word_split','mid_sentence_split') for c in contexts.values()))
        self.assertEqual([s['marker'] for s in groups[0][-1]['shots']], ['after3'])

    def test_legal_coarse_event_packing_is_preserved_instead_of_always_flattened(self):
        units, before, cross, after, event = example()
        # All sources here finish a sentence; old event-first layout is19.2+12, not28.8+2.4.
        shots = before+after+before[:3]
        events = [event(shots[:4],'A'),event(shots[4:8],'B'),event(shots[8:],'C')]
        groups = d._pack_events(events,units,30)
        self.assertEqual(groups,[events[:2],events[2:]])
        self.assertIs(groups[0][0],events[0])

    def test_full_chain_speech_is_preserved_across_whole_silent_events(self):
        units, before, cross, after, event = example()
        silent = [{'duration':2.4,'marker':'silent'+str(i),'speech':[]} for i in range(11)]
        events = [event(cross[:1],'A'),event(silent,'B'),event(cross[1:],'C')]
        original = copy.deepcopy(events)
        with self.assertRaisesRegex(ValueError,'SENTENCE_ATOM_EXCEEDS_SEGMENT.*existing_shot_chain_seconds'):
            d._pack_events(events,units,30)
        self.assertEqual(events,original)

    def test_scope_ranges_keep_A_B_A_and_actual_fragment_lengths(self):
        units, before, cross, after, event = example()
        events = [event(before+cross[:1],'A'),event(cross[1:2],'B'),event(cross[2:]+after,'A')]
        groups = d._pack_events(events,units,30)
        self.assertEqual(d._range_text(groups[0],'global_scene'),
                         '镜01—06：A；镜07：B；镜08—12：A')
        self.assertEqual(d._range_text(groups[0],'sound'),
                         '镜01—06：A sound；镜07：B sound；镜08—12：A sound')

    def test_new_episode_is_not_joined_to_prior_episode_voice(self):
        units, before, cross, after, event = example()
        a = event(before+cross+after,'A')
        b = copy.deepcopy(a); b['episode']='02'
        groups = d._pack_events([a,b],units,30)
        self.assertEqual(len(groups),4)
        self.assertTrue(all(len({e['episode'] for e in group})==1 for group in groups))

    def test_one_unsplittable_shot_is_not_cut_or_clamped(self):
        units, before, cross, after, event = example()
        events = [event(before[:1],'A')]
        with self.assertRaisesRegex(ValueError,'SENTENCE_ATOM_EXCEEDS_SEGMENT'):
            d._pack_events(events,units,2)
        self.assertEqual(events[0]['shots'][0]['duration'],2.4)

    def test_native_compose_accepts_large_event_but_keeps_state_source_and_pending_reviews(self):
        p,r,b,n,plan = inputs()
        p['config']['segment_max']=3
        scene=plan['scenes'][0]
        raw = [shot for event in scene['events'] for shot in event['shots']]
        scene['events']=[{'unit_ids':['u1','u2'],'shots':raw}]
        plan['input_sha256']=d.input_subject(p,r,b,n)
        original=copy.deepcopy((p,r,b,n,plan))
        result=d.compose(p,r,b,n,plan)
        self.assertEqual(len(result['segments']),2)
        self.assertEqual(result['segments'][1]['shots'][0]['continuity']['from'],'EP01_A/shot01')
        self.assertIn('已关门',result['segments'][1]['shots'][0]['space'])
        self.assertEqual(result['segments'][0]['shots'][0]['speech'],raw[0]['speech'])
        self.assertEqual(result['appearances']['status'],'pending')
        self.assertEqual(result['reviews'],{})
        self.assertEqual((p,r,b,n,plan),original)

    def test_new_segment_boundary_does_not_fake_camera_cut_or_waive_chain_cap(self):
        for duration,segment,allowed in ((1.5,2,True),(2.4,3,False)):
            p,r,b,n,plan=inputs()
            p['config'].update(segment_max=segment,camera_policy={'max_seconds':3})
            first,second=[event['shots'][0] for event in plan['scenes'][0]['events']]
            second['photography']=copy.deepcopy(first['photography'])
            second['photography']['relation']='continue'
            second['size']=first['size']
            first['duration']=second['duration']=duration
            first['action_seconds']=second['action_seconds']=1.2
            first['speech'][0].update(window_start=0,window_end=duration)
            plan['scenes'][0]['events']=[{'unit_ids':['u1','u2'],'shots':[first,second]}]
            plan['input_sha256']=d.input_subject(p,r,b,n)
            if allowed:
                result=d.compose(p,r,b,n,plan)
                a,c=[s['shots'][0] for s in result['segments']]
                self.assertEqual(a['photography']['unit_id'],c['photography']['unit_id'])
                self.assertEqual(c['photography']['relation'],'continue')
                self.assertIsNone(result['segments'][1]['continuation']['edit_plan']['first_cut_target'])
            else:
                with self.assertRaisesRegex(ValueError,'CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
                    d.compose(p,r,b,n,plan)


if __name__=='__main__':
    unittest.main()
