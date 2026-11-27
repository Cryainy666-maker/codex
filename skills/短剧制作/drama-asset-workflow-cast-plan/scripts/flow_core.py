"""drama-flow/1: task records, not a media-quality or authorization engine.

Only the standard library is used. Asset 2.1 adds an explicit asset-only
profile while retaining drama-flow/1. Professional rules stay in adapters.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
PROTOCOL = "drama-flow/1"
CORE_VERSION = "1.5.0"
KINDS = {"character", "animal", "scene", "prop", "group", "audio"}
SELECTIONS = {"candidate", "adopted", "hold", "rejected", "retained"}
MODES = {"plan", "trial", "production"}


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def resolved_file(ref, base_json_path):
    if not isinstance(ref, dict) or not isinstance(ref.get("path"), str):
        raise ValueError("local reference requires path")
    p = Path(ref["path"])
    return (p if p.is_absolute() else Path(base_json_path).resolve().parent / p).resolve()


def file_ref(path, relative_to=None):
    p = Path(path).resolve()
    if relative_to is None:
        name = str(p)
    else:
        import os
        try:
            name = os.path.relpath(p, Path(relative_to).resolve().parent)
        except ValueError:  # Windows references on different drives
            name = str(p)
    return {"path": name, "sha256": sha256_file(p)}


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def _bundle(project_path):
    p = Path(project_path).resolve()
    project = read_json(p)
    rp = resolved_file(project["resources"], p)
    bp = resolved_file(project["batch"], p)
    return p, project, rp, read_json(rp), bp, read_json(bp)


def load_project(project_path):
    _, p, _, r, _, b = _bundle(project_path)
    return p, r, b


def _walk_refs(value, base, check, task_ids=None):
    if isinstance(value, dict):
        if "path" in value and "sha256" in value:
            check(value, base, task_ids)
        else:
            for v in value.values():
                _walk_refs(v, base, check, task_ids)
    elif isinstance(value, list):
        for v in value:
            _walk_refs(v, base, check, task_ids)


def _fingerprints(project_path, project, rp, resources, batch, verified_digests=None, only_task_id=None):
    items = {x["id"]: x for x in resources["items"]}
    sources = {x["id"]: x for x in project["sources"]}
    tasks = {x["id"]: x for x in batch["tasks"]}
    segments = {x["id"]: x for x in batch["segments"]}
    cache = {}
    digests = dict(verified_digests or {})

    def current_refs(value, base):
        if isinstance(value, dict):
            if "path" in value and "sha256" in value:
                try:
                    p = resolved_file(value, base)
                    key = str(p)
                    if key not in digests:
                        digests[key] = sha256_file(p)
                    return {"identity": key, "actual_sha256": digests[key]}
                except (OSError, ValueError):
                    return {"missing": value}
            return {k: current_refs(v, base) for k, v in value.items()}
        if isinstance(value, list):
            return [current_refs(v, base) for v in value]
        return value

    # Container hashes/revisions do not contaminate unrelated task records.
    config = {k: v for k, v in project.items()
              if k not in {"sources", "resources", "batch", "target_episodes"}}
    config = current_refs(config, project_path)

    def one(tid, trail=()):
        if tid in cache:
            return cache[tid]
        if tid in trail or tid not in tasks:
            return "INVALID_DEPENDENCY"
        t = tasks[tid]
        tc = {k: v for k, v in t.items() if k != "outputs"}
        # Output paths form the contract; actual output bytes are checked at
        # record/readback time, so adding a result hash does not invalidate it.
        tc["output_paths"] = [v.get("path") for v in t.get("outputs", [])]
        asset_context = None
        asset_source_ids = set()
        asset_resource_ids = set()
        if t.get('kind') == 'asset':
            intake = resources.get("asset_intake", {})
            required = set(t.get("requirement_ids", []))
            scoped_intake = {k:v for k,v in intake.items() if k not in ("conflicts", "pending_text_requirement_ids")}
            scoped_intake["conflicts"] = [c for c in intake.get("conflicts", []) if required.intersection(c.get("requirement_ids", []))]
            scoped_intake["pending_text_requirement_ids"] = [x for x in intake.get("pending_text_requirement_ids", []) if x in required]
            asset_context = {"baseline": current_refs(scoped_intake, rp),
                "requirements": [current_refs(r, rp) for r in resources.get("requirements", []) if r.get("id") in required],
                "visual_decisions": [current_refs(d, rp) for d in resources.get("visual_decisions", []) if required.intersection(d.get("requirement_ids", []))]}
            asset_source_ids.update(intake.get("source_ids", []))
            for requirement in resources.get("requirements", []):
                if requirement.get("id") in required:
                    asset_source_ids.update(requirement.get("source_ids", []))
                    plan = requirement.get("plan", {})
                    asset_resource_ids.update(x.get("resource_id") for x in plan.get("inputs", []) if isinstance(x, dict) and x.get("resource_id"))
                    asset_resource_ids.update(plan.get("identity_lock_resource_ids", []))
        payload = {
            "protocol": PROTOCOL, "core_version": CORE_VERSION, "config": config,
            "task": tc, "segment": segments.get(t.get("segment_id")), "asset_context": asset_context,
            "sources": [current_refs(sources.get(i, {"missing_source": i}), project_path)
                        for i in sorted(set(t["source_ids"]) | asset_source_ids)],
            "resources": [current_refs(items.get(i, {"missing_resource": i}), rp)
                          for i in sorted(set(t["resource_ids"]) | asset_resource_ids)],
            "dependencies": {d: one(d, trail + (tid,)) for d in t["depends_on"]},
        }
        cache[tid] = _hash(payload)
        return cache[tid]

    return {tid: one(tid) for tid in ([only_task_id] if only_task_id else tasks)}


def task_fingerprint(project_path, task_id):
    p, project, rp, resources, _, batch = _bundle(project_path)
    return _fingerprints(p, project, rp, resources, batch, only_task_id=task_id)[task_id]


def check_flow(project_path, mode="plan", task_kind=None, task_ids=None):
    report = {"protocol": PROTOCOL, "core_version": CORE_VERSION,
              "check_kind": "flow_core", "mode": mode, "project_id": None,
              "status": "BLOCKED", "errors": [], "warnings": [],
              "checked_inputs": [], "tasks": [], "task_fingerprints": {},
              "resource_bindings": {},
              "tool_inputs": [file_ref(__file__)],
              "quality_verified_by_tool": False}
    seen_files = {}

    def issue(code, message, task_ids=None, warning=False):
        item = {"code": code, "message": str(message)}
        if task_ids is not None:
            item["task_ids"] = sorted(set(task_ids))
        report["warnings" if warning else "errors"].append(item)

    def check_ref(ref, base, tids=None):
        if isinstance(ref, dict) and ref.get("remote"):
            r = ref["remote"]
            if not isinstance(r, dict) or not (r.get("uri") or r.get("native_id")) or not r.get("evidence"):
                issue("REMOTE_IDENTITY", "remote requires a real uri/native_id and evidence", tids)
                return None
            check_ref(r["evidence"], base, tids)
            issue("REMOTE_NOT_FETCHED", r.get("uri") or r.get("native_id"), tids, True)
            return None
        try:
            if not isinstance(ref, dict) or not re.fullmatch(r"[0-9a-fA-F]{64}", str(ref.get("sha256", ""))):
                raise ValueError("reference requires actual 64-hex sha256")
            p = resolved_file(ref, base)
            actual = seen_files.setdefault(str(p), sha256_file(p)) if str(p) not in seen_files else seen_files[str(p)]
            if actual.lower() != ref["sha256"].lower():
                issue("HASH_MISMATCH", p, tids)
            return actual
        except (OSError, ValueError, TypeError) as e:
            issue("FILE_REFERENCE", f"{ref}: {e}", tids)
            return None

    try:
        if mode not in MODES or task_kind not in {None, "asset", "prompt"}:
            raise ValueError("unknown mode or task kind")
        p, project, rp, resources, bp, batch = _bundle(project_path)
        from guards import dependency_scope
        selected=dependency_scope(batch,task_ids) if task_ids is not None else None
        report["project_id"] = project.get("project_id")
        for obj, fields, label in [
            (project, ("protocol", "project_id", "task_kind", "decision", "sources", "source_priority", "target_episodes", "language", "setting", "settings", "permissions", "resources", "batch"), "project"),
            (resources, ("protocol", "project_id", "revision", "items"), "resources"),
            (batch, ("protocol", "project_id", "revision", "target_episodes", "segments_frozen", "segments", "tasks"), "batch")]:
            if not isinstance(obj, dict):
                raise ValueError(label + " must be an object")
            for field in fields:
                if field not in obj:
                    issue("REQUIRED_FIELD", label + "." + field)
            if obj.get("protocol") != PROTOCOL:
                issue("UNKNOWN_PROTOCOL", label)
            if not obj.get("project_id") or obj.get("project_id") != project.get("project_id"):
                issue("PROJECT_MISMATCH", label)
        if report["errors"]:
            raise ValueError("required project/container fields invalid")
        if project["task_kind"] not in {"original", "remake"}:
            issue("TASK_KIND", project["task_kind"])
        if not isinstance(project["settings"], dict) or not isinstance(project["permissions"], list):
            raise ValueError("settings must be object; permissions must be list")
        targets = project["target_episodes"]
        if not isinstance(targets, list) or not targets or any(not isinstance(x, str) or not x for x in targets) or len(targets) != len(set(targets)):
            raise ValueError("target_episodes must contain unique nonempty strings")
        if batch["target_episodes"] != targets:
            issue("TARGET_SCOPE", "project and batch target_episodes differ")
        if not isinstance(batch["segments_frozen"], bool):
            issue("SEGMENT_FREEZE", "segments_frozen must be boolean")
        asset_only = project["settings"].get("workflow_focus") == "assets"
        if mode != "plan" and not asset_only and not batch["segments_frozen"]:
            issue("SEGMENT_FREEZE", "trial/production requires frozen segment list")
        for field in ("language", "setting"):
            if not project[field]:
                issue("CONFIG_PENDING", field, warning=(mode == "plan"))
        for obj, field in [(project, "sources"), (project, "source_priority"), (resources, "items"), (batch, "segments"), (batch, "tasks")]:
            if not isinstance(obj[field], list):
                raise ValueError(field + " must be a list")
        check_ref(file_ref(p), p)
        check_ref(file_ref(__file__), p)
        for ref in (project["decision"], project["resources"], project["batch"]):
            check_ref(ref, p)
        sources, items, segments, tasks = {}, {}, {}, {}

        def index(objects, target, label, required):
            for row in objects:
                if not isinstance(row, dict) or any(k not in row for k in required):
                    issue("ROW_FIELDS", label + ": " + str(row))
                    continue
                key = row.get("id")
                if not isinstance(key, str) or not key or key in target:
                    issue("DUPLICATE_ID", label + ": " + str(key))
                else:
                    target[key] = row

        index(project["sources"], sources, "source", ("id", "kind"))
        if not sources:
            issue("SOURCE_REQUIRED", "at least one real source is required")
        index(resources["items"], items, "resource", ("id", "entity_id", "state_id", "kind", "code", "version", "file", "selection", "usage", "reviews"))
        index(batch["segments"], segments, "segment", ("id", "episode", "source_ids", "resource_ids"))
        index(batch["tasks"], tasks, "task", ("id", "kind", "source_ids", "resource_ids", "depends_on", "stage", "outputs"))
        for row in list(tasks.values()) + list(segments.values()):
            for field in ("source_ids", "resource_ids"):
                if not isinstance(row[field], list) or any(not isinstance(x, str) for x in row[field]):
                    raise ValueError(field + " must be a list of IDs")
        for tid, t in tasks.items():
            if not isinstance(t["depends_on"], list) or not isinstance(t["outputs"], list):
                raise ValueError("task dependencies/outputs must be lists")
            if t["kind"] not in {"asset", "prompt"} or not t["stage"]:
                issue("TASK_FIELDS", tid, [tid])
            if t.get("episode") is not None and t["episode"] not in targets:
                issue("TASK_EPISODE", tid, [tid])
            if t.get("segment_id") and t["segment_id"] not in segments:
                issue("TASK_SEGMENT", tid, [tid])
            elif t.get("segment_id") and t.get("episode") != segments[t["segment_id"]]["episode"]:
                issue("TASK_SEGMENT_EPISODE", tid, [tid])
            for d in t["depends_on"]:
                if d not in tasks:
                    issue("UNKNOWN_DEPENDENCY", f"{tid}->{d}", [tid])
            for out in t["outputs"]:
                if not isinstance(out, dict) or not isinstance(out.get("path"), str):
                    issue("OUTPUT_REFERENCE", tid, [tid])
                elif "sha256" in out:
                    check_ref(out, bp, [tid])
        for sid, s in segments.items():
            if s["episode"] not in targets:
                issue("SEGMENT_EPISODE", sid)
            if batch["segments_frozen"] and not asset_only:
                owners = [t for t in tasks.values() if t["kind"] == "prompt" and t.get("segment_id") == sid]
                if len(owners) != 1:
                    issue("SEGMENT_TASK_COVERAGE", f"{sid}: {len(owners)} prompt tasks")
        if asset_only and any(t.get("kind") == "prompt" for t in tasks.values()):
            issue("ASSET_ONLY_HAS_PROMPT_TASK", "Switch to the joint workflow before adding prompt tasks")
        if batch["segments_frozen"] and not asset_only:
            for ep in targets:
                if not any(s["episode"] == ep for s in segments.values()):
                    issue("EPISODE_COVERAGE", ep)
        for field in ("source_priority",):
            ids = project[field]
            if any(x not in sources for x in ids) or len(ids) != len(set(ids)) or set(ids) != set(sources):
                issue("SOURCE_PRIORITY", "must order all declared source IDs exactly once")
        for label, rows in (("task", tasks), ("segment", segments)):
            for key, row in rows.items():
                tids = [key] if label == "task" else [t["id"] for t in tasks.values() if t.get("segment_id") == key]
                for field, known in (("source_ids", sources), ("resource_ids", items)):
                    if any(x not in known for x in row[field]) or len(row[field]) != len(set(row[field])):
                        issue("UNKNOWN_REFERENCE", f"{label} {key}.{field}", tids)
                if label == "task" and row.get("segment_id") in segments:
                    seg = segments[row["segment_id"]]
                    if not set(seg["source_ids"]).issubset(row["source_ids"]) or not set(seg["resource_ids"]).issubset(row["resource_ids"]):
                        issue("TASK_SEGMENT_INPUTS", key, tids)
        colors = {}
        def visit(tid):
            if colors.get(tid) == 1:
                issue("DEPENDENCY_CYCLE", tid, [tid])
                return
            if tid not in tasks or colors.get(tid) == 2:
                return
            colors[tid] = 1
            for dep in tasks[tid]["depends_on"]:
                visit(dep)
            colors[tid] = 2
        for tid in tasks:
            visit(tid)
        active_tasks = [t for t in tasks.values() if (task_kind is None or t["kind"] == task_kind) and (selected is None or t["id"] in selected)]
        for sid, source in sources.items():
            tids = [t["id"] for t in tasks.values() if sid in t["source_ids"]]
            check_ref(source, p, tids)
            if source.get('kind')=='document' and (selected is None or selected.intersection(tids)):
                try:
                    from media_check import validate_document
                    validate_document(resolved_file(source,p))
                except Exception as exc:issue('SOURCE_DOCUMENT_INVALID',str(exc),tids)
        active_codes, content_codes = {}, {}
        # Inputs are actual task use too. Keep the declared output contract
        # unchanged while attaching resource/review errors to their consumers.
        planned_usage={}
        for task in active_tasks:
            if task.get('kind')!='asset':continue
            required=set(task.get('requirement_ids',[]))
            for requirement in resources.get('requirements',[]):
                if not isinstance(requirement,dict) or requirement.get('id') not in required:continue
                plan=requirement.get('plan',{})
                if not isinstance(plan,dict):continue
                for row in plan.get('inputs',[]) if isinstance(plan.get('inputs',[]),list) else []:
                    mid=row.get('resource_id') if isinstance(row,dict) else None
                    if isinstance(mid,str):planned_usage.setdefault(mid,set()).add(task['id'])
                for mid in plan.get('identity_lock_resource_ids',[]) if isinstance(plan.get('identity_lock_resource_ids',[]),list) else []:
                    if isinstance(mid,str):planned_usage.setdefault(mid,set()).add(task['id'])
        for rid, r in items.items():
            tids = sorted({t['id'] for t in active_tasks if rid in t['resource_ids']}|planned_usage.get(rid,set()))
            if r["kind"] not in KINDS or r["selection"] not in SELECTIONS or not r["version"]:
                issue("RESOURCE_FIELDS", rid, tids)
            if not isinstance(r["code"], str) or not r["code"] or re.search(r"\s", r["code"]):
                issue("RESOURCE_CODE", rid, tids)
            if not isinstance(r["usage"], list) or not isinstance(r["reviews"], dict):
                raise ValueError("resource usage/reviews types")
            if any(u not in segments and u not in {"episode:" + x for x in targets} for u in r["usage"]):
                issue("RESOURCE_SCOPE", rid, tids)
            for t in active_tasks:
                if rid in t["resource_ids"] and t["kind"] == "prompt" and t.get("segment_id") not in r["usage"] and "episode:" + str(t.get("episode")) not in r["usage"]:
                    issue("RESOURCE_NOT_IN_TASK_SCOPE", rid, [t["id"]])
            actual = check_ref(r["file"], rp, tids) if r["file"] is not None else None
            if isinstance(r["file"], dict) and r["file"].get("remote") and tids and mode != "plan":
                issue("REMOTE_MEDIA_PENDING", f"{rid}: referenced media bytes have not been retrieved/verified", tids)
            if r["selection"] != "retained" and actual:
                prev = active_codes.setdefault(r["code"], actual)
                if prev != actual:
                    issue("CODE_MULTIPLE_FILES", r["code"], tids)
                prev_code = content_codes.setdefault(actual, r["code"])
                if prev_code != r["code"]:
                    issue("FILE_MULTIPLE_CODES", rid, tids)
            _walk_refs(r.get("provenance", {}), rp, check_ref, tids)
            for role, review in r["reviews"].items():
                if not isinstance(review, dict) or review.get("status") not in {"pending", "pass", "fail", "not_applicable"}:
                    issue("REVIEW_STATUS", f"{rid}.{role}", tids)
                    continue
                if review["status"] == "pass":
                    if (not isinstance(review.get("reviewer"),str) or not review["reviewer"].strip() or not isinstance(review.get("scope"),str) or not review["scope"].strip() or
                            not re.fullmatch(r"[0-9a-f]{64}", str(actual)) or
                            review.get("subject_sha256") != actual):
                        issue("REVIEW_IDENTITY", f"{rid}.{role}", tids)
                    check_ref(review.get("evidence"), rp, tids)
                    try:
                        from guards import checked_evidence
                        checked_evidence(review.get('evidence'),rp)
                    except (OSError,ValueError,TypeError) as exc:issue('REVIEW_EVIDENCE_INVALID',str(exc),tids)
            if not tids:
                continue
            # Waivers also permit scoped same-character inputs, never a visual pass.
            visual_skip = False
            visual = r['reviews'].get('visual', {})
            if (mode in {'trial', 'production'} and isinstance(visual, dict) and
                    visual.get('status') == 'not_applicable' and visual.get('skip_authorized') is True):
                try:
                    from guards import visual_skip_refs
                    for evidence in visual_skip_refs(r, project, resources, batch, rp, actual):
                        check_ref(evidence, rp, tids)
                    visual_skip = True
                    issue('VISUAL_REVIEW_SKIPPED', rid + ': user-requested, not visually verified', tids, True)
                except (OSError, ValueError, TypeError, UnicodeError) as exc:
                    issue('VISUAL_SKIP_INVALID', str(exc), tids)
            if mode=='production' and r['kind']=='audio' and r.get('file'):
                try:
                    audio_path=resolved_file(r['file'],rp)
                    if audio_path.suffix.lower()=='.wav':
                        from media_check import inspect_wav
                        inspect_wav(audio_path)
                except (OSError,ValueError) as exc:
                    issue('AUDIO_CONTAINER_INVALID',str(exc),tids)
            if r["file"] is None:
                issue("RESOURCE_PENDING", rid, tids, mode == "plan")
            if mode == "trial":
                if r["selection"] == "candidate":
                    if r.get("trial_allowed") is not True or "trial_use" not in project["permissions"]:
                        issue("TRIAL_NOT_ALLOWED", rid, tids)
                    else:
                        issue("CANDIDATE_TRIAL", f"{rid}: not user adoption", tids, True)
                elif r["selection"] != "adopted":
                    issue("RESOURCE_NOT_USABLE", rid, tids)
                for role in ("technical", "auditory" if r["kind"] == "audio" else "visual"):
                    if role == 'visual' and visual_skip:
                        continue
                    if r["reviews"].get(role, {}).get("status") == "fail":
                        issue("REVIEW_FAILED", f"{rid}.{role}", tids)
                    elif r["reviews"].get(role, {}).get("status") != "pass":
                        issue("REVIEW_PENDING", f"{rid}.{role}", tids, True)
            elif mode == "production":
                if r["selection"] != "adopted":
                    issue("RESOURCE_NOT_ADOPTED", rid, tids)
                for role in ("technical", "auditory" if r["kind"] == "audio" else "visual"):
                    if role == 'visual' and visual_skip:
                        continue
                    if r["reviews"].get(role, {}).get("status") != "pass":
                        issue("REVIEW_REQUIRED", f"{rid}.{role}", tids)
        report["tasks"] = active_tasks
        report["resource_bindings"] = active_codes
        if not any(e["code"] in {"ROW_FIELDS", "DUPLICATE_ID", "UNKNOWN_REFERENCE", "DEPENDENCY_CYCLE"} for e in report["errors"]):
            report["task_fingerprints"] = _fingerprints(p, project, rp, resources, batch, verified_digests=seen_files)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        issue("INPUT_INVALID", str(e))
    report["checked_inputs"] = [{"path": p, "sha256": h} for p, h in sorted(seen_files.items())]
    if task_ids is not None:
        scope=locals().get('selected',set(task_ids))
        report['errors']=[x for x in report['errors'] if 'task_ids' not in x or set(x['task_ids']).intersection(scope)]
    report["status"] = "BLOCKED" if report["errors"] else "STRUCTURE_PASS"
    return report


def _rebase(value, source_json, target_json):
    if isinstance(value, dict):
        if "path" in value and "sha256" in value:
            result = copy.deepcopy(value)
            import os
            real = resolved_file(value, source_json)
            try:
                result["path"] = os.path.relpath(real, Path(target_json).resolve().parent)
            except ValueError:
                result["path"] = str(real)
            return result
        return {k: _rebase(v, source_json, target_json) for k, v in value.items()}
    if isinstance(value, list):
        return [_rebase(v, source_json, target_json) for v in value]
    return value


def _write(path, value, replace=False):
    p = Path(path).resolve()
    if p.exists() and not replace:
        raise FileExistsError(str(p))
    # Installed skill files remain immutable; task output lives elsewhere.
    package = Path(__file__).resolve().parent.parent
    if (package / "SKILL.md").exists() and (p == package or package in p.parents):
        raise ValueError("task output cannot modify skill package")
    p.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    tmp = p.with_name(p.name + ".tmp")
    with tmp.open("x", encoding="utf-8") as f:
        f.write(data)
    tmp.replace(p)


def export_handoff(project_path, out_path, mode="trial"):
    report = check_flow(project_path, mode)
    if report["status"] != "STRUCTURE_PASS":
        return report
    p, project, rp, resources, bp, batch = _bundle(project_path)
    if any(t.get('kind')=='asset' for t in batch['tasks']):
        from asset_flow import check_assets
        professional=check_assets(project_path,mode)
        if professional.get('errors'):
            return professional
        report=professional
    out = Path(out_path).resolve()
    handoff = {"protocol": PROTOCOL, "project_id": project["project_id"], "mode": mode,
               "project": _rebase(project, p, out),
               "resources": _rebase(resources, rp, out),
               "batch": _rebase(batch, bp, out),
               "report": report, "quality_verified_by_tool": False,
               "binding_verified_by_tool": False}
    manifest_path = Path(__file__).resolve().parents[1] / 'bundle-manifest.json'
    novel = project.get('settings', {}).get('novel_direct_profile') == '1'
    if manifest_path.is_file() or novel:
        manifest = read_json(manifest_path)
        handoff['producer'] = {'skill': manifest['package_name'], 'version': manifest['version'], 'interface': PROTOCOL}
        if novel:
            handoff['producer']['profile'] = 'novel-direct/1'
    _write(out, handoff)
    return {"status": "STRUCTURE_PASS", "output": file_ref(out), "mode": mode,
            "quality_verified_by_tool": False}


def record_result(project_path, state_path, task_id, report_ref):
    p = Path(project_path).resolve()
    rp = resolved_file(report_ref, p)
    if sha256_file(rp) != report_ref.get("sha256"):
        raise ValueError("result report hash mismatch")
    report = read_json(rp)
    pp, raw_project, resource_path, raw_resources, batch_path, raw_batch = _bundle(p)
    target_state=Path(state_path).resolve()
    forbidden={pp,resource_path,batch_path,rp}
    def collect_paths(value,base):
        if isinstance(value,dict):
            if isinstance(value.get('path'),str):forbidden.add(resolved_file(value,base))
            for v in value.values():collect_paths(v,base)
        elif isinstance(value,list):
            for v in value:collect_paths(v,base)
    for value,base in ((raw_project,pp),(raw_resources,resource_path),(raw_batch,batch_path),(report,rp)):
        collect_paths(value,base)
    for path in forbidden:
        if target_state==path or (target_state.exists() and path.exists() and target_state.samefile(path)):
            raise ValueError('State ledger must not overwrite an input, source, report, evidence or output (including aliases)')
    if target_state.exists():
        existing=read_json(target_state)
        if (not isinstance(existing,dict) or existing.get('state_kind')!='drama-flow-state' or
            state_schema_error(existing, {'project_id':existing.get('project_id')})):
            raise ValueError('Existing target is not a current state ledger; preserve it and choose a new state path')
    project, _, batch = load_project(p)
    current = task_fingerprint(p, task_id)
    task = next(t for t in batch["tasks"] if t["id"] == task_id)
    if (report.get("project_id") != project["project_id"] or
            report.get("status") != "STRUCTURE_PASS" or
            bool(report.get('errors')) or
            report.get("check_kind") != task["kind"] + "_flow" or
            task_id not in report.get("verified_task_ids", []) or
            report.get("stage") != task["stage"] or
            report.get("task_fingerprints", {}).get(task_id) != current):
        raise ValueError("report is not a current professional task result")
    current_check = check_flow(p, report.get("mode"), task_ids=[task_id])
    if current_check["status"] != "STRUCTURE_PASS":
        raise ValueError("current task inputs do not pass declared mode")
    inputs = report.get("checked_inputs", [])
    if not inputs or not all(sha256_file(resolved_file(x, rp)) == x.get("sha256") for x in inputs):
        raise ValueError("result inputs changed or absent")
    reported_inputs = {(str(resolved_file(x, rp)), x.get("sha256")) for x in inputs}
    required_inputs = {(x["path"], x["sha256"]) for x in current_check["checked_inputs"]}
    if not required_inputs.issubset(reported_inputs):
        raise ValueError("result omits required current input identities")
    tools = report.get("tool_inputs", [])
    if (not tools or not all(sha256_file(resolved_file(x, rp)) == x.get("sha256") for x in tools) or
            not {(str(resolved_file(x, rp)), x.get("sha256")) for x in tools}.issubset(reported_inputs)):
        raise ValueError("professional tool/rule inputs absent, stale or not checked")
    from guards import verify_tool_inputs
    verify_tool_inputs(tools,rp,report.get('check_kind'),report.get('stage'))
    if task['kind']=='asset':
        from asset_flow import check_assets
        professional=check_assets(p,report['mode'],task['stage'],task_id)
        if professional.get('errors') or task_id not in professional.get('verified_task_ids',[]):
            raise ValueError('Current professional adapter does not validate this task result')
        professional_inputs={(str(resolved_file(x,p)),x.get('sha256')) for x in professional.get('checked_inputs',[])}
        if not professional_inputs or not professional_inputs.issubset(reported_inputs):
            raise ValueError('Professional result omits required current professional input identities')
    outputs = report.get("outputs", [])
    if not outputs or not all(sha256_file(resolved_file(x, rp)) == x.get("sha256") for x in outputs):
        raise ValueError("result outputs changed or absent")
    expected = {str(resolved_file(x, _bundle(p)[4])) for x in task["outputs"]}
    actual = {str(resolved_file(x, rp)) for x in outputs}
    if not expected or expected != actual:
        raise ValueError("task output contract differs from report")
    state = read_json(state_path) if Path(state_path).exists() else {"protocol": PROTOCOL, "project_id": project["project_id"], "records": {},"state_kind":"drama-flow-state","schema_version":1}
    if state.get("protocol") != PROTOCOL or state.get("project_id") != project["project_id"]:
        raise ValueError("state belongs to another project/protocol")
    for code, digest in current_check["resource_bindings"].items():
        old = state.get("known_bindings", {}).get(code)
        if old and old != digest:
            raise ValueError("known code cannot silently change bytes; register new code: " + code)
    state.setdefault("known_bindings", {}).update(current_check["resource_bindings"])
    state["records"][task_id] = {"report": file_ref(rp, state_path), "fingerprint": current,
                                 "mode": report["mode"], "stage": report["stage"]}
    _write(state_path, state, replace=True)
    return status(p, state_path)


def state_schema_error(state, project):
    """Validate before dereferencing; unmarked legacy ledgers are read-only compatible."""
    if not isinstance(state, dict):return 'state must be an object'
    if state.get('protocol') != PROTOCOL or state.get('project_id') != project['project_id']:
        return 'state project/protocol mismatch'
    marked = 'state_kind' in state or 'schema_version' in state
    if marked and (state.get('state_kind') != 'drama-flow-state' or
                   type(state.get('schema_version')) is not int or state['schema_version'] != 1):
        return 'explicit state kind/schema must identify the current ledger'
    if not isinstance(state.get('records'), dict):return 'state records must be an object'
    if not isinstance(state.get('known_bindings', {}), dict):return 'state known_bindings must be an object'
    if any(not isinstance(k, str) or not isinstance(v, str) for k, v in state.get('known_bindings', {}).items()):
        return 'state known_bindings must map codes to string digests'
    for key, rec in state['records'].items():
        if not isinstance(key, str) or not isinstance(rec, dict):return 'each state record must be an object'
        ref = rec.get('report')
        if (not isinstance(ref, dict) or not isinstance(ref.get('path'), str) or not ref['path'].strip() or
            not isinstance(ref.get('sha256'), str) or len(ref['sha256']) != 64 or
            any(c not in '0123456789abcdef' for c in ref['sha256'])):
            return 'state report reference must have a path and SHA256'
        if not all(isinstance(rec.get(k), str) and rec[k] for k in ('fingerprint', 'mode', 'stage')):
            return 'state record needs fingerprint/mode/stage strings'
    return None


def status(project_path, state_path):
    report = check_flow(project_path, "plan")
    project, _, batch = load_project(project_path)
    try:
        state = read_json(state_path) if Path(state_path).exists() else {"protocol": PROTOCOL, "project_id": project["project_id"], "records": {}}
    except (OSError, UnicodeError, ValueError) as exc:
        invalid = 'state ledger cannot be read as UTF-8 JSON: ' + str(exc)
    else:
        invalid = state_schema_error(state, project)
    if invalid:
        return {'status': 'BLOCKED', 'errors': [{'code': 'STATE_SCHEMA_INVALID', 'message': invalid}],
                'quality_verified_by_tool': False}
    result = {}
    changed_codes = {code for code, digest in report["resource_bindings"].items()
                     if state.get("known_bindings", {}).get(code) not in {None, digest}}
    _, current_resources, _ = load_project(project_path)
    changed_resources = {r["id"] for r in current_resources["items"] if r["code"] in changed_codes}
    for t in batch["tasks"]:
        tid = t["id"]
        errors = [e for e in report["errors"] if "task_ids" not in e or tid in e["task_ids"]]
        if changed_resources.intersection(t["resource_ids"]):
            errors.append({"code": "HISTORICAL_CODE_REBOUND", "message": "new image requires new code; retain previous entry", "task_ids": [tid]})
        rec = state.get("records", {}).get(tid)
        item = {"status": "todo", "stage": t["stage"]}
        if errors:
            item = {"status": "blocked", "issues": errors}
        elif rec:
            try:
                rp = resolved_file(rec["report"], state_path)
                r = read_json(rp)
                if not isinstance(r, dict):raise ValueError('result report must be an object')
                tools = r.get("tool_inputs", [])
                checked = r.get("checked_inputs", [])
                from guards import verify_tool_inputs
                verify_tool_inputs(tools,rp,r.get('check_kind'),r.get('stage'))
                if not isinstance(checked,list) or not checked:
                    raise ValueError('Professional report requires its checked input identities')
                fresh = (sha256_file(rp) == rec["report"]["sha256"] and
                         r.get("project_id") == project["project_id"] and
                         r.get('check_kind')==t['kind']+'_flow' and r.get('stage')==t['stage'] and
                         r.get('status')=='STRUCTURE_PASS' and not r.get('errors') and
                         r.get('mode')==rec['mode'] and r.get('stage')==rec['stage'] and
                         tid in r.get('verified_task_ids',[]) and bool(r.get('outputs')) and
                         r.get("task_fingerprints", {}).get(tid) == report["task_fingerprints"].get(tid) == rec["fingerprint"] and
                         all(sha256_file(resolved_file(x, rp)) == x["sha256"] for x in r.get("outputs", [])) and
                         all(sha256_file(resolved_file(x, rp)) == x["sha256"] for x in checked) and
                         bool(tools) and all(sha256_file(resolved_file(x, rp)) == x["sha256"] for x in tools))
                item = {"status": "current" if fresh else "stale", "mode": rec["mode"], "stage": rec["stage"]}
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                item = {"status": "stale", "reason": "result report/output unavailable or changed"}
        result[tid] = item
    # Propagate invalidated/missing actual dependencies without losing history.
    for _ in batch["tasks"]:
        changed = False
        for t in batch["tasks"]:
            bad = [d for d in t["depends_on"] if result.get(d, {}).get("status") != "current"]
            if bad and result[t["id"]]["status"] == "current":
                result[t["id"]] = {"status": "stale", "reason": "dependency not current", "dependencies": bad}
                changed = True
        if not changed:
            break
    return {"protocol": PROTOCOL, "project_id": project["project_id"], "tasks": result,
            "quality_verified_by_tool": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "handoff", "status", "record"])
    parser.add_argument("--project", required=True)
    parser.add_argument("--mode", choices=sorted(MODES), default="plan")
    parser.add_argument("--task-kind", choices=["asset", "prompt"])
    parser.add_argument("--out")
    parser.add_argument("--state")
    parser.add_argument("--task")
    parser.add_argument("--report")
    args = parser.parse_args()
    try:
        if args.command == "check":
            result = check_flow(args.project, args.mode, args.task_kind)
        elif args.command == "handoff":
            result = export_handoff(args.project, args.out, args.mode)
        elif args.command == "status":
            result = status(args.project, args.state)
        else:
            result = record_result(args.project, args.state, args.task, file_ref(args.report))
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as e:
        result = {"status": "BLOCKED", "errors": [{"code": "COMMAND_FAILED", "message": str(e)}], "quality_verified_by_tool": False}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if result.get("status") == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
