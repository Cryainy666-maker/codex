import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from test_pilot import pilot
from media_triage import check_plan, paid_quote, wordless_rewrite_ready


def sample_edit():
    sources = [{"id": "take-A", "task": "平台任务17", "ref": "冻结素材已看听", "basis": "采用证据", "duration": 10}]
    voices = [dict(source="take-A", track="清晰原声", speaker="甲", line="实际核实的采用词",
                   start=a, end=b, source_in=a, source_out=b,
                   kind="monologue" if a == 5 else "dialogue")
              for a, b in ((0, 2), (4, 5), (5, 7), (7, 10))]
    return dict(schema="china-pilot/media-triage/1", project_id="测试项目", segment="A",
                adopted_version="测试版本", disposition="edit", defect="wrong_side", location="A 01–02",
                evidence="实际回执", viewed="按时码核左右与实拍", heard="实听完整句",
                source_task="17", sources=sources, duration=10,
                clips=[dict(source="take-A", source_in=0, source_out=10, timeline_in=0, connection="保留上一动作结果")],
                voices=voices, sound_join="在听者反应下续同一条已用原声", continuity="同人同手同一动作",
                retain=[dict(kind="action", required="交到右手", proof="源片确实可辨的接手和结果", start=4, end=5)],
                original_side="人物右手，画幅左侧", edited_side="人物右手，画幅右侧",
                action_retained="反打仍能看见同一只手接住钥匙")


class MediaTriageTest(unittest.TestCase):
    def test_planned_timeline_boundary_and_material_identity(self):
        plan = sample_edit()
        result = check_plan(plan)
        self.assertEqual(result["wordless"]["longest_seconds"], 2)
        self.assertEqual(result["monologue_ratio"], 0.2)
        plan["voices"][1].update(start="4.001", source_in="4.001")
        with self.assertRaisesRegex(ValueError, "超过2"):
            check_plan(plan)
        plan = sample_edit()
        plan.update(duration="9.999")
        plan["clips"][0]["source_out"] = "9.999"
        plan["voices"][-1].update(end="9.999", source_out="9.999")
        with self.assertRaisesRegex(ValueError, "超过整集20%"):
            check_plan(plan)
        plan = sample_edit()
        plan["clips"][0]["source"] = "未核的替代"
        with self.assertRaisesRegex(ValueError, "尚未登记"):
            check_plan(plan)

    def test_side_and_in_frame_words_preserve_action_and_audio(self):
        plan = sample_edit()
        plan["retain"][0]["kind"] = "information"
        with self.assertRaisesRegex(ValueError, "必要动作"):
            check_plan(plan)
        plan = sample_edit()
        plan["in_frame_text"] = dict(
            original_text="已采用原字", approved_source="同版演员稿第7行", rights="相同正片用自有素材",
            tracking="屏幕四角稳定", perspective="透视相容", occlusion="手指前景恢复",
            readability="屏幕停留可读", start=4, end=6, rights_checked=False,
            replaces_missing_action_or_audio=False)
        with self.assertRaisesRegex(ValueError, "合法"):
            check_plan(plan)
        plan["in_frame_text"].update(rights_checked=True, replaces_missing_action_or_audio=True)
        with self.assertRaisesRegex(ValueError, "不能冒充"):
            check_plan(plan)
        plan["in_frame_text"].update(replaces_missing_action_or_audio=False)
        self.assertEqual(check_plan(plan)["disposition"], "edit")

    def test_regeneration_quote_separates_configuration_and_current_price(self):
        quote = dict(observed_at="2026-12-02T09:01:00Z", evidence="测试当前单段报价",
                     points=420, resolution="480P", model="模型", duration_mode="智能时长", runs=1)
        approval = dict(max_points=420, generation_config={k: quote[k] for k in ("runs","resolution","model","duration_mode")})
        self.assertEqual(paid_quote({"quote": quote}, approval, "480P")["points"], 420)
        with self.assertRaisesRegex(ValueError, "缺当前"):
            paid_quote({}, approval, "480P")
        for changes in ({"points": 421}, {"resolution":"720P"}, {"duration_mode":"固定四秒"}, {"runs":2}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                paid_quote({"quote":{**quote, **changes}}, approval, "480P")

    def test_must_regenerate_is_distinct_from_suggestion_or_failed_task(self):
        plan = sample_edit()
        plan["disposition"] = "regenerate"
        with self.assertRaisesRegex(ValueError, "替代|alternatives_checked"):
            check_plan(plan)
        plan.update(missing_essential="必要原话缺失", alternatives_checked="另一版实听无声主原句",
                    cannot_recover="无合规可懂原声", minimal_range="A 镜1", locked_upstream="采用剧本正确")
        self.assertEqual(check_plan(plan)["disposition"], "regenerate")
        plan.update(disposition="needs_evidence", missing_evidence="只有转写", next_check="实听")
        self.assertEqual(check_plan(plan)["disposition"], "needs_evidence")

    def test_real_repair_check_binds_approved_edit_plan_without_saving(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            project = base/"项目"
            source = base/"source.txt"
            source.write_text("现版原材料", encoding="utf8")
            parser = pilot.cli()
            def call(op, *args):
                return pilot.run(parser.parse_args([op, "--project", str(project), *map(str,args)]))
            call("init", "--entry", "script", "--goal", "text", "--segments", "A", "--source", source,
                 "--title", "剪救验证")
            status = call("status")
            stamp = status["items"]["source"]["stamp"]
            plan = sample_edit()
            plan.update(project_id=status["project_id"], adopted_version=stamp)
            file = base/"edit.json"
            file.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf8")
            approval = base/"approval.json"
            approval.write_text(json.dumps({
                "schema":"china-pilot/repair-approval/1", "decision":"approved",
                "user_message":{"ref":"测试明确消息", "quote":"同意这份 A 段剪救"},
                "scopes":[dict(project_id=status["project_id"], item="source", stamp=stamp,
                               action="edit-media", target="实际轨道A", issue="错侧", scope="仅A",
                               media_plan_sha256=hashlib.sha256(file.read_bytes()).hexdigest())]
            }, ensure_ascii=False), encoding="utf8")
            args = ("--item", "source", "--action", "edit-media", "--target", "实际轨道A", "--segment", "A",
                    "--media-plan", file)
            frozen=(project/pilot.STATE).read_bytes()
            with self.assertRaisesRegex(ValueError, "待用户批准"):
                call("repair-check", *args)
            self.assertTrue(call("repair-check", *args, "--repair-approval", approval)["authorized"])
            file.write_text(file.read_text(encoding="utf8")+" ", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "指纹不符"):
                call("repair-check", *args, "--repair-approval", approval)
            self.assertEqual((project/pilot.STATE).read_bytes(), frozen)


    def test_confirmed_wordless_forces_rebuild_and_binds_actual_rewrites(self):
        plan = sample_edit()
        plan["defect"] = "confirmed_wordless"
        with self.assertRaisesRegex(ValueError, "强制重写"):
            check_plan(plan)
        plan.update(disposition="rebuild_wordless", previous_script_stamp="旧剧本", adopted_version="旧段稿",
                    script_range="第3场末至第4场首",
                    prompt_range="A末镜和B首镜", minimal_range="B段",
                    paper_gap=dict(scope="boundary", ref="纸面原稿", mapping="前后连续无词",
                                   start=1, end="4.001", duration=5, left_source="上正片段",
                                   right_source="本正片段"),
                    actual_gap=dict(scope="boundary", ref="看听原片", mapping="实际同一空档",
                                    start=1, end="3.000", duration=5, left_source="实际A片",
                                    right_source="实际B片"))
        with self.assertRaisesRegex(ValueError, "超过 2"):
            check_plan(plan)
        plan["actual_gap"]["end"] = "3.001"
        self.assertEqual(check_plan(plan)["disposition"], "rebuild_wordless")
        del plan["actual_gap"]["right_source"]
        with self.assertRaisesRegex(ValueError, "right_source"):
            check_plan(plan)
        plan["actual_gap"]["right_source"] = "实际B片"

        def row(stamp, sha256):
            return {"stamp":stamp, "files":[{"sha256":sha256}]}

        old = [dict(item="script", record=row("旧剧本", "旧内容")),
               dict(item="shots:B", record=row("旧段稿", "旧段正文"))]
        state = dict(entry="novel", history=old, items={
            "script":row("新版剧本", "新稿真实内容"), "shots:B":row("新段稿", "旧段正文"),
            "text":dict(stamp="新版整稿", prompt_skill={"fingerprint":"正确模板"},
                        reviews={role: {"decision":"pass", "stamp":"新版整稿"} for role in ("story","continuity")},
                        sound_audit={"segment_sources":[{"segment":"B", "stamp":"新段稿","sha256":"新段正文"}]})
        })
        rows={key:{"state":"approved"} for key in state["items"]}
        with self.assertRaisesRegex(ValueError, "须重写 shots:B"):
            wordless_rewrite_ready(plan, state, rows, "B", "正确模板")
        state["items"]["shots:B"]["files"][0]["sha256"]="新段正文"
        state["items"]["text"]["reviews"]["story"]["stamp"]="旧整稿"
        with self.assertRaisesRegex(ValueError, "独立通过票"):
            wordless_rewrite_ready(plan, state, rows, "B", "正确模板")
        state["items"]["text"]["reviews"]["story"]["stamp"]="新版整稿"
        wordless_rewrite_ready(plan, state, rows, "B", "正确模板")
