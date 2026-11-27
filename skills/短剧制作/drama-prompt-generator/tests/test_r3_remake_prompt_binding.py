"""SYNTHETIC ONLY: CLI -> helper -> snapshot consumer test.

Candidate and temporary records only. A source video is a text placeholder,
not footage; synthetic reviews are never actual review or user adoption.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILLS = Path(os.environ.get('R3_SKILLS_ROOT') or os.environ.get('NOVEL_VIDEO_SKILLS_ROOT') or Path(__file__).resolve().parents[2]).resolve()
os.environ['NOVEL_VIDEO_SKILLS_ROOT'] = str(SKILLS)
sys.path.insert(0, str(SKILLS / 'drama-prompt-generator/scripts'))
import prompt_workflow as w
import workflow_contract as contract
import test_controller_images as novel_tests


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vf = load('r3_prompt_video_fixture', SKILLS / 'drama-remake-adaptation-pipeline/tests/synthetic_preflight_fixture.py')
remake = load('r3_prompt_remake', SKILLS / 'drama-remake-adaptation-pipeline/scripts/unified_remake.py')
asset_fixture = load('r3_prompt_asset_fixture', SKILLS / 'drama-asset-workflow/tests/test_asset_intake.py')


class RemakePromptBinding(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-prompt-r3-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.v = v = vf.video_preflight(self.root / 'source', action='prompt')
        manuscript = w.load(v['manuscript'])
        manuscript['episodes'][0]['scenes'][0]['beats'].insert(0,
            {'type':'action', 'speaker':'', 'text':'SYNTHETIC Ines holds a note.'})
        vf.write(v['manuscript'], manuscript)
        script_map = w.load(v['script'])
        script_map['adopted_script'] = vf.ref(v['manuscript'])
        script_map['entries'][0]['unit_ids'] = ['EP01_S01_B001','EP01_S01_B002']
        vf.write(v['script'], script_map)
        intake = w.load(v['intake'])
        intake['sources'][1] = {**vf.ref(v['manuscript']), 'role':'derived'}
        vf.write(v['intake'], intake)
        prompt_source = w.load(v['project'])
        prompt_source['workflow_intake'] = vf.ref(v['intake'])
        vf.write(v['project'], prompt_source)
        v['adoption'], v['record'] = vf.adoption(v['intake'].parent, v['pid'], v['analysis'],
            v['script'], v['manuscript'], [v['video'], v['manuscript']], v['auth'], v['scope'], v['intake'])
        self.assertEqual(remake.validate_preflight(v['project'],v['adoption'],'prompt')['status'],'PASS')
        names = vf.write(self.root/'names.json', {'ines':{'name':'Inés'},
                          'narrator':{'name':'Narrator','role':'series_narrator'}})
        assets = vf.write(self.root/'assets.json', {'protocol':'prompt-assets/1',
                          'project_id':v['pid'],'items':[]})
        out = w.init_task(self.root/'prompt', v['pid'], v['manuscript'], names, assets, v['auth'],
                          language='fr', code_scheme='compact/1', intake_path=v['intake'], speech_output=w.GENERATED_SPEECH)
        self.pp = Path(out['project'])
        pp, p, rp, r, bp, b = w.read_task(self.pp)
        r['pending_images'] = [{'id':'lead-image','entity_id':'ines','state_id':'base',
            'kind':'character','code':'C1','name':'Inés','short_name':'Inés常服','version':'v01',
            'planned_extension':'.png','proposed_filename':'C1_Inés常服_v01.png',
            'selection':'pending','file':None,'usage':['episode:01']}]
        r['code_design'] = w.code_template(p,r,pp.parent)
        w.save_task(pp,p,rp,r,bp,b)
        self.req = {'id':'REQ1','prompt_resource_id':'lead-image','entity_id':'ines','state_id':'base',
            'formal_prompt_code':'C1','kind':'character','role_tier':'lead','producer':'system',
            'disposition':'generate','resource_ids':[],'episodes':['01'],'source_ids':['script'],
            'source_locator':'SYNTHETIC opening','name':'Inés','purpose':'synthetic character',
            'reason':'synthetic mapping','short_name':'Inés常服','planned_version':'v01',
            'planned_extension':'.png','adopted_character_name':'Inés'}
        self.asset = asset_fixture.Fixture(self.root/'asset',v['pid'],kind='character')
        asset_intake = w.load(v['intake'])
        asset_intake['goals'] = ['assets']
        asset_intake['authorization']['actions'] = ['asset_plan','image']
        asset_intake_path = vf.write(self.root/'asset-intake.json',asset_intake)
        self.asset.p.update(task_kind='remake',language='fr',workflow_intake=vf.ref(asset_intake_path))
        self.asset.p['settings']['image_code_schema'] = 'compact/1'
        self.asset.p['sources'] = [{'id':'script','kind':'document',**vf.ref(v['manuscript'])}]
        self.asset.p['source_priority'] = ['script']
        self.asset.r['asset_intake']['scene_occurrences'] = []
        self.asset.r['requirements'][1].update(producer='system',prompt_resource_id='PROMPT2',
            formal_prompt_code='P1',short_name='收据',planned_version='v01',planned_extension='.png')
        self.asset_resources = self.asset.rp
        self.asset_project = self.asset.pp
        self.write_asset(self.req)
        plan = asset_fixture.a.check(self.asset_project,'plan')
        self.assertEqual(plan['status'],'PLAN_RECORDS_CURRENT',json.dumps(plan,ensure_ascii=False))

    def write_asset(self, req, script_sha=None, source_path=None):
        self.asset.r['requirements'][0].update(req)
        self.asset.p['sources'][0] = {'id':'script','kind':'document',
            **vf.ref(source_path or self.v['manuscript'])}
        if script_sha is not None:
            self.asset.p['sources'][0]['sha256'] = script_sha
        self.asset.seal()

    def cli(self, *, ok):
        report = self.root/'binding-report.json'
        cmd = [sys.executable,'-B',str(SKILLS/'drama-prompt-generator/scripts/prompt_workflow.py'),
               'asset-plan-bind','--project',str(self.pp),'--asset-project',str(self.asset_project),
               '--out',str(report),'--yes']
        result = subprocess.run(cmd, text=True, encoding='utf8', capture_output=True, timeout=60)
        self.assertEqual(result.returncode==0, ok, result.stdout+'\n'+result.stderr)
        return result

    def test_video_asset_bind_then_real_snapshot_consumes_same_identity(self):
        self.cli(ok=True)
        pp,p,rp,r,bp,b = w.read_task(self.pp)
        self.assertNotIn('novel_source',p)
        p['_path'] = str(pp)
        bound = contract.controller_image_requirements(p,r)
        self.assertEqual((bound['lead-image']['entity_id'],bound['lead-image']['state_id'],
                          bound['lead-image']['formal_prompt_code'],bound['lead-image']['producer']),
                         ('ines','base','C1','system'))
        self.assertTrue(w.snapshot(pp))

    def test_wrong_script_sha_cannot_bind(self):
        self.write_asset(self.req,script_sha='0'*64)
        result = self.cli(ok=False)
        self.assertIn('CONTROLLER_ASSET_PLAN_SCRIPT_MISMATCH',result.stdout+result.stderr)

    def test_same_bytes_at_another_path_cannot_replace_adopted_manuscript(self):
        wrong = self.root/'same-bytes-other-path.json'
        wrong.write_bytes(self.v['manuscript'].read_bytes())
        self.write_asset(self.req,source_path=wrong)
        result=self.cli(ok=False)
        self.assertIn('CONTROLLER_ASSET_PLAN_SCRIPT_MISMATCH',result.stdout+result.stderr)

    def test_wrong_entity_state_or_code_cannot_bind(self):
        for key,value in [('entity_id','other'),('state_id','wrong'),('formal_prompt_code','C9')]:
            with self.subTest(field=key):
                self.write_asset(dict(self.req,**{key:value}))
                result = self.cli(ok=False)
                self.assertIn('CONTROLLER_IMAGE_REQUIREMENT_MISMATCH',result.stdout+result.stderr)

    def test_bad_scope_filename_or_owner_cannot_bind(self):
        # Test the actual consumer contract, not just a profile switch.
        for key,value in [('episodes',['99']),('short_name','Inés错误状态'),
                          ('planned_version','v02'),('planned_extension','.jpg'),
                          ('producer','unknown'),('role_tier','unknown')]:
            with self.subTest(field=key):
                self.write_asset(dict(self.req,**{key:value}))
                result=self.cli(ok=False)
                expected='CONTROLLER_REQUIREMENT_INVALID' if key=='role_tier' else 'CONTROLLER_IMAGE_REQUIREMENT_MISMATCH'
                self.assertIn(expected,result.stdout+result.stderr)

    def test_missing_prompt_authorization_blocks_remake_preflight(self):
        intake = w.load(self.v['intake'])
        intake['authorization']['actions'] = []
        vf.write(self.v['intake'], intake)
        source = w.load(self.v['project'])
        source['workflow_intake'] = vf.ref(self.v['intake'])
        vf.write(self.v['project'], source)
        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED'):
            remake.validate_preflight(self.v['project'],self.v['adoption'],'prompt')
        pp,p,rp,r,bp,b = w.read_task(self.pp)
        p['workflow_intake'] = w.ref(self.v['intake'],pp.parent)
        w.save_task(pp,p,rp,r,bp,b)
        result=self.cli(ok=False)
        self.assertIn('AUTHORIZATION_ACTION_REQUIRED',result.stdout+result.stderr)


class NovelBindingPreserved(unittest.TestCase):
    def setUp(self):
        self.base=novel_tests.ControllerImages('test_cli_binding_single_actor_and_voice_are_separate')
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)

    def test_real_novel_source_cannot_omit_profile(self):
        t=self.base
        plan=w.load(t.asset_project); plan['settings'].pop('novel_direct_profile')
        w.write(t.asset_project,plan)
        result=t.cli('asset-plan-bind','--project',t.pp,'--asset-project',t.asset_project,
                     '--out',t.root/'missing-profile.json','--yes',ok=False)
        self.assertIn('CONTROLLER_ASSET_PLAN_IDENTITY_INVALID',result.stdout+result.stderr)

    def test_real_novel_source_cannot_hide_novel_binding(self):
        t=self.base
        pp,p,rp,r,bp,b=w.read_task(t.pp)
        p.pop('novel_source')
        w.save_task(pp,p,rp,r,bp,b)
        result=t.cli('asset-plan-bind','--project',pp,'--asset-project',t.asset_project,
                     '--out',t.root/'missing-novel.json','--yes',ok=False)
        self.assertIn('CONTROLLER_ASSET_PLAN_REFERENCE_INVALID',result.stdout+result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
