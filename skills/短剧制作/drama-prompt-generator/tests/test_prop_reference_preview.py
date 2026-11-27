"""Selected prop evidence is presented together, never an automatic identity verdict."""
import copy
import unittest
from unittest.mock import patch

from test_first_draft import inputs, d
import test_generation_window as window_fixture


class SelectedPropReferencePreview(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.names, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.current = copy.deepcopy(self.scene['initial_state'])
        self.current['phone'] = {'space': '桌面', 'state': '灰绿色帆布包闭合'}
        self.raw = copy.deepcopy(self.scene['events'][0]['shots'][0])
        self.raw.update(resource_ids=['actor', 'phone'],
                        picture='Image1004拿起灰绿色帆布包。',
                        changes={'phone': {'space': 'Image1004右手中'}})
        prop = self.r['items'][-1]
        prop.update(name='八封旧信', file={'path': '图片/八封旧信.png', 'sha256': '0' * 64})

    def prepare(self):
        items, problems = d.planning_items(self.r)
        self.assertEqual(problems, [])
        return d.prepare_shot(self.raw, self.current, self.names, items, self.scene,
            units={u['id']: u for u in self.b['story_units']}, project=self.p, resources=self.r)

    def test_wrong_binding_and_described_state_are_adjacent_without_auto_verdict(self):
        before = copy.deepcopy((self.raw, self.current, self.r))
        view = self.prepare()
        attention = view['resource_identity_attention']
        self.assertEqual(attention['picture'], self.raw['picture'])
        row = attention['resources'][0]
        self.assertEqual((row['resource_id'], row['code'], row['filename']),
                         ('phone', 'Prop3008', '八封旧信.png'))
        self.assertIn('八封旧信', row['accepted_forms'])
        self.assertEqual(row['states']['phone']['start']['state'], '灰绿色帆布包闭合')
        self.assertIn('不自动', attention['note'])
        self.assertNotIn('status', row)
        self.assertEqual((self.raw, self.current, self.r), before)
        self.assertNotIn('核对', view['visual_preview']['picture'])

    def test_matching_prop_still_prepares_and_is_not_called_an_error(self):
        self.r['items'][-1].update(name='手机', file={'path': '图片/手机.png', 'sha256': '0' * 64})
        self.current['phone']['state'] = '手机屏幕关闭'
        self.raw['picture'] = 'Image1004拿起Prop3008。'
        attention = self.prepare()['resource_identity_attention']
        self.assertEqual(attention['resources'][0]['filename'], '手机.png')
        self.assertNotIn('error', attention)

    def test_no_visible_prop_and_context_only_prop_do_not_create_visible_rows(self):
        self.raw['resource_ids'] = ['actor']
        self.raw['context_resource_ids'] = ['phone']
        self.assertNotIn('resource_identity_attention', self.prepare())
        self.raw['context_resource_ids'] = []
        self.raw['changes'] = {}
        self.assertNotIn('resource_identity_attention', self.prepare())

    def test_no_file_is_shown_as_unknown_without_blocking_text(self):
        self.r['items'][-1]['file'] = None
        row = self.prepare()['resource_identity_attention']['resources'][0]
        self.assertIsNone(row['filename'])
        self.assertNotIn('待补', self.prepare()['visual_preview']['picture'])

    def test_variant_id_and_entity_state_are_kept_separate(self):
        self.r['items'][-1]['id'] = 'phone_variant'
        self.names['phone'] = {'name': '手机'}
        self.raw['resource_ids'] = ['actor', 'phone_variant']
        row = self.prepare()['resource_identity_attention']['resources'][0]
        self.assertEqual(row['resource_id'], 'phone_variant')
        self.assertIn('phone', row['states'])

    def test_two_visible_props_remain_two_rows_without_guessing(self):
        other = dict(self.r['items'][-1], id='box', entity_id='box', code='Prop3009',
                     name='纸箱', file={'path': '图片/纸箱.png', 'sha256': '0' * 64})
        self.r['items'].append(other)
        self.current['box'] = {'space': '桌上', 'state': '纸箱打开'}
        self.raw['resource_ids'].append('box')
        rows = self.prepare()['resource_identity_attention']['resources']
        self.assertEqual([(r['code'], r['filename']) for r in rows],
                         [('Prop3008', '八封旧信.png'), ('Prop3009', '纸箱.png')])
        self.assertNotIn('box', rows[0]['states'])
        self.assertNotIn('phone', rows[1]['states'])

    def test_windows_filename_is_displayed_correctly_on_any_platform(self):
        self.r['items'][-1]['file']['path'] = r'C:\素材\八封旧信.png'
        row = self.prepare()['resource_identity_attention']['resources'][0]
        self.assertEqual(row['filename'], '八封旧信.png')

    def test_unknown_binding_still_rejected(self):
        self.raw['resource_ids'] = ['actor', 'does-not-exist']
        with self.assertRaisesRegex(ValueError, 'DRAFT_RESOURCE_BINDING'):
            self.prepare()


class PreviewVersionControl(unittest.TestCase):
    def test_pending_from_old_preview_contract_is_not_current(self):
        fixture = window_fixture.PrepareWindowTests()
        fixture.setUp()
        for prior in ('scene-source-guardrails/4', 'scene-source-guardrails/5', 'scene-source-guardrails/6', 'scene-source-guardrails/7', 'scene-source-guardrails/8', 'scene-source-guardrails/9'):
            with self.subTest(prior=prior):
                with patch.object(d, 'WINDOW_VIEW_CONTRACT', prior):
                    old = fixture.prepare()
                self.assertNotEqual(old['subject_sha256'], fixture.subject())


if __name__ == '__main__':
    unittest.main()
