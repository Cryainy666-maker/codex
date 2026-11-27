"""Pure fixed delivery compiler. Media bytes prove presence, never listening/adoption."""
import hashlib
from joint_speech import voice_ids, speaker_ids
import html
import json
import math
import re
import stat
import wave
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from workflow_contract import production_language, validate_unit_language, voice_samples, voice_sample_images, voice_sample_notice, voice_sample_archived, source_context_errors, single_segment
from workflow_contract import dialogue_only, generation_voice_ids
import reference_text
import prompt_presentation
import column_contract
import remake_contract
from sentence_projection import project_segment
from production_contract import planned_speech_coverage

VERSION = '1.6.7-a'


def previous_copy_frame(api, project, resources, batch, seg, names):
    """For an isolated segment render, recover just the preceding public framing."""
    if not prompt_presentation.distinct_shots(project):
        return None
    segments = batch['segments']
    index = next((i for i, s in enumerate(segments) if s['id'] == seg['id']), None)
    if index is None:
        raise ValueError('VISIBLE_CUT_SEGMENT_NOT_IN_BATCH:' + seg['id'])
    if not index:
        return None
    previous = segments[index - 1]
    if not previous['shots'] or not seg['shots']:
        return None
    if (_episode_key(previous['episode']) != _episode_key(seg['episode'])
            and seg['shots'][0].get('photography', {}).get('relation') == 'opening'):
        return None
    shot = previous['shots'][-1]
    def resolve(value, field):
        return api.visual_text(value, names, resources, previous, shot, field=field)
    if api.shot_design.enabled(project):
        aliases = api.text_character_aliases(api.segment_rows(project, resources, batch, previous))
        items = {r['id']: r for r in api.effective_items(resources) + resources.get('pending_images', [])}
        def identity_label(identity):
            return api.shot_identity_label(identity, shot, names, items, aliases)
        lens = resolve(api.shot_design.lens_text(shot, identity_label), 'lens/framing')
    else:
        lens = resolve(column_contract.lens_text(shot), 'lens/framing')
    key = previous['id'] + '/shot%02d' % len(previous['shots'])
    return check_copy_frame(None, shot, key, '镜头：' + lens, resolve)


def check_copy_frame(previous, shot, key, lens, resolve):
    """Check the camera columns before joining them to arbitrary verbatim speech."""
    if previous is not None:
        prior_key, prior, old_lens = previous
        from production_contract import visible_cut_errors, visible_cut_detail
        codes = visible_cut_errors(prior, shot)
        if codes:
            raise ValueError(f'{codes[0]}:{prior_key} → {key} ' + visible_cut_detail(prior, shot))
        if lens == old_lens:
            raise ValueError(f'VISIBLE_CUT_COPY_FRAME_REPEATED:{prior_key} → {key} 两镜公开取景相同')
    photo = shot.get('photography', {})
    if remake_contract.transfer(shot):
        observations = [shot.get('camera'), shot.get('framing')]
    else:
        composition = photo.get('composition', [])
        observations = list(composition) if isinstance(composition, list) else [composition]
        if not column_contract.source_graphic(shot):
            observations.extend(photo.get(k) for k in ('camera_pos', 'camera_angle', 'camera_note'))
    for observation in observations:
        if (isinstance(observation, str) and observation.strip() and observation not in lens
                and resolve(observation, 'lens/framing') not in lens):
            raise ValueError(f'VISIBLE_CUT_COPY_FRAME_LOST:{key} 镜头栏缺少已设计取景「{observation}」')
    return key, shot, lens


EPISODE_COPY_JS = r"""
async function copyEpisode(id, button) {
    const output = document.getElementById(id);
    output.hidden = true;
    output.textContent = '';
    try {
        const data = JSON.parse(document.getElementById(id + '-data').textContent);
        const sections = ['第' + data.episode + '集执行内容\n计划旁白：' + data.planned +
                          '\n实测旁白：未知'];
        data.segments.forEach((segment, index) => {
            const prompt = document.getElementById('prompt-' + segment.id);
            sections.push((index + 1) + '. ' + segment.label + '段（' + segment.id + '）\n' +
                          '计划旁白：' + segment.planned + '\n实测旁白：未知\n' +
                          '素材与引用\n' + (segment.assets.join('\n') || '无') + '\n' +
                          '完整提示词\n' + prompt.textContent);
        });
        output.textContent = sections.join('\n\n');
        await cp(id, button);
    } catch (error) {
        button.textContent = output.textContent ? '复制失败，请手动选择正文' : '本集内容读取失败';
    }
    if (output.textContent && button.textContent !== '已复制') {
        output.hidden = false;
        output.focus();
    }
}
"""


DIALOGUE_EPISODE_COPY_JS = EPISODE_COPY_JS.replace(
    r"\n计划旁白：' + data.planned +" + "\n" + r"                          '\n实测旁白：未知",
    "",
).replace(
    r"                          '计划旁白：' + segment.planned + '\n实测旁白：未知\n' +" + "\n",
    "",
)


def enabled(project):
    return project.get('workflow_contract_version') == VERSION


def audio_packaging_mode(value):
    if type(value) is not bool:
        raise ValueError('AUDIO_PACKAGING_MODE_MUST_BE_BOOLEAN')
    return value


def recorded_audio_mode(api, manifest, journal):
    """Old journals explicitly predate the reference-only export choice."""
    identity = journal.get('identity')
    if (manifest.get('protocol') != api.PROTOCOL or manifest.get('status') != 'DRAFT_EXPORT_NOT_RELEASE'
            or not isinstance(identity, dict)):
        raise ValueError('EXPORT_AUDIO_PACKAGING_RECORD_INVALID')
    key = 'package_registered_audio'
    if journal.get('protocol') == 'prompt-build-journal/2' and key not in identity and key not in manifest:
        return True
    if (journal.get('protocol') != 'prompt-build-journal/3' or key not in identity or key not in manifest
            or audio_packaging_mode(identity[key]) != audio_packaging_mode(manifest[key])):
        raise ValueError('EXPORT_AUDIO_PACKAGING_MODE_MISMATCH')
    return manifest[key]


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode('utf-8')).hexdigest()


def _component(value):
    text = str(value)
    if not text or text in ('.', '..') or re.search(r'[<>:"/\\|?*\x00-\x1f]', text):
        raise ValueError('Unsafe delivery name: ' + text)
    return text


def _designed_image_name(item, code):
    if re.fullmatch(r'[CGSPA][1-9]\d*',str(code)):
        name=item.get('proposed_filename')
        if name: return _component(name)
        short=item.get('short_name') or item.get('name')
        version=item.get('version') or 'v01'
        if not isinstance(short,str) or not short or not re.fullmatch(r'v[0-9]{2,}',str(version)):
            raise ValueError('IMAGE_DESIGN_NAME_REQUIRED: '+str(code))
        return _component(code+'_'+short+'_'+version+(item.get('planned_extension') or '.png'))
    name = item.get('proposed_filename') or item.get('name')
    if not isinstance(name, str) or not name.strip():
        raise ValueError('IMAGE_DESIGN_NAME_REQUIRED: ' + str(code))
    name = _component(name.strip())
    if not Path(name).suffix:
        name += '.png'
    prefix = _component(code) + '_'
    return name if name.startswith(prefix) else prefix + name


def _source_delivery_name(code, source):
    name=_component(Path(source).name)
    return name if re.fullmatch(r'[CGSPA][1-9]\d*',str(code)) and name.startswith(str(code)+'_') else _component(code) + '_' + name


def _image_status_label(resolution_status):
    return {'text_option_pending': '方案待决', 'candidate_fit_pending': '候选适配待核'}.get(resolution_status, '待补')


def _task(api, project_path):
    p, project, rp, resources, bp, batch = api.read_task(project_path)
    project['_path'] = str(p)
    return p, project, rp, resources, batch


def adopted_ready(api, project_path, continuation):
    if continuation.get('status') != 'adopted':
        return False
    # Match the source/provenance gate before showing adoption in a draft export.
    try:
        p, project, _, _, _, batch = api.read_task(project_path)
        source = continuation.get('from')
        segments = batch.get('segments', [])
        source_index = next((i for i, seg in enumerate(segments) if seg['id'] == source), None)
        current_indices = [i for i, seg in enumerate(segments) if seg.get('continuation') == continuation]
        provenance = continuation.get('provenance', {})
        if (not project.get('project_id') or continuation.get('use') is not True
                or source_index is None or not any(source_index < i for i in current_indices)
                or not isinstance(provenance, dict)
                or provenance.get('project_id') != project['project_id']
                or provenance.get('role') != 'generated_adopted_tail'
                or provenance.get('source_segment') != source):
            return False
        observation = project.get('sources', {}).get('observations')
        if observation:
            if not _reference_current(api, observation, Path(p).parent):
                return False
            ledger = api.load(api.resolve(observation, Path(p).parent))
            source_hashes = {str(f.get('evidence', {}).get('sha256', '')).lower()
                             for f in ledger.get('items', []) if f.get('basis_type') == 'source_frame'}
            if str(continuation.get('frame', {}).get('sha256', '')).lower() in source_hashes:
                return False
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False
    for key in ('video', 'frame', 'adoption_evidence'):
        ref = continuation.get(key)
        if not isinstance(ref, dict) or not ref.get('path') or not ref.get('sha256'):
            return False
        path = api.resolve(ref, Path(project_path).parent)
        if not path.is_file() or api.digest(path).lower() != ref['sha256'].lower():
            return False
    return True


def _reference_current(api, ref, base):
    if not isinstance(ref, dict) or not ref.get('path') or not ref.get('sha256'):
        return False
    path = api.resolve(ref, base)
    return path.is_file() and api.digest(path).lower() == str(ref['sha256']).lower()


def _asset_ready(api, item, source, sha, base):
    """Conservative display readiness, including the real duration and current review evidence."""
    if item.get('selection') != 'adopted':
        return False
    for kind in ('technical', 'auditory' if item.get('kind') == 'audio' else 'visual'):
        review = item.get('reviews', {}).get(kind, {})
        if (review.get('status') != 'pass' or str(review.get('subject_sha256', '')).lower() != sha.lower()
                or not review.get('reviewer') or not review.get('scope')
                or not _reference_current(api, review.get('evidence'), base)):
            return False
    if item.get('kind') != 'audio':
        return True
    from voice_video import CONTRACT, decoded_duration_matches, sample_duration_limit
    limit = sample_duration_limit(item)
    if source.suffix.lower() == '.wav':
        try:
            with wave.open(str(source), 'rb') as audio:
                count, rate = audio.getnframes(), audio.getframerate()
                if rate <= 0 or count <= 0 or count / rate > limit:
                    return False
                # A valid header alone must not accept an empty or truncated payload.
                return len(audio.readframes(count)) == count * audio.getnchannels() * audio.getsampwidth()
        except (OSError, EOFError, wave.Error, ValueError, ZeroDivisionError):
            return False
    duration = item.get('duration_seconds')
    probe = item.get('reviews', {}).get('technical', {}).get('probe', {})
    measured = probe.get('duration_seconds') if isinstance(probe, dict) else None
    def seconds(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 < value <= limit
    return (seconds(duration) and seconds(measured) and abs(duration - measured) <= 1e-6
            and isinstance(probe.get('tool'), str) and bool(probe['tool'].strip())
            and (item.get('sample_contract') != CONTRACT or decoded_duration_matches(probe, duration)))


def _continuation(seg, batch, text):
    c = seg.get('continuation', {})
    if type(c.get('use')) is not bool:
        raise ValueError('CONTINUATION_DECISION_REQUIRED:' + seg['id'])
    source = next((s for s in batch['segments'] if s['id'] == c.get('from')), None)
    line = next((s[len('延续画面：'):] for s in text.splitlines() if s.startswith('延续画面：')), '')
    cuts, elapsed = [], 0
    for i, sh in enumerate(seg.get('shots', []), 1):
        if sh.get('photography', {}).get('relation') == 'cut':
            cuts.append('分镜%02d（%s秒）' % (i, prompt_presentation.seconds_text(elapsed)))
        elapsed += sh['duration']
    entry = c.get('edit_plan', {}).get('entry_relation')
    entry = {'continue': '首镜承接前镜', 'cut': '首镜切换取景'}.get(entry, '首镜按正文设计')
    return {'judgment': '计划使用尾帧' if c.get('use') else '不使用尾帧',
            'source': ('第%s集 %s段' % (source['episode'], source['label'])) if c.get('use') and source else ('来源待核' if c.get('use') else '无'),
            'reason': c.get('reason') or '待核',
            'opening_and_cuts': entry + '；计划切镜：' + ('、'.join(cuts) or '本段无切点，跨段累计连续摄影时长'),
            'status': ('已采用' if c.get('status') == 'adopted' else '待生成' if c.get('status') == 'planned' else '待核') if c.get('use') else '不适用',
            'rendered': line}


def _rows(api, p, rp, project, resources, batch, seg, *, package_registered_audio=False):
    """Classify from original route/resource facts, never presentation status strings."""
    audio_packaging_mode(package_registered_audio)
    result = []
    routes = {r['id']: r for r in resources.get('voice_routes', [])}
    used_voices = set(generation_voice_ids(project, batch, [seg]))
    routes = [routes[v] for v in used_voices]
    items = {r['id']: r for r in api.effective_items(resources) + resources.get('pending_images', [])}
    names = None
    for row in api.segment_rows(project, resources, batch, seg):
        if row.get('reference_role') == 'handoff' or row['kind'] == 'continuation':
            continue
        record = {'code': row['code'], 'kind': row['kind'], 'resource_id': row.get('resource_id'),
                  'file': None, 'source': None, 'sha256': None, 'state': 'missing', 'generation_ready': False}
        item = items.get(row.get('resource_id'), {})
        record['execution_name'] = item.get('name') or row.get('name')
        record['selection'] = row.get('status')
        source = None
        if row['kind'] == 'audio':
            if names is None:
                names = api.load(api.resolve(project['sources']['names'], p.parent))
            person = names.get(row.get('entity_id'), {})
            name = (reference_text.production_name(person, production_language(project))
                    or row.get('name') or row.get('entity_id'))
            if name:
                record['name'] = reference_text.public_label(person, name, language=production_language(project))
        if row.get('file') and (row['kind'] != 'audio' or package_registered_audio):
            source = api.resolve(row['file'], rp.parent)
            if source.is_file():
                sha = api.digest(source)
                if row['file'].get('sha256') and sha.lower() != row['file']['sha256'].lower():
                    raise ValueError('Delivery source changed: ' + row['code'])
                record.update(source=str(source), sha256=sha, state='present')
                if row['kind'] != 'audio' and item.get('proposed_filename'):
                    record['design_name'] = _designed_image_name(item, row['code'])
                # Explicit packaging checks bytes; text references never enter this Audio branch.
                record['generation_ready'] = item.get('kind') != 'audio' and bool(_asset_ready(api, item, source, sha, rp.parent))
                if row['kind']=='audio':
                    involved = [route for route in routes if route.get('entity_id') == row.get('entity_id')
                                and route.get('code') == row.get('code')]
                    record['generation_ready'] = record['generation_ready'] and bool(involved) and all(
                        route.get('state')=='available' and route.get('resource_id')==row.get('resource_id') for route in involved)
            elif row['kind']=='audio' and package_registered_audio and enabled(project):
                raise ValueError('Delivery source missing: ' + row['code'])
        elif not row.get('resource_id'):
            # Temporary visual identities and described single-segment voices need no media.
            if row['kind'] in ('character', 'animal'):
                record['state'] = 'description'
                record['generation_ready'] = True
            elif row['kind'] == 'audio':
                route = next((v for v in routes if v.get('entity_id') == row.get('entity_id')), {})
                single = api.single_segment(route.get('entity_id'), batch, names)
                if single and route.get('state') == 'described' and route.get('design', {}).get('mode', 'description_only') == 'description_only':
                    record['state'] = 'description'
                    record['generation_ready'] = True
        if row['kind'] == 'audio' and record['state'] == 'missing':
            record['state'] = 'reference'
        if record['state'] == 'missing' and row['kind'] in ('character', 'animal', 'scene', 'prop', 'group'):
            item = items.get(row.get('resource_id'), {})
            record['design_name'] = (_designed_image_name(item, row['code']) if item.get('proposed_filename') or source is None
                                     else _source_delivery_name(row['code'], source))
            record['resolution_status'] = item.get('resolution_status')
        result.append(record)
    c = seg.get('continuation', {})
    if c.get('use'):
        row = {'code': '尾帧依赖', 'kind': 'continuation', 'resource_id': None,
               'file': None, 'source': None, 'sha256': None, 'state': 'planned', 'generation_ready': False}
        if c.get('status') == 'adopted':
            row['state'] = 'missing'
            if c.get('frame') and adopted_ready(api, p, c):
                source = api.resolve(c['frame'], p.parent)
                if source.is_file():
                    sha = api.digest(source)
                    if c['frame'].get('sha256') and sha.lower() != c['frame']['sha256'].lower():
                        raise ValueError('Adopted frame changed: ' + seg['id'])
                    row.update(source=str(source), sha256=sha, state='present')
                    row['generation_ready'] = True
        result.append(row)
    return result


def _voice_tasks(resources, segments, *, project=None, batch=None):
    """One primary design per person; other source routes/variants remain intact."""
    used = set(generation_voice_ids(project, batch or {}, segments))
    tasks = {}
    for route in resources.get('voice_routes', []):
        if route.get('id') in used:
            tasks.setdefault(route['entity_id'], []).append(route)
    return [sorted(routes, key=lambda r: (voice_sample_archived(r),
                                        r.get('design', {}).get('mode', 'description_only') == 'description_only'))
            for routes in tasks.values()]


def _voice_image_rows(api, rp, resources, segments, *, project=None, batch=None):
    """Sample-only references stay out of drama shots and their mapping rows."""
    used = set(generation_voice_ids(project, batch or {}, segments))
    rows=[]
    for route in resources.get('voice_routes', []):
        if route.get('id') not in used:
            continue
        if route.get('design', {}).get('mode') == 'description_only' or voice_sample_archived(route):
            continue
        if dialogue_only(project) and not voice_samples(route, project):
            continue
        for item in voice_sample_images(route,resources):
            rid=item.get('id')
            if item.get('entity_id')!=route.get('entity_id') or item.get('kind') not in ('character','animal'):
                raise ValueError('Voice sample image identity: '+str(rid))
            row={'code':item.get('code'),'kind':item['kind'],'resource_id':rid,'voice_id':route['id'],
                 'file':None,'source':None,'sha256':None,'state':'missing','generation_ready':False}
            ref=item.get('file')
            source = None
            if isinstance(ref,dict) and ref.get('path'):
                source=api.resolve(ref,rp.parent)
                if source.is_file():
                    sha=api.digest(source)
                    if ref.get('sha256') and sha.lower()!=ref['sha256'].lower():
                        raise ValueError('Delivery source changed: '+str(row['code']))
                    row.update(source=str(source),sha256=sha,state='present',
                        generation_ready=_asset_ready(api,item,source,sha,rp.parent))
                    if item.get('proposed_filename'):
                        row['design_name'] = _designed_image_name(item, row['code'])
            if row['state'] == 'missing':
                row['design_name'] = (_designed_image_name(item, row['code']) if item.get('proposed_filename') or source is None
                                      else _source_delivery_name(row['code'], source))
                row['resolution_status'] = item.get('resolution_status')
            rows.append(row)
    return rows


def _episode_files(api, p, rp, project, resources, batch, segments, *, voice_rows=None, media_folder=None, package_registered_audio=False, rows_by_segment=None):
    if rows_by_segment is None:
        rows_by_segment = {s['id']: _rows(api, p, rp, project, resources, batch, s, package_registered_audio=package_registered_audio) for s in segments}
    # Code prefix disambiguates equal basenames; content duplicates share one file per episode.
    names, used_names, bindings, files = {}, {}, {}, {}
    episode = _component(segments[0]['episode'])
    records=[(s['id'],r) for s in segments for r in rows_by_segment[s['id']]]
    records.extend(('voice-'+r['voice_id'],r) for r in voice_rows or [])
    for sid, row in sorted(records,
                           key=lambda pair: (pair[1]['code'], pair[0])):
        if row['state'] != 'present':
            continue
        key = ('音频' if row['kind'] == 'audio' else '图片', row['sha256'], row.get('design_name'))
        code_key = row['code'] if row['kind'] != 'continuation' else '尾帧_' + _component(sid)
        if row['kind'] != 'continuation':
            old = bindings.setdefault(code_key, key)
            if old != key:
                raise ValueError('Same code refers to different files: ' + code_key)
        if key not in names:
            name = row.get('design_name') or _source_delivery_name(code_key, row['source'])
            if row.get('design_name') and Path(name).suffix.lower() != Path(row['source']).suffix.lower():
                raise ValueError('IMAGE_DESIGN_EXTENSION_MISMATCH: ' + code_key)
            collision = (key[0], name.casefold())
            if collision in used_names and used_names[collision] != key:
                name = Path(name).stem + '_' + row['sha256'][:12] + Path(name).suffix
            used_names[(key[0], name.casefold())] = key
            names[key] = ((Path(media_folder)/name).as_posix() if media_folder is not None else
                          '第%s集/%s/%s' % (episode, key[0], name))
            files[names[key]] = {'kind': 'media', 'source': Path(row['source'])}
        row['file'] = names[key]
    return rows_by_segment, files


def _public_row(row):
    result = {k: row[k] for k in ('code', 'kind', 'resource_id', 'file', 'sha256', 'state', 'generation_ready')}
    if row.get('name'):
        result['name'] = row['name']
    if row.get('existing_filenames'):
        result['existing_filenames'] = row['existing_filenames']
    if row.get('design_name'):
        result['design_name'] = row['design_name']
        result['resolution_status'] = row.get('resolution_status')
    return result


def _identity_pending(resources, seg, rows, *, project=None, batch=None):
    ids = {r.get('resource_id') for r in rows} - {None}
    entities = {r.get('entity_id') for r in resources.get('items', []) if r.get('id') in ids}
    voices = set(generation_voice_ids(project, batch or {}, [seg]))
    entities.update(r.get('entity_id') for r in resources.get('voice_routes', []) if r.get('id') in voices)
    for sh in seg.get('shots', []):
        entities.update(sh.get('visible_ids', []))
        entities.update(sh.get('visibility', {}).get('offscreen_ids', []))
    entities.discard(None)
    for conflict in resources.get('identity_conflicts', []):
        if conflict.get('status') == 'resolved':
            continue
        scoped = conflict.get('segments')
        if scoped and seg['id'] not in scoped:
            continue
        resource_ids = set(conflict.get('resource_ids', [])) | {conflict.get('resource_id')}
        if (scoped or conflict.get('entity_id') in entities or ids & resource_ids
                or not (conflict.get('entity_id') or resource_ids - {None})):
            return True
    return False


def _sentence_spans(text):
    """Display boundaries only; ambiguous punctuation stays a labelled source group."""
    if re.search(r'\.\.\.|…|\b(?:[A-Za-z]\.){2,}', text):
        return [(0, len(text), True)] if text else []
    start, result = 0, []
    abbreviations = {'sr', 'sra', 'srta', 'dr', 'dra', 'mr', 'mrs', 'ms', 'prof', 'ud', 'uds', 'p', 'ej', 'av', 'pág', 'núm', 'ee', 'uu'}
    for match in re.finditer(r'[.!?。！？]+[\"\'»”’\)\]]*\s*', text):
        mark, end = match.group(), match.end()
        if text[match.start()] == '.':
            token = re.search(r'(\w+)$', text[:match.start()])
            if (token and token.group().casefold() in abbreviations
                    or text[match.start()-1:match.start()].isdigit() and text[match.start()+1:match.start()+2].isdigit()):
                continue
        if end < len(text) and text[match.start()] in '.!?' and text[end].islower():
            continue  # Quoted speech with a following attribution, not a new source sentence.
        result.append((start, end, False))
        start = end
    if start < len(text):
        result.append((start, len(text), False))
    return result


def segment_voice_tags(project, routes, batch, seg):
    return {vid: routes[vid].get('code') or 'voice' + chr(65+i)
            for i, vid in enumerate(generation_voice_ids(project, batch, [seg]))}


def _speech_plan_table(project, resources, batch, seg, names, *, plan=None):
    """One derived reading table, deliberately outside every copyable prompt."""
    if prompt_presentation.version(project) != 3:
        return ''
    if plan is None:
        plan = project_segment(batch, seg, project=project)
    routes = {route['id']: route for route in resources['voice_routes']}
    tags = segment_voice_tags(project, routes, batch, seg)
    rows = list(plan['rows'])
    offsets, elapsed = {}, 0.0
    for index, shot in enumerate(seg['shots'], 1):
        offsets[index] = elapsed
        elapsed += shot['duration']
    # Onset-mode OS is already projected as a sentence above.
    extra_rows = [] if prompt_presentation.narration_onsets(project) else script_rows(
        batch, [seg['episode']], names=names, project=project)
    for source in extra_rows:
        mappings = [m for m in source.get('mappings', []) if m['segment'] == seg['id']]
        if source.get('type') != 'os' or not mappings:
            continue
        windows = [(offsets[m['shot']] + m['window_start'], offsets[m['shot']] + m['window_end'])
                   for m in mappings if all(isinstance(m.get(k), (int, float))
                   and not isinstance(m.get(k), bool) for k in ('window_start', 'window_end'))]
        rows.append(dict(source, speaker_ids=source.get('speakers', [source.get('speaker')]),
            voice_ids=voice_ids(mappings[0]), window_start=windows[0][0] if len(windows) == len(mappings) else None,
            window_end=windows[-1][1] if len(windows) == len(mappings) else None))
    rows.sort(key=lambda row: row['window_start'] if row.get('window_start') is not None else float('inf'))
    body = '<h4>参考台本（计划）</h4>'
    if not rows:
        return body + '<p>本段无台词或旁白。</p>'
    scope_title = '声型、真实发声者及用途' if dialogue_only(project) else '声型、真实发声者与Audio'
    body += '<table class="speech-plan"><thead><tr><th>计划声窗（本段0秒起）</th><th>' + scope_title + '</th><th>完整原句</th></tr></thead><tbody>'
    language = production_language(project)
    for row in rows:
        timing = ('—'.join(prompt_presentation.seconds_interval(row['window_start'], row['window_end'])) + '秒'
                  if row.get('window_start') is not None and row.get('window_end') is not None else '待补计划')
        labels = []
        for identity, vid in zip(row['speaker_ids'], row['voice_ids']):
            name = reference_text.production_name(names[identity], language)
            name = reference_text.public_label(names[identity], name, language=language)
            labels.append(name + '（后配）' if dialogue_only(project) and row['type'] in ('vo', 'os')
                          else name + ' ' + tags[vid])
        kind = {'vo':'旁白VO', 'os':'内心OS', 'dialogue':'对白', 'offscreen':'画外对白'}[row['type']]
        body += '<tr>' + ''.join('<td>' + html.escape(value) + '</td>'
            for value in (timing, kind + '｜' + '、'.join(labels), row['text'])) + '</tr>'
    return body + '</tbody></table>'


def _episode_key(value):
    return str(int(value)) if str(value).isdigit() else str(value)


def _selected_segments(project, batch):
    segments = batch['segments']
    if 'target_episodes' not in project:
        return segments
    targets = project['target_episodes']
    if (not isinstance(targets, list) or not targets
            or any(isinstance(ep, bool) or not isinstance(ep, (str, int)) or not str(ep).strip() for ep in targets)):
        raise ValueError('EXPORT_TARGET_EPISODES_INVALID')
    keys = [_episode_key(ep) for ep in targets]
    available = {_episode_key(seg['episode']) for seg in segments}
    if len(set(keys)) != len(keys) or not set(keys) <= available:
        raise ValueError('EXPORT_TARGET_EPISODES_INVALID')
    return [seg for seg in segments if _episode_key(seg['episode']) in keys]


def script_rows(batch, target_episodes=None, *, names=None, project=None):
    """Derive readable source-to-shot records; never infer words or actual audio timings."""
    units = batch.get('story_units', [])
    public = enabled(project or {}) and isinstance(names, dict)
    language = production_language(project) if public else 'es'
    targets = None if target_episodes is None else {_episode_key(ep) for ep in target_episodes}
    by_id, refs, extra = {}, {}, []
    for unit in units:
        by_id.setdefault(unit.get('id'), []).append(unit)
    last_source, disordered = None, set()
    ranks = {u.get('id'): n for n, u in enumerate(units)}
    for seg in batch.get('segments', []):
        if targets is not None and _episode_key(seg['episode']) not in targets:
            continue
        for n, shot in enumerate(seg.get('shots', []), 1):
            picture = shot.get('picture', '')
            if public:
                picture = reference_text.public_direction_text(picture, names, language=language)
            location = {'segment': seg['id'], 'episode': str(seg['episode']), 'label': seg['label'],
                        'shot': n, 'picture': picture, 'duration': shot.get('duration')}
            if not shot.get('speech'):
                extra.append(dict(location, kind='silent', text='', pending=[]))
            for sp in shot.get('speech', []):
                uid, a, b = sp.get('unit_id'), sp.get('start'), sp.get('end')
                found = by_id.get(uid, [])
                if (len(found) != 1 or found[0].get('type') not in ('vo', 'os', 'dialogue', 'offscreen')
                        or not isinstance(found[0].get('text'), str)
                        or type(a) != int or type(b) != int or not 0 <= a < b <= len(found[0]['text'])):
                    extra.append(dict(location, kind='unknown', text='原句待核（不补写）',
                                      pending=['声音引用缺失、歧义或字符范围无效']))
                    continue
                order = (ranks[uid], a)
                if last_source is not None and order < last_source:
                    disordered.add(uid)
                last_source = order
                mapping = dict(location, start=a, end=b,
                    window_start=sp.get('window_start'), window_end=sp.get('window_end'),
                    performance=sp.get('performance', ''))
                if 'voice_ids' in sp: mapping['voice_ids'] = sp['voice_ids']
                else: mapping['voice_id'] = sp.get('voice_id')
                refs.setdefault(uid, []).append(mapping)
    rows = []
    for unit in units:
        if unit.get('type') not in ('vo', 'os', 'dialogue', 'offscreen'):
            continue
        # Keep wrong-episode source references visible for the existing mismatch finding.
        if targets is not None and _episode_key(unit.get('episode')) not in targets and unit.get('id') not in refs:
            continue
        uid, text = unit.get('id'), unit.get('text', '')
        if not isinstance(text, str):
            continue
        for a, b, ambiguous in _sentence_spans(text):
            linked, coverage = [], [0] * (b-a)
            for ref in refs.get(uid, []):
                left, right = max(a, ref['start']), min(b, ref['end'])
                if left >= right or not text[left:right].strip():
                    continue
                linked.append(dict(ref, fragment=text[left:right]))
                for i in range(left, right):
                    coverage[i-a] += 1
            pending = []
            if not linked:
                pending.append('尚无对应镜头')
            elif any(count == 0 and not text[a+i].isspace() for i, count in enumerate(coverage)):
                pending.append('原句有未对应片段')
            if any(count > 1 and not text[a+i].isspace() for i, count in enumerate(coverage)):
                pending.append('同一原文片段被重复安排')
            if uid in disordered:
                pending.append('原文与镜头顺序待核')
            if len({r['segment'] for r in linked}) > 1:
                pending.append('对应多个生成段，句界待核')
            if len(by_id.get(uid, [])) != 1:
                pending.append('原文引用不唯一')
            episode = str(unit.get('episode') or (linked[0]['episode'] if linked else '待核'))
            if any(_episode_key(r['episode']) != _episode_key(episode) for r in linked):
                pending.append('原稿集数与对应镜头不一致')
            row = {'kind': 'speech', 'unit_id': uid, 'start': a, 'end': b, 'text': text[a:b],
                   'speaker': unit.get('speaker'), 'type': unit.get('type'),
                   'episode': episode, 'source_group': ambiguous,
                   'mappings': linked, 'pending': pending}
            if 'speakers' in unit: row['speakers'] = unit['speakers']
            rows.append(row)
    return rows + extra


def script_reading(batch, names, target_episodes=None, rows=None, *, language='es', project=None,
                   source_unit_ids=None):
    """Whole adopted turns/actions; Chinese text is never aligned by punctuation."""
    language = production_language({'production_language': language})
    title_field, tone_field, name_field = 'episode_title_' + language, 'tone_' + language, 'name_' + language
    label = {'en': '英文', 'es': '西语'}.get(language, language)
    rows = script_rows(batch, target_episodes, names=names, project=project) if rows is None else rows
    targets = None if target_episodes is None else {_episode_key(ep) for ep in target_episodes}
    referenced = {r.get('unit_id') for r in rows}
    actions = {}
    units = {unit.get('id'): unit for unit in batch.get('story_units', [])}
    for seg in batch.get('segments', []):
        if targets is not None and _episode_key(seg['episode']) not in targets:
            continue
        for n, shot in enumerate(seg.get('shots', []), 1):
            errors = source_context_errors(shot, units, seg['episode'])
            if errors:
                raise ValueError('SOURCE_CONTEXT:' + str(errors))
            picture = shot.get('picture', '')
            if enabled(project or {}):
                picture = reference_text.public_direction_text(picture, names, language=language)
            for uid in dict.fromkeys(shot.get('action_ids', []) + shot.get('source_context_ids', [])):
                mapping = {'segment': seg['id'], 'episode': str(seg['episode']),
                    'label': seg['label'], 'shot': n, 'picture': picture}
                if uid not in shot.get('action_ids', []):
                    mapping['source_role'] = 'context'
                actions.setdefault(uid, []).append(mapping)
    result = []
    counts = {}
    for unit in batch.get('story_units', []):
        counts[unit.get('id')] = counts.get(unit.get('id'), 0) + 1
    for unit in batch.get('story_units', []):
        uid, kind = unit.get('id'), unit.get('type')
        if source_unit_ids is not None and uid not in source_unit_ids:
            continue
        if kind not in ('action', 'dialogue', 'offscreen', 'vo', 'os'):
            continue
        if targets is not None and _episode_key(unit.get('episode')) not in targets and uid not in referenced and uid not in actions:
            continue
        validate_unit_language(unit, language)
        sentences = [r for r in rows if r.get('unit_id') == uid]
        mappings = actions.get(uid, []) if kind == 'action' else [m for r in sentences for m in r['mappings']]
        persons = [names.get(identity, {}) for identity in speaker_ids(unit)]
        person = names.get(unit.get('speaker'), {})
        pending = []
        record = {key: unit.get(key, '') for key in ('episode', 'scene_id', 'scene_heading', 'scene_heading_zh',
            'episode_title_zh', title_field, 'source_pointer', 'text', 'text_zh', 'tone_zh', tone_field)}
        record.update(unit_id=uid, kind='action' if kind == 'action' else 'turn', type=kind,
            speaker=unit.get('speaker'), name_zh=person.get('name_zh') or person.get('zh', ''),
            sentences=sentences, mappings=mappings)
        record[name_field] = '、'.join(x.get(name_field) or x.get('name', '') for x in persons) if len(persons) > 1 else (person.get(name_field) or person.get('name', ''))
        if len(persons) > 1: record['name_zh'] = '、'.join(x.get('name_zh') or x.get('zh', '') for x in persons)
        if enabled(project or {}):
            record['name_zh'] = ('、'.join(reference_text.public_label(x, x.get('name_zh') or x.get('zh', ''), language='zh') for x in persons) if len(persons)>1 else reference_text.public_label(person, record['name_zh'], language='zh'))
            record[name_field] = ('、'.join(reference_text.public_label(x, x.get(name_field) or x.get('name', ''), language=language) for x in persons) if len(persons)>1 else reference_text.public_label(person, record[name_field], language=language))
        if 'speakers' in unit:
            missing_zh = [identity for identity, entry in zip(speaker_ids(unit), persons)
                          if not isinstance(entry.get('name_zh') or entry.get('zh'), str)
                          or not (entry.get('name_zh') or entry.get('zh')).strip()]
            if missing_zh:
                labels = []
                for identity, entry in zip(speaker_ids(unit), persons):
                    label = entry.get('name_zh') or entry.get('zh')
                    if identity in missing_zh:
                        label = '中文姓名待核'
                    elif enabled(project or {}):
                        label = reference_text.public_label(entry, label, language='zh')
                    labels.append(label)
                record['name_zh'] = '、'.join(labels)
                pending.append('中文全名或称谓待核（缺少：' + '、'.join(missing_zh) + '）')
        if language != 'es':
            record['production_language'] = language
        for field, field_label in [('text_zh', '中文译文'), ('episode_title_zh', '中文集名'),
                (title_field, label + '集名'), ('scene_heading_zh', '中文场景'), ('scene_heading', label + '场景'),
                ('source_pointer', '采用源锚')]:
            if not isinstance(record[field], str) or not record[field].strip():
                pending.append(field_label + '待核（采用源未提供）')
        if kind != 'action':
            for field, field_label in [('name_zh', '中文全名或称谓'), (name_field, label + '全名或称谓')]:
                if not isinstance(record[field], str) or not record[field].strip():
                    pending.append(field_label + '待核（采用源未提供）')
            if bool(record['tone_zh']) != bool(record[tone_field]):
                pending.append((label if record['tone_zh'] else '中文') + '语气待核（采用源未提供）')
        if counts[uid] != 1:
            pending.append('原文引用不唯一')
        if not mappings:
            pending.append('尚无对应镜头')
        if any(_episode_key(m['episode']) != _episode_key(unit.get('episode')) for m in mappings):
            pending.append('原稿集数与对应镜头不一致')
        record['pending'] = pending
        result.append(record)
    return result


def script_reading_subject(batch, names, segment_id, *, language='es', project=None):
    """Only source reading data actually used by this segment enters its review."""
    rows = script_rows(batch, names=names, project=project)
    used = {row.get('unit_id') for row in rows if any(m['segment'] == segment_id for m in row.get('mappings', []))}
    used.update(uid for seg in batch.get('segments', []) if seg['id'] == segment_id
                for shot in seg.get('shots', []) for uid in shot.get('action_ids', []) + shot.get('source_context_ids', []))
    # Keep the complete source universe for validation and all actual cross-links.
    # Only the returned reading rows are scoped to the reviewed segment.
    return [r for r in script_reading(batch, names, rows=rows, language=language, project=project,
                                    source_unit_ids=used)
            if any(m['segment'] == segment_id for m in r['mappings'])]


def _script_location(row):
    return '<a href="#prompt-%s">第%s集 %s段·镜%02d</a>' % (
        quote(row['segment']), html.escape(str(row['episode'])), html.escape(row['label']), row['shot'])


def _reading_html(reading, rows, names, episodes, *, language='es', project=None):
    language = production_language({'production_language': language})
    label = {'en': '英文', 'es': '西语'}.get(language, language)
    title_field, tone_field, name_field = 'episode_title_' + language, 'tone_' + language, 'name_' + language
    groups = {_episode_key(ep): str(ep) for ep in episodes}
    for row in reading + rows:
        groups.setdefault(_episode_key(row['episode']), str(row['episode']))
    esc = lambda value: html.escape(str(value or ''))
    body = '<section id="mini-script"><h2>双语小剧本</h2><p>采用原稿的完整话轮与动作；展开查看当前提示词的计划对应，实际音画效果待核。</p><nav>'
    body += ' · '.join('<a href="#script-episode-%s">第%s集</a>' % (n, esc(ep)) for n, ep in enumerate(groups.values())) + '</nav>'
    modes = {'vo': '旁白 / VO', 'os': '内心声 / OS', 'dialogue': '对白 / diálogo', 'offscreen': '画外对白 / diálogo fuera de campo'}
    if language == 'en':
        modes.update(dialogue='对白 / dialogue', offscreen='画外对白 / offscreen dialogue')
    elif language != 'es':
        modes.update(dialogue='对白', offscreen='画外对白')
    for n, (key, ep) in enumerate(groups.items()):
        selected = [r for r in reading if _episode_key(r['episode']) == key]
        first = selected[0] if selected else {}
        title_zh = first.get('episode_title_zh') or '中文集名待核'
        prefix = re.match(r'^\s*第(\d+)集[：:]\s*', title_zh)
        if prefix and _episode_key(prefix.group(1)) == key:
            title_zh = title_zh[prefix.end():] or title_zh
        title = first.get(title_field) or label + '集名待核'
        if language in ('en', 'es'):
            prefix = re.match(r'^\s*' + ('Episode' if language == 'en' else 'Episodio') + r'\s+(\d+)\s*[：:]\s*', title, re.IGNORECASE)
            if prefix and _episode_key(prefix.group(1)) == key and title[prefix.end():].strip():
                title = title[prefix.end():]
        body += '<section id="script-episode-%s"><h3>第%s集：%s<br>%s %s: %s</h3>' % (
            n, esc(ep), esc(title_zh), ('Episode' if language == 'en' else 'Episodio' if language == 'es' else '第'),
            esc(ep), esc(title))
        scene, scene_number = None, 0
        for turn in selected:
            current = (turn['scene_id'], turn['scene_heading_zh'], turn['scene_heading'])
            if current != scene:
                scene_number += 1
                episode_number = str(int(ep)) if ep.isdigit() else ep
                heading = turn['scene_heading_zh'] or '中文场景待核'
                numbered = re.match(r'^\s*(\d+)\s*[-－—–]\s*(\d+)(?=\D|$)', heading)
                if not numbered:
                    source_number = str(turn.get('scene_id') or '').strip()
                    if not re.fullmatch(r'\d+\s*[-－—–]\s*\d+', source_number):
                        source_number = '%s-%s' % (episode_number, scene_number)
                    heading = '%s %s' % (source_number, heading)
                body += '<h4>%s<br>%s</h4>' % (esc(heading), esc(turn['scene_heading'] or label + '场景待核'))
                scene = current
            body += '<article class="script-%s" data-unit="%s" data-source="%s">' % (turn['kind'], esc(turn['unit_id']), esc(turn['source_pointer']))
            if turn['kind'] == 'turn':
                speaker_label = '%s / %s（%s' % (esc(turn['name_zh'] or '中文全名或称谓待核'), esc(turn[name_field] or label + '全名或称谓待核'), modes[turn['type']])
                if turn['tone_zh'] or turn[tone_field]:
                    speaker_label += '；%s / %s' % (esc(turn['tone_zh'] or '中文语气待核'), esc(turn[tone_field] or label + '语气待核'))
                body += '<p class="script-speaker"><strong>' + speaker_label + '）</strong></p>'
            prefix = '△ ' if turn['kind'] == 'action' else ''
            body += '<p lang="%s" style="white-space:pre-wrap">%s%s</p><p lang="zh" style="white-space:pre-wrap">%s%s</p>' % (
                language, prefix, esc(turn['text']), prefix, esc(turn['text_zh'] or '中文译文待核（采用源未提供）'))
            if turn['pending']:
                body += '<p><strong>待核：%s</strong></p>' % esc('；'.join(turn['pending']))
            body += '<details><summary>展开逐句提示词对应</summary><p>来源锚：%s</p>' % esc(turn['source_pointer'] or '待核')
            if turn['kind'] == 'action':
                body += '<ul>' + ''.join('<li>%s%s<br>画面：%s</li>' % (_script_location(m),
                    '（状态呈现）' if m.get('source_role') == 'context' else '', esc(m['picture'])) for m in turn['mappings']) + '</ul>'
            else:
                for row in turn['sentences']:
                    labels = []
                    for identity in row.get('speakers', [row['speaker']]):
                        entry = names.get(identity, {})
                        label = reference_text.production_name(entry, language)
                        if enabled(project or {}): label = reference_text.public_label(entry, label or '', language=language)
                        labels.append(label or '发声者待核')
                    person = '、'.join(labels)
                    body += '<div class="script-sentence"><p>%s</p><small>%s／%s</small>' % (esc(row['text']), esc(person), modes[row['type']].split(' / ')[0])
                    if row['source_group']:
                        body += '<p>原文句组（保留原停顿）</p>'
                    if row['pending']:
                        body += '<p><strong>待核：%s</strong></p>' % esc('；'.join(row['pending']))
                    body += '<ul>' + ''.join('<li>%s<br>本镜声音：%s<br>本句表达：%s<br>画面：%s</li>' % (
                        _script_location(m), esc(m['fragment']), esc(m['performance']) if isinstance(m['performance'], str) and m['performance'].strip()
                        else '待核（本句表达缺失）', esc(m['picture'])) for m in row['mappings']) + '</ul></div>'
            body += '</details></article>'
        extra = [r for r in rows if _episode_key(r['episode']) == key and r['kind'] != 'speech']
        if extra:
            body += '<details><summary>无台词画面与待核引用（按提示词镜头顺序）</summary><ul>'
            for row in extra:
                label = '无台词画面' if row['kind'] == 'silent' else '待核：' + '；'.join(row['pending'])
                body += '<li>%s｜%s：%s</li>' % (_script_location(row), esc(label), esc(row['picture']))
            body += '</ul></details>'
        body += '</section>'
    return body + '</section>'


def _script_html(rows, names, episodes, reading=None, *, language='es', project=None):
    if reading is not None:
        return _reading_html(reading, rows, names, episodes, language=language, project=project)
    groups = {_episode_key(ep): ep for ep in episodes}
    for row in rows:
        groups.setdefault(_episode_key(row['episode']), row['episode'])
    body = '<section id="mini-script"><h2>逐句小剧本</h2><p>原剧本与当前提示词的计划对应；不代表实际音画已经验证。原句按剧本顺序列出，句界存疑保留原文句组。</p><nav>'
    body += ' · '.join('<a href="#script-episode-%s">第%s集</a>' % (n, html.escape(ep))
                       for n, ep in enumerate(groups.values())) + '</nav>'
    def location(row):
        return '<a href="#prompt-%s">第%s集 %s段·镜%02d</a>' % (
            quote(row['segment']), html.escape(row['episode']), html.escape(row['label']), row['shot'])
    for n, (key, ep) in enumerate(groups.items()):
        selected = [r for r in rows if _episode_key(r['episode']) == key]
        body += '<section id="script-episode-%s"><h3>第%s集｜逐句对照</h3><table><thead><tr><th>完整原句</th><th>发声者／类型</th><th>对应镜头、实际声音片段与画面</th></tr></thead><tbody>' % (n, html.escape(ep))
        for row in (r for r in selected if r['kind'] == 'speech'):
            labels = []
            for identity in row.get('speakers', [row['speaker']]):
                entry = names.get(identity, {})
                label = entry.get('name') or '发声者待核'
                if enabled(project or {}): label = reference_text.public_label(entry, label, language=language)
                labels.append(label)
            person = '、'.join(labels)
            mode = {'vo': '旁白', 'os': '内心声', 'dialogue': '对白', 'offscreen': '画外对白'}[row['type']]
            mapping = ''.join('<li>%s<br>本镜声音：%s<br>本句表达：%s<br>画面：%s</li>' % (
                location(r), html.escape(r['fragment']),
                html.escape(r['performance']) if isinstance(r['performance'], str) and r['performance'].strip()
                else '待核（本句表达缺失）', html.escape(r['picture'])) for r in row['mappings'])
            note = '<br><strong>待核：%s</strong>' % html.escape('；'.join(row['pending'])) if row['pending'] else ''
            group = '<br><small>原文句组（保留原停顿）</small>' if row['source_group'] else ''
            body += '<tr><td style="white-space:pre-wrap">%s%s</td><td>%s／%s%s</td><td><ul>%s</ul></td></tr>' % (
                html.escape(row['text']), note, html.escape(str(person)), mode, group, mapping)
        body += '</tbody></table>'
        extra = [r for r in selected if r['kind'] != 'speech']
        if extra:
            body += '<h4>无台词画面与待核引用（按提示词镜头顺序）</h4><ul>'
            for row in extra:
                label = '无台词画面' if row['kind'] == 'silent' else '待核：' + '；'.join(row['pending'])
                body += '<li>%s｜%s：%s</li>' % (location(row), html.escape(label), html.escape(row['picture']))
            body += '</ul>'
        body += '</section>'
    return body + '</section>'


def _record(api, project, resources, batch, seg, rows, script=None, reading=None):
    text = api.render_segment(project, resources, batch, seg)
    if script is None or reading is None:
        names = api.load(api.resolve(project['sources']['names'], Path(project['_path']).parent))
    script = script_rows(batch, project.get('target_episodes'), names=names, project=project) if script is None else script
    if reading is None:
        reading = script_reading(batch, names, project.get('target_episodes'), script,
            language=production_language(project), project=project)
    data = {'segment': seg['id'], 'prompt': text, 'mapping': [_public_row(r) for r in rows],
            'continuation': _continuation(seg, batch, text),
            'mini_script': [r for r in script if r.get('segment') == seg['id']
                            or any(m['segment'] == seg['id'] for m in r.get('mappings', []))],
            'script_reading': [r for r in reading if any(m['segment'] == seg['id'] for m in r['mappings'])],
            'media': [{'path': r['file'], 'sha256': r['sha256']} for r in rows if r['file']],
            'generation_pending': any(not r['generation_ready'] for r in rows) or _identity_pending(resources, seg, rows, project=project, batch=batch)}
    c = seg.get('continuation', {})
    if c.get('use') and c.get('status') == 'adopted' and not adopted_ready(api, project['_path'], c):
        data['continuation']['status'] = '待核'
    data['subject_sha256'] = _hash(data)
    return data


def segment_record(api, project_path, seg, *, package_registered_audio=False):
    p, project, rp, resources, batch = _task(api, project_path)
    sid = seg if isinstance(seg, str) else seg['id']
    current = next(s for s in batch['segments'] if s['id'] == sid)
    segments = [s for s in batch['segments'] if s['episode'] == current['episode']]
    rows, _ = _episode_files(api, p, rp, project, resources, batch, segments, package_registered_audio=package_registered_audio)
    return _record(api, project, resources, batch, current, rows[sid])


def _mapping(rows, *, image_references=False, files_only=False):
    lines = []
    for r in rows:
        if r['state'] == 'planned' or files_only and r['state'] == 'description':
            continue
        if r['file']:
            value = '<a href="%s">%s</a>' % (quote(r['file'], safe='/'), html.escape(Path(r['file']).name))
        else:
            value = {'reference': '引用音频', 'description': '文字描述（无独立文件）', 'planned': '计划依赖，待生成并采用（无文件）',
                     'unselected': '待选（已有文件：'+'、'.join(r.get('existing_filenames',[]))+'）'}.get(r['state'], '待补（无文件）')
            if image_references and r.get('design_name') and r['state'] == 'missing':
                label = _image_status_label(r.get('resolution_status'))
                value = r['design_name'] + '（' + label + '）'
            elif image_references and r['kind'] in ('character', 'animal', 'scene', 'prop', 'group') and r['state'] not in ('description', 'reference'):
                value = '图片引用'
            value = html.escape(value)
        if r['kind'] == 'audio' and r.get('name') and r['state'] != 'description':
            value = html.escape(r['name']) + ('；' + value if r['file'] else '')
        line = html.escape(r['code']) + ' = ' + value
        if line not in lines:
            lines.append(line)
    return '<pre>' + ('\n'.join(lines) or '无') + '</pre>'


def _image_summary(resources, names, episodes, episode_plans, voice_media, *, batch=None, project=None):
    """Used image file gaps, not a media-readiness verdict or a new editable inventory."""
    items = {r['id']: r for r in resources.get('items', []) + resources.get('pending_images', [])}
    pending_ids = {r['id'] for r in resources.get('pending_images', [])}
    from workflow_contract import controller_image_requirements
    required = controller_image_requirements(project or {}, resources)
    issues = {}
    def add(row, location):
        if row['kind'] not in ('character', 'animal', 'scene', 'prop', 'group'):
            return
        item = items.get(row.get('resource_id'), {})
        if (row['kind'] in ('character', 'animal') and not item.get('file') and item.get('id') not in required
                and single_segment(item.get('entity_id'), batch or {}, names)):
            return
        status = 'missing' if row['state'] == 'missing' else (
            'selection' if row['state'] == 'present' and item.get('selection') not in (None, 'adopted') else
            'restricted' if row['state'] == 'present' and item.get('current_use_limit') else None)
        if status is None:
            return
        key = (row['code'], row.get('resource_id'), status)
        person = names.get(item.get('entity_id'), {})
        notes = [item[k].strip() for k in ('basis', 'current_use_limit') if isinstance(item.get(k), str) and item[k].strip()]
        usage = item.get('usage')
        if isinstance(usage, list):
            notes.extend(v for v in usage if isinstance(v, str) and v.strip())
        elif isinstance(usage, str) and usage.strip():
            notes.append(usage)
        entry = issues.setdefault(key, {'name': item.get('name') or person.get('name') or '所需图片',
            'design_name': row.get('design_name') or (_designed_image_name(item, row['code']) if status == 'missing' else None),
            'notes': list(dict.fromkeys(notes)), 'locations': [],
            'resolution_status': item.get('resolution_status') if row.get('resource_id') in pending_ids else None})
        if location not in entry['locations']:
            entry['locations'].append(location)
    identity = []
    for ep, segments in episodes.items():
        rows = episode_plans[ep][0]
        for seg in segments:
            location = '第%s集 %s段' % (ep, seg['label'])
            for row in rows[seg['id']]:
                add(row, location)
            if _identity_pending(resources, seg, rows[seg['id']], project=project, batch=batch):
                identity.append(location + '：图片身份或状态对应需确认')
    for row in voice_media:
        add(row, '音色设计')
    # An explicit full-source pending requirement survives a partial export, without inferring from names.
    for item in resources.get('pending_images', []):
        if (item.get('kind') in ('character', 'animal') and not item.get('file') and item.get('id') not in required
                and single_segment(item.get('entity_id'), batch or {}, names)):
            continue
        if item.get('kind') in ('character', 'animal', 'scene', 'prop', 'group') and item.get('code'):
            key = (item['code'], item['id'], 'missing')
            if key not in issues:
                add({'code': item['code'], 'resource_id': item['id'], 'kind': item['kind'], 'state': 'missing'},
                    '全源已登记需求；本批尚未引用')
    resolution_labels = {
        'confirmed_gap': ('已确认图片缺口', '待补（无文件）'),
        'text_option_pending': ('文字方案待决', '文字方案待决（本码无已绑定文件）'),
        'candidate_fit_pending': ('现有候选适配待核', '现有候选适配待核（本码无已绑定文件）')}
    lines, groups = [], {}
    for (code, rid, status), entry in issues.items():
        value = {'missing': '待补（无文件）', 'selection': '已有图片，采用或状态需确认',
                 'restricted': '已有图片，须核适用范围'}[status]
        resolution = (entry['resolution_status'] if status == 'missing' and isinstance(entry['resolution_status'], str)
                      and entry['resolution_status'] in resolution_labels else None)
        if resolution:
            value = resolution_labels[resolution][1]
        detail = entry['name'] + ('；需求及限制：' + '；'.join(entry['notes']) if entry['notes'] else '')
        if status == 'missing':
            value = entry['design_name'] + '（' + _image_status_label(resolution) + '）' + '；' + value
        line = code + ' = ' + value + '；' + detail + '；涉及：' + '、'.join(entry['locations'])
        lines.append(line)
        groups.setdefault(resolution, []).append(line)
    lines.extend(dict.fromkeys(identity))
    if any(key in resolution_labels for key in groups):
        body = '<section id="missing-images"><h2>缺图与图片核对汇总</h2>'
        for key, (title, _) in resolution_labels.items():
            if key in groups:
                body += '<h3>%s（%s项）</h3><pre>%s</pre>' % (
                    title, len(groups[key]), html.escape('\n'.join(groups[key])))
        other = groups.get(None, []) + list(dict.fromkeys(identity))
        if other:
            body += '<h3>其他图片核对</h3><pre>' + html.escape('\n'.join(other)) + '</pre>'
        return body + '</section>'
    return '<section id="missing-images"><h2>缺图与图片核对汇总</h2><pre>' + html.escape('\n'.join(lines) or '本批已登记且实际引用的图片未发现缺文件；源需求与身份适配仍按实际核对结果。') + '</pre></section>'


def _planned_vo_label(coverage, *, incomplete=False):
    if coverage.get('status') != 'planned_windows_only':
        return '未知'
    vo = coverage['vo']
    seconds = math.fsum(end - start for start, end in vo['covered'])
    if vo['unknown'] or incomplete:
        return '未知（已知计划片段 %s 秒）' % prompt_presentation.seconds_text(seconds) if seconds else '未知'
    return ('%s 秒' % prompt_presentation.seconds_text(seconds)) if seconds else '0 秒（未排旁白）'


def _execution_asset_lines(rows, continuation):
    lines = []
    for row in rows:
        state = row['state']
        name = row.get('name') or row.get('execution_name')
        if row['kind'] == 'continuation':
            name = continuation['source']
            status = {'present': '已采用', 'planned': '待生成采用'}.get(state, '待核')
        elif state == 'present':
            status = '已采用' if row.get('selection') == 'adopted' else '待选'
        elif state == 'reference':
            status = '已采用音色引用（未随包）' if row.get('selection') == 'adopted' else '音色引用'
        elif state == 'description':
            status = '文字描述'
        else:
            status = '待补'
        parts = [row['code'], name, status, row['file'] or row.get('design_name')]
        lines.append('｜'.join(str(part) for part in parts if part))
    return list(dict.fromkeys(lines))


def compile_export(api, project_path, *, package_registered_audio=False):
    audio_packaging_mode(package_registered_audio)
    p, project, rp, resources, batch = _task(api, project_path)
    language = production_language(project)
    files, episodes = {}, {}
    names = api.load(api.resolve(project['sources']['names'], p.parent))
    selected_segments = _selected_segments(project, batch)
    if api.shot_design.enabled(project):
        findings = api.design_sound_findings(selected_segments, names, resources)
        if findings:
            raise api.VisualReferenceError(*findings[0])
    for seg in selected_segments:
        _component(seg['id'])
        if not re.fullmatch(r'[\w.-]+', seg['id']):
            raise ValueError('Unsafe HTML segment id: ' + seg['id'])
        episodes.setdefault(str(seg['episode']), []).append(seg)
    voice_media=_voice_image_rows(api,rp,resources,selected_segments,project=project,batch=batch);episode_plans={}
    for ep,segments in episodes.items():
        rows,media=_episode_files(api,p,rp,project,resources,batch,segments,
            package_registered_audio=package_registered_audio)
        episode_plans[ep]=(rows,media);files.update(media)
    # Sample references reuse the full drama plan; sample-only bytes need one global copy.
    image_files = {}
    def image_key(row):
        return row['sha256'], row.get('design_name')
    for rows, _ in episode_plans.values():
        for segment_rows in rows.values():
            for row in segment_rows:
                if row['state'] == 'present' and row['kind'] in ('character', 'animal', 'scene', 'prop', 'group'):
                    image_files.setdefault(image_key(row), row['file'])
    sample_groups, reserved = {}, set(image_files)
    for row in voice_media:
        if row['state'] != 'present' or image_key(row) in reserved:
            continue
        episode = next(str(seg['episode']) for seg in selected_segments
                       if row['voice_id'] in generation_voice_ids(project, batch, [seg]))
        sample_groups.setdefault(episode, []).append(row)
        reserved.add(image_key(row))
    for ep, sample_rows in sample_groups.items():
        rows, media = _episode_files(api,p,rp,project,resources,batch,episodes[ep],voice_rows=sample_rows,
            package_registered_audio=package_registered_audio, rows_by_segment=episode_plans[ep][0])
        episode_plans[ep]=(rows,media);files.update(media)
        image_files.update((image_key(row), row['file']) for row in sample_rows)
    for row in voice_media:
        if row['state'] == 'present':
            row['file'] = image_files[image_key(row)]
    script = script_rows(batch, project.get('target_episodes'), names=names, project=project)
    reading = script_reading(batch, names, project.get('target_episodes'), script, language=language, project=project)
    navigation = '<nav><a href="#segment-overview">集段总览表</a> · <a href="#mini-script">小剧本</a> · <a href="#voice-design">人物音色设计</a> · <a href="#missing-images">缺图汇总</a> · ' + ' · '.join(
        '<a href="#episode-%s">第%s集</a>' % (quote(ep), html.escape(ep)) for ep in episodes) + '</nav>'
    body, overview = navigation, []
    body += '<section id="voice-design"><h2>人物音色设计</h2><p>现行音色视频样片默认6秒，两句连续表达；按自然语速需要调整。缺音频不影响提示词文字与音色设计交付。实际样本生成后再核时长、音色与采用。</p>'
    for i, routes in enumerate(_voice_tasks(resources, selected_segments, project=project, batch=batch)):
        route = routes[0]
        person = names.get(route.get('entity_id'), {})
        title = reference_text.production_name(person, language) or route.get('entity_id') or '音色'
        if enabled(project):
            title = reference_text.public_label(person, title, language=language)
        reference_rows=[];seen=set();route_ids={r['id'] for r in routes}
        for row in voice_media:
            key = (row['resource_id'], row['sha256'])
            if row['voice_id'] in route_ids and key not in seen:
                seen.add(key);reference_rows.append(row)
        if reference_rows:body+='<h3>'+html.escape(str(title))+' · 音色视频参考图</h3>'+_mapping(reference_rows, image_references=True)
        if route.get('design', {}).get('mode', 'description_only') == 'description_only':
            body += '<h3>%s · 声音描述</h3><p>%s</p>' % (html.escape(str(title)), html.escape(route.get('description', '')))
            continue
        if voice_sample_archived(route):
            body += '<h3>%s · 样片制作方案已封存</h3>' % html.escape(str(title))
            continue
        samples = voice_samples(route, project)
        if not samples:
            body += '<h3>%s · 声音描述</h3><p>%s</p>' % (html.escape(str(title)), html.escape(route.get('description', '')))
            continue
        variant, label, sample = samples[0]
        prompt=(api.voice_prompt(sample,project,resources,names,variant=variant if isinstance(variant,int) else None)
                if 'video' in sample.get('design',{}) or 'sample_video' in sample.get('design',{}) else api.voice_prompt(sample))
        codes = list(dict.fromkeys(r['code'] for r in routes if re.fullmatch(r'Audio\d+', str(r.get('code', '')))))
        target = '、'.join(codes) + ' = ' + str(title) if codes else str(title)
        prompt = '本次生成目标：' + target + '；本人声音主样本，不朗读本行。\n' + prompt
        notice=voice_sample_notice(sample)
        body += '<h3>%s · 主样本%s</h3>%s<button onclick="cp(\'voice-%s\',this)">复制主样本提示词</button><pre id="voice-%s">%s</pre>' % (
            html.escape(target), html.escape(' · '+label if label else ''),
            '<p>'+html.escape(notice)+'</p>' if notice else '', str(i), str(i), html.escape(prompt))
        alternatives = samples[1:] + [sample for other in routes[1:] if not voice_sample_archived(other)
                                      for sample in voice_samples(other, project)]
        if alternatives:
            body += '<details><summary>可选声型（同一本人声线，不另列生成任务）</summary>'
            for n, (variant, label, sample) in enumerate(alternatives):
                text = (api.voice_prompt(sample, project, resources, names, variant=variant if isinstance(variant, int) else None)
                        if 'video' in sample.get('design', {}) or 'sample_video' in sample.get('design', {}) else api.voice_prompt(sample))
                notice = voice_sample_notice(sample)
                body += '<h4>%s%s</h4>%s<pre id="voice-option-%s-%s">%s</pre>' % (
                    html.escape(target), html.escape(' · '+label if label else ''),
                    '<p>'+html.escape(notice)+'</p>' if notice else '', i, n, html.escape(text))
            body += '</details>'
    body += '</section>'
    body += _script_html(script, names, episodes, reading, language=language, project=project)
    coverage = planned_speech_coverage(dict(batch, segments=selected_segments))
    episode_timing = {row['episode']: row for row in coverage.get('episodes', [])}
    segment_timing = {row['segment_id']: row for row in coverage.get('segments', [])}
    unresolved_episodes, unresolved_segments = set(), set()
    for row in script:
        if row.get('type') == 'vo' and row.get('pending'):
            unresolved_episodes.add(_episode_key(row['episode']))
            for mapping in row['mappings']:
                unresolved_episodes.add(_episode_key(mapping['episode']))
                unresolved_segments.add(mapping['segment'])
    for ep, segments in episodes.items():
        rows, media = episode_plans[ep]
        copy_id = 'episode-execution-%s' % len(overview)
        external_narration = dialogue_only(project)
        execution = {'episode': ep}
        if external_narration:
            execution['dialogue_only'] = True
        else:
            execution['planned'] = _planned_vo_label(episode_timing.get(ep, {}),
                                                     incomplete=_episode_key(ep) in unresolved_episodes)
        execution['segments'] = []
        body += '<section id="episode-%s"><h2>第%s集</h2>' % (html.escape(ep, quote=True), html.escape(ep))
        body += ('<button type="button" aria-controls="%s" onclick="copyEpisode(\'%s\',this)">'
                 '复制本集执行内容</button><pre hidden tabindex="0" id="%s"></pre>') % (copy_id, copy_id, copy_id)
        body += '<h3>本集资产对应</h3>'
        all_rows = [r for s in segments for r in rows[s['id']]]
        for title, audio in [('图片', False), ('音频', True)]:
            body += '<h4>' + title + '</h4>' + _mapping([r for r in all_rows if (r['kind'] == 'audio') == audio], image_references=True, files_only=True)
        body += '<nav>' + ' · '.join('<a href="#segment-%s">%s段</a>' % (quote(s['id']), html.escape(s['label'])) for s in segments) + '</nav>'
        for seg in segments:
            record = _record(api, project, resources, batch, seg, rows[seg['id']], script, reading)
            sid = html.escape(seg['id'], quote=True)
            continuation = record['continuation']
            execution['segments'].append({'id': seg['id'], 'label': seg['label'],
                **({} if external_narration else {'planned': _planned_vo_label(
                    segment_timing.get(seg['id'], {}), incomplete=seg['id'] in unresolved_segments)}),
                'assets': _execution_asset_lines(rows[seg['id']], continuation)})
            compact_continuation = prompt_presentation.continuation_display_version(project) == 2
            label = '第%s集 %s段' % (ep, seg['label'])
            overview_values = ((prompt_presentation.seconds_text(sum(sh['duration'] for sh in seg['shots'])) + '秒',
                continuation['judgment'] + '：' + continuation['source'] + '（' + continuation['status'] + '）'
                if seg['continuation']['use'] else '—', '见页末图片汇总') if compact_continuation else (
                prompt_presentation.seconds_text(sum(sh['duration'] for sh in seg['shots'])) + '秒', continuation['judgment'],
                continuation['source'], continuation['status'], '见页末图片汇总'))
            overview.append('<tr><td><a href="#segment-%s">%s</a></td>%s</tr>' % (
                quote(seg['id']), html.escape(label), ''.join('<td>%s</td>' % html.escape(str(value)) for value in overview_values)))
            body += '<article id="segment-%s"><h3>第%s集 %s段｜%s秒</h3>' % (sid, html.escape(ep), html.escape(seg['label']), prompt_presentation.seconds_text(sum(sh['duration'] for sh in seg['shots'])))
            if compact_continuation:
                body += '<details><summary>段首与尾帧详情</summary>'
            body += '<h4>延续画面判断</h4><dl>'
            for key, label in [('judgment', '延续判断'), ('source', '来源'), ('reason', '判断理由'), ('opening_and_cuts', '开镜与切镜安排'), ('status', '落实状态')]:
                body += '<dt>%s</dt><dd>%s</dd>' % (label, html.escape(str(record['continuation'][key])))
            body += '</dl>' + ('</details>' if compact_continuation else '')
            plan, cue_attr = None, ''
            if prompt_presentation.narration_onsets(project):
                plan = project_segment(batch, seg, project=project)
                narration_types = {row['unit_id']: row['type'] for row in plan['rows']
                                   if row['type'] in ('vo', 'os') and not dialogue_only(project)}
                cues = []
                sequential = prompt_presentation.sequential_cues(project)
                if sequential:
                    routes = {route['id']: route for route in resources['voice_routes']}
                    tags = segment_voice_tags(project, routes, batch, seg)
                for events in plan['by_shot']:
                    entries = []
                    for event in events:
                        kind = narration_types.get(event['unit_id'])
                        if kind:
                            entry = ['start', event['text']] if event['first'] else ['continue']
                            if sequential:
                                entry.extend([kind, tags[voice_ids(event['speech'])[0]]])
                            entries.append(entry)
                    cues.append(entries if sequential else (entries[0] if entries else ['none']))
                cue_attr = (' data-narration-binding="' + project['narration_cue_contract'] +
                            '" data-narration-lines="' + html.escape(json.dumps(cues, ensure_ascii=False)) + '"')
            body += _speech_plan_table(project, resources, batch, seg, names, plan=plan)
            body += '<h4>提示词</h4><button onclick="cp(\'prompt-%s\',this)">复制本段提示词</button><pre id="prompt-%s"%s>%s</pre><h4>本段代号对应</h4>%s</article>' % (
                sid, sid, cue_attr, html.escape(record['prompt']), _mapping(rows[seg['id']], image_references=True))
        data = json.dumps(execution, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
        body += '<script type="application/json" id="%s-data">%s</script></section>' % (copy_id, data)
    reference_headers = ('<th>尾帧引用</th>' if prompt_presentation.continuation_display_version(project) == 2
                         else '<th>延续判断</th><th>尾帧来源</th><th>落实状态</th>')
    table = '<section id="segment-overview"><h2>集段总览表</h2><p>按本次采用顺序查看各段，点击集段进入完整提示词。计划与素材记录不代表真实效果或生成前核验通过。</p><table><thead><tr><th>集段入口</th><th>计划时长</th>' + reference_headers + '<th>素材状态</th></tr></thead><tbody>' + ''.join(overview) + '</tbody></table></section>'
    body = navigation + table + body[len(navigation):] + _image_summary(resources, names, episodes, episode_plans, voice_media, batch=batch, project=project)
    copy_script = DIALOGUE_EPISODE_COPY_JS if dialogue_only(project) else EPISODE_COPY_JS
    files['00_提示词.html'] = {'kind': 'text', 'text': api.page('提示词交付', body + '<script>' + copy_script + '</script>')}
    return files


class _HTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids, self.duplicates, self.links, self.copy_ids, self.pre = set(), [], [], [], {}
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        identity = attrs.get('id')
        if identity:
            if identity in self.ids:
                self.duplicates.append(identity)
            self.ids.add(identity)
        if tag == 'pre':
            self.current = identity
            if identity:
                self.pre[identity] = ''
        for key in ('href', 'src'):
            if key in attrs:
                self.links.append(attrs[key])
        if tag == 'button':
            found = re.fullmatch(r"(?:cp|copyEpisode)\('([^']+)',this\)", attrs.get('onclick', ''))
            self.copy_ids.append(found.group(1) if found else None)

    def handle_endtag(self, tag):
        if tag == 'pre':
            self.current = None

    def handle_data(self, data):
        if self.current:
            self.pre[self.current] += data


def baseline_text(against, segid):
    path = Path(against)
    if path.is_dir():
        path /= '00_提示词.html'
    if not path.is_file():
        return None
    parsed = _HTML()
    parsed.feed(path.read_text(encoding='utf-8'))
    return parsed.pre.get('prompt-' + segid)


def path_set_errors(folder, expected, partial=False) -> list[str]:
    """Compare actual files and directories without following linked paths."""
    folder = Path(folder)
    expected = {Path(name).as_posix() for name in expected}
    allowed_dirs = {parent.as_posix() for name in expected for parent in Path(name).parents
                    if parent != Path('.')}
    errors, actual = [], set()
    def linked(path):
        try:
            return path.is_symlink() or bool(getattr(path.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        except FileNotFoundError:
            return False
    if linked(folder):
        return ['EXPORT_PATH_SET_SYMLINK:.']
    if not folder.exists():
        return [] if partial else ['EXPORT_PATH_SET_MISSING_FILE:' + name for name in sorted(expected)]
    if not folder.is_dir():
        return ['EXPORT_PATH_SET_NOT_DIRECTORY:.']
    pending = [folder]
    while pending:
        for path in sorted(pending.pop().iterdir()):
            name = path.relative_to(folder).as_posix()
            if linked(path):
                errors.append('EXPORT_PATH_SET_SYMLINK:' + name)
            elif path.is_dir():
                if name not in allowed_dirs:
                    errors.append('EXPORT_PATH_SET_EXTRA_DIRECTORY:' + name)
                pending.append(path)
            elif path.is_file():
                actual.add(name)
                if name not in expected:
                    errors.append('EXPORT_PATH_SET_EXTRA_FILE:' + name)
            else:
                errors.append('EXPORT_PATH_SET_EXTRA_FILE:' + name)
    if not partial:
        errors.extend('EXPORT_PATH_SET_MISSING_FILE:' + name for name in sorted(expected - actual))
    return sorted(errors)


def verify_content(api, project_path, out, *, package_registered_audio=False):
    dest = Path(out).resolve()
    errors = []
    def err(code, where=''):
        errors.append({'code': code, 'where': str(where)})
    try:
        files = compile_export(api, project_path, package_registered_audio=package_registered_audio)
        path_errors = path_set_errors(out, files)
        if path_errors:
            err('EXPORT_CANONICAL_FILE_SET_MISMATCH')
            for finding in path_errors:
                code, _, name = finding.partition(':')
                err(code, name)
            if any(finding.startswith('EXPORT_PATH_SET_SYMLINK:') for finding in path_errors):
                return errors
        for name, item in files.items():
            target = dest / name
            if not target.is_file():
                err('EXPORT_FILE_CHANGED_OR_MISSING', name)
            elif item['kind'] == 'text':
                if target.read_bytes() != item['text'].encode('utf-8'):
                    err('EXPORT_CANONICAL_TEXT_MISMATCH', name)
            elif api.digest(target) != api.digest(item['source']):
                err('EXPORT_CANONICAL_MEDIA_MISMATCH', name)
        index = dest / '00_提示词.html'
        if not index.is_file():
            return errors
        parsed = _HTML()
        parsed.feed(index.read_text(encoding='utf-8'))
        for identity in parsed.duplicates:
            err('HTML_DUPLICATE_ID', identity)
        for identity in parsed.copy_ids:
            if identity not in parsed.pre:
                err('HTML_COPY_TARGET_INVALID', identity)
        for link in parsed.links:
            url = urlsplit(link)
            if url.scheme or url.netloc:
                err('EXPORT_NONLOCAL_LINK', link)
                continue
            target = (dest / unquote(url.path)).resolve() if url.path else index
            if dest not in target.parents or not target.is_file():
                err('EXPORT_LOCAL_LINK_INVALID', link)
            if url.fragment and (target != index or unquote(url.fragment) not in parsed.ids):
                err('HTML_FRAGMENT_INVALID', link)
        _, project, _, resources, batch = _task(api, project_path)
        for seg in _selected_segments(project, batch):
            if parsed.pre.get('prompt-' + seg['id']) != api.render_segment(project, resources, batch, seg):
                err('HTML_COPY_BODY_MISMATCH', seg['id'])
    except (ValueError, KeyError, OSError, TypeError) as exc:
        err('EXPORT_CONTENT_CHECK_FAILED', str(exc))
    return errors
