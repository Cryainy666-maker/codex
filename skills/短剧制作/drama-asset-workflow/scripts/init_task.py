"""Create external drama-flow records from actual user files; never invent media."""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from flow_core import PROTOCOL, file_ref


def initialize(out, project_id, task_kind, episodes, decision, sources, language="", setting="", trial_use=False, workflow_intake=None):
    out = Path(out).resolve()
    package = Path(__file__).resolve().parent.parent
    if (package / "SKILL.md").exists() and (out == package or package in out.parents):
        raise ValueError("Task output must be outside the read-only skill package")
    if out.exists():
        raise FileExistsError("Choose a new task directory; existing records are not overwritten")
    if not project_id or not episodes or len(episodes) != len(set(episodes)):
        raise ValueError("project ID and unique episode IDs required")
    d = Path(decision).resolve()
    if not d.is_file():
        raise FileNotFoundError(d)
    input_sources = []
    for sid, path in sources:
        if not sid or sid in {s["id"] for s in input_sources}:
            raise ValueError("Source IDs must be unique")
        path = Path(path).resolve()
        kind = "video" if path.suffix.lower() in {".mp4", ".mov", ".mkv"} else "document"
        input_sources.append({"id": sid, "kind": kind, **file_ref(path, out / "project.json")})
    if not input_sources:
        raise ValueError("At least one actual input file is required")
    intake_ref = file_ref(Path(workflow_intake).resolve(), out / "project.json") if workflow_intake else None
    resources = {"protocol": PROTOCOL, "project_id": project_id, "revision": "1", "items": []}
    batch = {"protocol": PROTOCOL, "project_id": project_id, "revision": "1", "target_episodes": episodes,
             "segments_frozen": False, "segments": [], "tasks": []}
    out.mkdir(parents=True)
    for name, value in [("resources.json", resources), ("batch.json", batch)]:
        (out / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    project = {"protocol": PROTOCOL, "project_id": project_id, "task_kind": task_kind,
               "decision": file_ref(d, out / "project.json"), "sources": input_sources,
               "source_priority": [s["id"] for s in input_sources], "target_episodes": episodes,
               "language": language, "setting": setting, "settings": {},
               "permissions": ["trial_use"] if trial_use else [],
               "resources": file_ref(out / "resources.json", out / "project.json"),
               "batch": file_ref(out / "batch.json", out / "project.json")}
    if intake_ref:
        project["workflow_intake"] = intake_ref
    (out / "project.json").write_text(json.dumps(project, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"status": "INITIALIZED_NOT_PRODUCTION_READY", "project": str(out / "project.json"),
            "notes": ["Verify source priority against the actual decision", "Analyze story before freezing segments", "Empty resources do not mean assets are unnecessary"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True)
    p.add_argument("--project-id", required=True)
    p.add_argument("--task-kind", choices=["original", "remake"], default="remake")
    p.add_argument("--episode", action="append", required=True)
    p.add_argument("--decision", required=True)
    p.add_argument("--source", action="append", required=True, help="source_id=actual_file_path; repeat in reviewed priority order")
    p.add_argument("--language", default="")
    p.add_argument("--setting", default="")
    p.add_argument("--workflow-intake", help="Existing unified intake record; initialization does not authorize creation")
    p.add_argument("--trial-use", action="store_true", help="Record an already authorized trial; does not grant authorization")
    a = p.parse_args()
    try:
        sources = [x.split("=", 1) for x in a.source]
        if any(len(x) != 2 for x in sources):
            raise ValueError("--source requires source_id=path")
        r = initialize(a.out, a.project_id, a.task_kind, a.episode, a.decision, sources, a.language, a.setting, a.trial_use, a.workflow_intake)
    except (ValueError, OSError) as e:
        r = {"status": "BLOCKED", "error": str(e)}
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 2 if r["status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
