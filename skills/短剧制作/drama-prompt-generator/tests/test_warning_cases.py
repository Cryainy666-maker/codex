"""TEST FIXTURE source facts and sentence mechanics; not actual footage approval."""
import copy
import unittest
import test_production_contract as support
from test_workflow import w
from production_contract import boundary_speech_context,validate_sentence_boundaries,sentence_boundary_subject


def sentence_batch(text,offset,second_text=None):
    units=[{'id':'u','text':text,'speaker':'voice','type':'vo'}]
    second='u'
    if second_text is not None:
        second='v';units.append({'id':second,'text':second_text,'speaker':'voice','type':'vo'})
    return {'story_units':units,'segments':[
      {'id':'EP01_A','episode':'01','shots':[{'speech':[{'unit_id':'u','start':0,'end':offset}]}]},
      {'id':'EP01_B','episode':'01','shots':[{'speech':[{'unit_id':second,'start':offset if second=='u' else 0,'end':len(text if second=='u' else second_text)}]}]}]}


class WarningTests(unittest.TestCase):
    setUp=support.ProductionTests.setUp;tearDown=support.ProductionTests.tearDown
    flat=support.ProductionTests.flat;save=support.ProductionTests.save;codes=support.ProductionTests.codes
    ledger=support.ProductionTests.ledger;write_ledger=support.ProductionTests.write_ledger
    oracle=support.ProductionTests.oracle;triads=support.ProductionTests.triads
    export=support.ProductionTests.export;state_pair=support.ProductionTests.state_pair
    chain=support.ProductionTests.chain

    def test_W01_known_visible_process_cannot_collapse_into_completed_pose(self):
        sh=self.flat()[0][2]
        for ident,stages in [('sit',['standing','lowering','seated']),('rise',['seated','leaving_seat','standing']),('greet',['seated','standing','hands_approaching','grip'])]:
            path={'id':ident,'stages':stages};self.oracle(sh,action_paths=[path]);sh['state_facts']={'action_paths':[copy.deepcopy(path)]};self.triads()
            self.assertEqual(self.codes(),set())
            sh['state_facts']['action_paths'][0]['stages']=[stages[-1]];self.triads()
            self.assertIn('SOURCE_ACTION_PROCESS_MISSING_OR_CHANGED',self.codes())

    def test_W02_contact_surface_is_not_the_object_keyword(self):
        sh=self.flat()[0][2];start={'cup.support':'saucer','assembly.support':'hand'};end={'impact.surface_a':'saucer_bottom','impact.surface_b':'table','assembly.support':'table'}
        self.oracle(sh,start=start,end=end);sh['state_facts']={'start':copy.deepcopy(start),'end':copy.deepcopy(end)}
        cur=self.f.b['segments'][0]['shots'][1];cur['state_facts']={'start':copy.deepcopy(end)};self.oracle(cur,start=end);self.triads()
        self.assertEqual(self.codes(),set())
        sh['state_facts']['end']['impact.surface_a']='cup_bottom';sh['state_facts']['end']['impact.surface_b']='saucer';self.triads()
        self.assertIn('SOURCE_ACTION_STATE_CONFLICT',self.codes())

    def test_W03_visible_kettle_cup_sip_path_does_not_invent_unknown_put_down(self):
        sh=self.flat()[0][2];path={'id':'drink','stages':['holding_kettle','holding_white_cup','sipping','cup_lowered']}
        self.oracle(sh,action_paths=[path]);sh['state_facts']={'action_paths':[copy.deepcopy(path)]};self.triads();self.assertEqual(self.codes(),set())
        sh['state_facts']['action_paths'][0]['stages'].insert(1,'kettle_known_placed_on_table');self.triads()
        self.assertIn('SOURCE_ACTION_PROCESS_MISSING_OR_CHANGED',self.codes())
        sh['state_facts']['action_paths'][0]['stages']=path['stages'];self.triads();self.assertEqual(self.codes(),set())

    def test_W04_current_outfit_reference_not_inferred_from_same_face(self):
        sh=self.flat()[0][2];people={'ines':{'appearance_state':'current_casual','appearance_resource_id':'r1'}}
        self.oracle(sh,people=people);sh['state_facts']={'people':copy.deepcopy(people)};self.triads();self.assertEqual(self.codes(),set())
        sh['state_facts']['people']['ines']['appearance_state']='flashback_formal';self.triads()
        self.assertIn('SOURCE_APPEARANCE_STATE_CONFLICT',self.codes())
        sh['state_facts']['people']=copy.deepcopy(people);sh['resource_ids'].remove('r1');self.triads()
        self.assertIn('SOURCE_APPEARANCE_REFERENCE_CONFLICT',self.codes())
        sh['resource_ids'].insert(0,'r1');self.triads();self.assertEqual(self.codes(),set())

    def silent_split(self):
        a,b=self.f.b['segments'];first,rest=a['shots'];later=b['shots']
        left=copy.deepcopy(rest);left['speech']=[];left['action_ids']=[]
        right=copy.deepcopy(later[0]);right['speech']=[];right['action_ids']=[]
        a['shots']=[first,left];b['shots']=[right,rest]+later
        prior=None
        for seg in (a,b):
            for i,sh in enumerate(seg['shots']):
                sh['continuity']['from']=prior;prior=w.shot_key(seg,i)
        uid=first['speech'][0]['unit_id'];self.f.b['speech_pauses']={uid:'SYNTHETIC source pause only; not permission to split an unfinished sentence'}
        self.f.synthetic_auto_production=True;self.f.save();self.f.synthetic_auto_production=False;self.triads()
        return first,rest,uid

    def test_W05_nearest_speech_skips_silent_edges_and_pause_does_not_excuse_split(self):
        first,rest,uid=self.silent_split()
        self.assertIn('MID_SENTENCE_GENERATION_BOUNDARY',self.codes())
        context=boundary_speech_context(self.f.b)['EP01_B']
        self.assertEqual(context['previous']['target'],'EP01_A/shot01');self.assertEqual(context['following']['target'],'EP01_B/shot02')
        first['speech'][0]['end']=len(next(u['text'] for u in self.f.b['story_units'] if u['id']==uid));rest['speech']=[];self.triads()
        self.assertEqual(self.codes(),set());out=self.export('sentence_repaired')
        report=w.load(out/'03_源事实_连续摄影_变更保护.json');self.assertEqual(len(report['speech_boundaries']),1)

    def test_W06_same_id_multiple_complete_sentences_can_split_between_sentences(self):
        text='Décadas. Patético.';b=sentence_batch(text,len('Décadas.'))
        self.assertEqual(boundary_speech_context(b)['EP01_B']['status'],'complete_sentence_candidate')
        b=sentence_batch('Dijo: «Ven.» Después habló.',len('Dijo: «Ven.»'))
        self.assertEqual(boundary_speech_context(b)['EP01_B']['status'],'complete_sentence_candidate')

    def test_W07_different_unit_id_does_not_prove_complete_sentence(self):
        b=sentence_batch('No puedo porque',len('No puedo porque'),'todavía no llegó.')
        self.assertEqual(boundary_speech_context(b)['EP01_B']['status'],'needs_human_sentence_review')

    def test_W08_abbreviation_decimal_ellipsis_remain_unverified(self):
        for text,offset in [('El Dr. volvió.',len('El Dr.')),('Costó 3.14 euros.',len('Costó 3.')),('Quizá... después.',len('Quizá...'))]:
            self.assertEqual(boundary_speech_context(sentence_batch(text,offset))['EP01_B']['status'],'needs_human_sentence_review')

    def test_W09_warning_route_and_current_sentence_anchor_are_required(self):
        receipt=self.f.b['readings'].pop('warning_cases');self.assertIn('READING_MISSING_STALE_OR_WRONG',self.codes())
        self.f.b['readings']['warning_cases']=receipt;self.save();self.f.reviews();self.assertEqual(self.codes('delivery'),set())
        p=w.resolve(self.f.b['reviews']['continuity']['evidence'],self.f.pp.parent);data=w.load(p)
        for row in data['items']:row['checks']['continuity']['checked_text'].pop('segment.speech_boundary',None)
        w.write(p,data);self.f.b['reviews']['continuity']['evidence']=w.ref(p,self.f.pp.parent)
        self.assertIn('CONTINUITY_SPEECH_BOUNDARY_EVIDENCE_REQUIRED',self.codes('delivery'))

    def test_W10_cross_shot_same_segment_and_sourced_completed_pose_are_legal(self):
        self.assertEqual(self.codes(),set())
        sh=self.flat()[0][2];sh['state_facts']={'actions':[{'id':'adopted_result','phase':'completed'}]};self.triads()
        self.assertEqual(self.codes(),set())

    def sentence_check(self,batch,stage='draft'):
        errors=[];warnings=[]
        def file_check(ref,root,where):
            self.assertTrue(w.resolve(ref,root).is_file());self.assertEqual(w.digest(w.resolve(ref,root)),ref['sha256'])
        records=validate_sentence_boundaries(self.f.p,batch,self.f.pp.parent,stage,file_check,
          lambda code,*a:errors.append(code),lambda code,*a:warnings.append(code))
        return errors,warnings,records

    def test_independent_unpunctuated_complete_answers_need_current_specific_review(self):
        b=sentence_batch('Sí\nNo',len('Sí'));context=boundary_speech_context(b)['EP01_B']
        self.assertEqual(context['status'],'needs_human_sentence_review')
        errors,warnings,_=self.sentence_check(b);self.assertEqual(errors,[]);self.assertIn('SENTENCE_BOUNDARY_REVIEW_REQUIRED',warnings)
        self.assertIn('SENTENCE_BOUNDARY_REVIEW_REQUIRED',self.sentence_check(b,'delivery')[0])
        b['sentence_boundary_reviews']={'EP01_B':{'status':'reviewed','complete':True,'reviewer':'SYNTHETIC independent source reviewer',
          'reason':'SYNTHETIC adopted source has two independent one-word answers separated by a line break; original text preserved',
          'subject_sha256':sentence_boundary_subject(self.f.p,'EP01_B',context),'evidence':w.ref(self.f.evidence,self.f.pp.parent)}}
        errors,warnings,records=self.sentence_check(b,'delivery');self.assertEqual(errors,[]);self.assertEqual(records[0]['status'],'reviewed_complete_sentence')
        b['segments'][0]['shots'][0]['speech'][0]['end']=1
        self.assertIn('SENTENCE_BOUNDARY_REVIEW_INVALID_OR_STALE',self.sentence_check(b,'delivery')[0])

    def test_word_interior_split_cannot_be_waived_by_sentence_review(self):
        b=sentence_batch('Gracias por venir.',3);context=boundary_speech_context(b)['EP01_B']
        b['sentence_boundary_reviews']={'EP01_B':{'status':'reviewed','complete':True,'reviewer':'SYNTHETIC',
          'reason':'SYNTHETIC intentionally wrong claim for word-interior negative control',
          'subject_sha256':sentence_boundary_subject(self.f.p,'EP01_B',context),'evidence':w.ref(self.f.evidence,self.f.pp.parent)}}
        self.assertIn('MID_SENTENCE_GENERATION_BOUNDARY',self.sentence_check(b,'delivery')[0])

    def test_root_generic_sentence_review_reason_cannot_fake_specific_review(self):
        b=sentence_batch('Sí\nNo',2);context=boundary_speech_context(b)['EP01_B']
        row={'status':'reviewed','complete':True,'reviewer':'SYNTHETIC','reason':'',
          'subject_sha256':sentence_boundary_subject(self.f.p,'EP01_B',context),'evidence':w.ref(self.f.evidence,self.f.pp.parent)}
        b['sentence_boundary_reviews']={'EP01_B':row}
        for text in ('全部通过','通过。','都通过！','ALL PASS.','无问题。','已检查','Sin problemas.'):
            row['reason']=text;self.assertIn('SENTENCE_BOUNDARY_REVIEW_INVALID_OR_STALE',self.sentence_check(b,'delivery')[0])
        row['reason']='两句独立短答按本项目采用原声断开，文字未改，仅确认换行处完整句';self.assertEqual(self.sentence_check(b,'delivery')[0],[])

    def test_independent_local_fingerprint_tracks_remote_nearest_speech_across_silence(self):
        self.chain(count=2,seconds=1.3)
        segs=self.f.b['segments'];segs[3]['shots'][0]['speech']=segs[2]['shots'][0]['speech'];segs[2]['shots'][0]['speech']=[]
        self.triads();self.assertEqual(self.codes(),set())
        context=boundary_speech_context(self.f.b)['EP01_D'];self.assertEqual(context['previous']['target'],'EP01_A/shot01')
        old=w.snapshot(self.f.pp,'EP01_D')
        segs[0]['shots'][0]['speech'][0]['end']-=1;self.save()
        self.assertNotEqual(old,w.snapshot(self.f.pp,'EP01_D'))


if __name__=='__main__':unittest.main()
