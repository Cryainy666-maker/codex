import json
import unittest
from unittest.mock import patch

import test_pilot as fixtures
from test_pilot import pilot


class MediaReviewTest(unittest.TestCase):
    def setUp(self):
        self.project = fixtures.PilotTest()
        self.project.setUp()
        self.addCleanup(self.project.doCleanups)

    def args(self, item, role, stamp, observation, *extra):
        return ("--item", item, "--role", role, "--stamp", stamp, "--reviewer", "独立看听人",
                "--note", f"00:01.000｜需核当处声画｜{observation}｜记录本版情况", *extra)

    def test_actual_roughcut_cannot_pass_without_playback(self):
        p = self.project
        clip = p.clip()
        p.init("footage", "final", clip)
        stamp = p.submit("roughcut", path=clip)["stamp"]

        def review(observation, *extra):
            return p.call("review", *self.args("roughcut", "edit", stamp, observation, *extra))

        for observation in ("只读出媒体元数据，未看听", "听了原声，未看", "看完画面，未听原声",
                            "仅 FFprobe 探测", "只做了抽帧", "画面已核，待实听"):
            with self.subTest(observation=observation):
                before = (p.project / pilot.STATE).read_bytes()
                with self.assertRaisesRegex(ValueError, "缺看听的实片"):
                    review(observation, "--seen-heard")
                self.assertEqual((p.project / pilot.STATE).read_bytes(), before)
        with self.assertRaisesRegex(ValueError, "--seen-heard"):
            review("片段画面及音轨情况已记录")
        review("只读出媒体元数据，未看听", "--decision", "pending")
        self.assertEqual(p.call("status")["items"]["roughcut"]["state"], "awaiting_review")
        review("本版从头看听，画面未看到烧录字幕，原声持续到尾音", "--seen-heard")
        self.assertEqual(p.call("status")["items"]["roughcut"]["state"], "approved")

    def test_sample_pass_records_attestation_and_legacy_retry_needs_no_new_flag(self):
        p = self.project
        clip = p.clip()
        p.init("footage", "sample", clip)
        key = "sample:main"
        stamp = p.submit(key, path=clip)["stamp"]
        args = self.args(key, "continuity", stamp, "已核本版开头动作与原声落点")
        with self.assertRaisesRegex(ValueError, "--seen-heard"):
            p.call("review", *args)
        p.call("review", *args, "--seen-heard")
        state = pilot.read(p.project)
        vote = state["items"][key]["reviews"]["continuity"]
        self.assertTrue(vote.pop("seen_heard"))
        history = state["history"].copy()
        request = p.parser.parse_args(["review", "--project", str(p.project), *args])
        self.assertEqual(pilot.review(state, request), stamp)
        self.assertNotIn("seen_heard", vote)
        self.assertEqual(state["history"], history)

    def test_timeline_only_roughcut_in_final_route_stays_pending(self):
        p = self.project
        p.init("footage", "final", p.clip())
        body = {"duration": 1_000_000, "tracks": [{"type": "video", "segments": [
            {"target_timerange": {"start": 0, "duration": 1_000_000}}]}]}
        snapshot = p.file("只有轨道.json", json.dumps(body))
        stamp = p.submit("roughcut", path=snapshot)["stamp"]
        args = self.args("roughcut", "edit", stamp, "登记有主轨及有效时长")
        with self.assertRaisesRegex(ValueError, "须有本版视频"):
            p.call("review", *args, "--seen-heard")
        p.call("review", *args, "--decision", "revise")
        self.assertEqual(p.call("status")["items"]["roughcut"]["state"], "revision_requested")

    def test_final_with_measured_timing_rejects_explicitly_unheard_version(self):
        p = self.project
        clip = p.clip()
        p.init("footage", "final", clip, "--max-seconds", "1.5")
        p.accept("roughcut", path=clip)
        receipt = p.file("成片回执接口夹具.json", "{}")
        ledger = p.file("心声实测夹具.json", json.dumps({
            "basis": "measured", "intervals": [], "export_sha256": pilot.file_ref(clip)["sha256"],
        }))
        with patch("jianying.verify_receipt", return_value={"duration_us": 1_000_000, "music_mode": "none"}):
            stamp = p.submit("final", "--receipt", receipt, "--ledger", ledger, path=clip)["stamp"]
            args = self.args("final", "edit", stamp, "看完画面，未听原声", "--pacing", "fits")
            before = (p.project / pilot.STATE).read_bytes()
            with self.assertRaisesRegex(ValueError, "缺看听的实片"):
                p.call("review", *args)
            self.assertEqual((p.project / pilot.STATE).read_bytes(), before)
            p.call("review", *args, "--decision", "pending")
            p.call("review", *self.args("final", "edit", stamp, "已看听本版完整一秒，原声延续至结尾",
                                        "--pacing", "fits"))
            status = p.call("status")
            self.assertTrue(status["goal_complete"])
            self.assertEqual(status["timing"]["export_actual_seconds"], 1)


if __name__ == "__main__":
    unittest.main()
