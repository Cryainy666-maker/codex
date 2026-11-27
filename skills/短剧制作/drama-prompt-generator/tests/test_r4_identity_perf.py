"""SYNTHETIC program controls; mutate only a disposable complete skill copy."""
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_workflow as workflow_fixture
from test_workflow import Fixture, w
import test_first_draft_cli as cli_fixture
from test_first_draft import d


def require_disposable_package():
    expected = os.environ.get('R4_DISPOSABLE_SKILL_ROOT')
    if not expected:
        raise unittest.SkipTest('Run module discovery to create the disposable copy automatically')
    if Path(expected).resolve() != w.PACKAGE.resolve() or not (w.PACKAGE/'.r4-disposable').is_file():
        raise RuntimeError('R4 test must run against the explicitly designated disposable skill copy')


def release_mutation(text):
    version=re.search(r'(?m)^  version: "([^"]+)"(?=\r?$)',text)
    revision=re.search(r'(?m)^  revision: (\d+)(?=\r?$)',text)
    if not version or not revision:raise ValueError('Expected unambiguous release fields in fixture copy')
    new_version='999.1.0' if version.group(1)!='999.1.0' else '999.1.1'
    changed=text[:version.start(1)]+new_version+text[version.end(1):]
    return re.sub(r'(?m)^  revision: (\d+)(?=\r?$)',lambda m:'  revision: '+str(int(m.group(1))+1),changed,count=1)


class R4IdentityPerformance(unittest.TestCase):
    def setUp(self):
        require_disposable_package()
        self.tmp = tempfile.TemporaryDirectory(prefix='r4-fixture-')
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.object(workflow_fixture, 'png', return_value=b'SYNTHETIC IMAGE ONLY'), \
             mock.patch.object(Fixture, 'wav', side_effect=lambda p, seconds: p.write_bytes(b'SYNTHETIC AUDIO ONLY')):
            self.f = Fixture(Path(self.tmp.name) / 'fixture')

    def test_metadata_only_preserves_split_pass_fail_and_pending_root(self):
        ledger = w.review_ledger(self.f.pp)
        self.assertGreaterEqual(len(ledger['items']), 2)
        ledger['items'][0]['checks']['position'].update(status='pass',reason='SYNTHETIC pass')
        ledger['items'][1]['checks']['position'].update(status='fail',reason='SYNTHETIC fail')
        self.assertGreaterEqual(len(ledger['quality']['segments']), 2)
        quality_key = next(iter(ledger['quality']['segments'][0]['checks']))
        ledger['quality']['segments'][0]['checks'][quality_key] = 'pass'
        ledger['quality']['segments'][1]['checks'][quality_key] = 'fail'
        unchanged = w.review_ledger(self.f.pp, ledger)
        self.assertEqual(len(unchanged['refresh']['retained']),len(ledger['items']))
        skill = w.PACKAGE / 'SKILL.md'
        original = skill.read_bytes()
        text = original.decode('utf8')
        changed=release_mutation(text)
        try:
            skill.write_bytes(changed.encode('utf8'))
            refreshed = w.review_ledger(self.f.pp, ledger)
        finally:
            skill.write_bytes(original)
        positions = [x['checks']['position']['status'] for x in refreshed['items'][:2]]
        quality = [x['checks'][quality_key] for x in refreshed['quality']['segments'][:2]]
        print('SYNTHETIC_METADATA_BASELINE', {'old_policy':ledger['policy_fingerprint'],
            'new_policy':refreshed['policy_fingerprint'],'retained':len(refreshed['refresh']['retained']),
            'recheck':len(refreshed['refresh']['recheck']),'position':positions,'quality':quality,
            'root_status':refreshed['status']},flush=True)
        self.assertEqual(refreshed['policy_fingerprint'], ledger['policy_fingerprint'])
        self.assertEqual(positions,['pass','fail'])
        self.assertEqual(quality,['pass','fail'])
        self.assertEqual(refreshed['status'],'pending')

    def test_semantic_snapshots_do_not_digest_discarded_rule_files(self):
        original = w.digest
        for scope in ('global','local'):
            with self.subTest(scope=scope):
                seen=[]
                def counted(path):
                    q=Path(path).resolve()
                    if q.is_relative_to(w.PACKAGE.resolve()):seen.append(str(q.relative_to(w.PACKAGE.resolve())))
                    return original(path)
                with mock.patch.object(w,'digest',side_effect=counted):
                    value=w.snapshot(self.f.pp, None if scope=='global' else 'EP01_A', scope='semantic')
                print('SYNTHETIC_SNAPSHOT_BASELINE',{'scope':scope,'digest':value,'rule_reads':len(seen),
                    'unique_rule_files':len(set(seen)),'duplicate_count':len(seen)-len(set(seen))},flush=True)
                self.assertEqual(seen,[])

    def test_preview_packing_subject_once_for_multiple_segments(self):
        fixture=cli_fixture.FirstDraftCliTests()
        fixture.setUp();self.addCleanup(fixture.doCleanups)
        fixture.p['config']['segment_max']=3
        fixture.plan['construction_contract']=d.CURRENT_CONSTRUCTION_CONTRACT
        w.write(fixture.root/'project.json',fixture.p)
        fixture.plan['input_sha256']=d.input_subject(fixture.p,fixture.r,fixture.b,fixture.n,
            construction_contract=d.CURRENT_CONSTRUCTION_CONTRACT)
        fixture.save_plan()
        before=fixture.containers()
        with mock.patch.object(d,'packing_subject',wraps=d.packing_subject) as calls:
            preview=d.run(w,fixture.root/'project.json',fixture.root/'plan.json',preview=True)
        self.assertEqual(preview['status'],'PACKING_PREVIEW_NOT_REVIEWED')
        self.assertGreaterEqual(len(preview['segments']),2)
        self.assertEqual(before,fixture.containers())
        print('SYNTHETIC_PACKING_BASELINE',{'segments':len(preview['segments']),'packing_calls':calls.call_count,
            'packing_sha256':preview['packing_sha256']},flush=True)
        self.assertEqual(calls.call_count,1)

    def test_rules_and_legacy_original_formula_control(self):
        # Capture the original legacy body and verify the original ordered rule tuple.
        original_hash=w.object_hash
        captured=[]
        def record(value):
            if isinstance(value,dict) and 'project' in value and 'actual_bytes' in value:
                captured.append(copy.deepcopy(value))
            return original_hash(value)
        with mock.patch.object(w,'object_hash',side_effect=record):
            legacy=w.snapshot(self.f.pp,scope='legacy')
        self.assertTrue(captured)
        body=captured[-1]
        rulepaths=[Path(w.__file__),Path(w.__file__).with_name('workflow_contract.py'),Path(w.__file__).with_name('workflow_intake.py'),
            Path(w.__file__).with_name('production_contract.py'),Path(w.__file__).with_name('handoff_contract.py'),
            Path(w.__file__).with_name('batch_runtime.py'),Path(w.__file__).with_name('quality_contract.py'),
            Path(w.__file__).with_name('column_contract.py'),Path(w.__file__).with_name('segment_patch.py'),
            Path(w.__file__).with_name('fixed_export.py'),Path(w.__file__).with_name('reference_text.py'),
            Path(w.__file__).with_name('text_contract.py'),Path(w.__file__).with_name('attempt_evidence.py'),
            Path(w.__file__).with_name('remake_contract.py'),Path(w.__file__).with_name('novel_parallel.py'),
            Path(w.__file__).with_name('image_naming.py'),Path(w.__file__).with_name('asset_rebind.py'),
            w.PACKAGE/'SKILL.md',w.PACKAGE/'assets/write-plan.md']+[w.PACKAGE/r for r in w.ROUTES.values()]
        expected=[(str(q.relative_to(w.PACKAGE)),w.digest(q),w.digest(q)) for q in rulepaths]
        self.assertEqual(body['actual_bytes'][-len(expected):],expected)
        self.assertEqual(legacy,original_hash(body))
        rules=w.snapshot(self.f.pp,scope='rules')
        self.f.read()
        self.assertEqual(rules,original_hash({'files':expected,'readings':self.f.b.get('readings'),
            'check_version':147,'render_version':w.RENDER_VERSION}))
        print('SYNTHETIC_FORMULA_BASELINE',{'legacy':legacy,'rules':rules,'rule_members':len(expected)},flush=True)

    def test_local_rules_and_legacy_original_formula_control(self):
        original_hash=w.object_hash
        captured=[]
        def record(value):
            if isinstance(value,dict) and 'source_scope' in value and 'rules' in value:
                captured.append(copy.deepcopy(value))
            return original_hash(value)
        with mock.patch.object(w,'object_hash',side_effect=record):
            legacy=w.snapshot(self.f.pp,'EP01_A',scope='legacy')
        self.assertTrue(captured)
        body=captured[-1]
        paths=[Path(w.__file__),Path(w.batch_runtime.__file__),w.PACKAGE/'scripts/workflow_contract.py',
            w.PACKAGE/'scripts/workflow_intake.py',w.PACKAGE/'scripts/production_contract.py',
            w.PACKAGE/'scripts/handoff_contract.py',w.PACKAGE/'scripts/quality_contract.py',
            w.PACKAGE/'scripts/column_contract.py',w.PACKAGE/'scripts/fixed_export.py',
            w.PACKAGE/'scripts/reference_text.py',w.PACKAGE/'scripts/text_contract.py',
            w.PACKAGE/'scripts/attempt_evidence.py',w.PACKAGE/'scripts/remake_contract.py',
            w.PACKAGE/'scripts/novel_parallel.py',w.PACKAGE/'scripts/image_naming.py',
            w.PACKAGE/'scripts/asset_rebind.py',w.PACKAGE/'SKILL.md',w.PACKAGE/'assets/write-plan.md']
        paths += [w.PACKAGE/r for r in w.ROUTES.values()]
        expected=[(q.relative_to(w.PACKAGE).as_posix(),w.digest(q)) for q in paths]
        expected.append(('scripts/segment_patch.py',w.digest(w.PACKAGE/'scripts/segment_patch.py')))
        self.assertEqual(body['rules'],expected)
        self.assertEqual(legacy,original_hash(body))
        self.f.read()
        rules=w.snapshot(self.f.pp,'EP01_A',scope='rules')
        self.assertEqual(rules,original_hash({'rules':expected,'readings':self.f.b.get('readings'),
            'check_version':147,'render_version':w.RENDER_VERSION}))
        print('SYNTHETIC_LOCAL_FORMULA_BASELINE',{'legacy':legacy,'rules':rules,'rule_members':len(expected)},flush=True)

    def test_policy_retains_other_semantics_and_never_caches_across_calls(self):
        skill=w.PACKAGE/'SKILL.md'; route=w.PACKAGE/w.ROUTES['intake']
        original=skill.read_bytes(); text=original.decode('utf8'); route_original=route.read_bytes()
        identity=lambda: w.object_hash(w.policy_identity(self.f.p))
        baseline=identity(); raw_digest=w.digest(skill)
        variations=[
            text.replace('description: ', 'description: SYNTHETIC changed ', 1),
            re.sub(r'(?m)^(  revision: \d+)(?=\r?$)',r'\1\n  audience: SYNTHETIC',text,count=1),
            text+'\nSYNTHETIC changed body\n',
        ]
        self.assertTrue(all(x!=text for x in variations))
        try:
            for changed in variations:
                skill.write_bytes(changed.encode('utf8'))
                self.assertNotEqual(identity(),baseline)
                skill.write_bytes(original)
                self.assertEqual(identity(),baseline)
            changed=release_mutation(text)
            self.assertNotEqual(changed,text)
            skill.write_bytes(changed.encode('utf8'))
            self.assertNotEqual(w.digest(skill),raw_digest)
            self.assertEqual(identity(),baseline)
            legacy=copy.deepcopy(self.f.p);legacy['workflow_contract_version']='1.5.2-a'
            legacy_changed=w.object_hash(w.policy_identity(legacy))
            skill.write_bytes(original)
            self.assertNotEqual(legacy_changed,w.object_hash(w.policy_identity(legacy)))
            route.write_bytes(route_original+b'\nSYNTHETIC rule change A\n')
            policy_a=identity();self.assertNotEqual(policy_a,baseline)
            route.write_bytes(route_original+b'\nSYNTHETIC rule change B\n')
            self.assertNotEqual(identity(),policy_a)
            route.write_bytes(route_original)
            self.assertEqual(identity(),baseline)
            nine = dict(self.f.p, distinct_shot_contract='visible-cut/1')
            nine_identity = w.policy_identity(nine)
            current = dict(nine, config=dict(nine['config'], shot_design_contract='ten-column/1'))
            old_ten_identity = w.policy_identity(current)
            adopted = dict(current, narration_cue_contract='sentence-onset/2')
            adopted_identity = w.policy_identity(adopted)
            with mock.patch.object(w,'CHECK_VERSION',w.CHECK_VERSION+1):
                self.assertEqual(identity(),baseline)
                self.assertEqual(w.policy_identity(nine),nine_identity)
                self.assertEqual(w.policy_identity(current),old_ten_identity)
                self.assertNotEqual(w.policy_identity(adopted),adopted_identity)
        finally:
            skill.write_bytes(original);route.write_bytes(route_original)

    def test_ambiguous_frontmatter_uses_raw_bytes(self):
        skill=w.PACKAGE/'SKILL.md'; original=skill.read_bytes(); text=original.decode('utf8')
        nl = '\r\n' if '\r\n' in text else '\n'
        cases=[
            re.sub(r'(?m)^(  revision: \d+)(?=\r?$)',r'\1\n  revision: 152',text,count=1),
            text.replace('metadata:'+nl,'metadata: &ambiguous'+nl,1),
            text.replace('metadata:'+nl,'metadata:'+nl+'  <<: *inherited'+nl,1),
            re.sub(r'(?m)^  version: "[^"]+"(?=\r?$)','  version: *alias',text,count=1),
            re.sub(r'(?m)^  version: "[^"]+"(?=\r?$)','  version: 1.6',text,count=1),
            re.sub(r'(?m)^  revision: \d+(?=\r?$)','  revision: null',text,count=1),
            text.replace('metadata:'+nl,'metadata:'+nl+'  revision : 152'+nl,1),
            text.replace('metadata:'+nl,'metadata:'+nl+'  version: "1.6.7-a"'+nl,1),
            text.replace('metadata:'+nl,'"metadata": {}'+nl+'metadata:'+nl,1),
            re.sub(r'(?m)^  revision: (\d+)(?=\r?$)',r'\trevision: \1',text,count=1),
        ]
        self.assertTrue(all(x!=text for x in cases))
        try:
            for changed in cases:
                with self.subTest(case=cases.index(changed)):
                    raw=changed.encode('utf8');skill.write_bytes(raw)
                    self.assertEqual(w._policy_skill_digest(skill),hashlib.sha256(raw).hexdigest())
        finally:skill.write_bytes(original)

    def test_policy_metadata_and_raw_fallback_with_lf_and_crlf(self):
        skill = w.PACKAGE / 'SKILL.md'
        original = skill.read_bytes()
        text = original.decode('utf8').replace('\r\n', '\n')
        forms = [text.encode('utf8'), text.replace('\n', '\r\n').encode('utf8')]
        self.assertNotEqual(*forms)
        try:
            for raw in forms:
                skill.write_bytes(raw)
                baseline = w._policy_skill_digest(skill)
                changed = release_mutation(raw.decode('utf8')).encode('utf8')
                self.assertNotEqual(changed, raw)
                skill.write_bytes(changed)
                self.assertEqual(w._policy_skill_digest(skill), baseline)
                newline = b'\r\n' if b'\r\n' in raw else b'\n'
                ambiguous = raw.replace(b'metadata:' + newline, b'metadata: &ambiguous' + newline, 1)
                self.assertNotEqual(ambiguous, raw)
                skill.write_bytes(ambiguous)
                self.assertEqual(w._policy_skill_digest(skill), hashlib.sha256(ambiguous).hexdigest())
        finally:
            skill.write_bytes(original)

    def test_old_raw_policy_ledger_is_not_migrated(self):
        baseline=os.environ.get('R4_RAW_BASELINE_SKILL_ROOT')
        ledger_path=Path(self.tmp.name)/'old-raw-ledger.json'
        if baseline:
            oldroot=Path(baseline).resolve()
            self.assertNotEqual(oldroot,w.PACKAGE.resolve())
            program=('import sys; from pathlib import Path; '
                     'sys.path.insert(0,sys.argv[1]); import prompt_workflow as w; '
                     'w.write(Path(sys.argv[3]),w.review_ledger(Path(sys.argv[2])))')
            result=subprocess.run([sys.executable,'-B','-X','utf8','-c',program,str(oldroot/'scripts'),
                str(self.f.pp),str(ledger_path)],capture_output=True,text=True,encoding='utf8')
            self.assertEqual(result.returncode,0,result.stderr or result.stdout)
            source='actual isolated prior implementation'
        else:
            def raw_policy(project):
                paths=[w.PACKAGE/'SKILL.md',w.PACKAGE/'assets/write-plan.md']+[w.PACKAGE/r for r in w.ROUTES.values()]
                rows=[(q.relative_to(w.PACKAGE).as_posix(),w.digest(q)) for q in paths]
                return rows+[('CHECK_VERSION',w.project_check_version(project))]+([] if w.column_contract.enabled(project) else [('RENDER_VERSION',w.RENDER_VERSION)])
            with mock.patch.object(w,'policy_identity',side_effect=raw_policy):
                w.write(ledger_path,w.review_ledger(self.f.pp))
            source='SYNTHETIC original raw formula'
        print('R4_OLD_POLICY_SOURCE',source,flush=True)
        previous=w.load(ledger_path); saved=ledger_path.read_bytes()
        current=w.batch_runtime.ledger_identity(w,self.f.pp)
        self.assertNotEqual(previous['policy_fingerprint'],current['policy_fingerprint'])
        refreshed=w.review_ledger(self.f.pp,previous)
        self.assertEqual(len(refreshed['refresh']['retained']),0)
        self.assertEqual(len(refreshed['refresh']['recheck']),len(previous['items']))
        with self.assertRaisesRegex(ValueError,'MIGRATION_LEDGER_WRONG_TASK_OR_POLICY'):
            w.migrate_signatures(self.f.pp,ledger_path,Path(self.tmp.name)/'should-not-exist.json')
        self.assertFalse((Path(self.tmp.name)/'should-not-exist.json').exists())
        self.assertEqual(ledger_path.read_bytes(),saved)

    def test_execution_identity_still_reports_real_manifest_bytes_and_revision(self):
        manifest=w.PACKAGE/'bundle-manifest.json';original=manifest.read_bytes()
        data=json.loads(original.decode('utf8'));before=w.execution_identity()
        data['candidate_revision']=int(data['candidate_revision'])+1
        try:
            manifest.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
            after=w.execution_identity()
            self.assertEqual(after['revision'],data['candidate_revision'])
            self.assertEqual(after['manifest_sha256'],hashlib.sha256(manifest.read_bytes()).hexdigest())
            self.assertNotEqual(after['manifest_sha256'],before['manifest_sha256'])
            self.assertEqual(after['check_version'],w.CHECK_VERSION)
            self.assertEqual(after['render_version'],w.RENDER_VERSION)
        finally:manifest.write_bytes(original)

    def test_frame_file_replacement_only_stales_dependencies_and_boundary(self):
        first=os.environ.get('R4_REAL_FRAME_1');second=os.environ.get('R4_REAL_FRAME_2')
        a=self.f.sources/'real-frame-a.png';b=self.f.sources/'real-frame-b.png'
        if first or second:
            if not first or not second:raise ValueError('Supply both optional frame paths')
            first,second=Path(first),Path(second)
            self.assertTrue(first.is_file() and second.is_file())
            shutil.copyfile(first,a);shutil.copyfile(second,b)
            source='optional real-source frame samples, no media acceptance'
        else:
            a.write_bytes(workflow_fixture.png((30,70,120)))
            b.write_bytes(workflow_fixture.png((70,30,120)))
            source='SYNTHETIC generated calibration bytes only'
        self.assertNotEqual(hashlib.sha256(a.read_bytes()).digest(),hashlib.sha256(b.read_bytes()).digest())
        print('R4_FRAME_SOURCE',source,flush=True)
        for shot in self.f.b['segments'][1]['shots']:
            shot['resource_ids']=[rid for rid in shot['resource_ids'] if rid!='r3']
        item=next(row for row in self.f.r['items'] if row['id']=='r3')
        item.update(file=w.ref(a,self.f.rp.parent),version='SYNTHETIC-frame-binding-v1')
        self.assertEqual(w.resolve(item['file'],self.f.rp.parent),a.resolve())
        self.assertEqual(w.digest(a),item['file']['sha256'])
        self.f.save()
        prior=w.review_ledger(self.f.pp)
        for row in prior['items']:
            row['checks']['position'].update(status='pass',reason='SYNTHETIC dependency test')
        old_global=w.snapshot(self.f.pp)
        original_a=a.read_bytes()
        try:
            a.write_bytes(b.read_bytes())
            self.assertNotEqual(w.snapshot(self.f.pp),old_global)
            a.write_bytes(original_a)
            self.assertEqual(w.snapshot(self.f.pp),old_global)
        finally:a.write_bytes(original_a)
        self.f.read();item=next(row for row in self.f.r['items'] if row['id']=='r3')
        item.update(file=w.ref(b,self.f.rp.parent),version='SYNTHETIC-frame-binding-v2')
        self.assertEqual(w.resolve(item['file'],self.f.rp.parent),b.resolve())
        self.assertEqual(w.digest(b),item['file']['sha256'])
        self.f.save()
        self.assertNotEqual(w.snapshot(self.f.pp),old_global)
        result=w.review_ledger(self.f.pp,prior)
        states={row['target']:row['checks']['position']['status'] for row in result['items']}
        self.assertEqual(states['shot:EP01_A/shot01'],'pending')
        self.assertEqual(states['shot:EP01_A/shot02'],'pending')
        self.assertEqual(states['shot:EP01_B/shot01'],'pending')
        self.assertEqual(states['boundary:EP01_A/shot02->EP01_B/shot01'],'pending')
        self.assertEqual(states['shot:EP01_B/shot02'],'pass')
        self.assertEqual(result['status'],'pending')



class PortableIsolation(unittest.TestCase):
    def test_default_runs_full_suite_in_disposable_copy(self):
        with tempfile.TemporaryDirectory(prefix='r4-isolated-suite-') as tmp:
            root=Path(tmp)/'skill'
            root.mkdir()
            manifest=w.PACKAGE/'bundle-manifest.json'
            listed=json.loads(manifest.read_text(encoding='utf-8-sig')).get('files',[])
            paths={row['path'] for row in listed}|{'bundle-manifest.json','tests/test_r4_identity_perf.py'}
            for rel in paths:
                source=(w.PACKAGE/rel).resolve()
                if not source.is_relative_to(w.PACKAGE.resolve()) or not source.is_file():
                    raise ValueError('R4_DISPOSABLE_BUNDLE_MEMBER_INVALID: '+str(rel))
                target=root/rel;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source,target)
            (root/'.r4-disposable').write_text('SYNTHETIC disposable test copy',encoding='utf8')
            env=os.environ.copy();env['R4_DISPOSABLE_SKILL_ROOT']=str(root)
            result=subprocess.run([sys.executable,'-B','-X','utf8','-m','unittest',
                'test_r4_identity_perf.R4IdentityPerformance','-v'],cwd=root/'tests',env=env,
                capture_output=True,text=True,encoding='utf8')
            self.assertEqual(result.returncode,0,result.stdout+'\n'+result.stderr)
            self.assertNotIn('skipped=',result.stderr)
            count=re.search(r'Ran (\d+) tests? in ',result.stderr)
            self.assertTrue(count and int(count.group(1))>=10,result.stderr)
            for line in result.stdout.splitlines():
                if line.startswith(('R4_FRAME_SOURCE','R4_OLD_POLICY_SOURCE')):print(line,flush=True)
            print('R4_PORTABLE_DISPOSABLE_SUITE_OK',count.group(1),flush=True)


def load_tests(loader, standard_tests, pattern):
    if os.environ.get('R4_DISPOSABLE_SKILL_ROOT'):
        return loader.loadTestsFromTestCase(R4IdentityPerformance)
    return loader.loadTestsFromTestCase(PortableIsolation)


if __name__ == '__main__':
    unittest.main()
