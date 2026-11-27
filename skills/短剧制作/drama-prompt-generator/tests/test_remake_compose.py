"""Actual r87 author and CLI routes on synthetic source maps; no footage approval."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d, pw
import test_first_draft_cli as cli_fixture
import remake_contract as rc


def transfer_plan(root, project, batch, plan):
    project['_path'] = str(root/'project.json')
    evidence = root/'synthetic-source.bin'
    evidence.write_bytes(b'SYNTHETIC source evidence, never actual reviewed footage')
    entries, parents, facts = [], [], []
    elapsed = 0
    for index, event in enumerate(plan['scenes'][0]['events']):
        raw = event['shots'][0]
        raw['size'] = '中景'
        raw['photography'].update(body='fixed', optics='none')
        camera = d.camera_context(dict(raw, motion='fixed', environment=plan['scenes'][0]['environment']), '01')
        photo = copy.deepcopy(camera['photography'])
        for key in ('camera_pos', 'camera_angle', 'dof') + d.columns.NUMERIC_FIELDS:
            photo.pop(key, None)
        photo['subject_ids'] = raw['visible_ids']
        fact_id = 'source_fact_%d' % index
        source_id = 'source_shot_%d' % index
        event_id = 'event_%d' % index
        raw['photography'] = copy.deepcopy(photo)
        raw['source_fact_id'] = fact_id
        position = {'video': pw.ref(evidence, root), 'start': elapsed, 'end': elapsed + raw['duration']}
        elapsed = position['end']
        source_camera = {'size': raw['size'], 'motion': 'fixed', 'angle_key': photo['viewpoint_key'],
                         'camera': '摄影机固定，平视当前可见部位。', 'framing': '；'.join(photo['composition']),
                         'relation': photo['relation'], 'photography': photo}
        facts.append({'id': fact_id, 'status': 'reviewed', 'basis_type': 'source_frame',
                      'source_camera': source_camera})
        parents.append({'id': event_id, 'execution_mode': 'source_transfer',
                        'source_shots': [{'id': source_id, **position}]})
        entries.append({'id': event_id, 'execution_mode': 'source_transfer', 'source_event_ids': [event_id],
                        'unit_ids': event['unit_ids'], 'shots': [{'target': 'EP01_A/shot%02d' % (index + 1),
                         'source_fact_id': fact_id, 'source_shot_id': source_id, 'source_position': position}],
                        'source_speech': [{'unit_id': u['id'], 'source_utterance_id': 'source_'+u['id'],
                                          'speaker': u['speaker'], 'type': u['type']}
                                         for u in batch['story_units'] if u['id'] in event['unit_ids'] and u['type'] != 'action']})
    observation = root/'observations.json'
    parent = root/'analysis-map.json'
    source_map = root/'prompts-map.json'
    pw.write(observation, {'items': facts})
    pw.write(parent, {'protocol': rc.MAP_PROTOCOL, 'project_id': project['project_id'], 'stage': 'analysis', 'entries': parents})
    pw.write(source_map, {'protocol': rc.MAP_PROTOCOL, 'project_id': project['project_id'], 'entries': entries,
                         'parent_maps': [{**pw.ref(parent, root), 'role': 'source_map'}]})
    project['sources']['observations'] = pw.ref(observation, root)
    project['remake'] = {'protocol': rc.PROTOCOL, 'source_map': pw.ref(source_map, root)}
    for event, entry in zip(plan['scenes'][0]['events'], entries):
        raw = event['shots'][0]
        raw['remake_binding'] = {'event_id': entry['id'], 'execution_mode': 'source_transfer',
            'source_fact_id': raw['source_fact_id'], 'source_shot_id': entry['shots'][0]['source_shot_id'],
            'source_map_sha256': project['remake']['source_map']['sha256']}


class RemakeCompose(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='remake-compose-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.p, self.r, self.b, self.n, self.plan = inputs()
        transfer_plan(self.root, self.p, self.b, self.plan)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)

    def test_true_source_fixed_reverse_composes_without_unknown_optics(self):
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        self.assertEqual(len(result['segments'][0]['shots']), 2)
        for shot in result['segments'][0]['shots']:
            self.assertTrue(rc.transfer(shot))
            self.assertEqual(shot['motion'], 'fixed')
            self.assertFalse(set(shot['photography']) & set(d.columns.NUMERIC_FIELDS))
            self.assertIn('摄影机固定', d.columns.lens_text(shot))

    def test_author_context_preserves_verified_route_and_source_camera(self):
        scene = self.plan['scenes'][0]
        first, second = [event['shots'][0] for event in scene['events']]
        current = copy.deepcopy(scene['initial_state'])
        view = d.prepare_shot(first, current, self.n, d.planning_items(self.r)[0], scene,
                              units={u['id']: u for u in self.b['story_units']},
                              project=self.p, root=self.root, previous_camera=None)
        context = view['camera_context']
        self.assertEqual(context['remake_binding'], first['remake_binding'])
        second_view = d.prepare_shot(second, view['state_facts']['end'], self.n,
                    d.planning_items(self.r)[0], scene, units={u['id']:u for u in self.b['story_units']},
                    project=self.p, root=self.root, previous_camera=context)
        self.assertEqual(second_view['motion'], 'fixed')

    def test_current_packing_preview_and_final_compose_keep_source_route(self):
        self.plan['construction_contract'] = d.CURRENT_CONSTRUCTION_CONTRACT
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n,
                                                   construction_contract=d.CURRENT_CONSTRUCTION_CONTRACT)
        preview = d.compose(self.p, self.r, self.b, self.n, self.plan, preview=True)
        self.plan['packing_sha256'] = d.packing_subject(self.plan, preview['segments'])
        self.plan['continuations'] = {seg['id']: {'use': False,
                    'reason': '沿当前源镜真实切点衔接，本段不引用已生成尾帧。'} for seg in preview['segments']}
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        self.assertEqual(result['construction_contract'], d.CURRENT_CONSTRUCTION_CONTRACT)
        self.assertTrue(all(rc.transfer(shot) for seg in result['segments'] for shot in seg['shots']))

    def test_bare_source_label_or_missing_observation_cannot_relax_camera(self):
        for change in ('route', 'observation', 'fact'):
            p = copy.deepcopy(self.p)
            plan = copy.deepcopy(self.plan)
            if change == 'route': p.pop('remake')
            elif change == 'observation': p['sources'].pop('observations')
            else: plan['scenes'][0]['events'][0]['shots'][0]['source_fact_id'] = 'invented'
            plan['input_sha256'] = d.input_subject(p, self.r, self.b, self.n)
            with self.subTest(change=change), self.assertRaises((ValueError, KeyError)):
                d.compose(p, self.r, self.b, self.n, plan)

    def test_redesign_with_missing_camera_parameters_still_rejected(self):
        raw = self.plan['scenes'][0]['events'][0]['shots'][0]
        raw['remake_binding']['execution_mode'] = 'redesign'
        with self.assertRaisesRegex(ValueError, 'DRAFT_EXPLICIT_CAMERA_REQUIRED'):
            d.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_real_source_cut_cannot_be_relabelled_continue_at_authoring(self):
        self.plan['scenes'][0]['events'][1]['shots'][0]['photography']['relation'] = 'continue'
        with self.assertRaisesRegex(ValueError, 'REMAKE_SOURCE_CUT_CHANGED'):
            d.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_map_bytes_change_invalidate_author_input_before_construction(self):
        source_map = pw.resolve(self.p['remake']['source_map'], self.root)
        source_map.write_bytes(source_map.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'DRAFT_INPUT_CHANGED'):
            d.compose(self.p, self.r, self.b, self.n, self.plan)


class RemakeComposeCli(unittest.TestCase):
    setUp = cli_fixture.FirstDraftCliTests.setUp
    save_plan = cli_fixture.FirstDraftCliTests.save_plan
    command = cli_fixture.FirstDraftCliTests.command
    def test_actual_source_transfer_cli_writes_candidate_without_fake_optics(self):
        transfer_plan(self.root, self.p, self.b, self.plan)
        pw.write(self.root/'project.json', self.p)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.save_plan()
        code, result = self.command('--report', str(self.root/'remake-report.json'))
        self.assertEqual(code, 0, result)
        shots = pw.load(self.root/'candidate.json')['segments'][0]['shots']
        self.assertEqual([shot['motion'] for shot in shots], ['fixed', 'fixed'])
        self.assertTrue(all(rc.transfer(shot) for shot in shots))


if __name__ == '__main__':
    unittest.main()
