"""Create an immutable handoff from reviewed EDL and saved native readback.

Reads only explicit input files and native baseline references. Does not decode,
save or modify a draft. Actual saved-readback facts must come from a verified
adapter; this tool authenticates those identities, not the truth of perception.
"""
import argparse
import hashlib
import json
from pathlib import Path


def contract_api():
    path = Path(__file__).resolve().with_name('picture_contract.py')
    namespace = {'__file__': str(path), '__name__': 'roughcut_picture_contract'}
    exec(compile(path.read_text(encoding='utf-8-sig'), str(path), 'exec'), namespace)
    return namespace


def build(mapping, saved, inventory, rough_plan, references, native_readback=None, fps_report=None):
    fields = ('project_id', 'episode', 'timeline_id', 'timeline_name', 'picture_version', 'duration_us', 'fps', 'draft_root')
    result = {key: saved.get(key) for key in fields}
    result.update(schema_version=1, kind='roughcut_sound_handoff', timebase='locked_edit', **references)
    api = contract_api()
    if 'mapping_mode' in saved:
        api['need'](saved['mapping_mode'] in (api['ROUNDING_MODE'], api['NATIVE_V3']), 'PICTURE_MAPPING_MODE_INVALID')
        result.update(schema_version=3 if saved['mapping_mode'] == api['NATIVE_V3'] else 2,
                      mapping_mode=saved['mapping_mode'])
        if result['schema_version'] == 3:
            result.update(fps_origin=saved.get('fps_origin'), fps_picture_binding=saved.get('fps_picture_binding'))
    api['need'](mapping.get('inventory_sha256') == references['inventory']['sha256']
                and mapping.get('plan_sha256') == references['roughcut_plan']['sha256'],
                'PICTURE_MAPPING_INPUT_VERSION_MISMATCH')
    api['validate'](result, mapping, saved, inventory, rough_plan, native_readback, fps_report)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('mapping', 'saved-picture', 'inventory', 'roughcut-plan', 'output'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--native-readback', help='v2/v3: immutable decoded native JSON from the verified adapter')
    parser.add_argument('--fps-basis', help='v3 only: pinned user-reported FPS record')
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    if output.exists():
        raise ValueError('HANDOFF_OUTPUT_ALREADY_EXISTS')
    values, references, frozen = {}, {}, {}
    keys = ['mapping', 'saved_picture', 'inventory', 'roughcut_plan']
    if args.native_readback:
        keys.append('native_readback')
    if args.fps_basis:
        keys.append('fps_basis')
    for key in keys:
        path = Path(getattr(args, key)).resolve(strict=True)
        raw = path.read_bytes()
        identity = hashlib.sha256(raw).hexdigest()
        values[key] = json.loads(raw.decode('utf-8-sig'))
        references[key] = {'path': str(path), 'sha256': identity}
        frozen[path] = identity
    saved = values['saved_picture']
    root = Path(saved['draft_root']).resolve(strict=True)
    # Verify native source identity, but never write or copy native files.
    native_paths = []
    for item in saved.get('native_files', []):
        path = Path(item['path']).resolve(strict=True)
        if root not in path.parents:
            raise ValueError('PICTURE_NATIVE_SCOPE_INVALID')
        expected = item.get('sha256')
        if not isinstance(expected, str) or len(expected) != 64 or any(c not in '0123456789abcdefABCDEF' for c in expected):
            raise ValueError('PICTURE_NATIVE_SHA_INVALID')
        frozen[path] = expected.lower()
        native_paths.append(path)
    if output == root or root in output.parents:
        raise ValueError('HANDOFF_OUTPUT_MUST_STAY_OUTSIDE_NATIVE_DIRECTORY')
    result = build(values['mapping'], saved, values['inventory'], values['roughcut_plan'], references,
                   values.get('native_readback'), values.get('fps_basis'))
    for path, expected in frozen.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError('PICTURE_INPUT_CHANGED:' + str(path))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({'status': 'HANDOFF_READY_NOT_MEDIA_APPROVAL', 'output': str(output)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
