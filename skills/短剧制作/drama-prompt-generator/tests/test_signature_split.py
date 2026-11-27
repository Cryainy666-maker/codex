"""SYNTHETIC checks for split semantic/presentation signatures. No media acceptance."""
import copy
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w

LEGACY = '1.5.2-a'
SPLIT = '1.6.5-a'


class SplitSignatureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='split-signature-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')

    def tearDown(self):
        self.tmp.cleanup()

    # ── helpers ────────────────────────────────────────────
    def state_path(self):
        return self.root / 'state.json'

    def built(self):
        self.f.reviews()
        out = self.root / 'export'
        result = w.build(self.f.pp, out)
        self.assertEqual(result['status'], 'DRAFT_EXPORT_WRITTEN', result)
        self.assertEqual(w.record_delivery(self.f.pp, self.state_path(), out)['status'],
                         'TEXT_DELIVERY_RECORDED_NOT_MEDIA')
        return out

    def segment_prompt(self, base, seg):
        return base / ('第' + seg['episode'] + '集') / (seg['label'] + '段') / '提示词.txt'

    def mutate_baseline(self, out, name, mutate):
        base = self.root / ('baseline-' + name)
        shutil.copytree(out, base)
        mutate(base)
        return base

    def errors(self, stage='delivery'):
        return {e['code'] for e in w.check(self.f.pp, stage)['errors']}

    # ── 1. display-only change keeps reviews, marks export dirty ──
    def test_display_constant_change_keeps_reviews_and_marks_export_dirty(self):
        out = self.built()
        report = w.check(self.f.pp, 'delivery')
        self.assertEqual(report['signature_schema'], 2)
        self.assertEqual(report['workflow_contract_version'], SPLIT)
        self.assertTrue(report['render_sha256'])
        self.assertTrue(report['rules_sha256'])
        status = w.batch_status(self.f.pp, self.state_path())
        self.assertEqual(status['signature_schema'], 2)
        self.assertEqual({x['status'] for x in status['segments']}, {'current'})
        # per-segment digest uses exactly the same formula as the scoped snapshot
        seg = self.f.b['segments'][0]
        self.assertEqual(w.snapshot(self.f.pp, seg['id'], scope='presentation'),
                         next(x['render_sha256'] for x in status['segments'] if x['segment_id'] == seg['id']))

        semantic = w.snapshot(self.f.pp)
        presentation = w.snapshot(self.f.pp, scope='presentation')
        original = w.MOUTH
        w.MOUTH = original + ' '
        try:
            self.assertEqual(self.errors('delivery'), set())
            self.assertEqual(w.snapshot(self.f.pp), semantic)
            self.assertNotEqual(w.snapshot(self.f.pp, scope='presentation'), presentation)
            status = w.batch_status(self.f.pp, self.state_path())
            self.assertEqual(status['package_status'], 'export_dirty')
            self.assertEqual({x['status'] for x in status['segments']}, {'export_dirty'})
            codes = {e['code'] for e in w.verify_export(self.f.pp, out)['errors']}
            self.assertIn('EXPORT_RENDER_STALE', codes)
            self.assertNotIn('EXPORT_INPUTS_STALE', codes)
        finally:
            w.MOUTH = original
        # facts restored: export is current again and nothing was re-signed
        self.assertEqual(self.errors('delivery'), set())
        self.assertEqual(w.batch_status(self.f.pp, self.state_path())['package_status'], 'current')

    # ── 2. semantic change still stales targets and findings ──
    def test_fact_change_stales_targets_and_findings(self):
        self.built()
        before = {t['target']: t['subject_sha256'] for t in w.continuity_targets(self.f.pp)}
        original = w.MOUTH
        w.MOUTH = original + ' '
        try:
            during = {t['target']: t['subject_sha256'] for t in w.continuity_targets(self.f.pp)}
        finally:
            w.MOUTH = original
        self.assertEqual(before, during)
        self.f.b['segments'][0]['shots'][0]['space'] += '，右手停在门内。'
        self.f.save()
        after = {t['target']: t['subject_sha256'] for t in w.continuity_targets(self.f.pp)}
        changed = [key for key in before if before[key] != after[key]]
        self.assertIn('shot:EP01_A/shot01', changed)
        codes = self.errors('delivery')
        self.assertIn('CONTINUITY_REVIEW_MISSING_OR_STALE', codes)
        self.assertIn('HUMAN_REVIEW_MISSING_OR_STALE', codes)

    # ── 3. render-diff three-way classification ───────────
    def test_render_diff_classifies_additive_redundant_informative(self):
        out = self.built()
        segs = self.f.b['segments']
        self.assertGreaterEqual(len(segs), 2)
        a, b = segs[0], segs[1]

        def drop_character(text):
            # Baseline lacks a character the current render has: pure insertion.
            marker = '分镜01 '
            return text.replace(marker, '分镜01', 1)

        def add_code_prefix(text):
            self.f.p['_path'] = str(self.f.pp)
            scene = next(r['code'] for r in w.segment_rows(self.f.p, self.f.r, self.f.b, b)
                         if r['kind'] == 'scene')
            return text.replace('\n站位：', '\n站位：' + scene + '；', 1)

        def add_meaningful_words(text):
            # Baseline carries wording the current render no longer has: real loss.
            return text.replace('\n站位：', '\n站位：额外说明；', 1)

        additive = self.mutate_baseline(out, 'additive', lambda base: self.segment_prompt(base, a).write_text(
            drop_character(self.segment_prompt(base, a).read_text(encoding='utf-8')), encoding='utf-8'))
        redundant = self.mutate_baseline(out, 'redundant', lambda base: self.segment_prompt(base, b).write_text(
            add_code_prefix(self.segment_prompt(base, b).read_text(encoding='utf-8')), encoding='utf-8'))
        informative = self.mutate_baseline(out, 'informative', lambda base: self.segment_prompt(base, a).write_text(
            add_meaningful_words(self.segment_prompt(base, a).read_text(encoding='utf-8')), encoding='utf-8'))

        diff_additive = w.render_diff(self.f.pp, additive)
        self.assertEqual(diff_additive['segments'][0]['segment_id'], a['id'])
        self.assertEqual(diff_additive['segments'][0]['classification'], 'additive')
        self.assertEqual(diff_additive['classification'], 'additive')

        diff_redundant = w.render_diff(self.f.pp, redundant)
        self.assertEqual([x['segment_id'] for x in diff_redundant['segments']], [b['id']])
        self.assertEqual(diff_redundant['segments'][0]['classification'], 'lossy_redundant')
        self.assertEqual(diff_redundant['classification'], 'lossy_redundant')

        diff_informative = w.render_diff(self.f.pp, informative)
        self.assertEqual(diff_informative['segments'][0]['classification'], 'lossy_informative')
        self.assertEqual(diff_informative['classification'], 'lossy_informative')

    # ── 4. legacy tasks keep the pre-1.6 behaviour ─────────
    def test_contract_version_gate_keeps_legacy_tasks_legacy(self):
        self.f.reviews()
        self.assertTrue(w.split_signatures(self.f.p))
        self.assertNotEqual(w.snapshot(self.f.pp), w.snapshot(self.f.pp, scope='legacy'))
        targets = {t['target']: t['subject_sha256'] for t in w.continuity_targets(self.f.pp)}
        original = w.MOUTH
        w.MOUTH = original + ' '
        try:
            split_after = {t['target']: t['subject_sha256'] for t in w.continuity_targets(self.f.pp)}
        finally:
            w.MOUTH = original
        self.assertEqual(targets, split_after)

        self.f.p['workflow_contract_version'] = LEGACY
        self.f.save()
        self.assertFalse(w.split_signatures(self.f.p))
        self.assertEqual(w.snapshot(self.f.pp), w.snapshot(self.f.pp, scope='legacy'))
        legacy_before = {t['target']: t['subject_sha256'] for t in w.continuity_targets(self.f.pp)}
        w.MOUTH = original + ' '
        try:
            legacy_after = {t['target']: t['subject_sha256'] for t in w.continuity_targets(self.f.pp)}
        finally:
            w.MOUTH = original
        self.assertNotEqual(legacy_before, legacy_after)
        # fact changes must still move a legacy signature: the old composition is intact
        before = w.snapshot(self.f.pp)
        self.f.b['segments'][0]['shots'][0]['space'] += '，右手停在门内。'
        self.f.save()
        self.assertNotEqual(before, w.snapshot(self.f.pp))

    # ── 5. migrate-signatures recomputes, never swaps ─────
    def test_migrate_signatures_carries_and_resets_without_swapping_hashes(self):
        self.f.reviews()
        ledger = w.review_ledger(self.f.pp)
        for row in ledger['items']:
            row['subject_sha256'] = 'a' * 64
        kept = ledger['items'][1]['target']
        ledger['items'][1]['checks']['position'].update(
            status='pass', reason='SYNTHETIC kept judgment signed before the migration')
        tampered = ledger['items'][0]['target']
        ledger['evidence_pool'][tampered]['fields']['current.space'] = 'forged-space'
        source = self.root / 'old-ledger.json'
        w.write(source, ledger)
        out = self.root / 'migrated.json'
        result = w.migrate_signatures(self.f.pp, source, out)
        self.assertEqual(result['status'], 'SIGNATURES_MIGRATED')
        self.assertEqual(result['targets'], len(ledger['items']))
        self.assertEqual((result['carried'], result['reset']), (len(ledger['items']) - 1, 1))
        migrated = w.load(out)
        targets = {t['target']: t for t in w.continuity_targets(self.f.pp)}
        self.assertEqual(set(migrated['evidence_pool']), set(targets))
        for row in migrated['items']:
            key = row['target']
            # identity always comes from the current task, never from the stored hash
            self.assertEqual(row['subject_sha256'], targets[key]['subject_sha256'])
            self.assertEqual(row['migrated']['from_subject_sha256'], 'a' * 64)
        kept_row = next(r for r in migrated['items'] if r['target'] == kept)
        self.assertEqual(kept_row['checks']['position']['status'], 'pass')
        self.assertEqual(kept_row['migrated']['method'], 'stored_fields_and_bindings_equal')
        reset_row = next(r for r in migrated['items'] if r['target'] == tampered)
        self.assertTrue(all(v['status'] == 'pending' for v in reset_row['checks'].values()))
        self.assertEqual(reset_row['migrated']['method'], 'semantic_fields_changed')
        self.assertEqual(migrated['migration']['carried'], result['carried'])

    def test_migration_refuses_legacy_task(self):
        self.f.reviews()
        ledger = w.review_ledger(self.f.pp)
        source = self.root / 'old-ledger.json'
        w.write(source, ledger)
        self.f.p['workflow_contract_version'] = LEGACY
        self.f.save()
        with self.assertRaisesRegex(ValueError, 'MIGRATION_REQUIRES_SPLIT_CONTRACT'):
            w.migrate_signatures(self.f.pp, source, self.root / 'migrated.json')


if __name__ == '__main__':
    unittest.main()
