"""Project-only work notes must not enter an actual copied visual opening."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs
from test_source_graphic import graphic_inputs
from test_workflow import Fixture, w
import first_draft as d
import text_contract as tc


LEAK = '现代西班牙，写实电影影像；9:16竖屏单画面。测试用设计，不改变原项目配置。'


class ConfigNoteGuard(unittest.TestCase):
    def test_context_alerts_and_formal_preparation_rejects_actual_work_note(self):
        p,r,b,n,plan=inputs()
        p['config']['fixed_opening']=LEAK
        context=d.context(p,r,b,n)
        self.assertIn('fixed_opening_attention',context['intake'])
        scene=plan['scenes'][0]
        raw=scene['events'][0]['shots'][0]
        items,_=d.planning_items(r)
        with self.assertRaisesRegex(ValueError,'DRAFT_INTERNAL_WORK_TEXT:fixed_opening'):
            d.prepare_shot(raw,scene['initial_state'],n,items,scene,
                           units={u['id']:u for u in b['story_units']},project=p)
        plan['input_sha256']=d.input_subject(p,r,b,n)
        with self.assertRaisesRegex(ValueError,'DRAFT_INTERNAL_WORK_TEXT:fixed_opening'):
            d.compose(p,r,b,n,plan)

    def test_final_real_check_catches_note_in_non_graphic_fixed_opening(self):
        with tempfile.TemporaryDirectory() as folder:
            f=Fixture(Path(folder)/'fixture')
            f.p['config']['fixed_opening']=LEAK
            f.save()
            report=w.check(f.pp,'draft')
            fields=[row['where'] for row in report['errors'] if row['code']=='INTERNAL_WORK_TEXT_IN_PROMPT']
            self.assertTrue(any(where.endswith(':fixed_opening') for where in fields),fields)

    def test_narrative_test_design_and_protected_literal_are_not_internal_work(self):
        for value,field in [('人物在工作室展示测试用设计图。','picture'),
                            ('桌面显示“不改变原项目配置”。','fixed_opening'),
                            ('原项目规划的建筑保持原样。','fixed_opening')]:
            with self.subTest(value=value):
                self.assertFalse(tc.internal_work_text(value,field=field))

    def test_independent_note_variants_and_story_configuration(self):
        cases=[('写实。仅用于本轮测试，不对原项目配置作任何改动。',True),
               ('写实。测试用设计，不改变 原项目配置。',True),
               ('程序员在工作室修改项目配置，另一人坚持不修改项目配置。',False),
               ('程序员坚持不修改原项目配置。',False),
               ('工作室墙上挂着仅供本次测试使用的设计图。',False),
               ('仅供本次测试使用的设计图挂在墙上。',False),
               ('不修改项目配置的程序员站在门口。',False),
               ('不修改项目配置，程序员坚持这一原则站在门口。',False),
               ('不修改项目配置；这是门口程序员坚持的原则。',False),
               ('仅供本次测试使用，不影响项目数据的演示机放在桌上。',False),
               ('项目配置保持不变。',False),
               ('本稿仅作内部演练，不会动正式工程的设置。',False),
               ('现代写实，项目配置保持不变。',True),
               ('现代写实。说明：不修改项目配置。',True),
               ('Modern Spain. For testing only; original project settings remain unchanged.',True)]
        with tempfile.TemporaryDirectory() as folder:
            f=Fixture(Path(folder)/'fixture')
            for value,blocked in cases:
                with self.subTest(value=value):
                    f.p['config']['fixed_opening']=value
                    f.save()
                    report=w.check(f.pp,'draft')
                    self.assertNotIn('INPUT_UNREADABLE_OR_SCHEMA_INVALID', {row['code'] for row in report['errors']})
                    fields=[row['where'] for row in report['errors'] if row['code']=='INTERNAL_WORK_TEXT_IN_PROMPT'
                            and row['where'].endswith(':fixed_opening')]
                    self.assertEqual(bool(fields),blocked,fields)
                    warnings=[row for row in report['warnings'] if row['code']=='FIXED_OPENING_WORK_NOTE_MAY_BE_PLOT']
                    self.assertEqual(len(warnings),0 if blocked else 1)

    def test_ambiguous_plot_is_previewed_and_composed_but_requires_reading(self):
        p,r,b,n,plan=inputs()
        p['config']['fixed_opening']='工作室墙上挂着仅供本次测试使用的设计图。'
        self.assertIn('对照剧本',d.context(p,r,b,n)['intake']['fixed_opening_attention'])
        scene=plan['scenes'][0]
        raw=scene['events'][0]['shots'][0]
        items,_=d.planning_items(r)
        d.prepare_shot(raw,scene['initial_state'],n,items,scene,
                       units={u['id']:u for u in b['story_units']},project=p)
        plan['input_sha256']=d.input_subject(p,r,b,n)
        self.assertTrue(d.compose(p,r,b,n,plan)['segments'])

    def test_source_graphic_does_not_scan_unrendered_fixed_opening(self):
        p,r,b,n,plan=graphic_inputs()
        p['config']['fixed_opening']=LEAK
        plan['input_sha256']=d.input_subject(p,r,b,n)
        result=d.compose(p,r,b,n,plan)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            w.write(root/'names.json',n)
            p['_path']=str(root/'project.json')
            p['sources']['names']=w.ref(root/'names.json',root)
            rendered=w.render_segment(p,r,result,result['segments'][0])
            self.assertNotIn('测试用设计',rendered)

    def test_real_check_only_scans_opening_when_rendered(self):
        p,r,b,n,plan=graphic_inputs()
        result=d.compose(p,r,b,n,plan)
        graphic=result['segments'][0]
        with tempfile.TemporaryDirectory() as folder:
            f=Fixture(Path(folder)/'fixture')
            normal=copy.deepcopy(f.b['segments'][0])
            normal.update(id='EP01_B',label='B')
            f.p['workflow_contract_version']='1.6.7-a'
            f.p['config']['fixed_opening']=LEAK
            synthetic_graphic_units=copy.deepcopy(b['story_units'])
            for unit in synthetic_graphic_units:
                unit['production_language']='es'
            f.b['story_units']+=synthetic_graphic_units
            f.b['segments']=[graphic]
            w.save_task(f.pp,f.p,f.rp,f.r,f.bp,f.b)
            report=w.check(f.pp,'draft')
            self.assertNotIn('INPUT_UNREADABLE_OR_SCHEMA_INVALID', {row['code'] for row in report['errors']})
            fields=[row['where'] for row in report['errors']
                    if row['code']=='INTERNAL_WORK_TEXT_IN_PROMPT' and row['where'].endswith(':fixed_opening')]
            self.assertEqual(fields,[])
            f.b['segments']=[graphic,normal]
            w.save_task(f.pp,f.p,f.rp,f.r,f.bp,f.b)
            report=w.check(f.pp,'draft')
            self.assertNotIn('INPUT_UNREADABLE_OR_SCHEMA_INVALID', {row['code'] for row in report['errors']})
            fields=[row['where'] for row in report['errors']
                    if row['code']=='INTERNAL_WORK_TEXT_IN_PROMPT' and row['where'].endswith(':fixed_opening')]
            self.assertEqual(fields,['EP01_B:fixed_opening'])

    def test_legacy_opening_is_still_rendered_and_guarded(self):
        p,r,b,n,plan=inputs()
        p['workflow_contract_version']='1.6.5-a'
        p['config']['fixed_opening']=LEAK
        scene=plan['scenes'][0]
        raw=scene['events'][0]['shots'][0]
        items,_=d.planning_items(r)
        with self.assertRaisesRegex(ValueError,'DRAFT_INTERNAL_WORK_TEXT:fixed_opening'):
            d.prepare_shot(raw,scene['initial_state'],n,items,scene,
                           units={u['id']:u for u in b['story_units']},project=p)


if __name__=='__main__':
    unittest.main()
