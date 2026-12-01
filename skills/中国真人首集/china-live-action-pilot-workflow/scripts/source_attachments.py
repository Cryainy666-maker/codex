"""Resolve a replacement text source without dropping previously registered attachments."""

from pathlib import Path


def submission_files(state, args, read_refs):
    removed = {Path(name).resolve() for name in args.remove_ref}
    if args.item != "source" or state["entry"] == "footage":
        if removed:
            raise ValueError("--remove-ref 仅用于更换小说或已定台本的来源附件。")
        return read_refs([args.file, *args.ref])

    previous = state["items"]["source"]["files"]
    attachments = {Path(ref["path"]).resolve(): ref for ref in previous[1:]}
    primary = Path(args.file).resolve()
    explicit = {Path(name).resolve() for name in args.ref}
    if primary in removed or removed.intersection(explicit):
        raise ValueError("同一文件不能既作为本次来源又通过 --remove-ref 移除。")
    unknown = removed.difference(attachments)
    if unknown:
        # A retry may come from a relocated copy. Historical paths belong to the
        # original machine. submit() accepts this old stamp only for a no-op.
        previous_stamp = next((event["record"]["stamp"] for event in reversed(state["history"])
                               if event.get("item") == "source" and "record" in event), None)
        if not args.replace or args.replace != previous_stamp:
            raise ValueError("未登记的来源附件：" + "、".join(map(str, sorted(unknown))))

    kept = [path for path in attachments if path != primary and path not in removed]
    try:
        # Keep the published order, append genuinely new files, and hash each file once.
        files = read_refs(dict.fromkeys([primary, *kept, *(Path(name).resolve() for name in args.ref)]))
    except FileNotFoundError as exc:
        if exc.filename and any(Path(exc.filename) == p or Path(exc.filename) in p.parents for p in kept):
            raise ValueError(f"原附件缺失：{exc.filename}。请恢复文件，或用 --remove-ref 明确移除。") from exc
        raise
    for ref in files[1:]:
        path = Path(ref["path"])
        if path in attachments and path not in explicit and ref["sha256"] != attachments[path]["sha256"]:
            raise ValueError(f"原附件已变化：{path}。采用新内容请传 --ref；移除请传 --remove-ref。")
    return files
