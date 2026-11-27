import copy
import unittest
from pathlib import Path
from test_first_draft import inputs, d


class RepeatAttention(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = copy.deepcopy(self.scene['events'][0]['shots'][0])
        self.units = {u['id']: u for u in self.b['story_units']}
        self.items = d.planning_items(self.r)[0]
        self.prior = {'scene_id': self.scene['id'], 'source_ids': ['u1'],
                      'picture': '医护取出纱布，绕行者迈步', 'sfx': '三人脚步与纱布包装声', 'action_ids': [], 'speech': []}
        self.raw['picture'] = '医护画外持纱布等待，绕行者继续走'
        self.raw['sfx'] = self.prior['sfx']

    def view(self, prefix=None, event=None):
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, self.items, self.scene,
            units=self.units, project=self.p, accepted_prefix=[self.prior] if prefix is None else prefix,
            **({'event': event, 'previous_camera': None} if event is not None else {}))

    def test_components_need_review_without_changing_sound(self):
        before = copy.deepcopy(self.raw)
        context = self.view(event={'unit_ids': ['u1', 'u2'], 'shots': []})['sound_context']
        note = context['repeat_event_attention']
        self.assertEqual(note['previous']['picture'], self.prior['picture'])
        self.assertEqual(note['previous']['source_ids'], ['u1'])
        self.assertEqual(note['current']['picture'], self.raw['picture'])
        self.assertEqual(note['current']['source_ids'], ['u1', 'u2'])
        self.assertIn('逐项', note['instruction'])
        self.assertEqual(self.raw, before)

    def test_same_sound_can_continue_or_trigger_again(self):
        for picture, sfx in [('风仍持续', '风声'), ('第二次敲门', '敲门声')]:
            self.raw['picture'] = picture; self.raw['sfx'] = sfx
            prior = dict(self.prior, sfx=sfx)
            result = self.view([prior])['sound_context']
            self.assertIn('repeat_event_attention', result)
            self.assertEqual(result['sfx'], sfx)
            self.assertNotIn('errors', result)

    def test_empty_none_and_distinct_do_not_warn(self):
        for sfx in ('', '无', '不同音效'):
            self.raw['sfx'] = sfx
            if sfx == '':
                # Empty sfx is rejected by the existing input contract before projection.
                with self.assertRaisesRegex(ValueError, 'DRAFT_SHOT_TEXT_REQUIRED'): self.view()
            else:
                self.assertNotIn('repeat_event_attention', self.view()['sound_context'])

    def test_restore_actual_prefix_and_window_fingerprint(self):
        first = self.scene['events'][0]['shots'][0]
        first['sfx'] = self.raw['sfx']; first['picture'] = self.prior['picture']
        prefix = d.accepted_prefix_from_plan(self.plan, 0, 0)
        event = dict(unit_ids=list(self.scene['source_ids']), shots=[])
        kwargs = dict(project=self.p, root=Path('synthetic-repeat-window').resolve(), resources=self.r,
            batch=self.b, event=event, previous_camera=None, previous_graphic_frame=None, accepted_prefix=prefix)
        before = d.prepare_window([self.raw], self.scene['initial_state'], self.n, self.scene, **kwargs)
        self.assertIn('repeat_event_attention', before['views'][0]['sound_context'])
        self.assertEqual(before['views'][0]['sound_context']['repeat_event_attention']['previous']['source_ids'], prefix[-1]['source_ids'])
        changed = copy.deepcopy(self.raw); changed['picture'] += '，停步'
        after = d.prepare_window([changed], self.scene['initial_state'], self.n, self.scene, **kwargs)
        self.assertNotEqual(before['subject_sha256'], after['subject_sha256'])
        self.assertEqual(before['shots'][0]['sfx'], after['shots'][0]['sfx'])

    def test_actual_event_prefix_survives_segment_boundary(self):
        self.p['config']['segment_max'] = 3
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        events = self.scene['events']
        events[0]['shots'][0]['sfx'] = events[1]['shots'][0]['sfx'] = '脚步持续'
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        self.assertEqual(len(result['segments']), 2)
        prefix = d.accepted_prefix_from_plan(self.plan, 0, 0)
        self.raw = copy.deepcopy(events[1]['shots'][0])
        event = dict(unit_ids=events[1]['unit_ids'], shots=[])
        first = d.prepare_shot(events[0]['shots'][0], self.scene['initial_state'], self.n, self.items, self.scene,
            units=self.units, project=self.p, event={'unit_ids': ['u1'], 'shots': []}, previous_camera=None, accepted_prefix=[])
        next_view = d.prepare_shot(self.raw, first['state_facts']['end'], self.n, self.items, self.scene,
            units=self.units, project=self.p, event=event, previous_camera=first['camera_context'], accepted_prefix=prefix)
        note = next_view['sound_context']['repeat_event_attention']
        self.assertEqual(note['previous']['source_ids'], ['u1'])
        self.assertEqual(note['current']['source_ids'], ['u2'])
        self.assertEqual(note['previous']['picture'], events[0]['shots'][0]['picture'])
        self.assertEqual(note['current']['picture'], events[1]['shots'][0]['picture'])
        self.assertEqual([s['shots'][0]['sfx'] for s in result['segments']], ['脚步持续', '脚步持续'])
