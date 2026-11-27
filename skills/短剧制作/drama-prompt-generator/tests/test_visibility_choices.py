"""Explicit writing choices, not natural-language mouth or media acceptance."""
import copy
import contextlib
import io
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from test_first_draft import inputs
import first_draft as draft


class VisibilityChoices(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.raw = self.plan['scenes'][0]['events'][0]['shots'][0]

    def test_shared_visibility_requires_each_actual_list_and_preserves_empty_crop_choices(self):
        for field in ('partial_ids', 'offscreen_ids', 'mouth_visible_ids'):
            for value in (None, 'a'):
                with self.subTest(field=field, value=value):
                    v = dict(self.raw['visibility'], **{field: value})
                    with self.assertRaisesRegex(ValueError, 'EXPLICIT_VISIBILITY'):
                        draft.prepare_visibility(['a'], v, self.n)
        v = {'partial_ids': ['a'], 'offscreen_ids': ['b'], 'mouth_visible_ids': []}
        self.assertEqual(draft.prepare_visibility(['a'], v, self.n), v)

    def test_same_structural_conflicts_remain_rejected_without_repair_or_new_people(self):
        for v in ({'partial_ids': ['b'], 'offscreen_ids': [], 'mouth_visible_ids': []},
                  {'partial_ids': [], 'offscreen_ids': ['a'], 'mouth_visible_ids': []},
                  {'partial_ids': [], 'offscreen_ids': ['b'], 'mouth_visible_ids': ['b']}):
            before = copy.deepcopy(v)
            with self.subTest(v=v), self.assertRaisesRegex(ValueError, 'DRAFT_VISIBILITY'):
                draft.prepare_visibility(['a'], v, self.n)
            self.assertEqual(v, before)

    def test_preparation_deep_copies_and_has_no_sound_mode_default(self):
        before = copy.deepcopy(self.raw['visibility'])
        chosen = draft.prepare_visibility(self.raw['visible_ids'], self.raw['visibility'], self.n)
        self.assertEqual(chosen, before)
        chosen['mouth_visible_ids'].clear()
        self.assertEqual(self.raw['visibility'], before)
        self.assertNotIn('speech', chosen)

    def test_actual_writer_helper_rejects_omission_but_keeps_explicit_empty_choice(self):
        template = (Path(__file__).resolve().parents[1] / 'assets/write-plan.md').read_text(encoding='utf-8')
        snippets = re.findall(r'```python\n(.*?)\n```', template, re.S)
        helper = next(s for s in snippets if 'def visibility_for_frame' in s)
        scope = {'names': self.n}
        exec(compile(helper, 'actual visibility writing helper', 'exec'), scope)
        choose = scope['visibility_for_frame']
        for kwargs in ({}, {'partial': [], 'offscreen': ['b']},
                       {'partial': [], 'offscreen': ['b'], 'mouth': None}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, 'EXPLICIT_VISIBILITY'):
                choose(['a'], **kwargs)
        self.assertEqual(choose(['a'], partial=['a'], offscreen=['b'], mouth=[]),
                         {'partial_ids': ['a'], 'offscreen_ids': ['b'], 'mouth_visible_ids': []})

    def test_compose_and_actual_writing_snippet_use_the_shared_preparation(self):
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        with patch.object(draft, 'prepare_visibility', wraps=draft.prepare_visibility) as shared:
            result = draft.compose(self.p, self.r, self.b, self.n, self.plan)
            self.assertEqual(shared.call_count, sum(len(s['shots']) for s in result['segments']))
        template = (Path(__file__).resolve().parents[1] / 'assets/write-plan.md').read_text(encoding='utf-8')
        snippet = next(s for s in re.findall(r'```python\n(.*?)\n```', template, re.S)
                       if 'from first_draft import prepare_shot' in s)
        scope = {'raw': copy.deepcopy(self.raw), 'row': copy.deepcopy(self.raw), 'current': copy.deepcopy(self.plan['scenes'][0]['initial_state']),
                 'names': self.n, 'items':{r['id']:r for r in self.r['items']},'previous_camera':None,
                 'scene':self.plan['scenes'][0],'units':{u['id']:u for u in self.b['story_units']},'batch':self.b,'event':{'unit_ids':['u1'],'shots':[]},
                 'project':self.p,'resources':self.r,'project_path':Path('current-project.json')}
        with contextlib.redirect_stdout(io.StringIO()) as output:
            exec(compile(snippet, 'actual writing selection preview', 'exec'), scope)
        self.assertIn('visibility', output.getvalue())
        self.assertIn('composition', output.getvalue())


if __name__ == '__main__':
    unittest.main()
