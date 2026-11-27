"""Synthetic source/render controls; neither semantic permission nor media acceptance."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs
from test_workflow import Fixture
import first_draft as draft
import prompt_workflow as workflow


class SourceTextTailTests(unittest.TestCase):
    def render(self, project, resources, batch, names, plan):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-source-text-') as folder:
            root = Path(folder)
            (root / 'names.json').write_text(json.dumps(names, ensure_ascii=False), encoding='utf-8')
            project['_path'] = str(root / 'project.json')
            project['sources']['names'] = {'path': 'names.json'}
            project['config']['fixed_opening'] = '现代写实；9:16。'
            resources['voice_routes'][0].update(code='Audio1001', description='中声区自然', resource_id=None)
            for item in resources['items']:
                item.update(file=None, selection='candidate', state_id='source', version='synthetic', usage=[])
            plan['input_sha256'] = draft.input_subject(project, resources, batch, names)
            result = draft.compose(project, resources, batch, names, plan)
            return result, workflow.render_segment(project, resources, result, result['segments'][0])

    def test_source_title_is_an_exact_silent_action_with_new_tail_once(self):
        p, r, b, n, plan = inputs()
        title = "The Mafia Godmother's Contract Husband: An XXXL Chef Romance"
        b['story_units'] = [dict(id='title', episode='01', type='action', speaker='', text=title)]
        scene = plan['scenes'][0]
        scene.update(source_ids=['title'], description='黑底片名画面。', soundscape='',
                     initial_state={}, empty_space='全幅纯黑，片名尚未出现。',
                     environment={'kind':'source_graphic','source_ids':['title'],'basis':'当前源为无声平面片名。'})
        shot = copy.deepcopy(scene['events'][0]['shots'][0])
        shot.update(purpose='呈现原稿片名后淡出', picture='黑底，片名居中浮现；金字微亮，停留两秒后淡出。',
                    transition='开篇：黑底片名由无字开始显现。',
                    sfx='无', visible_ids=[], visibility={'partial_ids': [], 'offscreen_ids': [], 'mouth_visible_ids': []},
                    resource_ids=[], speech=[], changes={}, action_phases=[], action_ids=['title'],
                    size='全屏图文', duration=2.8, action_seconds=2.8, end_state='片名已淡出，恢复纯黑。',
                    source_literal_spans=[dict(unit_id='title', start=0, end=len(title), label='片名')])
        shot['photography'] = {'body':'fixed','optics':'none','time_mode':'normal','relation':'opening',
                              'composition':['黑底，片名居中；无人物']}
        scene['events'] = [dict(unit_ids=['title'], shots=[shot])]
        result, rendered = self.render(p, r, b, n, plan)
        self.assertEqual(result['segments'][0]['shots'][0]['speech'], [])
        self.assertIn('片名原文：“' + title + '”', rendered)
        self.assertIn('两秒后淡出', rendered)
        self.assertNotIn('Audio', rendered)
        self.assertIn('旁白：无', rendered)
        self.assertEqual(rendered.count(workflow.SOURCE_TEXT_TAIL), 1)
        self.assertNotIn(workflow.TAIL, rendered)
        self.assertTrue(rendered.rstrip().endswith('保留有依据的自然物理声与环境声，以及逐镜明确选用的短设计强调音。'))
        self.assertIn('不生成背景音乐；所需鼓点与节拍按逐镜音效栏执行，不压过台词与关键音效', rendered)
        self.assertIn('不自行添加或改写', rendered)

    def test_no_literal_field_does_not_automatically_subtitle_speech(self):
        p, r, b, n, plan = inputs()
        plan['scenes'][0]['events'][1]['shots'][0].pop('source_literal_spans')
        result, rendered = self.render(p, r, b, n, plan)
        self.assertNotIn('原文：“Sí.', result['segments'][0]['shots'][0]['picture'])
        self.assertIn('不额外生成字幕、介绍卡', rendered)
        self.assertIn('采用剧本明确要求展示且本镜按原文指定', rendered)

    def test_silent_sourced_action_after_vo_needs_no_display_literal(self):
        p, r, b, n, plan = inputs()
        source = 'I let out one quiet laugh.'
        b['story_units'] = [dict(id='u1', episode='01', type='vo', speaker='a', text=source)]
        scene = plan['scenes'][0]
        scene.update(source_ids=['u1'], soundscape='')
        scene['initial_state'] = {'a': dict(space='Image1004站在窗边。', hands='双手自然垂在身侧。')}
        vo = copy.deepcopy(scene['events'][0]['shots'][0])
        vo.update(purpose='原句先完整回述', picture='Image1004闭口看向窗边。', sfx='无',
                  changes={}, action_phases=[], action_seconds=1.2, visible_ids=['a'],
                  visibility=dict(partial_ids=[], offscreen_ids=[], mouth_visible_ids=['a']),
                  speech=[dict(unit_id='u1', start=0, end=len(source), window_start=0,
                               window_end=2.2, voice_id='v', performance='本人轻缓回述完整句，不笑出声。')])
        vo['photography']['composition'] = ['Image1004头肩与闭合嘴部']
        vo['size'] = '近景'
        laugh = copy.deepcopy(vo)
        laugh.update(purpose='完成源内一次无词短笑', duration=1.8, size='中景', speech=[],
                     picture='Image1004张口发出一次无词短笑，随后自然闭口。',
                     action_seconds=1.3, action_phases=[dict(id='quiet_laugh', phase='completed')])
        laugh['photography'].update(relation='cut', body='dolly_out', camera_pos='窗边斜前方',
                                    composition=['Image1004腰上及短笑的完整脸部'])
        scene['events'] = [dict(unit_ids=['u1'], shots=[vo, laugh])]
        context = draft.context(p, r, b, n)
        self.assertIn('source_literal_spans', context['construction']['action'])
        self.assertNotIn('source_literal_spans', laugh)
        self.assertNotIn('action_ids', laugh)
        units = {'u1': b['story_units'][0]}
        items = {item['id']: item for item in r['items']}
        event = dict(unit_ids=['u1'], shots=[])
        first = draft.prepare_shot(vo, scene['initial_state'], n, items, scene, units=units,
            previous_camera=None, event=event, project=p, root=Path('.'), batch=b, resources=r)
        event['shots'].append(copy.deepcopy(vo))
        prepared = draft.prepare_shot(laugh, first['state_facts']['end'], n, items, scene,
            units=units, previous_camera=first['camera_context'], event=event,
            project=p, root=Path('.'), batch=b, resources=r)
        self.assertEqual(prepared['speech'], [])
        self.assertNotIn('原文：“', prepared['picture'])
        result, rendered = self.render(p, r, b, n, plan)
        second = result['segments'][0]['shots'][1]
        self.assertEqual(second['speech'], [])
        self.assertEqual(second['action_ids'], [])
        self.assertIn('Image1004张口发出一次无词短笑', second['picture'])
        self.assertNotIn(source, second['picture'])
        self.assertNotIn('原文：“', second['picture'])
        self.assertEqual(''.join(source[sp['start']:sp['end']]
            for shot in result['segments'][0]['shots'] for sp in shot['speech']), source)

    def test_exact_screen_original_is_not_replaced_as_visual_identity(self):
        p, r, b, n, plan = inputs()
        original = 'Ana / Image9999 / 待核 <OK> & done'
        b['story_units'][1]['text'] = original
        span = plan['scenes'][0]['events'][1]['shots'][0]['source_literal_spans'][0]
        span.update(start=0, end=len(original))
        result, rendered = self.render(p, r, b, n, plan)
        self.assertIn('屏幕原字原文：“' + original + '”', rendered)
        self.assertIn(original, result['segments'][0]['shots'][1]['picture'])

    def test_literal_requires_current_event_and_valid_exact_source_interval(self):
        for invalid in (dict(unit_id='absent'), dict(unit_id='u1'), dict(start=-1),
                        dict(end=9999), dict(start=True), dict(label='')):
            with self.subTest(invalid=invalid):
                p, r, b, n, plan = inputs()
                plan['scenes'][0]['events'][1]['shots'][0]['source_literal_spans'][0].update(invalid)
                plan['input_sha256'] = draft.input_subject(p, r, b, n)
                before = copy.deepcopy((p, r, b, n, plan))
                with self.assertRaisesRegex(ValueError, 'DRAFT_LITERAL_SOURCE_SPAN'):
                    draft.compose(p, r, b, n, plan)
                self.assertEqual((p, r, b, n, plan), before)

    def test_legacy_contracts_keep_the_exact_original_tail(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-legacy-tail-') as folder:
            fixture = Fixture(Path(folder) / 'fixture')
            fixture.save()
            fixture.p['_path'] = str(fixture.pp)
            original = '生成约束：不生成背景音乐；所需鼓点与节拍按逐镜音效栏执行，不压过台词与关键音效；不生成字幕、介绍卡或其它非剧情文字；保留有依据的自然物理声与环境声。'
            for version in ('1.5.2-a', '1.6.0-a', '1.6.5-a'):
                with self.subTest(version=version):
                    fixture.p['workflow_contract_version'] = version
                    for segment in fixture.b['segments']:
                        text = workflow.render_segment(fixture.p, fixture.r, fixture.b, segment)
                        self.assertTrue(text.rstrip().endswith(original))
                        self.assertEqual(text.count(original), 1)
                        self.assertNotIn(workflow.SOURCE_TEXT_TAIL, text)

    def test_new_tail_change_updates_presentation_without_mutating_facts(self):
        p, r, b, n, plan = inputs()
        # Keep the names path live while both actual render calls execute.
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-tail-signature-') as folder:
            root = Path(folder)
            (root / 'names.json').write_text(json.dumps(n), encoding='utf-8')
            p['_path'] = str(root / 'project.json')
            p['sources']['names'] = {'path': 'names.json'}
            p['config']['fixed_opening'] = '现代写实。'
            r['voice_routes'][0].update(description='中声区自然', code='Audio1001', resource_id=None)
            plan['input_sha256'] = draft.input_subject(p, r, b, n)
            result = draft.compose(p, r, b, n, plan)
            facts = copy.deepcopy((p, r, result))
            before = workflow.presentation_subject(p, r, result)
            tail = workflow.SOURCE_TEXT_TAIL
            try:
                workflow.SOURCE_TEXT_TAIL += ' '
                self.assertNotEqual(before, workflow.presentation_subject(p, r, result))
                self.assertEqual(workflow.phrasing_ids()['SOURCE_TEXT_TAIL'], workflow.text_sha(workflow.SOURCE_TEXT_TAIL))
                self.assertEqual((p, r, result), facts)
            finally:
                workflow.SOURCE_TEXT_TAIL = tail


if __name__ == '__main__':
    unittest.main()
