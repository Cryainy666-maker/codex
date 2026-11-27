"""Real construction and delivery paths with synthetic local findings; no auto approval."""
import copy
from pathlib import Path
import tempfile
import unittest

import test_first_draft_cli as cli
from synthetic_intake import make as synthetic_intake

w, d = cli.pw, cli.d


class ShortReviewLifecycle(unittest.TestCase):
    def setUp(self):
        author = cli.FirstDraftCliTests()
        author.setUp()
        self.addCleanup(author.doCleanups)
        self.names = author.n
        temp = tempfile.TemporaryDirectory(prefix='short-review-lifecycle-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        assets = self.root / 'assets.json'
        w.write(assets, {'protocol': 'prompt-assets/1', 'items': author.r['items']})
        self.evidence = self.root / 'SYNTHETIC-review.txt'
        self.evidence.write_text('SYNTHETIC findings only; not human or media acceptance.', encoding='utf-8')
        self.short_evidence = self.root / 'SYNTHETIC-short-review.txt'
        self.short_evidence.write_text('SYNTHETIC short finding only.', encoding='utf-8')
        source = author.root / 'source.json'
        pid = 'synthetic-short-review-lifecycle'
        self.pp = self.root / 'task/project.json'
        w.init_task(self.pp.parent, pid, source, author.root / 'names.json', assets, self.evidence,
                    language='es', code_scheme='legacy/1', intake_path=synthetic_intake(source, pid, 'es'), speech_output=w.GENERATED_SPEECH)
        _, self.p, _, self.r, _, self.b = w.read_task(self.pp)
        self.p['_path'] = str(self.pp)
        self.p['workflow_contract_version'] = '1.6.7-a'
        self.p['config'].update(author.p['config'])
        self.p['config'].update(setting='Fictional room; synthetic test only', target_readers=['spain', 'latin-america'])
        self.p['config']['presentation_version'] = 1
        self.p.pop('speech_presentation_contract', None)
        self.p.pop('narration_cue_contract', None)
        self.p.pop('distinct_shot_contract', None)
        self.p['config'].pop('shot_design_contract', None)
        for key in ('timing_profile', 'visual_rhythm_profile', 'sound_decision_contract', 'continuation_display_version'):
            self.p['config'].pop(key, None)
        self.p['adoption'] = {'version': 'SYNTHETIC', 'basis': 'Synthetic source definition only'}
        self.p['config']['camera_policy'] = {'project_id': pid, 'status': 'reviewed', 'max_seconds': 3,
            'reviewer': 'SYNTHETIC', 'reason': 'Synthetic timing policy only', 'source': w.ref(self.evidence, self.pp.parent)}
        self.r['voice_routes'] = copy.deepcopy(author.r['voice_routes'])
        cli.synthetic_inventory(self.p, self.b, [{'id': 'EP01_A', 'episode': '01', 'people': ['a', 'b']}])
        cli.synthetic_codes(self.p, self.r, self.pp.parent)
        self.save()
        self.plan = copy.deepcopy(author.plan)
        self.plan['project_id'] = pid
        self.plan['scenes'][0]['events'][1]['shots'][0].update(duration=.5, action_seconds=.3)
        self.compose()
        self.key = 'shot:EP01_A/shot02'
        self.ledger = w.review_ledger(self.pp)
        self.row(self.ledger)['short_shot_review'] = {'status': 'reviewed', 'basis': 'source_script',
            'reason': 'SYNTHETIC single screen reaction; no speech window; audit only',
            'evidence': w.ref(self.short_evidence, self.pp.parent)}

    def save(self):
        project = dict(self.p)
        project.pop('_path', None)
        w.save_task(self.pp, project, self.pp.parent / 'resources.json', self.r, self.pp.parent / 'batch.json', self.b)

    def compose(self):
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.names)
        plan_path = self.root / 'plan.json'
        w.write(plan_path, self.plan)
        out = self.root / ('candidate-%s.json' % len(list(self.root.glob('candidate-*.json'))))
        d.run(w, self.pp, plan_path, out)
        self.b = w.load(out)
        cli.synthetic_inventory(self.p, self.b, self.b['coarse_segments'])
        self.save()

    def row(self, ledger):
        return next(row for row in ledger['items'] if row['target'] == self.key)

    def bind(self, ledger):
        path = self.root / 'ledger.json'
        w.write(path, ledger)
        receipt = w.review_bind(self.pp, path, write_changes=True)
        self.assertEqual(receipt['status'], 'REVIEW_BOUND_NOT_APPROVAL')
        _, self.p, _, self.r, _, self.b = w.read_task(self.pp)
        self.p['_path'] = str(self.pp)

    def check(self):
        result = w.check(self.pp, 'delivery')
        self.assertNotIn('INPUT_UNREADABLE_OR_SCHEMA_INVALID', {row['code'] for row in result['errors']})
        return result

    def short_errors(self):
        return [row for row in self.check()['errors'] if row['code'].startswith('SHORT_SHOT')]

    def test_normal_construct_bind_recompose_refresh_keeps_local_finding_only(self):
        self.assertTrue(self.short_errors())
        self.bind(self.ledger)
        self.assertEqual(self.short_errors(), [])
        self.assertIn('CONTINUITY_REVIEW_MISSING_OR_STALE', {row['code'] for row in self.check()['errors']})
        self.compose()
        self.assertTrue(self.short_errors())
        refreshed = w.review_ledger(self.pp, self.ledger)
        self.assertIn(self.key, refreshed['refresh']['retained'])
        self.bind(refreshed)
        self.assertEqual(self.short_errors(), [])
        self.assertEqual(self.b['reviews']['continuity']['status'], 'pending')

    def test_budget_or_actual_phase_change_requires_new_finding(self):
        for field, value in [('action_seconds', .4), ('duration', .6), ('picture', 'Image1004左手举手机停住。')]:
            with self.subTest(field=field):
                original = copy.deepcopy(self.b)
                self.b['segments'][0]['shots'][1][field] = value
                self.save()
                refreshed = w.review_ledger(self.pp, self.ledger)
                self.assertIn(self.key, refreshed['refresh']['recheck'])
                self.assertNotIn('short_shot_review', self.row(refreshed))
                self.b = original
                self.save()
        self.plan['scenes'][0]['events'][0]['shots'][0]['action_phases'][0]['phase'] = 'ongoing'
        self.compose()
        refreshed = w.review_ledger(self.pp, self.ledger)
        self.assertIn(self.key, refreshed['refresh']['recheck'])
        self.assertNotIn('short_shot_review', self.row(refreshed))

    def test_changed_or_missing_evidence_withdraws_only_short_finding(self):
        self.bind(self.ledger)
        self.short_evidence.write_text('SYNTHETIC changed evidence', encoding='utf-8')
        self.assertTrue(any(row['code'] == 'FILE_CHANGED' and row['where'] == 'EP01_A/shot02:short_shot_review'
                            for row in self.check()['errors']))
        refreshed = w.review_ledger(self.pp, self.ledger)
        self.assertIn(self.key, refreshed['refresh']['retained'])
        self.assertNotIn('short_shot_review', self.row(refreshed))
        self.short_evidence.unlink()
        self.assertTrue(any(row['code'] == 'SHORT_SHOT_EVIDENCE_REQUIRED' for row in self.check()['errors']))
        self.assertNotIn('short_shot_review', self.row(w.review_ledger(self.pp, self.ledger)))

    def test_stale_ledger_and_invalid_existing_batch_finding_cannot_be_hidden(self):
        self.bind(self.ledger)
        self.b['segments'][0]['shots'][1]['short_shot_review'] = {'status': 'pending'}
        self.save()
        self.assertTrue(self.short_errors())
        self.b['segments'][0]['shots'][1].pop('short_shot_review')
        self.b['segments'][0]['shots'][1]['action_seconds'] = .4
        self.save()
        self.assertTrue(self.short_errors())

    def test_plan_approval_and_changed_bound_ledger_cannot_supply_finding(self):
        self.plan['scenes'][0]['events'][1]['shots'][0]['short_shot_review'] = self.row(self.ledger)['short_shot_review']
        self.compose()
        self.assertTrue(self.short_errors())
        self.assertNotIn('short_shot_review', self.b['segments'][0]['shots'][1])
        self.bind(w.review_ledger(self.pp, self.ledger))
        self.assertEqual(self.short_errors(), [])
        with (self.root / 'ledger.json').open('a', encoding='utf-8') as stream:
            stream.write('\n ')
        result = self.check()
        self.assertTrue(any(row['code'] == 'FILE_CHANGED' and row['where'] == 'short_shot_review_ledger'
                            for row in result['errors']))
        self.assertTrue(any(row['code'] == 'SHORT_SHOT_REVIEW_REQUIRED' for row in result['errors']))
