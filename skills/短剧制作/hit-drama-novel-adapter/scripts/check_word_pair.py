#!/usr/bin/env python3
"""Read-only, source-bound OOXML checks; not semantic or page-quality scoring.

Every beat occupies one complete paragraph, including paragraphs inside tables
or content controls. Its bookmark must enclose the complete paragraph text.
Only source-bound headings, cast entries and ordered front matter may accompany
the beat paragraphs. Optional role and performance directions remain source-bound.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote, urlsplit
import zipfile
from xml.etree import ElementTree as ET

NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
W = '{' + NS['w'] + '}'
ID = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}\Z')
BEAT_BOOKMARK = re.compile(r'EP[0-9]+_[A-Za-z0-9_]+_B[0-9]+\Z')
HAN = re.compile('[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]')
SCOPE = ('Declared editable OOXML content, exact source-bound paragraphs, voice '
         'labels and ordered bookmarks only; no semantic, visual-render, media '
         'or user-acceptance certification.')


def within(root, relative):
    if not isinstance(relative, str) or not relative.strip():
        raise ValueError('PATH: Use a nonempty project-relative file path')
    p = Path(relative)
    if p.is_absolute() or '..' in p.parts or ':' in relative or '\\' in relative:
        raise ValueError('PATH: Use a project-relative path with forward slashes')
    for part in p.parts:
        base = part.split('.')[0].upper()
        if (part.endswith((' ', '.')) or base in {'CON', 'PRN', 'AUX', 'NUL'}
                or re.fullmatch(r'(?:COM|LPT)[1-9]', base)):
            raise ValueError('PATH: Unsupported path component')
    root = Path(root).resolve()
    result = (root / p).resolve()
    try:
        result.relative_to(root)
    except ValueError as ex:
        raise ValueError('PATH: File escapes the project root') from ex
    return result


def norm(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFC', value))


def _text_norm(value):
    """Ignore layout gaps, but retain lexical boundaries in non-Han text."""
    value = unicodedata.normalize('NFC', value)

    def word(character):
        return unicodedata.category(character)[0] in ('L', 'M', 'N') and not HAN.fullmatch(character)

    def gap(match):
        left, right = match.start(), match.end()
        return ' ' if left and right < len(value) and word(value[left - 1]) and word(value[right]) else ''

    return re.sub(r'\s+', gap, value)


def _label_norm(value):
    return _text_norm(value.translate(str.maketrans({'（': '(', '）': ')', '：': ':'})))


def _nonempty(value):
    return isinstance(value, str) and bool(norm(value).strip('\u200b\u200c\u200d\ufeff'))


def _fail(code):
    raise ValueError(code)


def _no_text(element):
    if any(node.tag in (W + 't', W + 'instrText', W + 'delText') or
           (node.text or '').strip() or (node.tail or '').strip() for node in element.iter()):
        _fail('UNSUPPORTED_DOCX_TEXT_CONTAINER:' + element.tag)


def validate_main_relationship(archive):
    """Require a real OPC package relationship to the editable main document.

    Shared with the workflow's minimum DOCX format check. This deliberately
    validates package identity without imposing the pair checker's body rules.
    """
    namespace = '{http://schemas.openxmlformats.org/package/2006/relationships}'
    main_types = {
        'http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument',
        'http://purl.oclc.org/ooxml/officeDocument/relationships/officeDocument',
    }
    names = archive.namelist()
    if names.count('_rels/.rels') != 1:
        _fail('DOCX_PACKAGE_RELATIONSHIPS_MISSING_OR_DUPLICATE')
    relationships = ET.fromstring(archive.read('_rels/.rels'))
    if relationships.tag != namespace + 'Relationships':
        _fail('DOCX_PACKAGE_RELATIONSHIPS_ROOT')
    if (relationships.text or '').strip():
        _fail('DOCX_PACKAGE_RELATIONSHIP_ELEMENT')
    seen = set()
    mains = []
    for relationship in relationships:
        if (relationship.tag != namespace + 'Relationship' or len(relationship) or
                (relationship.text or '').strip() or (relationship.tail or '').strip()):
            _fail('DOCX_PACKAGE_RELATIONSHIP_ELEMENT')
        identity = relationship.get('Id', '')
        if not identity.strip() or any(c.isspace() for c in identity) or identity in seen:
            _fail('DOCX_PACKAGE_RELATIONSHIP_ID')
        seen.add(identity)
        if not relationship.get('Type', '').strip() or not relationship.get('Target', '').strip():
            _fail('DOCX_PACKAGE_RELATIONSHIP_REQUIRED_FIELDS')
        if relationship.get('TargetMode', 'Internal') not in ('Internal', 'External'):
            _fail('DOCX_PACKAGE_RELATIONSHIP_MODE')
        if relationship.get('Type') in main_types:
            mains.append(relationship)
    if len(mains) != 1:
        _fail('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_COUNT')
    main = mains[0]
    if main.get('TargetMode', 'Internal') != 'Internal':
        _fail('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_EXTERNAL')
    target = main.get('Target', '')
    if not target or target != target.strip() or any(c.isspace() for c in target):
        _fail('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_TARGET')
    target = unquote(target, errors='strict')
    if '\\' in target or any(c.isspace() for c in target):
        _fail('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_TARGET')
    uri = urlsplit(target)
    if uri.scheme or uri.netloc or uri.query or uri.fragment or target.startswith('//'):
        _fail('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_URI')
    parts = []
    for part in uri.path.split('/'):
        if part in ('', '.'):
            continue
        if part == '..':
            if not parts:
                _fail('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_TRAVERSAL')
            parts.pop()
        else:
            parts.append(part)
    if '/'.join(parts) != 'word/document.xml' or uri.path.endswith('/') or names.count('word/document.xml') != 1:
        _fail('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_TARGET')
    return 'word/document.xml'


def _on_off(element, location, attribute='val'):
    """OOXML on/off values; absence of val enables the property."""
    value = element.get(W + attribute, 'true')
    if value in ('true', 'on', '1'):
        return True
    if value in ('false', 'off', '0'):
        return False
    _fail('INVALID_DOCX_ON_OFF:' + location)


def _guard_properties(element, location):
    # Conservatively reject dangerous declarations in the supported subset,
    # even if a later formatting layer might override an enabled declaration.
    for node in element.iter():
        if node.tag in (W + 'vanish', W + 'webHidden'):
            if len(node) or (node.text or '').strip():
                _fail('INVALID_DOCX_STYLE_PROPERTY:' + location)
            if _on_off(node, location):
                _fail('UNSUPPORTED_DOCX_HIDDEN_OR_NUMBERED_TEXT:' + location)
        elif node.tag == W + 'numPr':
            identity = node.findall('w:numId', NS)
            # numId=0 explicitly removes numbering; incomplete/inherited
            # numbering is outside this checker's supported content format.
            if len(identity) != 1 or identity[0].get(W + 'val') != '0':
                _fail('UNSUPPORTED_DOCX_HIDDEN_OR_NUMBERED_TEXT:' + location)


def _guard_styles(archive, document):
    """Inspect only defaults and applied styles, including basedOn/link chains.

    This is a declaration guard, not a Word formatting/rendering engine.
    Normal paragraph/character linked pairs are allowed to link both ways;
    actual basedOn inheritance cycles and unresolved applied styles fail.
    """
    part = 'word/styles.xml'
    relpart = 'word/_rels/document.xml.rels'
    if relpart in archive.namelist():
        relns = '{http://schemas.openxmlformats.org/package/2006/relationships}'
        rels = ET.fromstring(archive.read(relpart))
        if rels.tag != relns + 'Relationships':
            _fail('INVALID_DOCX_STYLE_RELATIONSHIPS')
        style_types = {
            'http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles',
            'http://purl.oclc.org/ooxml/officeDocument/relationships/styles',
        }
        matches = [r for r in rels if r.get('Type') in style_types]
        if len(matches) > 1:
            _fail('DUPLICATE_DOCX_STYLE_RELATIONSHIP')
        if matches:
            relation = matches[0]
            if relation.tag != relns + 'Relationship' or relation.get('TargetMode', 'Internal') != 'Internal':
                _fail('UNSUPPORTED_DOCX_STYLE_RELATIONSHIP')
            target = unquote(relation.get('Target', ''), errors='strict')
            uri = urlsplit(target)
            if (not target or target != target.strip() or any(c.isspace() for c in target)
                    or '\\' in target or uri.scheme or uri.netloc or uri.query or uri.fragment):
                _fail('UNSUPPORTED_DOCX_STYLE_RELATIONSHIP')
            parts = [] if target.startswith('/') else ['word']
            for token in uri.path.split('/'):
                if token in ('', '.'):
                    continue
                if token == '..':
                    if not parts:
                        _fail('UNSUPPORTED_DOCX_STYLE_RELATIONSHIP')
                    parts.pop()
                else:
                    parts.append(token)
            part = '/'.join(parts)
            if not part or target.endswith('/') or part not in archive.namelist():
                _fail('MISSING_DOCX_STYLE_PART')
    table = {}
    defaults = []
    has_tables = any(True for _ in document.iter(W + 'tbl'))
    if part in archive.namelist():
        styles = ET.fromstring(archive.read(part))
        if styles.tag != W + 'styles':
            _fail('INVALID_DOCX_STYLES_ROOT')
        docs = styles.findall('w:docDefaults', NS)
        if len(docs) > 1:
            _fail('DUPLICATE_DOCX_STYLE_DEFAULTS')
        for doc in docs:
            _no_text(doc)
            _guard_properties(doc, 'docDefaults')
        for style in styles.findall('w:style', NS):
            identity = style.get(W + 'styleId', '')
            if not identity or identity in table:
                _fail('INVALID_OR_DUPLICATE_DOCX_STYLE_ID')
            table[identity] = style
            if W + 'default' in style.attrib and _on_off(style, 'style.default', 'default'):
                if (style.get(W + 'type') in ('paragraph', 'character') or
                        has_tables and style.get(W + 'type') == 'table'):
                    defaults.append(identity)
    visited = set()

    def visit(identity, kind=None, ancestors=()):
        if identity in ancestors:
            _fail('CYCLIC_DOCX_STYLE_BASED_ON:' + identity)
        if identity not in table:
            _fail('MISSING_APPLIED_DOCX_STYLE:' + identity)
        style = table[identity]
        actual_kind = style.get(W + 'type')
        if actual_kind not in ('paragraph', 'character', 'table') or kind is not None and actual_kind != kind:
            _fail('UNSUPPORTED_APPLIED_DOCX_STYLE_TYPE:' + identity)
        if identity in visited:
            return
        visited.add(identity)
        _no_text(style)
        _guard_properties(style, identity)
        for tag in ('basedOn', 'link'):
            references = style.findall('w:' + tag, NS)
            if len(references) > 1:
                _fail('INVALID_DOCX_STYLE_REFERENCE:' + identity)
            if references:
                reference = references[0]
                target = reference.get(W + 'val', '')
                if not target or len(reference):
                    _fail('INVALID_DOCX_STYLE_REFERENCE:' + identity)
                if tag == 'basedOn':
                    visit(target, actual_kind, ancestors + (identity,))
                else:
                    if actual_kind == 'table':
                        _fail('UNSUPPORTED_DOCX_TABLE_STYLE_LINK:' + identity)
                    visit(target, 'character' if actual_kind == 'paragraph' else 'paragraph')

    for identity in defaults:
        visit(identity)
    for tag, kind in (('pStyle', 'paragraph'), ('rStyle', 'character'), ('tblStyle', 'table')):
        for reference in document.iter(W + tag):
            identity = reference.get(W + 'val', '')
            if not identity or len(reference):
                _fail('INVALID_DOCX_APPLIED_STYLE_REFERENCE')
            visit(identity, kind)


def _read_docx(path):
    data = Path(path).read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names):
            _fail('DUPLICATE_DOCX_PART')
        if archive.testzip() is not None:
            _fail('INVALID_DOCX_ZIP_MEMBER')
        validate_main_relationship(archive)
        for name in ('[Content_Types].xml', 'word/document.xml'):
            if name not in names:
                _fail('MISSING_DOCX_PART:' + name)
        content_types = ET.fromstring(archive.read('[Content_Types].xml'))
        if not any(e.get('PartName') == '/word/document.xml' and e.get('ContentType') ==
                   'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'
                   for e in content_types):
            _fail('MISSING_DOCX_MAIN_CONTENT_TYPE')
        tree = ET.fromstring(archive.read('word/document.xml'))
        bodies = tree.findall('w:body', NS)
        if tree.tag != W + 'document' or len(bodies) != 1:
            _fail('INVALID_DOCX_BODY')
        if any(child.tag != W + 'body' for child in tree):
            _fail('UNSUPPORTED_DOCX_DOCUMENT_CHILD')
        _guard_styles(archive, tree)
        for name in names:
            if re.fullmatch(r'word/(?:header[0-9]*|footer[0-9]*|footnotes|endnotes|comments)\.xml', name):
                part = ET.fromstring(archive.read(name))
                if any((n.text or '').strip() or (n.tail or '').strip() for n in part.iter()):
                    _fail('UNSUPPORTED_DOCX_PART_TEXT:' + name)
    body = bodies[0]
    paragraphs = []
    by_bookmark = {}
    order = []
    infos = []
    starts = {}
    names_seen = set()
    bookmark_ids = set()

    def paragraphs_in(container):
        for child in container:
            tag = child.tag
            if tag == W + 'p':
                yield child
            elif tag in {W + 'tbl', W + 'tr', W + 'tc', W + 'sdtContent', W + 'customXml'}:
                yield from paragraphs_in(child)
            elif tag == W + 'sdt':
                content = child.findall('w:sdtContent', NS)
                if len(content) != 1:
                    _fail('UNSUPPORTED_DOCX_CONTENT_CONTROL')
                for node in child:
                    if node.tag != W + 'sdtContent':
                        if node.tag not in {W + 'sdtPr', W + 'sdtEndPr'}:
                            _fail('UNSUPPORTED_DOCX_CONTAINER:' + node.tag)
                        _no_text(node)
                yield from paragraphs_in(content[0])
            elif tag in {W + 'sectPr', W + 'tblPr', W + 'tblGrid', W + 'trPr',
                         W + 'tcPr', W + 'customXmlPr'}:
                _no_text(child)
            else:
                _fail('UNSUPPORTED_DOCX_CONTAINER:' + tag)

    for paragraph in paragraphs_in(body):
        index = len(paragraphs)
        pieces = []
        events = []
        length = 0

        def append(text):
            nonlocal length
            pieces.append(text)
            length += len(text)

        def inline(container):
            for child in container:
                tag = child.tag
                if tag == W + 't':
                    if len(child):
                        _fail('UNSUPPORTED_DOCX_TEXT_ELEMENT')
                    append(child.text or '')
                elif tag in {W + 'r', W + 'hyperlink', W + 'smartTag', W + 'sdtContent', W + 'customXml'}:
                    inline(child)
                elif tag == W + 'sdt':
                    content = child.findall('w:sdtContent', NS)
                    if len(content) != 1:
                        _fail('UNSUPPORTED_DOCX_CONTENT_CONTROL')
                    for node in child:
                        if node.tag != W + 'sdtContent':
                            if node.tag not in {W + 'sdtPr', W + 'sdtEndPr'}:
                                _fail('UNSUPPORTED_DOCX_CONTAINER:' + node.tag)
                            _no_text(node)
                    inline(content[0])
                elif tag == W + 'bookmarkStart':
                    identity = child.get(W + 'id', '')
                    name = child.get(W + 'name', '')
                    if not re.fullmatch(r'[0-9]+', identity) or not name or name in names_seen or identity in bookmark_ids:
                        _fail('INVALID_OR_DUPLICATE_BOOKMARK:' + name)
                    names_seen.add(name)
                    bookmark_ids.add(identity)
                    starts[identity] = (index, length, name)
                    events.append(('start', name, length))
                elif tag == W + 'bookmarkEnd':
                    identity = child.get(W + 'id', '')
                    if identity not in starts:
                        _fail('UNMATCHED_BOOKMARK_END:' + identity)
                    first_index, first, name = starts.pop(identity)
                    if first_index != index:
                        _fail('CROSS_PARAGRAPH_BOOKMARK:' + name)
                    events.append(('end', name, (first, length)))
                elif tag in {W + 'pPr', W + 'rPr', W + 'customXmlPr'}:
                    _no_text(child)
                    _guard_properties(child, 'direct')
                elif tag in {W + 'tab', W + 'br', W + 'cr'}:
                    append('\t' if tag == W + 'tab' else '\n')
                elif tag == W + 'noBreakHyphen':
                    append('\u2011')
                elif tag == W + 'softHyphen':
                    append('\u00ad')
                elif tag in {W + 'proofErr', W + 'lastRenderedPageBreak', W + 'permStart', W + 'permEnd'}:
                    _no_text(child)
                else:
                    _fail('UNSUPPORTED_DOCX_INLINE:' + tag)

        inline(paragraph)
        text = ''.join(pieces)
        paragraphs.append(text)
        bindings = []
        for event, name, value in events:
            if event != 'end':
                continue
            first, last = value
            if name == '_GoBack' and first == last:
                continue
            if norm(text[:first]) or norm(text[last:]):
                _fail('BOOKMARK_NOT_WHOLE_PARAGRAPH:' + name)
            if not norm(text[first:last]):
                _fail('EMPTY_BOOKMARK:' + name)
            bindings.append(name)
            by_bookmark[name] = text[first:last]
        if len(bindings) > 1:
            _fail('MULTIPLE_CONTENT_BOOKMARKS_IN_PARAGRAPH')
        for event, name, _ in events:
            if event == 'start' and BEAT_BOOKMARK.fullmatch(name):
                order.append(name)
        infos.append({'text': text, 'bookmark': bindings[0] if bindings else None})
    if starts:
        _fail('UNMATCHED_BOOKMARK_START:' + next(iter(starts.values()))[2])
    return paragraphs, by_bookmark, order, infos, hashlib.sha256(data).hexdigest()


def read_docx(path):
    """Return (all body paragraphs, actual bookmark texts, ordered beat IDs)."""
    paragraphs, bookmarks, order, _, _ = _read_docx(path)
    return paragraphs, bookmarks, order


def _title_fields(obj, location):
    present = ('title_es' in obj, 'title_zh' in obj)
    if any(present) and (not all(present) or not _nonempty(obj.get('title_es')) or not _nonempty(obj.get('title_zh'))):
        _fail('TITLE_LANGUAGE_FIELDS:' + location)


def _language_pair(obj, prefix, location):
    """Optional translated fields must be declared together and contain text."""
    fields = (prefix + '_es', prefix + '_zh')
    present = tuple(field in obj for field in fields)
    if any(present) and (not all(present) or
                         any(not _nonempty(obj.get(field)) for field in fields)):
        _fail(prefix.upper() + '_LANGUAGE_FIELDS:' + location)


def _sources(root, script, cast):
    inputs = {}
    decoded = []
    for role, relative in (('script', script), ('cast', cast)):
        data = within(root, relative).read_bytes()
        inputs[role] = {'path': relative, 'sha256': hashlib.sha256(data).hexdigest()}
        decoded.append(json.loads(data.decode('utf-8-sig')))
    episodes, cast_data = decoded
    if not isinstance(episodes, list) or not episodes:
        _fail('SCRIPT_EPISODES_NONEMPTY_ARRAY')
    if not isinstance(cast_data, dict) or not isinstance(cast_data.get('characters'), list):
        _fail('CAST_CHARACTERS_ARRAY')
    _title_fields(cast_data, 'cast')
    front_matter = cast_data.get('front_matter', [])
    if not isinstance(front_matter, list):
        _fail('FRONT_MATTER_ARRAY')
    front_ids = set()
    for entry in front_matter:
        if (not isinstance(entry, dict) or not isinstance(entry.get('id'), str)
                or not ID.fullmatch(entry['id'])):
            _fail('FRONT_MATTER_ID')
        identity = entry['id']
        if identity in front_ids:
            _fail('DUPLICATE_FRONT_MATTER_ID:' + identity)
        if len('META_' + identity) > 40:
            _fail('FRONT_MATTER_BOOKMARK_TOO_LONG:' + identity)
        if not _nonempty(entry.get('es')) or not _nonempty(entry.get('zh')):
            _fail('FRONT_MATTER_LANGUAGE_FIELDS:' + identity)
        front_ids.add(identity)
    people = {}
    for person in cast_data['characters']:
        if not isinstance(person, dict) or not isinstance(person.get('id'), str) or not ID.fullmatch(person['id']):
            _fail('CAST_CHARACTER_ID')
        if person['id'] in people:
            _fail('DUPLICATE_CAST_ID:' + person['id'])
        if not _nonempty(person.get('es')) or not _nonempty(person.get('zh')):
            _fail('CAST_NONEMPTY_NAMES:' + person['id'])
        if len('CAST_' + person['id']) > 40:
            _fail('CAST_BOOKMARK_TOO_LONG:' + person['id'])
        _language_pair(person, 'role', person['id'])
        people[person['id']] = person
    seen = set()
    items = []
    scenes = []
    for episode in episodes:
        if not isinstance(episode, dict):
            _fail('EPISODE_OBJECT')
        number = episode.get('episode')
        if type(number) is not int or number <= 0 or number in seen:
            _fail('EPISODE_ID')
        seen.add(number)
        _title_fields(episode, 'EP%02d' % number)
        if not isinstance(episode.get('scenes'), list) or not episode['scenes']:
            _fail('EPISODE_SCENES_NONEMPTY_ARRAY:EP%02d' % number)
        seen_scenes = set()
        for scene in episode['scenes']:
            if not isinstance(scene, dict) or not isinstance(scene.get('id'), str) or not ID.fullmatch(scene['id']):
                _fail('SCENE_ID')
            scene_key = 'EP%02d_%s' % (number, scene['id'].replace('-', '_'))
            if scene_key in seen_scenes:
                _fail('DUPLICATE_SCENE_ID:' + scene_key)
            seen_scenes.add(scene_key)
            _title_fields(scene, scene_key)
            if not isinstance(scene.get('beats'), list) or not scene['beats']:
                _fail('SCENE_BEATS_NONEMPTY_ARRAY:' + scene_key)
            scenes.append((scene_key, scene))
            for position, beat in enumerate(scene['beats'], 1):
                key = scene_key + '_B%03d' % position
                if len(key) > 40:
                    _fail('BEAT_BOOKMARK_TOO_LONG:' + key)
                if not isinstance(beat, dict) or beat.get('type') not in ('action', 'vo', 'os', 'dialogue'):
                    _fail('BEAT_TYPE:' + key)
                if not _nonempty(beat.get('es')) or not _nonempty(beat.get('zh')):
                    _fail('EMPTY_LANGUAGE:' + key)
                if beat['type'] != 'action':
                    if not isinstance(beat.get('speaker'), str) or beat['speaker'] not in people:
                        _fail('SPEAKER_ID:' + key)
                elif beat.get('speaker') not in (None, ''):
                    _fail('ACTION_SPEAKER:' + key)
                if beat['type'] == 'action' and any(field in beat for field in ('delivery_es', 'delivery_zh')):
                    _fail('ACTION_DELIVERY:' + key)
                _language_pair(beat, 'delivery', key)
                items.append((key, beat))
    return episodes, people, items, scenes, cast_data, inputs


def _episode_title(episode, bilingual):
    title = '第%02d集' % episode['episode'] if bilingual else 'EPISODIO %02d' % episode['episode']
    if 'title_es' in episode:
        title += ('：' + episode['title_zh']) if bilingual else (': ' + episode['title_es'])
    return title


def _beat_text(beat, people, bilingual):
    if beat['type'] == 'action':
        return beat['zh'] if bilingual else beat['es']
    person = people[beat['speaker']]
    name = person['zh'] + '-' + person['es'] if bilingual else person['es']
    voice = '(' + beat['type'].upper() + ')' if beat['type'] in ('vo', 'os') else ''
    direction = '[' + beat['delivery_zh' if bilingual else 'delivery_es'] + ']' if 'delivery_es' in beat else ''
    text = name + voice + direction + ':' + beat['es']
    return text + '中文:' + beat['zh'] if bilingual else text


def _cast_text(person, bilingual):
    name = person['zh'] + '-' + person['es'] if bilingual else person['es']
    return name + ' — ' + person['role_zh' if bilingual else 'role_es'] if 'role_es' in person else name


def check(root, script, cast, spanish, bilingual):
    """Return a deterministic pair report. Invalid inputs FAIL, never writes."""
    return _check(root, script, cast, ((spanish, False), (bilingual, True)))


def check_bilingual_only(root, script, cast, bilingual, *, content_kind='independent-opening-skit'):
    """Check one skit or main-story promo with internal episode=1 bookmark IDs.

    The content kind determines its external heading and report scope only.
    Cast DOC_TITLE and all source-bound body checks retain the pair contract.
    """
    return _check(root, script, cast, ((bilingual, True),), single_document=True,
                  content_kind=content_kind)


def _check(root, script, cast, documents, single_document=False,
           content_kind='independent-opening-skit'):
    """Share every document/content check between pair and single-document scopes."""
    result = {'status': 'FAIL', 'errors': [], 'inputs': {}, 'documents': [],
              'counts': {}, 'episodes': 0, 'source_beats': 0, 'speech_beats': 0,
              'scope': SCOPE}
    if single_document:
        result['scope'] = content_kind if isinstance(content_kind, str) else None
        result['validation_scope'] = SCOPE
    errors = result['errors']
    try:
        if single_document and (not isinstance(content_kind, str) or
                                content_kind not in ('independent-opening-skit', 'main-story-promo')):
            _fail('CONTENT_KIND: Expected independent-opening-skit or main-story-promo')
        root = Path(root).resolve()
        episodes, people, items, scenes, cast_data, inputs = _sources(root, script, cast)
        result['inputs'] = inputs
        if single_document and (len(episodes) != 1 or episodes[0]['episode'] != 1):
            _fail('INDEPENDENT_SKIT_SINGLE_EPISODE_1' if content_kind == 'independent-opening-skit'
                  else 'MAIN_STORY_PROMO_SINGLE_EPISODE_1')
        expected = [key for key, _ in items]
        expected_set = set(expected)
        counts = {'episodes': len(episodes), 'scenes': len(scenes), 'source_beats': len(items),
                  'speech_beats': sum(beat['type'] != 'action' for _, beat in items),
                  'characters': len(people)}
        result['counts'] = counts
        for key in ('episodes', 'source_beats', 'speech_beats'):
            result[key] = counts[key]
        metadata_names = {'DOC_TITLE'} | {'CAST_' + key for key in people}
        metadata_names |= {'EP%02d_TITLE' % e['episode'] for e in episodes}
        metadata_names |= {key + '_TITLE' for key, scene in scenes if 'title_es' in scene}
        metadata_names |= {'META_' + entry['id'] for entry in cast_data.get('front_matter', [])}
        def heading(episode, is_bilingual):
            if single_document:
                label = '主线宣传钩子' if content_kind == 'main-story-promo' else '独立小剧场'
                return label + ('：' + episode['title_zh'] if 'title_es' in episode else '')
            return _episode_title(episode, is_bilingual)

        for relative, is_bilingual in documents:
            path = within(root, relative)
            paragraphs, bookmarks, order, infos, sha = _read_docx(path)
            if order != expected:
                errors.append('BEAT_ORDER_OR_COVERAGE:' + relative)
            if not is_bilingual and HAN.search('\n'.join(paragraphs)):
                errors.append('CHINESE_IN_SPANISH:' + relative)
            locations = {}
            titles = {_text_norm(heading(e, is_bilingual)): 'EP%02d_TITLE' % e['episode'] for e in episodes}
            for index, info in enumerate(infos):
                text, name = info['text'], info['bookmark']
                if not norm(text):
                    continue
                if name is None:
                    name = titles.get(_text_norm(text))
                    if name is None:
                        errors.append('UNMAPPED_PARAGRAPH:' + relative + ':' + str(index + 1))
                        continue
                if name not in expected_set | metadata_names:
                    errors.append('UNSUPPORTED_BOOKMARK:' + relative + ':' + name)
                if name in locations:
                    errors.append('DUPLICATE_CONTENT:' + relative + ':' + name)
                locations[name] = index
            for episode in episodes:
                name = 'EP%02d_TITLE' % episode['episode']
                title = heading(episode, is_bilingual)
                if name not in locations:
                    errors.append('EPISODE_TITLE:' + relative + ':' + str(episode['episode']))
                elif _text_norm(infos[locations[name]]['text']) != _text_norm(title):
                    errors.append('EPISODE_TITLE:' + relative + ':' + str(episode['episode']))
            for key, beat in items:
                if key not in bookmarks:
                    continue
                text = bookmarks[key]
                if _label_norm(text) != _label_norm(_beat_text(beat, people, is_bilingual)):
                    errors.append('CONTENT:' + relative + ':' + key)
                if beat['type'] != 'action':
                    person = people[beat['speaker']]
                    name = person['zh'] + '-' + person['es'] if is_bilingual else person['es']
                    normalized = _label_norm(text)
                    prefix = _label_norm(name)
                    if not normalized.startswith(prefix) or normalized[len(prefix):len(prefix) + 1] not in (':', '(', '['):
                        errors.append('SPEAKER_LABEL:' + relative + ':' + key)
                    else:
                        tail = normalized[len(prefix):]
                        # Only the leading round-parenthesis label can be VO/OS.
                        # A source-bound [direction] may contain colons, VO/OS
                        # words and parentheses without becoming a voice label.
                        voice_match = re.match(r'\(([^)]*)\)', tail)
                        voice = voice_match[1] if voice_match else ('' if tail.startswith((':', '[')) else '?')
                        wanted = beat['type'].upper() if beat['type'] in ('vo', 'os') else ''
                        if voice != wanted:
                            errors.append('VOICE_KIND:' + relative + ':' + key)
                    if is_bilingual and _text_norm(beat['zh']) not in _text_norm(text):
                        errors.append('TRANSLATION:' + relative + ':' + key)
            for scene_key, scene in scenes:
                title_key = scene_key + '_TITLE'
                if 'title_es' in scene:
                    wanted = scene['title_zh'] if is_bilingual else scene['title_es']
                    if title_key not in bookmarks or _text_norm(bookmarks[title_key]) != _text_norm(wanted):
                        errors.append('SCENE_TITLE:' + relative + ':' + title_key)
                    elif (scene_key + '_B001' in locations and
                          locations[title_key] >= locations[scene_key + '_B001']):
                        errors.append('SCENE_TITLE_ORDER:' + relative + ':' + title_key)
            if 'title_es' in cast_data:
                wanted = cast_data['title_zh'] if is_bilingual else cast_data['title_es']
                if 'DOC_TITLE' not in bookmarks or _text_norm(bookmarks['DOC_TITLE']) != _text_norm(wanted):
                    errors.append('DOCUMENT_TITLE:' + relative)
            elif 'DOC_TITLE' in bookmarks:
                errors.append('UNDECLARED_DOCUMENT_TITLE:' + relative)
            cast_bookmarks = {key for key in bookmarks if key.startswith('CAST_')}
            if cast_bookmarks or any('role_es' in person for person in people.values()):
                if cast_bookmarks != {'CAST_' + key for key in people}:
                    errors.append('CAST_COVERAGE:' + relative)
                for identity, person in people.items():
                    key = 'CAST_' + identity
                    wanted = _cast_text(person, is_bilingual)
                    if key in bookmarks and _text_norm(bookmarks[key]) != _text_norm(wanted):
                        errors.append('CAST_NAME:' + relative + ':' + identity)
            previous_last = -1
            first_title = len(infos)
            for episode in episodes:
                title_key = 'EP%02d_TITLE' % episode['episode']
                prefix = 'EP%02d_' % episode['episode']
                beat_locations = [locations[key] for key in expected if key.startswith(prefix) and key in locations]
                if title_key in locations:
                    first_title = min(first_title, locations[title_key])
                    if (locations[title_key] <= previous_last or
                            beat_locations and locations[title_key] >= min(beat_locations)):
                        errors.append('EPISODE_TITLE_ORDER:' + relative + ':' + title_key)
                if beat_locations:
                    previous_last = max(beat_locations)
                previous_scene_last = locations.get(title_key, -1)
                for scene_key, scene in scenes:
                    if not scene_key.startswith(prefix):
                        continue
                    scene_title = scene_key + '_TITLE'
                    if scene_title in locations and locations[scene_title] <= previous_scene_last:
                        errors.append('SCENE_TITLE_ORDER:' + relative + ':' + scene_title)
                    scene_positions = [locations.get(scene_key + '_B%03d' % i)
                                       for i in range(1, len(scene['beats']) + 1)]
                    if any(position is not None for position in scene_positions):
                        previous_scene_last = max(position for position in scene_positions if position is not None)
            for key in cast_bookmarks | ({'DOC_TITLE'} if 'DOC_TITLE' in bookmarks else set()):
                if key in locations and locations[key] >= first_title:
                    errors.append('FRONT_MATTER_ORDER:' + relative + ':' + key)
            front_positions = []
            # META paragraphs are mandatory in source order and precede every
            # cast entry, episode/scene heading and beat. DOC_TITLE retains its
            # existing separate source mapping and may precede these entries.
            content_positions = [locations[key] for key in expected_set | metadata_names
                                 if key in locations and not key.startswith('META_') and key != 'DOC_TITLE']
            first_content = min(content_positions, default=len(infos))
            for entry in cast_data.get('front_matter', []):
                key = 'META_' + entry['id']
                wanted = entry['zh'] if is_bilingual else entry['es']
                if key not in bookmarks or _text_norm(bookmarks[key]) != _text_norm(wanted):
                    errors.append('FRONT_MATTER_CONTENT:' + relative + ':' + key)
                if key in locations:
                    front_positions.append(locations[key])
                    if locations[key] >= first_content:
                        errors.append('FRONT_MATTER_ORDER:' + relative + ':' + key)
            if front_positions != sorted(front_positions):
                errors.append('FRONT_MATTER_SOURCE_ORDER:' + relative)
            result['documents'].append({'path': relative, 'sha256': sha, 'paragraphs': len(paragraphs),
                                        'bookmarked_beats': len(order), 'bilingual': is_bilingual,
                                        'editable_ooxml': True})
        result['status'] = 'STRUCTURE_PASS' if not errors else 'FAIL'
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError,
            RecursionError, RuntimeError, NotImplementedError,
            zipfile.BadZipFile, ET.ParseError) as ex:
        errors.append('INPUT_ERROR:' + str(ex))
    return result


def _report_destination(root, report, inputs):
    output = within(root, report)
    for relative in inputs:
        source = within(root, relative)
        if output == source or (output.exists() and source.exists() and os.path.samefile(output, source)):
            _fail('REPORT_OVERLAPS_INPUT:' + relative)
    if output.exists() or output.is_symlink():
        _fail('REPORT_ALREADY_EXISTS:' + report)
    return output


def main(argv=None):
    # Match the workflow CLI: Unicode project paths must not change the result
    # when Windows stdout is redirected under a legacy console encoding.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'script', 'cast', 'bilingual'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--spanish')
    parser.add_argument('--bilingual-only', action='store_true',
                        help='Check one bilingual document; do not supply --spanish')
    parser.add_argument('--content-kind', choices=('independent-opening-skit', 'main-story-promo'),
                        help='Single-document kind; requires --bilingual-only (default: independent-opening-skit)')
    parser.add_argument('--report')
    args = parser.parse_args(argv)
    if not args.bilingual_only and args.content_kind is not None:
        parser.error('--content-kind requires --bilingual-only')
    if args.bilingual_only and args.spanish is not None:
        parser.error('--spanish cannot be used with --bilingual-only')
    if not args.bilingual_only and args.spanish is None:
        parser.error('--spanish is required unless --bilingual-only is used')
    try:
        root = Path(args.root).resolve()
        sources = (args.script, args.cast, args.bilingual) if args.bilingual_only else (
            args.script, args.cast, args.spanish, args.bilingual)
        output = _report_destination(root, args.report, sources) if args.report else None
        result = (check_bilingual_only(root, args.script, args.cast, args.bilingual,
                                      content_kind=args.content_kind if args.content_kind is not None
                                      else 'independent-opening-skit')
                  if args.bilingual_only else
                  check(root, args.script, args.cast, args.spanish, args.bilingual))
        if output is not None:
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open('x', encoding='utf-8') as stream:
                json.dump(result, stream, ensure_ascii=False, indent=2)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result['errors'] else 0
    except (OSError, ValueError, TypeError) as ex:
        print(json.dumps({'status': 'FAIL', 'errors': ['INPUT_ERROR:' + str(ex)]}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    sys.exit(main())

