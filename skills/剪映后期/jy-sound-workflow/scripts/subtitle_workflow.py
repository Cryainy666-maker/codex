"""Subtitle Studio recognition and a subtitle-only Jianying 11.7 copy transaction."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import file_digest
import importlib.util
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / 'integrations/jianying-local/jianying-operations'
EDITOR = PLUGIN / 'skills/jianying-draft-editor'
ENTRY = Path(__file__).resolve()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def fingerprints(paths):
    result = {}
    for path in paths:
        with Path(path).open('rb') as stream:
            result[str(path)] = file_digest(stream, 'sha256').hexdigest()
    return result


def environment(runtime_path=None):
    front = runpy.run_path(str(ROOT / 'scripts/sound_workflow.py'), run_name='subtitle_package_guard')
    return front['environment'](current_rules=False, runtime_path=runtime_path)


def builder():
    spec = importlib.util.spec_from_file_location('subtitle_draft_builder', EDITOR / 'scripts/draft_ops.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def studio():
    config_path = ROOT.parent / 'subtitle-runtime.json'
    config = load(config_path) if config_path.is_file() else {}
    dependencies = Path(config.get('dependencies', ROOT.parent / 'subtitle-deps'))
    if dependencies.is_dir():
        sys.path.insert(0, str(dependencies.resolve()))
    sys.path.insert(0, str(PLUGIN / 'server'))
    spec = importlib.util.spec_from_file_location('subtitle_studio_engine', PLUGIN / 'server/engine.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, config


def recognize(args):
    engine, config = studio()
    import av
    import numpy
    import faster_whisper

    audio = Path(args.audio).resolve(strict=True)
    script = Path(args.script).resolve(strict=True) if args.script else None
    model = Path(args.model or config.get('model', ROOT.parent / 'subtitle-model')).resolve(strict=True)
    require((model / 'model.bin').is_file() and (model / 'tokenizer.json').is_file(),
            'A complete local faster-whisper model is required.')
    media = [audio] + ([script] if script is not None else [])
    references = fingerprints(media)
    workspace = Path(args.work).resolve()
    require(not workspace.exists(), 'Use a new subtitle recognition directory.')
    project = engine.new_project(str(audio), script_path=str(script) if script else None,
                                 project_dir=str(workspace),
                                 settings={'model': str(model), 'language': args.language})
    quality = engine.generate(project['project_dir'])
    require(fingerprints(media) == references, 'Audio or script changed during recognition.')
    receipt = {'status': 'SUBTITLE_RECOGNIZED_REVIEW_REQUIRED', 'project': str(workspace),
               'word_evidence': str(workspace / 'transcript.aligned.json'), 'quality': quality,
               'inputs': references, 'model': str(model), 'engine': 'Subtitle Studio',
               'versions': {'av': av.__version__, 'numpy': numpy.__version__,
                            'faster_whisper': faster_whisper.__version__}}
    engine.write_json(workspace / 'recognition.json', receipt)
    return receipt


def export(args):
    receipt = load(Path(args.work) / 'recognition.json')
    require(fingerprints(receipt['inputs']) == receipt['inputs'],
            'Audio or script changed since recognition.')
    return studio()[0].export_srt(args.work, args.srt)


def target(env, request, runtime, action):
    project = request['project']
    root = Path(project['draft_root']).resolve(strict=True)
    require(project['draft_root'] == str(root), 'Use the canonical copy directory.')
    require(request.get('kind') == 'subtitle_copy_request'
            and request.get('operation') in ('add', 'patch')
            and action in request.get('authorized_actions', [])
            and request.get('editor_state') in ('saved_home', 'closed')
            and all(isinstance(request.get(k), str) and request[k].strip() for k in ('source', 'user_quote')),
            'Subtitle scope, authorization or saved state is missing.')
    # The ID is also used as a directory component by the existing mirror resolver.
    require(str(UUID(project['timeline_id'])).casefold() == project['timeline_id'].casefold(),
            'The timeline must have a native UUID.')
    require(not (root / '.locked').exists(), 'The copy is open in Jianying.')
    proof = env['engine'].require_copy_scope({'project': project}, runtime, root)
    env['engine'].check_episode_identity(root, {'timeline_id': project['timeline_id'],
                                               'timeline_name': project['timeline_name'],
                                               'episode': project['timeline_name']})
    return root, proof


def freeze_files(env, paths):
    return {str(p): env['storage'].digest(p)
            for p in (Path(x).resolve(strict=True) for x in paths)}


def read_mirrors(env, folder, paths, runtime, scratch):
    scratch.mkdir(parents=True, exist_ok=False)
    copies = [env['codec'].read(env['storage'].inside(folder, rel), scratch / f'{i}.json', runtime)
              for i, rel in enumerate(paths)]
    doc = copies[0][0]
    require(all(other == doc for other, _ in copies), 'The current timeline mirrors disagree.')
    return doc, [encoding for _, encoding in copies]


def check_delta(before, after, touched, mode):
    require({k: v for k, v in before.items() if k not in ('tracks', 'materials')} ==
            {k: v for k, v in after.items() if k not in ('tracks', 'materials')},
            'Subtitle edit changed timeline properties.')
    tracks = {track['id']: track for track in before['tracks']}
    new = {track['id']: track for track in after['tracks']}
    require(len(tracks) == len(before['tracks']) and len(new) == len(after['tracks'])
            and set(tracks) <= set(new) and set(new) - set(tracks) <= touched,
            'Subtitle edit changed track identities.')
    require(all(new[tid] == track for tid, track in tracks.items() if tid not in touched)
            and all(new[tid]['type'] == 'text' and (tid not in tracks or tracks[tid]['type'] == 'text')
                    for tid in touched), 'Subtitle edit reached a protected track.')
    require([track['id'] for track in before['tracks']] ==
            [track['id'] for track in after['tracks'] if track['id'] in tracks],
            'Subtitle edit reordered existing tracks.')
    old_materials = {k: v for k, v in before['materials'].items() if k != 'texts'}
    new_materials = {k: v for k, v in after['materials'].items() if k != 'texts'}
    require(old_materials == new_materials, 'Only ordinary static text materials may change.')
    old_text = before['materials'].get('texts', [])
    new_text = after['materials'].get('texts', [])
    if mode == 'add':
        require(new_text[:len(old_text)] == old_text, 'Adding captions changed existing text materials.')
    else:
        old_by_id = {item['id']: item for item in old_text}
        new_by_id = {item['id']: item for item in new_text}
        protected_ids = {seg['material_id'] for track in before['tracks'] if track['id'] not in touched
                         for seg in track['segments'] if track['type'] == 'text'}
        require(set(old_by_id) <= set(new_by_id)
                and all(old_by_id[i] == new_by_id[i] for i in protected_ids),
                'Patching captions changed another track’s text materials.')


def prepare(args):
    request_path, runtime_path = map(lambda p: Path(p).resolve(strict=True), (args.request, args.runtime))
    config_bytes = {path: path.read_bytes() for path in (request_path, runtime_path)}
    env = environment(runtime_path)
    storage, codec = env['storage'], env['codec']
    request, runtime = (json.loads(config_bytes[path]) for path in (request_path, runtime_path))
    root, proof = target(env, request, runtime, 'prepare')
    run = env['engine'].checked_work_directory(args.work, root, proof)
    require(not run.exists() and not run.is_relative_to(ROOT) and not ROOT.is_relative_to(run),
            'Use a new work directory outside the package and drafts.')
    mode, project = request['operation'], request['project']
    require(bool(args.srt) == (mode == 'add') and bool(args.patch) == (mode == 'patch'),
            'Add requires SRT, and patch requires a correction JSON.')
    require(mode == 'patch' or (args.style and args.track_name and args.track_name.strip()),
            'Add requires a static style file and an explicit subtitle track name.')
    paths = [p for p in (args.srt, args.patch, args.style, args.font) if p]
    pinned = freeze_files(env, [request_path, runtime_path, ENTRY, ROOT/'manifest.json', *paths])
    require(all(path.read_bytes() == data for path, data in config_bytes.items()),
            'The authorization or runtime changed during preparation.')
    pinned.update(proof['inputs'])
    pinned.update(codec.component_inputs(runtime))
    for rel, fingerprint in proof['protected_source']['files_sha256'].items():
        pinned[str(Path(proof['protected_source']['root']) / rel)] = fingerprint
    baseline = storage.scan(root)
    run.mkdir(parents=True)
    for path, key in ((request_path, 'request'), (runtime_path, 'runtime')):
        frozen_path = run/f'frozen-{key}.json'
        frozen_path.write_bytes(config_bytes[path])
        pinned.update(freeze_files(env, [frozen_path]))
    mirrors = sorted(env['engine'].required_mirrors(root, project['timeline_id'], runtime, run))
    before, encodings = read_mirrors(env, root, mirrors, runtime, run/'before')
    require(before.get('id') == project['timeline_id'], 'Native timeline identity mismatch.')
    metadata, _ = codec.read(root/'draft_meta_info.json', run/'metadata.json', runtime)
    require(metadata.get('draft_id') == project['metadata_identity']['draft_id'], 'Draft metadata identity mismatch.')
    ops = builder()
    fps, fps_source = ops.resolve_fps(before, args.fps)
    state = {'doc': before, 'fps': fps, 'fps_source': fps_source}
    after = deepcopy(before)
    if mode == 'add':
        # Import only a static style. Dynamic and auxiliary effects retain their own workflows.
        style = load(args.style)
        require(not style.get('referenced_materials') and not style['segment_template'].get('extra_material_refs')
                and not style['segment_template'].get('common_keyframes')
                and not style['segment_template'].get('keyframe_refs')
                and not style['segment_template'].get('reverse')
                and not any((style['segment_template'].get('render_timerange') or {}).values()),
                'Use an ordinary static caption style.')
        used_style, _ = ops.load_style(args.style, {}, args.font)
        text_style = json.loads(used_style['material_template']['content']).get('styles', [])
        require(len(text_style) == 1, 'A single rich text style is required.')
        font_paths = [p for p in (used_style['material_template'].get('font_path'),
                                 text_style[0].get('font', {}).get('path')) if p]
        pinned.update(freeze_files(env, font_paths))
        result = ops.build_subtitles(state, after, SimpleNamespace(**vars(args), offset=0), {})
        touched = {result['track_id']}
        require(all(len(cue['text'].splitlines()) <= 2 for cue in ops.parse_srt(args.srt)),
                'Split captions longer than two lines before preparing the copy.')
    else:
        materials = ops.material_index(before)
        for edit in load(args.patch)['edits']:
            track, segment = ops.find_segment(before, edit['segment_id'])
            require(track['type'] == 'text', 'Select an ordinary subtitle.')
            material = materials[segment['material_id']][1]
            require(not material.get('words') and not material.get('current_words')
                    and not segment.get('common_keyframes') and not segment.get('keyframe_refs')
                    and not any(materials.get(ref, (None,))[0] == 'material_animations'
                                for ref in segment.get('extra_material_refs', [])),
                    'Animated or word-highlight captions need specialized editing.')
        touched = ops.build_patch(state, after, args)
    # The plugin validates integer ranges, overlap, caption text and references.
    ops.validate(after, baseline=before)
    check_delta(before, after, touched, mode)
    require(after != before, 'The correction has no changes.')
    storage.save(run/'candidate.json', after)
    mapping = {}
    for rel, encoding in zip(mirrors, encodings):
        output = run/'encoded'/rel
        output.parent.mkdir(parents=True, exist_ok=True)
        codec.write(after, output, encoding, runtime)
        mapping[rel] = output
    scope = {'request': str(request_path), 'runtime': str(runtime_path), 'mirrors': mirrors,
             'tracks': sorted(touched), 'duration_us': after['duration'], 'operation': mode}
    storage.save(run/'scope.json', scope)
    pinned.update(freeze_files(env, [run/'scope.json', run/'candidate.json']))
    target(env, request, runtime, 'prepare')
    require(storage.scan(root) == baseline, 'The copy changed during preparation.')
    tx = storage.stage(root, mapping, run/'transaction', binding=storage.object_hash(pinned), inputs=pinned)
    require(tx['before'] == baseline, 'The copy changed when staging.')
    return dict(scope, status='PREPARED_SUBTITLE_COPY', binding=tx['binding'])


def reopen(work, action):
    env = environment()
    storage = env['storage']
    run = Path(work).resolve(strict=True)
    tx = storage.load(run/'transaction/transaction.json')
    require(tx['binding'] == storage.object_hash(tx['inputs']), 'Subtitle transaction binding changed.')
    scope_path = run/'scope.json'
    scope = load(scope_path)
    config_paths = [run/'frozen-request.json', run/'frozen-runtime.json']
    required = [scope_path, *config_paths]
    if action != 'recover':
        required.extend([Path(scope['request']), Path(scope['runtime']), run/'candidate.json'])
    require(all(tx['inputs'].get(str(p)) == storage.digest(p) for p in required),
            'Subtitle scope, authorization, runtime or candidate changed.')
    if action != 'recover':
        storage.check_external_inputs(tx)
    request, runtime = (load(path) for path in config_paths)
    root, proof = target(env, request, runtime, action)
    env['engine'].checked_work_directory(run, root, proof)
    require(tx['root'] == str(root) and tx['root_identity'] == proof['copy_root_identity']
            and all(tx['inputs'].get(p) == sha for p, sha in proof['inputs'].items()),
            'Subtitle copy proof changed.')
    scratch = run/'checks'/uuid4().hex
    scratch.mkdir(parents=True)
    paths = scope['mirrors']
    tid = request['project']['timeline_id']
    allowed = {'draft_content.json', 'template-2.tmp',
               f'Timelines/{tid}/draft_content.json', f'Timelines/{tid}/template-2.tmp'}
    require(paths == sorted(tx['files']) and set(paths) <= set(tx['before'])
            and set(paths) <= allowed and len(paths) in (2, 4),
            'Subtitle transaction mirror set changed.')
    if action != 'recover':
        require(paths == sorted(env['engine'].required_mirrors(root, tid, runtime, scratch)),
                'Current subtitle mirrors changed.')
    return env, run, tx, scope, request, runtime, root, scratch


def verify(work, native_saved=False):
    env, run, tx, scope, request, runtime, root, scratch = reopen(work, 'verify')
    storage = env['storage']
    require(tx['status'] == 'COMMITTED', 'Subtitle verification requires a committed transaction.')
    initial = storage.scan(root)
    if native_saved:
        # Editor history and caches can refresh. Other timelines stay protected.
        prefix = 'Timelines/' + request['project']['timeline_id'] + '/'
        require(all(initial.get(rel) == fingerprint for rel, fingerprint in tx['before'].items()
                    if rel.startswith('Timelines/') and not rel.startswith(prefix)),
                'An unrelated timeline changed.')
    else:
        require(initial == dict(tx['before'], **tx['files']), 'The saved copy differs from the transaction.')
    actual, _ = read_mirrors(env, root, scope['mirrors'], runtime, scratch/'readback')
    require(actual == load(run/'candidate.json'), 'Subtitle content or protected fields changed after write.')
    require(storage.scan(root) == initial, 'The copy changed during readback.')
    target(env, request, runtime, 'verify')
    storage.save(scratch/'readback.json', actual)
    report = {'status': 'SUBTITLE_COPY_NATIVE_READBACK_PASS', 'operation': scope['operation'],
              'duration_us': actual['duration'], 'tracks': scope['tracks'], 'mirrors': scope['mirrors'],
              'readback': str(scratch/'readback.json'), 'native_editor_observed': False}
    storage.save(scratch/'result.json', report)
    return report


def finish(args):
    if args.action == 'verify':
        return verify(args.work, native_saved=args.native_saved)
    env, run, tx, scope, request, runtime, root, scratch = reopen(args.work, args.action)
    storage = env['storage']
    if args.action == 'recover':
        return storage.rollback(run/'transaction')
    # Commit must also be able to verify immediately using the same authorization.
    target(env, request, runtime, 'verify')
    staged, _ = read_mirrors(env, run/'transaction/staged', scope['mirrors'], runtime, scratch/'staged')
    require(staged == load(run/'candidate.json'), 'Staged mirrors differ from the admitted subtitle candidate.')
    result = storage.commit(run/'transaction', binding=tx['binding'],
                            fault=lambda *_: target(env, request, runtime, 'commit'))
    return dict(verify(args.work), retry_noop=result.get('retry_noop', False))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    rec = commands.add_parser('recognize')
    rec.add_argument('--audio', required=True)
    rec.add_argument('--script')
    rec.add_argument('--model')
    rec.add_argument('--language', default='en')
    rec.add_argument('--work', required=True)
    exp = commands.add_parser('export')
    exp.add_argument('--work', required=True)
    exp.add_argument('--srt', required=True)
    prep = commands.add_parser('prepare')
    for name in ('request', 'runtime', 'work'):
        prep.add_argument('--'+name, required=True)
    for name in ('srt', 'patch', 'style', 'font', 'track-name', 'fps'):
        prep.add_argument('--'+name)
    for action in ('commit', 'verify', 'recover'):
        p = commands.add_parser(action)
        p.add_argument('--work', required=True)
        if action == 'verify':
            p.add_argument('--native-saved', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.action == 'recognize':
            result = recognize(args)
        elif args.action == 'export':
            result = export(args)
        elif args.action == 'prepare':
            result = prepare(args)
        else:
            result = finish(args)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as error:
        print(json.dumps({'status': 'BLOCKED', 'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
