"""SYNTHETIC fresh no-image project, real init/compose/render/export; no media acceptance."""
import contextlib
import copy
import io
import json
import os
import struct
import tempfile
import zlib
from pathlib import Path
import sys
import unittest
from datetime import datetime, timezone

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parents[1] / 'drama-prompt-generator' if HERE.name == 'e2e' else HERE.parent
ARTIFACTS = Path(os.environ.get('DRAMA_TEST_ARTIFACTS', tempfile.gettempdir())) / 'prompt-e2e'
sys.path.insert(0, str(PACKAGE / 'scripts'))
import prompt_workflow as w
import first_draft as d
import fixed_export as fx
import column_contract as cc
import sound_decisions as sd
from workflow_contract import CURRENT_CONSTRUCTION_CONTRACT, appearance_template, code_template, segment_sound_context


def command(*args):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = w.main(list(map(str, args)))
    return code, json.loads(output.getvalue())


def photo(index, composition):
    return {'body': 'dolly_in' if index % 2 else 'fixed', 'optics': 'none', 'time_mode': 'normal',
            'relation': 'opening' if index == 0 else 'cut',
            'camera_pos': ['柜前左侧', '柜前正面', '铁盒右上方', '门口向柜前'][index],
            'camera_angle': '俯视' if index == 2 else '平视',
            'camera_height_m': [1.2, 1.5, 1.7, 1.45][index],
            'camera_distance_m': [2.8, 1.8, .7, 2.1][index],
            'lens_mm': [35, 70, 85, 50][index], 'aperture': 4, 'dof': '中景深',
            'composition': [composition]}


def voice_video():
    """Current samples use two consecutive emotional lines and default six seconds."""
    variants = []
    for mode in ('dialogue', 'vo'):
        shots = []
        for i in range(2):
            shots.append({'duration': 2, 'size': ['中景', '近景'][i], 'motion': ['fixed', 'dolly_in'][i],
                'angle_key': ['cabinet-front', 'cabinet-left'][i],
                'transition': ['开篇', '切到左侧近景'][i],
                'photography': dict(photo(i, ['人物半身与窗边柜台', '人物左侧脸和肩部'][i]),
                    relation=['opening', 'cut'][i], unit_id='sample_'+mode+str(i),
                    viewpoint_key=['front', 'left'][i], path_id='voice_'+mode+str(i), subject_ids=['leire']),
                'space': 'imageA站在窗边柜台后，身体面向柜台。',
                'picture': ['imageA怒视柜台前同一画外位置，眉间收紧、下颌绷紧，保持原站姿。',
                            'imageA承接怒意，双眉仍紧蹙、肩背绷紧，视线不离同一画外位置，站姿不变。'][i],
                'continuity': {'end_state': 'imageA仍站在柜台后，双手自然垂放。'},
                'sfx': '无', 'speech': [{'line_index': i, 'performance': ['愤怒控诉，重读第一句', '急切追问，重读第二句'][i]}]})
        variants.append({'mode': mode, 'environment': '白天旧钟表铺，侧窗柔光，安静柜台。', 'shots': shots})
    from test_voice_video import current_design
    return current_design({'mode': 'sample_prompt', 'description': '成年女性自然中声区，西语发音清晰，克制略哑。',
        'sample_lines': ['¡Me has traicionado!', '¡Dime por qué!'], 'timing_status': 'estimated_unverified',
        'video': {'visual_description': '成年女性，深蓝衬衣与灰色长裤。', 'variants': variants}})


class NoImageE2ER90(unittest.TestCase):
    def test_real_fresh_project_chain_and_unsigned_delivery(self):
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        root = ARTIFACTS / ('run_' + stamp)
        root.mkdir(parents=True)
        inputs = root / 'downloads'; inputs.mkdir()
        names = {'leire': {'name': 'Leire', 'name_zh': '莱蕾', 'voice': '成年女性自然中声区，克制略哑。'},
                 'mateo': {'name': 'Mateo', 'name_zh': '马特奥', 'voice': '成年男性低中音，平稳短答。',
                          'direct_description': 'imageA 成年男性，棕色工作衬衣，站在柜台右侧。'}}
        source = [{'episode': 1, 'title_es': 'La caja', 'title_zh': '铁盒', 'scenes': [
            {'id': 'shop', 'heading_es': 'INT. RELOJERÍA — DÍA', 'heading_zh': '内景 钟表铺 日', 'beats': [
                {'type': 'action', 'speaker': '', 'es': 'Leire coloca la caja de lata cerrada sobre el mostrador.',
                 'zh': '莱蕾把闭合的铁盒放在柜台上。'},
                {'type': 'dialogue', 'speaker': 'leire', 'es': 'La llave sigue aquí.', 'zh': '钥匙还在这里。'},
                {'type': 'vo', 'speaker': 'leire', 'es': 'La cerradura no estaba rota.', 'zh': '锁并没有损坏。'},
                {'type': 'dialogue', 'speaker': 'mateo', 'es': 'La abrieron desde dentro.', 'zh': '有人从里面打开了它。'}]}]}]
        w.write(inputs/'source.json', source); w.write(inputs/'names.json', names)
        w.write(inputs/'assets.json', {'protocol': 'prompt-assets/1', 'project_id': 'SYNTHETIC-r90-box', 'items': []})
        (inputs/'SYNTHETIC-decision.txt').write_text('SYNTHETIC test fixture only. No human or media approval.\n', encoding='utf-8')
        task = root/'work'/'task'
        from synthetic_intake import make as synthetic_intake
        intake = synthetic_intake(inputs/'source.json', 'SYNTHETIC-r90-box', 'es')
        code, result = command('init', '--speech-output', 'generated/1', '--out', task, '--project-id', 'SYNTHETIC-r90-box',
            '--script', inputs/'source.json', '--names', inputs/'names.json', '--assets', inputs/'assets.json',
            '--decision', inputs/'SYNTHETIC-decision.txt', '--production-language', 'es', '--workflow-intake', intake, '--visual-code-scheme', 'legacy/1')
        self.assertEqual(code, 0, result)
        pp, p, rp, r, bp, b = w.read_task(task/'project.json')
        # Preserve this historical adopted four-shot source and its sound windows.
        p['config'].pop('timing_profile', None)
        p['config'].pop('visual_rhythm_profile', None)
        p['config'].update(shot_min=1.2, shot_max=3)
        self.assertEqual(r['items'], [])
        self.assertEqual(p['config']['presentation_version'], 3)
        self.assertEqual(p['config']['shot_design_contract'], 'ten-column/1')
        p['adoption'] = {'version': 'SYNTHETIC-v1', 'basis': 'SYNTHETIC source for program contract only'}
        p['config'].update(language='Español internacional', setting='旧钟表铺，白天',
            segment_max=5,
            target_readers=['spain', 'latin-america'], timing_override={'scope':'SYNTHETIC short fixture only',
                'reason':'SYNTHETIC five-second cap exercises two generation segments without adding shots',
                'source':w.ref(inputs/'SYNTHETIC-decision.txt',task)})
        p['config']['camera_policy'].update(status='reviewed', max_seconds=3, reviewer='SYNTHETIC fixture',
            reason='SYNTHETIC ordinary true cuts capped at three seconds', source=w.ref(inputs/'SYNTHETIC-decision.txt', task))
        r['pending_images'] = [dict(id=rid, code=code, kind=kind, entity_id=entity, name=label,
            state_id='source', version='SYNTHETIC-v1', selection='pending', file=None, usage=[])
            for rid, code, kind, entity, label in [
                ('leire-image', 'Image1041', 'character', 'leire', '莱蕾'),
                ('shop-image', 'Scene2041', 'scene', 'shop', '钟表铺'),
                ('box-image', 'Prop3041', 'prop', 'box', '闭合铁盒')]]
        for route in r['voice_routes']:
            if route['entity_id'] == 'leire':
                design=voice_video()
                route.update(code='Audio1041', resource_id=None, state='pending', design=design,
                             description=design['description'])
            else:
                route.update(code=None, resource_id=None, state='described',
                    design={'mode': 'description_only', 'description': route['description']})
        b['coarse_segments'] = [{'id': 'EP01_A', 'episode': '01', 'people': ['leire']},
                                {'id': 'EP01_B', 'episode': '01', 'people': ['leire', 'mateo']}]
        b['appearances'] = appearance_template(p, b)
        b['appearances'].update(status='reviewed', coverage='full_adopted_script', reviewer='SYNTHETIC fixture',
            basis='SYNTHETIC entire four-unit source inventory; no human content acceptance')
        for row in b['appearances']['entities']: row['basis'] = 'SYNTHETIC explicit source and planned segments'
        r['code_design'] = code_template(p, r, task)
        r['code_design'].update(status='reviewed', reviewer='SYNTHETIC fixture',
            basis='SYNTHETIC pending identity/code mapping only; no files exist')
        w.save_task(pp, p, rp, r, bp, b)
        pp, p, rp, r, bp, b = w.read_task(pp)
        units = b['story_units']; routes = {v['entity_id']: v['id'] for v in r['voice_routes']}
        descriptions = ['Image1041把闭合的Prop3041放在柜台上，松开双手。',
                        'Image1041保持手离开铁盒，抬眼向右侧说话。',
                        'Prop3041闭合锁扣在窗光下保持完整，Image1041的手在盒旁停住。',
                        'imageA站在柜台右侧，面对Image1041说出判断。']
        purposes = ['建立铁盒落台后的稳定状态', '明确钥匙仍在的现有判断', '看清未损坏的锁扣证据', '让配角给出与证据对应的推断']
        transitions = ['开篇：Image1041双手托住闭合的Prop3041，面对柜台。',
            '承接Prop3041已落台且双手松开的终态，切到Image1041抬眼向柜台右侧说话。',
            'Image1041关于钥匙的现场短答结束，切看同一Prop3041完整锁扣；本人旁白另起一句。',
            '承接Prop3041锁扣完整的证据，切到柜台右侧imageA面向Image1041说出判断。']
        shots=[]
        for i, unit in enumerate(units):
            visible = ['leire', 'mateo'] if i == 3 else ['leire']
            sh = {'duration': 2.4, 'purpose': purposes[i], 'picture': descriptions[i],
                'transition': transitions[i],
                'sfx': '铁盒触木柜台一次轻响' if i == 0 else '无',
                'size': ['中景', '近景', '特写', '中景'][i], 'visible_ids': visible,
                'visibility': {'partial_ids': ['leire'] if i == 2 else [], 'offscreen_ids': [],
                               'mouth_visible_ids': ['leire', 'mateo'] if i == 3 else ['leire'] if i < 2 else []},
                'resource_ids': ['leire-image', 'box-image'],
                'photography': photo(i, ['Image1041双手与Prop3041完整同框', 'Image1041头肩与柜台上铁盒',
                    'Prop3041锁扣和Image1041右手，人物脸嘴在画外', 'imageA正面与Image1041侧面同框'][i]),
                'changes': {}, 'action_phases': [], 'action_seconds': 1.8, 'speech': []}
            if i == 0:
                sh['photography'].update(body='tilt', direction='由上向下', camera_note='起幅：Image1041双手托住Prop3041；落幅：柜台上Prop3041锁扣和Image1041松开的手指。')
            elif i == 1:
                sh['photography']['camera_note'] = '起幅：Image1041头肩与柜台上的铁盒同框；落幅：Image1041抬眼说话的正脸。'
            elif i == 2:
                sh['photography'].update(body='truck', direction='由右至左', camera_note='起幅：Prop3041锁扣右端和Image1041右手；落幅：窗光下Prop3041完整锁扣居中。')
            elif i == 3:
                sh['photography']['camera_note'] = '起幅：柜台右侧imageA正脸与Image1041侧脸同框；落幅：推近imageA说话的正脸，Image1041侧脸留在画缘。'
            if i == 0:
                sh['action_ids']=[unit['id']]
                sh['changes']={'leire': {'hands': 'Image1041双手已经松开，停在柜台边。',
                    'space': 'Image1041站在柜台左侧，Prop3041已平放在柜台中央。'}}
                sh['action_phases']=[{'id': 'set-box', 'phase': 'completed'}]
            else:
                sh['speech']=[{'unit_id': unit['id'], 'start': 0, 'end': len(unit['text']),
                    'window_start': .1, 'window_end': 2.2, 'voice_id': routes[unit['speaker']],
                    'performance': '低声清晰，短句完整说完'}]
            cut = {'kind': 'opening', 'instruction': transitions[i]} if i == 0 else {
                'kind': ['action_match', 'gaze_match', 'l_cut'][i-1],
                'instruction': transitions[i],
                'exit': ['铁盒落台，双手松开', '说完短句后望向铁盒', '滴答声中窗光照亮锁扣'][i-1],
                'entry': ['双手离盒后抬起眼睛', '锁扣在铁盒中央入画', '钟表滴答接到柜台右侧人物开口'][i-1],
                'basis': [['action'], ['gaze'], ['sound']][i-1]}
            sh['shot_design'] = {
                'composition': ['centered', 'lead_room', 'centered', 'rule_of_thirds'][i],
                'view': {'kind': 'third_person'}, 'angle': 'high_angle' if i == 2 else 'eye_level',
                'framing': sh['photography']['composition'][0],
                'focus': ['双手与铁盒边角清晰', '抬眼人物的面部清晰', '铁盒锁扣边缘清晰', '说话人物的眼睛清晰'][i],
                'transition': cut, 'vocal': [],
                'effects': [{'slot':'scene', 'sound':sh['sfx'], 'when':'铁盒底部落在柜台的瞬间'}] if i == 0 else []}
            shots.append(sh)
        plan={'project_id':p['project_id'], 'construction_contract':CURRENT_CONSTRUCTION_CONTRACT,
            'input_sha256':d.input_subject(p,r,b,names,construction_contract=CURRENT_CONSTRUCTION_CONTRACT),
            'continuations': {'EP01_A': {'use':False,'reason':'首段从铁盒尚在双手中的起态开始。'},
                'EP01_B':{'use':False,'reason':'第二段以锁扣特写真实切入，保持铁盒已平放且双手已松开的终态。'}},
            'scenes':[{'id':'shop-scene','episode':'01','source_ids':[u['id'] for u in units],
                'basis':'SYNTHETIC four source beats occur at the same shop counter.',
                'environment':{'kind':'scene','resource_id':'shop-image','basis':'源场钟表铺柜台'},
                'description':'白天旧钟表铺，左侧窗光照亮木柜台与后方钟表墙。',
                'soundscape':'室内轻微钟表滴答持续，现场对白清晰，旁白另属本人叙述声。',
                'initial_state': {'leire':{'space':'Image1041站在柜台左侧，身体面对柜台。',
                    'hands':'Image1041双手托住闭合铁盒，尚未落在柜台。'},
                    'mateo':{'space':'imageA站在柜台右侧，面对柜台左侧。'}},
                'events':[{'unit_ids':[u['id']],'shots':[sh]} for u,sh in zip(units,shots)]}]}
        w.write(root/'work'/'plan.json',plan)
        before={q:w.digest(q) for q in [pp,rp,bp,inputs/'source.json',inputs/'names.json',inputs/'assets.json']}
        code, context=command('compose-context','--project',pp)
        self.assertEqual(code,0,context)
        self.assertTrue(all(row['file'] is None for row in context['resources']))
        code, packing=command('compose-context','--project',pp,'--plan',root/'work'/'plan.json')
        self.assertEqual(code,0,packing)
        w.write(root/'work'/'packing-preview.json',packing)
        plan['packing_sha256']=packing['packing_sha256']
        w.write(root/'work'/'plan.json',plan)
        code, receipt=command('compose','--project',pp,'--plan',root/'work'/'plan.json',
                              '--out',root/'work'/'candidate.json')
        w.write(root/'work'/'compose-receipt.json',receipt)
        self.assertEqual(code,0,receipt)
        self.assertFalse(receipt['quality_verified_by_tool']); self.assertFalse(receipt['media_verified'])
        self.assertEqual(before,{q:w.digest(q) for q in before})
        candidate=w.load(root/'work'/'candidate.json')
        self.assertEqual(len(candidate['segments']),2)
        all_shots=[sh for seg in candidate['segments'] for sh in seg['shots']]
        self.assertEqual(len(all_shots),4)
        sample=r['voice_routes'][0]['design']
        self.assertEqual((sample['target_seconds'], sample['sample_lines']),
                         (6, ['¡Me has traicionado!', '¡Dime por qué!']))
        self.assertEqual((r['voice_routes'][0]['entity_id'], r['voice_routes'][0]['code']), ('leire', 'Audio1041'))
        self.assertEqual(p['production_language'], 'es')
        self.assertEqual({variant['mode'] for variant in sample['video']['variants']},{'dialogue','vo'})
        for variant in sample['video']['variants']:
            self.assertIn(variant['mode'], r['voice_routes'][0]['modes'])
            self.assertEqual(sum(sh['duration'] for sh in variant['shots']),6)
            self.assertEqual([sh['photography']['relation'] for sh in variant['shots']],['opening','cut'])
            self.assertEqual([sh['speech'][0]['line_index'] for sh in variant['shots']], [0, 1])
            self.assertEqual([sh['speech'][0]['performance'] for sh in variant['shots']],
                             ['愤怒控诉，重读第一句', '急切追问，重读第二句'])
            self.assertTrue(all(sh['photography']['subject_ids'] == ['leire'] for sh in variant['shots']))
        for index, mode in enumerate(('dialogue', 'vo')):
            text = w.voice_prompt(r['voice_routes'][0], p, r, names, variant=index)
            self.assertIn('发声语言：Español internacional', text)
            self.assertIn('Leire voiceA', text)
            self.assertIn('全片仅此人出镜与发声', text)
            self.assertIn('两句清晰紧接', text)
            self.assertIn('眉间收紧、下颌绷紧', text)
            self.assertIn('双眉仍紧蹙、肩背绷紧', text)
            for line in sample['sample_lines']:
                self.assertEqual(text.count('“' + line + '”'), 1)
            sound_lines = [line for line in text.splitlines() if line.startswith('旁白：' if mode == 'vo' else '对白：')]
            self.assertEqual(len(sound_lines), 2)
            if mode == 'vo':
                self.assertTrue(all(line.startswith('旁白：（VO 画外旁白；画内人物与动物不说台词、不按本镜旁白或内心声对口型）voiceA（') for line in sound_lines))
                self.assertTrue(all('voiceA（VO；' not in line for line in sound_lines))
            else:
                self.assertTrue(all('Leire voiceA（现场对白；' in line for line in sound_lines))
            self.assertTrue(all(word in line for word, line in zip(('愤怒控诉', '急切追问'), sound_lines)))
        self.assertEqual(r['voice_routes'][1]['design']['mode'],'description_only')
        self.assertNotIn('video',r['voice_routes'][1]['design'])
        self.assertIn('已平放',candidate['segments'][1]['shots'][0]['state_facts']['start']['leire']['space'])
        for seg in candidate['segments']:
            self.assertIs(type(seg['continuation']['use']),bool); self.assertTrue(seg['continuation']['reason'])
            for sh in seg['shots']:
                self.assertLessEqual(sh['duration'],3)
                self.assertLessEqual(len({units[[u['id'] for u in units].index(sp['unit_id'])]['type'] for sp in sh['speech']}),1)
        # Explicitly accept only the authored synthetic candidate as the new test container.
        candidate['appearances']=appearance_template(p,candidate)
        candidate['appearances'].update(status='reviewed',coverage='full_adopted_script',reviewer='SYNTHETIC fixture',
            basis='SYNTHETIC current complete four-beat source and actual two-segment inventory')
        for row in candidate['appearances']['entities']: row['basis']='SYNTHETIC current shot/speech inventory'
        facts=[]
        for seg in candidate['segments']:
            for i,sh in enumerate(seg['shots']):
                target=w.shot_key(seg,i); sh['source_fact_id']='SYNTHETIC:'+target
                facts.append({'id':sh['source_fact_id'],'target':target,'status':'reviewed','reviewer':'SYNTHETIC fixture',
                    'basis':'SYNTHETIC authored design facts only; no viewed media or human approval',
                    'basis_type':'adopted_design','evidence':w.ref(inputs/'SYNTHETIC-decision.txt',task/'work'),
                    'visible_ids':sh['visible_ids'],'people':sh['state_facts'].get('people',{}),
                    'start':sh['state_facts']['start'],'end':sh['state_facts']['end']})
                sh['photography']['design_review']={'status':'reviewed','reviewer':'SYNTHETIC fixture',
                    'reason':'SYNTHETIC program record shape only; not real composition acceptance',
                    'subject_sha256':cc.design_subject(sh,cc._items(r),sound_context=segment_sound_context(p,candidate,seg))}
        w.write(task/'work'/'SYNTHETIC-source-facts.json',{'protocol':'prompt-source-facts/1',
            'project_id':p['project_id'],'test_fixture':True,'items':facts})
        p['sources']['observations']=w.ref(task/'work'/'SYNTHETIC-source-facts.json',task)
        previous=candidate['segments'][0]['shots'][-1]; second=candidate['segments'][1]
        first,following=second['shots']
        second['continuation']['handoff']={'status':'reviewed','reviewer':'SYNTHETIC fixture',
            'reason':'SYNTHETIC compare box placement and released hands across the actual segment boundary',
            'state_keys':sorted(previous['state_facts']['end']),
            'subject_sha256':w.triad_subject(previous,first,following,p['sources']['observations']),
            'evidence':w.ref(inputs/'SYNTHETIC-decision.txt',task)}
        w.save_task(pp,p,rp,r,bp,candidate)
        for route,relative in w.ROUTES.items():
            excerpt=next(line for line in (w.PACKAGE/relative).read_text(encoding='utf-8-sig').splitlines() if len(line)>=10)
            w.register_read(pp,route,excerpt,'SYNTHETIC fixture actual route receipt; no human comprehension claim')
        pp,p,rp,r,bp,candidate=w.read_task(pp)
        p['_path']=str(pp)
        rendered={seg['id']:w.render_segment(p,r,candidate,seg) for seg in candidate['segments']}
        self.assertTrue(all('待补' not in text and '缺图' not in text for text in rendered.values()))
        compiled=w.compile_export(pp)
        self.assertEqual(list(compiled),['00_提示词.html'])
        self.assertEqual(compiled,w.compile_export(pp))
        # The fresh default contract first blocks without its independent sound ledger.
        unbound=w.check(pp,'draft')
        self.assertEqual(unbound['readiness']['sound_decisions']['program'],'fail',unbound)
        self.assertTrue(any(e['code'].startswith('SOUND_') for e in unbound['errors']),unbound)
        def bind_synthetic_sound(label):
            data=sd.template(w,pp); data.update(status='pass',pending=[])
            data['author']['reviewer']='SYNTHETIC sound fixture author'
            for row in data['author']['coverage']:
                row.update(decision='add',reason='SYNTHETIC: the box landing motivates one brief contact sound; clock ambience and dialogue remain as authored.')
            ctx=sd.context(w,pp); target=ctx['targets'][0]
            data['author']['nodes']=[{'id':'SYNTHETIC-box-contact','source_unit_ids':target['action_ids'],
                'kind':'box-contact','purpose_tags':['physical-contact'],'decision':'add',
                'reason':'SYNTHETIC: the source places the closed box on the wooden counter.',
                'placements':[{'target':target['target'],'field':'sfx','expected_text':'铁盒触木柜台一次轻响'}]}]
            data['decision_sha256']=sd.decision_subject(data)
            review=data['review']; review.update(status='pass',reviewer='SYNTHETIC sound fixture reviewer',
                source_sha256=data['source_sha256'],decision_sha256=data['decision_sha256'],
                observation='SYNTHETIC program fixture compared the four source units and recorded sound choices; no human review or listening.')
            for key in ('author_initial','source_initial','discussion'):
                evidence=root/'work'/('SYNTHETIC-sound-'+label+'-'+key+'.txt')
                evidence.write_text('SYNTHETIC program fixture only; no real model, human, or media approval.\n',encoding='utf-8')
                review[key]=w.ref(evidence,task)
            for group,rows in sd.subjects(w,pp,data).items():
                review[group]=[dict(row,status='pass',observation='SYNTHETIC source and corresponding sound decision checked for program testing.') for row in rows]
            ledger=w.continuity_template(pp); ledger.update(status='pending',reviewer='SYNTHETIC pending root fixture')
            ledger['quality']['sound_decisions']=data
            path=root/'work'/('SYNTHETIC-sound-ledger-'+label+'.json'); w.write(path,ledger)
            bind_code,bind_receipt=command('review-bind','--project',pp,'--review',path,'--yes')
            self.assertEqual(bind_code,0,bind_receipt); self.assertTrue(bind_receipt['written'],bind_receipt)
            checked=w.check(pp,'draft')
            self.assertEqual(checked['readiness']['sound_decisions']['program'],'pass',checked)
            self.assertEqual(checked['readiness']['sound_decisions']['media'],'not_verified')
        bind_synthetic_sound('no-images')
        draft=w.check(pp,'draft'); w.write(root/'work'/'draft-check.json',draft)
        self.assertEqual(draft['errors'],[],draft)
        out=root/'outputs'
        build=w.build(pp,out); w.write(root/'work'/'build-receipt.json',build)
        self.assertEqual(build['status'],'DRAFT_EXPORT_WRITTEN',build)
        verified=w.verify_export(pp,out); w.write(root/'work'/'verify-export.json',verified)
        self.assertEqual(verified['errors'],[],verified)
        repeat=root/'repeat-export'
        repeated=w.build(pp,repeat); w.write(root/'work'/'repeat-build-receipt.json',repeated)
        self.assertEqual(repeated['status'],'DRAFT_EXPORT_WRITTEN',repeated)
        self.assertEqual(w.verify_export(pp,repeat)['errors'],[])
        self.assertEqual({q.relative_to(out).as_posix():q.read_bytes() for q in out.rglob('*') if q.is_file()},
                         {q.relative_to(repeat).as_posix():q.read_bytes() for q in repeat.rglob('*') if q.is_file()})
        self.assertEqual(fx.verify_content(w,pp,out),[])
        body=(out/'00_提示词.html').read_text(encoding='utf-8')
        self.assertNotIn('<img',body); self.assertNotIn('<audio',body); self.assertNotIn('<video',body)
        self.assertGreater(body.rfind('id="missing-images"'),body.rfind('</article>'))
        for seg in candidate['segments']:
            self.assertEqual(fx.baseline_text(out,seg['id']),rendered[seg['id']])
        self.assertIn('Image1041',body); self.assertIn('Scene2041',body); self.assertIn('Prop3041',body)
        self.assertIn('Audio1041 = Leire', body)
        self.assertIn('无文件',body)
        parser=fx._HTML(); parser.feed(body)
        for copy_id in parser.copy_ids:
            self.assertTrue(copy_id in parser.pre,copy_id)
            self.assertNotIn('待补',parser.pre[copy_id]); self.assertNotIn('缺图',parser.pre[copy_id])
        self.assertTrue(all(item['file'] is None for item in r['pending_images']))
        self.assertEqual(r['items'],[])
        self.assertFalse(any(q.suffix.lower() in {'.png','.jpg','.jpeg','.webp','.mp3','.wav','.mp4'} for q in root.rglob('*')))
        generation=w.check(pp,'pre_generate'); w.write(root/'work'/'pre-generate-check.json',generation)
        self.assertTrue(generation['errors'],'No images/audio must remain unready for actual generation')
        # Actual final release path must refuse the unsigned/unreviewed synthetic project.
        delivery=w.check(pp,'delivery'); w.write(root/'work'/'delivery-check.json',delivery)
        self.assertTrue(delivery['errors'])
        record=w.record_delivery(pp,root/'work'/'delivery-state.json',out)
        w.write(root/'work'/'delivery-attempt.json',record)
        self.assertNotEqual(record.get('status'),'TEXT_DELIVERY_RECORDED_NOT_MEDIA')
        self.assertFalse((root/'work'/'delivery-state.json').exists())
        # Calibration pixels test file/code plumbing only, never character/scene suitability.
        def chunk(kind,data):
            return struct.pack('!I',len(data))+kind+data+struct.pack('!I',zlib.crc32(kind+data)&0xffffffff)
        reconnected=[]
        for index,item in enumerate(copy.deepcopy(r['pending_images'])):
            png=(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',16,9,8,2,0,0,0))+
                 chunk(b'IDAT',zlib.compress(b''.join(b'\0'+bytes((40+index*50,80,120))*16 for _ in range(9))))+chunk(b'IEND',b''))
            file=inputs/('SYNTHETIC '+item['id']+' & %.png'); file.write_bytes(png)
            code,receipt=command('asset-add','--project',pp,'--kind',item['kind'],
                '--entity-id',item['entity_id'],'--state-id',item['state_id'],
                '--name','SYNTHETIC incoming filename label','--file',file,'--version','SYNTHETIC-file-v1','--yes')
            self.assertEqual(code,0,receipt)
            self.assertEqual((receipt['resource_id'],receipt['code']),(item['id'],item['code']))
            reconnected.append(receipt)
        stale_sound=w.check(pp,'draft')
        self.assertEqual(stale_sound['readiness']['sound_decisions']['program'],'fail',stale_sound)
        self.assertTrue(any(e['code'] in ('SOUND_CONTEXT_STALE','SOUND_LEDGER_INVALID','SOUND_CONTEXT_INVALID') for e in stale_sound['errors']),stale_sound)
        pp,p,rp,r,bp,candidate=w.read_task(pp); p['_path']=str(pp)
        self.assertEqual(r['pending_images'],[])
        self.assertEqual(r['code_design']['status'],'pending','File arrival must require renewed mapping review')
        for item in r['items']:
            self.assertEqual(item['selection'],'candidate'); self.assertEqual(item['reviews'],{})
        self.assertEqual(rendered,{seg['id']:w.render_segment(p,r,candidate,seg) for seg in candidate['segments']})
        # Renew only explicit SYNTHETIC mapping/column records so the actual draft build can run.
        r['code_design']=code_template(p,r,task)
        r['code_design'].update(status='reviewed',reviewer='SYNTHETIC fixture',
            basis='SYNTHETIC calibration file mapping only; no actual character/scene/image acceptance')
        for seg in candidate['segments']:
            for sh in seg['shots']:
                sh['photography']['design_review']['subject_sha256']=cc.design_subject(sh,cc._items(r),
                    sound_context=segment_sound_context(p,candidate,seg))
        second=candidate['segments'][1]
        second['continuation']['handoff']['subject_sha256']=w.triad_subject(candidate['segments'][0]['shots'][-1],
            second['shots'][0],second['shots'][1],p['sources']['observations'])
        w.save_task(pp,p,rp,r,bp,candidate)
        bind_synthetic_sound('reconnected')
        recovered=root/'reconnected-export'
        reconnect_build=w.build(pp,recovered); w.write(root/'work'/'reconnected-build.json',reconnect_build)
        self.assertEqual(reconnect_build['status'],'DRAFT_EXPORT_WRITTEN',reconnect_build)
        self.assertEqual(w.verify_export(pp,recovered)['errors'],[])
        recovered_body=(recovered/'00_提示词.html').read_text(encoding='utf-8')
        from urllib.parse import quote
        for item in r['items']:
            expected=item['proposed_filename']
            self.assertNotEqual(expected, item['code']+'_'+Path(item['file']['path']).name)
            self.assertIn(quote(expected,safe='/'),recovered_body)
            self.assertTrue(any(q.name==expected for q in recovered.rglob('*.png')))
        for seg in candidate['segments']:
            self.assertEqual(fx.baseline_text(recovered,seg['id']),rendered[seg['id']])
        self.assertTrue(w.check(pp,'delivery')['errors'])
        w.write(root/'work'/'reconnect-receipts.json',reconnected)
        summary={'scope':'SYNTHETIC program contracts only; no real media/listening/human acceptance',
            'input_images':0,'main_shots':4,'voice_shots':4,'total_new_shots':8,'segments':2,
            'single_html':str(out/'00_提示词.html'),'compose':w.load(root/'work'/'compose-receipt.json'),'fixed_content_errors':[],
            'draft_errors':[], 'actual_build':build['status'], 'actual_verify_errors':[],
            'repeat_export_byte_identical':True,'html_sha256':w.digest(out/'00_提示词.html'),
            'reconnected_synthetic_files':3,'reconnect_retained_codes':True,
            'reconnect_prompt_bytes_unchanged':True,'reconnect_actual_build':reconnect_build['status'],
            'reconnected_html':str(recovered/'00_提示词.html'),
            'unsigned_delivery_blocked':True,'delivery_error_codes':sorted({e['code'] for e in delivery['errors']}),
            'actual_generation_blocked':True,'pre_generate_error_codes':sorted({e['code'] for e in generation['errors']})}
        w.write(root/'result.json',summary)
        print('SYNTHETIC E2E artifacts: '+str(root))


if __name__=='__main__': unittest.main(verbosity=2)

