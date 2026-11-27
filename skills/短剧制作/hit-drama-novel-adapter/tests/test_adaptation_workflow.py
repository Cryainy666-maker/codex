"""Behavioral checks of evidence/version invariants; not creative quality tests."""
import copy
import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "adaptation_workflow.py"
spec = importlib.util.spec_from_file_location("workflow", SCRIPT)
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="workflow-test-")
        self.root = Path(self.tmp.name)
        self.path = self.root / "project.json"
        self.p = w.template("drama-one", "A marriage and an inherited seal")
        # Existing workflow fixtures represent pre-skit projects.
        self.p.pop("opening_skit", None)
        self.p.pop("created_with_skill_version", None)
        self.p["scope"].update(mode="text_only", description="Script adaptation of the declared opening and later seal reveal.", full_event_inventory=True,
                               required_source_roles={s: (["novel", "hit_script"] if s != "plan" else []) for s in w.STAGES})
        self.write("inputs/novel.txt", "She inherited her father's ring. Her sister hid the inheritance letter.")
        self.write("inputs/hit.md", "Narrator: A letter was hidden before the wedding.\nShe places the family seal on the table.")
        self.write("outputs/draft.md", "At the wedding, a hidden letter leads her to the family ring. Later the sister is exposed.")
        self.p["sources"] = [
            self.row("N", role="novel", path="inputs/novel.txt", sha256=w.file_hash(self.root / "inputs/novel.txt"),
                     coverage={"status": "complete", "description": "Read the supplied excerpt covering ring and concealed letter.", "units": []}),
            self.row("H", role="hit_script", path="inputs/hit.md", sha256=w.file_hash(self.root / "inputs/hit.md"),
                     coverage={"status": "complete", "description": "Read both declared units, including narrator setup.", "units": [
                         {"id": "u1", "kind": "narration", "locator": "line 1", "event_ids": ["E1"]},
                         {"id": "u2", "kind": "action", "locator": "line 2", "event_ids": ["E2"]}]})]
        self.p["evidence"] = [
            self.row("Q1", source_id="H", kind="text", source_unit_id="u1", locator="line 1", quote="A letter was hidden before the wedding.", finding="Concealment precedes the ceremony."),
            self.row("Q2", source_id="H", kind="text", source_unit_id="u2", locator="line 2", quote="She places the family seal on the table.", finding="The seal gives a tangible claim."),
            self.row("Q3", source_id="N", kind="text", locator="first sentence", quote="She inherited her father's ring.", finding="The novel already provides an inheritance object.")]
        self.p["original_events"] = [self.row("E1", summary="Narrator establishes a hidden pre-wedding letter.", content_type="narration", evidence_ids=["Q1"], mechanism_ids=["M1"]),
                                      self.row("E2", summary="She presents a family seal as evidence.", content_type="action", evidence_ids=["Q2"], mechanism_ids=["M2"])]
        self.p["mechanisms"] = [self.row("M1", attraction="Audience knows of concealment before the bride.", conditions=["Bride lacks the letter."], failure_modes=["If the bride knows everything, suspense collapses."], evidence_ids=["Q1"], event_ids=["E1"]),
                                self.row("M2", attraction="A physical object turns a claim into a public challenge.", conditions=["Guests recognize the object's significance."], failure_modes=["An unrecognized prop cannot establish authority."], evidence_ids=["Q2"], event_ids=["E2"])]
        self.p["novel_resources"] = [self.row("R1", resource="Inherited ring can carry the proof function.", limits="Explain recognition before the public challenge.", evidence_ids=["Q3"])]
        self.p["adaptations"] = [self.row("A1", original_event_ids=["E1"], mechanism_ids=["M1"], novel_resource_ids=["R1"], decision="retain", new_event="A letter is concealed before the wedding.", decision_reason="Keep audience advantage as the opening engine.", conditions_in_new="The bride has not seen the letter.", continuation="The sister blocks the bride's search.", later_payoff="The sister's concealment is exposed at the ceremony."),
                                  self.row("A2", original_event_ids=["E2"], mechanism_ids=["M2"], novel_resource_ids=["R1"], decision="adapt", new_event="The bride presents her inherited ring.", decision_reason="Use the novel's own high-value prop.", conditions_in_new="Guests saw the father's ring in the opening.", continuation="The sister disputes the inheritance.", later_payoff="The letter corroborates the ring's provenance.")]
        self.p["design"] = {k: {"decision": "Use the inherited ring and wedding confrontation.", "reason": "Preserves the functional chain while adapting the novel.", "adaptation_ids": ["A1", "A2"]}
                            for k in ("opening", "characters", "props", "locale", "downstream")}
        self.p["retention_assessment"] = {"method": "human_semantic", "target_percent": 80, "estimated_percent": 80,
                                           "overall_judgment": "aligned", "rationale": "The concealment and public proof sequence remains; this estimate is a human content comparison.",
                                           "departures": "The seal becomes the inherited ring; the opening establishes recognition.", "comparison_fingerprint": w.comparison_fingerprint(self.p)}
        self.p["outputs"] = [self.row("D1", stage="draft", kind="draft", path="outputs/draft.md", sha256=w.file_hash(self.root / "outputs/draft.md"), description="Current script draft for the declared scope.", adaptation_ids=["A1", "A2"])]
        self.p["substantive_points"] = [point for stage in ("analysis", "design", "draft") for point in (
            {"id": "P1-" + stage, "stage": stage, "function_id": "proof-continuity", "question": "Does ring recognition precede the public challenge?", "blocking": True},
            {"id": "P2-" + stage, "stage": stage, "function_id": "proof-continuity", "question": "Does the letter concealment pay off later?", "blocking": False})]
        self.p["test_fixture"] = True
        self.write("inputs/user-decisions.txt", "SYNTHETIC TEST-ONLY ANSWER, NOT A HUMAN USER RECORD.\nQuestion: Keep the bride and sister temperaments?\nAnswer: Keep their existing temperaments and the inherited-ring choice.\n")
        value = self.p["design"]["characters"]["decision"]
        self.p["character_interview"] = {"status": "settled", "scope_note": "Synthetic fixture: retain the current character scheme; no real interview claimed.",
            "decisions": [{"id": "fixture-character", "topic": "Synthetic temperament choice", "origin": "asked", "state": "answered",
                "question_text": "Keep the bride and sister temperaments?", "answer_text": "Keep their existing temperaments and the inherited-ring choice.",
                "source": {"path": "inputs/user-decisions.txt", "sha256": w.file_hash(self.root / "inputs/user-decisions.txt"), "start_line": 2, "end_line": 3},
                "application": "Retain the declared fictional ring/wedding character scheme in this program fixture.",
                "targets": [{"pointer": "/design/characters/decision", "value_sha256": w.digest(value)}]}]}
        self.write("inputs/format-decision.txt", "SYNTHETIC TEST ONLY, NOT A REAL USER ANSWER.\nDeliver this synthetic text-only test as Markdown instead of two Word documents.\n")
        self.p["delivery_contract"] = {"format": "custom", "exception": {
            "reason": "Synthetic fixture explicitly exercises the alternate Markdown contract, without claiming a human decision.",
            "answer_text": "Deliver this synthetic text-only test as Markdown instead of two Word documents.",
            "source": {"path": "inputs/format-decision.txt", "sha256": w.file_hash(self.root / "inputs/format-decision.txt"), "start_line": 2, "end_line": 2}}}
        self.save()

    def tearDown(self):
        self.tmp.cleanup()

    def row(self, record_id, **values):
        return dict(id=record_id, project_id=self.p["project_id"], **values)

    def write(self, relative, value):
        p = self.root / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(value, ensure_ascii=False, indent=2) if isinstance(value, (dict, list)) else value, encoding="utf-8")
        return p

    def save(self):
        self.write("project.json", self.p)

    def errors(self, stage="design"):
        return {e["code"] for e in w.check(self.p, self.path, stage, include_reviews=False)["errors"]}

    def create_review(self, kind="process_after", stage="analysis", rid="RV1", consensus=True):
        initial = []
        if kind == "independent_consensus":
            for reviewer in ("Reviewer A", "Reviewer B"):
                rel = "reviews/" + rid + "-" + reviewer.replace(" ", "-") + ".json"
                self.write(rel, {"project_id": self.p["project_id"], "reviewer": reviewer,
                                 "judgments": [{"point_id": p["id"], "judgment": "The setup precedes the reveal.", "reason": "The ring is introduced in the opening before use as proof."} for p in w.stage_points(self.p, stage)]})
                initial.append(reviewer + "=" + rel)
        snaprel = "reviews/" + rid + "-snapshot.json"
        self.write(snaprel, w.make_snapshot(self.p, self.path, stage, kind, initial))
        body = {"id": rid, "project_id": self.p["project_id"], "stage": stage, "kind": kind, "reviewer": "Review coordinator", "verdict": "pass",
                "findings": "Concrete setup and continuation were examined against the supplied files.", "snapshot_file": snaprel}
        if kind == "independent_consensus":
            points = [{"point_id": p["id"], "a": "agree", "b": "agree" if consensus else "disagree", "reason": "Both compared the explicit recognition setup and payoff.", "blocking_resolved": True, "resolution": "Recognition is stated before the ceremony."} for p in w.stage_points(self.p, stage)]
            self.write("reviews/" + rid + "-discussion.json", {"project_id": self.p["project_id"], "points": points})
            body["discussion"] = {"path": "reviews/" + rid + "-discussion.json", "reason": "Discussed the two concrete continuity questions after freezing both initial files.", "remaining_differences": "No unresolved differences remain in the recorded points."}
        relative = "reviews/" + rid + ".json"
        self.write(relative, body)
        w.register_review(self.p, self.path, relative)
        return self.p["reviews"][-1]

    def review_errors(self, record):
        c = w.Check(self.p, self.path, record["stage"])
        c.review(record)
        return {e["code"] for e in c.errors}

    def test_valid_scoped_script_and_plan_without_materials(self):
        self.assertEqual(self.errors("draft"), set())
        blank = w.template("new-drama", "Planning another drama")
        self.assertEqual(w.check(blank, self.path, "plan")["status"], "PLANNING_PARTIAL")
        self.assertEqual(w.check(blank, self.path, "delivery")["status"], "FAIL")

    def test_missing_condition_or_novel_basis_breaks_chain(self):
        self.p["mechanisms"][0]["conditions"] = []
        self.p["adaptations"][0]["novel_resource_ids"] = []
        self.assertIn("MISSING_CHAIN", self.errors())

    def test_false_quote_rejected_but_docx_body_supported(self):
        self.p["evidence"][0]["quote"] = "The bride discovered everything yesterday."
        self.assertIn("QUOTE_NOT_FOUND", self.errors("analysis"))
        self.p["evidence"][0]["quote"] = "A letter was hidden before the wedding."
        doc = self.root / "inputs" / "hit.docx"
        with zipfile.ZipFile(doc, "w") as z:
            z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Narrator: A letter was hidden before the wedding.</w:t></w:r></w:p><w:p><w:r><w:t>She places the family seal on the table.</w:t></w:r></w:p></w:body></w:document>')
        self.p["sources"][1].update(path="inputs/hit.docx", sha256=w.file_hash(doc))
        self.assertEqual(self.errors("analysis"), set())

    def test_source_drift_stales_review_even_if_registration_hash_updated(self):
        review = self.create_review()
        self.write("inputs/hit.md", (self.root / "inputs/hit.md").read_text(encoding="utf-8") + "\nAnother setup.")
        self.assertIn("FILE_DRIFT", self.errors("analysis"))
        self.p["sources"][1]["sha256"] = w.file_hash(self.root / "inputs/hit.md")
        self.assertIn("REVIEW_STALE", self.review_errors(review))

    def test_draft_change_stales_draft_review_but_preserves_analysis(self):
        a = self.create_review()
        d = self.create_review(stage="draft", rid="RV2")
        self.write("outputs/draft.md", "Revised wedding sequence.")
        self.p["outputs"][0]["sha256"] = w.file_hash(self.root / "outputs/draft.md")
        self.assertEqual(self.review_errors(a), set())
        self.assertIn("REVIEW_STALE", self.review_errors(d))

    def test_later_design_does_not_invalidate_analysis_but_before_binds_upstream(self):
        a = self.create_review()
        before = self.create_review(kind="process_before", stage="design", rid="RV2")
        self.p["design"]["opening"]["decision"] = "Start from the letter concealment with a different opening image."
        self.assertEqual(self.review_errors(a), set())
        self.assertEqual(self.review_errors(before), set())
        self.p["mechanisms"][0]["attraction"] = "Audience fears the concealment will be discovered."
        self.assertIn("REVIEW_STALE", self.review_errors(before))

    def test_bad_ids_enums_cross_project_and_broken_refs(self):
        for field, value, code in (("id", "bad/id", "RECORD_ID"), ("project_id", "another-drama", "CROSS_PROJECT"), ("content_type", "voice", "ENUM")):
            with self.subTest(field=field):
                old = self.p["original_events"][0][field]
                self.p["original_events"][0][field] = value
                self.assertIn(code, self.errors())
                self.p["original_events"][0][field] = old
        self.p["adaptations"][0]["original_event_ids"] = ["WRONG"]
        self.assertIn("BROKEN_REFERENCE", self.errors())

    def test_declared_narration_omission_and_unmapped_event_rejected(self):
        self.p["original_events"].pop(0)
        self.assertIn("BROKEN_REFERENCE", self.errors("analysis"))
        # Restore only the omitted event; then omit its adaptation instead.
        self.p["original_events"].insert(0, self.row("E1", summary="Narrator establishes the hidden letter.", content_type="narration", evidence_ids=["Q1"], mechanism_ids=["M1"]))
        self.p["adaptations"].pop(0)
        self.assertIn("EVENT_UNMAPPED", self.errors())

    def test_retention_is_semantic_bound_to_current_mapping_no_numeric_gate(self):
        self.p["retention_assessment"]["method"] = "event_count"
        self.assertIn("RETENTION_METHOD", self.errors())
        self.p["retention_assessment"]["method"] = "human_semantic"
        self.p["retention_assessment"]["estimated_percent"] = 68
        self.assertEqual(self.errors(), set())
        self.p["adaptations"][1]["new_event"] = "She reveals the inherited ring in private before the wedding."
        self.assertIn("RETENTION_STALE", self.errors())

    def test_pending_or_departure_requires_explicit_adoption_for_manuscript(self):
        self.p["retention_assessment"]["overall_judgment"] = "pending"
        self.assertIn("RETENTION_PENDING", self.errors())
        self.p["retention_assessment"]["overall_judgment"] = "departure"
        self.assertEqual(self.errors(), set())
        self.assertIn("FILE_INVALID", self.errors("draft"))
        self.write("reviews/user-adoption.txt", "I adopt the current departure because the novel requires a private ring reveal.")
        self.p["retention_assessment"]["user_adoption"] = {"path": "reviews/user-adoption.txt", "sha256": w.file_hash(self.root / "reviews/user-adoption.txt"), "locator": "message 1", "quote": "I adopt the current departure"}
        self.assertEqual(self.errors("draft"), set())

    def test_paired_material_and_observation_are_real_scope_dependencies(self):
        self.p["scope"]["mode"] = "paired"
        self.p["scope"]["required_source_roles"]["delivery"].append("hit_video")
        self.assertIn("SOURCE_REQUIRED", self.errors("delivery"))
        self.write("inputs/hit.mp4", "This is only a test file; the tool cannot prove media viewing.")
        self.p["sources"].append(self.row("V", role="hit_video", path="inputs/hit.mp4", sha256=w.file_hash(self.root / "inputs/hit.mp4"), coverage={"status": "partial", "description": "Observed the declared first scene.", "units": []}))
        self.assertIn("VIDEO_NOT_OBSERVED", self.errors("delivery"))
        self.p["evidence"].append(self.row("QV", source_id="V", kind="video_observation", locator="00:00-00:05", finding="A hand conceals the letter.", observation={"basis": "script_only", "visual": "A hand hides the letter.", "audio": "Narrator introduces concealment.", "observed_by": "Named viewer"}))
        self.assertIn("VIDEO_NOT_OBSERVED", self.errors("delivery"))
        evidence_id = self.p["evidence"][-1]["id"]
        for basis in ("frames_only", "transcript_only", "audio_only", "frames_and_transcript"):
            with self.subTest(basis=basis):
                self.p["evidence"][-1]["observation"]["basis"] = basis
                errors = w.check(self.p, self.path, "delivery", include_reviews=False)["errors"]
                self.assertEqual([(e["code"], e["location"]) for e in errors],
                                 [("VIDEO_NOT_OBSERVED", "evidence." + evidence_id)])
        self.p["evidence"][-1]["observation"]["basis"] = "direct_view_listen"
        self.assertEqual(self.errors("delivery"), set())

    def test_independent_consensus_freezes_real_initials_and_fixed_denominator(self):
        r = self.create_review(kind="independent_consensus", stage="design")
        self.assertEqual(self.review_errors(r), set())
        discussed = w.read_json(self.root / "reviews/RV1-discussion.json")
        discussed["points"].pop()
        self.write("reviews/RV1-discussion.json", discussed)
        r["discussion_sha256"] = w.file_hash(self.root / "reviews/RV1-discussion.json")
        self.assertIn("CONSENSUS_DENOMINATOR", self.review_errors(r))

    def test_unresolved_key_blocker_and_boolean_fake_rejected(self):
        with self.assertRaisesRegex(ValueError, "CONSENSUS_KEY_UNRESOLVED"):
            self.create_review(kind="independent_consensus", stage="design", consensus=False)
        # The rejection is nonmutating: no review registration is created.
        self.assertEqual(self.p["reviews"], [])
        r = self.create_review(kind="independent_consensus", stage="design", rid="RV2")
        discussed = w.read_json(self.root / "reviews/RV2-discussion.json")
        discussed["points"][0]["blocking_resolved"] = False
        self.write("reviews/RV2-discussion.json", discussed)
        r["discussion_sha256"] = w.file_hash(self.root / "reviews/RV2-discussion.json")
        self.assertIn("CONSENSUS_BLOCKER", self.review_errors(r))
        self.write("reviews/RV2-discussion.json", {"project_id": self.p["project_id"], "agree": True, "agreement_percent": 100})
        r["discussion_sha256"] = w.file_hash(self.root / "reviews/RV2-discussion.json")
        self.assertIn("CONSENSUS_POINTS", self.review_errors(r))

    def test_review_and_initial_file_tamper_stale_not_repaired_by_check(self):
        r = self.create_review(kind="independent_consensus", stage="design")
        self.write("reviews/RV1-Reviewer-A.json", {"project_id": self.p["project_id"], "reviewer": "Reviewer A", "judgments": []})
        before = self.path.read_bytes()
        self.assertIn("FILE_DRIFT", self.review_errors(r))
        self.assertEqual(before, self.path.read_bytes())

    def test_moved_project_stays_portable_other_drama_cannot_borrow_review(self):
        r = self.create_review()
        other = copy.deepcopy(self.p)
        other["project_id"] = "drama-two"
        self.assertIn("CROSS_PROJECT", {e["code"] for e in w.check(other, self.path, "analysis")["errors"]})
        moved = self.root / "moved"
        import shutil
        shutil.copytree(self.root / "inputs", moved / "inputs")
        shutil.copytree(self.root / "reviews", moved / "reviews")
        moved_path = moved / "project.json"
        moved_path.write_text(json.dumps(self.p), encoding="utf-8")
        c = w.Check(self.p, moved_path, "analysis"); c.review(r)
        self.assertEqual(c.errors, [])

    def test_cli_refuses_existing_init_snapshot_and_source_id(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "init", str(self.path), "--id", "new", "--title", "New drama"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(w.read_json(self.path)["project_id"], "drama-one")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(w.main(["snapshot", str(self.path), "--stage", "analysis", "--out", "frozen.json"]), 0)
            self.assertEqual(w.main(["snapshot", str(self.path), "--stage", "analysis", "--out", "frozen.json"]), 2)
            self.assertEqual(w.main(["register-source", str(self.path), "--id", "H", "--role", "hit_script", "--path", "inputs/hit.md"]), 2)

    def test_final_check_binds_prior_reviews_without_self_cycle(self):
        # Empty scope overrides cannot remove the built-in formal-delivery baseline.
        self.assertIn("REVIEW_REQUIRED", {e["code"] for e in w.check(self.p, self.path, "delivery")["errors"]})
        for stage in ("analysis", "design", "draft"):
            for kind in ("process_before", "process_after", "independent_consensus"):
                self.create_review(stage=stage, kind=kind, rid=stage + "-" + kind)
        final = self.create_review(kind="final_check", stage="delivery", rid="RV-final")
        self.assertEqual(self.review_errors(final), set())
        self.assertEqual(w.check(self.p, self.path, "delivery")["errors"], [])
        self.p["reviews"][0]["sha256"] = "0" * 64
        self.assertIn("REVIEW_STALE", self.review_errors(final))

    def test_before_analysis_binds_input_bytes_but_not_later_coverage(self):
        before = self.create_review(kind="process_before", stage="analysis")
        self.p["sources"][1]["coverage"]["description"] = "Expanded reading observations after the source freeze."
        self.assertEqual(self.review_errors(before), set())
        self.write("inputs/hit.md", "Changed input file.")
        self.assertIn("REVIEW_STALE", self.review_errors(before))

    def test_review_denominator_change_and_empty_output_are_rejected(self):
        r = self.create_review(kind="independent_consensus", stage="design")
        self.p["substantive_points"].append({"id": "P3", "stage": "design", "function_id": "proof-continuity", "question": "Does the ring's ownership remain legible?", "blocking": False})
        self.assertIn("CONSENSUS_DENOMINATOR", self.review_errors(r))
        self.write("outputs/draft.md", "TODO")
        self.p["outputs"][0]["sha256"] = w.file_hash(self.root / "outputs/draft.md")
        self.assertIn("EMPTY_OR_PLACEHOLDER", self.errors("draft"))

    def test_later_stage_points_preserve_earlier_consensus(self):
        r = self.create_review(kind="independent_consensus", stage="analysis")
        self.p["substantive_points"].append({"id": "P3-design", "stage": "design", "function_id": "opening", "question": "Is the new opening legible without the omitted narrator?", "blocking": False})
        self.assertEqual(self.review_errors(r), set())

    def test_support_file_cannot_replace_manuscript_or_omit_mapping(self):
        self.p["outputs"][0]["kind"] = "support"
        self.assertIn("OUTPUT_REQUIRED", self.errors("draft"))
        self.p["outputs"][0]["kind"] = "draft"
        self.p["outputs"][0]["adaptation_ids"] = ["A1"]
        self.assertIn("DRAFT_MAPPING_OMITTED", self.errors("draft"))

    def test_only_changing_registered_review_sha_does_not_restore_current(self):
        r = self.create_review()
        body = w.read_json(self.root / r["path"])
        body["findings"] = "Changed findings after the registration."
        self.write(r["path"], body)
        r["sha256"] = w.file_hash(self.root / r["path"])
        self.assertIn("REVIEW_REGISTRATION_CHANGED", self.review_errors(r))

    def test_frozen_preference_can_remain_pending_without_percentage(self):
        self.p["substantive_points"] = [point for point in self.p["substantive_points"] if point["stage"] != "design"] + [
            {"id": "ten-P" + str(i), "stage": "design", "function_id": "proof-continuity", "question": "Concrete continuity question " + str(i), "blocking": i == 0} for i in range(10)]
        self.p["substantive_points"][-1]["kind"] = "preference"
        r = self.create_review(kind="independent_consensus", stage="design")
        discussion = w.read_json(self.root / "reviews/RV1-discussion.json")
        discussion["points"][-1]["b"] = "pending"
        self.write("reviews/discussion-preference.json", discussion)
        body = w.read_json(self.root / r["path"])
        body["id"] = "RV-preference"
        body["discussion"]["path"] = "reviews/discussion-preference.json"
        body["discussion"]["remaining_differences"] = "One frozen wording preference remains pending; all key acceptance conditions are agreed and no blocker remains."
        self.write("reviews/RV-preference.json", body)
        w.register_review(self.p, self.path, "reviews/RV-preference.json")
        self.assertEqual(self.review_errors(self.p["reviews"][-1]), set())

    def test_callable_synthetic_demo_progresses_from_empty_to_formal_records(self):
        from build_demo_project import build_demo
        target = self.root / "portable-demo"
        report = build_demo(target)
        self.assertTrue(report["test_fixture"])
        self.assertEqual([r["status"] for r in report["progress"]], ["PLANNING_PARTIAL", "STRUCTURE_ONLY", "STRUCTURE_ONLY", "STRUCTURE_ONLY", "RECORDS_CURRENT"])
        demo = w.read_json(target / "project.json")
        self.assertTrue(demo["test_fixture"])
        self.assertEqual(w.check(demo, target / "project.json", "delivery")["errors"], [])
        self.assertFalse(any((target / "inputs").glob("*.mp4")))
        with self.assertRaises(FileExistsError):
            build_demo(target)

    def add_original_bridge(self, context_event_ids=None):
        bridge = self.row("A3", original_event_ids=context_event_ids or [], mechanism_ids=["M1"], novel_resource_ids=[],
                          novel_basis_note="The novel has no direct corridor encounter; this original bridge lets the bride discover where the letter was hidden without inventing a novel quotation.",
                          decision="add", new_event="After the ceremony, the bride overhears the sister sending a servant to the locked study.",
                          decision_reason="Connect the concealed-letter suspense with the later search using one legible causal step.",
                          conditions_in_new="The bride knows a letter is missing but has not learned the hiding place.",
                          continuation="She follows the servant toward the study instead of finding the proof by coincidence.",
                          later_payoff="The letter in the study corroborates the ring at the confrontation.")
        self.p["adaptations"].append(bridge)
        self.p["outputs"][0]["adaptation_ids"].append("A3")
        self.p["retention_assessment"]["comparison_fingerprint"] = w.comparison_fingerprint(self.p)
        return bridge

    def test_original_bridge_without_direct_novel_resource_is_valid(self):
        self.p["adaptations"][1]["novel_resource_ids"] = []
        self.p["adaptations"][1]["novel_basis_note"] = "This public presentation is an original bridge; the novel supplies inherited ownership, but does not stage the wedding confrontation."
        self.p["retention_assessment"]["comparison_fingerprint"] = w.comparison_fingerprint(self.p)
        self.assertEqual(self.errors("design"), set())
        self.assertTrue(self.p["novel_resources"])

    def test_add_event_has_chain_without_fabricating_original_event(self):
        self.add_original_bridge()
        self.assertEqual(self.errors("design"), set())
        self.assertEqual(self.errors("draft"), set())
        self.assertEqual(len(self.p["original_events"]), 2)
        # An adopted addition is still part of the current manuscript manifest.
        self.p["outputs"][0]["adaptation_ids"].remove("A3")
        self.assertIn("DRAFT_MAPPING_OMITTED", self.errors("draft"))

    def test_original_bridge_needs_actual_reason_and_project_novel_analysis(self):
        bridge = self.add_original_bridge()
        bridge["novel_basis_note"] = ""
        self.p["retention_assessment"]["comparison_fingerprint"] = w.comparison_fingerprint(self.p)
        self.assertIn("EMPTY_OR_PLACEHOLDER", self.errors())
        bridge["novel_basis_note"] = "The novel omits this transition; the bridge supplies the search location while preserving the later reveal."
        bridge["conditions_in_new"] = ""
        self.p["retention_assessment"]["comparison_fingerprint"] = w.comparison_fingerprint(self.p)
        self.assertIn("EMPTY_OR_PLACEHOLDER", self.errors())
        bridge["conditions_in_new"] = "She knows the letter is missing but not where it is hidden."
        self.p["novel_resources"] = []
        self.assertIn("MISSING_CHAIN", self.errors("analysis"))

    def test_added_context_does_not_cover_an_omitted_original_mapping(self):
        self.add_original_bridge(context_event_ids=["E1"])
        self.p["adaptations"] = [a for a in self.p["adaptations"] if a["id"] != "A1"]
        self.p["retention_assessment"]["comparison_fingerprint"] = w.comparison_fingerprint(self.p)
        self.assertIn("EVENT_UNMAPPED", self.errors())
        # Existing decisions still require a concrete original event.
        self.p["adaptations"][0]["original_event_ids"] = []
        self.assertIn("MISSING_CHAIN", self.errors())

    def test_valid_batch_analysis_and_planning_do_not_claim_formal_delivery(self):
        second = copy.deepcopy(self.p)
        second["project_id"] = "separate-drama"
        for table in w.TABLES:
            for record in second[table]:
                record["project_id"] = second["project_id"]
        second_path = self.write("second-analysis.json", second)
        result = subprocess.run([sys.executable, str(SCRIPT), "batch", str(self.path), str(second_path), "--stage", "analysis"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        self.assertEqual(data["status"], "STRUCTURE_ONLY")
        self.assertEqual([r["status"] for r in data["projects"]], ["STRUCTURE_ONLY", "STRUCTURE_ONLY"])
        self.write("plan-one.json", w.template("plan-one", "First planning scope"))
        self.write("plan-two.json", w.template("plan-two", "Second planning scope"))
        result = subprocess.run([sys.executable, str(SCRIPT), "batch", str(self.root / "plan-one.json"), str(self.root / "plan-two.json"), "--stage", "plan"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["status"], "PLANNING_PARTIAL")

    def test_mechanism_to_event_reverse_link_must_also_agree(self):
        self.p["mechanisms"][0]["event_ids"].append("E2")
        self.assertIn("CHAIN_MISMATCH", self.errors("analysis"))

    def test_creative_mechanism_can_support_addition_without_fake_reference(self):
        # Context references need not force an invented bridge to reuse the source's mechanism.
        bridge = self.add_original_bridge(context_event_ids=["E1"])
        self.p["mechanisms"].append(self.row("M3", basis="creative_hypothesis",
            creation_note="The original sources do not stage this overheard order; the new mechanism motivates a search instead of a coincidental discovery.",
            attraction="The bride gains a plausible lead while the audience fears the letter will be moved.",
            conditions=["The bride has reason to search but lacks a location."],
            failure_modes=["If she already knows the hiding place, the overheard clue adds no causal value."],
            evidence_ids=[], event_ids=[]))
        bridge["mechanism_ids"] = ["M3"]
        self.p["retention_assessment"]["comparison_fingerprint"] = w.comparison_fingerprint(self.p)
        self.assertEqual(self.errors("design"), set())
        self.p["mechanisms"][-1]["creation_note"] = ""
        self.assertIn("EMPTY_OR_PLACEHOLDER", self.errors("design"))
        # Marking source research as invented cannot replace the original-event analysis.
        self.p["mechanisms"][0].update(basis="creative_hypothesis", creation_note="An explicitly invented alternative to the source mechanism.")
        self.assertIn("EVENT_REFERENCE_MECHANISM", self.errors("analysis"))

    def test_other_functions_cannot_mask_an_unresolved_key(self):
        self.p["substantive_points"] = [point for point in self.p["substantive_points"] if point["stage"] != "design"] + [
            {"id": "group-P" + str(i), "stage": "design", "function_id": "opening" if i < 9 else "letter-payoff",
             "question": "Concrete grouped continuity question " + str(i), "blocking": i == 0} for i in range(10)]
        r = self.create_review(kind="independent_consensus", stage="design")
        discussion = w.read_json(self.root / "reviews/RV1-discussion.json")
        discussion["points"][-1]["b"] = "disagree"
        discussion["points"][-1]["function_id"] = "opening"  # Discussion cannot redefine the frozen group.
        self.write("reviews/grouped-discussion.json", discussion)
        body = w.read_json(self.root / r["path"])
        body["id"] = "RV-grouped"
        body["discussion"]["path"] = "reviews/grouped-discussion.json"
        self.write("reviews/RV-grouped.json", body)
        with self.assertRaisesRegex(ValueError, "CONSENSUS_KEY_UNRESOLVED.*letter-payoff"):
            w.register_review(self.p, self.path, "reviews/RV-grouped.json")
        self.p["substantive_points"][-1]["function_id"] = "opening"
        self.assertIn("CONSENSUS_DENOMINATOR", self.review_errors(r))

    def test_function_ids_are_required_stable_identifiers(self):
        self.p["substantive_points"][0]["function_id"] = ""
        self.assertIn("FUNCTION_ID", self.errors("analysis"))

    def test_batch_failing_project_and_duplicate_ids_cannot_be_averaged(self):
        second = self.root / "second.json"
        second.write_text(json.dumps(w.template("drama-two", "Still planning")), encoding="utf-8")
        result = subprocess.run([sys.executable, str(SCRIPT), "batch", str(self.path), str(second), "--stage", "design"], capture_output=True, text=True, encoding="utf-8")
        data = json.loads(result.stdout)
        self.assertEqual(result.returncode, 1)
        self.assertEqual([r["status"] for r in data["projects"]], ["STRUCTURE_ONLY", "FAIL"])


if __name__ == "__main__":
    unittest.main()
