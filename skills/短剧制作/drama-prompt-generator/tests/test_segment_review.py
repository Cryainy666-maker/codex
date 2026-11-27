"""Synthetic observations exercise the CLI only; no generated review stands in for independent reading."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

import test_ten_render_merge as fixture
import prompt_workflow as api
import segment_review as review
import production_contract as pc


class SegmentReview(unittest.TestCase):
    def setUp(self):
        self.base = fixture.TenRenderMerge()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.t,self.seg,self.sh,_ = self.base.project_and_shot(api.GENERATED_SPEECH)
        self.p = self.t.root/'project.json'
        self.sh.update(motion='dolly_in', camera='从门边向人物短推')
        self.sh['photography'].update(body='dolly_in', direction='从门边向人物短推')
        for container in (self.t.p,self.t.r,self.t.b):
            container.update(protocol=api.PROTOCOL,project_id=self.t.p['project_id'])
        self.t.store()

    def cli(self,*args,ok=True):
        proc = subprocess.run([sys.executable,'-B','-X','utf8',api.__file__,*args],
                              cwd=self.t.root, capture_output=True,encoding='utf8')
        self.assertEqual(proc.returncode==0,ok,proc.stdout[-1600:]+proc.stderr[-400:])
        return json.loads(proc.stdout)

    def receipt(self,p,role):
        findings = []
        if p['scope']=='segment':
            prior = p.get('previous')
            for row in p['shots']:
                codes = [a['code'] for a in row['attention']]
                action_codes = {'SHOT_ACTION_VISIBILITY_REVIEW', 'SHOT_ACTION_HANDOFF_REVIEW'}
                anchors = [{'id':row['id'],'field':'镜头','quote':row['fields']['镜头'],
                            'attention':[code for code in codes if code not in action_codes]}]
                if 'SHOT_ACTION_VISIBILITY_REVIEW' in codes:
                    action = dict(id=row['id'], field='画面', quote=row['fields']['画面'],
                                  attention=[code for code in codes if code in action_codes])
                    if 'SHOT_ACTION_HANDOFF_REVIEW' in codes:
                        action['previous_quote'] = prior['fields']['画面']
                    anchors.append(action)
                prior = row
                for field in ('旁白','对白'):
                    if row['fields'][field]!='无':
                        anchors.append({'id':row['id'],'field':field,'quote':row['fields'][field]})
                if any(part.get('route')=='post_production' for part in row.get('source_speech',[])):
                    anchors.append({'id':row['id'],'field':'source_voice','quote':row['source_voice']})
                findings.append({'observation':f"SYNTHETIC review of the room framing at {row['id']} for {role}",
                                 'anchors':anchors})
        else:
            for seg in p['segments']:
                findings.append({'observation':'SYNTHETIC readthrough of '+seg['id'],
                                 'anchors':[{'id':seg['id'],'field':'copy_text','quote':seg['copy_text'].splitlines()[0]}]})
        return {**{key:p[key] for key in ('scope','project_id','id','subject_sha256')},
                'protocol':review.PROTOCOL,'role':role,'reviewer':'SYNTHETIC-'+role,
                'status':'pass','observation':'SYNTHETIC framing, source and continuity checked','findings':findings}

    def next_segment(self):
        second=copy.deepcopy(self.seg)
        second.update(id='EP01_B',label='B')
        shot=second['shots'][0]
        shot.update(speech=[],size='特写',framing='门外侧逆向看人物的右手',angle_key='door_handle',
                    motion='pan',camera='沿门把从左向右横摇')
        shot['photography'].update(relation='cut',camera_pos='门外侧',composition=['右手握紧门把'], lens_mm=85,
                                  camera_distance_m=.5, viewpoint_key='door_handle',body='pan',direction='向右横摇')
        shot['shot_design'].update(framing='右手握紧门把',focus='门把和指关节')
        shot['shot_design']['transition']={'kind':'hard_cut','basis':['action'],'exit':'门内抬眼转头',
             'entry':'门把上手指握紧','instruction':'转身时切到右手握门把'}
        shot['transition']=api.shot_design.transition_text(shot)
        shot['visible_cut_review']=dict(pair_sha256=pc.visible_cut_subject(self.sh,shot),reviewer='fixture visual reviewer',
            previous_end='半身与敞门同框',current_open='右手握紧门把',visible_change='全身关系切到手指握把的局部。')
        return second

    def test_dialogue_fixed_segment_reaches_review_with_fixed_targets(self):
        self.t.p['config']['speech_output']=api.DIALOGUE_ONLY
        self.sh.update(motion='fixed',camera='固定看门内')
        self.sh['photography'].update(body='fixed')
        self.sh['photography'].pop('direction',None)
        self.t.b['segments']=[]
        self.t.store()
        candidate=self.t.root/'fixed-segment.json'
        api.write(candidate,self.seg)
        submitted=self.cli('segment-submit','--project',str(self.p),'--input',str(candidate))
        packet=submitted['packet']
        row=submitted['creative_review']['segments'][0]
        self.assertEqual(row['status'],'pending')
        self.assertEqual(row.get('errors', []), [])
        self.assertEqual(packet['fixed_camera_review']['targets'],[['EP01_A/shot01']])
        self.assertEqual(review.queue(api,self.p,segment=self.seg['id'])['packet'],packet)
        signed=self.receipt(packet,'main')
        self.assertEqual(review.submit(api,self.p,signed)['status'],'REVIEW_RECEIPT_SAVED')

    def test_action_review_requires_current_framing_and_previous_picture(self):
        second = self.next_segment()
        current = second['shots'][0]
        current['shot_design']['transition'].update(kind='action_match')
        current['transition'] = api.shot_design.transition_text(current)
        current['visible_cut_review']['pair_sha256'] = pc.visible_cut_subject(self.sh, current)
        self.t.b['segments'].append(second)
        self.t.store()
        packet = review.queue(api, self.p, segment=second['id'])['packet']
        receipt = self.receipt(packet, 'main')
        finding = receipt['findings'][0]
        action = next(anchor for anchor in finding['anchors'] if anchor['field'] == '画面')
        self.assertIn('SHOT_ACTION_HANDOFF_REVIEW', action['attention'])
        review.validate_receipt(api, receipt, packet)
        earlier = action.pop('previous_quote')
        with self.assertRaisesRegex(ValueError, 'REVIEW_PREVIOUS_QUOTE_REQUIRED'):
            review.validate_receipt(api, receipt, packet)
        action['previous_quote'] = earlier
        finding['anchors'].pop(0)
        with self.assertRaisesRegex(ValueError, 'REVIEW_ACTION_FRAMING_REQUIRED'):
            review.validate_receipt(api, receipt, packet)

    def test_hidden_cut_basis_invalidates_same_copy_receipt(self):
        second=self.next_segment()
        change=second['shots'][0]['shot_design']['transition']
        change['basis']=['none']
        self.t.b['segments'].append(second)
        self.t.store()
        initial=review.queue(api,self.p,segment=second['id'])['packet']
        signed=self.receipt(initial,'main')
        review.submit(api,self.p,signed)
        change['basis']=['action']
        self.t.store()
        updated=review.queue(api,self.p,segment=second['id'])
        self.assertEqual(updated['packet']['copy_text'],initial['copy_text'])
        self.assertNotEqual(updated['packet']['subject_sha256'],initial['subject_sha256'])
        self.assertIn('main',updated['creative_review']['segments'][0]['missing_roles'])
        with self.assertRaisesRegex(ValueError,'REVIEW_WRONG_SUBJECT'):
            review.submit(api,self.p,signed)

    def test_unknown_library_choices_return_draft_without_fake_copy(self):
        self.sh['shot_design']['composition']='invented_composition'
        self.sh['shot_design']['effects']=[dict(slot='accent',sound='意图明确的短声',when='开门时',kind='invented_sfx')]
        self.sh['photography'].update(optics='invented_camera',lens_mm=-2)
        self.sh['size']='invented_size'
        self.t.b['segments']=[]
        self.t.store()
        candidate=self.t.root/'bad-option.json'
        api.write(candidate,self.seg)
        submitted=self.cli('segment-submit','--project',str(self.p),'--input',str(candidate))
        self.assertEqual(submitted['status'],'SEGMENT_RETURNED_FOR_REPAIR')
        packet=submitted['packet']
        self.assertEqual((packet['copy_text'],packet['shots']),('',[]))
        self.assertTrue(packet['candidate_sha256'])
        errors=submitted['creative_review']['segments'][0]['errors']
        self.assertTrue({'SHOT_COMPOSITION_UNKNOWN','SHOT_CAMERA_DECLARATION_INVALID','COLUMN_MOTION_UNKNOWN',
                         'COLUMN_CAMERA_NUMBER_INVALID','SHOT_SFX_OPTION_UNKNOWN'} <= {row['code'] for row in errors})
        self.assertEqual({row['target'] for row in errors},{'EP01_A/shot01'})
        with self.assertRaisesRegex(ValueError,'REVIEW_COPY_UNAVAILABLE'):
            review.submit(api,self.p,self.receipt(packet,'author'))

    def test_changed_adopted_file_cannot_keep_old_segment_review(self):
        current=review.queue(api,self.p,segment=self.seg['id'])['packet']
        for role in review.ROLES:
            review.submit(api,self.p,self.receipt(current,role))
        for source in ('script','names'):
            with self.subTest(source=source):
                path=api.resolve(self.t.p['sources'][source],self.p.parent)
                path.write_bytes(path.read_bytes()+b'\n')
                with self.assertRaisesRegex(ValueError,'REVIEW_ADOPTED_SOURCE_STALE:'+source):
                    review.queue(api,self.p,segment=self.seg['id'])
                self.t.p['sources'][source]=api.ref(path,self.p.parent)
                self.t.store()
                fresh=review.queue(api,self.p,segment=self.seg['id'])
                self.assertEqual(fresh['packet']['copy_text'],current['copy_text'])
                self.assertEqual(fresh['creative_review']['segments'][0]['status'],'pending')
                self.assertNotEqual(fresh['packet']['subject_sha256'],current['subject_sha256'])

    def test_visual_short_codes_must_be_bound_but_protected_text_survives(self):
        original=self.sh['space']
        self.sh['space']=original+' 裸用S9999作为视线背景。'
        self.t.store()
        result=review.queue(api,self.p,segment=self.seg['id'])
        row=result['creative_review']['segments'][0]
        self.assertEqual(row['status'],'changes_requested')
        self.assertIn(dict(code='UNDECLARED_OR_WRONG_ROLE_CODE',target='EP01_A/shot01',
                           detail='场景与站位：S9999'),row['errors'])
        with self.assertRaisesRegex(ValueError,'REVIEW_CREATIVE_CONFLICT'):
            review.submit(api,self.p,self.receipt(result['packet'],'author'))
        self.sh['space']=original+' 桌边留一张A4打印纸，纸面写着“S9999”。'
        self.t.store()
        result=review.queue(api,self.p,segment=self.seg['id'])
        self.assertEqual(result['creative_review']['segments'][0]['status'],'pending')
        self.assertIn('A4打印纸，纸面写着“S9999”',result['packet']['copy_text'])

    def test_first_segment_submit_review_then_next_segment_and_resume(self):
        self.t.b['segments']=[]
        self.t.store()
        first=self.t.root/'first.json';api.write(first,self.seg)
        submitted=self.cli('segment-submit','--project',str(self.p),'--input',str(first))
        p=submitted['packet']
        self.assertEqual(submitted['creative_review']['segments'][0]['missing_roles'],list(review.ROLES))
        for role in review.ROLES:
            path=self.t.root/(role+'.json')
            api.write(path,self.receipt(p,role))
            self.assertEqual(self.cli('review-submit','--project',str(self.p),'--receipt',str(path))['status'],'REVIEW_RECEIPT_SAVED')
        self.assertEqual(self.cli('review-submit','--project',str(self.p),'--receipt',str(path))['status'],'REVIEW_RECEIPT_CURRENT')
        second=self.next_segment()
        b=self.t.root/'second.json'; api.write(b,second)
        self.cli('segment-submit','--project',str(self.p),'--input',str(b))
        full=self.cli('review-queue','--project',str(self.p))['creative_review']
        self.assertEqual(full['segments'][0]['status'],'reviewed')
        self.assertEqual(full['segments'][0]['subject_sha256'],p['subject_sha256'])
        self.assertNotEqual(full['segments'][1]['status'],'reviewed')
        self.assertEqual(full['episodes'][0]['coverage'],'task_segments_only')
        resumed=self.cli('review-queue','--project',str(self.p),'--segment',second['id'])['packet']
        self.assertEqual(resumed['previous']['id'],p['shots'][0]['id'])
        self.assertEqual(resumed['subject_sha256'],full['segments'][1]['subject_sha256'])
        keydir=review.receipt_dir(api,self.p,p)
        (keydir/'main.json').unlink()
        remaining=review.queue(api,self.p,segment=self.seg['id'])['creative_review']['segments'][0]
        self.assertEqual(remaining['missing_roles'],['main'])
        second['shots'][0]['picture']='Image1004转身望向窗外。'
        api.write(b,second)
        failed=self.cli('segment-submit','--project',str(self.p),'--input',str(b),ok=False)
        self.assertIn('REVIEW_EXISTING_SEGMENT_USE_PATCH',str(failed))

    def test_current_quotes_scoped_group_and_stale_receipt(self):
        p=review.queue(api,self.p,segment=self.seg['id'])['packet']
        signed=self.receipt(p,'main')
        no_evidence=dict(signed,findings=[])
        with self.assertRaisesRegex(ValueError,'TARGET_FINDINGS'):
            review.submit(api,self.p,no_evidence)
        bad=copy.deepcopy(signed)
        bad['findings'][0]['anchors'][0]['quote']='Not present in the final copy'
        with self.assertRaisesRegex(ValueError,'QUOTE_MISMATCH'):
            review.submit(api,self.p,bad)
        row = copy.deepcopy(p['shots'][0]);row['id']='EP01_A/shot02'
        both=dict(p,shots=[p['shots'][0],row])
        gathered=copy.deepcopy(signed)
        gathered['findings'][0]['anchors'] += [dict(a,id=row['id']) for a in gathered['findings'][0]['anchors']]
        with self.assertRaisesRegex(ValueError,'GROUP_SHARED_FACT'):
            review.validate_receipt(api,gathered,both)
        common=p['shots'][0]['fields']['镜头']
        gathered['findings'][0].update(shared_quote=common,observation='SYNTHETIC shared framing '+common)
        review.validate_receipt(api,gathered,both)
        self.t.b['segments'][0]['shots'][0]['picture']='Image1004回望门口。'
        self.t.store()
        with self.assertRaisesRegex(ValueError,'WRONG_SUBJECT'):
            review.submit(api,self.p,signed)

    def test_partial_native_plan_and_distinct_second_plan_keep_separate_frozen_origins(self):
        first=self.seg
        second=self.next_segment()
        self.t.b['segments']=[]
        self.t.store()
        def candidate_for(rows,plan_file,output):
            uid=self.sh['speech'][0]['unit_id']
            plan={'project_id':self.t.p['project_id'],'input_sha256':'a'*64,'construction_contract':self.t.b['construction_contract'],
                  'scenes':[{'episode':'01','source_ids':[uid],'events':[{'unit_ids':[uid],'shots':
                      [copy.deepcopy(sh) for seg in rows for sh in seg['shots']]}]}]}
            api.write(plan_file,plan)
            batch=dict(self.t.b,segments=rows)
            batch['construction_source']=review.make_origin(api,plan_file,self.t.root,plan,batch)
            api.write(output,batch)
        # The first scope is a prefix of a valid longer origin, the second has an independent author file.
        path=self.t.root/'current-author-plan.json'
        one=self.t.root/'one.json'
        candidate_for([first,second],path,one)
        r1=self.cli('segment-submit','--project',str(self.p),'--input',str(one),'--segment',first['id'])
        self.assertEqual(r1['creative_review']['errors'],[])
        for role in review.ROLES:
            review.submit(api,self.p,self.receipt(r1['packet'],role))
        two=self.t.root/'two.json'
        candidate_for([second],path,two)
        r2=self.cli('segment-submit','--project',str(self.p),'--input',str(two),'--segment',second['id'])
        self.assertEqual(r2['creative_review']['errors'],[])
        full=review.queue(api,self.p)['creative_review']
        self.assertEqual(full['errors'],[])
        self.assertEqual(full['segments'][0]['status'],'reviewed')
        groups=api.load(self.t.root/'batch.json')['construction_sources']
        self.assertEqual([g['segment_ids'] for g in groups],[[first['id']],[second['id']]])
        self.assertNotEqual(groups[0]['source']['sha256'],groups[1]['source']['sha256'])
        before=api.load(self.t.root/'batch.json');after=copy.deepcopy(before)
        after['segments'][1]['shots'][0]['picture']='Image1004的手指离开门把。'
        patch=self.t.root/'local-edit.json';api.write(patch,{'shot':second['id'],'picture':after['segments'][1]['shots'][0]['picture']})
        review.record_patch(api,self.t.p,before,after,patch,self.t.root)
        self.assertEqual(review.construction_errors(api,self.p,self.t.p,after,[]),[])
        self.assertEqual(before['construction_sources'][0],after['construction_sources'][0])
        api.write(patch,{'shot':'someone later overwrote that revision'})
        self.assertIn('CREATIVE_AUTHOR_PATCH_STALE',review.construction_errors(api,self.p,self.t.p,after,[]))

    def test_risk_requires_the_matching_visible_or_audible_evidence(self):
        pkt=review.queue(api,self.p,segment=self.seg['id'])['packet']
        for code in ('SHOT_VOCAL_SFX_SOURCE_REVIEW','SPEECH_QUIET_DELIVERY_REVIEW','SPEECH_ENDING_REVIEW'):
            with self.subTest(code=code):
                pkt['shots'][0]['attention']=[dict(code=code,detail='SYNTHETIC audio-specific evidence')]
                receipt=self.receipt(pkt,'main')
                with self.assertRaisesRegex(ValueError,'ATTENTION_WRONG_FIELD'):
                    review.validate_receipt(api,receipt,pkt)

    def test_hard_cut_and_location_reviews_require_actual_previous_words(self):
        second=self.next_segment()
        self.t.b['segments'].append(second)
        self.t.store()
        packet=review.queue(api,self.p,segment=second['id'])['packet']
        current=packet['shots'][0]
        for code, column in [('CUT_HARD_CARRY_FACT_REVIEW','镜头'),
                             ('SHOT_LOCATION_BOUNDARY_REVIEW','场景与站位'),
                             ('SHOT_COMBINED_LOCATION_BOUNDARY_REVIEW','场景与站位')]:
            with self.subTest(code=code):
                current['attention']=[dict(code=code,detail='SYNTHETIC requires reading both actual frames')]
                signed=self.receipt(packet,'main')
                anchor=signed['findings'][0]['anchors'][0]
                anchor.update(field=column,quote=current['fields'][column])
                with self.assertRaisesRegex(ValueError,'REVIEW_PREVIOUS_QUOTE_REQUIRED'):
                    review.validate_receipt(api,signed,packet)
                anchor['previous_quote']='文字不在前镜'
                with self.assertRaisesRegex(ValueError,'REVIEW_PREVIOUS_QUOTE_REQUIRED'):
                    review.validate_receipt(api,signed,packet)
                anchor['previous_quote']=packet['previous']['fields'][column]
                review.validate_receipt(api,signed,packet)

    def test_post_voice_windows_are_visible_and_must_be_read(self):
        self.t.p['config']['speech_output']=api.DIALOGUE_ONLY
        self.t.store()
        pkt=review.queue(api,self.p,segment=self.seg['id'])['packet']
        shot=pkt['shots'][0];native=self.sh['speech'][0];source=shot['source_speech'][0]
        self.assertEqual(shot['fields']['旁白'],'无')
        self.assertEqual(source['route'],'post_production')
        for key in ('unit_id','start','end','window_start','window_end','performance'):
            self.assertEqual(source[key],native[key])
        self.assertEqual(shot['source_voice'],source['source_text'])
        signed=self.receipt(pkt,'main')
        review.validate_receipt(api,signed,pkt)
        signed['findings'][0]['anchors']=[a for a in signed['findings'][0]['anchors'] if a['field']!='source_voice']
        with self.assertRaisesRegex(ValueError,'POST_VOICE_OBSERVATION_REQUIRED'):
            review.validate_receipt(api,signed,pkt)

    def test_plan_must_actually_contain_the_declared_shots(self):
        self.assertEqual(review.construction_errors(api,self.p,self.t.p,self.t.b,[]),['CREATIVE_AUTHOR_PLAN_REQUIRED'])
        actual=copy.deepcopy(self.sh)
        stub={'project_id':self.t.p['project_id'],'input_sha256':'a'*64,'construction_contract':self.t.b['construction_contract'],
              'scenes':[{'episode':'01','source_ids':review.source_ids(actual),'events':[{'unit_ids':review.source_ids(actual),'shots':[actual]}]}]}
        path=self.t.root/'author.json'
        def state():
            api.write(path,stub)
            self.t.b['construction_source']=review.make_origin(api,path,self.t.root,stub,self.t.b)
            return review.construction_errors(api,self.p,self.t.p,self.t.b,[])
        self.assertEqual(state(),[])
        actual['purpose']='another real plan that frames another action'
        self.assertEqual(state(),['CREATIVE_AUTHOR_SHOTS_MISMATCH'])
        actual['purpose']=self.sh['purpose']
        stub['scenes'][0]['events'][0]['unit_ids']=['other-actual-source']
        self.assertEqual(state(),['CREATIVE_AUTHOR_PLAN_MISMATCH'])
        stub['scenes']=[{}]
        self.assertEqual(state(),['CREATIVE_AUTHOR_PLAN_MISMATCH'])

    def test_whole_episode_review_and_rework_on_boundary_change(self):
        source_path=self.t.root/'source.json'
        source=api.load(source_path)
        source[0]['scenes'][0]['beats']=[source[0]['scenes'][0]['beats'][2]]
        api.write(source_path,source)
        self.t.p['sources']['script']=api.ref(source_path,self.t.root)
        self.t.b['story_units']=api.normalize_script(source,self.t.n)
        self.sh['speech'][0]['unit_id']=self.t.b['story_units'][0]['id']
        self.t.store()
        seg=review.queue(api,self.p,segment=self.seg['id'])['packet']
        for role in review.ROLES:
            review.submit(api,self.p,self.receipt(seg,role))
        ep=review.queue(api,self.p,episode='01')['packet']
        self.assertEqual(ep['coverage'],'full_episode')
        for role in review.ROLES:
            review.submit(api,self.p,self.receipt(ep,role))
        self.assertEqual(review.queue(api,self.p)['creative_review']['episodes'][0]['status'],'reviewed')
        self.sh['picture']='Image1004转身看见门缝。'
        self.t.store()
        submitted=review.queue(api,self.p)['creative_review']
        self.assertEqual(submitted['episodes'][0]['status'],'waiting_segments')
        self.assertNotEqual(submitted['episodes'][0]['subject_sha256'],ep['subject_sha256'])
        with self.assertRaisesRegex(ValueError,'WRONG_SUBJECT'):
            review.submit(api,self.p,self.receipt(ep,'partner'))

    def test_preferred_transitions_episode_floor_counts_segment_boundary_and_only_blocks_full_episode(self):
        source_path=self.t.root/'source.json'
        self.t.p['sources']['assets']=api.ref(self.t.root/'ten-assets.json',self.t.root)
        source=api.load(source_path)
        one_beat=copy.deepcopy(source)
        one_beat[0]['scenes'][0]['beats']=[one_beat[0]['scenes'][0]['beats'][2]]
        def set_source(value):
            api.write(source_path,value)
            self.t.p['sources']['script']=api.ref(source_path,self.t.root)
            self.t.b['story_units']=api.normalize_script(value,self.t.n)
            self.sh['speech'][0]['unit_id']=next(u['id'] for u in self.t.b['story_units']
                                                if u['type']=='vo')
        set_source(one_beat)
        second=self.next_segment()
        self.t.b['segments']=[self.seg,second]
        plain=copy.deepcopy(second['shots'][0])
        preferred=copy.deepcopy(plain)
        preferred['shot_design']['transition']=dict(kind='graphic_match',basis=['visual'],
            instruction='顺着右下角的圆形轮廓从衣扣切到门把',exit='衣扣的圆沿位于右下角',
            entry='门把在右下角露出相同圆沿')
        preferred['transition']=api.shot_design.transition_text(preferred)
        for cuts, chosen, required, accepted in [(4,1,1,True),(20,5,5,True),(20,4,5,False),
                                                  (5,1,2,False),(5,2,2,True)]:
            with self.subTest(cuts=cuts,chosen=chosen):
                second['shots']=[copy.deepcopy(preferred if i<chosen else plain) for i in range(cuts)]
                previous=self.sh
                for index,shot in enumerate(second['shots']):
                    if index % 2:
                        for key in ('size','framing','angle_key','camera','motion','photography'):
                            shot[key]=copy.deepcopy(self.sh[key])
                        shot['photography']['relation']='cut'
                        shot['shot_design']['framing']=self.sh['shot_design']['framing']
                        shot['visible_cut_review'].update(previous_end='右手握紧门把',current_open='半身与敞门同框')
                    shot['visible_cut_review']['pair_sha256']=pc.visible_cut_subject(previous,shot)
                    previous=shot
                self.t.store()
                data=review.queue(api,self.p,episode='01')
                packet=data['packet']
                self.assertEqual(packet['coverage'],'full_episode')
                self.assertEqual(packet['preferred_transitions'],dict(eligible_count=cuts,
                                     preferred_count=chosen,minimum_count=required,
                                     status='meets_minimum' if accepted else 'below_minimum'))
                self.assertEqual(bool(packet.get('rhythm_errors')),not accepted)
                if not accepted:
                    self.assertEqual(data['creative_review']['episodes'][0]['status'],'changes_requested')
                    with self.assertRaisesRegex(ValueError,'PREFERRED_TRANSITION_EPISODE_RATIO_LOW'):
                        review.submit(api,self.p,self.receipt(packet,'main'))
                    finding=next(e for e in api.check(self.p,'delivery')['errors']
                                 if e['code']=='PREFERRED_TRANSITION_EPISODE_RATIO_LOW')
                    self.assertEqual(finding['where'],'01')
                seg_packet=review.queue(api,self.p,segment=self.seg['id'])['packet']
                self.assertFalse(seg_packet.get('rhythm_errors'))
        second['shots']=[plain]
        set_source(source)
        self.t.store()
        partial=review.queue(api,self.p,episode='01')['packet']
        self.assertEqual(partial['coverage'],'task_segments_only')
        self.assertEqual(partial['preferred_transitions']['eligible_count'],1)
        self.assertEqual(partial['preferred_transitions']['status'],'partial_episode')
        self.assertFalse(partial.get('rhythm_errors'))
        self.t.b['segments']=[self.seg]
        set_source(one_beat)
        self.t.store()
        single=review.queue(api,self.p,episode='01')['packet']
        self.assertEqual(single['preferred_transitions'],dict(eligible_count=0,preferred_count=0,
                                                              minimum_count=0,status='not_applicable'))

    def test_preferred_cut_receipt_requires_visible_evidence_from_both_shots(self):
        second=self.next_segment()
        shot=second['shots'][0]
        shot['shot_design']['transition']=dict(kind='foreground_wipe',basis=['visual'],
            instruction='前镜门板扫满画面，后镜顺门板揭开握把的手',
            exit='门板向右扫满画面',entry='门板右移露出握把的手')
        self.sh['picture']='门板下沿向右掠过，遮住画面。'
        shot['picture']='门板右移露出握把的手。'
        shot['transition']=api.shot_design.transition_text(shot)
        shot['visible_cut_review']['pair_sha256']=pc.visible_cut_subject(self.sh,shot)
        self.t.b['segments'].append(second)
        self.t.store()
        packet=review.queue(api,self.p,segment=second['id'])['packet']
        row=packet['shots'][0]
        code='CUT_PREFERRED_ENDPOINTS_REVIEW'
        self.assertIn(code,[r['code'] for r in row['attention']])
        receipt=self.receipt(packet,'main')
        anchor=receipt['findings'][0]['anchors'][0]
        anchor.update(field='转场',quote=row['fields']['转场'])
        with self.assertRaisesRegex(ValueError,'REVIEW_ATTENTION_WRONG_FIELD'):
            review.validate_receipt(api,receipt,packet)
        anchor.update(field='画面',quote='门板右移露出握把的手')
        receipt['findings'][0]['anchors'].append(dict(id=row['id'], field='镜头', quote=row['fields']['镜头']))
        with self.assertRaisesRegex(ValueError,'REVIEW_PREVIOUS_QUOTE_REQUIRED'):
            review.validate_receipt(api,receipt,packet)
        anchor['previous_quote']='门板下沿向右掠过'
        review.validate_receipt(api,receipt,packet)

    def test_future_malformed_camera_does_not_break_the_current_segment_queue(self):
        second=self.next_segment()
        second['shots'][0]['photography']=['bad existing value']
        self.t.b['segments'].append(second)
        self.t.store()
        current=review.queue(api,self.p,segment=self.seg['id'])
        self.assertEqual(current['creative_review']['segments'][0]['status'],'pending')
        broken=review.queue(api,self.p,segment=second['id'])
        self.assertEqual(broken['creative_review']['segments'][0]['status'],'changes_requested')
        self.assertTrue(broken['packet']['copy_errors'])
        self.assertEqual(broken['packet']['preferred_transitions']['preferred_count'],0)

    def test_inexact_performance_cue_requires_its_source_slice_before_signing(self):
        speech=self.sh['speech'][0]
        unit=next(u for u in self.t.b['story_units'] if u['id']==speech['unit_id'])
        self.assertNotIn('tocar',unit['text'])
        speech['performance']='重读 tocar'
        self.t.store()
        packet=review.queue(api,self.p,segment=self.seg['id'])['packet']
        row=packet['shots'][0]
        code='SPEECH_SLICE_DIRECTION_REVIEW'
        self.assertIn(code,[issue['code'] for issue in row['attention']])
        signed=self.receipt(packet,'partner')
        with self.assertRaisesRegex(ValueError,'REVIEW_ATTENTION_WRONG_FIELD'):
            review.validate_receipt(api,signed,packet)
        anchor=signed['findings'][0]['anchors'][0]
        anchor['attention'].remove(code)
        signed['findings'][0]['anchors'].append(dict(id=row['id'],field='source_voice',
                                                     quote=row['source_voice'],attention=[code]))
        review.validate_receipt(api,signed,packet)

    def test_conflicting_reviewers_and_explicit_rejection_update(self):
        pkt=review.queue(api,self.p,segment=self.seg['id'])['packet']
        first=self.receipt(pkt,'author')
        review.submit(api,self.p,first)
        other=self.receipt(pkt,'main')
        other['reviewer']=first['reviewer'].lower()
        with self.assertRaisesRegex(ValueError,'DISTINCT_REVIEWERS'):
            review.submit(api,self.p,other)
        changed=copy.deepcopy(first)
        changed['status']='fail'
        path=review.receipt_dir(api,self.p,pkt)/'author.json'
        with self.assertRaisesRegex(ValueError,'RECEIPT_CONFLICT'):
            review.submit(api,self.p,changed)
        changed['supersedes_sha256']=api.digest(path)
        review.submit(api,self.p,changed)
        self.assertEqual(review.queue(api,self.p,segment=self.seg['id'])['creative_review']['segments'][0]['status'],
                         'changes_requested')

    def test_episode_readthrough_requires_current_segments_and_real_source(self):
        data=review.queue(api,self.p,episode='1')
        self.assertEqual(data['packet']['coverage'],'task_segments_only')
        with self.assertRaisesRegex(ValueError,'SEGMENTS_PENDING'):
            review.submit(api,self.p,self.receipt(data['packet'],'main'))
        self.t.b['story_units']=[u for u in self.t.b['story_units'] if u['id'] in review.source_ids(self.sh)]
        self.t.store()
        self.assertEqual(review.queue(api,self.p,episode='01')['packet']['coverage'],'task_segments_only')


if __name__=='__main__':
    unittest.main()

