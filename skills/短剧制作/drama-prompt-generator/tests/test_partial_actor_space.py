"""A cropped person remains a person; exact stale empty-space assertion only."""
import copy
import unittest
from unittest.mock import patch

from test_first_draft import inputs
import first_draft as d
import text_contract as tc


class PartialActorSpace(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.batch=d.compose(self.p,self.r,self.b,self.n,self.plan)
        self.shot=self.batch['segments'][0]['shots'][1]
        self.shot['space']='仅环境或实物入镜'

    def codes(self,project=None):
        return {r['code'] for r in tc.findings(project or self.p,self.r,self.batch,self.n)}

    def test_actual_a9_partial_hand_contradiction_is_an_error(self):
        self.assertEqual(self.shot['visibility']['partial_ids'],['a'])
        self.assertEqual(self.shot['visibility']['mouth_visible_ids'],[])
        rows=[r for r in tc.findings(self.p,self.r,self.batch,self.n) if r['code']=='EMPTY_SPACE_WITH_VISIBLE_PERSON']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['level'],'error')
        self.assertTrue(rows[0]['where'].endswith('/shot02'))

    def test_whitespace_or_terminal_mark_does_not_hide_exact_assertion(self):
        for text in (' 仅环境或实物入镜。 ','仅环境或实物入镜.','仅环境或实物入镜！'):
            with self.subTest(text=text):
                self.shot['space']=text
                self.assertIn('EMPTY_SPACE_WITH_VISIBLE_PERSON',self.codes())

    def test_legal_partial_noface_and_literals_are_not_empty_frame_claims(self):
        for text in ('Image1004站在门内，面部在画外。','只见手部，身体仍在门内。',
                     '不是仅环境或实物入镜。','“仅环境或实物入镜”是牌上原字。',
                     '仅环境或实物入镜之前，Image1004仍站在门内。'):
            with self.subTest(text=text):
                self.shot['space']=text
                self.assertNotIn('EMPTY_SPACE_WITH_VISIBLE_PERSON',self.codes())

    def test_actual_empty_and_legacy_keep_original_contract(self):
        self.shot['visible_ids']=[]
        self.assertNotIn('EMPTY_SPACE_WITH_VISIBLE_PERSON',self.codes())
        self.shot['visible_ids']=['a']
        self.assertNotIn('EMPTY_SPACE_WITH_VISIBLE_PERSON',self.codes(dict(self.p,workflow_contract_version='1.6.5-a')))
        self.assertFalse(any(r['code']=='EMPTY_SPACE_WITH_VISIBLE_PERSON'
                             for r in tc.frame_visibility_findings(self.r,self.shot,self.n)))

    def test_prepare_still_derives_real_body_start_for_hand_crop(self):
        scene=self.plan['scenes'][0];raw=scene['events'][1]['shots'][0]
        prepared=d.prepare_shot(raw,self.batch['segments'][0]['shots'][0]['state_facts']['end'],self.n,
                               {r['id']:r for r in self.r['items']},scene,
                               units={u['id']:u for u in self.b['story_units']})
        self.assertIn('已关门',prepared['visual_preview']['space'])
        self.assertNotEqual(prepared['visual_preview']['space'],'仅环境或实物入镜')

    def test_compose_uses_the_same_guard_without_mutating_inputs(self):
        original=d._state_text
        def stale(facts,ids,fields,names,items):
            return '仅环境或实物入镜' if ids and fields==('space',) else original(facts,ids,fields,names,items)
        before=copy.deepcopy((self.p,self.r,self.b,self.n,self.plan))
        with patch.object(d,'_state_text',stale):
            with self.assertRaisesRegex(ValueError,'EMPTY_SPACE_WITH_VISIBLE_PERSON'):
                d.compose(self.p,self.r,self.b,self.n,self.plan)
        self.assertEqual((self.p,self.r,self.b,self.n,self.plan),before)


if __name__=='__main__':unittest.main()
