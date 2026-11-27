"""The real accepted-plan and window prefixes must retain voice timing capacity."""
import copy
import unittest
from test_first_draft import inputs
import first_draft as d
from production_contract import planned_speech_chain_timing


class PrepareSpeechPrefix(unittest.TestCase):
    def words(self):
        p, r, b, names, plan = inputs()
        scene = plan['scenes'][0]
        b['story_units'][0]['text'] = 'Hola allí.'
        first, second = [copy.deepcopy(e['shots'][0]) for e in scene['events']]
        for i, raw in enumerate((first, second)):
            raw.update(duration=.1, action_ids=[], action_phases=[], changes={}, sfx='无', source_literal_spans=[],
                       picture='Image1004保持当前姿态，按原句连续发声。')
            raw.pop('action_seconds', None)
            raw['speech'] = [dict(first['speech'][0], unit_id='u1', start=0 if i == 0 else 5,
                                 end=5 if i == 0 else 10, window_start=0, window_end=.1,
                                 performance='坚定清楚，连续说同一句')]
        return p, r, b, names, plan, scene, first, second

    def test_actual_accepted_plan_projection_retains_duration(self):
        p, r, b, names, plan, scene, first, second = self.words()
        scene['events'] = [{'unit_ids': ['u1'], 'shots': [first]}]
        prefix = d.accepted_prefix_from_plan(plan, 0, 0)
        result = planned_speech_chain_timing({'story_units': b['story_units'],
            'segments': [{'id': 'S', 'shots': prefix + [second]}]})
        self.assertEqual(prefix[0]['duration'], .1)
        self.assertEqual(result['chains'][0]['timing']['attention']['code'], 'SPEECH_RATE_SUSPICIOUS')

    def test_actual_prepare_window_uses_previous_accepted_shot_duration(self):
        p, r, b, names, plan, scene, first, second = self.words()
        event = {'unit_ids': ['u1'], 'shots': []}
        pending = d.prepare_window([first, second], copy.deepcopy(scene['initial_state']), names, scene,
            previous_camera=None, previous_graphic_frame=None, event=event, batch=b, project=p, root=d.Path(p['_path']).parent,
            resources=r, accepted_prefix=[], construction_contract=plan['construction_contract'])
        chains = pending['views'][1]['speech_chain_timing']['chains']
        self.assertTrue(any((row.get('timing') or {}).get('attention', {}).get('code') == 'SPEECH_RATE_SUSPICIOUS' for row in chains))


if __name__ == '__main__':
    unittest.main()
