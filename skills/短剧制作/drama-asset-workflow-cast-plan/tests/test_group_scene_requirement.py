"""Group references stay one planned asset and never become per-person cards."""
import tempfile
import unittest
from pathlib import Path

from tests.test_asset_intake import Fixture
import asset_plan as a


class GroupSceneRequirement(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='asset-group-')
        self.fixture = Fixture(Path(self.tmp.name) / 'drama')

    def tearDown(self):
        self.tmp.cleanup()

    def group_requirement(self):
        requirement = self.fixture.r['requirements'][0]
        requirement.update(kind='group', name='广场普通人群像')
        requirement['plan'].update(
            layout='group_single',
            design='普通观众群体按前中后层、密度和遮挡组织，保留关键人物的独立位置。',
            prompt='统一群像参考图，普通观众群体，前中后层、共同朝向、自然遮挡，无独立身份脸。',
        )
        return requirement

    def test_group_plan_and_pre_generate_use_group_layout(self):
        self.group_requirement()
        self.fixture.seal()
        plan = a.check(self.fixture.pp, 'plan', ['REQ1'])
        self.assertNotIn('ASSET_REQUIREMENT_KIND', {e['code'] for e in plan['errors']})
        pre = a.check(self.fixture.pp, 'pre_generate', ['REQ1'])
        codes = {e['code'] for e in pre['errors']}
        self.assertNotIn('ASSET_REQUIREMENT_KIND', codes)
        self.assertNotIn('ASSET_LAYOUT_PLAN', codes)

    def test_group_delivery_keeps_one_g_resource(self):
        requirement = self.group_requirement()
        self.fixture.seal()
        self.fixture.media()
        item = self.fixture.r['items'][0]
        item.update(kind='group', code='G1')
        requirement['resource_ids'] = [item['id']]
        self.fixture.b['tasks'][0]['resource_ids'] = [item['id']
        ]
        self.fixture.save()
        report = a.check(self.fixture.pp, 'deliver', [])
        codes = {e['code'] for e in report['errors']}
        self.assertNotIn('ASSET_REQUIREMENT_KIND', codes)
        self.assertNotIn('ASSET_REQUIREMENT_IDENTITY', codes)
        self.assertNotIn('ASSET_REQUIREMENT_UNDELIVERED', codes)


if __name__ == '__main__':
    unittest.main()
