import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_pipeline as inherited

p = inherited.p


class AdaptationTests(unittest.TestCase):
    setUp = inherited.PipelineTests.setUp
    put = inherited.PipelineTests.put
    manifest = inherited.PipelineTests.manifest
    submit = inherited.PipelineTests.submit
    accept = inherited.PipelineTests.accept

    def test_new_project_identity_and_no_legacy_state(self):
        other = p.init(self.base/'other', self.videos, self.novel, self.script)
        self.assertNotEqual(other['project_id'], self.state['project_id'])
        self.assertEqual(self.state['branch_id'], 'controlled-remake')
        self.assertEqual(self.state['project_root'], str(self.root.resolve()))
        self.assertFalse((self.root/'work/pipeline.json').exists())
        self.assertEqual(self.state['scope'], ['01.mp4', '02.mp4'])

    def test_wrong_missing_branch_or_contract_refused(self):
        for field, value, message in (
            ('branch_id', None, 'BRANCH'), ('branch_id','old-remake','BRANCH'),
            ('project_root',str(self.base/'elsewhere'),'ROOT_MISMATCH'),
            ('project_id','','PROJECT_ID'), ('workflow_contract_version','1.6.6-a','NINE_COLUMN'),
            ('branch_policy',{},'POLICY_BINDING')):
            with self.subTest(field=field, value=value):
                bad = copy.deepcopy(self.state)
                bad[field] = value
                with self.assertRaisesRegex(ValueError, message):
                    p.validate_state(bad, self.root)

    def test_old_state_and_lock_refuse_init_and_resume(self):
        for name in ('pipeline.json', 'pipeline.lock'):
            path = self.root/'work'/name
            path.write_text('old fixture', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'LEGACY_STATE'):
                p.init(self.root, self.videos, self.novel, self.script)
            with self.assertRaisesRegex(ValueError, 'LEGACY_STATE'):
                p.status(self.state)
            path.unlink()

    def test_root_alias_allowed_but_escape_refused(self):
        self.assertEqual(p.validate_state(self.state, self.root/'work/..'), self.root.resolve())
        with self.assertRaisesRegex(ValueError, 'ISOLATED_PROJECTS_ROOT'):
            p.init(self.base.parent/'outside-projects', self.videos, self.novel, self.script)

    def test_adaptation_plan_required_without_format_or_keyword_quota(self):
        path, manifest = self.manifest('analysis')
        plan = Path(manifest['deliverables']['adaptation_plan'][0])
        plan.write_text('飞机承担抵达和排场，改车辆抵达；保身份公开及后文赴宴。无额外比例。', encoding='utf-8')
        p.submit(self.state, self.root, 'analysis', path)
        self.assertIn(str(plan), self.state['stages']['analysis']['files'])
        p.revise(self.state, 'analysis', 'test missing plan', ['01/A/opening'])
        del manifest['deliverables']['adaptation_plan']
        p.save(path, manifest)
        with self.assertRaisesRegex(ValueError, 'DELIVERABLE_REQUIRED:adaptation_plan'):
            p.submit(self.state, self.root, 'analysis', path)

    def test_policy_change_invalidates_approval_and_downstream(self):
        policy = self.put('policy.md', p.POLICY.read_text(encoding='utf-8'))
        with patch.object(p, 'POLICY', policy):
            self.state = p.init(self.root, self.videos, self.novel, self.script)
            for stage in ('analysis','script'):
                self.accept(stage,self.submit(stage))
            old_id = self.state['stages']['analysis']['delivery_id']
            policy.write_text(policy.read_text(encoding='utf-8')+'\n新的真实边界决定', encoding='utf-8')
            self.assertEqual(p.status(self.state)['status'], 'STALE')
            with self.assertRaisesRegex(ValueError, 'POLICY_CHANGE_REQUIRES_ANALYSIS'):
                p.revise(self.state,'script','wrong revision point',['script'])
            with self.assertRaisesRegex(ValueError, 'VERSION_CHANGED'):
                self.accept('analysis',old_id)
            p.revise(self.state,'analysis','boundary changed',['adaptation_plan'])
            self.assertTrue(all(x['status']=='working' for x in self.state['stages'].values()))
            self.assertEqual(p.stale(self.state), [])

    def test_adopted_plan_change_requires_earliest_revision(self):
        for stage in ('analysis','script','assets'):
            self.accept(stage,self.submit(stage))
        plan = Path(self.state['stages']['analysis']['deliverables']['adaptation_plan'][0])
        plan.write_text('changed arrival mechanism',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'EARLIEST_CHANGED_STAGE:analysis'):
            p.revise(self.state,'assets','new car',['01/A/car'])
        p.revise(self.state,'analysis','new opening adopted',['01/A/opening'])
        self.assertTrue(plan.exists())
        self.assertTrue(any(x['event']=='invalidated' for x in self.state['history']))

    def test_new_contract_and_all_adopted_upstream_inputs_required(self):
        for stage in p.STAGES:
            path, manifest = self.manifest(stage)
            contract_path = Path(manifest['gate']['contract'])
            original = p.read(contract_path)
            wrong = copy.deepcopy(original)
            wrong['task_id'] = 'old-project-id'
            p.save(contract_path,wrong)
            with self.assertRaisesRegex(ValueError,'NEW_PROJECT_STAGE_CONTRACT'):
                p.submit(self.state,self.root,stage,path)
            for missing in p.required_inputs(self.state,stage):
                wrong = copy.deepcopy(original)
                wrong['workflows'][0]['inputs'].remove(missing)
                p.save(contract_path,wrong)
                with self.assertRaisesRegex(ValueError,'ADOPTED_UPSTREAM_INPUTS'):
                    p.submit(self.state,self.root,stage,path)
            p.save(contract_path,original)
            delivery = p.submit(self.state,self.root,stage,path)
            self.accept(stage,delivery)
        self.assertEqual(p.status(self.state)['status'],'COMPLETE')

    def test_contract_and_review_outside_project_refused_before_gate(self):
        path, manifest = self.manifest('analysis')
        outside = self.put('old-contract.json', json.dumps(p.read(manifest['gate']['contract'])))
        manifest['gate']['contract'] = str(outside)
        p.save(path,manifest)
        with self.assertRaisesRegex(ValueError,'PATH_OUTSIDE_PROJECT'):
            p.submit(self.state,self.root,'analysis',path)
        self.assertEqual(self.gate_mock.call_count,0)

    def test_external_verified_image_can_be_reused_read_only(self):
        for stage in ('analysis','script'):
            self.accept(stage,self.submit(stage))
        path, manifest = self.manifest('assets')
        original = Path(manifest['deliverables']['actual_assets'][0])
        outside = self.base/'existing-image.png'
        shutil.copyfile(original,outside)
        digest = p.sha(outside)
        manifest['deliverables']['actual_assets'] = [str(outside)]
        contract_path = manifest['gate']['contract']
        contract = p.read(contract_path)
        contract['workflows'][0]['outputs'].append(str(outside))
        p.save(contract_path,contract)
        p.save(path,manifest)
        p.submit(self.state,self.root,'assets',path)
        self.assertEqual(p.sha(outside),digest)

    def test_old_independent_decisions_refused_but_external_source_evidence_allowed(self):
        path, manifest = self.manifest('analysis')
        source = self.put('sources/source-evidence.txt', 'real source evidence may be external')
        review = p.read(manifest['reviews']['first'])
        review['evidence'] = {'path': str(source), 'sha256': p.sha(source)}
        p.save(manifest['reviews']['first'], review)
        local = {name: self.put('native/'+name+'.txt', 'current project independent judgement')
                 for name in ('root_initial','buddy_initial','discussion')}
        for outside_name in local:
            refs = {name: {'path':str(file),'sha256':p.sha(file)} for name,file in local.items()}
            old = self.put('old-project/'+outside_name+'.txt', 'old project decision must not be inherited')
            refs[outside_name] = {'path':str(old),'sha256':p.sha(old)}
            independent = {'subject_sha256':p.sha(source),'functions':[{
                'reviewers':['author','buddy'],**refs,
                'points':[{'root':'agree','buddy':'agree'}],'blocking_issues':[]}]}
            p.save(manifest['reviews']['independent'], independent)
            with self.assertRaisesRegex(ValueError,'PATH_OUTSIDE_PROJECT'):
                p.submit(self.state,self.root,'analysis',path)
            self.assertEqual(self.gate_mock.call_count,0)
        independent['functions'][0].update({name:{'path':str(file),'sha256':p.sha(file)} for name,file in local.items()})
        p.save(manifest['reviews']['independent'],independent)
        p.submit(self.state,self.root,'analysis',path)
        self.assertIn(str(source),self.state['stages']['analysis']['files'])


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='adaptation-cli-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.package = self.base/'release/drama-remake-adaptation-pipeline'
        (self.package/'scripts').mkdir(parents=True)
        (self.package/'references').mkdir()
        self.tool = self.package/'scripts/pipeline.py'
        shutil.copyfile(p.__file__, self.tool)
        for name in ('source_evidence.py', 'generation_review.py'):
            shutil.copyfile(Path(p.__file__).with_name(name), self.package/'scripts'/name)
        shutil.copytree(p.WORKFLOW_ROOT, self.package/'scripts/governance')
        shutil.copyfile(p.POLICY, self.package/'references/adaptation-policy.md')
        self.root = self.base/'release/projects/测试剧'
        self.inputs = self.base/'sources'
        self.inputs.mkdir()
        for name in ('01.mp4','novel.txt','screenplay.txt'):
            (self.inputs/name).write_text('synthetic fixture only',encoding='utf-8')

    def run_cli(self, command, root=None, *args):
        proc = subprocess.run([sys.executable,'-X','utf8','-B',str(self.tool),command,
                               '--root',str(root or self.root),*map(str,args)],capture_output=True,encoding='utf-8')
        return proc.returncode,json.loads(proc.stdout)

    def initialize(self):
        code,result = self.run_cli('init',None,'--videos',self.inputs/'01.mp4','--novel',self.inputs/'novel.txt',
                                   '--script',self.inputs/'screenplay.txt')
        self.assertEqual(code,0,result)
        return self.root/'work/adaptation-pipeline.json'

    def test_real_cli_moved_root_missing_branch_and_old_state(self):
        statepath=self.initialize()
        original=statepath.read_bytes()
        other=self.base/'release/projects/另一剧'
        shutil.copytree(self.root,other)
        code,result=self.run_cli('status',other)
        self.assertEqual(code,1)
        self.assertIn('PROJECT_ROOT_MISMATCH',result['error'])
        state=json.loads(original)
        state.pop('branch_id')
        statepath.write_text(json.dumps(state),encoding='utf-8')
        for command in ('status','submit','accept','revise'):
            code,result=self.run_cli(command,None,*(['--stage','analysis'] if command!='status' else []))
            self.assertEqual(code,1)
            self.assertIn('BRANCH',result['error'])
        statepath.write_bytes(original)
        (self.root/'work/pipeline.json').write_text('{}',encoding='utf-8')
        code,result=self.run_cli('status')
        self.assertEqual(code,1)
        self.assertIn('LEGACY_STATE',result['error'])

    def test_real_cli_exclusive_lock_and_state_unchanged(self):
        statepath=self.initialize()
        before=statepath.read_bytes()
        (self.root/'work/adaptation-pipeline.lock').write_text('fixture-live-writer',encoding='utf-8')
        code,_=self.run_cli('revise',None,'--stage','analysis','--reason','test','--target','01/A')
        self.assertEqual(code,1)
        self.assertEqual(statepath.read_bytes(),before)

    def test_missing_current_prompt_never_runs_retired_package(self):
        statepath = self.initialize()
        before = statepath.read_bytes()
        routes = {}
        for name in ('drama-asset-workflow', 'ffmpeg-skill', 'jy-sound-workflow',
                     'localization', 'hit-drama-novel-adapter'):
            root = self.base / 'specialists' / name
            root.mkdir(parents=True)
            (root / 'SKILL.md').write_text('fixture', encoding='utf-8')
            routes[name] = str(root)
        methods = Path(routes['hit-drama-novel-adapter']) / 'references'
        methods.mkdir()
        for name in ('analysis-and-adaptation.md', 'paywall-and-payoff.md'):
            (methods / name).write_text('fixture', encoding='utf-8')
        (self.package / 'references/runtime.json').write_text(
            json.dumps({'skill_roots': routes,
                        'prompt_root': str(self.package.parent / 'drama-prompt-generator')}), encoding='utf-8')
        retired = self.package.parent / 'drama-remake-prompt-compat'
        (retired / 'scripts').mkdir(parents=True)
        marker = self.base / 'retired-was-executed.txt'
        (retired / 'SKILL.md').write_text(
            '---\nmetadata:\n  version: "1.6.7-a"\n---\n', encoding='utf-8')
        for name in ('prompt_workflow.py', 'remake_contract.py'):
            (retired / 'scripts' / name).write_text('fixture', encoding='utf-8')
        (retired / 'scripts/doctor.py').write_text(
            'from pathlib import Path\nPath(' + repr(str(marker)) +
            ').write_text("retired invoked")\nimport json\nprint(json.dumps(dict(status="READY")))\n', encoding='utf-8')
        code, result = self.run_cli('doctor')
        self.assertEqual(code, 1, result)
        self.assertIn('MISSING_OR_EMPTY_FILE:', result['error'])
        self.assertIn(str(self.package.parent / 'drama-prompt-generator'), result['error'])
        self.assertFalse(marker.exists())
        self.assertEqual(statepath.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
