import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import first_draft
import production_contract as pc
import prompt_workflow as workflow
from test_first_draft import inputs


def shot(caption, position='桌边正面', size='中景', **photo):
    fields = dict(relation='cut', body='fixed', optics='none', composition=[caption],
                  camera_pos=position, camera_angle='平视', lens_mm=50)
    fields.update(photo)
    return dict(size=size, photography=fields, environment={'resource_id': 'room'})


class VisibleCut(unittest.TestCase):
    def test_continue_and_transfer_compatibility(self):
        previous = shot('桌边站立两人')
        curr = shot('桌边站立两人', relation='continue')
        curr['remake_binding'] = {'execution_mode':'source_transfer'}
        for project, expected in (({}, []), ({'distinct_shot_contract':'visible-cut/1'}, ['VISIBLE_CUT_CONTINUE'])):
            self.assertEqual(pc.adjacent_camera_errors(previous, curr, project=project), expected)
        self.assertEqual(pc.visible_cut_errors(None, previous), [])

    def test_cosmetic_and_synonymous_changes_do_not_automatically_pass(self):
        a = shot('C12脸部居中')
        b = shot('C12脸部居中', lens_mm=55, body='pan', direction='向右')
        self.assertEqual(pc.visible_cut_errors(a, b), ['VISIBLE_CUT_SAME_VIEW'])
        self.assertEqual(pc.visible_cut_errors(a, shot('C12面部位于中央')), ['VISIBLE_CUT_REVIEW_REQUIRED'])
        b['photography']['composition'] = ['C12面向观众']
        b['environment']['resource_id'] = 'room2'
        self.assertEqual(pc.visible_cut_errors(a, b), ['VISIBLE_CUT_REVIEW_REQUIRED'])

    def test_endpoint_changes_and_reverse_angles(self):
        a = shot('C12头肩占据右侧前景')
        self.assertEqual(pc.visible_cut_errors(a, shot('C19双眼居中', '对面肩后')), [])
        self.assertEqual(pc.visible_cut_errors(a, shot('指节与信封入画', size='特写')), [])
        self.assertEqual(pc.visible_cut_errors(shot('C12走出门框'), shot('C19经过同一门框', size='中近景')),
                         ['VISIBLE_CUT_REVIEW_REQUIRED'])
        self.assertEqual(pc.visible_cut_errors(shot('脸部不入画，桌上只有一张证件'),
                                              shot('一张卡面，空无一人', size='近景')),
                         ['VISIBLE_CUT_REVIEW_REQUIRED'])

    def test_separate_offscreen_face_does_not_hide_a_visible_insert(self):
        face = shot('Image1041抬眼说话的正脸', '柜前正面', size='近景')
        insert = 'Prop3041锁扣和Image1041右手'
        def overhead(caption):
            return shot(caption, '铁盒右上方', size='特写', camera_angle='俯视')
        for caption in (insert, insert + '，人物脸嘴在画外', '人物脸嘴在画外；' + insert):
            with self.subTest(caption=caption):
                self.assertEqual(pc.visible_cut_errors(face, overhead(caption)), [])
                self.assertEqual(pc.visible_cut_errors(overhead(caption), face), [])
        for clauses in ([insert, '人物脸嘴在画外'], ['人物脸嘴在画外', insert]):
            grouped = overhead(insert)
            grouped['photography']['composition'] = clauses
            self.assertEqual(pc.visible_cut_errors(face, grouped), [])
            self.assertEqual(pc.visible_cut_errors(grouped, face), [])
            self.assertEqual(pc.visible_cut_errors(overhead(insert), grouped), ['VISIBLE_CUT_SAME_VIEW'])
        self.assertEqual(pc.visible_cut_errors(face, overhead(insert + ' 人物脸嘴在画外')),
                         ['VISIBLE_CUT_REVIEW_REQUIRED'])
        self.assertEqual(pc.visible_cut_errors(overhead(insert),
                                               shot('正脸入画，右手在画外', '柜前正面', size='近景')), [])
        for ambiguous in ('人物脸嘴在画外', '脸部和锁扣同框，人物脸嘴在画外',
                          '右手不可见，人物脸嘴在画外', '锁扣在画外，人物脸嘴在画外',
                          '右手和锁扣均未入画，人物脸嘴在画外', '锁扣被衣袖挡着，人物脸嘴在画外',
                          '右手停在画框外，人物脸嘴在画外', '右手未出现，人物脸嘴在画外'):
            with self.subTest(ambiguous=ambiguous):
                self.assertEqual(pc.visible_cut_errors(face, overhead(ambiguous)),
                                 ['VISIBLE_CUT_REVIEW_REQUIRED'])
        self.assertEqual(pc.visible_cut_errors(overhead(insert), overhead(insert + '，人物脸嘴在画外')),
                         ['VISIBLE_CUT_SAME_VIEW'])

    def test_normalized_aside_keeps_only_independently_reviewed_framing_notes(self):
        insert = 'Prop3041锁扣和Image1041右手'
        a = shot(insert, '柜前', camera_note='右手停在胸前，抬眼的正脸与柜台后景都清晰可辨。')
        b = shot(insert+'，人物脸嘴在画外', '柜前', size='大特写',
                 camera_note='取锁舌缺口和指腹的接触处，磨痕铺满画面。')
        self.assertEqual(pc.visible_cut_errors(a,b), ['VISIBLE_CUT_REVIEW_REQUIRED'])
        review = dict(pair_sha256=pc.visible_cut_subject(a,b), reviewer='摄影复核员',
                      previous_end='抬眼的正脸', current_open='锁舌缺口和指腹',
                      visible_change='从柜台后景人物切到锁扣的磨痕')
        b['visible_cut_review'] = review
        self.assertEqual(pc.visible_cut_errors(a,b), [])
        same_size = dict(b, size=a['size'])
        same_size['visible_cut_review'] = dict(review,pair_sha256=pc.visible_cut_subject(a,same_size))
        self.assertEqual(pc.visible_cut_errors(a,same_size), ['VISIBLE_CUT_SAME_VIEW'])
        for outside in ('人物脸嘴在画外','55mm','摇镜'):
            self.assertEqual(pc.visible_cut_errors(a, dict(b,visible_cut_review=dict(review,current_open=outside))),
                             ['VISIBLE_CUT_REVIEW_REQUIRED'])
        b['photography']['lens_mm'] = 90
        self.assertEqual(pc.visible_cut_errors(a,b), ['VISIBLE_CUT_REVIEW_REQUIRED'])
        for note in ('人物脸嘴在画外','55mm，光圈8','固定机位，轻推','锁舌缺口和指腹都模糊'):
            b['photography']['camera_note'] = note
            self.assertEqual(pc.visible_cut_errors(a,b), ['VISIBLE_CUT_SAME_VIEW'])
        a['photography']['camera_note'] = '轻推，看清右手和锁扣。'
        b['photography']['camera_note'] = '轻摇，锁扣与右手清晰可辨。'
        b['visible_cut_review'] = dict(review, pair_sha256=pc.visible_cut_subject(a,b),
                                        previous_end='轻推',current_open='轻摇')
        self.assertEqual(pc.visible_cut_errors(a,b), ['VISIBLE_CUT_SAME_VIEW'])

    def test_ids_remain_whole_and_transfer_does_not_use_private_geometry(self):
        a = shot('Image1001头肩在窗前')
        b = shot('Image1008头肩在窗前', position='肩后')
        self.assertIn('image1001', pc.visible_cut_detail(a,b))
        self.assertIn('image1008', pc.visible_cut_detail(a,b))
        for sh in (a,b):
            sh.update(remake_binding={'execution_mode':'source_transfer'},
                      source_fact_id='observer', camera='床边桌侧', framing='纸夹在左前方')
        self.assertEqual(pc.visible_cut_errors(a,b), ['VISIBLE_CUT_SAME_VIEW'])

    def test_only_independent_cross_episode_opening_is_skipped(self):
        project = {'distinct_shot_contract':'visible-cut/1'}
        a = shot('桌边固定三人')
        b = shot('桌边固定三人', relation='opening')
        check = lambda: pc.adjacent_camera_errors(a,b,project=project,previous_episode='01',episode='02')
        self.assertEqual(check(), [])
        b['photography']['relation'] = 'cut'
        self.assertEqual(check(), ['VISIBLE_CUT_SAME_VIEW'])

    def test_movement_ends_on_identical_detail(self):
        a = shot('肩后跟近演员', body='track', camera_note='起幅：人物全身；落幅：桌角的信封')
        b = shot('从桌角摇到窗户', body='pan', camera_note='起幅：桌角的信封；落幅：窗外天空')
        self.assertEqual(pc.visible_cut_errors(a, b), ['VISIBLE_CUT_SAME_VIEW'])
        detail = pc.visible_cut_detail(a,b)
        self.assertIn('前镜落幅「桌角的信封」 → 本镜起幅「桌角的信封」', detail)
        self.assertNotIn('肩后跟近演员', detail)
        b['photography'].pop('camera_note')
        self.assertEqual(pc.visible_cut_errors(a, b), ['VISIBLE_CUT_REVIEW_REQUIRED'])
        self.assertIn('本镜起幅未注明', pc.visible_cut_detail(a,b))
        self.assertIn('前镜落幅未注明', pc.visible_cut_detail(b,a))
        self.assertIn('固定取景', pc.visible_cut_detail(shot('桌边两人'),b))
        b.update(remake_binding={'execution_mode':'source_transfer'},camera='桌侧向内',framing='信封局部')
        detail = pc.visible_cut_detail(a,b)
        self.assertIn('原片取景', detail)
        self.assertNotIn('未注明', detail)

    def test_ambiguous_review_has_to_match_both_current_frames(self):
        left=shot('',composition=['细铜丝','横压底版'])
        right=shot('',composition=['刻刀锋口','正对刃部'])
        right['visible_cut_review']=dict(pair_sha256=pc.visible_cut_subject(left,right),reviewer='画面审阅员',
            previous_end='细铜丝 横压底版',current_open='刻刀锋口 正对刃部',visible_change='从底版切到锋口')
        self.assertEqual(pc.visible_cut_errors(left,right), [])
        a, b = shot('细铜丝横压底版'), shot('刻刀锋口正对刃部')
        review = dict(pair_sha256=pc.visible_cut_subject(a,b), reviewer='画面审阅员',
                      previous_end='细铜丝', current_open='刻刀锋口', visible_change='从横向铜丝切到刻刀刃口')
        b['visible_cut_review'] = review
        self.assertEqual(pc.visible_cut_errors(a,b), [])
        b['photography']['camera_note'] = '焦点落在刃口'
        self.assertEqual(pc.visible_cut_errors(a,b), ['VISIBLE_CUT_REVIEW_REQUIRED'])
        b = copy.deepcopy(a)
        b['visible_cut_review'] = dict(review, pair_sha256=pc.visible_cut_subject(a,b))
        self.assertEqual(pc.visible_cut_errors(a,b), ['VISIBLE_CUT_SAME_VIEW'])

    def test_window_and_compose_gate(self):
        p, resources, batch, names, plan = inputs()
        p['distinct_shot_contract'] = 'visible-cut/1'
        plan['input_sha256'] = first_draft.input_subject(p, resources, batch, names)
        scene = plan['scenes'][0]
        first, second = scene['events']
        a, b = first['shots'][0], second['shots'][0]
        b['photography'] = dict(a['photography'], relation='continue')
        root = Path(p['_path']).parent
        shared = dict(project=p,root=root,resources=resources,batch=batch,previous_graphic_frame=None)
        start = first_draft.prepare_window([a],scene['initial_state'],names,scene,
            event=dict(first,shots=[]),previous_camera=None,**shared)['next']
        with self.assertRaisesRegex(ValueError, 'VISIBLE_CUT_CONTINUE'):
            first_draft.prepare_window([b],start['current'],names,scene,
                event=dict(second,shots=[]),previous_camera=start['previous_camera'],**shared)
        with self.assertRaisesRegex(ValueError, 'VISIBLE_CUT_CONTINUE'):
            first_draft.compose(p, resources, batch, names, plan)

    def test_old_and_new_checker_identity(self):
        self.assertEqual(workflow.project_check_version({}),147)
        self.assertEqual(workflow.project_check_version({'distinct_shot_contract':'visible-cut/1'}),148)
