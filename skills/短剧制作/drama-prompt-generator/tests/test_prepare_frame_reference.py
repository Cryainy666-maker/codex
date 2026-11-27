"""Reference/preview controls; the rejected pose parser is not a geometry verifier."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d, pw
import text_contract as tc


class PrepareFrameReferenceTests(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()

    def raw(self):
        return self.plan['scenes'][0]['events'][0]['shots'][0]

    def prepare(self, formal=True):
        scene=self.plan['scenes'][0]
        items,problems=d.planning_items(self.r)
        self.assertFalse(problems)
        kwargs=dict(project=self.p,resources=self.r,
                    units={u['id']:u for u in self.b['story_units']}) if formal else {}
        if formal:kwargs['event']=dict(scene['events'][0],shots=[])
        return d.prepare_shot(self.raw(),scene['initial_state'],self.n,items,scene,**kwargs)

    def findings(self, composition, *, picture=None, body='fixed', optics='none'):
        shot=copy.deepcopy(self.raw())
        shot['photography'].update(composition=[composition],body=body,optics=optics)
        if picture is not None:shot['picture']=picture
        return tc.frame_visibility_findings(self.r,shot,self.n)

    def test_crop_and_physical_state_are_shown_before_bindings_without_signing_review(self):
        self.raw()['photography']['composition']=['Image1004头至腰，持纸和膝上右手保留在下沿']
        before=copy.deepcopy((self.p,self.r,self.b,self.n,self.plan))
        view=self.prepare()
        self.assertIn('只提示实读',view['action_budget_attention'])
        self.assertEqual(view['photography']['composition'],self.raw()['photography']['composition'])
        for field in ('photography','picture','state_facts','end_state'):
            self.assertLess(list(view).index(field),list(view).index('bindings'))
        self.assertEqual(before,(self.p,self.r,self.b,self.n,self.plan))
        result=d.compose(self.p,self.r,self.b,self.n,self.plan)
        self.assertEqual(result['reviews'],{})

    def test_original_explicit_visibility_error_remains_shared_and_early(self):
        shot=copy.deepcopy(self.raw())
        shot['photography']['composition']=['imageA肩缘入画']
        direct=tc.frame_visibility_findings(self.r,shot,self.n,'EP01_A/shot01')
        batch={'segments':[{'id':'EP01_A','episode':'01','shots':[shot]}]}
        checked=tc.findings(self.p,self.r,batch,self.n)
        self.assertEqual([r for r in checked if r['code']=='FRAMED_PERSON_NOT_VISIBLE'],direct)
        self.assertEqual(len(direct),1)
        self.raw()['photography']['composition']=['imageA肩缘入画']
        with self.assertRaisesRegex(ValueError,'FRAMED_PERSON_NOT_VISIBLE'):self.prepare()

    def test_negative_literal_world_state_and_paper_only_are_legal(self):
        controls=['Image1004头至腰，膝上右手不入画',
            'Image1004头至腰，不要求膝上右手可见',
            'Image1004头至腰，不能让膝上右手入画',
            'Image1004头至腰，不必让膝上右手可见',
            'Image1004头至腰，不需要膝上右手可见',
            '不能让Image1004头至腰，膝上右手可见',
            '不可让Image1004头至腰，膝上右手可见',
            '不要让Image1004头至腰，膝上右手保留在下沿',
            'Image1004头至腰，等膝上右手入画再切',
            '纸面原文：“Image1004头至腰，膝上右手可见”',
            'Image1004头至腰，纸张保留在下沿',
            'Image1004头至膝，膝上右手可见']
        for value in controls:
            with self.subTest(value=value):self.assertEqual(self.findings(value),[])
        self.assertEqual(self.findings('Image1004头至腰，面部清楚',
            picture='Image1004右手仍放在膝上，手在画外。'),[])

    def test_other_person_real_reframe_and_raised_knee_are_not_the_same_conflict(self):
        self.raw()['visible_ids'].append('b')
        self.raw()['visibility']['offscreen_ids']=[]
        self.assertEqual(self.findings('Image1004头至腰，Beto膝上右手可见'),[])
        self.assertEqual(self.findings('Image1004头至腰，随后俯仰到膝上右手可见',body='tilt'),[])
        self.assertEqual(self.findings('Image1004头至腰，随后拉开到膝上右手可见',optics='zoom'),[])
        self.assertEqual(self.findings('Image1004头至腰，膝上右手可见',
            picture='Image1004抱膝坐着，膝盖抬到胸前。'),[])
        self.assertEqual(self.findings('Image1004头至腰，抱膝而坐，膝上右手可见'),[])

    def test_rejected_pose_parser_is_not_reintroduced_for_ambiguous_or_defective_prose(self):
        self.raw()['visible_ids'].append('b')
        self.raw()['visibility']['offscreen_ids']=[]
        for composition,picture in [
            ('Image1004头至腰，膝上右手可见','Beto抱膝坐着。'),
            ('Image1004头至腰，膝上右手可见','Image1004没有抱膝。'),
            ('Image1004头至腰，Beto手扶桌沿，Image1004膝上右手可见','Image1004坐在桌边。'),
            ('Image1004头至腰，膝上右手可见','Image1004抬膝前，双膝仍在腰下。'),
            ('Image1004头至腰，膝上右手可见','Image1004将会抱膝，当前双膝在腰下。'),
            ('Image1004头至腰，膝上右手可见','Image1004不会抱膝，双膝在腰下。'),
            ('Image1004头至腰，膝上右手可见','Image1004面对Beto抱膝而坐，膝盖抬到胸前。'),
            ('Image1004头至腰，膝上右手可见','Image1004坐在Beto面前抱膝，膝盖在胸前。')]:
            with self.subTest(composition=composition,picture=picture):
                self.assertNotIn('FIXED_CROP_BODY_PART_CONFLICT',
                    {r['code'] for r in self.findings(composition,picture=picture)})

    def test_existing_reference_observations_are_copied_not_inferred(self):
        actor=self.r['items'][1]
        actor['current_reference_observation']={'clothes':['紫色套裙'],'status':'待核原观测'}
        actor['reference_board_usage']='只取身份，历史衣服另按源，不自动采用。'
        before=copy.deepcopy(self.r)
        context=d.context(self.p,self.r,self.b,self.n)
        row=next(r for r in context['resources'] if r['id']=='actor')
        self.assertEqual(row['current_reference_observation'],actor['current_reference_observation'])
        self.assertNotIn('current_reference_observation',context['resources'][0])
        view=self.prepare()
        bound=next(r for r in view['bindings'] if r.get('id')=='actor')
        self.assertEqual(bound['reference_board_usage'],actor['reference_board_usage'])
        self.assertNotIn('待核原观测',json.dumps(view['visual_preview'],ensure_ascii=False))
        row['current_reference_observation']['clothes'].append('changed locally')
        bound['current_reference_observation']['clothes'].append('changed in view')
        self.assertEqual(self.r,before)
        self.assertEqual(view['state_facts']['start']['a'],self.plan['scenes'][0]['initial_state']['a'])

    def test_existing_final_work_text_gate_now_reaches_actual_early_visual_fields(self):
        for field in ('picture','composition','constraints','description'):
            with self.subTest(field=field):
                self.setUp()
                scene=self.plan['scenes'][0]
                if field=='picture':self.raw()['picture']='Image1004身份待核，站在门边。'
                elif field=='composition':self.raw()['photography']['composition']=['Image1004头肩，身份待核']
                else:scene[field]='当前人物身份待核。'
                before=copy.deepcopy((self.p,self.r,self.b,self.n,self.plan))
                with self.assertRaisesRegex(ValueError,'DRAFT_INTERNAL_WORK_TEXT'):
                    self.prepare()
                self.assertEqual(before,(self.p,self.r,self.b,self.n,self.plan))

    def test_protected_literal_and_cross_shot_constraint_keep_existing_scope(self):
        self.plan['scenes'][0]['constraints']='纸面原文：“待核”；本场后镜手机为Prop3008。'
        self.prepare()
        self.raw()['picture']='Image1004看着屏幕原文：“待核”。'
        self.prepare()

    def test_observation_remains_work_context_and_does_not_change_rendered_content(self):
        marker='观测待核：紫色套裙，仅为身份图观察。'
        self.r['items'][1]['current_reference_observation']=marker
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
            rendered='\n'.join(pw.render_segment(self.p,self.r,result,s) for s in result['segments'])
            self.assertNotIn(marker,rendered)
            self.assertNotIn(marker,json.dumps(result,ensure_ascii=False))


if __name__=='__main__':unittest.main()
