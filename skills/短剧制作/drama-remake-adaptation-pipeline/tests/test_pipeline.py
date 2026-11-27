import copy
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path
import tempfile
import types
import unittest
import base64
import zipfile
import sys
from unittest.mock import patch

PROMPT_TESTS = Path(__file__).resolve().parents[2] / 'drama-prompt-generator' / 'tests'
sys.path.insert(0, str(PROMPT_TESTS))
from test_remake_routing import routed_fixture, attach_script_map, refresh, w, rc
from synthetic_intake import rebind_changed
SPEC = importlib.util.spec_from_file_location('pipeline', Path(__file__).parents[1] / 'scripts/pipeline.py')
p = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(p)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='remake-pipeline-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        routes = {}
        for name in ('hit-drama-novel-adapter', 'drama-asset-workflow', 'drama-asset-workflow-cast-plan',
                     'ffmpeg-skill', 'localization', 'documents', 'jy-sound-workflow',
                     'jy-reference-roughcut-subtitles', 'dreama'):
            root = self.base / 'specialists' / name
            root.mkdir(parents=True)
            (root / 'SKILL.md').write_text('---\nmetadata:\n  version: "SYNTHETIC"\n---\n', encoding='utf-8')
            routes[name] = str(root)
        self.runtime_patch = patch.object(p, 'RUNTIME_CONFIG', {'skill_roots': routes})
        self.runtime_patch.start()
        self.addCleanup(self.runtime_patch.stop)
        self.root = self.base / 'project'
        self.projects_patch = patch.object(p, 'PROJECTS_ROOT', self.base)
        self.projects_patch.start()
        self.addCleanup(self.projects_patch.stop)
        self.compat = self.base / 'prompt-compat'
        for name in ('SKILL.md', 'scripts/prompt_workflow.py', 'scripts/remake_contract.py', 'scripts/doctor.py'):
            file = self.compat / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('1.6.7-a fixture only', encoding='utf-8')
        self.prompt_patch = patch.object(p, 'PROMPT_ROOT', self.compat)
        self.prompt_patch.start()
        self.addCleanup(self.prompt_patch.stop)
        self.videos = self.base / 'sources'
        self.videos.mkdir()
        self.put('sources/01.mp4', 'fixture-video-1')
        self.put('sources/02.mp4', 'fixture-video-2')
        self.novel = self.put('novel.txt', 'fiction fixture')
        self.script = self.put('script.txt', 'screenplay fixture')
        self.state = p.init(self.root, self.videos, self.novel, self.script)
        # SIMULATED structural fixtures use text stubs; strict tests stop this patch.
        # Stage identity checks and source/target contracts stay active.
        self.state.pop('source_evidence_contract')
        self.state.pop('reconstruction_review_contract')
        real_evidence_module = p.evidence_module
        def simulated_evidence_module(name):
            if name == 'source_evidence':
                return types.SimpleNamespace(validate_source_evidence=lambda *a, **kw:
                    {'status': 'SIMULATED', 'coverage_verified': bool(kw.get('required')), 'files': []})
            module = real_evidence_module(name)
            if name == 'generation_review':
                module.probe_video = lambda *a, **kw: {'duration': 1000.0}
            return module
        self.media_patch = patch.object(p, 'evidence_module', side_effect=simulated_evidence_module)
        self.media_patch.start()
        self.addCleanup(self.media_patch.stop)
        self.gate_patch = patch.object(p, 'gate')
        self.gate_mock = self.gate_patch.start()
        self.addCleanup(self.gate_patch.stop)

    def put(self, name, value):
        path = (self.root if name.startswith(('replies/', 'reply/', 'native/')) else self.base) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding='utf-8')
        return path

    def native_fixture(self):
        if not hasattr(self, 'native'):
            self.native = routed_fixture(self.root / 'work' / 'native-fixture', project_id=self.state['project_id'])
            attach_script_map(self.native)
        return self.native

    def native_delivery(self):
        f = PipelineTests.native_fixture(self)
        maps = w.load(f.source_map)
        for entry in maps['parent_maps']:
            previous = w.resolve(entry, f.source_map.parent)
            stage = w.load(previous).get('stage')
            target = Path(self.state['stages'][stage]['deliverables']['source_map'][0])
            entry.update(w.ref(target, f.source_map.parent))
        w.write(f.source_map, maps)
        f.p, f.b = rc.bind(f.p, f.b, f.pp.parent, f.source_map)
        f.raw[0].update(title_zh='合成测试集名', title_es='Título sintético')
        f.raw[0]['scenes'][0]['heading_zh'] = '合成大厅 夜 内'
        for i, beat in enumerate(f.raw[0]['scenes'][0]['beats']): beat['zh'] = '合成中文' + str(i)
        for person in f.names.values(): person['zh'] = '合成中文称谓'
        w.write(f.script, f.raw); w.write(f.name_file, f.names)
        f.p['sources']['script'] = w.ref(f.script, f.pp.parent); f.p['sources']['names'] = w.ref(f.name_file, f.pp.parent)
        rebind_changed(f.p, f.pp.parent); f.b['story_units'] = w.normalize_script(f.raw, f.names)
        refresh(f); f.synthetic_auto_contracts = False; f.reviews()
        out = self.root / 'outputs' / 'prompts' / 'native'
        state = self.root / 'work' / 'native-delivery-state.json'
        shutil.copytree(PROMPT_TESTS.parent, self.compat, dirs_exist_ok=True)
        checker = self.compat / 'scripts' / 'prompt_workflow.py'
        def run(*args):
            proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(checker), *map(str,args)],
                                  capture_output=True, text=True, encoding='utf8')
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            return json.loads(proc.stdout)
        self.assertEqual(run('build','--project',f.pp,'--out',out)['status'], 'DRAFT_EXPORT_WRITTEN')
        result = run('record','--project',f.pp,'--state',state,'--out',out)
        self.assertEqual(result['status'], 'TEXT_DELIVERY_RECORDED_NOT_MEDIA', result)
        return f.pp, out / '00_提示词.html', state

    def manifest(self, stage):
        directory = self.root / 'outputs' / stage
        directory.mkdir(parents=True, exist_ok=True)
        deliverables = {}
        outputs = []
        native = PipelineTests.native_delivery(self) if stage == 'prompts' else None
        for role in p.REQUIRED[stage]:
            path = directory / (role + '.txt')
            path.write_text(role + ' fixture only', encoding='utf-8')
            if role in ('spanish_docx', 'bilingual_docx'):
                with zipfile.ZipFile(path, 'w') as archive:
                    archive.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>')
            elif role == 'actual_assets':
                path.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Zl1sAAAAASUVORK5CYII='))
            elif role == 'source_map':
                f = PipelineTests.native_fixture(self)
                maps = w.load(f.source_map)['parent_maps']
                original = next(w.resolve(row, f.source_map.parent) for row in maps if w.load(w.resolve(row, f.source_map.parent)).get('stage') == stage)
                p.save(path, w.rebase_refs(w.load(original), original.parent, path.parent))
            elif role == 'prompt_project':
                path = native[0]
            elif role == 'prompt_html':
                path = native[1]
            elif role == 'candidate_json':
                p.save(path, {'schema_version': 1, **{name: [] for name in
                    ('sources', 'pools', 'tracks', 'emotion_cues', 'music_regions', 'summary', 'limitations')}})
            deliverables[role] = [str(path)]
            outputs.append(str(path))
        reviews = {}
        for phase in ('first', 'second', 'independent', 'final'):
            path = directory / (phase + '.json')
            p.save(path, {'status': 'PASS', 'reviewer': 'reviewer' if phase == 'independent' else 'author',
                          'observation': 'fixture structural check only'})
            reviews[phase] = str(path)
        contract = directory / 'contract.json'
        p.save(contract, {'task_id': self.state['project_id'] + ':' + stage + ':' + str(self.state['stages'][stage]['revision']),
                          'workflows': [{'inputs': sorted(p.required_inputs(self.state, stage) if p.current(self.state) == stage else self.state['sources']), 'outputs': outputs}]})
        gate_state = directory / 'gate-state.json'
        p.save(gate_state, {'fixture': True})
        manifest = {'stage': stage, 'coverage': self.state['scope'], 'deliverables': deliverables,
                    'reviews': reviews, 'open_issues': [],
                    'gate': {'contract': str(contract), 'state': str(gate_state)}}
        if native:
            manifest['prompt_delivery_state'] = {'path':str(native[2]), 'sha256':p.sha(native[2])}
        path = directory / 'manifest.json'
        p.save(path, manifest)
        return path, manifest

    def submit(self, stage='analysis'):
        path, _ = self.manifest(stage)
        return p.submit(self.state, self.root, stage, path)

    def accept(self, stage, delivery_id, reply='通过'):
        path = self.put('replies/' + delivery_id + '.txt', reply)
        p.accept(self.state, stage, delivery_id, path)
        return path

    def test_all_five_gates_and_final_approval(self):
        for stage in p.STAGES:
            self.assertEqual(p.current(self.state), stage)
            delivery = self.submit(stage)
            self.assertEqual(p.status(self.state)['next_action'], 'ask_user')
            self.accept(stage, delivery)
        self.assertEqual(p.status(self.state)['status'], 'COMPLETE')
        self.assertEqual(self.gate_mock.call_count, 5)

    def test_future_stage_refused(self):
        path, _ = self.manifest('script')
        with self.assertRaisesRegex(ValueError, 'STAGE_NOT_CURRENT'):
            p.submit(self.state, self.root, 'script', path)

    def test_partial_duplicate_and_empty_coverage_refused(self):
        path, manifest = self.manifest('analysis')
        for coverage in ([], ['01.mp4'], ['01.mp4', '01.mp4', '02.mp4']):
            manifest['coverage'] = coverage
            p.save(path, manifest)
            with self.assertRaisesRegex(ValueError, 'WHOLE_BATCH'):
                p.submit(self.state, self.root, 'analysis', path)

    def test_ambiguous_conditional_and_partial_replies_refused(self):
        delivery = self.submit()
        for text in ('可以看看', '通过，但先改一下', '只通过第一集', '不要继续', '按这个做吗？', ''):
            with self.assertRaisesRegex(ValueError, 'EXPLICIT_UNCONDITIONAL'):
                self.accept('analysis', delivery, text)
        self.assertEqual(p.current(self.state), 'analysis')

    def test_old_approval_does_not_apply_to_new_revision(self):
        old = self.submit()
        p.revise(self.state, 'analysis', 'update one source mapping', ['01/shot02'])
        new = self.submit()
        self.assertNotEqual(old, new)
        with self.assertRaisesRegex(ValueError, 'CURRENT_WHOLE_BATCH'):
            self.accept('analysis', old)

    def test_output_modified_after_submit_cannot_be_approved(self):
        delivery = self.submit()
        output = self.root / 'outputs/analysis/source_analysis.txt'
        output.write_text('changed', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'VERSION_CHANGED'):
            self.accept('analysis', delivery)

    def test_accepted_reply_cannot_be_overwritten(self):
        delivery = self.submit()
        reply = self.accept('analysis', delivery)
        reply.write_text('actually reject', encoding='utf-8')
        self.assertEqual(p.status(self.state)['status'], 'STALE')
        path, _ = self.manifest('script')
        with self.assertRaises(ValueError):
            p.submit(self.state, self.root, 'script', path)

    def test_source_change_requires_analysis_and_resets_downstream(self):
        for stage in ('analysis', 'script', 'assets'):
            self.accept(stage, self.submit(stage))
        (self.videos / '01.mp4').write_text('source changed', encoding='utf-8')
        self.assertEqual(p.status(self.state)['status'], 'STALE')
        with self.assertRaisesRegex(ValueError, 'SOURCE_CHANGE'):
            p.revise(self.state, 'assets', 'wrong source', ['01.mp4'])
        p.revise(self.state, 'analysis', 'source replaced', ['01.mp4'])
        self.assertEqual(p.current(self.state), 'analysis')
        self.assertTrue(all(v['status'] == 'working' for v in self.state['stages'].values()))
        self.assertEqual(p.stale(self.state), [])

    def test_video_addition_detected(self):
        self.put('sources/03.mp4', 'new source')
        self.assertIn('SOURCE_VIDEO_SET_CHANGED', p.stale(self.state))

    def test_later_revision_cannot_hide_changed_upstream(self):
        self.accept('analysis', self.submit())
        path = self.root / 'outputs/analysis/source_map.txt'
        path.write_text('modified upstream', encoding='utf-8')
        before = copy.deepcopy(self.state)
        with self.assertRaisesRegex(ValueError, 'EARLIEST_CHANGED_STAGE:analysis'):
            p.revise(self.state, 'script', 'attempt later repair', ['script/01'])
        self.assertEqual(self.state, before)

    def test_missing_source_detected(self):
        (self.videos / '01.mp4').unlink()
        self.assertTrue(p.stale(self.state))

    def test_targeted_revision_retains_upstream_and_history(self):
        for stage in p.STAGES:
            self.accept(stage, self.submit(stage))
        before = copy.deepcopy(self.state['stages']['analysis'])
        p.revise(self.state, 'assets', 'child face mismatch', ['EP03/A/02'])
        self.assertEqual(self.state['stages']['analysis'], before)
        self.assertEqual(self.state['stages']['script']['status'], 'accepted')
        self.assertTrue(all(self.state['stages'][key]['status'] == 'working' for key in p.STAGES[2:]))
        self.assertTrue(any(e['event'] == 'invalidated' for e in self.state['history']))

    def test_status_is_read_only(self):
        before = copy.deepcopy(self.state)
        p.status(self.state)
        self.assertEqual(self.state, before)

    def test_missing_asset_and_open_issue_block_submission(self):
        path, manifest = self.manifest('analysis')
        manifest['open_issues'] = ['unheard source line']
        p.save(path, manifest)
        with self.assertRaisesRegex(ValueError, 'OPEN_ISSUES'):
            p.submit(self.state, self.root, 'analysis', path)
        manifest['open_issues'] = []
        p.save(path, manifest)
        Path(manifest['deliverables']['source_map'][0]).unlink()
        with self.assertRaisesRegex(ValueError, 'MISSING_OR_EMPTY'):
            p.submit(self.state, self.root, 'analysis', path)

    def test_professional_gate_failure_does_not_submit(self):
        self.gate_mock.side_effect = ValueError('PROFESSIONAL_GATE_FAILED')
        with self.assertRaises(ValueError):
            self.submit()
        self.assertEqual(self.state['stages']['analysis']['status'], 'working')

    def test_extra_review_does_not_hide_reused_required_review(self):
        path, manifest = self.manifest('analysis')
        manifest['reviews']['extra'] = manifest['gate']['contract']
        manifest['reviews']['second'] = manifest['reviews']['first']
        p.save(path, manifest)
        with self.assertRaisesRegex(ValueError, 'DISTINCT_REVIEW'):
            p.submit(self.state, self.root, 'analysis', path)

    def test_independent_must_differ_from_both_author_checks(self):
        path, manifest = self.manifest('analysis')
        review = p.read(manifest['reviews']['first'])
        review['reviewer'] = 'reviewer'
        p.save(manifest['reviews']['first'], review)
        with self.assertRaisesRegex(ValueError, 'INDEPENDENT_REVIEWER'):
            p.submit(self.state, self.root, 'analysis', path)

    def test_unchecked_deliverable_refused(self):
        path, manifest = self.manifest('analysis')
        p.save(manifest['gate']['contract'], {'workflows': [{'outputs': []}]})
        with self.assertRaisesRegex(ValueError, 'NOT_IN_PROFESSIONAL_GATE'):
            p.submit(self.state, self.root, 'analysis', path)

    def test_professional_attachment_change_is_stale_even_after_acceptance(self):
        path, manifest = self.manifest('analysis')
        attachment = self.put('audit/professional-evidence.json', 'original evidence')
        p.save(manifest['gate']['state'], {'checks': {'analysis:first': {
            'evidence_files': p.snapshot([attachment])}}, 'check_history': [
                {'record': {'evidence_files': {'obsolete-file': 'old hash'}}}]})
        delivery = p.submit(self.state, self.root, 'analysis', path)
        self.accept('analysis', delivery)
        attachment.write_text('changed evidence', encoding='utf-8')
        self.assertIn(str(attachment), p.status(self.state)['changed_files'])

    def test_exclusive_writer_and_atomic_state(self):
        with p.locked(self.root):
            with self.assertRaises(FileExistsError):
                with p.locked(self.root):
                    pass
        self.assertFalse((self.root / 'work/adaptation-pipeline.lock').exists())
        path = self.root / 'work/adaptation-pipeline.json'
        p.save(path, self.state)
        self.assertEqual(p.read(path), self.state)
        with self.assertRaisesRegex(ValueError, 'ALREADY_EXISTS'):
            p.init(self.root, self.videos, self.novel, self.script)

    def test_clear_natural_whole_batch_replies(self):
        delivery = self.submit()
        before = copy.deepcopy(self.state)
        for reply in ('整批通过', '通过，继续下一阶段', '这一阶段没问题，继续下一阶段', '本阶段验收通过', '全部没问题'):
            self.state = copy.deepcopy(before)
            self.accept('analysis', delivery, reply)
            self.assertEqual(self.state['stages']['analysis']['status'], 'accepted')

    def test_idempotent_accept_does_not_repeat_gate_or_history(self):
        delivery = self.submit()
        reply = self.accept('analysis', delivery)
        before = copy.deepcopy(self.state)
        p.accept(self.state, 'analysis', delivery, reply)
        self.assertEqual(self.state, before)
        self.assertEqual(self.gate_mock.call_count, 1)

    def test_all_declared_deliverables_checked_including_extra_roles(self):
        path, manifest = self.manifest('analysis')
        manifest['deliverables']['extra_chart'] = ['does-not-exist.png']
        p.save(path, manifest)
        with self.assertRaisesRegex(ValueError, 'MISSING_OR_EMPTY'):
            p.submit(self.state, self.root, 'analysis', path)

    def test_native_gate_evidence_needs_no_extra_status_wrapper(self):
        path, manifest = self.manifest('analysis')
        for phase in ('first', 'second', 'final'):
            p.save(manifest['reviews'][phase], {'reviewer': 'author', 'items': [
                {'status': 'PASS', 'observation': 'Actual standard gate evidence row'}]})
        p.submit(self.state, self.root, 'analysis', path)

    def test_failed_item_cannot_be_hidden_by_top_level_pass(self):
        path, manifest = self.manifest('analysis')
        review = p.read(manifest['reviews']['first'])
        review['items'] = [{'status': 'NEEDS_FIX', 'observation': 'actual unresolved problem'}]
        p.save(manifest['reviews']['first'], review)
        with self.assertRaisesRegex(ValueError, 'ACTUAL_REVIEW_REQUIRED'):
            p.submit(self.state, self.root, 'analysis', path)

    def test_one_native_review_file_can_hold_four_distinct_records(self):
        path, manifest = self.manifest('analysis')
        evidence = self.put('native/source.txt', 'native evidence')
        subject = p.sha(evidence)
        ledger = {}
        for phase in ('first', 'second', 'final'):
            ledger[phase] = {'status': 'pass', 'reviewer': 'author', 'subject_sha256': subject,
                             'findings': [], 'evidence': {'path': str(evidence), 'sha256': subject}}
        refs = {}
        for label in ('root_initial', 'buddy_initial', 'discussion'):
            file = self.put('native/' + label + '.txt', label + ' fixture only')
            refs[label] = {'path': str(file), 'sha256': p.sha(file)}
        ledger['independent'] = {'subject_sha256': subject, 'functions': [{
            'id': 'quality', 'reviewers': ['author', 'buddy'], **refs,
            'points': [{'id': 'p1', 'root': 'agree', 'buddy': 'agree', 'reason': 'fixture agreement'}],
            'blocking_issues': []}]}
        file = self.root / 'native/reviews.json'
        p.save(file, ledger)
        manifest['reviews'] = {phase: {'path': str(file), 'pointer': '/' + phase} for phase in ledger}
        p.save(path, manifest)
        p.submit(self.state, self.root, 'analysis', path)
        self.assertIn(str(evidence), self.state['stages']['analysis']['files'])

    def test_narrow_scope_and_repoint_sources_without_copying(self):
        p.revise(self.state, 'analysis', 'User requests episode one only', ['01.mp4'], episodes=['01.mp4'])
        self.assertEqual(self.state['scope'], ['01.mp4'])
        (self.videos / '02.mp4').write_text('out-of-scope change', encoding='utf-8')
        self.assertEqual(p.stale(self.state), [])
        moved = self.base / 'moved'
        moved.mkdir()
        (moved / '03.mp4').write_text('replacement source', encoding='utf-8')
        p.revise(self.state, 'analysis', 'User corrects original video path', ['03.mp4'], videos=moved)
        self.assertEqual(self.state['scope'], ['03.mp4'])

    def test_scope_change_is_not_allowed_in_asset_stage(self):
        for stage in ('analysis', 'script'):
            self.accept(stage, self.submit(stage))
        before = copy.deepcopy(self.state)
        with self.assertRaisesRegex(ValueError, 'SOURCE_CHANGE'):
            p.revise(self.state, 'assets', 'invalid scope edit here', ['01.mp4'], episodes=['01.mp4'])
        self.assertEqual(self.state, before)

    def test_status_hashes_shared_file_once_but_checks_again_next_call(self):
        for stage in p.STAGES:
            path, manifest = self.manifest(stage)
            p.save(manifest['gate']['state'], {'reads': {'summary_files': p.snapshot([self.novel])}})
            delivery = p.submit(self.state, self.root, stage, path)
            self.accept(stage, delivery)
        original = p.sha
        with patch.object(p, 'sha', wraps=original) as hashed:
            self.assertEqual(p.status(self.state)['status'], 'COMPLETE')
            self.assertEqual(sum(Path(call.args[0]) == self.novel for call in hashed.call_args_list), 1)
        self.novel.write_text('new source bytes', encoding='utf-8')
        self.assertEqual(p.status(self.state)['status'], 'STALE')

    def test_container_checks_reject_text_disguised_as_media(self):
        text = self.put('invalid/shared.txt', '{}')
        for role, message in (('spanish_docx', 'DOCX'), ('actual_assets', 'IMAGE'),
                              ('prompt_html', 'HTML'), ('candidate_json', 'BGM')):
            with self.assertRaisesRegex(ValueError, message):
                p.check_container(role, text)

    def test_html_comment_and_similar_tag_are_not_documents(self):
        for html in ('<!-- <html> -->', '<htmlness>not a document</htmlness>'):
            file = self.put('invalid/pretend.html', html)
            with self.assertRaisesRegex(ValueError, 'HTML_DOCUMENT'):
                p.check_container('prompt_html', file)

    def test_independent_explicit_failure_cannot_hide_behind_functions(self):
        path, manifest = self.manifest('analysis')
        for update in ({'status': 'FAIL'}, {'items': [{'status': 'FAIL'}]}):
            review = {'functions': [{'reviewers': ['author', 'buddy']}], **update}
            p.save(manifest['reviews']['independent'], review)
            with self.assertRaisesRegex(ValueError, 'ACTUAL_REVIEW_REQUIRED:independent'):
                p.submit(self.state, self.root, 'analysis', path)

    def test_long_unambiguous_reply_has_bound_context_review(self):
        delivery = self.submit()
        reply = self.put('reply/long.txt', '分析全部通过，按这个方案继续写剧本')
        review = self.root / 'reply/interpretation.json'
        data = {'decision': 'approve_whole_batch', 'stage': 'analysis', 'delivery_id': delivery,
                'scope': self.state['scope'], 'reply_sha256': p.sha(reply), 'reviewer': 'root',
                'rationale': 'Current user explicitly approves all analysis and requests the next stage.'}
        p.save(review, data)
        p.accept(self.state, 'analysis', delivery, reply, review)
        self.assertIn(str(review), self.state['stages']['analysis']['approval']['files'])

    def test_wrong_version_and_conditional_reply_review_cannot_approve(self):
        delivery = self.submit()
        reply = self.put('reply/conditional.txt', '通过，但先改第一集')
        review = self.root / 'reply/interpretation.json'
        data = {'decision': 'approve_whole_batch', 'stage': 'analysis', 'delivery_id': delivery,
                'scope': self.state['scope'], 'reply_sha256': p.sha(reply), 'reviewer': 'root', 'rationale': 'fixture'}
        p.save(review, data)
        with self.assertRaisesRegex(ValueError, 'CONDITIONAL_OR_PARTIAL'):
            p.accept(self.state, 'analysis', delivery, reply, review)
        data['delivery_id'] = 'old-version'
        p.save(review, data)
        with self.assertRaisesRegex(ValueError, 'APPROVAL_REVIEW_BINDING'):
            p.accept(self.state, 'analysis', delivery, reply, review)

    def test_bound_review_cannot_override_explicit_condition_or_single_episode(self):
        delivery = self.submit()
        before = copy.deepcopy(self.state)
        for text in ('如果名字统一了就全部通过', '全部通过的前提是名字统一',
                     '只认可第一集，第二集不行', '第1集通过', '第1集通过，继续下一阶段'):
            with self.subTest(reply=text):
                reply = self.put('reply/partial.txt', text)
                review = self.root / 'reply/interpretation.json'
                p.save(review, {'decision': 'approve_whole_batch', 'stage': 'analysis',
                                'delivery_id': delivery, 'scope': self.state['scope'],
                                'reply_sha256': p.sha(reply), 'reviewer': 'root', 'rationale': 'fixture'})
                with self.assertRaisesRegex(ValueError, 'CONDITIONAL_OR_PARTIAL'):
                    p.accept(self.state, 'analysis', delivery, reply, review)
                self.assertEqual(self.state, before)

    def test_bound_whole_scope_reply_can_name_all_episodes(self):
        delivery = self.submit()
        reply = self.put('reply/full-scope.txt', '第1集和第2集全部通过，继续下一阶段')
        review = self.root / 'reply/interpretation.json'
        p.save(review, {'decision': 'approve_whole_batch', 'stage': 'analysis',
                        'delivery_id': delivery, 'scope': self.state['scope'],
                        'reply_sha256': p.sha(reply), 'reviewer': 'root',
                        'rationale': 'Both episodes in the current scope are explicitly approved.'})
        p.accept(self.state, 'analysis', delivery, reply, review)
        self.assertEqual(p.current(self.state), 'script')

    def test_bound_approval_with_complete_no_edit_clause(self):
        delivery = self.submit()
        submitted = copy.deepcopy(self.state)
        for text in ('全部通过，不用再改了，继续下一阶段',
                     '全部通过，不需要再改，继续写剧本',
                     '全部通过， 不用再改了 ，继续下一阶段',
                     '无需再改。全部通过，按这个做'):
            with self.subTest(reply=text):
                self.state = copy.deepcopy(submitted)
                reply = self.put('reply/no-edit.txt', text)
                review = self.root / 'reply/interpretation.json'
                p.save(review, {'decision': 'approve_whole_batch', 'stage': 'analysis',
                                'delivery_id': delivery, 'scope': self.state['scope'],
                                'reply_sha256': p.sha(reply), 'reviewer': 'root',
                                'rationale': 'All current episodes approved with no further edits requested.'})
                with self.assertRaisesRegex(ValueError, 'EXPLICIT_UNCONDITIONAL'):
                    p.accept(self.state, 'analysis', delivery, reply)
                p.accept(self.state, 'analysis', delivery, reply, review)
                self.assertEqual(p.current(self.state), 'script')

    def test_no_edit_clause_does_not_hide_conditions_or_edit_targets(self):
        delivery = self.submit()
        before = copy.deepcopy(self.state)
        for text in ('全部通过，不需要再改第一集，第二集再改一下',
                     '如果不用再改了，就全部通过',
                     '全部通过，不用再改了，但先改名字',
                     '全部通过，不用再改了，只认可第一集',
                     '全部通过，不用再改了，不要继续',
                     '全部通过，不用再改了？',
                     '全部通过，不用再改了才怪',
                     '全部通过，不用再改了 才怪，继续下一阶段',
                     '全部通过，不用再改 才怪，继续下一阶段',
                     '全部通过，不用再改了\n才怪，继续下一阶段',
                     '全部通过，不需要再改的前提是人名一致'):
            with self.subTest(reply=text):
                reply = self.put('reply/no-edit-conditional.txt', text)
                review = self.root / 'reply/interpretation.json'
                p.save(review, {'decision': 'approve_whole_batch', 'stage': 'analysis',
                                'delivery_id': delivery, 'scope': self.state['scope'],
                                'reply_sha256': p.sha(reply), 'reviewer': 'root', 'rationale': 'fixture'})
                with self.assertRaisesRegex(ValueError, 'CONDITIONAL_OR_PARTIAL'):
                    p.accept(self.state, 'analysis', delivery, reply, review)
                self.assertEqual(self.state, before)

    def test_single_episode_scope_accepts_that_whole_episode(self):
        p.revise(self.state, 'analysis', 'user selects one episode', ['scope'], episodes=['01.mp4'])
        delivery = self.submit()
        reply = self.put('reply/one-episode.txt', '第1集通过')
        review = self.root / 'reply/interpretation.json'
        p.save(review, {'decision': 'approve_whole_batch', 'stage': 'analysis',
                        'delivery_id': delivery, 'scope': self.state['scope'],
                        'reply_sha256': p.sha(reply), 'reviewer': 'root',
                        'rationale': 'The current complete scope contains only this episode.'})
        p.accept(self.state, 'analysis', delivery, reply, review)
        self.assertEqual(p.current(self.state), 'script')


if __name__ == '__main__':
    unittest.main()
