"""Resolve visual identities without rewriting quoted, diegetic source wording."""
import re
import unicodedata

# Paper-size phrases are prose; bare codes and explicit @ references still bind.
# shortcut: finite action cues only; upgrade if broader English parsing is required.
_PAPER_ACTION = r'(?i:the|a|an|my|your|his|her|its|our|their|this|that|these|those|each|every|some|all|another|over)'
_PAPER_SIZE = (r'(?<!@)(?:[AC](?:10|[1-9])(?:[ \t]*纸|'
               r'-(?i:sized)[ \t]+(?i:paper)(?![A-Za-z0-9_])|'
               r'[ \t]+(?i:paper|sheet)(?![A-Za-z0-9_])|'
               r'[ \t]+(?i:papers|sheets)(?![A-Za-z0-9_])'
               r'(?![ \t]+' + _PAPER_ACTION + r'(?![A-Za-z0-9_])))|'
               r'A(?:10|[1-9])[ \t]*打印纸)')
RESOURCE_CODE = re.compile(
    r'(?<![A-Za-z0-9_])(?:Image[1-9]\d*|Scene[1-9]\d*|Prop[1-9]\d*|Group[1-9]\d*|Audio[1-9]\d*|'
    r'(?!' + _PAPER_SIZE + r')[CGSPA][1-9]\d*)(?![A-Za-z0-9_])')
SHORT_CODE = re.compile(r'(?<![A-Za-z0-9_])image[A-Z]+(?![A-Za-z0-9_])')


def authored_resource_codes(value):
    return [code for protected, part in literal_parts(value) if not protected
            for code in RESOURCE_CODE.findall(part) + SHORT_CODE.findall(part)]

OPEN = {'“': '”', '«': '»', '「': '」', '『': '』', '‘': '’', '"': '"', "'": "'"}
EMAIL = re.compile(r"[A-Za-zÀ-ÿ0-9\u0300-\u036f.!#$%&'*+/=?^_`{|}~-]+@"
                   r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}(?![A-Za-z0-9_-])")
LITERAL_INTRO = re.compile(
    r'(?:显示|写着|写下|输入|打出|键入|回复|发送|读到|念出|印着|刻着|字样|原文|'
    r'文字(?:为|是|内容)|内容(?:为|是)|(?:texto|mensaje|pantalla|carta)\s*[:：]|'
    r'(?:escribe|teclea|responde|muestra|dice|lee|reads?|writes?|types?|displays?)\b)'
    r'[^。；;\n，,“”«»「」『』"]{0,40}$', re.I)


class LiteralBoundaryError(ValueError):
    pass


def _word_apostrophe(text, i):
    return (0 < i < len(text)-1 and bool(re.fullmatch(r'[A-Za-zÀ-ÿ0-9\u0300-\u036f]', text[i-1]))
            and bool(re.fullmatch(r'[A-Za-zÀ-ÿ0-9]', text[i+1])))


def literal_parts(text):
    """Yield (protected, text); an unrelated earlier keyword grants no exemption."""
    parts, start, i = [], 0, 0
    while i < len(text):
        opening = text[i]
        if opening not in OPEN or (opening == "'" and _word_apostrophe(text, i)):
            i += 1
            continue
        stack, j = [OPEN[opening]], i + 1
        while j < len(text) and stack:
            char = text[j]
            if char == '\\':
                j += 2
                continue
            if char == "'" and _word_apostrophe(text, j):
                j += 1
                continue
            if char == stack[-1]:
                stack.pop()
            elif char in OPEN:
                stack.append(OPEN[char])
            j += 1
        prefix = re.split(r'[。；;\n，,]', text[:i])[-1]
        protected = bool(LITERAL_INTRO.search(prefix))
        if stack:
            if protected:
                raise LiteralBoundaryError('VISUAL_LITERAL_BOUNDARY_REQUIRED')
            i += 1
            continue
        if protected:
            if start < i:
                parts.append((False, text[start:i]))
            parts.append((True, text[i:j]))
            start = j
        i = j
    if start < len(text) or not parts:
        parts.append((False, text[start:]))
    # An email is a literal address, even when its local part equals an actor
    # name or a resource code. Protect it for every consumer, not only @ scans.
    resolved = []
    for protected, part in parts:
        if protected:
            resolved.append((True, part))
            continue
        cursor = 0
        for match in EMAIL.finditer(part):
            if cursor < match.start():
                resolved.append((False, part[cursor:match.start()]))
            resolved.append((True, match.group()))
            cursor = match.end()
        if cursor < len(part) or (not part and not resolved):
            resolved.append((False, part[cursor:]))
    return resolved


def production_name(entry, language):
    return (entry.get('name_' + language) if language != 'es' else None) or entry.get('name')


def identity_forms(entry):
    names = [entry.get('name'), entry.get('name_es'), entry.get('name_en'), entry.get('name_zh'), entry.get('zh')]
    names += [v for k, v in entry.items() if k.startswith('name_') and k not in ('name_es', 'name_en', 'name_zh')]
    names += entry.get('aliases', []) if isinstance(entry.get('aliases'), list) else []
    return list(dict.fromkeys(x for x in names if isinstance(x, str) and x.strip()))


def public_label(entry, fallback, *, language='es'):
    """An explicitly scoped source role is a display label, never a resolver alias."""
    label = entry.get('source_role_' + language)
    return (label if entry.get('identity_status') == 'source_role_scoped_to_scene_not_named_individual'
            and isinstance(label, str) and label.strip() else fallback)


def public_direction_text(value, names, *, language='es'):
    """Project only uniquely owned registered role names in derived directions."""
    owners, forms, labels = {}, {}, {}
    for identity, entry in names.items():
        for form in identity_forms(entry):
            key = identity_key(form)
            owners.setdefault(key, set()).add(identity)
            forms.setdefault(key, form)
        label = public_label(entry, None, language=language)
        if label is not None:
            for form in identity_forms(entry):
                if isinstance(form, str) and form.strip():
                    labels.setdefault(identity_key(form), {})[identity] = label
    replacements = {key: next(iter(values.values())) for key, values in labels.items()
                    if len(owners[key]) == 1 and len(values) == 1}
    if not replacements:
        return value
    pattern = re.compile('|'.join(identity_pattern(form) for form in
        sorted(forms.values(), key=lambda form: (-len(form), form))), re.I)
    return ''.join(part if protected else pattern.sub(
        lambda match: replacements.get(identity_key(match.group()), match.group()), part)
        for protected, part in literal_parts(value))


def visual_reference_forms(entry, fallback=None):
    complete = entry.get('visual_name_complete', False)
    if type(complete) is not bool:
        raise ValueError('VISUAL_NAME_COMPLETENESS_MUST_BE_BOOLEAN')
    primary = entry.get('name')
    if complete and not (isinstance(primary, str) and primary.strip()):
        raise ValueError('VISUAL_COMPLETE_NAME_REQUIRES_PRIMARY_NAME')
    forms = identity_forms(entry) or ([fallback] if fallback else [])
    # Only the primary name is asserted complete; translated/short forms stay conservative.
    return {'accepted_forms': forms, 'complete_visual_forms': [primary] if complete else [],
            'explicit_aliases': [x for x in entry.get('aliases', []) if x in forms]
                if isinstance(entry.get('aliases'), list) else []}


def identity_key(name):
    return unicodedata.normalize('NFC', name).casefold()


def identity_pattern(name):
    variants = {unicodedata.normalize(form, name) for form in ('NFC', 'NFD')}
    # Latin names can border Chinese action prose; Chinese compounds are not short aliases.
    return r'(?<![A-Za-zÀ-ÿ0-9_])(?:' + '|'.join(re.escape(x) for x in sorted(variants)) + r')(?![A-Za-zÀ-ÿ0-9_])'


def check_placeholders(text, fail):
    """Check authored directions, never original speech; literal spans stay exact."""
    for protected, part in literal_parts(text):
        if protected:
            continue
        for match in re.finditer(r'@([A-Za-z_][A-Za-z0-9_]*)|\{[A-Za-z_][A-Za-z0-9_]*\}', part):
            if match.group(1) and re.fullmatch(r'(?:Image|Scene|Prop|Group|Audio|C|G|S|P|A)[1-9]\d*|image[A-Z]+', match.group(1)):
                continue
            fail('UNRESOLVED_VISUAL_PLACEHOLDER', match.group())


def resolve_parts(text, aliases, known_names, fail, compound_names=(), complete_names=()):
    """One identity pass prevents a shorter name from consuming a longer full name."""
    grouped, spellings = {}, {}
    for name, codes in aliases.items():
        key = identity_key(name)
        grouped.setdefault(key, set()).update(codes)
        spellings.setdefault(key, name)
    forms = sorted(spellings.values(), key=len, reverse=True)
    compound_keys = {identity_key(x) for x in compound_names}
    complete_keys = {identity_key(x) for x in complete_names}
    def pattern(name):
        return identity_pattern(name) + (r'(?![\u3400-\u9fff])' if identity_key(name) in compound_keys else '')
    selector = re.compile('|'.join(pattern(x) for x in forms), re.I) if forms else None
    try:
        parts = literal_parts(text)
    except LiteralBoundaryError as exc:
        fail(str(exc), 'quoted original text needs a closing boundary')
    result = []
    for protected, part in parts:
        if protected:
            result.append(part)
            continue
        # Authoring placeholders are not a resource mapping. Require the author
        # to choose the actual code; quoted screen text and source speech stay exact.
        check_placeholders(part, fail)
        # A declared complete short name must not consume a known longer identity first.
        for name in known_names:
            key = identity_key(name)
            if not any(key != short and key.startswith(short) for short in complete_keys):
                continue
            for occurrence in re.finditer(identity_pattern(name), part, re.I):
                if key not in grouped:
                    fail('VISUAL_NAME_WITHOUT_CURRENT_DEFINITION', name)
                if not re.compile(pattern(name), re.I).match(part, occurrence.start()):
                    fail('VISUAL_REFERENCE_PREFIX_AMBIGUOUS_REQUIRES_EXPLICIT_CODE', name)
        for name in forms:
            codes = grouped[identity_key(name)]
            for code in codes:
                defined = identity_pattern(name) + r'\s*(?:[=：:]\s*)?' + re.escape(code) + r'(?!\d)'
                part = re.sub(defined, lambda match: code, part, flags=re.I)
        def replace(match):
            prefix = re.split(r'[。；;，,]', part[:match.start()])[-1]
            if re.search(r'(?:消息|文字|原文|回复|输入|写下|字样|mensaje|texto)\s*[:：][^“”«»「」"]*$', prefix, re.I):
                fail('VISUAL_LITERAL_BOUNDARY_REQUIRED', match.group())
            codes = grouped[identity_key(match.group())]
            if len(codes) != 1:
                fail('VISUAL_NAME_AMBIGUOUS_REQUIRES_EXPLICIT_STATE_CODE', match.group())
            return next(iter(codes))
        if selector:
            part = selector.sub(replace, part)
        selected_codes = {c for codes in grouped.values() for c in codes}
        # Resolve complete registered aliases first; a bare suffix cannot name another identity.
        if selected_codes:
            code = r'(?<![A-Za-z0-9_])(?:' + '|'.join(re.escape(c) for c in sorted(selected_codes, key=len, reverse=True)) + r')(?![A-Za-z0-9_])'
            for match in re.finditer(code + r'[ \t]*[/／][ \t]*[0-9]+(?![A-Za-z0-9_])', part):
                fail('VISUAL_REFERENCE_SHORTHAND_REQUIRES_COMPLETE_IDENTITY', match.group())
        for name in known_names:
            if name in selected_codes:
                continue
            if re.search(pattern(name), part, re.I):
                fail('VISUAL_NAME_WITHOUT_CURRENT_DEFINITION', name)
        result.append(part)
    return ''.join(result)
