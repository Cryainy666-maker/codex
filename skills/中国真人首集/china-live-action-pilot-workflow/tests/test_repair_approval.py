import json
from pathlib import Path
import tempfile
import unittest

import test_pilot
from repair_approval import project_stamp, repair_check

pilot = test_pilot.pilot


class RepairApprovalTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.project = self.base / "项目"
        self.source = self.base / "原版.txt"
        self.source.write_text("采用剧本当晚发生", encoding="utf-8")
        self.candidate = self.base / "候选.txt"
        self.candidate.write_text("采用剧本次日清晨发生", encoding="utf-8")
        self.path = self.base / "当地用户批准.json"
        self.call("init", "--entry", "script", "--goal", "text", "--title", "测试剧",
                  "--source", self.source)
        self.state = pilot.read(self.project)

    def call(self, op, *args):
        return pilot.run(pilot.cli().parse_args([op, "--project", str(self.project), *map(str, args)]))

    def approval(self, item="source", action="replace", target="source", **overrides):
        stamp = self.state["items"][item]["stamp"] if item != "project" else project_stamp(self.state)
        scope = dict(project_id=self.state["project_id"], item=item, action=action, stamp=stamp,
                     target=target, issue="测试位置时空不清", scope="只改首场时空线索")
        scope.update(overrides)
        self.path.write_text(json.dumps({
            "schema": "china-pilot/repair-approval/1", "decision": "approved",
            "user_message": {"ref": "synthetic-message-01", "quote": "批准只修首场时空线索。"},
            "scopes": [scope]
        }, ensure_ascii=False), encoding="utf-8")
        return self.path

    def test_replace_requires_exact_approval_before_state_save(self):
        before = (self.project / pilot.STATE).read_bytes()
        stamp = self.state["items"]["source"]["stamp"]
        params = ("--item", "source", "--file", self.candidate, "--author", "实际作者", "--replace", stamp)
        with self.assertRaisesRegex(ValueError, "待用户批准"):
            self.call("submit", *params)
        for wrong in (
            {"action":"retry"}, {"target":"shots:A"}, {"item":"shots:A"},
            {"stamp":"older"}, {"project_id":"other-project"}
        ):
            self.approval()
            data = json.loads(self.path.read_text(encoding="utf-8"))
            data["scopes"][0].update(wrong)
            self.path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "不匹配"):
                self.call("submit", *params, "--repair-approval", self.path)
        self.assertEqual((self.project / pilot.STATE).read_bytes(), before)
        receipt = self.call("submit", *params, "--repair-approval", self.approval())
        self.assertNotEqual(receipt["stamp"], stamp)
        result = pilot.read(self.project)
        self.assertEqual(result["items"]["source"]["repair_approval"]["user_message"]["ref"], "synthetic-message-01")
        self.assertEqual(result["history"][-1]["record"]["stamp"], stamp)
        self.assertEqual(self.source.read_text(encoding="utf-8"), "采用剧本当晚发生")

    def test_read_only_and_external_action_contract(self):
        original = (self.project / pilot.STATE).read_bytes()
        status = self.call("status")
        self.assertEqual(status["repair_project_stamp"], project_stamp(self.state))
        approved = self.approval(action="platform-write", target="project:episode:card")
        result = self.call("repair-check", "--item", "source", "--action", "platform-write",
                           "--target", "project:episode:card", "--repair-approval", approved)
        self.assertTrue(result["authorized"])
        for action, target in (("platform-write", "project:episode:other"), ("retry", "project:episode:card")):
            with self.assertRaisesRegex(ValueError, "不匹配"):
                repair_check(self.state, item="source", action=action, target=target, approval=approved)
        self.assertEqual((self.project / pilot.STATE).read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
