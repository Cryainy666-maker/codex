"""Read the adopted script, retaining source order and the existing narration sentence anchors."""
import re
from collections import defaultdict
from itertools import groupby

from joint_speech import speaker_ids
from production_contract import hashed, source_sentence_ranges
from workflow_contract import dialogue_only, production_language


LABELS = {'vo': '旁白', 'os': '内心', 'dialogue': '对白', 'offscreen': '画外对白'}


def visual_description(value):
    if not isinstance(value, str) or not value.strip():
        return False
    return not re.fullmatch(r'(?:第\s*[\d一二三四五六七八九十百]+\s*场|(?:scene|scène|escena|场景|场|s)[\s_#-]*\d+|EP\d+_S\d+(?:_B\d+)?|待补|待定|未知|TBD|N/A)[。.:：]?',
                            value.strip(), flags=re.IGNORECASE)


def apply_layout(project, units, labels, layout):
    if not isinstance(layout, dict) or (
        layout.get('schema') != 'script-master-layout/1'
        or layout.get('project_id') != project['project_id']
        or layout.get('script_sha256') != project['sources']['script']['sha256']
        or not isinstance(layout.get('segments', []), list)
    ):
        raise ValueError('SCRIPT_MASTER_LAYOUT_STALE_OR_INVALID')
    by_id = {unit['id']: unit for unit in units}
    seen = set()
    for group in layout.get('segments', []):
        episode, label, ids = group['episode'], group['segment'], group['unit_ids']
        if (type(episode) is not int or episode < 1 or not isinstance(label, str)
                or not re.fullmatch('[A-Z]+', label) or not isinstance(ids, list) or not ids):
            raise ValueError('SCRIPT_MASTER_LAYOUT_GROUP_INVALID')
        for uid in ids:
            unit = by_id.get(uid)
            if uid in seen or not unit or int(unit['episode']) != episode:
                raise ValueError('SCRIPT_MASTER_LAYOUT_UNIT_INVALID:' + str(uid))
            seen.add(uid)
            pointer = unit['source_pointer']
            if pointer in labels and labels[pointer] != label:
                raise ValueError('SCRIPT_MASTER_LAYOUT_CONFLICT:' + uid)
            labels[pointer] = label
    visuals = {}
    for item in layout.get('visuals', []):
        uid = item['unit_id']
        if (uid not in by_id or by_id[uid]['type'] == 'action' or uid in visuals
                or not visual_description(item.get('description')) or not isinstance(item.get('locator'), str)
                or not item['locator'].strip()):
            raise ValueError('SCRIPT_MASTER_VISUAL_BINDING_INVALID:' + str(uid))
        visuals[uid] = item
    return visuals


def build(project, units, names, episodes, labels, layout, narration, *, remake_files=None):
    targets = {int(e) for e in project['target_episodes']}
    selected = sorted(int(e) for e in episodes)
    by_episode = defaultdict(list)
    for unit in units:
        by_episode[int(unit['episode'])].append(unit)
    if not set(selected) <= targets or not set(selected) <= by_episode.keys():
        raise ValueError('SCRIPT_MASTER_EPISODE_OUTSIDE_ADOPTED_SCOPE')
    visuals = apply_layout(project, units, labels, layout) if layout is not None else {}
    narrated = defaultdict(list)
    for sentence in narration['sentences']:
        narrated[sentence['unit_id']].append(sentence)

    language = production_language(project)
    rows, readable = [], []
    for episode in selected:
        seen_segments = set()
        previous_group = None
        for unit in by_episode[episode]:
            uid, pointer = unit['id'], unit['source_pointer']
            segment = labels.get(pointer)
            if not segment:
                raise ValueError('SCRIPT_MASTER_SEGMENT_REQUIRED:' + uid + ':script-master-layout.json')
            scene = pointer.rsplit('/beats/', 1)[0]
            group = (segment, scene)
            if previous_group is None or segment != previous_group[0]:
                if segment in seen_segments:
                    raise ValueError('SCRIPT_MASTER_SEGMENT_NONCONTIGUOUS:' + uid)
                seen_segments.add(segment)
                readable.append(f'第{episode}集 {segment}段')
            if group != previous_group:
                heading = unit.get('scene_heading_zh') or unit.get('scene_heading')
                description = heading if visual_description(heading) else ''
                if description:
                    readable.append(description)
                visual_source = None
            previous_group = group

            kind = unit['type']
            ids = [] if kind == 'action' else speaker_ids(unit)
            if kind == 'action':
                description = unit.get('text_zh') or unit['text']
                readable.append(description)
                visual_source = None
                ranges = [(0, len(unit['text']), False)]
            elif kind in ('vo', 'os'):
                ranges = [(*line['source_range'], line['break_before']) for line in narrated[uid]]
            else:
                ranges = [(start, end, False) for start, end in source_sentence_ranges(unit['text'])[0]]
            if uid in visuals:
                item = visuals[uid]
                description = item['description']
                visual_source = {'unit_id': uid, 'source': item['source'], 'locator': item['locator']}
                readable.append(description)
            if not visual_description(description):
                raise ValueError('SCRIPT_MASTER_VISUAL_DESCRIPTION_REQUIRED:' + uid + ':script-master-layout.json')
            if not ranges or ''.join(unit['text'][a:b] for a, b, _ in ranges) != unit['text']:
                raise ValueError('SCRIPT_MASTER_INCOMPLETE_SENTENCE_COVERAGE:' + uid)
            for start, end, break_before in ranges:
                text = unit['text'][start:end]
                if kind != 'action' and re.search(r'[。！？]+[”’」』】）》]*\s*(?=[\w“‘「『])', text):
                    raise ValueError('SCRIPT_MASTER_SENTENCE_UNIT_REVIEW_REQUIRED:' + uid)
                rows.append(dict(episode=episode, segment=segment, unit_id=uid, source_pointer=pointer,
                                 source_range=[start, end], type=kind, speaker_ids=ids, language=language,
                                 text=text, description=description, break_before=break_before))
                if visual_source:
                    rows[-1]['description_source'] = visual_source
                if ids:
                    speakers = '、'.join(names[i].get('name_' + language) or names[i].get('name')
                                        or names[i].get('name_zh') or names[i].get('zh') or i for i in ids)
                    readable.append(f'【{LABELS[kind]}｜{speakers}】{text}')
    result = dict(schema='script-master/1', project_id=project['project_id'], episodes=selected,
                  script_sha256=narration['script_sha256'], rows=rows, readable_text='\n'.join(readable),
                  narration_input_sha256=narration['input_sha256'] if dialogue_only(project) else None)
    result['snapshot'] = hashed({'master': result, 'source_input': narration['input_sha256'],
                                 'remake_sources': remake_files})
    # These review hints describe the source order, independently of future shot boundaries.
    hints = []
    for episode in selected:
        episode_units = by_episode[episode]
        for is_action, run in groupby(episode_units, key=lambda unit: unit['type'] == 'action'):
            if is_action:
                ids = [unit['id'] for unit in run]
                if len(ids) >= 2:
                    hints.append(dict(kind='consecutive_actions', episode=episode, unit_ids=ids))
                if len(ids) == len(episode_units):
                    hints.append(dict(kind='episode_without_speech', episode=episode, unit_ids=ids))
    result['speech_coverage_hints'] = hints
    return result
