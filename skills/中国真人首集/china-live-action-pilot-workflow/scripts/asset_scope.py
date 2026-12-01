"""Track approved shared image versions separately from the common production brief."""

import hashlib
import json
from pathlib import Path
import re
import uuid


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif"}
IMAGE_FILENAME = re.compile(r"\.(?:png|jpe?g|webp|gif|bmp|tiff?|avif)\b", re.I)
FILE_CODE = re.compile(r"^(?:[CPSA]\d+|(?:image|scene|prop|character)[A-Za-z0-9]+)(?=[_.-]|$)", re.I)
ANIMAL_CODE = re.compile(r"(?<![A-Za-z0-9_-])A\d+(?![A-Za-z0-9_-])")


def image(ref):
    return Path(ref["path"]).suffix.lower() in IMAGE_SUFFIXES


def image_refs(record):
    return {Path(ref["path"]): ref for ref in record["files"][1:] if image(ref)}


def inventory_for(record):
    if not record or record.get("review_contract", 0) < 3:
        return None
    if "image_inventory" in record:
        return record["image_inventory"]
    # A newly submitted shot can use the actual files on an existing approved
    # inventory. The old shot records themselves never acquire a scope implicitly.
    votes = hashlib.sha256(json.dumps(record["reviews"], sort_keys=True).encode()).hexdigest()
    return {"base": f"{record['stamp']}:{votes}", "retired": [],
            "images": [{**r, "version": f"{record['stamp']}:{i}"}
                       for i, r in enumerate(record["files"][1:]) if image(r)]}


def new_inventory(record, old, file_ref):
    images = image_refs(record)
    previous = inventory_for(old) or {}
    prior_images = image_refs(old) if old else {}
    retired = {Path(ref["path"]): ref for ref in previous.get("retired", [])}
    retired.update({path: ref for path, ref in prior_images.items() if path not in images})
    versions = {path: uuid.uuid4().hex for path in images}
    inventory = {"base": record["stamp"], "retired": [v for k, v in retired.items() if k not in images]}
    if previous:
        def controls(r):
            return [r["files"][0], *[f for f in r["files"][1:] if not image(f)]]

        same_context = all(record.get(k) == old.get(k)
                           for k in ("upstream", "upstream_reviews", "time_scope", "audit_inputs"))
        try:
            signed = bool(old["reviews"]) and all(
                v["decision"] == "pass" and (not v.get("evidence") or file_ref(v["evidence"]["path"]) == v["evidence"])
                for v in old["reviews"].values())
        except (ValueError, OSError):
            signed = False
        if (same_context and signed and controls(record) == controls(old) and not old.get("rebind_receipts")
                and (record["author"] == old["author"] or images != prior_images)):
            inventory["base"] = previous["base"]
            for ref in previous["images"]:
                path = Path(ref["path"])
                if path in images and images[path]["sha256"] == ref["sha256"]:
                    versions[path] = ref["version"]
    inventory["images"] = [{**ref, "version": versions[path]} for path, ref in images.items()]
    return inventory


def record_vote(record, previous_vote):
    if not previous_vote or previous_vote["decision"] != "pass":
        return
    # Reconsidering an already issued vote is a common decision change. Reverting
    # it later must not revive downstream reviews on an earlier decision.
    record["recheck_unbound_shots"] = True
    if "image_inventory" in record:
        record["image_inventory"]["base"] = uuid.uuid4().hex


def sheet_codes(reference, segment):
    # The shot guard validates this document at submission. Here include custom
    # aliases as well as the codes that appear only at the start of a segment.
    sheet = json.loads(Path(reference["path"]).read_text(encoding="utf-8-sig"))
    try:
        rows = sheet[segment]
        codes = {code.casefold() for code in rows.get("_仅段首", {})}
        for number, lanes in rows.items():
            if number != "_仅段首":
                codes.update(code.casefold() for lane in lanes.values() for code in lane)
        return codes
    except (KeyError, TypeError, AttributeError):
        return None


def consumer_scope(state, key, candidate, evidence, explicit):
    assets = state["items"].get("assets", {})
    inventory = inventory_for(assets)
    if not inventory:
        return None
    selected = image_refs(candidate)
    active = {Path(r["path"]): r for r in inventory["images"]}
    retired = {Path(r["path"]) for r in inventory["retired"]}
    for path in selected.keys() & retired:
        raise ValueError(f"本次仍引用已退役的共用图片，请使用当前采用版：{path}")
    if image(assets["files"][0]):
        return None
    used = set()
    shared_codes = {match[0].casefold() for path in active if (match := FILE_CODE.match(path.stem))}
    for path, ref in selected.items():
        if path in active:
            if ref["sha256"] != active[path]["sha256"]:
                return None
            used.add(active[path]["version"])
        else:
            code = FILE_CODE.match(path.stem)
            if ((code and code[0].casefold() in shared_codes)
                    or any(row["sha256"] == ref["sha256"] for row in active.values())):
                # An alias of a shared identity is not proof of an independent local image.
                return None
    kind, _, segment = key.partition(":")
    if kind == "shots":
        from prompt_guard import IMAGE_CODE, single
        body = single(candidate["files"][0]["path"])
        codes = {code.casefold() for code in IMAGE_CODE.findall(body) + ANIMAL_CODE.findall(body)}
        if "shot_assets" in evidence:
            recorded = sheet_codes(evidence["shot_assets"], segment)
            if recorded is None:
                return None
            codes.update(recorded)
        ambiguous = "shot_assets" in evidence or codes or IMAGE_FILENAME.search(body)
        if ambiguous:
            names = [FILE_CODE.match(path.stem) for path in selected]
            mapped = [name[0].casefold() for name in names if name]
            if (not selected or set(mapped) - codes or len(codes - set(mapped)) > names.count(None)
                    or any(path.name in body and path not in selected for path in active)):
                return None
            exact = codes and all(mapped.count(code) == 1 for code in codes)
            if not exact and not explicit:
                return None
    else:
        # Samples consume the shot's checked images. An assembled text delivery
        # consumes all of its approved segments, plus any images of its own.
        segments = [segment] if kind == "sample" else state["segments"]
        for name in segments:
            scope = state["items"].get("shots:" + name, {}).get("image_use")
            if not scope_current(scope, inventory):
                return None
            used.update(scope["versions"])
    return {"base": inventory["base"], "versions": sorted(used)}


def scope_current(scope, inventory):
    return bool(scope and inventory and scope["base"] == inventory["base"]
                and set(scope["versions"]) <= {r["version"] for r in inventory["images"]})
