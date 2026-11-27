"""Preserve existing gaze field meaning; do not infer an eye action or target."""
import copy
import unittest

from test_first_draft import inputs
import first_draft as d


class GazeProjection(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.scene=self.plan['scenes'][0]
        self.items={r['id']:r for r in self.r['items']}

    def project(self,value,extra=None):
        state={'a':dict(extra or {},gaze=value)}
        before=copy.deepcopy(state)
        text=d._state_text(state,['a'],('space','hands','state','gaze'),self.n,self.items)
        self.assertEqual(state,before)
        return text

    def test_bare_target_keeps_its_actual_field_relationship(self):
        self.assertEqual(self.project('Beto'),'Ana视线：Beto')
        self.assertNotEqual(self.project('Beto'),'Ana：Beto')

    def test_negative_closed_eyes_direction_and_full_clause_remain_verbatim(self):
        for value in ('门外','未看向Beto','双眼闭合，暂不注视任何人','Ana低看桌面，回避Beto'):
            with self.subTest(value=value):
                self.assertEqual(self.project(value),'Ana视线：'+value)

    def test_same_literal_in_other_state_field_does_not_swallow_gaze(self):
        self.assertEqual(self.project('门前',{'space':'门前'}),'Ana：门前；Ana视线：门前')

    def test_cleared_or_absent_gaze_adds_nothing(self):
        self.assertEqual(self.project(None,{'space':'门前'}),'Ana：门前')
        self.assertEqual(d._state_text({'a':{'hands':'右手持手机'}},['a'],('hands','gaze'),self.n,self.items),
                         'Ana：右手持手机')

    def test_ordinary_owned_state_clauses_keep_original_projection(self):
        state={'a':{'space':'Ana站在门内','hands':'右手持手机','state':'右手持手机'}}
        self.assertEqual(d._state_text(state,['a'],('space','hands','state'),self.n,self.items),
                         'Ana站在门内；Ana：右手持手机')

    def test_prepare_and_compose_share_tag_and_leave_typed_value_and_speech_unchanged(self):
        self.scene['initial_state']['a']['gaze']='Beto'
        raw=self.scene['events'][0]['shots'][0]
        before=copy.deepcopy((self.b,self.n,self.plan))
        view=d.prepare_shot(raw,self.scene['initial_state'],self.n,self.items,self.scene,
            units={u['id']:u for u in self.b['story_units']})
        for field in ('picture','continuity.end_state','continuation.state'):
            self.assertIn('Image1004视线：imageA',view['visual_preview'][field])
        self.assertEqual(view['state_facts']['end']['a']['gaze'],'Beto')
        self.plan['input_sha256']=d.input_subject(self.p,self.r,self.b,self.n)
        result=d.compose(self.p,self.r,self.b,self.n,self.plan)
        first=result['segments'][0]['shots'][0]
        self.assertIn('Ana视线：Beto',first['picture'])
        self.assertIn('Ana视线：Beto',first['continuity']['end_state'])
        self.assertEqual(first['speech'],raw['speech'])
        self.assertEqual(self.b,before[0]);self.assertEqual(self.n,before[1])


if __name__=='__main__':unittest.main()
