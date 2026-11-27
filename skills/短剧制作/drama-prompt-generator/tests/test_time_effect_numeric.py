"""Synthetic text-only regression for time-effect numbers and the public compiler."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_first_draft import inputs
from test_workflow import Fixture, w
from test_presentation104 import current_fixture
import first_draft as draft
import column_contract as columns
import fixed_export
from workflow_contract import action_budget_error


class TimeEffectNumeric(unittest.TestCase):
    def setUp(self):
        self.project, self.resources, self.batch, self.names, self.plan = inputs()
        self.raw = self.plan['scenes'][0]['events'][0]['shots'][0]

    def prepare(self):
        scene = self.plan['scenes'][0]
        return draft.prepare_shot(self.raw, scene['initial_state'], self.names,
            {r['id']: r for r in self.resources['items']}, scene,
            units={u['id']: u for u in self.batch['story_units']},
            event=scene['events'][0], previous_camera=None, project=self.project)

    def test_precision_and_normal_prepare_compose(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'names.json').write_text(json.dumps(self.names, ensure_ascii=False), encoding='utf8')
            self.project['_path'] = str(Path(folder, 'project.json'))
            self.project['sources']['names'] = {'path': 'names.json'}
            self.project['config'].update(fixed_opening='现代写实；9:16。')
            self.resources['voice_routes'][0].update(code='Audio1001', description='年轻女性，中声区', resource_id=None)
            for item in self.resources['items']:
                item.update(file=None, selection='candidate', state_id='source', version='synthetic', usage=[])
            for effect, expected in [
                ({'kind':'speed', 'rate':1.23456789, 'sound':'preserve_original'}, '画面按1.23456789x变速'),
                ({'kind':'speed', 'rate':2.0, 'sound':'preserve_original'}, '画面按2x变速'),
                ({'kind':'freeze', 'frame_at':0.123456789, 'hold_seconds':0.123456789, 'sound':'preserve_original'}, '本镜0.123456789秒画面定格0.123456789秒'),
                ({'kind':'freeze', 'frame_at':0, 'hold_seconds':0.2, 'sound':'preserve_original'}, '本镜0秒画面定格0.2秒')]:
                with self.subTest(effect=effect):
                    self.raw['photography']['time_effect'] = effect
                    self.assertEqual(self.prepare()['photography']['time_effect'], effect)
                    self.plan['input_sha256'] = draft.input_subject(self.project, self.resources, self.batch, self.names)
                    output = draft.compose(self.project, self.resources, self.batch, self.names, self.plan)
                    text = w.render_segment(self.project, self.resources, output, output['segments'][0])
                    self.assertIn(expected, text)
                    self.assertEqual(len([line for line in text.splitlines() if line.startswith(('衔接：','转场：','镜头：','运镜：','场景与站位：','画面：','音效：','旁白：','对白：'))]), 9 * len(output['segments'][0]['shots']))

    def test_invalid_numeric_values_and_budget_do_not_raise(self):
        for kind, field in [('speed','rate'), ('freeze','frame_at'), ('freeze','hold_seconds'), ('step_printing','step_frames')]:
            for value in [10**400, float('nan'), float('inf'), -float('inf'), True, -1]:
                effect = {'kind':kind, 'sound':'preserve_original'}
                effect.update({'rate':2} if kind == 'speed' else {'frame_at':0, 'hold_seconds':0.2} if kind == 'freeze' else {'step_frames':2})
                effect[field] = value
                self.raw['photography']['time_effect'] = effect
                with self.subTest(kind=kind, field=field, value=str(value)[:20]):
                    self.assertIn('COLUMN_TIME_EFFECT_INVALID', columns._motion_errors(dict(self.raw, motion='fixed')))
                    with self.assertRaises(ValueError): self.prepare()
        for field in ('rate', 'hold_seconds'):
            effect = {'kind':'speed', 'rate':0, 'sound':'preserve_original'} if field == 'rate' else {'kind':'freeze', 'frame_at':0, 'hold_seconds':0, 'sound':'preserve_original'}
            self.raw['photography']['time_effect'] = effect
            with self.assertRaises(ValueError): self.prepare()
        for effect in [{'kind':'speed','rate':10**400}, {'kind':'speed','rate':5e-324}, {'kind':'freeze','frame_at':10**400,'hold_seconds':1}, {'kind':'freeze','frame_at':0,'hold_seconds':10**400}]:
            shot = {'duration':3, 'action_ids':['a'], 'action_seconds':2, 'photography':{'time_effect':effect}}
            self.assertEqual(action_budget_error(shot), 'ACTION_TIME_OVERFLOW_NO_CLAMP')

    def test_public_html_uses_same_nine_column_text(self):
        with tempfile.TemporaryDirectory() as folder, patch('test_workflow.png', return_value=b'SYNTHETIC TEXT PLACEHOLDER'), patch.object(Fixture, 'wav', lambda self, path, seconds: path.write_bytes(b'SYNTHETIC TEXT PLACEHOLDER')):
            fixture = Fixture(Path(folder) / 'task')
            current_fixture(fixture)
            fixture.b['segments'][0]['shots'][0]['photography']['time_effect'] = {'kind':'speed', 'rate':1.23456789, 'sound':'preserve_original'}
            fixture.b['segments'][0]['shots'][0]['action_seconds'] = 1
            w.save_task(fixture.pp, fixture.p, fixture.rp, fixture.r, fixture.bp, fixture.b)
            rendered = w.render_segment(dict(fixture.p, _path=str(fixture.pp)), fixture.r, fixture.b, fixture.b['segments'][0])
            html = w.compile_export(fixture.pp)['00_提示词.html']['text']
            parsed = fixed_export._HTML(); parsed.feed(html)
            self.assertEqual(parsed.pre['prompt-EP01_A'], rendered)
            self.assertIn('画面按1.23456789x变速', rendered)


if __name__ == '__main__': unittest.main()
