"""Synthetic controls for real emitted state_usage; no media or content acceptance."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d, pw


class StateUsageEarlyTests(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()

    def raw(self):
        return self.plan['scenes'][0]['events'][0]['shots'][0]

    def rendered(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder)/'names.json').write_text(json.dumps(self.n,ensure_ascii=False),encoding='utf-8')
            self.p['_path']=str(Path(folder)/'project.json')
            self.p['sources']['names']={'path':'names.json'}
            self.p['config']['fixed_opening']='现代写实；9:16。'
            self.r['voice_routes'][0].update(code='Audio1001',resource_id=None)
            for item in self.r['items']:
                item.update(file=None,selection='candidate',state_id='source',version='synthetic',usage=[])
            self.plan['input_sha256']=d.input_subject(self.p,self.r,self.b,self.n)
            result=d.compose(self.p,self.r,self.b,self.n,self.plan)
            return '\n'.join(pw.render_segment(self.p,self.r,result,s) for s in result['segments'])

    def prepare(self, formal=False):
        scene=self.plan['scenes'][0]
        items,problems=d.planning_items(self.r)
        self.assertFalse(problems)
        kwargs={}
        if formal:
            kwargs=dict(event=dict(scene['events'][0],shots=[]),project=self.p,
                resources=self.r,units={u['id']:u for u in self.b['story_units']})
        return d.prepare_shot(self.raw(),scene['initial_state'],self.n,items,scene,**kwargs)

    def test_low_level_preview_refuses_emitted_work_note_without_mutation(self):
        for note in ('本人身份待核，只取服装。','审核记录：待验。',r'D:\private\check.json'):
            with self.subTest(note=note):
                self.raw()['state_usage']={'actor':note}
                before=copy.deepcopy((self.p,self.r,self.b,self.n,self.plan))
                with self.assertRaisesRegex(ValueError,r'DRAFT_INTERNAL_WORK_TEXT:state_usage.actor'):
                    self.prepare()
                self.assertEqual(before,(self.p,self.r,self.b,self.n,self.plan))

    def test_formal_prepare_uses_same_guard(self):
        self.raw()['state_usage']={'actor':'本人身份待核，仅取白衣。'}
        with self.assertRaisesRegex(ValueError,r'DRAFT_INTERNAL_WORK_TEXT:state_usage.actor'):
            self.prepare(formal=True)

    def test_compose_internal_prepare_without_event_cannot_bypass(self):
        self.raw()['state_usage']={'actor':'本人身份待核，仅取白衣。'}
        before=copy.deepcopy(self.plan)
        with self.assertRaisesRegex(ValueError,r'DRAFT_INTERNAL_WORK_TEXT:state_usage.actor'):
            d.compose(self.p,self.r,self.b,self.n,self.plan)
        self.assertEqual(before,self.plan)

    def test_physical_usage_and_protected_literal_stay_legal(self):
        for note in ('只取本人身份与白衣，手部过程按本镜。','纸面原文：“待核”；只取纸面形制。'):
            with self.subTest(note=note):
                self.raw()['state_usage']={'actor':note}
                self.prepare()
                self.prepare(formal=True)
                result=d.compose(self.p,self.r,self.b,self.n,self.plan)
                self.assertEqual(result['segments'][0]['shots'][0]['state_usage']['actor'],note)
                self.assertIn(note,self.rendered())

    def test_nonopening_purpose_not_emitted_does_not_gain_a_work_note_gate(self):
        self.plan['scenes'][0]['events'][1]['shots'][0]['purpose']='审核记录：待核，仅内部目的。'
        result=d.compose(self.p,self.r,self.b,self.n,self.plan)
        self.assertEqual(result['segments'][0]['shots'][1]['purpose'],'审核记录：待核，仅内部目的。')
        self.assertNotIn('审核记录：待核，仅内部目的。',self.rendered())


if __name__=='__main__':
    unittest.main()
