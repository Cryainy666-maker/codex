"""Synthetic integrity/failure checks; not actual review or user adoption."""
import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
import sys
sys.dont_write_bytecode = True
SKILLS = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SKILLS / 'drama-prompt-generator/tests'), str(SKILLS / 'drama-prompt-generator/scripts')]
from test_remake_routing import routed_fixture, attach_script_map, refresh, w
import remake_contract as rc
from synthetic_preflight_fixture import adoption
spec = importlib.util.spec_from_file_location('unified_remake', SKILLS / 'drama-remake-adaptation-pipeline/scripts/unified_remake.py')
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)


class UnifiedRemakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='synthetic-remake-')
        self.addCleanup(self.tmp.cleanup)
        self.f = f = routed_fixture(Path(self.tmp.name) / 'fixture')
        attach_script_map(f)
        base = f.pp.parent
        self.evidence = base / 'SYNTHETIC-evidence.txt'
        self.evidence.write_text('SYNTHETIC TEST ONLY: scope, adopted decision, and review evidence', encoding='utf-8')
        ev = w.ref(self.evidence, base)
        script_data=w.load(f.script_map);script_data['adopted_script']=w.ref(f.script,base);w.write(f.script_map,script_data)
        mapping=w.load(f.source_map);mapping['parent_maps'][1]={**w.ref(f.script_map,base),'role':'source_map'};w.write(f.source_map,mapping)
        f.p,f.b=rc.bind(f.p,f.b,base,f.source_map);refresh(f)
        analysis=w.resolve(mapping['parent_maps'][0],base)
        scope={'description':'synthetic scope'}
        self.intake=base/'SYNTHETIC-intake.json'
        source_ref=w.ref(f.evidence,base)
        src={**source_ref,'role':'primary'}
        rec={'protocol':'workflow-intake/1','project_id':f.pid,'source_kind':'script','sources':[src,{**w.ref(f.script,base),'role':'derived'}],
             'scope':scope,'goals':['prompts'],
             'localization':{'mode':'preserve','production_language':'en','target_readers':['test'],
                             'setting':{'country':'fictional','period':'modern'},'decision':ev},
             'paywall':{'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2',
                        'scan':{'coverage':'complete','finding':'found','sources':[source_ref],'scope':scope,
                                'locations':['synthetic position'],'evidence':ev}},
             'authorization':{'actions':['prompt'],'evidence':ev}}
        w.write(self.intake,rec)
        self.adoption,self.record=adoption(base,f.pid,analysis,f.script_map,f.script,[f.evidence,f.script],self.evidence,scope,self.intake)
        f.p['workflow_intake']=w.ref(self.intake,base)
        f.save()

    def check(self): return u.validate_handoff(self.f.pp,self.f.bp,self.adoption,'prompt')

    def test_full_valid_fixture_and_no_second_state(self):
        self.assertEqual(self.check()['scope'],'parent_evidence_and_native_remake_contract')
        self.assertFalse((self.f.pp.parent/'work/adaptation-pipeline.json').exists())
        self.assertFalse((self.f.pp.parent/'work/adaptation-pipeline.lock').exists())

    def test_pending_paywall_blocks(self):
        rec=w.load(self.intake);rec['paywall']['status']='pending';w.write(self.intake,rec)
        self.f.p['workflow_intake']=w.ref(self.intake,self.f.pp.parent);self.f.save()
        with self.assertRaisesRegex(ValueError,'PAYWALL_NOT_CONFIRMED'): self.check()

    def test_missing_parent_and_stale_review(self):
        rec=copy.deepcopy(self.record);del rec['stages']['script'];w.write(self.adoption,rec)
        with self.assertRaises((ValueError,KeyError)): self.check()
        w.write(self.adoption,self.record)
        review=w.resolve(self.record['stages']['script']['reviews']['author'],self.adoption.parent)
        review.write_text('changed',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'REFERENCE_MISSING_OR_CHANGED'): self.check()

    def test_old_parent_cannot_be_substituted(self):
        data=w.load(self.f.source_map);data['parent_maps']=data['parent_maps'][:1];w.write(self.f.source_map,data)
        self.f.p['remake']['source_map']=w.ref(self.f.source_map,self.f.pp.parent);self.f.save()
        with self.assertRaisesRegex(ValueError,'PARENT_MAP_REQUIRED'): self.check()

    def test_source_shot_and_speech_tamper(self):
        data=w.load(self.f.source_map)
        data['entries'][0]['shots'][0]['source_position']['end']-=0.5
        w.write(self.f.source_map,data);self.f.p['remake']['source_map']=w.ref(self.f.source_map,self.f.pp.parent);self.f.save()
        with self.assertRaisesRegex(ValueError,'REMAKE_NATIVE_VALIDATION_FAILED'): self.check()

    def test_authorization_evidence_must_match_intake(self):
        other=self.f.pp.parent/'SYNTHETIC-other-authorization.txt'
        other.write_text('SYNTHETIC DIFFERENT EVIDENCE',encoding='utf-8')
        record=copy.deepcopy(self.record);record['stages']['analysis']['authorization']=w.ref(other,self.adoption.parent)
        w.write(self.adoption,record)
        with self.assertRaisesRegex(ValueError,'HISTORICAL_AUTHORIZATION_MISMATCH'): self.check()

    def test_real_video_identity_and_video_scope(self):
        base=self.f.pp.parent
        video=base/'SYNTHETIC-video.mp4';video.write_text('SYNTHETIC not media',encoding='utf-8')
        vref=w.ref(video,base)
        mapping=w.load(self.f.source_map)
        analysis=w.resolve(self.record['stages']['analysis']['source_map'],base)
        script=w.resolve(self.record['stages']['script']['source_map'],base)
        for path in (analysis,script):
            data=w.load(path)
            for event in data['entries']:
                for shot in event.get('source_shots',[]): shot['video']=vref
            if path==script: data['parent_maps']=[{**w.ref(analysis,base),'role':'source_map'}]
            w.write(path,data)
        mapping['parent_maps']=[{**w.ref(analysis,base),'role':'source_map'},
                                {**w.ref(script,base),'role':'source_map'}]
        for event in mapping['entries']:
            for shot in event['shots']:
                if 'source_position' in shot: shot['source_position']['video']=vref
        w.write(self.f.source_map,mapping)
        self.f.p,self.f.b=rc.bind(self.f.p,self.f.b,base,self.f.source_map)
        intake=w.load(self.intake);intake['source_kind']='video';intake['scope']['production_episodes']=['1'];intake['paywall']['scan']['scope']=intake['scope']
        intake['sources']=[{**vref,'role':'primary'},{**w.ref(self.f.script,base),'role':'derived'}];intake['paywall']['scan']['sources']=[vref]
        w.write(self.intake,intake);self.f.p['workflow_intake']=w.ref(self.intake,base);refresh(self.f)
        self.adoption,self.record=adoption(base,self.f.pid,analysis,script,self.f.script,[video,self.f.script],self.evidence,intake['scope'],self.intake)
        self.assertEqual(self.check()['status'],'PASS')
        other=base/'SYNTHETIC-other.mp4';other.write_text('different synthetic source',encoding='utf-8')
        otherref=w.ref(other,base);intake['sources']=[{**otherref,'role':'primary'},{**w.ref(self.f.script,base),'role':'derived'}]
        intake['paywall']['scan']['sources']=[otherref]
        w.write(self.intake,intake);self.f.p['workflow_intake']=w.ref(self.intake,base);self.f.save()
        with self.assertRaises(ValueError): self.check()

    def test_speech_speaker_mismatch_blocked(self):
        data=w.load(self.f.source_map)
        row=next(row for event in data['entries'] for row in event.get('source_speech',[]))
        row['speaker']='SYNTHETIC-wrong-speaker'
        w.write(self.f.source_map,data);self.f.p['remake']['source_map']=w.ref(self.f.source_map,self.f.pp.parent);self.f.save()
        with self.assertRaisesRegex(ValueError,'REMAKE_NATIVE_VALIDATION_FAILED'): self.check()

    def test_readonly_verification_without_prompt_authorization(self):
        import first_draft
        intake=w.load(self.intake);intake['goals']=['video'];intake['authorization']['actions']=['video']
        w.write(self.intake,intake);self.f.p['workflow_intake']=w.ref(self.intake,self.f.pp.parent);self.f.save()
        self.assertEqual(u.validate_handoff(self.f.pp,self.f.bp,self.adoption)['status'],'PASS')
        project=w.load(self.f.pp);project['_path']=str(self.f.pp)
        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED'):
            first_draft.compose(project,self.f.r,self.f.b,{}, {})

    def test_missing_script_unit(self):
        data=w.load(self.f.source_map);data['entries'][0]['unit_ids']=[]
        w.write(self.f.source_map,data);self.f.p['remake']['source_map']=w.ref(self.f.source_map,self.f.pp.parent);self.f.save()
        with self.assertRaisesRegex(ValueError,'REMAKE_NATIVE_VALIDATION_FAILED'): self.check()


if __name__ == '__main__': unittest.main()

