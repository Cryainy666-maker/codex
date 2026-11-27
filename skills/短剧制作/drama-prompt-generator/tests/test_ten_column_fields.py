"""Current author slots, tangible upper/lower layout, and lane-specific sounds."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import shot_design as sd
import visual_rhythm as rhythm


class ShotFieldsTests(unittest.TestCase):
    def setUp(self):
        self.shot = {
            "size": "中近景",
            "motion": "roll",
            "photography": {
                "relation": "opening", "body": "roll", "optics": "none",
                "direction": "顺时针", "time_mode": "normal", "camera_pos": "柜台外",
                "camera_angle": "向上25度仰拍", "camera_height_m": 1.2,
                "camera_distance_m": 1.8, "lens_mm": 50, "aperture": 4,
                "dof": "浅景深", "composition": ["主体在左三分交点"],
            },
            "shot_design": {
                "composition": "rule_of_thirds", "angle": "low_angle",
                "view": {"kind": "over_shoulder", "anchor": "Ana", "target": "Jules", "foreground": "Ana肩部"},
                "framing": "肩后可见Jules上半身", "focus": "Jules眼睛清晰",
                "dutch": False, "time_term": "bullet_time", "time_detail": "动作瞬间拉长半拍",
                "vocal": [], "effects": [],
            },
        }

    def codes(self, shot=None, **context):
        return {code for code, _ in sd.errors(shot or self.shot, **context)}

    def test_literal_terms_and_actual_angle(self):
        self.assertFalse(self.codes())
        lens = sd.lens_text(self.shot)
        self.assertTrue(lens.startswith("中近景｜三分构图"))
        for term in ("过肩视角", "向上25度仰拍"):
            self.assertIn(term, lens)
        for term in ("子弹时间", "滚转"):
            self.assertIn(term, sd.motion_text(self.shot))
        self.shot["shot_design"]["dutch"] = True
        self.assertIn("SHOT_DUTCH_ROLL_CONFLICT", self.codes())
        self.shot["motion"] = self.shot["photography"]["body"] = "fixed"
        self.assertIn("荷兰角", sd.lens_text(self.shot))
        self.assertFalse(self.codes())
        self.shot["shot_design"]["angle"] = "eye_level"
        self.assertIn("SHOT_CAMERA_ANGLE_MISMATCH", self.codes())

    def test_view_uses_actual_foreground_and_pov_eye_height(self):
        view = self.shot["shot_design"]["view"]
        view["kind"] = "over_hip"
        self.assertIn("SHOT_VIEW_FOREGROUND_REQUIRED", self.codes())
        view["foreground"] = "Ana胯侧在画面左下"
        self.assertFalse(self.codes())
        self.assertIn("过胯视角", sd.lens_text(self.shot))
        view.update(kind="over_waist", foreground="Ana腰侧")
        self.assertFalse(self.codes())
        self.assertIn("过腰视角", sd.lens_text(self.shot))
        view.update(kind="pov", eye_height_m=1.55)
        view.pop("foreground")
        self.assertIn("SHOT_POV_EYE_HEIGHT_MISMATCH", self.codes())
        view["eye_height_m"] = self.shot["photography"]["camera_height_m"]
        self.assertFalse(self.codes())
        self.assertIn("主观视角", sd.lens_text(self.shot))

    def test_quote_can_only_stay_in_its_spoken_column(self):
        design = self.shot["shot_design"]
        design["vocal"] = [{"source": "Ana", "source_id": "u1", "sound": "惊喊“不要过来”",
                            "when": "后退时", "phase": "point"}]
        known = {"u1": {"type": "dialogue", "text": "不要过来，我害怕你！"}}
        self.assertIn("SHOT_VOCAL_SPOKEN_WORDS_IN_NONSPEECH", self.codes(known_units=known))
        design["vocal"][0]["sound"] = "吸气声"
        self.assertFalse(self.codes(known_units=known))
        design["effects"] = [{"slot": "scene", "sound": "吸气声", "when": "后退时"}]
        self.assertIn("SHOT_VOCAL_DUPLICATED_IN_SFX", self.codes(known_units=known))

    def test_three_sound_slots_and_vocal_concurrent_with_vo(self):
        design = self.shot["shot_design"]
        design["vocal"] = [{"source": "观众群", "source_id": "act1", "sound": "欢呼声", "when": "门开时",
                             "phase": "start", "event": "cheer"}]
        design["effects"] = [
            {"slot": "scene", "sound": "铰链轻响", "when": "开门后"},
            {"slot": "cut", "kind": "cut", "sound": "擦过声", "when": "切入时"},
            {"slot": "accent", "kind": "drum", "sound": "低而短的一拍", "when": "门开稳时"},
        ]
        self.shot["speech"] = [{"unit_id": "vo1", "start": 0, "end": 9, "performance": "惊讶，尾词下落"}]
        self.assertFalse(self.codes(known_units={"act1": {"type": "action"}, "vo1": {"type": "vo", "text": "Vi llegar."}}))
        self.assertIn("观众群：", sd.vocal_text(self.shot))
        self.assertNotIn("欢呼声", sd.sfx_text(self.shot))
        self.assertIn("场内音效：", sd.sfx_text(self.shot))
        self.assertIn("切镜音效：", sd.sfx_text(self.shot))
        self.assertIn("剧情强调：门开稳时，鼓点", sd.sfx_text(self.shot))
        nxt = copy.deepcopy(self.shot)
        self.assertEqual(sd.sound_sequence_errors([self.shot, nxt]), [(2, "SHOT_SOUND_EVENT_RESTARTED", "cheer")])

    def test_transition_type_requires_appropriate_basis(self):
        self.shot["photography"]["relation"] = "cut"
        edit = {"kind": "action_match", "basis": ["gaze"], "instruction": "跟柜面边缘切近并接手中杯子。",
                "exit": "Ana指尖刚触杯把", "entry": "杯把被她捏牢"}
        self.shot["shot_design"]["transition"] = edit
        self.assertIn("SHOT_TRANSITION_KIND_BASIS_MISMATCH", self.codes())
        edit["basis"] = ["action"]
        self.assertFalse(self.codes())
        self.assertEqual(rhythm._transition_basis(edit), ["action"])
        self.assertIn("动作匹配，", sd.transition_text(self.shot))

    def test_performance_accent_is_on_the_current_slice(self):
        speaker = {"unit_id": "v1", "start": 0, "end": 10, "performance": "克制，重读“puerta”"}
        self.shot["speech"] = [speaker]
        context = {"v1": {"type": "vo", "text": "Vi llegar. Cerré la puerta."}}
        self.assertTrue({"SHOT_PERFORMANCE_VAGUE_EMOTION", "SHOT_PERFORMANCE_ACCENT_OUTSIDE_SLICE"}
                        .issubset(self.codes(known_units=context)))
        speaker["performance"] = "慌张，重读“llegar”"
        self.assertFalse(self.codes(known_units=context))

    def test_local_stress_is_bound_to_source_words_and_offsets(self):
        wrong='SHOT_PERFORMANCE_ACCENT_OUTSIDE_SLICE'
        review='SPEECH_SLICE_DIRECTION_REVIEW'
        cases=[
          ('tomará las riendas del grupo y ya','tomará las riendas del','在 riendas 和 grupo 上着力',wrong),
          ('Pues intenta cruzar la puerta de los Valdés','Pues intenta cruzar la','intenta 轻重分明，Valdés 咬清楚',wrong),
          ('¿Ahora me vas a dar lecciones?','¿Ahora me vas','开头稍扬，lecciones 收下去',wrong),
          ('Te aconsejo que no vuelvas a tocarme.','Te aconsejo que no','开口平直，tocar 不含糊',review),
          ('Te aconsejo que no vuelvas a tocarme.','vuelvas a tocarme.','收稳，重读 tocarme',None),
          ('puerta de los Valdés sin que','Valdés sin que','Valdés 咬清楚',None),
          ("I don’t mean that.","don’t","重读“don't”",None),
          ('Wait here. Hello, Mom.','Wait here.','重读“Hello, Mom”',wrong),
          ('Señora Valdés espera.','Valdés','咬清 VALDÉS',None),
          ('Go again tomorrow.','again','重读“Go”',wrong),
          ('Aquí ya hay alguien.','ya hay','重读 alguien',wrong),
          ('Dijo gracias.','gra','重读 gracias',review),
          ('dar lecciones.','dar','重读 lección',review),
          ('sale del grupo.','sale del','全句演法：声音平稳，重读“grupo”；本镜只续气',None),
          ('sale del grupo.','sale del','下一镜重读 grupo，本镜续气',None),
          ('sale del grupo.','sale del','不需要重读“grupo”，提到“重读 grupo”只是举例',None),
          ('sale del grupo.','sale del','不要把重音放在 grupo，本镜保持气息',None),
          ('sale del grupo.','sale del','不必把重音给 grupo',None),
          ('sale del grupo.','sale del','不要在本镜重读 grupo',None),
          ('sale del grupo.','sale del','别在 del 和 grupo 上着力',None),
          ('sale del grupo.','sale del','本镜 grupo 要重读',wrong),
          ('sale del grupo.','sale del','本镜把 grupo 读重',wrong),
          ('sale del grupo.','sale del','上一镜做铺垫但本镜要重读 grupo',wrong),
          ('sale del grupo.','grupo','上一镜做铺垫但本镜要重读 grupo',None),
          ('sale del grupo.','sale del','Viviana 用美式英语的示例说明 IPA，VO 保持原声',None),
          ('sale del grupo.','sale del','Viviana 咬清楚台词，保持现场音色',None),
          ('No sé a quién le da lástima.','No sé a quién','No sé 轻起，尾词落得干净',review),
          ('No sé a quién le da lástima.','le da lástima.','尾词落得干净',None),
          ('a alguien en pleno invierno.','a alguien en pleno','逐步把冬天泼冰水的事实压清楚',review)]
        for raw,part,cue,expected in cases:
            with self.subTest(part=part,cue=cue):
                a=raw.index(part)
                self.shot['speech']=[dict(unit_id='line',start=a,end=a+len(part),performance=cue)]
                units={'line':dict(type='dialogue',text=raw)}
                hard={k for k,_ in sd.errors(self.shot,known_units=units)}
                flagged=sd.creative_checks(self.shot,known_units=units)['review']
                self.assertEqual(wrong in hard,expected==wrong)
                self.assertEqual(any(k==review for k,_ in flagged),expected==review)
        self.assertNotIn(wrong,{c for c,_ in sd.errors(self.shot)})

    def test_current_transition_library_and_audio_routes(self):
        library = sd.options()
        self.assertEqual(sum(map(len, library.values())), 111)
        self.assertEqual({key for key, item in library['transition'].items() if item.get('priority') == '常用'},
                         {'contour_mask_wipe', 'foreground_wipe', 'graphic_match'})
        self.assertEqual(library['transition']['light_sweep']['priority'], '减少使用')
        with self.assertRaisesRegex(ValueError, 'SHOT_DESIGN_CONTRACT_UNKNOWN'):
            sd.enabled({'config': {'shot_design_contract': 'unknown'}})
        self.assertFalse(sd.enabled({'config': {}}))
        self.shot['photography']['relation'] = 'cut'
        transition = dict(kind='hard_cut', basis=['reveal'], instruction='切到门外的来客。',
                          exit='门把在她手中转动', entry='访客出现在打开的门外')
        self.shot['shot_design']['transition'] = transition
        post = {'config': {'speech_output': 'dialogue-only/1'}}
        self.assertFalse(self.codes(project=post))
        self.assertIn('SHOT_TRANSITION_BASIS_INVALID', self.codes(project={'config': {'speech_output':'generated/1'}}))
        transition['entry'] = '延续后配旁白，访客入画。'
        self.assertIn('POST_NARRATION_GENERATION_DIRECTIVE', self.codes(project=post))

    def test_verified_transfer_can_add_one_sourced_sound_without_redesign(self):
        self.shot.update(remake_binding={'execution_mode':'source_transfer'},
                         transition='接前镜门锁落下，切见门外来客。', sfx='门锁咔哒一声。')
        self.shot['photography']['relation'] = 'cut'
        self.shot['shot_design'] = {'vocal':[dict(source='Ana', source_id='u1', sound='短促喘息',
                                                   when='门锁落下时', phase='point')]}
        project = {'config': {'shot_design_contract':sd.CONTRACT}}
        result = sd.materialize(project, self.shot, known_units={'u1':{'type':'action'}}, verified_transfer=True)
        self.assertEqual((result['transition'], result['sfx']), (self.shot['transition'], self.shot['sfx']))
        self.assertIn('短促喘息', sd.vocal_text(result))
        self.assertIn('SHOT_TRANSFER_NOT_VERIFIED', self.codes(verified_transfer=False))
        self.shot.pop('transition')
        self.assertIn('SHOT_SOURCE_CUT_CONNECTION_REQUIRED', self.codes(verified_transfer=True))
        self.shot.pop('remake_binding')
        self.assertIn('SHOT_TRANSITION_KIND_REQUIRED', self.codes())

    def test_visible_cut_review_binds_only_lens_choices_seen_in_this_format(self):
        import production_contract as pc
        old = copy.deepcopy(self.shot)
        new = copy.deepcopy(self.shot)
        for shot, framing in ((old, '前景占满人物的正脸'), (new, '只见账页金额行和指尖')):
            shot['photography'].update(body='fixed', optics='none', camera_pos='桌前正面',
                                       camera_angle='平视', composition=['主体位于左三分交点'])
            shot['shot_design'].update(angle='eye_level', framing=framing, focus=framing,
                                       view={'kind':'third_person'})
        new['photography']['relation'] = 'cut'
        signature = pc.visible_cut_subject(old, new)
        new['visible_cut_review'] = dict(pair_sha256=signature, reviewer='取景审阅员', previous_end='人物的正脸',
                                          current_open='账页金额行', visible_change='切近账页右下被指尖压住的金额')
        self.assertEqual(pc.visible_cut_errors(old, new), [])
        new['shot_design']['focus'] = '改对焦至人物肩膀'
        self.assertNotEqual(signature, pc.visible_cut_subject(old, new))
        self.assertIn('VISIBLE_CUT_REVIEW_REQUIRED', pc.visible_cut_errors(old, new))
        new['shot_design']['framing'] = old['shot_design']['framing']
        self.assertIn('VISIBLE_CUT_SAME_VIEW', pc.visible_cut_errors(old, new))
        new.update(remake_binding={'execution_mode':'source_transfer'}, camera='原镜固定',
                   framing='手机屏幕占满取景')
        source_signature = pc.visible_cut_subject(old, new)
        new['shot_design']['framing'] = '原镜转译私有注释'
        self.assertEqual(source_signature, pc.visible_cut_subject(old, new))


if __name__ == "__main__":
    unittest.main()

