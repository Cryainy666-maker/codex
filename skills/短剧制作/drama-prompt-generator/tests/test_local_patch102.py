"""SYNTHETIC local-patch tests; no actual review, adoption, media or platform claim."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w
import column_patch as cp


class LocalPatch102(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='local-patch102-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'SYNTHETIC-fixture')
        self.f.synthetic_auto_production = False
        self.f.p['workflow_contract_version'] = '1.6.7-a'
        self.f.save()
        self.f.read()
        shot = self.f.b['segments'][0]['shots'][0]
        shot.setdefault('photography', {})
        items = {item['id']: item for item in self.f.r['items']}
        context = w.column_contract.segment_sound_context(self.f.p, self.f.b, self.f.b['segments'][0])
        shot['photography']['design_review'] = {
            'status': 'reviewed', 'reviewer': 'SYNTHETIC fixture',
            'reason': 'Synthetic fixture only, no production approval',
            'subject_sha256': w.column_contract.design_subject(shot, items, sound_context=context)}
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.read()

    def tearDown(self):
        self.tmp.cleanup()

    def files(self):
        return {name: (self.f.pp.parent / name).read_bytes() for name in cp.NAMES}

    def patch(self, fields=None, mapping=True):
        shot = self.f.b['segments'][0]['shots'][0]
        row = {'target': 'EP01_A/shot01', 'before_sha256': w.object_hash(shot),
               'set': fields if fields is not None else {
                   'picture': 'Inés保持右手持纸，指尖停在签名下方，目光落向纸面。',
                   'end_state': 'Inés仍在门内，右手持纸，目光落向签名。'}}
        if mapping:
            row['fact_mapping'] = 'SYNTHETIC: 原纸张、持物手和签名位置均保留。'
        path = self.root / 'patch.json'
        w.write(path, {'protocol': 'prompt-column-patch/1', 'project_id': self.f.pid,
                       'before': cp.generation(w, self.f.pp), 'shots': [row]})
        return path

    def test_preview_commit_render_stale_idempotence_and_exact_restore(self):
        old_files = self.files()
        before = copy.deepcopy(self.f.b)
        original = before['segments'][0]['shots'][0]
        old_review = copy.deepcopy(original['photography']['design_review'])
        path = self.patch()
        preview = cp.apply(w, self.f.pp, path)
        self.assertEqual('COLUMN_PATCH_PREVIEW_NOT_WRITTEN', preview['status'])
        self.assertFalse(preview['quality_verified_by_tool'])
        self.assertEqual(old_files, self.files())
        backup = self.root / 'backup.json'
        result = cp.apply(w, self.f.pp, path, backup, True)
        self.assertEqual('COLUMN_PATCH_APPLIED_NOT_REVIEWED', result['status'])
        self.assertFalse(result['quality_verified_by_tool'])
        self.f.read()
        current = self.f.b['segments'][0]['shots'][0]
        self.assertEqual(old_review, current['photography']['design_review'])
        self.assertNotEqual(old_review['subject_sha256'], w.column_contract.design_subject(
            current, {item['id']: item for item in self.f.r['items']},
            sound_context=w.column_contract.segment_sound_context(self.f.p, self.f.b, self.f.b['segments'][0])))
        self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', {x['code'] for x in result['findings']})
        for key in ('state_facts', 'speech', 'action_ids', 'sfx', 'duration'):
            self.assertEqual(original.get(key), current.get(key), key)
        self.assertEqual(before['story_units'], self.f.b['story_units'])
        self.assertEqual([(len(s['shots']), [x['duration'] for x in s['shots']]) for s in before['segments']],
                         [(len(s['shots']), [x['duration'] for x in s['shots']]) for s in self.f.b['segments']])
        self.assertEqual({k:v for k,v in original['continuity'].items() if k != 'end_state'},
                         {k:v for k,v in current['continuity'].items() if k != 'end_state'})
        self.f.p['_path'] = str(self.f.pp)
        rendered = w.render_segment(self.f.p, self.f.r, self.f.b, self.f.b['segments'][0])
        successor = rendered.split('分镜02', 1)[1]
        self.assertIn('衔接：上一镜末态：Image1001仍在门内，右手持纸，目光落向签名。', successor)
        exports = w.compile_export(self.f.pp)
        text = '\n'.join(v['text'] for v in exports.values() if v.get('kind') == 'text')
        self.assertIn('Image1001仍在门内，右手持纸，目光落向签名。', text)
        applied = self.files()
        self.assertEqual('COLUMN_PATCH_ALREADY_CURRENT', cp.apply(w, self.f.pp, path)['status'])
        self.assertEqual(applied, self.files())
        self.assertEqual('COLUMN_RESTORED_NOT_REVIEWED', cp.restore(w, self.f.pp, backup, True)['status'])
        self.assertEqual(old_files, self.files())
        self.assertEqual('COLUMN_RESTORE_ALREADY_CURRENT', cp.restore(w, self.f.pp, backup, True)['status'])

    def test_invalid_inputs_never_write_or_create_backup(self):
        cases = ['subject', 'generation', 'mapping', 'blank', 'internal', 'continuity', 'from', 'mode', 'facts', 'state_facts']
        for case in cases:
            with self.subTest(case=case):
                path = self.patch(mapping=case != 'mapping')
                patch = w.load(path)
                row = patch['shots'][0]
                if case == 'subject': row['before_sha256'] = '0' * 64
                elif case == 'generation': patch['before']['batch.json'] = '0' * 64
                elif case == 'blank': row['set']['end_state'] = '  '
                elif case == 'internal': row['set']['end_state'] = 'D:/private/state.txt'
                elif case in ('continuity', 'from', 'mode', 'facts', 'state_facts'):
                    row['set'] = {case: {'end_state': 'x'} if case == 'continuity' else 'x'}
                w.write(path, patch)
                before = self.files()
                backup = self.root / 'bad-backup.json'
                with self.assertRaises(ValueError):
                    cp.apply(w, self.f.pp, path, backup, True)
                self.assertEqual(before, self.files())
                self.assertFalse(backup.exists())

    def test_restore_does_not_overwrite_later_human_edit(self):
        path = self.patch()
        backup = self.root / 'backup.json'
        cp.apply(w, self.f.pp, path, backup, True)
        self.f.read()
        self.f.b['segments'][0]['shots'][0]['picture'] += '；纸张边缘轻微弯曲。'
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        later = self.files()
        with self.assertRaisesRegex(ValueError, 'COLUMN_RESTORE_LATER_EDIT_CONFLICT'):
            cp.restore(w, self.f.pp, backup, True)
        self.assertEqual(later, self.files())


if __name__ == '__main__':
    unittest.main()
