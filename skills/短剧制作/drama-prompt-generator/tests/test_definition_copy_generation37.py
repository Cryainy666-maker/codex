"""Current definition and real task-copy paths; synthetic evidence is not approval."""
import contextlib
import copy
import io
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from test_first_draft import inputs
import first_draft as draft
import prompt_workflow as workflow
import text_contract
import test_planning_contract as planning
from test_workflow import png


class DefinitionGeneration(unittest.TestCase):
    def setUp(self):
        self.project, self.resources, self.batch, self.names, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]

    def prepare(self):
        return draft.prepare_shot(self.raw, self.scene['initial_state'], self.names,
            {r['id']: r for r in self.resources['items']}, self.scene,
            units={u['id']: u for u in self.batch['story_units']})

    def compose(self):
        self.plan['input_sha256'] = draft.input_subject(
            self.project, self.resources, self.batch, self.names)
        return draft.compose(self.project, self.resources, self.batch, self.names, self.plan)

    def test_actual_temporary_binding_rejects_work_note_before_advancing(self):
        self.names['b']['direct_description'] += '，不新增个人文件'
        before = copy.deepcopy((self.raw, self.scene['initial_state']))
        with self.assertRaisesRegex(ValueError, 'DRAFT_INTERNAL_WORK_TEXT'):
            self.prepare()
        self.assertEqual((self.raw, self.scene['initial_state']), before)

    def test_compose_rejects_existing_header_note_and_new_definition_note(self):
        for suffix in ('；素材差异待核', '，不新增个人文件', '，无需生成独立音频素材'):
            with self.subTest(suffix=suffix):
                self.names['b']['direct_description'] = 'imageA 门外短发访客' + suffix
                with self.assertRaisesRegex(ValueError, 'DRAFT_INTERNAL_WORK_TEXT'):
                    self.compose()

    def test_ordinary_definition_and_unrendered_bad_identity_remain_legal(self):
        self.names['b']['direct_description'] = 'imageA 手拿个人文件的短发访客'
        self.names['unused'] = {'name': 'Unused', 'direct_description': 'imageB 待核，不新增个人文件'}
        self.assertTrue(self.prepare()['bindings'])
        self.assertTrue(self.compose()['segments'])

    def test_definition_rule_is_scoped_and_preserves_source_literals(self):
        self.assertTrue(text_contract.internal_work_text('imageA 短发，不新增个人文件', definition=True))
        self.assertFalse(text_contract.internal_work_text('档案员不新增个人文件，直接查看现有记录。'))
        self.assertFalse(text_contract.internal_work_text('imageA 胸牌原文：“不新增个人文件”', definition=True))
        for value in ('imageA 整理个人文件的访客', 'imageA 不新增伤口，左手持文件',
                      'imageA 无独立耳饰，抱着蓝色文件夹'):
            with self.subTest(value=value):
                self.assertFalse(text_contract.internal_work_text(value, definition=True))

    def test_source_action_can_progress_under_one_complete_vo_package(self):
        action, voice = self.batch['story_units']
        action.update(type='action', speaker='', text='Ana guarda libros en una caja con la mano derecha.')
        voice.update(type='vo', speaker='a', text='Estoy aquí. Todo sigue su curso.')
        first = copy.deepcopy(self.raw)
        second = copy.deepcopy(self.scene['events'][1]['shots'][0])
        self.scene['initial_state']['a'].update(space='Image1004站在箱子旁',
            hands='右手持一本书，左臂贴身静置', gaze='看向箱口')
        first.update(purpose='收书第一阶段与回述并行',
            picture='Image1004用右手把手中书放进箱子，松手。', sfx='无',
            action_ids=['u1'], action_phases=[{'id': 'packing', 'phase': 'ongoing'}], action_seconds=1.8,
            changes={'a': {'hands': '右手空着，左臂贴身静置'}})
        first['visibility']['mouth_visible_ids'] = []
        first['photography']['composition'] = ['Image1004上身和右手放书过程，箱口清楚']
        first['speech'] = [{'unit_id': 'u2', 'start': 0, 'end': 11,
            'window_start': 0, 'window_end': 2.4, 'voice_id': 'v', 'performance': '平静回述，完整短句自然收束'}]
        second.update(duration=2.4, purpose='继续源内收书而不重复第一本的完成状态',
            picture='Image1004用右手取起下一本书放入箱内并松开。',
            resource_ids=['actor'], action_ids=['u1'],
            action_phases=[{'id': 'packing', 'phase': 'completed'}], action_seconds=2.2,
            changes={}, speech=[dict(first['speech'][0], start=11, end=len(voice['text']),
                performance='同一回述继续，保持自然声线')])
        second.pop('source_literal_spans', None)
        second['photography']['composition'] = ['Image1004右手和第二本书入箱，脸在画外']
        self.scene['events'] = [{'unit_ids': ['u1', 'u2'], 'shots': [first, second]}]
        result = self.compose()['segments'][0]['shots']
        self.assertEqual([s['state_facts']['actions'][0]['phase'] for s in result], ['ongoing', 'completed'])
        self.assertEqual([s['action_seconds'] for s in result], [1.8, 2.2])
        fragments = ''.join(voice['text'][sp['start']:sp['end']] for sh in result for sp in sh['speech'])
        self.assertEqual(fragments, voice['text'])
        self.assertEqual([s['action_ids'] for s in result], [['u1'], ['u1']])


class DefinitionExistingCheck(unittest.TestCase):
    def setUp(self):
        self.case = planning.PlanningTests(methodName='runTest')
        self.case.setUp()

    def tearDown(self):
        self.case.tearDown()

    def test_existing_check_scans_used_definition_with_same_scoped_rule(self):
        self.case.add_guard()
        f = self.case.f
        f.names['guard']['direct_description'] += '，不新增个人文件'
        workflow.write(f.name_file, f.names)
        f.p['sources']['names'] = workflow.ref(f.name_file, f.pp.parent)
        self.assertIn('INTERNAL_WORK_TEXT_IN_PROMPT', self.case.codes())

    def test_existing_check_does_not_forbid_a_visible_file_prop(self):
        self.case.add_guard()
        f = self.case.f
        f.names['guard']['direct_description'] = 'imageA 深灰制服，手持个人文件'
        workflow.write(f.name_file, f.names)
        f.p['sources']['names'] = workflow.ref(f.name_file, f.pp.parent)
        self.assertNotIn('INTERNAL_WORK_TEXT_IN_PROMPT', self.case.codes())

    def formal_guard(self, *, every_shot=False):
        self.case.add_guard()
        f = self.case.f
        image = f.sources / 'guard-formal.png'
        image.write_bytes(png((39, 60, 70)))
        item = f.item('guard_formal', 'character', 'guard', 'Image1901', image)
        f.r['items'].append(workflow.rebase_refs(item, f.sources, f.pp.parent))
        first, second = f.b['segments'][1]['shots']
        first['visible_ids'].append('guard')
        first['resource_ids'].append('guard_formal')
        if every_shot:
            second['resource_ids'].append('guard_formal')
        self.case.source_items()
        self.assertEqual(self.case.codes(), set())
        f.names['guard']['direct_description'] += '，不新增个人文件'
        workflow.write(f.name_file, f.names)
        f.p['sources']['names'] = workflow.ref(f.name_file, f.pp.parent)
        self.case.replan()
        f.p['_path'] = str(f.pp)
        return workflow.render_segment(f.p, f.r, f.b, f.b['segments'][1])

    def test_mixed_formal_and_temporary_checks_the_actual_emitted_definition(self):
        rendered = self.formal_guard()
        self.assertIn('不新增个人文件', rendered)
        self.assertIn('INTERNAL_WORK_TEXT_IN_PROMPT', self.case.codes())

    def test_fully_formal_binding_does_not_check_an_unrendered_definition(self):
        rendered = self.formal_guard(every_shot=True)
        self.assertNotIn('不新增个人文件', rendered)
        self.assertEqual(self.case.codes(), set())


class ActualTaskCopyTemplate(unittest.TestCase):
    def setUp(self):
        self.case = planning.PlanningTests(methodName='runTest')
        self.case.setUp()
        self.f = self.case.f
        template = (Path(__file__).resolve().parents[1] / 'assets/write-plan.md').read_text('utf-8')
        self.snippet = next(block for block in re.findall(r'```python\n(.*?)\n```', template, re.S)
                            if '# task-copy: actual old root' in block)

    def tearDown(self):
        self.case.tearDown()

    def execute(self, target):
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(self.snippet, 'actual unchanged task-copy template', 'exec'),
                 {'source_project': self.f.pp, 'new_task': target})

    def test_all_reference_paths_rebase_and_upstream_facts_stay_unchanged(self):
        f = self.f
        source = f.pp.parent / 'source-matrix.csv'
        source.write_text('synthetic source inventory\n', encoding='utf-8')
        f.r['items'][0]['origin'] = {'source_matrix': workflow.ref(source, f.pp.parent)}
        self.case.source_items()
        before = {p: p.read_bytes() for p in (f.pp, f.pp.parent/'resources.json', f.pp.parent/'batch.json')}
        target = self.case.root / 'copied-task'
        self.execute(target)
        p, project, rp, resources, bp, batch = workflow.read_task(target / 'project.json')
        self.assertEqual(workflow.resolve(project['config']['camera_policy']['source'], target),
                         workflow.resolve(f.p['config']['camera_policy']['source'], f.pp.parent))
        self.assertEqual(workflow.resolve(resources['items'][0]['origin']['source_matrix'], target), source)
        asset_path = workflow.resolve(project['sources']['assets'], target)
        expected, upstream = workflow.receive_assets(asset_path, target, project['project_id'])
        self.assertEqual(workflow.upstream_fact_errors(project, resources, expected, upstream, target), [])
        self.assertEqual(project['resources'], workflow.ref(rp, target))
        self.assertEqual(project['batch'], workflow.ref(bp, target))
        self.assertEqual(batch['reviews'], f.b['reviews'])
        for path, content in before.items():
            self.assertEqual(path.read_bytes(), content)
        resources['items'][0]['selection'] = 'fabricated-adoption'
        self.assertIn(('UPSTREAM_FACT_REWRITTEN', resources['items'][0]['id']),
            workflow.upstream_fact_errors(project, resources, expected, upstream, target))

    def test_existing_target_is_not_overwritten(self):
        target = self.case.root / 'existing'
        target.mkdir()
        sentinel = target / 'keep.txt'
        sentinel.write_text('unchanged', encoding='utf-8')
        with self.assertRaises(FileExistsError):
            self.execute(target)
        self.assertEqual(sentinel.read_text('utf-8'), 'unchanged')
        self.assertFalse((target / 'project.json').exists())

    def test_skill_target_is_rejected_before_creating_any_directory(self):
        protected = self.case.root / 'private-protected-package'
        protected.mkdir()
        target = protected / 'new-task'
        with patch.object(workflow, 'PACKAGE', protected):
            with self.assertRaisesRegex(ValueError, 'outside skill'):
                self.execute(target)
        self.assertFalse(target.exists())

    def test_skill_source_is_rejected_before_read_or_recovery(self):
        target = self.case.root / 'outside-source-copy'
        with patch.object(workflow, 'PACKAGE', self.f.pp.parent):
            with patch.object(workflow, 'read_task', wraps=workflow.read_task) as read:
                with self.assertRaisesRegex(ValueError, 'outside skill'):
                    self.execute(target)
                read.assert_not_called()
        self.assertFalse(target.exists())
