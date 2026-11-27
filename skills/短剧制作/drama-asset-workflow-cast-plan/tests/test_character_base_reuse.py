"""Scoped synthetic record tests only; no generation, platform or real approval."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
PACKAGE = Path(os.environ.get('ASSET_TEST_PACKAGE', Path(__file__).resolve().parents[1]))
sys.path[:0] = [str(PACKAGE / 'scripts'), str(PACKAGE / 'tests')]
from test_asset_intake import Fixture
import asset_plan
import asset_flow
import flow_core


class CharacterBaseReuse(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-base-reuse-')
        self.f = Fixture(Path(self.tmp.name) / 'case', kind='character')
        self.f.media()
        self.base = self.f.r['items'][0]
        self.f.write('skip.txt', 'SYNTHETIC ONLY: skip character visual review; use this base for this batch.\n')
        self.base['reviews']['visual'] = {'status': 'not_applicable', 'skip_authorized': True,
            'reviewer': 'SYNTHETIC', 'scope': 'Current character, batch and stage only',
            'subject_sha256': self.base['file']['sha256'], 'reason': 'skip character visual review',
            'evidence': self.f.ref('skip.txt')}
        self.req = self.f.r['requirements'][0]
        self.req.update(role_scope='supporting', identity_mode='retained', disposition='generate', resource_ids=[])
        self.req['plan'].update(research_profile='wardrobe_change', wardrobe_ids=['work'],
            inputs=[{'resource_id': 'MEDIA1', 'purpose': 'SYNTHETIC same identity, current stage, new clothes only'}],
            identity_lock_resource_ids=['MEDIA1'])
        self.f.seal()

    def tearDown(self):
        self.tmp.cleanup()

    def pre(self):
        self.f.seal()
        return asset_plan.check(self.f.pp, 'pre_generate', ['REQ1'])

    def test_adopted_unreviewed_base_can_continue(self):
        result = self.pre()
        self.assertEqual(result['errors'], [], result['errors'])
        self.assertEqual(self.base['reviews']['visual']['status'], 'not_applicable')
        self.assertTrue(any(x['code'] == 'CHARACTER_BASE_VISUAL_UNVERIFIED' for x in result['warnings']))

    def candidate(self):
        self.base.update(selection='candidate', trial_allowed=True)
        self.f.p['permissions'].append('trial_use')

    def test_authorized_candidate_is_input_without_becoming_adopted(self):
        self.candidate()
        self.assertEqual(self.pre()['errors'], [])
        self.assertEqual(self.base['selection'], 'candidate')

    def trial_setup(self):
        self.req.update(disposition='reuse', resource_ids=['MEDIA1'])
        self.f.seal()

    def test_trial_handoff_covers_unreviewed_candidate_and_actual_media(self):
        self.candidate()
        self.trial_setup()
        result = asset_flow.check_assets(self.f.pp, 'trial')
        self.assertEqual(result['errors'], [], result['errors'])
        target = self.f.root / 'handoff.json'
        report = flow_core.export_handoff(self.f.pp, target, 'trial')
        self.assertFalse(report.get('errors'), report)
        self.assertTrue(target.is_file())
        self.assertEqual(self.base['selection'], 'candidate')

    def test_production_still_requires_adoption(self):
        self.candidate()
        self.trial_setup()
        result = asset_flow.check_assets(self.f.pp, 'production')
        self.assertIn('RESOURCE_NOT_ADOPTED', {x['code'] for x in result['errors']})

    def test_generated_unreviewed_base_keeps_real_lineage_requirement(self):
        self.candidate()
        self.req.update(identity_mode='new')
        self.req['plan'].update(inputs=[], identity_lock_resource_ids=[], research_profile='other')
        self.f.b['tasks'][0]['resource_ids'] = []
        first = self.pre()
        self.assertEqual(first['errors'], [])
        self.f.write('precall.json', json.dumps(first))
        self.req['resource_ids'] = ['MEDIA1']
        self.f.b['tasks'][0]['resource_ids'] = ['MEDIA1']
        self.base['provenance'] = {'schema_version': 1, 'operation': 'generate',
            'precall_receipt': self.f.ref('precall.json'), 'resource_inputs': [],
            'calls': [{'trace_id': 'SYNTHETIC_NO_CALL', 'native_call_id': None,
                       'native_call_id_reason': 'Synthetic record only',
                       'requirement_id': 'REQ1', 'step_id': 'main',
                       'tool': self.req['plan']['tool'], 'prompt': self.req['plan']['prompt'],
                       'actual_inputs': [], 'plan_sha256': first['current_plan_fingerprints']['REQ1']}]}
        target = self.f.r['requirements'][1]
        target.update(kind='character', entity_id=self.base['entity_id'], role_scope='supporting',
                      identity_mode='retained', disposition='generate', resource_ids=[])
        target['plan'].update(layout='single_row_four', research_profile='wardrobe_change', wardrobe_ids=['new'],
            inputs=[{'resource_id': 'MEDIA1', 'purpose': 'Same identity and stage, new outfit'}],
            identity_lock_resource_ids=['MEDIA1'])
        self.f.b['tasks'][1].update(resource_ids=[], depends_on=['TASK1'])
        self.f.seal()
        result = asset_plan.check(self.f.pp, 'pre_generate', ['REQ2'])
        self.assertEqual(result['errors'], [], result['errors'])
        self.f.write('outfit-precall.json', json.dumps(result))
        target['resource_ids'] = ['MEDIA2']
        self.f.b['tasks'][1]['resource_ids'] = ['MEDIA2']
        output = self.f.r['items'][1]
        output.update(kind='character', entity_id=self.base['entity_id'])
        submitted = {'id': 'MEDIA1', 'file': self.f.ref('fixture1.png'),
                     'purpose': 'SYNTHETIC same identity/stage base only'}
        output['provenance'] = {'schema_version': 1, 'operation': 'generate',
            'precall_receipt': self.f.ref('outfit-precall.json'), 'resource_inputs': [submitted],
            'calls': [{'trace_id': 'SYNTHETIC_OUTFIT_NO_CALL', 'native_call_id': None,
                       'native_call_id_reason': 'Synthetic record only',
                       'requirement_id': 'REQ2', 'step_id': 'main',
                       'tool': target['plan']['tool'], 'prompt': target['plan']['prompt'],
                       'actual_inputs': [submitted], 'plan_sha256': result['current_plan_fingerprints']['REQ2']}]}
        self.base['selection'] = 'adopted'
        self.f.save()
        adopted = asset_flow.check_assets(self.f.pp, 'production')
        self.assertEqual(adopted['errors'], [], adopted['errors'])
        output['provenance']['calls'][0]['actual_inputs'] = []
        self.f.save()
        omitted = asset_flow.check_assets(self.f.pp, 'production')
        self.assertIn('ASSET_PRECALL_LINK_REQUIRED', {x['code'] for x in omitted['errors']})
        output['provenance']['calls'][0]['actual_inputs'] = [submitted]
        self.base['provenance']['calls'] = []
        self.f.seal()
        result = asset_plan.check(self.f.pp, 'pre_generate', ['REQ2'])
        self.assertIn('ASSET_PRECALL_LINK_REQUIRED', {x['code'] for x in result['errors']})

    def test_adopted_waived_input_keeps_production_visual_warning(self):
        self.trial_setup()
        result = asset_flow.check_assets(self.f.pp, 'production')
        self.assertEqual(result['errors'], [], result['errors'])
        self.assertIn('VISUAL_REVIEW_SKIPPED', {x['code'] for x in result['warnings']})

    def test_required_refusals(self):
        original = copy.deepcopy((self.f.p, self.f.r, self.f.b))
        def mutate(case):
            if case == 'no_waiver': self.base['reviews']['visual'].pop('skip_authorized')
            elif case == 'pending_visual': self.base['reviews']['visual']['status'] = 'pending'
            elif case == 'known_visual_fail': self.base['reviews']['visual']['status'] = 'fail'
            elif case == 'technical_pending': self.base['reviews']['technical']['status'] = 'pending'
            elif case == 'technical_fail': self.base['reviews']['technical']['status'] = 'fail'
            elif case == 'wrong_subject': self.base['reviews']['visual']['subject_sha256'] = '0' * 64
            elif case == 'missing_file': self.base['file']['path'] = 'missing.png'
            elif case == 'changed_bytes': self.f.png('fixture1.png', seed=2)
            elif case == 'missing_evidence': self.base['reviews']['visual']['evidence']['path'] = 'missing.txt'
            elif case == 'invented_quote': self.base['reviews']['visual']['reason'] = 'not in evidence'
            elif case == 'wrong_entity': self.base['entity_id'] = 'OTHER'
            elif case == 'no_lock': self.req['plan']['identity_lock_resource_ids'] = []
            elif case == 'no_actual_input': self.req['plan']['inputs'] = []
            elif case == 'scene_base': self.base['kind'] = self.req['kind'] = 'scene'
            elif case == 'prop_base': self.base['kind'] = self.req['kind'] = 'prop'
            elif case == 'rejected': self.base['selection'] = 'rejected'
            elif case == 'candidate_no_permission': self.base.update(selection='candidate', trial_allowed=True)
            elif case == 'candidate_not_allowed':
                self.base['selection'] = 'candidate'; self.f.p['permissions'].append('trial_use')
            elif case == 'other_scene_consumer':
                self.f.r['requirements'][1]['plan'].update(inputs=[{'resource_id': 'MEDIA1', 'purpose': 'Scene input'}], identity_lock_resource_ids=['MEDIA1'])
            elif case == 'other_prompt_consumer':
                self.f.b['tasks'][1].update(kind='prompt', resource_ids=['MEDIA1'])
        cases = ('no_waiver', 'pending_visual', 'known_visual_fail', 'technical_pending', 'technical_fail',
                 'wrong_subject', 'missing_file', 'changed_bytes', 'missing_evidence', 'invented_quote',
                 'wrong_entity', 'no_lock', 'no_actual_input', 'scene_base', 'prop_base', 'rejected',
                 'candidate_no_permission', 'candidate_not_allowed', 'other_scene_consumer', 'other_prompt_consumer')
        for case in cases:
            with self.subTest(case=case):
                self.f.p, self.f.r, self.f.b = copy.deepcopy(original)
                self.base = self.f.r['items'][0]; self.req = self.f.r['requirements'][0]
                self.f.png('fixture1.png')
                mutate(case)
                codes = {row['code'] for row in self.pre()['errors']}
                self.assertTrue(codes, case)
                if case != 'no_actual_input':
                    self.assertIn('ASSET_PLAN_INPUT_UNREVIEWED', codes, case)

    def test_permission_and_evidence_rechecked_before_call(self):
        self.candidate()
        self.f.seal()
        self.f.p['permissions'].remove('trial_use')
        self.f.save()
        result = asset_plan.check(self.f.pp, 'pre_generate', ['REQ1'])
        self.assertIn('ASSET_PLAN_INPUT_UNREVIEWED', {x['code'] for x in result['errors']})
        self.f.p['permissions'].append('trial_use')
        self.f.save()
        self.assertEqual(asset_plan.check(self.f.pp, 'pre_generate', ['REQ1'])['errors'], [])
        self.f.write('skip.txt', 'SYNTHETIC changed evidence\n')
        result = asset_plan.check(self.f.pp, 'pre_generate', ['REQ1'])
        self.assertIn('ASSET_PLAN_INPUT_UNREVIEWED', {x['code'] for x in result['errors']})


if __name__ == '__main__':
    unittest.main(verbosity=2)
