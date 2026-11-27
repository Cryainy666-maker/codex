#!/usr/bin/env python3
"""Build a small synthetic TEXT-ONLY test project; never a production acceptance record."""
import argparse
import copy
import json
import shutil
import sys
from pathlib import Path

from test_adaptation_workflow import WorkflowTests, w


def build_demo(destination, stage="delivery"):
    """Return staged checks for fictional evidence and scripted test-only reviews."""
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError("Refusing to overwrite existing demo destination: " + str(destination))
    fixture = WorkflowTests()
    fixture.setUp()
    try:
        fixture.p["title"] = "SYNTHETIC TEST FIXTURE - inherited ring and concealed letter"
        fixture.p["test_fixture"] = True
        full = copy.deepcopy(fixture.p)
        progress = []
        fixture.p = w.template("drama-one", full["title"])
        # This synthetic example exercises the existing pre-skit project contract.
        fixture.p.pop("opening_skit", None)
        fixture.p.pop("created_with_skill_version", None)
        fixture.p["test_fixture"] = True
        fixture.save()
        progress.append(w.check(fixture.p, fixture.path, "plan"))
        for current in ("analysis", "design", "draft"):
            if w.STAGES.index(current) > w.STAGES.index(stage):
                break
            if current == "analysis":
                for key in ("scope", "sources", "evidence", "original_events", "mechanisms", "novel_resources", "substantive_points"):
                    fixture.p[key] = copy.deepcopy(full[key])
            elif current == "design":
                for key in ("adaptations", "design", "retention_assessment", "character_interview"):
                    fixture.p[key] = copy.deepcopy(full[key])
            else:
                fixture.p["outputs"] = copy.deepcopy(full["outputs"])
                fixture.p["delivery_contract"] = copy.deepcopy(full["delivery_contract"])
            fixture.save()
            # Record synthetic test reviews for this stage. These do not substitute
            # for two actual independent judgments in a real adaptation project.
            for kind in ("process_before", "process_after", "independent_consensus"):
                fixture.create_review(stage=current, kind=kind, rid="TEST-ONLY-" + current + "-" + kind)
            progress.append(w.check(fixture.p, fixture.path, current))
        if stage == "delivery":
            fixture.create_review(stage="delivery", kind="final_check", rid="TEST-ONLY-final")
            progress.append(w.check(fixture.p, fixture.path, "delivery"))
        shutil.copytree(fixture.root, destination)
        return {"test_fixture": True, "scope": "synthetic text-only script test",
                "warning": "Invented source snippets and scripted review records exercise the program only; no real video, independent reasoning or creative acceptance is claimed.",
                "project_file": str(destination / "project.json"), "progress": progress}
    finally:
        fixture.tearDown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="New directory; existing paths are rejected")
    parser.add_argument("--stage", choices=w.STAGES, default="delivery")
    args = parser.parse_args()
    try:
        result = build_demo(args.out, args.stage)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if any(item["status"] == "FAIL" for item in result["progress"]) else 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
