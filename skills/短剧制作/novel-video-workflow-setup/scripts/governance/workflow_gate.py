#!/usr/bin/env python3
"""Read-only release checks plus append-only evidence logs for authorized workflows.

This validates records, sources, and versions. It cannot replace actual reading,
professional review, media inspection, user acceptance, or host permission checks.
"""
import argparse
import hashlib
import json
import os
import re
import rule_reader
from datetime import datetime, timezone
from pathlib import Path


PHASES = ("first", "second", "general")
STATUSES = {"PASS", "NEEDS_FIX", "NOT_VERIFIED", "NA"}
# A number plus a unit in the quoted rule text.  Used only to decide which
# requirements need a stated reason when they are declared as human-judged.
QUANTIFIED_QUOTE = (r"(?:(?<![\d.])\d+(?:\.\d+)?|"
                    r"(?<![零〇一二三四五六七八九十百千两点上下一第任每逐同这那前后])"
                    r"[零〇一二三四五六七八九十百千两点]+)\s*"
                    r"(?:秒|(?:个)?镜(?:头)?|[dD][bB]|seconds?\b|secs?\b|shots?\b)")
TASK_TIERS = {"formal", "lite"}
STATUS_MANIFEST = Path(__file__).with_name('machine_pass_statuses.json')


def load_machine_pass_statuses(path=STATUS_MANIFEST):
    """Allowed machine success labels, declared in a file instead of code.

    The labels are still observed from the scoped working-tree inventory rather
    than designed, so they drift with the field.  Keeping them in a manifest
    means a new label is a data change, not a code change, and every label
    carries its own provenance.  A missing or malformed manifest fails closed.
    """
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    statuses = data.get('statuses')
    if data.get('schema_version') != 1 or not isinstance(statuses, list) or not statuses:
        raise ValueError('MACHINE_PASS_STATUS_MANIFEST_INVALID')
    if not all(isinstance(item, str) and item.strip() for item in statuses):
        raise ValueError('MACHINE_PASS_STATUS_MANIFEST_INVALID')
    if len(statuses) != len(set(statuses)):
        raise ValueError('MACHINE_PASS_STATUS_MANIFEST_DUPLICATE')
    return frozenset(statuses)


MACHINE_PASS_STATUSES = load_machine_pass_statuses()


def now():
    return datetime.now(timezone.utc).isoformat()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def append(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False) + "\n")


def validate_contract(contract):
    if contract.get("schema_version") != 1 or not contract.get("task_id") or not contract.get("scope"):
        raise ValueError("CONTRACT_ID_OR_SCOPE_MISSING")
    for group in ("rules", "workflows", "requirements"):
        rows = contract.get(group, [])
        ids = [row.get("id") for row in rows]
        if not rows or not all(ids) or len(ids) != len(set(ids)):
            raise ValueError("EMPTY_OR_DUPLICATE_IDS:" + group)
    rules = {row["id"] for row in contract["rules"]}
    flows = {row["id"] for row in contract["workflows"]}
    for rule in contract["rules"]:
        if not rule.get("path"):
            raise ValueError("RULE_SOURCE_PATH_MISSING:" + rule["id"])
        # authority / scope 曾经是必填，但清单里 55/55 全空、正文 front-matter 里偶有，
        # 三处口径相反。合同强制填写只会逼人编一个值再被工具当成真的——故改为
        # "如填则须非空"：写了就当契约用，不写就不作数。
        for optional in ("authority", "scope"):
            value = rule.get(optional)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError("RULE_%s_EMPTY_IF_PRESENT:%s" % (optional.upper(), rule["id"]))
    for req in contract["requirements"]:
        if req.get("source_rule") not in rules or not req.get("source_quote") or not req.get("target") or not req.get("verification"):
            raise ValueError("REQUIREMENT_MAPPING_MISSING:" + req["id"])
        if not req.get("workflows") or set(req["workflows"]) - flows:
            raise ValueError("REQUIREMENT_WORKFLOW_MISMATCH:" + req["id"])
        if req.get("check_type") not in {"machine", "manual"}:
            raise ValueError("REQUIREMENT_CHECK_TYPE_REQUIRED:" + req["id"])
        match = re.search(QUANTIFIED_QUOTE, req["source_quote"], re.I)
        if match and req["check_type"] != "machine":
            # A quoted number does not decide whether a requirement is machine
            # checkable; that is a reading judgement.  Keep the default
            # expectation (machine report) but let the author state why it is
            # human-judged.  The reason must quote the very quantity being
            # judged, so a throwaway sentence is not enough.
            reason = req.get("manual_quantified_reason")
            if not isinstance(reason, str) or len(reason.strip()) < 20:
                raise ValueError("QUANTIFIED_REQUIREMENT_NEEDS_MACHINE_OR_STATED_REASON:" + req["id"])
            token = match.group(0).strip()
            if token and token not in reason:
                raise ValueError("MANUAL_QUANTIFIED_REASON_MUST_QUOTE_THE_QUANTITY:" + req["id"])
        spec = req.get("machine_report")
        if req["check_type"] == "machine":
            spec = spec or {}
            if not spec.get("path") or not spec.get("pass_status"):
                raise ValueError("MACHINE_REPORT_DECLARATION_REQUIRED:" + req["id"])
            if not isinstance(spec.get("pass_status"), str) or spec["pass_status"] not in MACHINE_PASS_STATUSES:
                raise ValueError("MACHINE_PASS_STATUS_NOT_ALLOWLISTED:" + req["id"])
        elif spec is not None:
            raise ValueError("MANUAL_REQUIREMENT_CANNOT_DECLARE_MACHINE_REPORT:" + req["id"])
    for flow in contract["workflows"]:
        if not flow.get("inputs") or not flow.get("outputs") or not any(flow["id"] in row["workflows"] for row in contract["requirements"]):
            raise ValueError("WORKFLOW_INPUT_OUTPUT_OR_REQUIREMENTS_MISSING:" + flow["id"])
        first_timing = flow.get("first_check_timing", "before_work")
        if first_timing not in {"before_work", "after_draft"}:
            raise ValueError("FIRST_CHECK_TIMING_INVALID:" + flow["id"])
        if first_timing == "after_draft":
            source_requirement = flow.get("source_requirement")
            if source_requirement not in {row["id"] for row in contract["requirements"] if flow["id"] in row["workflows"]}:
                raise ValueError("AFTER_DRAFT_SOURCE_REQUIREMENT_REQUIRED:" + flow["id"])
        if set(flow.get("depends_on", [])) - flows or flow["id"] in flow.get("depends_on", []):
            raise ValueError("WORKFLOW_DEPENDENCY_INVALID:" + flow["id"])
    graph = {row["id"]: row.get("depends_on", []) for row in contract["workflows"]}
    def visit(node, trail):
        if node in trail:
            raise ValueError("WORKFLOW_DEPENDENCY_CYCLE:" + node)
        for parent in graph[node]:
            visit(parent, trail | {node})
    for node in graph:
        visit(node, set())
    if not contract.get("authorized_actions") or not isinstance(contract.get("paused_actions", []), list):
        raise ValueError("ACTION_SCOPE_MISSING")
    tier = contract.get("tier", "formal")
    if tier not in TASK_TIERS:
        raise ValueError("TASK_TIER_INVALID:" + str(tier))
    if tier == "lite":
        # Replace a prose judgement with a two-question decision the contract
        # has to answer explicitly.  A lite task may not produce a user-visible
        # deliverable, may not touch something already in flight, and may never
        # hold the delivery action, so it cannot be used to skip checks on work
        # that reaches the user.
        if contract.get("produces_user_visible_output") is not False:
            raise ValueError("LITE_TIER_REQUIRES_NO_USER_VISIBLE_OUTPUT")
        if contract.get("modifies_in_flight_object") is not False:
            raise ValueError("LITE_TIER_REQUIRES_NO_IN_FLIGHT_OBJECT")
        if "deliver" in contract["authorized_actions"]:
            raise ValueError("LITE_TIER_CANNOT_AUTHORIZE_DELIVER")
    asset_errors = asset_input_errors(contract)
    if asset_errors:
        raise ValueError(';'.join(asset_errors))


def snapshot(paths):
    result = {}
    for path in paths:
        key = str(Path(path).resolve())
        if key not in result:
            result[key] = sha(path)
    return result


# Repeated checks inside one invocation re-read and re-hash the same rule tree
# many times.  The caches below are keyed by content identity (path plus
# mtime/size token, or explicit file digests), never by a bare path, and are
# cleared at the start of every CLI invocation.  A file whose bytes change
# without any change to mtime or size can still serve a stale entry; that
# limitation is documented rather than hidden.
_SHA_CACHE = {}
_READING_CONTEXT_CACHE = {}
_RULES_CACHE = {}


def reset_caches():
    _SHA_CACHE.clear()
    _READING_CONTEXT_CACHE.clear()
    _RULES_CACHE.clear()


def stamp(path):
    info = Path(path).stat()
    return (str(Path(path).resolve()), info.st_mtime_ns, info.st_size)


def cached_sha(path):
    token = stamp(path)
    digest = _SHA_CACHE.get(token)
    if digest is None:
        digest = sha(path)
        _SHA_CACHE[token] = digest
    return digest


def fresh(files):
    return bool(files) and all(Path(path).is_file() and sha(path) == digest for path, digest in files.items())


def asset_input_errors(contract):
    """Validate declared asset roles without requiring every task to use images."""
    manifest = contract.get('asset_inputs')
    if manifest is None:
        return []
    if not isinstance(manifest, dict):
        return ['ASSET_INPUT_MANIFEST_INVALID']
    sections = ('required_reference_ids', 'reference_requirement_ids', 'required_reference_bindings',
                'research_references', 'actual_generation_inputs', 'edit_sources')
    if any(section not in manifest for section in sections):
        return ['ASSET_INPUT_SECTIONS_REQUIRED']
    required_ids = manifest['required_reference_ids']
    requirement_ids = manifest['reference_requirement_ids']
    if not isinstance(required_ids, list) or not all(isinstance(x, str) and x.strip() for x in required_ids):
        return ['ASSET_REQUIRED_REFERENCE_IDS_INVALID']
    if len(required_ids) != len(set(required_ids)):
        return ['ASSET_REQUIRED_REFERENCE_IDS_DUPLICATE']
    if not isinstance(requirement_ids, list) or not all(isinstance(x, str) and x.strip() for x in requirement_ids):
        return ['ASSET_REFERENCE_REQUIREMENT_IDS_INVALID']
    if len(requirement_ids) != len(set(requirement_ids)):
        return ['ASSET_REFERENCE_REQUIREMENT_IDS_DUPLICATE']
    known_requirements = {row['id'] for row in contract.get('requirements', [])}
    if set(requirement_ids) - known_requirements:
        return ['ASSET_REFERENCE_REQUIREMENT_UNKNOWN']
    bindings = manifest['required_reference_bindings']
    if not isinstance(bindings, list):
        return ['ASSET_REFERENCE_BINDINGS_INVALID']
    bound_references, bound_requirements, seen_bindings = set(), set(), set()
    for binding in bindings:
        if not isinstance(binding, dict):
            return ['ASSET_REFERENCE_BINDING_INVALID']
        reference_id = binding.get('reference_id')
        requirement_id = binding.get('requirement_id')
        if (not isinstance(reference_id, str) or not reference_id.strip()
                or not isinstance(requirement_id, str) or not requirement_id.strip()):
            return ['ASSET_REFERENCE_BINDING_INVALID']
        pair = (reference_id, requirement_id)
        if pair in seen_bindings:
            return ['ASSET_REFERENCE_BINDING_DUPLICATE']
        seen_bindings.add(pair)
        bound_references.add(reference_id)
        bound_requirements.add(requirement_id)
    if bound_references != set(required_ids) or bound_requirements != set(requirement_ids):
        return ['ASSET_REFERENCE_BINDING_COVERAGE_MISMATCH']
    if bound_requirements - known_requirements:
        return ['ASSET_REFERENCE_BINDING_REQUIREMENT_UNKNOWN']
    if required_ids and not requirement_ids:
        return ['ASSET_REFERENCE_REQUIREMENT_LINK_REQUIRED']
    if requirement_ids and not required_ids:
        return ['ASSET_REFERENCE_ID_REQUIRED']

    problems = []
    by_section = {}
    identities = {}
    for section in ('research_references', 'actual_generation_inputs', 'edit_sources'):
        rows = manifest[section]
        if not isinstance(rows, list):
            return ['ASSET_INPUT_SECTION_INVALID:' + section]
        by_section[section] = rows
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                problems.append('ASSET_INPUT_ROW_INVALID:' + section)
                continue
            asset_id = row.get('id')
            path = row.get('path')
            digest = row.get('sha256')
            if not isinstance(asset_id, str) or not asset_id.strip() or not isinstance(path, str) or not path.strip() or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', digest):
                problems.append('ASSET_INPUT_ROW_INVALID:' + section)
                continue
            if section != 'actual_generation_inputs' and asset_id in seen:
                problems.append('ASSET_INPUT_ID_DUPLICATE:' + section + ':' + asset_id)
            seen.add(asset_id)
            if not isinstance(row.get('purpose'), str) or not row['purpose'].strip():
                problems.append('ASSET_INPUT_PURPOSE_REQUIRED:' + section + ':' + asset_id)
            resolved = str(Path(path).resolve())
            identity = (resolved, digest.lower())
            if asset_id in identities and identities[asset_id] != identity:
                problems.append('ASSET_IDENTITY_CHANGED:' + asset_id)
            identities[asset_id] = identity
            if not Path(path).is_absolute() or not Path(path).is_file():
                problems.append('ASSET_INPUT_FILE_MISSING:' + asset_id)
            elif sha(path) != digest.lower():
                problems.append('ASSET_INPUT_FILE_HASH_MISMATCH:' + asset_id)
            if section == 'actual_generation_inputs' and (not isinstance(row.get('invocation_id'), str) or not row['invocation_id'].strip()):
                problems.append('ASSET_INVOCATION_ID_REQUIRED:' + asset_id)

    research = {row.get('id'):row for row in by_section['research_references'] if isinstance(row, dict)}
    actual = {}
    for row in by_section['actual_generation_inputs']:
        if isinstance(row, dict):
            actual.setdefault(row.get('id'), []).append(row)
    for asset_id in required_ids:
        ref = research.get(asset_id)
        if ref is None:
            problems.append('ASSET_REQUIRED_REFERENCE_NOT_RESEARCHED:' + asset_id)
            continue
        calls = actual.get(asset_id, [])
        if not calls:
            problems.append('ASSET_REQUIRED_REFERENCE_NOT_IN_GENERATION_INPUTS:' + asset_id)
            continue
        matching = [row for row in calls if row.get('path') == ref.get('path') and str(row.get('sha256','')).lower() == str(ref.get('sha256','')).lower()]
        if not matching:
            problems.append('ASSET_REQUIRED_REFERENCE_BYTES_MISMATCH:' + asset_id)
            continue
        for row in matching:
            evidence = row.get('verification_evidence')
            if (not isinstance(evidence, dict) or not isinstance(evidence.get('path'), str) or not evidence['path'].strip()
                    or not isinstance(evidence.get('method'), str) or not evidence['method'].strip()
                    or not isinstance(evidence.get('sha256'), str) or not re.fullmatch(r'[0-9a-fA-F]{64}', evidence['sha256'])):
                problems.append('ASSET_REQUIRED_REFERENCE_INVOCATION_EVIDENCE_MISSING:' + asset_id)
                continue
            evidence_path = Path(evidence['path'])
            if not evidence_path.is_absolute() or not evidence_path.is_file():
                problems.append('ASSET_INVOCATION_EVIDENCE_FILE_MISSING:' + asset_id)
            elif sha(evidence_path) != evidence['sha256'].lower():
                problems.append('ASSET_INVOCATION_EVIDENCE_HASH_MISMATCH:' + asset_id)
    return list(dict.fromkeys(problems))


def reading_context(contract):
    spec = contract.get('reading_plan')
    cat_path = Path(spec['catalog']) if spec else rule_reader.DEFAULT_CATALOG
    if not cat_path.is_file():
        raise ValueError('READING_CATALOG_MISSING')
    try:
        token = (str(cat_path.resolve()), cached_sha(cat_path),
                 None if spec is None else str(Path(spec['plan']).resolve()),
                 None if spec is None else cached_sha(spec['plan']),
                 tuple(rule_reader.key(row['path']) for row in contract['rules']),
                 tuple(rule_reader.key(row['path']) for row in contract['rules']
                       if row.get('kind') == 'current_user_request'))
    except OSError:
        return _reading_context_uncached(contract, cat_path, spec)
    if token in _READING_CONTEXT_CACHE:
        return _READING_CONTEXT_CACHE[token]
    value = _reading_context_uncached(contract, cat_path, spec)
    _READING_CONTEXT_CACHE[token] = value
    return value


def _reading_context_uncached(contract, cat_path, spec):
    data = rule_reader.catalog(cat_path)
    registered = {rule_reader.key(e['path']) for e in data['entries']}
    declared = [r['path'] for r in contract['rules']]
    # Refuse closed sources before quoted rule text is read, even without a plan.
    for p in declared:
        if rule_reader.blocked(p, data): raise ValueError('HISTORY_CANNOT_BE_CURRENT_RULE:' + str(p))
    if spec is None:
        # The root is taken from the catalog, so a relocated or renamed install
        # behaves identically.  Entries must sit inside the declared root; a
        # mis-pointed root therefore cannot silently downgrade short-drama
        # paths into "unrelated task" and skip the reading requirement.
        scope_problems = rule_reader.scope_root_errors(cat_path, data)
        if scope_problems:
            raise ValueError(';'.join(scope_problems))
        short_root = rule_reader.declared_scope_root(data)
        if any(rule_reader.key(p) in registered or Path(p).resolve().is_relative_to(short_root) for p in declared):
            raise ValueError('CURRENT_RULE_READING_PLAN_REQUIRED')
        return None  # unrelated/synthetic workflows are not short-drama routes
    actual_inputs = {rule_reader.key(p) for flow in contract['workflows'] for p in flow['inputs']}
    user_sources = [r['path'] for r in contract['rules'] if r.get('kind') == 'current_user_request']
    if any(rule_reader.key(p) not in actual_inputs for p in user_sources):
        raise ValueError('CURRENT_USER_REQUEST_MUST_BE_DECLARED_INPUT')
    # This class records a direct current human instruction; the calling agent
    # still verifies its provenance. It cannot exempt a closed historic path.
    errors = rule_reader.validate_plan(cat_path, spec['plan'], declared, user_sources)
    if errors: raise ValueError(';'.join(errors))
    return {'catalog':str(cat_path.resolve()),'catalog_sha256':cached_sha(cat_path),
            'plan':str(Path(spec['plan']).resolve()),'plan_sha256':cached_sha(spec['plan'])}


def current_rules(contract):
    reading_context(contract)
    for rule in contract["rules"]:
        if not Path(rule["path"]).is_file():
            raise ValueError("RULE_FILE_MISSING:" + rule["id"])
    stamps = tuple(stamp(rule["path"]) for rule in contract["rules"])
    # The requirement set is part of the key: the same rule files judged under
    # different source quotes would otherwise reuse a result that never ran the
    # SOURCE_QUOTE_NOT_FOUND check for the new quotes.
    requirement_key = tuple((row.get("id"), row.get("source_rule"), row.get("source_quote"))
                            for row in contract["requirements"])
    cache_key = (stamps, requirement_key)
    cached = _RULES_CACHE.get(cache_key)
    if cached is not None:
        return dict(cached)
    result = {}
    for rule in contract["rules"]:
        path = Path(rule["path"])
        result[rule["id"]] = {"path": str(path.resolve()), "sha256": cached_sha(path)}
    for req in contract["requirements"]:
        rule = result[req["source_rule"]]
        if req["source_quote"] not in Path(rule["path"]).read_text(encoding="utf-8-sig"):
            raise ValueError("SOURCE_QUOTE_NOT_FOUND:" + req["id"])
    _RULES_CACHE[cache_key] = result
    return dict(result)


def task_state(contract, state):
    if state.get("task_id") != contract["task_id"]:
        raise ValueError("STATE_TASK_MISMATCH")


def needed(contract, phase, workflow):
    if phase == "general":
        return {row["id"] for row in contract["requirements"]}
    return {row["id"] for row in contract["requirements"] if workflow in row["workflows"]}


def record_key(phase, workflow):
    return "general" if phase == "general" else workflow + ":" + phase


def make_evidence(contract, state, phase, workflow):
    """生成证据骨架：结构由工具填好，人只补 status / observation / evidence。

    原来每次记录都要手写整份证据 JSON（phase、workflow、reviewer、method、
    attachments、items 全靠人重新组织一遍），这是"命令不复杂但写字复杂"的
    主要来源。这里**只做结构化，不做任何判断**：status 留空由人填，
    提交时仍按原规则校验，工具不代替人下结论。
    """
    if phase == "general":
        if workflow is not None:
            raise ValueError("GENERAL_RECORD_TAKES_NO_WORKFLOW")
    else:
        if workflow is None:
            raise ValueError("PHASE_RECORD_REQUIRES_WORKFLOW")
        if not any(row["id"] == workflow for row in contract["workflows"]):
            raise ValueError("WORKFLOW_UNKNOWN:" + str(workflow))
    key = record_key(phase, workflow)
    if key in state.get("checks", {}):
        raise ValueError("RECORD_ALREADY_EXISTS:" + key)
    flows = contract["workflows"] if phase == "general" else \
        [row for row in contract["workflows"] if row["id"] == workflow]
    existing_status = {}
    for stored in state.get("checks", {}).values():
        for item in stored.get("items", []):
            if item.get("status"):
                existing_status[item.get("requirement")] = item["status"]
    items = [{"requirement": row["id"],
              "status": existing_status.get(row["id"], ""),
              "observation": "", "evidence": ""}
             for row in contract["requirements"] if row["id"] in needed(contract, phase, workflow)]
    skeleton = {"phase": phase, "workflow": workflow, "reviewer": "", "method": "",
                "attachments": [path for flow in flows for path in flow["outputs"]],
                "items": items}
    if phase == "general":
        skeleton["workflow_coverage"] = [row["id"] for row in contract["workflows"]]
    skeleton["_fill_in"] = ["reviewer", "method", "items[].status", "items[].observation", "items[].evidence"]
    skeleton["_note"] = ("结构由 make-evidence 生成；上面 _fill_in 列出的字段需人工填写，"
                         "填完用 record 提交。工具只做结构化，不代替判断。")
    return skeleton


def current_professional_keys(contract):
    """Only first/second records required by the current contract are active."""
    return {
        record_key(phase, flow["id"])
        for flow in contract["workflows"]
        for phase in ("first", "second")
    }


def record_digest(value):
    plain = {key: item for key, item in value.items() if key != "record_sha256"}
    return hashlib.sha256(json.dumps(plain, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def scope_data(contract, phase, workflow, rules=None):
    reqs = [row for row in contract["requirements"] if row["id"] in needed(contract, phase, workflow)]
    rule_ids = {row["source_rule"] for row in reqs}
    available = current_rules(contract) if rules is None else rules
    rules = {key: value for key, value in available.items() if phase == "general" or key in rule_ids}
    flows = contract["workflows"] if phase == "general" else [row for row in contract["workflows"] if row["id"] == workflow]
    value = {"task_id": contract["task_id"], "scope": contract["scope"], "authorized_actions": contract["authorized_actions"], "paused_actions": contract.get("paused_actions", []), "workflows": flows, "requirements": reqs,
             "rule_sources": [row for row in contract["rules"] if phase == "general" or row["id"] in rule_ids],
             "reading_context": reading_context(contract),
             "received_correction": contract.get('received_correction', False),
             "learning_record": contract.get('learning_record')}
    digest = hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    return digest, rules


def machine_errors(contract, phase, workflow):
    problems = []
    for req in contract["requirements"]:
        spec = req.get("machine_report")
        if req.get("check_type") == "machine":
            if not spec or not spec.get("path") or not spec.get("pass_status"):
                problems.append("MACHINE_REPORT_DECLARATION_REQUIRED:" + req["id"])
                continue
            if not isinstance(spec.get("pass_status"), str) or spec["pass_status"] not in MACHINE_PASS_STATUSES:
                problems.append("MACHINE_PASS_STATUS_NOT_ALLOWLISTED:" + req["id"])
                continue
        elif spec is not None:
            problems.append("MANUAL_REQUIREMENT_CANNOT_DECLARE_MACHINE_REPORT:" + req["id"])
            continue
        if not spec or req["id"] not in needed(contract, phase, workflow) or phase not in spec.get("phases", ["second", "general"]):
            continue
        try:
            report = load(spec["path"])
            if report.get("status") != spec["pass_status"]:
                problems.append("MACHINE_CHECK_NOT_PASSED:" + req["id"])
            for kind in ("artifact", "tool"):
                if kind in spec and report.get(spec[kind + "_sha256_field"]) != sha(spec[kind]):
                    problems.append("MACHINE_CHECK_VERSION_STALE:" + req["id"] + ":" + kind)
            warnings = report.get("warnings", [])
            if warnings:
                try:
                    review = load(spec["warning_review"])
                    entries = review.get("items", [])
                    codes = [item.get("code") for item in entries]
                    if review.get("report_sha256") != sha(spec["path"]) or len(codes) != len(set(codes)) or set(codes) != set(warnings):
                        problems.append("MACHINE_WARNINGS_REVIEW_INCOMPLETE_OR_STALE:" + req["id"])
                    elif any(item.get("status") != "PASS" or not item.get("observation") or not Path(item.get("evidence", "")).is_file() for item in entries):
                        problems.append("MACHINE_WARNINGS_NOT_RESOLVED:" + req["id"])
                except (OSError, ValueError, KeyError, TypeError):
                    problems.append("MACHINE_WARNINGS_REVIEW_REQUIRED:" + req["id"])
        except (OSError, ValueError, KeyError, TypeError):
            problems.append("MACHINE_CHECK_REPORT_MISSING_OR_INVALID:" + req["id"])
    return problems


def verify_record(contract, state, contract_hash, phase, workflow=None):
    key = record_key(phase, workflow)
    record = state.get("checks", {}).get(key)
    if not record:
        return ["CHECK_MISSING:" + key]
    problems = []
    if record.get("record_sha256") != record_digest(record):
        problems.append("CHECK_RECORD_CHANGED:" + key)
    scope_hash, rules = scope_data(contract, phase, workflow)
    if record.get("scope_sha256") != scope_hash or record.get("rules") != rules:
        problems.append("CHECK_SOURCE_OR_CONTRACT_STALE:" + key)
    if not fresh(record.get("evidence_files", {})):
        problems.append("CHECK_EVIDENCE_MISSING_OR_CHANGED:" + key)
    if not fresh(record.get("inputs", {})):
        problems.append("CHECK_INPUT_CHANGED:" + key)
    first_after_draft = (phase == "first" and any(
        row["id"] == workflow and row.get("first_check_timing") == "after_draft"
        for row in contract["workflows"]))
    if (phase in {"second", "general"} or first_after_draft) and not fresh(record.get("outputs", {})):
        problems.append("CHECK_OUTPUT_CHANGED:" + key)
    items = record.get("items", [])
    if {row.get("requirement") for row in items} != needed(contract, phase, workflow):
        problems.append("CHECK_REQUIREMENT_COVERAGE_INCOMPLETE:" + key)
    for item in items:
        if item.get("status") != "PASS":
            req = next((r for r in contract["requirements"] if r["id"] == item.get("requirement")), {})
            if item.get("status") != "NA" or not req.get("allow_na") or not item.get("reason"):
                problems.append("CHECK_NOT_PASSED:" + key + ":" + str(item.get("requirement")))
    problems += machine_errors(contract, phase, workflow)
    if phase == "general":
        flows = {row["id"] for row in contract["workflows"]}
        if set(record.get("workflow_coverage", [])) != flows:
            problems.append("GENERAL_WORKFLOW_COVERAGE_INCOMPLETE")
        checks = state.get("checks", {})
        expected = current_professional_keys(contract)
        stale = sorted((set(checks) - {"general"}) - expected)
        problems.extend("STALE_CHECK_RECORD:" + item for item in stale)
        current_records = {
            key: checks[key]["record_sha256"]
            for key in sorted(expected)
            if key in checks and isinstance(checks[key], dict) and checks[key].get("record_sha256")
        }
        if record.get("professional_records") != current_records:
            problems.append("GENERAL_PROFESSIONAL_CHECK_CHANGED")
    return problems


def path_key(path):
    return os.path.normcase(str(Path(path).resolve()))


def issue_scope(contract, workflow, targets):
    """Exact declared outputs only; a parent directory is not a write grant."""
    flow = next((row for row in contract["workflows"] if row["id"] == workflow), None)
    if flow is None or not targets:
        raise ValueError("ISSUE_WORKFLOW_AND_TARGETS_REQUIRED")
    declared = {path_key(path) for path in flow["outputs"]}
    if any(path_key(path) not in declared for path in targets):
        raise ValueError("ISSUE_TARGET_OUTSIDE_WORKFLOW_OUTPUTS")
    return sorted({str(Path(path).resolve()) for path in targets})


def repair_errors(contract, state, workflow, issue_id, targets):
    issue = next((row for row in state.get("issues", []) if row["id"] == issue_id and row.get("status") == "OPEN"), None)
    if issue is None:
        return ["REPAIR_OPEN_ISSUE_REQUIRED"]
    if issue.get("workflow") != workflow or not issue.get("targets"):
        return ["REPAIR_ISSUE_SCOPE_MISSING_OR_MISMATCH"]
    try:
        requested = issue_scope(contract, workflow, targets)
        issue_scope(contract, workflow, issue["targets"])
    except ValueError as error:
        return [str(error)]
    if {path_key(path) for path in requested} - {path_key(path) for path in issue["targets"]}:
        return ["REPAIR_TARGET_OUTSIDE_ISSUE"]
    first = state.get("checks", {}).get(record_key("first", workflow), {})
    failed = {row.get("requirement") for row in first.get("items", []) if row.get("status") == "NEEDS_FIX"}
    if failed and not failed.intersection(issue.get("requirements", [])):
        return ["REPAIR_ISSUE_REQUIREMENT_MISMATCH"]
    return []


def repairable_first_failure(contract, state, contract_hash, workflow):
    """A failed first pass may authorize only its named, scoped repair."""
    record = state.get("checks", {}).get(record_key("first", workflow))
    if not record:
        return False
    failed = [row for row in record.get("items", []) if row.get("status") == "NEEDS_FIX"]
    if not failed:
        return False
    errors = verify_record(contract, state, contract_hash, "first", workflow)
    allowed = {"CHECK_NOT_PASSED:", "MACHINE_CHECK_NOT_PASSED:", "CHECK_OUTPUT_CHANGED:"}
    return bool(errors) and all(any(problem.startswith(prefix) for prefix in allowed) for problem in errors)


def issue_covers_requirement(contract, state, workflow, requirement, statuses):
    for issue in state.get("issues", []):
        if issue.get("workflow") != workflow or issue.get("status") not in statuses:
            continue
        if requirement not in issue.get("requirements", []) or not issue.get("targets"):
            continue
        try:
            issue_scope(contract, workflow, issue["targets"])
        except (KeyError, ValueError, TypeError):
            continue
        if issue.get("status") == "RESOLVED" and not fresh(issue.get("resolution", {})):
            continue
        return True
    return False


def first_recheck_errors(contract, state, workflow, old_record, new_items):
    old_failures = {row.get("requirement") for row in old_record.get("items", []) if row.get("status") == "NEEDS_FIX"}
    if not old_failures:
        return []
    flow = next(row for row in contract["workflows"] if row["id"] == workflow)
    if flow.get("first_check_timing") == "after_draft":
        current_outputs = snapshot(flow["outputs"])
        if current_outputs == old_record.get("outputs", {}):
            return ["FAILED_FIRST_RECHECK_REQUIRES_OUTPUT_CHANGE"]
    uncovered = sorted(requirement for requirement in old_failures
                       if not issue_covers_requirement(contract, state, workflow, requirement, {"OPEN", "RESOLVED"}))
    if uncovered:
        return ["FAILED_FIRST_CHECK_REQUIRES_SCOPED_ISSUE:" + ",".join(uncovered)]
    new_failures = {row.get("requirement") for row in new_items if row.get("status") == "NEEDS_FIX"}
    still_open = sorted(requirement for requirement in new_failures
                        if not issue_covers_requirement(contract, state, workflow, requirement, {"OPEN"}))
    if still_open:
        return ["FAILED_FIRST_RECHECK_REQUIRES_OPEN_ISSUE:" + ",".join(still_open)]
    return []


def evaluate(contract, state, contract_hash, action, workflow=None, issue_id=None, targets=None):
    task_state(contract, state)
    problems = []
    if contract.get("tier", "formal") == "lite" and action not in {"work", "repair"}:
        problems.append("LITE_TIER_ACTION_NOT_ALLOWED:" + action)
    rules = current_rules(contract)
    if state.get('reads', {}).get('reading_context') != reading_context(contract):
        problems.append('READING_PLAN_MISSING_OR_STALE')
    if action not in {'work','repair'} and (contract.get('received_correction') or any(r.get('status') == 'RESOLVED' for r in state.get('issues', []))):
        if not contract.get('learning_record'):
            problems.append('CORRECTION_LEARNING_RECORD_REQUIRED')
        else:
            spec = contract.get('reading_plan', {})
            problems += rule_reader.validate_learning(contract['learning_record'], spec.get('catalog', rule_reader.DEFAULT_CATALOG))
    if state.get("contract_sha256") != contract_hash:
        problems.append("CONTRACT_CHANGED_REPREPARE_REQUIRED")
    if state.get("reads", {}).get("rules") != rules:
        problems.append("READS_MISSING_OR_STALE")
    if not fresh(state.get("reads", {}).get("summary_files", {})):
        problems.append("READ_APPLICATION_EVIDENCE_MISSING_OR_CHANGED")
    if action not in contract["authorized_actions"]:
        problems.append("ACTION_NOT_AUTHORIZED:" + action)
    if action in contract.get("paused_actions", []):
        problems.append("ACTION_PAUSED:" + action)
    ancestors = set()
    workflows = {flow["id"] for flow in contract["workflows"]}
    if action in {"work", "repair"}:
        if workflow not in workflows:
            problems.append("WORKFLOW_REQUIRED")
        else:
            flow = next(row for row in contract["workflows"] if row["id"] == workflow)
            first_key = record_key("first", workflow)
            first_record = state.get("checks", {}).get(first_key)
            prior_first = any(row.get("key") == first_key for row in state.get("check_history", []))
            initial_after_draft = (action == "work" and flow.get("first_check_timing") == "after_draft"
                                   and first_record is None and not prior_first)
            if not initial_after_draft:
                first_errors = verify_record(contract, state, contract_hash, "first", workflow)
                if action == "repair" and repairable_first_failure(contract, state, contract_hash, workflow):
                    first_errors = [problem for problem in first_errors
                                    if not problem.startswith(("CHECK_NOT_PASSED:", "MACHINE_CHECK_NOT_PASSED:"))]
                problems += first_errors
            if flow.get("paused"):
                problems.append("WORKFLOW_PAUSED:" + workflow)
            # Both ordinary work and its correction inherit the declared action.
            original_action = flow.get("action", "work")
            if original_action not in contract["authorized_actions"]:
                prefix = "REPAIR_ORIGINAL_ACTION_NOT_AUTHORIZED:" if action == "repair" else "ACTION_NOT_AUTHORIZED:"
                problems.append(prefix + original_action)
            for paused in {"work", original_action} & set(contract.get("paused_actions", [])):
                problems.append("ACTION_PAUSED:" + paused)
            if action == "repair":
                problems += repair_errors(contract, state, workflow, issue_id, targets)
            pending, seen = list(flow.get("depends_on", [])), set()
            while pending:
                parent = pending.pop()
                if parent in seen:
                    continue
                seen.add(parent)
                ancestors.add(parent)
                for phase in ("first", "second"):
                    problems += verify_record(contract, state, contract_hash, phase, parent)
                pending += next(row for row in contract["workflows"] if row["id"] == parent).get("depends_on", [])
    else:
        for flow in contract["workflows"]:
            for phase in ("first", "second"):
                problems += verify_record(contract, state, contract_hash, phase, flow["id"])
        problems += verify_record(contract, state, contract_hash, "general")
    # A scoped check only consumes its own and upstream issues. Issues with
    # unknown ownership remain global, and delivery always checks the whole task.
    relevant_workflows = ancestors | {workflow}
    for row in state.get("issues", []):
        owner = row.get("workflow")
        if action in {"work", "repair"} and owner in workflows and owner not in relevant_workflows:
            continue
        if row.get("status") == "OPEN" and not (action == "repair" and owner == workflow and workflow in workflows):
            problems.append("KNOWN_ISSUE_OPEN:" + row["id"])
        if row.get("status") == "RESOLVED" and not fresh(row.get("resolution", {})):
            problems.append("ISSUE_RESOLUTION_EVIDENCE_CHANGED:" + row["id"])
    return list(dict.fromkeys(problems))


def prepare(contract, state, contract_hash, summary_path):
    summary = load(summary_path)
    expected = {row["id"] for row in contract["rules"]}
    applications = summary.get('applications') if isinstance(summary, dict) and 'applications' in summary else summary
    if not isinstance(applications, dict):
        raise ValueError("READ_RELEVANCE_OR_EXECUTION_SUMMARY_INCOMPLETE")
    actual = set(applications)
    if actual != expected:
        missing = sorted(expected - actual, key=repr)
        extra = sorted(actual - expected, key=repr)
        raise ValueError(f"READ_RELEVANCE_OR_EXECUTION_SUMMARY_INCOMPLETE:missing={missing};extra={extra}")
    if any(not isinstance(value, str) or not value.strip() for value in applications.values()):
        raise ValueError("READ_RELEVANCE_OR_EXECUTION_SUMMARY_INCOMPLETE")
    context = reading_context(contract)
    receipt_files = []
    if context is not None:
        if summary.get('schema_version') != 1 or not isinstance(summary.get('read_receipt'), dict):
            raise ValueError('READ_RECEIPT_REQUIRED_FOR_CURRENT_RULE_PLAN')
        receipt_ref = summary['read_receipt']
        receipt_path = Path(receipt_ref.get('path',''))
        if not receipt_path.is_absolute() or not receipt_path.is_file() or receipt_ref.get('sha256') != sha(receipt_path):
            raise ValueError('READ_RECEIPT_FILE_MISSING_OR_CHANGED')
        plan_rows = rule_reader.load(context['plan']).get('files', [])
        declared_paths = {rule_reader.key(rule['path']) for rule in contract['rules'] if rule.get('kind') != 'current_user_request'}
        required_receipt_ids = [row['id'] for row in plan_rows if rule_reader.key(row['path']) in declared_paths]
        if not required_receipt_ids:
            raise ValueError('READ_RECEIPT_NO_DECLARED_CURRENT_RULES')
        receipt_errors = rule_reader.validate_read_receipt(context['catalog'], context['plan'], receipt_path, required_receipt_ids)
        if receipt_errors:
            raise ValueError(';'.join(receipt_errors))
        receipt_files.append(receipt_path)
    state["contract_sha256"] = contract_hash
    state["reads"] = {"at": now(), "rules": current_rules(contract), "application": applications,
        "summary_files": snapshot([summary_path, *receipt_files]), "reading_context": context}
    # Previous records remain auditable; their snapshots determine freshness.
    return state


def record(contract, state, contract_hash, evidence_path, phase, workflow):
    task_state(contract, state)
    if phase not in PHASES:
        raise ValueError("CHECK_PHASE_REQUIRED")
    evidence = load(evidence_path)
    if phase != "general" and workflow not in {row["id"] for row in contract["workflows"]}:
        raise ValueError("WORKFLOW_REQUIRED")
    if state.get("reads", {}).get("rules") != current_rules(contract) or state.get("contract_sha256") != contract_hash:
        raise ValueError("PREPARE_REQUIRED_BEFORE_RECORD")
    if evidence.get("phase") != phase or evidence.get("workflow") != workflow or not evidence.get("reviewer") or not evidence.get("method"):
        raise ValueError("EVIDENCE_PHASE_WORKFLOW_REVIEWER_METHOD_MISSING")
    items = evidence.get("items", [])
    ids = [row.get("requirement") for row in items]
    if len(ids) != len(set(ids)) or set(ids) != needed(contract, phase, workflow):
        raise ValueError("EVIDENCE_REQUIREMENT_COVERAGE_INCOMPLETE")
    for item in items:
        if item.get("status") not in STATUSES or not item.get("observation") or not item.get("evidence"):
            raise ValueError("EVIDENCE_OBSERVATION_OR_TARGET_MISSING:" + str(item.get("requirement")))
    failures = machine_errors(contract, phase, workflow)
    if phase == "first":
        repairable_requirements = {row.get("requirement") for row in items if row.get("status") == "NEEDS_FIX"}
        failures = [problem for problem in failures
                    if not (problem.startswith("MACHINE_CHECK_NOT_PASSED:") and
                            problem.split(":", 1)[1] in repairable_requirements)]
    if failures:
        raise ValueError(",".join(failures))
    if phase == "second":
        problems = verify_record(contract, state, contract_hash, "first", workflow)
        if problems:
            raise ValueError("FIRST_CHECK_REQUIRED:" + ",".join(problems))
        if any(row.get("workflow") == workflow and row.get("status") == "OPEN" for row in state.get("issues", [])):
            raise ValueError("SECOND_CHECK_OPEN_ISSUES_REMAIN")
    if phase == "general":
        for flow in contract["workflows"]:
            for prior_phase in ("first", "second"):
                problems = verify_record(contract, state, contract_hash, prior_phase, flow["id"])
                if problems:
                    raise ValueError("PROFESSIONAL_CHECK_REQUIRED:" + ",".join(problems))
        if set(evidence.get("workflow_coverage", [])) != {row["id"] for row in contract["workflows"]}:
            raise ValueError("GENERAL_WORKFLOW_COVERAGE_INCOMPLETE")
    paths = [evidence_path] + evidence.get("attachments", []) + [item["evidence"] for item in items]
    if phase in {'second','general'} and contract.get('learning_record'):
        paths.append(contract['learning_record'])
    paths += [row["machine_report"]["path"] for row in contract["requirements"] if row.get("machine_report") and row["id"] in needed(contract, phase, workflow) and phase in row["machine_report"].get("phases", ["second", "general"])]
    for row in contract["requirements"]:
        spec = row.get("machine_report", {})
        if spec.get("warning_review") and row["id"] in needed(contract, phase, workflow) and phase in spec.get("phases", ["second", "general"]):
            paths.append(spec["warning_review"])
            paths += [item["evidence"] for item in load(spec["warning_review"]).get("items", [])]
    evidence_files = snapshot(paths)
    evidence_key = str(Path(evidence_path).resolve())
    reused_records = sorted(
        key for key, old in state.get("checks", {}).items()
        if key != record_key(phase, workflow) and evidence_key in old.get("evidence_files", {}))
    # The guard is about one evidence *record* serving two checks.  A real
    # artefact (a photo, a recording, a saved page) is sometimes the correct
    # evidence for two passes, so reuse is allowed only when this record states
    # what *this* pass observed and names every check it is shared with, which
    # keeps the claim specific instead of becoming a shared blob.
    reuse_note = evidence.get("reuse_note")
    if reused_records:
        if not isinstance(reuse_note, str) or len(reuse_note.strip()) < 20:
            raise ValueError("EVIDENCE_REUSED_ACROSS_CHECKS")
        if any(key not in reuse_note for key in reused_records):
            raise ValueError("EVIDENCE_REUSE_NOTE_MUST_NAME_EACH_REUSED_RECORD")
    flows = contract["workflows"] if phase == "general" else [row for row in contract["workflows"] if row["id"] == workflow]
    capture_first_outputs = phase == "first" and any(row.get("first_check_timing") == "after_draft" for row in flows)
    scope_sha256, scoped_rules = scope_data(contract, phase, workflow)
    value = {
        "at": now(), "phase": phase, "workflow": workflow,
        "contract_sha256": contract_hash, "scope_sha256": scope_sha256, "rules": scoped_rules,
        "inputs": snapshot([path for flow in flows for path in flow["inputs"]]),
        "outputs": snapshot([path for flow in flows for path in flow["outputs"]]) if phase != "first" or capture_first_outputs else {},
        "evidence_files": evidence_files, "items": items,
        "reviewer": evidence["reviewer"], "method": evidence["method"],
    }
    if reused_records:
        value["evidence_reuse_note"] = reuse_note
        value["evidence_reused_from"] = reused_records
    if phase == "general":
        value["workflow_coverage"] = evidence["workflow_coverage"]
        checks = state.get("checks", {})
        value["professional_records"] = {
            key: checks[key]["record_sha256"]
            for key in sorted(current_professional_keys(contract))
            if key in checks and isinstance(checks[key], dict) and checks[key].get("record_sha256")
        }
    value["record_sha256"] = record_digest(value)
    key = record_key(phase, workflow)
    if phase == "general":
        # Preserve out-of-contract active records, but keep them out of the
        # current general signature. A deliver check before this refresh fails.
        checks = state.setdefault("checks", {})
        stale_keys = sorted((set(checks) - {"general"}) - current_professional_keys(contract))
        for stale_key in stale_keys:
            state.setdefault("check_history", []).append({
                "key": stale_key,
                "record": checks.pop(stale_key),
                "reason": "NOT_IN_CURRENT_CONTRACT_AT_GENERAL_RECHECK",
                "at": now(),
            })
    old = state.setdefault("checks", {}).get(key)
    if phase == "first" and old is not None:
        recheck_errors = first_recheck_errors(contract, state, workflow, old, items)
        if recheck_errors:
            raise ValueError(",".join(recheck_errors))
    if old is not None:
        state.setdefault("check_history", []).append({"key": key, "record": old})
    state["checks"][key] = value
    return state


def freeze_resolution(contract, state, issue_id, mapping_path, description):
    """Rebind historical evidence only to files with exactly the recorded bytes.

    This never changes the issue status, expected hashes, or review conclusion.
    Current declared outputs remain separately subject to normal release checks.
    """
    issue = next((row for row in state.get('issues', []) if row['id'] == issue_id and row.get('status') == 'RESOLVED'), None)
    mapping = load(mapping_path)
    if issue is None or not description or not isinstance(mapping, list) or not mapping:
        raise ValueError('RESOLUTION_FREEZE_RESOLVED_ISSUE_MAPPING_REASON_REQUIRED')
    previous = issue.get('resolution', {})
    updated = dict(previous)
    outputs = {path_key(p) for flow in contract['workflows'] for p in flow.get('outputs', [])}
    sources = set()
    destinations = set()
    for row in mapping:
        old = str(Path(row['original']).resolve())
        frozen = str(Path(row['frozen']).resolve())
        if old not in previous or old in sources or frozen in destinations or path_key(frozen) in outputs or old == frozen:
            raise ValueError('RESOLUTION_FREEZE_SOURCE_OR_IMMUTABLE_DESTINATION_INVALID')
        if sha(frozen) != previous[old]:
            raise ValueError('RESOLUTION_FREEZE_BYTES_DIFFER_FROM_RECORDED_EVIDENCE')
        sources.add(old)
        destinations.add(frozen)
        del updated[old]
        updated[frozen] = previous[old]
    if len(updated) != len(previous) or not fresh(updated):
        raise ValueError('RESOLUTION_FREEZE_REMAINING_EVIDENCE_CHANGED_OR_COLLISION')
    issue.setdefault('resolution_freeze_history', []).append({'at': now(), 'reason': description,
        'previous_resolution': previous, 'mapping': mapping, 'mapping_file': snapshot([mapping_path])})
    issue['resolution'] = updated
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init", "prepare", "record", "check", "issue", "resolve", "freeze-resolution", "make-evidence"])
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--skeleton", type=Path, help="make-evidence: 骨架输出路径（不给则打到标准输出）")
    parser.add_argument("--phase", choices=PHASES)
    parser.add_argument("--workflow")
    parser.add_argument("--action", default="deliver")
    parser.add_argument("--issue-id")
    parser.add_argument("--target", action="append", default=[], help="exact declared output; repeat for affected outputs")
    parser.add_argument("--requirement", action="append", default=[], help="requirement failed in first check; repeat when one issue covers several")
    parser.add_argument("--description")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--compact", action="store_true", help="Print source text once for read, otherwise a result summary; requires --report")
    args = parser.parse_args()
    if args.compact and args.report is None:
        parser.error("COMPACT_REQUIRES_REPORT")
    # Caches are keyed by content identity; clear them so one invocation can
    # never inherit another's view of the tree.
    reset_caches()
    log = args.state.with_name(args.state.stem + "_events.jsonl")
    result = {"at": now(), "command": args.command, "status": "RECORDED", "errors": [], "quality_verified_by_tool": False}
    try:
        contract = load(args.contract)
        validate_contract(contract)
        contract_hash = sha(args.contract)
        state = load(args.state) if args.state.is_file() else {"task_id": contract["task_id"], "checks": {}, "issues": []}
        task_state(contract, state)
        if args.command == "init":
            if args.state.exists():
                raise ValueError("STATE_ALREADY_EXISTS_NOT_RESET")
            state["created_at"] = now()
        elif args.command == "prepare":
            state = prepare(contract, state, contract_hash, args.summary)
        elif args.command == "record":
            state = record(contract, state, contract_hash, args.evidence, args.phase, args.workflow)
        elif args.command == "make-evidence":
            if not args.phase:
                raise ValueError("MAKE_EVIDENCE_REQUIRES_PHASE")
            skeleton = make_evidence(contract, state, args.phase, args.workflow)
            if args.skeleton:
                dump(args.skeleton, skeleton)
                result.update({"status": "SKELETON_WRITTEN", "skeleton_path": str(args.skeleton.resolve()),
                               "items": len(skeleton["items"]), "fill_in": skeleton["_fill_in"]})
            else:
                result.update({"status": "SKELETON", "skeleton": skeleton})
        elif args.command == "check":
            result["errors"] = evaluate(contract, state, contract_hash, args.action, args.workflow, args.issue_id, args.target)
            result["status"] = "BLOCKED" if result["errors"] else "REPAIR_SCOPE_CURRENT" if args.action == "repair" else "RECORDS_CURRENT"
            result["action"] = args.action
            if args.action == "repair":
                result.update({"workflow": args.workflow, "issue_id": args.issue_id, "targets": args.target})
        elif args.command == "issue":
            if not args.issue_id or not args.description or any(row["id"] == args.issue_id for row in state["issues"]):
                raise ValueError("ISSUE_ID_DESCRIPTION_MISSING_OR_DUPLICATE")
            requirements = set(args.requirement)
            if requirements:
                if not args.workflow:
                    raise ValueError("ISSUE_REQUIREMENT_NEEDS_WORKFLOW")
                flow_requirements = {row["id"] for row in contract["requirements"] if args.workflow in row["workflows"]}
                if requirements - flow_requirements:
                    raise ValueError("ISSUE_REQUIREMENT_WORKFLOW_MISMATCH")
            first = state.get("checks", {}).get(record_key("first", args.workflow), {}) if args.workflow else {}
            failed = {row.get("requirement") for row in first.get("items", []) if row.get("status") == "NEEDS_FIX"}
            if failed and (not requirements or not failed.intersection(requirements)):
                raise ValueError("ISSUE_REQUIREMENT_BINDING_REQUIRED_FOR_FIRST_FAILURE")
            scope = {"workflow": args.workflow, "targets": issue_scope(contract, args.workflow, args.target)} if args.workflow or args.target else {}
            state["issues"].append({"id": args.issue_id, "status": "OPEN", "description": args.description, "at": now(), **scope,
                                    "requirements": sorted(requirements)})
        elif args.command == "freeze-resolution":
            state = freeze_resolution(contract, state, args.issue_id, args.summary, args.description)
        elif args.command == "resolve":
            issue = next((row for row in state["issues"] if row["id"] == args.issue_id and row["status"] == "OPEN"), None)
            evidence = load(args.evidence)
            if issue is None or evidence.get("issue_id") != args.issue_id or evidence.get("status") != "PASS" or not evidence.get("retest") or not evidence.get("correction") or not evidence.get("attachments"):
                raise ValueError("ISSUE_RESOLUTION_REPAIR_AND_RETEST_EVIDENCE_REQUIRED")
            issue.update({"status": "RESOLVED", "resolved_at": now(), "resolution": snapshot([args.evidence] + evidence["attachments"])})
        if args.command not in {"check", "make-evidence"}:
            dump(args.state, state)
            if args.command == "record":
                result["record"] = state["checks"][record_key(args.phase, args.workflow)]
            elif args.command == "prepare":
                result["reads"] = state["reads"]
            elif args.command in {"issue", "resolve", "freeze-resolution"}:
                result["issues"] = state["issues"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        result["status"] = "BLOCKED"
        result["errors"] = [str(error)]
    append(log, result)
    if args.report:
        dump(args.report, result)
    if args.compact:
        shown = {k: result[k] for k in ('at', 'command', 'status', 'errors', 'action', 'workflow', 'issue_id', 'quality_verified_by_tool') if k in result}
        shown.update(report_path=str(args.report.resolve()), report_sha256=sha(args.report))
        print(json.dumps(shown, ensure_ascii=False))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["status"] == "BLOCKED" else 0


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    raise SystemExit(main())
