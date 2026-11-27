"""Synthetic source/route facts; no listening or actual adoption is certified."""
import copy
import tempfile
import unittest
from pathlib import Path
from test_first_draft import inputs
from test_workflow import Fixture, w
import test_first_draft_cli as cli
import workflow_contract as contract
import first_draft as draft


class InheritedVoiceTests(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.route=self.r['voice_routes'][0]
        self.route.update(state='unclassified',code=None,resource_id=None)

    def audio(self,code='Audio1009',rid='audio-existing'):
        item={'id':rid,'entity_id':'a','kind':'audio','code':code,'selection':'candidate',
              'file':None,'state_id':'voice','version':'SYNTHETIC candidate','duration_seconds':4.104,
              'reviews':{'technical':{'status':'fail'},'auditory':{'status':'pending'}}}
        self.r['items'].append(item)
        return item

    def proposal(self):
        return contract.voice_routes_template(self.r,self.b,self.n)['voice_routes'][0]

    def test_template_reuses_existing_candidate_code_without_selecting_file(self):
        self.audio()
        row=self.proposal()
        self.assertEqual((row['state'],row['code'],row['resource_id']),('pending','Audio1009',None))
        self.assertEqual(self.r['items'][-1]['selection'],'candidate')
        self.assertEqual(self.r['items'][-1]['reviews']['technical']['status'],'fail')

    def test_same_code_versions_do_not_auto_select_resource(self):
        self.audio();self.audio(rid='audio-version2')
        row=self.proposal()
        self.assertEqual((row['code'],row['resource_id']),('Audio1009',None))

    def test_multiple_existing_codes_offer_text_design_without_guessing_a_number(self):
        self.audio();self.audio('Audio1020','audio-othercode')
        row=self.proposal()
        self.assertEqual((row['state'],row['resource_id']),('pending',None))
        self.assertRegex(row['code'],r'^Audio\d+$')
        self.assertNotIn(row['code'],('Audio1009','Audio1020'))
        self.route.update(state='pending',code='Audio1020')
        self.assertEqual(self.proposal()['code'],'Audio1020')

    def test_single_segment_keeps_description_rule_even_with_prior_file(self):
        self.audio()
        self.b['appearances']={'coverage':'full_adopted_script','entities':[{'entity_id':'a','segments':['EP01_A']}]}
        row=self.proposal()
        self.assertEqual((row['state'],row['code'],row['resource_id']),('described',None,None))
        self.assertEqual(row['design']['mode'],'description_only')

    def test_wrong_existing_code_owner_is_rejected_before_first_candidate(self):
        self.audio()['entity_id']='b'
        self.route.update(state='pending',code='Audio1009')
        self.plan['input_sha256']=draft.input_subject(self.p,self.r,self.b,self.n)
        before=copy.deepcopy((self.p,self.r,self.b,self.n,self.plan))
        with self.assertRaisesRegex(ValueError,'VOICE_CODE_WRONG_OWNER'):
            draft.compose(self.p,self.r,self.b,self.n,self.plan)
        self.assertEqual((self.p,self.r,self.b,self.n,self.plan),before)

    def test_native_init_keeps_candidate_code_and_all_imported_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            f=Fixture(Path(folder)/'base')
            raw=w.load(f.handoff)
            original=raw['resources']['items']
            audio=next(r for r in original if r['kind']=='audio')
            audio['selection']='candidate'
            audio['reviews']['auditory']['status']='pending'
            w.write(f.handoff,raw)
            out=Path(folder)/'fresh'
            w.init_task(out,f.pid,f.script,f.name_file,f.handoff,f.evidence, language='es', code_scheme='legacy/1', speech_output=w.GENERATED_SPEECH)
            result=w.load(out/'resources.json')
            row=next(r for r in result['voice_routes'] if r['entity_id']=='ines')
            self.assertEqual((row['state'],row['code'],row['resource_id']),('pending','Audio1005',None))
            expected,_=w.receive_assets(f.handoff,out,f.pid)
            self.assertEqual(result['items'],expected)
            self.assertEqual(next(r for r in result['items'] if r['kind']=='audio')['selection'],'candidate')


class InheritedAssetsFrontTests(unittest.TestCase):
    def setUp(self):
        self.fixture=cli.FirstDraftCliTests('test_actual_cli_initializes_renderer_path_and_preserves_sources')
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        f=self.fixture
        raw={'protocol':'prompt-assets/1','items':copy.deepcopy(f.r['items'])}
        w.write(f.root/'assets.json',raw)
        f.r['items'],f.r['upstream']=w.receive_assets(f.root/'assets.json',f.root,f.p['project_id'])
        f.p['sources']['assets']=w.ref(f.root/'assets.json',f.root)
        self.save()

    def save(self):
        f=self.fixture
        w.write(f.root/'resources.json',f.r)
        f.p['resources']=w.ref(f.root/'resources.json',f.root)
        w.write(f.root/'project.json',f.p)

    def test_source_row_removed_is_rejected_before_context(self):
        f=self.fixture;f.r['items'].pop();self.save()
        before=f.containers()
        code,result=f.command(context=True)
        self.assertEqual(code,1,result)
        self.assertIn('UPSTREAM_FACT_REWRITTEN',str(result))
        self.assertEqual(before,f.containers())

    def test_existing_code_owner_rewritten_cannot_create_candidate(self):
        f=self.fixture;f.r['items'][1]['entity_id']='b';self.save()
        f.plan['input_sha256']=cli.d.input_subject(f.p,f.r,f.b,f.n);f.save_plan()
        code,result=f.command('--report',str(f.root/'report.json'))
        self.assertEqual(code,1,result)
        self.assertIn('UPSTREAM_FACT_REWRITTEN',str(result))
        self.assertFalse((f.root/'candidate.json').exists())
        self.assertFalse((f.root/'report.json').exists())

    def test_unchanged_source_and_allowed_local_anchors_remain_legal(self):
        f=self.fixture;f.r['items'][1]['anchors']={'SYNTHETIC':'supplement only'};self.save()
        code,result=f.command(context=True)
        self.assertEqual(code,0,result)


class VoiceTextPreparationTests(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.route=self.r['voice_routes'][0]
        self.route.update(description='本人的自然中音',state='described',code=None,resource_id=None)

    def compose(self):
        self.plan['input_sha256']=draft.input_subject(self.p,self.r,self.b,self.n)
        return draft.compose(self.p,self.r,self.b,self.n,self.plan)

    def test_used_missing_blank_or_wrong_type_description_rejects_before_candidate(self):
        for value in ('','  ',None,[],{},True,123):
            with self.subTest(value=value):
                self.route['description']=value
                self.plan['input_sha256']=draft.input_subject(self.p,self.r,self.b,self.n)
                before=copy.deepcopy((self.p,self.r,self.b,self.n,self.plan))
                with self.assertRaisesRegex(ValueError,'DRAFT_VOICE_DESCRIPTION_REQUIRED:v'):
                    draft.compose(self.p,self.r,self.b,self.n,self.plan)
                self.assertEqual((self.p,self.r,self.b,self.n,self.plan),before)

    def test_single_segment_validator_uses_same_typed_description_floor(self):
        result=self.compose()
        result['appearances']={'coverage':'full_adopted_script',
            'entities':[{'entity_id':'a','segments':['EP01_A']}]}
        for value in ('','  ',None,[],{},True,123):
            with self.subTest(value=value):
                self.route['description']=value
                errors=[]
                contract.validate_voices(self.r,result,self.n,'draft',lambda *a:errors.append(a),lambda *a:None)
                self.assertIn(('VOICE_DESCRIPTION_REQUIRED','v'),errors)

    def test_missing_audio_and_unresolved_inventory_do_not_block_text_or_guess_mode(self):
        self.route.update(description='  本人声色原字保留  ',design={'mode':'description_only'})
        result=self.compose()
        self.assertEqual(result['appearances']['coverage'],'unresolved')
        self.assertEqual(self.route['description'],'  本人声色原字保留  ')
        self.assertIsNone(self.route['code'])
        self.assertFalse(any(r.get('kind')=='audio' for r in self.r['items']))

    def test_unused_missing_description_does_not_block_current_construction(self):
        self.r['voice_routes'].append({'id':'unused','entity_id':'b','description':'','state':'pending'})
        self.assertTrue(self.compose()['segments'])

    def test_text_floor_does_not_replace_full_recurring_design_validation(self):
        result=self.compose()
        errors=[]
        contract.validate_voices(self.r,result,self.n,'draft',lambda *a:errors.append(a),lambda *a:None)
        self.assertIn(('VOICE_DESIGN_REQUIRED','v'),errors)
        self.assertNotIn(('VOICE_DESCRIPTION_REQUIRED','v'),errors)


class MusicBanTests(unittest.TestCase):
    def test_explicit_negative_and_bounded_enumerations_are_legal(self):
        for text in ('不加配乐','不加背景词语或配乐','不添加音效或背景音乐','不加入人声、字幕及背景配乐'):
            with self.subTest(text=text):self.assertFalse(w.positive_bgm(text))

    def test_positive_later_clause_cannot_borrow_an_earlier_ban(self):
        for text in ('加入配乐','不加人声但加入配乐','不加配乐，随后加入背景音乐','不添加字幕；背景音乐响起'):
            with self.subTest(text=text):self.assertTrue(w.positive_bgm(text))


if __name__=='__main__':
    unittest.main()
