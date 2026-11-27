"""Real offline native record and remake submit/accept; synthetic evidence only."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_remake_routing import routed_fixture, attach_script_map, refresh, w
from synthetic_intake import rebind_changed

SKILLS=Path(os.environ.get('NOVEL_VIDEO_SKILLS_ROOT') or Path(__file__).resolve().parents[2]).resolve()


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


class NativeRemakeSubmit(unittest.TestCase):
    def test_actual_submit_accept_and_changed_record_rejected(self):
        with tempfile.TemporaryDirectory(prefix='synthetic-remake-submit-') as tmp:
            base=Path(tmp); p=load('native_pipeline',SKILLS/'drama-remake-adaptation-pipeline/scripts/pipeline.py')
            p.PROJECTS_ROOT=base; p.PROMPT_ROOT=SKILLS/'drama-prompt-generator'
            src=base/'source'; src.mkdir(); (src/'01.mp4').write_bytes(b'SYNTHETIC VIDEO ONLY')
            novel=base/'novel.txt';novel.write_text('SYNTHETIC',encoding='utf8')
            script=base/'script.txt';script.write_text('SYNTHETIC',encoding='utf8')
            root=base/'project'; state=p.init(root,src,novel,script)
            f=routed_fixture(root/'work'/'native-fixture',project_id=state['project_id']); attach_script_map(f)
            f.raw[0].update(title_zh='合成测试集名',title_es='Título sintético')
            f.raw[0]['scenes'][0]['heading_zh']='合成大厅 夜 内'
            for i, beat in enumerate(f.raw[0]['scenes'][0]['beats']):beat['zh']='合成中文'+str(i)
            for person in f.names.values():person['zh']='合成中文称谓'
            w.write(f.script,f.raw);w.write(f.name_file,f.names)
            f.p['sources']['script']=w.ref(f.script,f.pp.parent);f.p['sources']['names']=w.ref(f.name_file,f.pp.parent)
            rebind_changed(f.p,f.pp.parent);f.b['story_units']=w.normalize_script(f.raw,f.names)
            refresh(f);f.synthetic_auto_contracts=False;f.reviews()
            out=root/'outputs'/'native';delivery_state=root/'work'/'native-delivery.json'
            self.assertEqual(w.check(f.pp,'delivery')['errors'],[])
            self.assertEqual(w.build(f.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
            recorded=w.record_delivery(f.pp,delivery_state,out)
            self.assertEqual(recorded['status'],'TEXT_DELIVERY_RECORDED_NOT_MEDIA',recorded)
            html=out/'00_提示词.html'
            maps=w.load(f.source_map)['parent_maps']
            for stage in ('analysis','script'):
                path=next(w.resolve(row,f.source_map.parent) for row in maps if w.load(w.resolve(row,f.source_map.parent)).get('stage')==stage)
                state['stages'][stage].update(status='accepted',files={str(path):p.sha(path)},
                    content_files={str(path):p.sha(path)},tool_files={},deliverables={'source_map':[str(path)]})
            asset=root/'work'/'synthetic-asset.txt';asset.write_text('SYNTHETIC asset',encoding='utf8')
            state['stages']['assets'].update(status='accepted',files={str(asset):p.sha(asset)},
                content_files={str(asset):p.sha(asset)},tool_files={},deliverables={'asset_inventory':[str(asset)]})
            folder=root/'work'/'prompt-submit';folder.mkdir()
            catalog=folder/'synthetic-catalog.json';w.write(catalog,{'scope_root':str(base/'unrelated-synthetic-rule-root'),'entries':[]})
            previous=os.environ.get('NOVEL_VIDEO_RULE_CATALOG');os.environ['NOVEL_VIDEO_RULE_CATALOG']=str(catalog)
            self.addCleanup(lambda: os.environ.pop('NOVEL_VIDEO_RULE_CATALOG',None) if previous is None else os.environ.__setitem__('NOVEL_VIDEO_RULE_CATALOG',previous))
            outputs={'prompt_project':[str(f.pp)],'prompt_html':[str(html)]}
            for role in ('segment_asset_maps','voice_design','bgm_direction'):
                path=folder/(role+'.txt');path.write_text('SYNTHETIC '+role,encoding='utf8');outputs[role]=[str(path)]
            reviews={}
            for phase in ('first','second','independent','final'):
                path=folder/(phase+'.json');w.write(path,{'status':'PASS','reviewer':'independent' if phase=='independent' else 'author','observation':'SYNTHETIC fixture only'});reviews[phase]=str(path)
            rule=folder/'rule.txt';rule.write_text('Synthetic requirement: inspect the supplied output.',encoding='utf8')
            evidence=folder/'evidence.txt';evidence.write_text('SYNTHETIC check evidence',encoding='utf8')
            contract=folder/'contract.json'; gate_state=folder/'gate-state.json'
            data={'schema_version':1,'task_id':state['project_id']+':prompts:'+str(state['stages']['prompts']['revision']),
                  'scope':'SYNTHETIC fixture only','authorized_actions':['work','deliver'],
                  'rules':[{'id':'r','path':str(rule)}],
                  'workflows':[{'id':'prompt','inputs':sorted(p.required_inputs(state,'prompts')),
                                'outputs':[value for values in outputs.values() for value in values]}],
                  'requirements':[{'id':'q','source_rule':'r','source_quote':'Synthetic requirement: inspect the supplied output.',
                                   'target':'synthetic output','verification':'synthetic manual check','workflows':['prompt'],'check_type':'manual'}]}
            w.write(contract,data);summary=folder/'summary.json';w.write(summary,{'r':'SYNTHETIC application'})
            tool=p.GATE_TOOL
            def run(*args):
                result=subprocess.run([sys.executable,'-B','-X','utf8',str(tool),*map(str,args)],capture_output=True,text=True,encoding='utf8')
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            run('init','--contract',contract,'--state',gate_state)
            run('prepare','--contract',contract,'--state',gate_state,'--summary',summary)
            for phase in ('first','second','general'):
                ev=folder/('evidence-'+phase+'.json');value={'phase':phase,'workflow':None if phase=='general' else 'prompt',
                    'reviewer':'SYNTHETIC','method':'SYNTHETIC manual fixture','items':[{'requirement':'q','status':'PASS','observation':'SYNTHETIC only','evidence':str(evidence)}]}
                if phase=='general':value['workflow_coverage']=['prompt']
                w.write(ev,value);args=['record','--contract',contract,'--state',gate_state,'--phase',phase,'--evidence',ev]
                if phase!='general':args+=['--workflow','prompt']
                run(*args)
            manifest=folder/'manifest.json'
            w.write(manifest,{'stage':'prompts','coverage':state['scope'],'deliverables':outputs,'reviews':reviews,'open_issues':[],
                              'prompt_delivery_state':{'path':str(delivery_state),'sha256':p.sha(delivery_state)},
                              'gate':{'contract':str(contract),'state':str(gate_state)}})
            delivery=p.submit(state,root,'prompts',manifest)
            self.assertIn('native_delivery',state['stages']['prompts'])
            reply=folder/'reply.txt';reply.write_text('通过',encoding='utf8')
            p.accept(state,'prompts',delivery,reply)
            self.assertEqual(state['stages']['prompts']['status'],'accepted')
            changed=w.load(delivery_state);changed['history'].append({'synthetic':'changed'});w.write(delivery_state,changed)
            with self.assertRaisesRegex(ValueError,'INPUTS_OR_REVIEW_VERSION_CHANGED'):
                p.accept(state,'prompts',delivery,reply)


if __name__=='__main__':unittest.main()
