"""Directory-local regressions. All transaction/editor data exists in memory only.

Run with the documented Python executable and -B. No jybatch import, external
configuration, project, draft, temporary file, or third-party dependency is used.
"""
from copy import deepcopy
from contextlib import contextmanager, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


BASE = Path(__file__).resolve().parents[1]
# This is the only skill source loaded by this suite. Loading does not run its
# CLI; selected cases call main() with in-memory dependencies only.
SOURCE = (BASE / 'scripts/sound_workflow.py').read_text(encoding='utf-8-sig')
# Historical algorithm checks run only on an in-memory source without the trial gate.
SOURCE = SOURCE.replace("    raise WorkflowError('PORTABLE_TRIAL_WRITE_DISABLED')  # SHARE_TRIAL_GUARD\n", '')


def object_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class MemoryFiles:
    """Virtual paths look local but never cause filesystem I/O."""
    def __init__(self):
        self.files = {}
        self.directories = set()
        self.after_read = None

    def key(self, path):
        return str(Path(path).absolute())

    def put(self, path, value):
        path = Path(path).absolute()
        if not isinstance(value, bytes):
            value = (json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value).encode('utf-8')
        self.files[str(path)] = value
        self.directories.update(str(p) for p in path.parents)

    def read(self, path):
        key = self.key(path)
        if key not in self.files:
            raise AssertionError('Unexpected read outside memory fixtures: ' + key)
        data = self.files[key]
        if self.after_read:
            self.after_read(Path(key))
        return data

    def sha(self, path):
        return hashlib.sha256(self.files[self.key(path)]).hexdigest()

    def load(self, path):
        return json.loads(self.read(path).decode('utf-8-sig'))

    def reference(self, path):
        return {'path': self.key(path), 'sha256': self.sha(path)}

    def scan(self, root):
        root = Path(root).absolute()
        return {Path(p).relative_to(root).as_posix(): hashlib.sha256(b).hexdigest()
                for p, b in self.files.items() if root in Path(p).parents}

    def resolve(self, path, strict=False):
        path = Path(path).absolute()
        if strict and str(path) not in self.files and str(path) not in self.directories:
            raise FileNotFoundError(str(path))
        return path

    def mkdir(self, path, *args, **kwargs):
        path = Path(path).absolute()
        self.directories.update(str(p) for p in (path, *path.parents))

    def rglob(self, path, pattern):
        if pattern != '*':
            raise AssertionError('Unexpected memory glob: ' + pattern)
        path = Path(path).absolute()
        return iter(sorted(Path(p) for p in self.files if path in Path(p).parents))

    def open(self, path, mode='r', *args, **kwargs):
        if mode != 'rb':
            raise AssertionError('Unexpected filesystem open: ' + str(path) + ' ' + mode)
        return io.BytesIO(self.read(path))


class ScopedCase(unittest.TestCase):
    def setUp(self):
        self.fs = MemoryFiles()
        self.w = ModuleType('directory_local_workflow')
        self.w.__file__ = str(BASE / 'scripts/sound_workflow.py')
        exec(compile(SOURCE, self.w.__file__, 'exec'), self.w.__dict__)
        # Patch all Path I/O used by the wrapper. Unknown paths fail rather than
        # falling through to the real filesystem. Pure path operations stay real.
        for method, replacement in {
            'resolve': lambda p, strict=False: self.fs.resolve(p, strict),
            'read_bytes': lambda p: self.fs.read(p),
            'read_text': lambda p, encoding=None, **kw: self.fs.read(p).decode(encoding or 'utf-8'),
            'open': lambda p, *a, **kw: self.fs.open(p, *a, **kw),
            'exists': lambda p: self.fs.key(p) in self.fs.files or self.fs.key(p) in self.fs.directories,
            'is_file': lambda p: self.fs.key(p) in self.fs.files,
            'mkdir': lambda p, *a, **kw: self.fs.mkdir(p, *a, **kw),
            'rglob': lambda p, pattern: self.fs.rglob(p, pattern),
        }.items():
            patcher = patch.object(Path, method, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.w.environment = Mock(side_effect=AssertionError('External environment must not be loaded'))
        self.home = BASE / '_memory_only'


class CommitSnapshotTests(ScopedCase):
    def setUp(self):
        super().setUp()
        self.run = self.home / 'run'
        self.review_path = self.home / 'review.json'
        self.plan = self.home / 'plan.json'
        self.tx_path = self.run / 'transaction/transaction.json'
        self.note = self.home / 'editor_state.txt'
        self.candidate_note = self.home / 'candidate_review.txt'
        for p in (self.note, self.candidate_note):
            self.fs.put(p, 'IN MEMORY ONLY; no editor or actual media')
        self.fs.put(self.plan, {'project': {'id': 'memory-project'}})
        self.fs.put(self.run / 'workflow_state.json', {'kind': 'memory-state'})
        self.fs.put(BASE / 'manifest.json', {'kind': 'memory-manifest'})
        self.fs.put(BASE / 'references/compatibility.json', {'kind': 'memory-config'})
        self.review = {'kind': 'sound_candidate_review', 'binding': 'memory-binding',
                       'project_id': 'memory-project', 'structural_result': 'accepted',
                       'editor_state': 'isolated_test',
                       'editor_state_reference': self.fs.reference(self.note),
                       'candidate_review_reference': self.fs.reference(self.candidate_note)}
        self.fs.put(self.review_path, self.review)
        self.accepted_sha = self.fs.sha(self.review_path)
        self.tx = {'binding': 'memory-binding', 'status': 'STAGED', 'inputs': {}}
        self.fs.put(self.tx_path, self.tx)
        self.save_hook = None
        self.during_write_hook = None
        self.after_commit_hook = None
        self.persisted = False

        def save(path, value):
            self.fs.put(path, value)
            if self.save_hook:
                self.save_hook(Path(path))

        def engine_commit(*args):
            tx = self.fs.load(self.tx_path)
            def check_inputs():
                for path, expected in tx['inputs'].items():
                    self.w.require(self.fs.sha(path) == expected, 'SIMULATED_TRANSACTION_INPUT_CHANGED')
            check_inputs()
            if tx['status'] == 'COMMITTED':
                return {'retry_noop': True}
            # Represent an in-flight write before the final input check. The
            # backing store, write and rollback are all memory-only test doubles.
            self.persisted = True
            tx['written'] = ['memory-only-sound-object']
            self.fs.put(self.tx_path, tx)
            try:
                if self.during_write_hook:
                    self.during_write_hook()
                check_inputs()
            except self.w.WorkflowError:
                self.persisted = False
                tx.update(status='ROLLED_BACK', self_writes_rolled_back=True, full_baseline_restored=True)
                self.fs.put(self.tx_path, tx)
                raise
            tx['status'] = 'COMMITTED'
            self.fs.put(self.tx_path, tx)
            # This hook must run after COMMITTED is persisted and after all
            # simulated in-flight transaction checks, immediately before return.
            if self.after_commit_hook:
                self.after_commit_hook()
            return {'retry_noop': False}

        self.engine_commit = Mock(side_effect=engine_commit)
        self.env = {'manifest': {'files_sha256': {}},
                    'storage': SimpleNamespace(save=save),
                    'engine': SimpleNamespace(commit_prepared=self.engine_commit)}
        self.w.frozen = Mock(side_effect=lambda *a, **kw: (
            self.env, self.run, {'inputs': {}},
            {'plan': str(self.plan), 'runtime': 'unused-memory-runtime'}, self.fs.load(self.tx_path)))
        self.w.verify = Mock(return_value={'status': 'SAVED_NATIVE_PASS_MEDIA_REVIEW_PENDING'})

    def reject_review(self):
        changed = dict(self.review, structural_result='needs_revision')
        self.fs.put(self.review_path, changed)

    def assert_prewrite_block(self):
        with self.assertRaises(self.w.WorkflowError):
            self.w.commit(self.run, self.review_path)
        self.assertFalse(self.persisted)
        self.engine_commit.assert_not_called()
        self.w.verify.assert_not_called()

    def test_accepted_snapshot_is_the_exact_transaction_input(self):
        result = self.w.commit(self.run, self.review_path)
        self.assertEqual(result['status'], 'SAVED_NATIVE_PASS_MEDIA_REVIEW_PENDING')
        tx = self.fs.load(self.tx_path)
        self.assertEqual(tx['fixed_workflow_commit_guard'][str(self.review_path)], self.accepted_sha)
        self.assertTrue(self.persisted)

    def test_same_committed_review_can_retry_without_rewriting(self):
        self.w.commit(self.run, self.review_path)
        tx_before = self.fs.read(self.tx_path)
        self.persisted = False
        result = self.w.commit(self.run, self.review_path)
        self.assertTrue(result['retry_noop'])
        self.assertFalse(self.persisted)
        self.assertEqual(self.fs.read(self.tx_path), tx_before)

    def test_committed_review_cannot_be_replaced_with_a_new_accepted_review(self):
        self.w.commit(self.run, self.review_path)
        tx_before = self.fs.read(self.tx_path)
        self.fs.put(self.review_path, dict(self.review, extra='a different review'))
        self.engine_commit.reset_mock()
        self.w.verify.reset_mock()
        self.persisted = False
        self.assert_prewrite_block()
        self.assertEqual(self.fs.read(self.tx_path), tx_before)

    def test_change_immediately_after_snapshot_read_blocks_before_commit(self):
        def changed(path):
            if path == self.review_path:
                self.fs.after_read = None
                self.reject_review()
        self.fs.after_read = changed
        self.assert_prewrite_block()

    def test_change_while_validating_editor_evidence_blocks_before_commit(self):
        original = self.w.checked_ref
        changed = False
        def checked(value):
            nonlocal changed
            result = original(value)
            if value['path'] == str(self.note) and not changed:
                changed = True
                self.reject_review()
            return result
        self.w.checked_ref = checked
        self.assert_prewrite_block()

    def test_change_after_guard_save_blocks_before_engine_call(self):
        self.save_hook = lambda path: self.reject_review() if path == self.tx_path else None
        self.assert_prewrite_block()

    def test_changed_candidate_evidence_remains_blocked(self):
        self.fs.put(self.candidate_note, 'changed review evidence')
        self.assert_prewrite_block()

    def test_rejected_review_never_reaches_commit(self):
        self.reject_review()
        self.assert_prewrite_block()

    def test_utf8_bom_is_hashed_and_parsed_from_the_same_bytes(self):
        self.fs.put(self.review_path, b'\xef\xbb\xbf' + self.fs.read(self.review_path))
        self.accepted_sha = self.fs.sha(self.review_path)
        self.test_accepted_snapshot_is_the_exact_transaction_input()

    def test_post_commit_change_still_reports_failure_without_new_evidence(self):
        observed = []
        def after_commit():
            observed.append((self.fs.load(self.tx_path)['status'], self.persisted))
            self.reject_review()
        self.after_commit_hook = after_commit
        with self.assertRaisesRegex(self.w.WorkflowError, 'REVIEW_CHANGED_DURING_COMMIT'):
            self.w.commit(self.run, self.review_path)
        self.assertEqual(observed, [('COMMITTED', True)])
        self.assertTrue(self.persisted)
        self.assertNotIn(str(self.run / 'workflow_commit_evidence.json'), self.fs.files)
        self.w.verify.assert_not_called()

    def call_commit_main(self):
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = self.w.main(['commit', '--run', str(self.run), '--review', str(self.review_path)])
        return exit_code, json.loads(output.getvalue())

    def test_during_write_change_rolls_back_and_reports_actual_state(self):
        observed = []
        def during_write():
            tx = self.fs.load(self.tx_path)
            observed.append((tx['status'], self.persisted, bool(tx['written'])))
            self.reject_review()
        self.during_write_hook = during_write
        code, result = self.call_commit_main()
        self.assertEqual(observed, [('STAGED', True, True)])
        self.assertEqual(code, 1)
        self.assertEqual(result['actual_transaction_status'], 'ROLLED_BACK')
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertTrue(result['write_attempted'])
        self.assertTrue(result['self_writes_rolled_back'])
        self.assertFalse(result['target_draft_written'])
        self.assertFalse(self.persisted)
        self.assertTrue(self.fs.load(self.tx_path)['full_baseline_restored'])
        self.assertNotIn(str(self.run / 'workflow_commit_evidence.json'), self.fs.files)
        self.w.verify.assert_not_called()

    def test_after_commit_change_reports_committed_verification_blocked(self):
        observed = []
        def after_commit():
            observed.append((self.fs.load(self.tx_path)['status'], self.persisted))
            self.reject_review()
        self.after_commit_hook = after_commit
        code, result = self.call_commit_main()
        self.assertEqual(observed, [('COMMITTED', True)])
        self.assertEqual(code, 1)
        self.assertEqual(result['actual_transaction_status'], 'COMMITTED')
        self.assertEqual(result['status'], 'COMMITTED_VERIFICATION_BLOCKED')
        self.assertTrue(result['write_attempted'])
        self.assertTrue(result['target_draft_written'])
        self.assertFalse(result['self_writes_rolled_back'])
        self.assertTrue(self.persisted)
        self.assertNotIn(str(self.run / 'workflow_commit_evidence.json'), self.fs.files)
        self.w.verify.assert_not_called()


class AuditedJsonShaTests(ScopedCase):
    def setUp(self):
        super().setUp()
        self.path = self.home / 'snapshot.json'
        self.document = {'kind': 'memory-json-snapshot'}
        self.fs.put(self.path, self.document)

    def test_omitted_expected_sha_still_allows_an_unlinked_snapshot(self):
        audit = {}
        self.assertEqual(self.w.audited_json(self.path, audit), self.document)
        self.assertEqual(audit[str(self.path)], self.fs.reference(self.path))

    def test_explicit_null_is_rejected_before_source_read(self):
        audit = {}
        self.fs.after_read = Mock()
        with self.assertRaisesRegex(self.w.WorkflowError, 'EXPECTED_SHA256_INVALID'):
            self.w.audited_json(self.path, audit, expected_sha=None)
        self.fs.after_read.assert_not_called()
        self.assertEqual(audit, {})

    def test_matching_hash_uses_one_byte_snapshot_and_keeps_its_identity(self):
        audit = {}
        original_sha = self.fs.sha(self.path)
        reads = []
        def changed(path):
            if path == self.path:
                reads.append(path)
                self.fs.put(path, {'kind': 'later rewrite'})
        self.fs.after_read = changed
        self.assertEqual(self.w.audited_json(self.path, audit, expected_sha=original_sha), self.document)
        self.assertEqual(reads, [self.path])
        self.assertEqual(audit[str(self.path)]['sha256'], original_sha)
        with self.assertRaisesRegex(self.w.WorkflowError, 'REFERENCED_INPUT_CHANGED'):
            self.w.check_audited_inputs(audit)

    def test_wrong_well_formed_hash_is_rejected_without_recording_evidence(self):
        audit = {}
        with self.assertRaisesRegex(self.w.WorkflowError, 'REFERENCED_INPUT_CHANGED'):
            self.w.audited_json(self.path, audit, expected_sha='0' * 64)
        self.assertEqual(audit, {})

    def test_mixed_case_expected_sha_preserves_the_source_and_canonical_identity(self):
        before = self.fs.read(self.path)
        actual_sha = self.fs.sha(self.path)
        mixed = ''.join(c.upper() if i % 2 else c for i, c in enumerate(actual_sha))
        self.assertNotEqual(mixed, actual_sha)
        self.assertNotEqual(mixed, actual_sha.upper())
        audit = {}
        self.assertEqual(self.w.audited_json(self.path, audit, expected_sha=mixed), self.document)
        self.assertEqual(audit[str(self.path)], self.fs.reference(self.path))
        self.assertEqual(self.fs.read(self.path), before)


class AdapterProofTests(ScopedCase):
    def setUp(self):
        super().setUp()
        self.compiled = self.home / 'compiled'
        self.original = self.home / 'original-project'
        self.target = self.home / 'adapted-project'
        self.fs.mkdir(self.original)
        self.work = self.home / 'adapter-evidence'
        self.output = self.home / 'audit-output'
        self.actual_tx_dir = self.work / 'actual_transaction'
        self.receipt_path = self.work / 'adapter_receipt.json'
        self.mapping_path = self.work / 'mapping.json'
        self.mirrors = ['draft.json', 'mirrors/draft.json']
        self.metadata_rel = 'draft_meta_info.json'
        self.audio_rel = 'Resources/music.wav'
        self.baseline = {'id': 'memory-timeline', 'tracks': [{'id': 'picture', 'type': 'video', 'label': 'original'}],
                         'materials': {'audios': []}, 'source_path': str(self.original / 'inputs/video.mp4')}
        self.track = {'id': 'owned-sound', 'type': 'audio', 'segments': [{'id': 'cue'}]}
        self.materials = {'audios': [{'id': 'audio', 'path': str(self.original / self.audio_rel)}]}
        self.candidate = deepcopy(self.baseline)
        self.candidate['tracks'].append(deepcopy(self.track))
        self.candidate['materials'] = deepcopy(self.materials)
        self.metadata = {'id': 'memory-project', 'root': str(self.original), 'title': 'Original title'}
        # Both exact root fields and descendant paths may be remapped; no other
        # metadata edits are permitted.
        self.metadata['source'] = str(self.original / 'inputs/video.mp4')
        original_owned = [{'timeline_id': 'memory-timeline', 'track': self.track, 'materials': self.materials,
                           'track_sha256': object_hash(self.track), 'materials_sha256': object_hash(self.materials)}]
        original_receipt = {'project_id': 'memory-project', 'root': str(self.original), 'owned_objects': original_owned}
        self.fs.put(self.compiled / 'ownership_receipt.json', original_receipt)
        self.remap = lambda x: self.w.remap_root(x, self.original, self.target)
        owned = self.remap(original_owned)
        for row in owned:
            row['track_sha256'] = object_hash(row['track'])
            row['materials_sha256'] = object_hash(row['materials'])
        self.ep = {'episode': 1, 'timeline_id': 'memory-timeline', 'timeline_files': self.mirrors}
        self.plan_path = self.compiled / 'plan.json'
        self.runtime_path = self.compiled / 'runtime.json'
        self.requirements_path = self.compiled / 'requirements.json'
        self.fs.put(self.plan_path, {'episodes': [self.ep], 'project': {
            'metadata_file': self.metadata_rel, 'metadata_identity': {'id': 'memory-project'}}})
        self.fs.put(self.runtime_path, {'kind': 'memory-codec'})
        self.fs.put(self.requirements_path, {'rule_sources': []})
        self.prepared = {'plan': str(self.plan_path), 'runtime': str(self.runtime_path),
                         'requirements': str(self.requirements_path), 'binding': 'compiled-binding'}
        self.fs.put(self.compiled / 'prepared.json', self.prepared)
        self.compiled_tx = {'root': str(self.original), 'binding': 'compiled-binding', 'before': {}, 'files': {}}
        self.tx = {'root': str(self.target), 'binding': 'adapter-binding', 'status': 'COMMITTED',
                   'before': {}, 'files': {}, 'intent': None}
        before = {r: self.baseline for r in self.mirrors}
        before.update({self.metadata_rel: self.metadata, 'unmodified.txt': b'user-owned bytes'})
        after = {r: self.candidate for r in self.mirrors}
        after.update({self.metadata_rel: self.metadata, self.audio_rel: b'complete original audio'})
        for relative, value in before.items():
            for tx, directory in ((self.compiled_tx, self.compiled / 'transaction'), (self.tx, self.actual_tx_dir)):
                backup = directory / 'stored-baseline' / relative
                self.fs.put(backup, value)
                tx['before'][relative] = self.fs.sha(backup)
            self.fs.put(self.target / relative, value)
        self.mapping = {'binding': 'adapter-binding', 'actual_transaction': str(self.actual_tx_dir), 'files': {},
                        'candidate': str(self.work / 'candidate.json'), 'expected_base': str(self.work / 'base.json'),
                        'metadata': str(self.work / 'metadata.json')}
        for relative, value in after.items():
            compiled_staged = self.compiled / 'transaction/staged' / relative
            actual_staged = self.actual_tx_dir / 'staged' / relative
            self.fs.put(compiled_staged, value)
            self.compiled_tx['files'][relative] = self.fs.sha(compiled_staged)
            self.fs.put(actual_staged, self.remap(value))
            self.tx['files'][relative] = self.fs.sha(actual_staged)
            self.fs.put(self.target / relative, self.remap(value))
            mapped = self.work / ('mapped-' + relative.replace('/', '-'))
            self.fs.put(mapped, self.remap(value))
            self.mapping['files'][relative] = str(mapped)
        self.fs.put(self.mapping['candidate'], self.remap(self.candidate))
        self.fs.put(self.mapping['expected_base'], self.remap(self.baseline))
        self.fs.put(self.mapping['metadata'], self.remap(self.metadata))
        self.source = {'kind': 'single_episode_task_adapter_receipt', 'not_registered_as_old_program_commit': True,
                       'root': str(self.target), 'project_id': 'memory-project', 'timeline': 'memory-timeline',
                       'owned_objects': owned}
        self.sync()
        self.native_check = Mock(side_effect=self.preservation_check)
        self.registry = self.home / 'memory-registry'
        self.registry_call = Mock(return_value=self.registry)
        self.codec_read = Mock(side_effect=lambda path, *args: (self.fs.load(path), False))
        self.env = {'storage': SimpleNamespace(
            save=self.fs.put, scan=self.fs.scan, object_hash=object_hash,
            inside=lambda root, relative: Path(root) / relative,
            verify_backups_and_staging=Mock()),
            'engine': SimpleNamespace(check_episode_identity=Mock(), required_mirrors=Mock(return_value=set(self.mirrors)),
                                      registry=self.registry_call),
            'native': SimpleNamespace(preservation_check=self.native_check),
            'codec': SimpleNamespace(read=self.codec_read)}
        self.w.environment = Mock(return_value=self.env)
        self.w.adapter_compilation = Mock(return_value=(self.prepared, self.compiled_tx, []))

    def sync(self):
        self.tx['written'] = list(self.tx['files'])
        self.tx['after'] = dict(self.tx['before'], **self.tx['files'])
        self.fs.put(self.actual_tx_dir / 'transaction.json', self.tx)
        self.fs.put(self.compiled / 'transaction/transaction.json', self.compiled_tx)
        self.source['committed_transaction'] = self.fs.reference(self.actual_tx_dir / 'transaction.json')
        self.fs.put(self.receipt_path, self.source)
        self.fs.put(self.mapping_path, self.mapping)

    def preservation_check(self, base, candidate, owned):
        protected = deepcopy(candidate)
        ids = {x['track']['id'] for x in owned}
        protected['tracks'] = [t for t in protected['tracks'] if t['id'] not in ids]
        protected['materials']['audios'] = []
        self.w.require(protected == base, 'MEMORY_PROTECTED_CONTENT_CHANGED')

    def adopt(self, register=False):
        return self.w.adopt_adapter(self.receipt_path, self.compiled, self.mapping_path, self.output, register=register)

    def assert_adoption_blocked(self, pattern='ADOPTION_'):
        target_before = self.fs.scan(self.target)
        with self.assertRaisesRegex(self.w.WorkflowError, pattern):
            self.adopt(register=True)
        self.registry_call.assert_not_called()
        self.assertNotIn(str(self.output / 'ownership_receipt.json'), self.fs.files)
        self.assertEqual(self.fs.scan(self.target), target_before)

    def replace_live(self, relative, value):
        for path in (self.target / relative, self.actual_tx_dir / 'staged' / relative,
                     Path(self.mapping['files'][relative])):
            self.fs.put(path, value)
        self.tx['files'][relative] = self.fs.sha(self.target / relative)

    def test_exact_root_remap_is_accepted_without_registration_or_target_writes(self):
        before = self.fs.scan(self.target)
        result = self.adopt()
        self.assertEqual(result['status'], 'AUDIT_CANDIDATE_READY_NOT_REGISTERED')
        self.assertFalse(result['registry_written'])
        self.registry_call.assert_not_called()
        self.assertEqual(self.fs.scan(self.target), before)

    def test_root_remap_handles_both_path_separators_and_not_similar_prefixes(self):
        for separator in ('/', '\\'):
            old = str(self.original).replace('\\', separator)
            new = str(self.target).replace('\\', separator)
            value = {'root': old, 'child': old + separator + 'asset.wav', 'similar': old + '-other'}
            self.assertEqual(self.remap(value), {
                'root': new, 'child': new + separator + 'asset.wav', 'similar': old + '-other'})

    def test_verified_adoption_registers_only_in_memory_state(self):
        before = self.fs.scan(self.target)
        result = self.adopt(register=True)
        self.assertEqual(result['status'], 'REGISTERED_ADOPTION')
        self.assertEqual(self.fs.scan(self.target), before)

    def test_self_consistent_forged_candidate_and_base_are_rejected(self):
        candidate = self.remap(self.candidate)
        candidate['tracks'][0]['label'] = 'unauthorized picture change'
        baseline = self.remap(self.baseline)
        baseline['tracks'][0]['label'] = 'unauthorized picture change'
        self.fs.put(self.mapping['candidate'], candidate)
        self.fs.put(self.mapping['expected_base'], baseline)
        for relative in self.mirrors:
            self.replace_live(relative, candidate)
        self.sync()
        self.assert_adoption_blocked('ADOPTION_CANDIDATE_NOT_COMPILED_ROOT_REMAP')

    def test_actual_transaction_cannot_hide_a_different_prior_baseline(self):
        baseline = deepcopy(self.baseline)
        baseline['tracks'][0]['label'] = 'different prior picture'
        for relative in self.mirrors:
            backup = self.actual_tx_dir / 'stored-baseline' / relative
            self.fs.put(backup, baseline)
            self.tx['before'][relative] = self.fs.sha(backup)
        self.sync()
        self.assert_adoption_blocked('ADOPTION_ACTUAL_BASELINE_DIFFERS_FROM_COMPILER')

    def test_supplied_baseline_must_equal_the_authenticated_compiled_baseline(self):
        baseline = self.remap(self.baseline)
        baseline['tracks'][0]['label'] = 'forged baseline'
        self.fs.put(self.mapping['expected_base'], baseline)
        self.assert_adoption_blocked('ADOPTION_BASELINE_NOT_COMPILED_ROOT_REMAP')

    def test_metadata_changes_beyond_root_remap_are_rejected(self):
        metadata = self.remap(self.metadata)
        metadata['title'] = 'unrelated title edit'
        self.fs.put(self.mapping['metadata'], metadata)
        self.replace_live(self.metadata_rel, metadata)
        self.sync()
        self.assert_adoption_blocked('ADOPTION_METADATA_NOT_COMPILED_ROOT_REMAP')

    def test_extra_transaction_write_is_rejected(self):
        relative = 'unrelated-new-file.txt'
        mapped = self.work / relative
        self.fs.put(mapped, b'unrelated edit')
        self.fs.put(self.target / relative, b'unrelated edit')
        self.fs.put(self.actual_tx_dir / 'staged' / relative, b'unrelated edit')
        self.mapping['files'][relative] = str(mapped)
        self.tx['files'][relative] = self.fs.sha(mapped)
        self.sync()
        self.assert_adoption_blocked('ADOPTION_COMPILED_FILE_SET_MISMATCH')

    def test_extra_prior_file_is_rejected(self):
        relative = 'unrelated-prior-file.txt'
        self.fs.put(self.target / relative, b'extra prior file')
        self.tx['before'][relative] = self.fs.sha(self.target / relative)
        self.sync()
        self.assert_adoption_blocked('ADOPTION_COMPILED_BASELINE_FILE_SET_MISMATCH')

    def test_changed_unmodified_prior_file_is_rejected(self):
        relative = 'unmodified.txt'
        self.fs.put(self.target / relative, b'different user file')
        self.tx['before'][relative] = self.fs.sha(self.target / relative)
        self.sync()
        self.assert_adoption_blocked('ADOPTION_UNRELATED_BASELINE_CHANGED')

    def test_missing_compiled_baseline_backup_is_rejected(self):
        for relative in self.mirrors:
            del self.fs.files[str(self.compiled / 'transaction/stored-baseline' / relative)]
        self.assert_adoption_blocked('ADOPTION_AUTHENTICATED_BASELINE_MISSING')

    def test_staged_compiler_bytes_must_match_authenticated_hash(self):
        for relative in self.mirrors:
            self.fs.put(self.compiled / 'transaction/staged' / relative, {'id': 'tampered'})
        self.assert_adoption_blocked('ADOPTION_AUTHENTICATED_SOURCE_CHANGED')

    def test_evidence_references_remain_the_audited_byte_identities(self):
        expected = {'adapter_receipt': self.fs.reference(self.receipt_path),
                    'compiled_receipt': self.fs.reference(self.compiled / 'ownership_receipt.json'),
                    'compiled_prepared': self.fs.reference(self.compiled / 'prepared.json'),
                    'committed_transaction': self.fs.reference(self.actual_tx_dir / 'transaction.json'),
                    'mapping': self.fs.reference(self.mapping_path)}
        self.adopt(register=True)
        receipt = self.fs.load(self.output / 'ownership_receipt.json')
        certificate = self.fs.load(self.output / 'adoption_certificate.json')
        self.assertEqual(receipt['evidence'], expected)
        self.assertEqual(certificate['evidence'], expected)
        self.assertEqual(receipt['audited_inputs'], certificate['audited_inputs'])
        for item in receipt['audited_inputs']:
            self.assertEqual(item['sha256'], self.fs.sha(item['path']))

    def test_mapping_change_immediately_after_its_read_is_not_rehashed_as_evidence(self):
        def after_read(path):
            if path == self.mapping_path:
                self.fs.after_read = None
                self.fs.put(path, 'rewritten after original mapping bytes were read')
        self.fs.after_read = after_read
        self.assert_adoption_blocked('REFERENCED_INPUT_CHANGED|ADOPTION_AUDIT_INPUT_CHANGED')

    def test_committed_transaction_reference_cannot_be_replaced_before_parsing(self):
        tx_path = self.actual_tx_dir / 'transaction.json'
        current = self.fs.load(tx_path)
        # Same transaction semantics but different bytes: its receipt SHA is old.
        self.fs.put(tx_path, json.dumps(current, indent=4).encode())
        self.assert_adoption_blocked('REFERENCED_INPUT_CHANGED')

    def test_mapping_change_while_certificate_is_saved_blocks_registration(self):
        original_sha = self.fs.sha(self.mapping_path)
        def save(path, value):
            self.fs.put(path, value)
            if Path(path) == self.output / 'adoption_certificate.json':
                self.fs.put(self.mapping_path, 'changed just before registration')
        self.env['storage'].save = save
        with self.assertRaisesRegex(self.w.WorkflowError, 'REFERENCED_INPUT_CHANGED'):
            self.adopt(register=True)
        self.registry_call.assert_not_called()
        self.assertNotIn(str(self.output / 'adoption_report.json'), self.fs.files)
        receipt = self.fs.load(self.output / 'ownership_receipt.json')
        self.assertEqual(receipt['evidence']['mapping']['sha256'], original_sha)

    def test_readonly_audit_also_rechecks_evidence_before_ready_report(self):
        def save(path, value):
            self.fs.put(path, value)
            if Path(path) == self.output / 'adoption_certificate.json':
                self.fs.put(self.receipt_path, 'changed before readonly report')
        self.env['storage'].save = save
        with self.assertRaisesRegex(self.w.WorkflowError, 'REFERENCED_INPUT_CHANGED'):
            self.adopt()
        self.registry_call.assert_not_called()
        self.assertNotIn(str(self.output / 'adoption_report.json'), self.fs.files)

    def test_compilation_authentication_must_return_the_frozen_documents(self):
        def authenticate(*args):
            different = dict(self.prepared, unreviewed_change=True)
            self.fs.put(self.compiled / 'prepared.json', different)
            return different, self.compiled_tx, []
        self.w.adapter_compilation.side_effect = authenticate
        self.assert_adoption_blocked('ADOPTION_AUDIT_INPUT_CHANGED:compilation')

    def test_late_external_audio_change_is_preserved_and_not_registered(self):
        original_scan = self.env['storage'].scan
        calls = 0
        def scan(root):
            nonlocal calls
            current = original_scan(root)
            calls += 1
            if calls == 2:
                self.fs.put(self.target / self.audio_rel, b'external audio edit')
            return current
        self.env['storage'].scan = scan
        with self.assertRaisesRegex(self.w.WorkflowError, 'REFERENCED_INPUT_CHANGED'):
            self.adopt(register=True)
        self.registry_call.assert_not_called()
        self.assertNotIn(str(self.output / 'ownership_receipt.json'), self.fs.files)
        self.assertEqual(self.fs.read(self.target / self.audio_rel), b'external audio edit')

    def test_registration_rechecks_after_reading_an_existing_certificate(self):
        original_save = self.env['storage'].save
        existing = {}
        def save(path, value):
            original_save(path, value)
            if Path(path) == self.output / 'adoption_certificate.json':
                destination = self.registry / (value['receipt_sha256'] + '.json')
                self.fs.put(destination, value)
                existing['path'] = destination
                existing['bytes'] = self.fs.read(destination)
        self.env['storage'].save = save
        original_load = self.w.load
        def load(path):
            value = original_load(path)
            if Path(path) == existing.get('path'):
                self.fs.put(self.mapping_path, 'changed while comparing existing registration')
            return value
        self.w.load = load
        with self.assertRaisesRegex(self.w.WorkflowError, 'REFERENCED_INPUT_CHANGED'):
            self.adopt(register=True)
        self.assertEqual(self.fs.read(existing['path']), existing['bytes'])
        self.assertNotIn(str(self.output / 'adoption_report.json'), self.fs.files)


def transaction_sha_case(name, value, *, correct=False, missing=False):
    def test(self):
        tx_path = self.actual_tx_dir / 'transaction.json'
        actual_sha = self.fs.sha(tx_path)
        if missing:
            del self.source['committed_transaction']['sha256']
        else:
            supplied = actual_sha
            if name == 'correct_uppercase':
                supplied = actual_sha.upper()
            elif name == 'correct_mixed_case':
                supplied = ''.join(c.upper() if i % 2 else c for i, c in enumerate(actual_sha))
            self.source['committed_transaction']['sha256'] = supplied if correct else deepcopy(value)
        self.fs.put(self.receipt_path, self.source)
        source_bytes = self.fs.read(self.receipt_path)
        tx_reads = []
        self.fs.after_read = lambda path: tx_reads.append(path) if path == tx_path else None
        before = self.fs.scan(self.target)
        for register in (False, True):
            with self.subTest(register=register):
                self.output = self.home / ('sha-' + name + ('-registered' if register else '-readonly'))
                if correct:
                    result = self.adopt(register=register)
                    expected = 'REGISTERED_ADOPTION' if register else 'AUDIT_CANDIDATE_READY_NOT_REGISTERED'
                    self.assertEqual(result['status'], expected)
                    self.assertEqual(result['registry_written'], register)
                    receipt = self.fs.load(self.output / 'ownership_receipt.json')
                    self.assertEqual(receipt['evidence']['committed_transaction'], self.fs.reference(tx_path))
                else:
                    error = 'REFERENCED_INPUT_CHANGED' if name == 'wrong_hash' else 'EXPECTED_SHA256_INVALID'
                    with self.assertRaisesRegex(self.w.WorkflowError, error):
                        self.adopt(register=register)
                    self.registry_call.assert_not_called()
                    self.codec_read.assert_not_called()
                    self.assertFalse(self.output.exists())
                    if name != 'wrong_hash':
                        self.assertEqual(tx_reads, [])
                self.assertEqual(self.fs.scan(self.target), before)
                self.assertEqual(self.fs.read(self.receipt_path), source_bytes)
    test.__name__ = 'test_transaction_sha_' + name
    return test


for _name, _value in (
        ('null', None), ('empty_string', ''), ('whitespace', ' ' * 64),
        ('boolean_false', False), ('boolean_true', True), ('integer', 42), ('float', 1.5),
        ('array', []), ('object', {}), ('short_hex', 'a' * 63), ('long_hex', 'a' * 65),
        ('non_hex', 'g' * 64), ('wrong_hash', '0' * 64),
        ('unicode_hex_lookalike', 'Ａ' * 64), ('embedded_space', 'a' * 31 + ' ' + 'a' * 32),
        ('trailing_newline', 'a' * 63 + '\n'), ('leading_whitespace', ' ' + 'a' * 63)):
    setattr(AdapterProofTests, 'test_transaction_sha_' + _name, transaction_sha_case(_name, _value))
setattr(AdapterProofTests, 'test_transaction_sha_missing_field', transaction_sha_case('missing_field', None, missing=True))
for _name in ('correct_lowercase', 'correct_uppercase', 'correct_mixed_case'):
    setattr(AdapterProofTests, 'test_transaction_sha_' + _name, transaction_sha_case(_name, None, correct=True))


def late_evidence_change_case(which):
    def test(self):
        paths = {
            'adapter_receipt': self.receipt_path,
            'compiled_receipt': self.compiled / 'ownership_receipt.json',
            'compiled_prepared': self.compiled / 'prepared.json',
            'compiled_transaction': self.compiled / 'transaction/transaction.json',
            'committed_transaction': self.actual_tx_dir / 'transaction.json',
            'mapping': self.mapping_path,
            'compiled_plan': self.plan_path,
            'compiled_runtime': self.runtime_path,
            'compiled_requirements': self.requirements_path,
            'mapping_candidate': Path(self.mapping['candidate']),
            'mapping_baseline': Path(self.mapping['expected_base']),
            'mapping_metadata': Path(self.mapping['metadata']),
            'mapped_source': Path(self.mapping['files'][self.mirrors[0]]),
            'compiled_candidate': self.compiled / 'transaction/staged' / self.mirrors[0],
            'compiled_baseline': self.compiled / 'transaction/stored-baseline' / self.mirrors[0],
            'adapter_baseline': self.actual_tx_dir / 'stored-baseline' / self.mirrors[0],
        }
        original_scan = self.env['storage'].scan
        calls = 0
        def scan(root):
            nonlocal calls
            current = original_scan(root)
            calls += 1
            if calls == 2:
                self.fs.put(paths[which], 'unchecked rewrite after the final target scan')
            return current
        self.env['storage'].scan = scan
        self.assert_adoption_blocked('REFERENCED_INPUT_CHANGED|ADOPTION_AUDIT_INPUT_CHANGED')
        self.assertEqual(calls, 2)
    test.__name__ = 'test_late_change_of_' + which + '_blocks_registration'
    return test


for _which in ('adapter_receipt', 'compiled_receipt', 'compiled_prepared', 'compiled_transaction',
               'committed_transaction', 'mapping', 'compiled_plan', 'compiled_runtime',
               'compiled_requirements', 'mapping_candidate', 'mapping_baseline', 'mapping_metadata', 'mapped_source',
               'compiled_candidate', 'compiled_baseline', 'adapter_baseline'):
    setattr(AdapterProofTests, 'test_late_change_of_' + _which + '_blocks_registration', late_evidence_change_case(_which))


def malformed_sha_boundary_case(name, value):
    def test(self):
        before = dict(self.fs.files)
        audit = {}
        self.fs.after_read = Mock()
        with self.assertRaisesRegex(self.w.WorkflowError, 'EXPECTED_SHA256_INVALID'):
            self.w.audited_json(self.path, audit, expected_sha=value)
        self.fs.after_read.assert_not_called()
        self.assertEqual(audit, {})
        self.assertEqual(self.fs.files, before)
    test.__name__ = 'test_boundary_' + name + '_is_rejected_before_read'
    return test


for _name, _value in (
        ('unicode_hex_lookalike', 'Ａ' * 64), ('embedded_space', 'a' * 31 + ' ' + 'a' * 32),
        ('trailing_newline', 'a' * 63 + '\n'), ('leading_whitespace', ' ' + 'a' * 63)):
    setattr(AuditedJsonShaTests, 'test_boundary_' + _name + '_is_rejected_before_read',
            malformed_sha_boundary_case(_name, _value))


@contextmanager
def in_memory_workflow_source(replacement):
    """Override only the source string consumed by fresh memory-only fixtures."""
    namespace = ScopedCase.setUp.__globals__
    original = namespace['SOURCE']
    namespace['SOURCE'] = replacement
    try:
        yield
    finally:
        namespace['SOURCE'] = original


class ShaFaultInjectionTests(unittest.TestCase):
    """Pass only when normal code passes and each injected regression is caught.

    No skill file is rewritten. Nested cases use the same MemoryFiles isolation
    as ordinary tests, and both SOURCE and Path patches must be restored.
    """
    def replace_once(self, source, old, new):
        self.assertEqual(source.count(old), 1, 'Fault anchor changed; update the in-memory injection')
        return source.replace(old, new, 1)

    def run_selected(self, source, targets):
        tests = [cls(method) for cls, method in targets]
        expected_ids = {test.id() for test in tests}
        with in_memory_workflow_source(source):
            result = unittest.TestResult()
            unittest.TestSuite(tests).run(result)
        self.assertEqual(result.testsRun, len(targets))
        self.assertEqual(result.errors, [], 'Fixture errors do not prove regression detection')
        return result, expected_ids

    def assert_fault_is_detected(self, name, mutated, targets):
        original = SOURCE
        self.assertNotEqual(mutated, original, 'The injected fault must not be a no-op')
        compile(mutated, '<memory-only SHA regression>', 'exec')
        methods = ('resolve', 'read_bytes', 'read_text', 'open', 'exists', 'is_file', 'mkdir', 'rglob')
        path_before = {method: getattr(Path, method) for method in methods}

        before, expected_ids = self.run_selected(original, targets)
        self.assertTrue(before.wasSuccessful(), before.failures)
        broken, _ = self.run_selected(mutated, targets)
        self.assertFalse(broken.wasSuccessful(), 'The suite must reject the injected regression')
        failed_ids = {test.id().split(' (', 1)[0] for test, _ in broken.failures}
        self.assertEqual(failed_ids, expected_ids, 'Every selected rejection test must detect the regression')
        self.assertTrue(all('WorkflowError not raised' in detail for _, detail in broken.failures),
                        'A different incidental assertion is not the intended fault detection')

        self.assertIs(ScopedCase.setUp.__globals__['SOURCE'], original)
        for method, value in path_before.items():
            self.assertIs(getattr(Path, method), value, 'Path patches leaked from injected cases')
        after, _ = self.run_selected(original, targets)
        self.assertTrue(after.wasSuccessful(), after.failures)
        self.assertIs(ScopedCase.setUp.__globals__['SOURCE'], original)
        for method, value in path_before.items():
            self.assertIs(getattr(Path, method), value)
        self.fault_observation = {
            'fault': name, 'detected': True, 'targets': sorted(expected_ids),
            'positive_controls_before': before.testsRun, 'positive_controls_after': after.testsRun,
            'injected_failures': len(broken.failures), 'injected_errors': len(broken.errors),
            'source_override_restored': True, 'path_patches_restored': True,
            'on_disk_source_modified': False,
        }

    def test_null_skip_regression_is_detected(self):
        mutated = self.replace_once(SOURCE,
            'if expected_sha is not _EXPECTED_SHA_UNSET:',
            'if expected_sha is not _EXPECTED_SHA_UNSET and expected_sha is not None:')
        mutated = self.replace_once(mutated,
            "require(expected_sha is _EXPECTED_SHA_UNSET or reference['sha256'] == expected_sha,",
            "require(expected_sha is _EXPECTED_SHA_UNSET or expected_sha is None or reference['sha256'] == expected_sha,")
        self.assert_fault_is_detected('null_skips_binding', mutated, [
            (AuditedJsonShaTests, 'test_explicit_null_is_rejected_before_source_read'),
            (AdapterProofTests, 'test_transaction_sha_null')])

    def test_missing_field_skip_regression_is_detected(self):
        mutated = self.replace_once(SOURCE,
            "expected_sha=transaction_reference.get('sha256'))",
            "expected_sha=transaction_reference.get('sha256', _EXPECTED_SHA_UNSET))")
        self.assert_fault_is_detected('missing_field_becomes_omitted', mutated, [
            (AdapterProofTests, 'test_transaction_sha_missing_field')])

    def test_removed_hash_comparison_regression_is_detected(self):
        mutated = self.replace_once(SOURCE,
            "require(expected_sha is _EXPECTED_SHA_UNSET or reference['sha256'] == expected_sha,",
            'require(True,')
        self.assert_fault_is_detected('hash_comparison_removed', mutated, [
            (AuditedJsonShaTests, 'test_wrong_well_formed_hash_is_rejected_without_recording_evidence'),
            (AdapterProofTests, 'test_transaction_sha_wrong_hash')])


if __name__ == '__main__':
    unittest.main(verbosity=2)
