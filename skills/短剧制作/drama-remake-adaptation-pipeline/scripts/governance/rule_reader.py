"""Route current rules by an explicit catalog; never search for a 'newest' file."""
import argparse
import ast
from html.parser import HTMLParser
import hashlib
import json
import os
import re
import unicodedata
import uuid
from urllib.parse import unquote, urlsplit
from pathlib import Path
from datetime import datetime, timezone
import reference_audit

def default_catalog():
    configured = os.environ.get('NOVEL_VIDEO_RULE_CATALOG')
    if configured:
        return Path(configured).expanduser().resolve()
    for parent in (Path.cwd(), *Path.cwd().parents):
        candidate = parent / '.novel-video' / 'rules' / '当前规则清单.json'
        if candidate.is_file():
            return candidate
    return Path.cwd() / '.novel-video' / 'rules' / '当前规则清单.json'

DEFAULT_CATALOG = default_catalog()

def gfm_slug(text):
    """渲染器生成的锚点：丢标点、空白转 '-'、转小写（保留 CJK 与数字）。

    迁移器写锚点时用同一套规则，读端也用它回退匹配，两端必须一致：
    否则迁移产物会被读端判成断引用（写端写 slug、读端只认标题原文）。
    """
    s = unicodedata.normalize('NFKC', str(text)).strip().lower()
    chars = []
    for ch in s:
        if ch.isspace():
            chars.append('-')
        elif ch.isalnum() or ch in '_-':
            chars.append(ch)
    return re.sub(r'-{2,}', '-', ''.join(chars)).strip('-')

def _find_heading(lines, requested):
    """定位标题：先按标题原文精确匹配，命中 0 个再按 slug 回退。

    原文命中优先，避免"某标题原文恰好等于另一标题的 slug"时产生歧义。
    两种方式都要求命中数为 1，由调用方判定是否唯一。
    """
    exact, slugged = [], []
    want = gfm_slug(requested)
    for index, line in enumerate(lines):
        match = re.match(r'^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*(?:\r?\n)?$', line)
        if not match:
            continue
        title = match.group(2).strip()
        if title == requested:
            exact.append((index, len(match.group(1))))
        elif want and gfm_slug(title) == want:
            slugged.append((index, len(match.group(1))))
    return exact or slugged

def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def text_sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def key(path):
    return os.path.normcase(str(Path(path).resolve()))

RULE_REFERENCE = re.compile(r'\[\[([A-Za-z0-9_\-]+)(?:#([^\]|]+))?\]\]')

def declared_scope_root(data):
    """Declared governance root.  Missing/relative is a hard failure.

    The root is read from the catalog, never guessed from the folder the tool
    happens to sit in, so a relocated or renamed copy behaves the same.
    """
    configured = data.get('scope_root')
    if not isinstance(configured, str) or not configured.strip() or not Path(configured).is_absolute():
        raise ValueError('READING_SCOPE_ROOT_REQUIRED')
    return Path(configured).resolve()

def scope_root_errors(path=DEFAULT_CATALOG, data=None):
    """Scope checks that hold on any machine and any install location.

    Two invariants, both catalog-internal:
      1. scope_root must be declared and absolute;
      2. every registered entry must live inside the declared root, so a
         mis-pointed root cannot silently downgrade short-drama paths into
         'unrelated task' and skip the reading requirement.
    """
    data = load(path) if data is None else data
    try:
        root = declared_scope_root(data)
    except ValueError as exc:
        return [str(exc)]
    problems = []
    for entry in data.get('entries', []):
        target = Path(str(entry.get('path', '')))
        if not target.is_absolute() or not target.resolve().is_relative_to(root):
            problems.append('READING_SCOPE_ROOT_MISMATCH:' + str(entry.get('id')))
    return problems

def lifecycle_errors(data):
    """Structural checks for effective/supersede metadata; absent fields are fine."""
    problems = []
    entries = data.get('entries', [])
    ids = {e['id'] for e in entries}
    by_id = {e['id']: e for e in entries}
    for entry in entries:
        rule_id = entry['id']
        effective = entry.get('effective_from')
        if effective is not None and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(effective)):
            problems.append('RULE_EFFECTIVE_FROM_INVALID:' + rule_id)
        for field in ('supersedes', 'superseded_by'):
            value = entry.get(field)
            if value is None:
                continue
            if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
                problems.append('RULE_LIFECYCLE_FIELD_INVALID:' + field + ':' + rule_id)
                continue
            unknown = sorted(set(value) - ids)
            if unknown:
                problems.append('RULE_LIFECYCLE_UNKNOWN_TARGET:' + field + ':' + rule_id + ':' + ','.join(unknown))
        replaced_by = entry.get('superseded_by') or []
        if replaced_by and entry.get('status') != 'history_only':
            problems.append('SUPERSEDED_RULE_MUST_BE_HISTORY_ONLY:' + rule_id)
        # 版本载体声明：脚本类文件装不了 front-matter，载体在清单里，
        # 这种条目必须写清 version_note，否则版本信息无处可查（等于没声明）。
        carrier = entry.get('metadata_carrier')
        if carrier is not None and carrier not in {'front_matter', 'catalog'}:
            problems.append('RULE_METADATA_CARRIER_UNKNOWN:' + rule_id)
        if carrier == 'catalog' and not str(entry.get('version_note') or '').strip():
            problems.append('RULE_VERSION_NOTE_MISSING:' + rule_id)
        for other in entry.get('supersedes') or []:
            target = by_id.get(other)
            if target is not None and target.get('status') != 'history_only':
                problems.append('SUPERSEDED_TARGET_MUST_BE_HISTORY_ONLY:' + rule_id + ':' + other)
    edges = {e['id']: [x for x in (e.get('supersedes') or []) if x in ids] for e in entries}
    def reaches_cycle(node, trail):
        if node in trail:
            return True
        return any(reaches_cycle(nxt, trail | {node}) for nxt in edges.get(node, []))
    for node in edges:
        if edges[node] and reaches_cycle(node, set()):
            problems.append('RULE_SUPERSEDES_CYCLE:' + node)
    return list(dict.fromkeys(problems))

def id_policy_errors(data):
    """Rule IDs are opaque identities once the catalog declares sparse policy."""
    problems = []
    ids = [str(e.get('id','')) for e in data.get('entries',[])]
    if len(set(ids)) != len(ids):
        problems.append('DUPLICATE_RULE_ID')
    policy = data.get('id_policy')
    if policy is not None and policy != 'opaque_sparse':
        problems.append('RULE_ID_POLICY_INVALID')
    reserved = data.get('reserved_ids',[])
    if not isinstance(reserved,list) or not all(isinstance(x,str) and x.strip() for x in reserved) or len(set(reserved)) != len(reserved):
        problems.append('RESERVED_RULE_IDS_INVALID')
    elif set(ids) & set(reserved):
        problems.extend('RESERVED_RULE_ID_REUSED:'+x for x in sorted(set(ids) & set(reserved)))
    return problems

def route_invariants(data):
    """Route self-consistency from the catalog alone; needs no rule files.

    Mirrors exactly what select() enforces, so the shipped catalog can be
    checked on a machine that does not hold the rule tree.
    """
    problems = []
    entries = {e['id'] for e in data.get('entries', [])}
    for name in ('always', 'required_for_every_task'):
        missing = sorted(set(data.get(name, [])) - entries)
        if missing:
            problems.append('CATALOG_TARGET_MISSING:' + name + ':' + ','.join(missing))
    for stage, ids in data.get('stages', {}).items():
        missing = sorted(set(ids) - entries)
        if missing:
            problems.append('CATALOG_TARGET_MISSING:stages.' + stage + ':' + ','.join(missing))
        routable = set(data.get('always', [])) | set(ids)
        if set(data.get('required_for_every_task', [])) - routable:
            problems.append('ENTRYPOINT_RULE_MISSING_FROM_ROUTE:' + stage)
        if set(data.get('required_by_stage', {}).get(stage, [])) - routable:
            problems.append('STAGE_DEPENDENCY_MISSING_FROM_ROUTE:' + stage)
    for stage in data.get('required_by_stage', {}):
        if stage not in data.get('stages', {}):
            problems.append('ROUTE_STAGE_UNKNOWN:' + stage)
    for project, profile in (data.get('projects') or {}).items():
        if not isinstance(profile, dict):
            problems.append('ROUTE_PROJECT_PROFILE_INVALID:' + str(project))
            continue
        for stage in profile.get('stages', {}):
            if stage not in data.get('stages', {}):
                problems.append('ROUTE_STAGE_UNKNOWN:' + str(project) + ':' + str(stage))
    return problems

def container_json_regions(text, include_language=False):
    """Yield (start, end, body) with exactly preserved character offsets.

    Markdown containers require explicit quote/list context and a matching
    closed fence. HTML requires an explicit application/json script type.
    The caller must still prove the entire yielded body is strict JSON.
    """
    lines = list(re.finditer(r'.*(?:\n|$)', text))
    active = None
    list_base = None
    for line in lines:
        raw = line.group()
        if not raw:
            continue
        content = raw.rstrip('\r\n')
        quoted = re.match(r'(?: {0,3}>[ \t]?)+', content)
        quote_prefix = quoted.end() if quoted else 0
        quote_depth = content[:quote_prefix].count('>')
        remainder = content[quote_prefix:]
        marker = re.fullmatch(r'( *)(`{3,}|~{3,})(.*)', remainder)
        if active is not None:
            fence, depth, base, start, parts, valid, wanted, language = active
            if quote_depth != depth:
                valid = False
            if remainder.strip() and len(remainder) - len(remainder.lstrip(' ')) < base:
                valid = False
            closing = (marker and marker[2][0] == fence[0] and
                       len(marker[2]) >= len(fence) and not marker[3].strip() and
                       base <= len(marker[1]) <= base + 3)
            if closing and quote_depth == depth:
                if valid and wanted:
                    row = (start, line.start(), ''.join(parts))
                    yield row + (language,) if include_language else row
                active = None
                continue
            if depth and quote_depth == depth:
                parts.append(' ' * quote_prefix + raw[quote_prefix:])
            else:
                parts.append(raw)
            active = (fence, depth, base, start, parts, valid, wanted, language)
            continue
        # A new top-level line ends a remembered list context. Blank lines do not.
        list_item = re.match(r'^( *)(?:[-+*]|[0-9]{1,9}[.)])([ \t]+)(.*)$', remainder)
        if list_item:
            list_base = (quote_depth, len(remainder) - len(list_item[3]))
        elif remainder.strip() and list_base and (
                quote_depth != list_base[0] or len(remainder)-len(remainder.lstrip(' ')) < list_base[1]):
            list_base = None
        if not marker or (marker[2][0] == '`' and '`' in marker[3]):
            continue
        indent = len(marker[1])
        if quote_depth and indent <= 3:
            base = 0
        elif list_base and list_base[0] == quote_depth and list_base[1] <= indent <= list_base[1] + 3:
            base = list_base[1]
        elif not quote_depth and indent <= 3:
            base = 0
        else:
            continue
        wanted = bool(quote_depth or list_base)
        info = marker[3].strip().split()
        active = (marker[2], quote_depth, base, line.end(), [], True, wanted, info[0].lower() if info else '')

    offsets = [0] + [match.end() for match in re.finditer('\n', text)]
    class JsonScripts(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.start, self.regions = None, []

        def source_offset(self):
            line, column = self.getpos()
            return offsets[line - 1] + column

        def handle_starttag(self, tag, attrs):
            if tag != 'script':
                return
            kinds = [value for key, value in attrs if key == 'type']
            if len(kinds) == 1 and (kinds[0] or '').strip().lower() == 'application/json':
                self.start = self.source_offset() + len(self.get_starttag_text())

        def handle_endtag(self, tag):
            if tag == 'script' and self.start is not None:
                end = self.source_offset()
                self.regions.append((self.start, end, text[self.start:end]))
                self.start = None

    parser = JsonScripts()
    parser.feed(text)
    for row in parser.regions:
        yield row + ('json',) if include_language else row



def _json_array_literal_starts(text, source_path=None, decoded_strings=None):
    """Prove data brackets locally; strings containing rules stay visible."""
    def invalid_constant(value):
        raise ValueError('Non-JSON constant: ' + value)

    decoder = json.JSONDecoder(parse_constant=invalid_constant)
    starts = set()
    literal_ranges = []

    def structural_starts():
        return {pos for pos in starts if not any(lo <= pos < hi for lo, hi in literal_ranges)}

    def collect(body, offset):
        try:
            _, end = decoder.raw_decode(body, len(body)-len(body.lstrip(' \t\r\n')))
            if body[end:].strip(' \t\r\n'):
                return
        except (ValueError, RecursionError):
            return
        strings = [(m.start(), m.end()) for m in re.finditer(r'"(?:\\.|[^"\\])*"', body)]
        literal_ranges.extend((offset+lo, offset+hi) for lo, hi in strings)
        if decoded_strings is not None:
            for lo, hi in strings:
                if '\\' in body[lo:hi]:
                    decoded_strings[(offset+lo, offset+hi)] = json.loads(body[lo:hi])
        for hit in re.finditer(r'\[\[[^\[\]]*\]\]', body):
            if not any(lo <= hit.start() < hi for lo, hi in strings):
                starts.add(offset + hit.start())
        return True

    def python_lists(body, offset):
        try:
            tree = ast.parse(body)
        except (SyntaxError, ValueError, RecursionError):
            return
        lines = body.splitlines(keepends=True)
        offsets, pos = [], 0
        for line in lines:
            offsets.append(pos)
            pos += len(line)
        for node in ast.walk(tree):
            if isinstance(node, ast.List):
                pos = offsets[node.lineno-1] + len(lines[node.lineno-1].encode('utf-8')[:node.col_offset].decode('utf-8'))
                starts.add(offset + pos)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                def position(line, column):
                    return offsets[line-1] + len(lines[line-1].encode('utf-8')[:column].decode('utf-8'))
                literal_ranges.append((offset+position(node.lineno,node.col_offset), offset+position(node.end_lineno,node.end_col_offset)))

    def container(body, offset, language):
        if language in ('json','py','python','js','javascript','ts','typescript','yaml','yml') or not RULE_REFERENCE.fullmatch(body.strip()):
            collect(body, offset)
        if language in ('py', 'python'):
            python_lists(body, offset)
        if language in ('js', 'javascript', 'ts', 'typescript', 'yaml', 'yml'):
            # shortcut: only single-line strict JSON RHS; other syntax stays scanned.
            if language in ('yaml', 'yml'):
                literals = r'''(?ms)(?:^[ \t]*(?:-[ \t]+)?|:[ \t]+|[\[{},][ \t]*)(?P<quoted>"(?:\\.|[^"\\])*(?:"|$)|'(?:''|[^'])*(?:'|$))'''
                ignored = [(m.start('quoted'),m.end('quoted')) for m in re.finditer(literals, body)]
                ignored.extend((m.start(),m.end()) for m in re.finditer(r'#[^\n]*',body))
            else:
                literals = r'''(?s)/\*.*?(?:\*/|$)|//[^\n]*|"(?:\\.|[^"\\])*(?:"|$)|'(?:\\.|[^'\\])*(?:'|$)|`(?:\\.|[^`\\])*(?:`|$)'''
                ignored = [(m.start(), m.end()) for m in re.finditer(literals, body)]
            if language in ('yaml', 'yml'):
                lines = list(re.finditer(r'.*(?:\n|$)', body))
                for i, line in enumerate(lines):
                    header = re.fullmatch(r' *(?:(?:- +)?[\w.-]+: *|- +)?[|>](?:[1-9][+-]?|[+-][1-9]?)? *(?:#[^\n]*)?', line[0].rstrip('\r\n'))
                    if not header or any(lo <= line.start() + len(line[0])-len(line[0].lstrip(' ')) < hi for lo, hi in ignored):
                        continue
                    indent = len(line[0])-len(line[0].lstrip(' '))
                    end = line.end()
                    for following in lines[i+1:]:
                        if following[0].strip() and len(following[0])-len(following[0].lstrip(' ')) <= indent:
                            break
                        end = following.end()
                    ignored.append((line.end(), end))
            literal_ranges.extend((offset+lo,offset+hi) for lo,hi in ignored)
            key = r'[\w.-]+:[ \t]+' if language in ('yaml','yml') else r'(?:const|let|var)\s+[\w$]+\s*='
            pattern = r'(?m)^ *(?P<key>'+key+r')[ \t]*(?P<value>[\[{].*[\]}])[ \t]*'+('' if language in ('yaml','yml') else ';?')+r'[ \t]*$'
            for match in re.finditer(pattern, body):
                if not any(lo <= match.start('key') < hi for lo, hi in ignored):
                    collect(match['value'], offset + match.start('value'))

    suffix = Path(source_path).suffix.lower().lstrip('.') if source_path else ''
    if text.lstrip().startswith('{') and collect(text, 0):
        return structural_starts()
    if suffix in ('json', 'py', 'python', 'js', 'ts', 'yaml', 'yml'):
        container(text, 0, suffix)
    if suffix in ('json', 'py', 'python', 'js', 'ts', 'yaml', 'yml'):
        return structural_starts()
    for start, end, body, language in container_json_regions(text, include_language=True):
        container(body, start, language)
    active = None
    ranges = reference_audit._code_ranges(text)
    for start, end, kind in ranges:
        if kind not in ('fenced', 'fenced_json'):
            continue
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', text[start:end].rstrip('\r\n'))
        if active:
            fence, body_start, language = active
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                container(text[body_start:start], body_start, language)
                active = None
        elif marker:
            info = marker[2].strip().split()
            active = (marker[1], end, info[0].lower() if info else '')
    for start, end, kind in ranges:
        if kind == 'inline':
            width = len(re.match(r'`+', text[start:end])[0])
            container(text[start+width:end-width], start+width, '')
    return structural_starts()


def _python_test_fixture_ranges(text, source_path, decoded_strings=None):
    """Prove literal test data by its consumers; never execute scanned code."""
    if not source_path or Path(source_path).suffix.lower() not in ('.py', '.python'):
        return []
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return []
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    scopes = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
    def owner(node):
        child = node
        while child in parents:
            parent = parents[child]
            if isinstance(parent, scopes):
                if isinstance(parent,ast.Lambda):
                    return parent
                return parent if child in getattr(parent, 'body', []) else None
            child = parent
        return None
    imports = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            imports.update((a.asname or a.name.split('.')[0], a.name) for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.update((a.asname or a.name, node.module+'.'+a.name) for a in node.names)
    for node in tree.body:
        if isinstance(node,(ast.Assign,ast.AnnAssign)):
            targets = node.targets if isinstance(node,ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target,ast.Name):
                    imports.pop(target.id,None)
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            imports.pop(node.name,None)
    def dotted(node):
        if isinstance(node, ast.Name):
            return imports.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            return dotted(node.value)+'.'+node.attr
        return ''
    def imported_base(node):
        root=node
        while isinstance(root,ast.Attribute):root=root.value
        return isinstance(root,ast.Name) and root.id in imports and dotted(node)=='unittest.TestCase'
    classes = {n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and not n.decorator_list and not any(isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)) and f.name in ('__getattribute__','__getattr__','__setattr__') for f in n.body) and any(imported_base(b) for b in n.bases)}
    methods = {f: c for c in classes for f in c.body if isinstance(f, scopes)}
    functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    tests = {f for f in functions if f.name.startswith('test_') and not f.decorator_list and (f in methods or parents.get(f) is tree)}
    setup = {f for f in methods if f.name == 'setUp'}
    receivers = {f: f.args.args[0].arg for f in methods if f.args.args}
    def symbol(node, f):
        if isinstance(node, ast.Name):
            return (f, node.id)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == receivers.get(f):
            return (methods[f], node.attr)
        return None
    definitions, mapping_sources, mapping_added_keys = {}, {}, {}
    projected_keys, projected_values = {}, {}
    def bind(target, value, f):
        key_ = symbol(target, f)
        if key_:
            definitions.setdefault(key_, []).append(value)
            mapping_sources.setdefault(key_, []).append(value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            parts = value if isinstance(value, tuple) else value.elts if isinstance(value, (ast.Tuple, ast.List)) else None
            for i, part in enumerate(target.elts):
                bind(part, parts[i] if parts and len(parts) == len(target.elts) else value, f)
        elif isinstance(target, ast.Subscript):
            key_ = symbol(target.value, f)
            if key_:
                definitions.setdefault(key_, []).append(value)
                mapping_added_keys.setdefault(key_, []).append(target.slice)
    for f in functions:
        for arg in f.args.posonlyargs+f.args.args+f.args.kwonlyargs+([f.args.vararg] if f.args.vararg else [])+([f.args.kwarg] if f.args.kwarg else []):
            if arg.arg != receivers.get(f):
                definitions[(f, arg.arg)] = [arg]
    nodes = list(ast.walk(tree))
    for node in nodes:
        f = owner(node)
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and not isinstance(parents.get(node),ast.ClassDef):
            definitions.setdefault((f,node.name),[]).append(node)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                bind(target, node.value, f)
        elif isinstance(node, ast.AnnAssign) and node.value:
            bind(node.target, node.value, f)
        elif isinstance(node, ast.AugAssign):
            bind(node.target, node.value, f)
        elif isinstance(node,ast.NamedExpr):
            bind(node.target,node.value,f)
        elif isinstance(node,(ast.With,ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars:bind(item.optional_vars,item.context_expr,f)
        elif isinstance(node,ast.ExceptHandler) and node.name:
            definitions.setdefault((f,node.name),[]).append(node)
        elif isinstance(node,(ast.Import,ast.ImportFrom)) and f is not None:
            for alias in node.names:definitions.setdefault((f,alias.asname or alias.name.split('.')[0]),[]).append(node)
        elif isinstance(node,(ast.MatchAs,ast.MatchStar)) and node.name:
            definitions.setdefault((f,node.name),[]).append(node)
        elif isinstance(node,ast.MatchMapping) and node.rest:
            definitions.setdefault((f,node.rest),[]).append(node)
    def iter_values(value, f, seen=frozenset()):
        if value in seen:
            return [value]
        seen = seen | {value}
        if isinstance(value, (ast.List, ast.Tuple, ast.Set)):
            return value.elts
        key_ = symbol(value, f)
        if key_ and definitions.get(key_):
            return [item for v in definitions[key_] for item in iter_values(v, owner(v) or f, seen)]
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == 'enumerate' and value.args:
            return [(ast.Constant(i), v) for i,v in enumerate(iter_values(value.args[0], f, seen))]
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == 'items':
            sources = definitions.get(symbol(value.func.value, f), [value.func.value])
            if sources and all(isinstance(v, ast.Dict) for v in sources):
                return [(k,v) for d in sources for k,v in zip(d.keys,d.values) if k is not None]
            if len(sources) == 1 and isinstance(sources[0], ast.arg):
                key_node, value_node = ast.Name(id='_test_key'), ast.Name(id='_test_value')
                projected_keys[key_node] = (f,sources[0].arg)
                projected_values[value_node] = sources[0]
                return [(key_node,value_node)]
        return [value]
    for node in nodes:
        if isinstance(node, (ast.For,ast.AsyncFor, ast.comprehension)):
            f = owner(node)
            for value in iter_values(node.iter, f):
                bind(node.target, value, f)
    pure_names = {'str', 'repr', 'dict', 'list', 'tuple', 'set', 'len', 'sorted', 'enumerate', 'range', 'zip', 'json.dumps', 'json.loads'}
    pure_methods = {'join', 'replace', 'format', 'upper', 'lower', 'strip', 'split', 'items', 'keys', 'values', 'encode', 'decode', 'copy'}
    assignments = [target for n in nodes if isinstance(n,(ast.Assign,ast.AnnAssign,ast.AugAssign)) for target in (n.targets if isinstance(n,ast.Assign) else [n.target])]
    changed_callables={dotted(t) for t in assignments if isinstance(t,ast.Attribute)}
    for n in nodes:
        if isinstance(n,ast.Call) and (isinstance(n.func,ast.Name) and n.func.id=='setattr' or dotted(n.func).endswith('patch.object')) and len(n.args)>=2 and isinstance(n.args[1],ast.Constant) and isinstance(n.args[1].value,str):
            changed_callables.add(dotted(n.args[0])+'.'+n.args[1].value)
    def callable_name(node, f):
        root = node
        while isinstance(root,ast.Attribute):
            root = root.value
        if not isinstance(root,ast.Name):
            return ''
        if definitions.get((f,root.id)) or definitions.get((None,root.id)):
            return ''
        if any(isinstance(n,ast.Global) and root.id in n.names and definitions.get((owner(n),root.id)) for n in nodes):
            return ''
        name = dotted(node)
        if name in changed_callables:
            return ''
        return name
    def literal_receiver(node, f, seen=frozenset()):
        if node in seen:
            return False
        seen = seen | {node}
        if isinstance(node,ast.Constant):
            return isinstance(node.value,(str,bytes))
        if isinstance(node,(ast.List,ast.Tuple,ast.Dict,ast.Set)):
            return True
        if isinstance(node,ast.arg):
            return f in methods and f not in tests
        key_ = symbol(node,f)
        if key_:
            values = mapping_sources.get(key_,definitions.get(key_,[]))
            return bool(values) and all(literal_receiver(v,owner(v) or f,seen) for v in values)
        if isinstance(node,ast.Subscript):
            return literal_receiver(node.value,f,seen)
        if isinstance(node,ast.BinOp):
            return literal_receiver(node.left,f,seen) and literal_receiver(node.right,f,seen)
        if isinstance(node,ast.Call) and callable_name(node.func,f) in pure_names:
            return bool(node.args) and all(literal_receiver(a,f,seen) for a in node.args)
        return False
    def mapping_values(node, f, seen=frozenset()):
        if node in seen:
            return None
        seen = seen | {node}
        if isinstance(node,ast.Dict):
            return node.values
        if isinstance(node,ast.Call) and callable_name(node.func,f)=='dict' and len(node.args)==1:
            return mapping_values(node.args[0],f,seen)
        key_ = symbol(node,f)
        sources = mapping_sources.get(key_,[])
        if sources:
            pieces = [mapping_values(v,owner(v) or f,seen) for v in sources]
            if all(p is not None for p in pieces):
                return [v for p in pieces for v in p]+[v for v in definitions.get(key_,[]) if v not in sources]
        return None
    def string_receiver(node, f, seen=frozenset()):
        if node in seen:
            return isinstance(node,ast.Subscript) or isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr in ('replace','format','upper','lower','strip','join','encode','decode')
        seen = seen | {node}
        if isinstance(node,ast.Constant):
            return isinstance(node.value,(str,bytes))
        if isinstance(node,ast.arg):
            return f in methods and f not in tests
        key_ = symbol(node,f)
        if key_:
            values=definitions.get(key_,[])
            return bool(values) and all(string_receiver(v,owner(v) or f,seen) for v in values)
        if isinstance(node,ast.Subscript):
            values=mapping_values(node.value,f)
            return bool(values) and all(string_receiver(v,owner(v) or f,seen) for v in values)
        if isinstance(node,ast.BinOp):
            return string_receiver(node.left,f,seen) and string_receiver(node.right,f,seen)
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr in ('replace','format','upper','lower','strip','join','encode','decode'):
            return string_receiver(node.func.value,f,seen)
        return False
    def pure_call(node):
        f = owner(node)
        name = callable_name(node.func,f)
        return name in pure_names or isinstance(node.func, ast.Attribute) and node.func.attr in pure_methods and (literal_receiver(node.func.value,f) if node.func.attr in ('items','keys','values','copy') else string_receiver(node.func.value,f))
    def relative(node, f, seen=frozenset(), parameters=(), required_keys=None):
        if node in seen:
            return False
        seen = seen | {node}
        if node in projected_keys:
            scope, name = projected_keys[node]
            if scope is f and name in parameters:
                if required_keys is not None:
                    required_keys.add(name)
                return True
            return False
        if isinstance(node, ast.Constant):
            return not isinstance(node.value, str) or not (re.match(r'^(?:[A-Za-z]:|[\\/])', node.value) or '..' in re.split(r'[\\/]', node.value))
        key_ = symbol(node, f)
        if key_:
            values = definitions.get(key_, [])
            return bool(values) and all(relative(v, owner(v) or f, seen, parameters, required_keys) for v in values)
        if isinstance(node, ast.Call) and pure_call(node):
            parts = node.args + [k.value for k in node.keywords]
            if isinstance(node.func, ast.Attribute) and dotted(node.func) not in pure_names:
                parts.append(node.func.value)
            return bool(parts) and all(relative(v, f, seen, parameters, required_keys) for v in parts)
        if isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict, ast.BinOp)):
            return all(relative(v, f, seen, parameters, required_keys) for v in ast.iter_child_nodes(node) if isinstance(v, ast.expr))
        return False
    def relative_mapping_keys(node, f, parameters, required_keys, seen=frozenset()):
        if node in seen:
            return False
        seen = seen | {node}
        if isinstance(node, ast.Name) and node.id in parameters:
            required_keys.add(node.id)
            return True
        if isinstance(node, ast.Dict):
            return all(k is not None and relative(k,f) for k in node.keys)
        if isinstance(node, ast.Call) and dotted(node.func) == 'dict' and len(node.args) == 1:
            return relative_mapping_keys(node.args[0],f,parameters,required_keys,seen)
        key_ = symbol(node,f)
        sources = mapping_sources.get(key_, [])
        return bool(sources) and all(relative_mapping_keys(v,owner(v) or f,parameters,required_keys,seen) for v in sources) and all(relative(k,f) for k in mapping_added_keys.get(key_,[]))
    def handle(node, f, seen=frozenset()):
        if node in seen:
            return False
        if getattr(f,'decorator_list',[]) or symbol(node,f) in dynamic_fields or isinstance(node,ast.Attribute) and isinstance(node.value,ast.Name) and node.value.id==receivers.get(f) and definitions.get((f,node.value.id)):
            return False
        if isinstance(node, ast.Call) and callable_name(node.func,f) == 'tempfile.TemporaryDirectory':
            return True
        values = definitions.get(symbol(node, f), [])
        return bool(values) and all(handle(v, owner(v) or f, seen | {node}) for v in values)
    def temporary(node, f, parameters=(), seen=frozenset(), required_keys=None):
        if node in seen:
            return None
        if getattr(f,'decorator_list',[]) or symbol(node,f) in dynamic_fields or isinstance(node,ast.Attribute) and isinstance(node.value,ast.Name) and node.value.id==receivers.get(f) and definitions.get((f,node.value.id)):
            return None
        seen = seen | {node}
        if isinstance(node, ast.Name) and node.id in parameters:
            return {node.id}
        if isinstance(node, ast.Call) and callable_name(node.func,f) == 'pathlib.Path' and len(node.args) == 1:
            value = node.args[0]
            if isinstance(value, ast.Attribute) and value.attr == 'name' and handle(value.value, f):
                return set()
            return temporary(value, f, parameters, seen, required_keys)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) and relative(node.right, f, parameters=parameters, required_keys=required_keys):
            return temporary(node.left, f, parameters, seen, required_keys)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('resolve', 'joinpath') and all(relative(a, f, parameters=parameters, required_keys=required_keys) for a in node.args):
            return temporary(node.func.value, f, parameters, seen, required_keys)
        values = definitions.get(symbol(node, f), [])
        results = [temporary(v, owner(v) or f, parameters, seen, required_keys) for v in values]
        if results and all(r is not None for r in results):
            return set().union(*results)
        return None
    assertions = {'assertEqual','assertNotEqual','assertTrue','assertFalse','assertIn','assertNotIn','assertIs','assertIsNot','assertIsNone','assertIsNotNone','assertRegex','assertNotRegex','assertGreater','assertGreaterEqual','assertLess','assertLessEqual','assertRaises','assertRaisesRegex','assertCountEqual','subTest'}
    scanners = {'rule_reader.resolve_refs': (1, 'text'), 'rule_reader.ref_report': (1, 'roots'), 'reference_audit.scan_references': (0, 'text')}
    helpers = {}
    def owned_container(node, f, seen=frozenset()):
        if node in seen:
            return False
        seen=seen|{node}
        if isinstance(node,(ast.List,ast.Tuple,ast.Dict,ast.Set)):
            return True
        if isinstance(node,ast.Call) and callable_name(node.func,f) in ('dict','list','tuple','set'):
            return True
        if isinstance(node,ast.Subscript):
            values=mapping_values(node.value,f)
            return bool(values) and all(owned_container(v,owner(v) or f,seen) for v in values)
        key_=symbol(node,f)
        if isinstance(node,ast.Name) and any(isinstance(n,(ast.Global,ast.Nonlocal)) and node.id in n.names for n in ast.walk(f)):
            return False
        values=mapping_sources.get(key_,[])
        return bool(values) and all(owned_container(v,owner(v) or f,seen) for v in values)
    def analyze(f, symbolic=False):
        local = [n for n in nodes if owner(n) is f]
        deps, good, bad, requirements, required_keys = {}, set(), set(), set(), set()
        def depend(n, values):
            deps.setdefault(n, set()).update(values)
        parameters = [a.arg for a in f.args.args if a.arg != receivers.get(f)] if symbolic else []
        for nested in ast.walk(f):
            if isinstance(nested,ast.Name) and isinstance(nested.ctx,ast.Load) and owner(nested) not in (f,None):
                bad.update(definitions.get((f,nested.id),[]))
            if isinstance(nested,ast.Attribute) and isinstance(nested.value,ast.Name) and nested.value.id==receivers.get(f) and owner(nested) not in (f,None):
                bad.update(definitions.get((methods[f],nested.attr),[]))
        for n in local:
            key_ = symbol(n, f)
            if isinstance(n, (ast.Name, ast.Attribute)) and isinstance(n.ctx, ast.Load) and key_:
                depend(n, definitions.get(key_, []))
            elif isinstance(n, (ast.List, ast.Tuple, ast.Set, ast.Dict, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.Subscript)):
                depend(n, (c for c in ast.iter_child_nodes(n) if isinstance(c, ast.expr)))
            if isinstance(n, ast.Assert) and f in tests:
                good.add(n.test)
            if isinstance(n, ast.Return) and n.value and not symbolic:
                bad.add(n.value)
            if isinstance(n, (ast.Assign, ast.AnnAssign,ast.AugAssign,ast.NamedExpr)):
                targets = n.targets if isinstance(n, ast.Assign) else [n.target]
                def safe_target(t):
                    if isinstance(t,(ast.List,ast.Tuple)):
                        return all(safe_target(part) for part in t.elts)
                    if isinstance(t,ast.Subscript):
                        return owned_container(t.value,f)
                    if isinstance(t,ast.Name) and any(isinstance(d,(ast.Global,ast.Nonlocal)) and t.id in d.names for d in local):
                        return False
                    return bool(symbol(t,f))
                if any(not safe_target(t) for t in targets):
                    bad.add(n.value)
            if not isinstance(n, ast.Call):
                continue
            args = n.args + [k.value for k in n.keywords]
            name = callable_name(n.func,f)
            own = isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == receivers.get(f) and not definitions.get((f,n.func.value.id))
            if pure_call(n):
                depend(n, args + ([n.func.value] if isinstance(n.func, ast.Attribute) and name not in pure_names else []))
                continue
            accepted = set()
            temporary_writer = False
            if own and n.func.attr in assertions and f in tests and (methods.get(f),n.func.attr) not in rebound and 'unittest.TestCase.'+n.func.attr not in changed_callables and not any(c is methods.get(f) and m.name==n.func.attr for m,c in methods.items()):
                if n.func.attr in ('assertRaises','assertRaisesRegex'):
                    accepted.update(n.args[:2 if n.func.attr.endswith('Regex') else 1])
                    accepted.update(k.value for k in n.keywords if k.arg in ('expected_exception','expected_regex'))
                else:
                    accepted.update(args)
            elif name in scanners:
                index, keyword = scanners[name]
                if len(n.args) > index:
                    accepted.add(n.args[index])
                accepted.update(k.value for k in n.keywords if k.arg == keyword)
            elif isinstance(n.func, ast.Attribute) and n.func.attr in ('write_text', 'write_bytes'):
                req = temporary(n.func.value, f, parameters, required_keys=required_keys)
                if req is not None:
                    temporary_writer = True
                    requirements.update(req)
                    accepted.update(n.args[:1])
                    accepted.update(k.value for k in n.keywords if k.arg == 'data')
            elif own and (methods.get(f), n.func.attr) in helpers:
                roles, required, names, returned, key_roles = helpers[(methods[f], n.func.attr)]
                supplied = dict(zip(names, n.args));supplied.update((k.arg,k.value) for k in n.keywords)
                paths = [temporary(supplied[p], f, parameters, required_keys=required_keys) if p in supplied else None for p in required]
                if all(p is not None for p in paths) and all(p in supplied and relative_mapping_keys(supplied[p],f,parameters,required_keys) for p in key_roles):
                    requirements.update(set().union(*paths) if paths else set())
                    accepted.update(supplied[p] for p in roles if p in supplied)
                    depend(n, (supplied[p] for p in returned if p in supplied))
            good.update(accepted)
            bad.update(set(args)-accepted)
            if isinstance(n.func, ast.Attribute) and not own and not temporary_writer:
                bad.add(n.func.value)
        def closure(roots):
            result, pending = set(), list(roots)
            while pending:
                n = pending.pop()
                if n not in result:
                    result.add(n);pending.extend(deps.get(n, ()))
                    if n in projected_values:
                        pending.append(projected_values[n])
                    if owner(n) is not f:
                        if isinstance(n,(ast.List,ast.Tuple,ast.Set,ast.Dict,ast.BinOp)):
                            pending.extend(c for c in ast.iter_child_nodes(n) if isinstance(c,ast.expr))
            return result
        return closure(good), closure(bad), requirements, required_keys
    # shortcut: statically visible TestCase helper bodies only; unknown calls stay live.
    rebound = {key_ for key_ in definitions if isinstance(key_[0], ast.ClassDef)}
    dynamic_fields=set()
    dynamic_fields.update((cls,f.name) for f,cls in methods.items() if f.decorator_list)
    for n in nodes:
        cls=parents.get(n)
        if cls in classes and isinstance(n,(ast.Assign,ast.AnnAssign,ast.AugAssign)):
            targets=n.targets if isinstance(n,ast.Assign) else [n.target]
            rebound.update((cls,t.id) for target in targets for t in ast.walk(target) if isinstance(t,ast.Name))
            dynamic_fields.update((cls,t.id) for target in targets for t in ast.walk(target) if isinstance(t,ast.Name))
    for cls in classes:
        rebound.update((cls,name) for name in assertions | {m.name for m,c in methods.items() if c is cls} if cls.name+'.'+name in changed_callables)
        dynamic_fields.update((cls,name[len(cls.name)+1:]) for name in changed_callables if name.startswith(cls.name+'.'))
    for n in nodes:
        f=owner(n)
        if isinstance(n,ast.Call) and (isinstance(n.func,ast.Name) and n.func.id=='setattr' or dotted(n.func).endswith('patch.object')) and len(n.args)>=2 and isinstance(n.args[0],ast.Name) and n.args[0].id==receivers.get(f):
            names=[n.args[1].value] if isinstance(n.args[1],ast.Constant) and isinstance(n.args[1].value,str) else [m.name for m,c in methods.items() if c is methods[f]]
            rebound.update((methods[f],name) for name in names)
            dynamic_fields.update((methods[f],name) for name in names)
            if not isinstance(n.args[1],ast.Constant):
                dynamic_fields.update(key_ for key_ in definitions if key_[0] is methods[f])
    for _ in range(len(methods)+1):
        changed = False
        for f, cls in methods.items():
            if f in tests or f in setup or f.decorator_list or f.name.startswith('test_') or (cls, f.name) in rebound:
                continue
            good, bad, required, key_roles = analyze(f, symbolic=True)
            roles = {a.arg for a in f.args.args if a in good-bad}
            if roles:
                returned = {n.value.id for n in ast.walk(f) if isinstance(n, ast.Return) and isinstance(n.value, ast.Name) and n.value.id in roles}
                value = (roles, required, [a.arg for a in f.args.args[1:]], returned, key_roles)
                if helpers.get((cls, f.name)) != value:
                    helpers[(cls, f.name)] = value;changed = True
        if not changed:
            break
    proven, escaped = set(), set()
    for f in methods:
        if f not in tests:
            _,bad,_,_=analyze(f,symbolic=f not in setup)
            escaped.update(bad)
    for f in tests:
        good, bad, _, _ = analyze(f)
        proven.update(good);escaped.update(bad)
    lines = text.splitlines(keepends=True)
    offsets, position = [], 0
    for line in lines:
        offsets.append(position);position += len(line)
    def index(line, column):
        return offsets[line-1]+len(lines[line-1].encode('utf-8')[:column].decode('utf-8'))
    result = []
    if decoded_strings is not None:
        for n in nodes:
            if isinstance(n,ast.Constant) and isinstance(n.value,str) and not isinstance(parents.get(n),ast.JoinedStr):
                decoded_strings[(index(n.lineno,n.col_offset),index(n.end_lineno,n.end_col_offset))] = n.value
    for n in proven-escaped:
        f = owner(n)
        if not isinstance(n, ast.Constant) or not isinstance(n.value, (str, bytes)) or f not in tests | setup:
            continue
        if any(isinstance(p, ast.JoinedStr) and p.lineno <= n.lineno <= p.end_lineno for p in (parents.get(n),) if p):
            continue
        if f.body and isinstance(f.body[0], ast.Expr) and f.body[0].value is n:
            continue
        result.append((index(n.lineno,n.col_offset),index(n.end_lineno,n.end_col_offset),'proven_test_data'))
    return result


def resolve_refs(catalog_path, text, source_path=None):
    """Resolve stable [[RULE_ID#section]] references instead of absolute paths.

    Anchors are verified only when the rule file is reachable; the id part is
    always checked against the catalog, so a broken reference is never silent.
    Malformed brackets are reported rather than ignored: a silently skipped
    reference is worse than a loud one.
    """
    data = load(catalog_path)
    by_id = {e['id']: e for e in data['entries']}
    resolved, problems = [], []
    decoded_strings = {}
    fixtures = _python_test_fixture_ranges(text, source_path, decoded_strings)
    def is_fixture(position):
        return any(lo <= position < hi for lo,hi,_ in fixtures)
    json_arrays = _json_array_literal_starts(text, source_path, decoded_strings)
    candidates = [(raw.start(), raw.group(0))
                  for raw in re.finditer(r'\[\[[^\[\]]*\]\]', text)
                  if raw.start() not in json_arrays and not is_fixture(raw.start()) and not any(
                      lo <= raw.start() < hi for lo, hi in decoded_strings)]
    for (lo, hi), value in decoded_strings.items():
        if is_fixture(lo):
            continue
        candidates.extend((lo, raw.group(0)) for raw in re.finditer(r'\[\[[^\[\]]*\]\]', value))
    inline_ranges = []
    if source_path is not None and Path(source_path).suffix.lower() in {'.md', '.markdown', '.mdown'}:
        for lo, hi, kind in reference_audit._code_ranges(text):
            if kind == 'inline':
                ticks = len(re.match(r'`+', text[lo:hi]).group())
                inline_ranges.append((lo + ticks, hi - ticks))
    for offset, candidate in sorted(candidates, key=lambda item: item[0]):
        # Only inline documentation placeholders; registered IDs stay real references.
        placeholder = re.fullmatch(r'\[\[(规则ID|RULE_ID|rule_id|ID)(?:#[^\]\r\n|]+)?\]\]', candidate)
        if placeholder and placeholder[1] not in by_id and any(lo <= offset and offset + len(candidate) <= hi and text[lo:hi].strip() == candidate for lo, hi in inline_ranges):
            continue
        if not RULE_REFERENCE.fullmatch(candidate):
            problems.append('RULE_REF_MALFORMED:' + candidate[:60])
            continue
        match = RULE_REFERENCE.fullmatch(candidate)
        rule_id = match.group(1)
        anchor = (match.group(2) or '').strip() or None
        entry = by_id.get(rule_id)
        if entry is None:
            problems.append('RULE_REF_UNKNOWN_ID:' + rule_id)
            continue
        if entry.get('status') != 'active':
            problems.append('RULE_REF_NOT_ACTIVE:' + rule_id)
            continue
        row = {'id': rule_id, 'anchor': anchor, 'path': entry['path'], 'target': candidate}
        if anchor and any(bad in anchor for bad in ('[[', ']]', '|', '\n', '\r')):
            # 含这些字符的标题写成 [[ID#锚点]] 会被解析器截断，宁可不迁移也不写坏引用
            problems.append('RULE_REF_ANCHOR_ILLEGAL:' + rule_id)
            continue
        if anchor and Path(entry['path']).is_file():
            try:
                _read_region(Path(entry['path']).read_text(encoding='utf-8-sig'), anchor)
            except ValueError as exc:
                problems.append('RULE_REF_ANCHOR_INVALID:' + rule_id + ':' + str(exc))
                continue
        resolved.append(row)
    return resolved, problems

REF_SCAN_SUFFIXES = frozenset({'.md', '.markdown', '.json', '.py', '.python', '.js', '.ts', '.yaml', '.yml', '.html', '.htm'})


def ref_report(catalog_path, roots, report_path=None):
    """Audit rule text for portable references and for raw absolute paths."""
    absolute = re.compile(r'[A-Za-z]:[\\/][^\s)\]"\',;，。、）】|]*')
    report = {'catalog': str(Path(catalog_path).resolve()), 'stable_refs': [],
              'absolute_path_hits': [], 'problems': []}
    seen = set()
    output_key = key(report_path) if report_path else None
    for root in roots:
        base = Path(root)
        paths = sorted(p for p in base.rglob('*') if p.suffix.lower() in REF_SCAN_SUFFIXES) if base.is_dir() else [base]
        for path in paths:
            if not path.is_file():
                continue
            identity = key(path)
            if identity in seen or identity == output_key:
                continue
            seen.add(identity)
            text = path.read_text(encoding='utf-8-sig', errors='replace')
            resolved, problems = resolve_refs(catalog_path, text, path)
            for item in resolved:
                report['stable_refs'].append({'file': str(path), **item})
            for problem in problems:
                report['problems'].append({'file': str(path), 'problem': problem})
            for number, line in enumerate(text.splitlines(), 1):
                for hit in absolute.finditer(line):
                    report['absolute_path_hits'].append(
                        {'file': str(path), 'line': number, 'matched': hit.group(0)})
    report['counts'] = {key_name: len(report[key_name]) for key_name in ('stable_refs', 'absolute_path_hits', 'problems')}
    report['status'] = 'BLOCKED' if report['problems'] else 'REF_AUDIT'
    report['quality_verified_by_tool'] = False
    return report


MARKDOWN_LINK_START = re.compile(r'(?<!\\)\[(?:\\.|[^\]\\\n])*\]\(')


def markdown_reference_surface(text):
    """Hide literal code while preserving offsets for accurate source lines."""
    chars = list(text)

    def hide(start, end):
        for i in range(start, end):
            if chars[i] not in '\r\n':
                chars[i] = ' '

    fence, offset = None, 0
    for line in text.splitlines(keepends=True):
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line.rstrip('\r\n'))
        if fence:
            hide(offset, offset + len(line))
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= fence[1] and not marker[2].strip():
                fence = None
        elif marker and (marker[1][0] != '`' or '`' not in marker[2]):
            fence = (marker[1][0], len(marker[1]))
            hide(offset, offset + len(line))
        offset += len(line)
    surface = ''.join(chars)
    for comment in re.finditer(r'<!--.*?-->', surface, re.S):
        hide(comment.start(), comment.end())
    surface = ''.join(chars)
    pos = 0
    while pos < len(surface):
        opening = re.search(r'`+', surface[pos:])
        if not opening:
            break
        start = pos + opening.start()
        end = pos + opening.end()
        closing = re.search(r'(?<!`)`{' + str(end - start) + r'}(?!`)', surface[end:])
        if closing:
            pos = end + closing.end()
            hide(start, pos)
        else:
            pos = end
    return ''.join(chars)


def markdown_links(text):
    """Yield (offset, destination); balance parentheses and separate titles.

    None denotes malformed link syntax rather than an silently ignored path.
    This is deliberately used only for Markdown/text carriers, never Python.
    """
    surface = markdown_reference_surface(text)
    for hit in MARKDOWN_LINK_START.finditer(surface):
        start = hit.end()
        i, depth, escaped, angle = start, 0, False, False
        while i < len(surface) and surface[i].isspace():
            i += 1
        if i < len(surface) and surface[i] == '<':
            angle = True
        while i < len(surface):
            ch = surface[i]
            if escaped:
                escaped = False
            elif ch == '\\':
                escaped = True
            elif angle:
                if ch == '>':
                    angle = False
            elif ch == '(':
                depth += 1
            elif ch == ')':
                if depth == 0:
                    break
                depth -= 1
            i += 1
        if i == len(surface) or angle:
            yield hit.start(), None
            continue
        payload = surface[start:i].strip()
        if payload.startswith('<'):
            end = re.search(r'(?<!\\)>', payload)
            if not end:
                yield hit.start(), None
                continue
            tail = payload[end.end():].strip()
            if tail and not re.fullmatch(r'"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27|\([^()]*\)', tail):
                yield hit.start(), None
                continue
            destination = payload[1:end.start()]
        else:
            destination = re.sub(r'\s+(?:"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27|\([^()]*\))\s*$', '', payload)
        yield hit.start(), re.sub(r'\\([()\[\]<>])', r'\1', destination)


def local_link_path(destination, parent):
    """Decode a local destination once; encoded # belongs to the filename."""
    raw, _, fragment = destination.partition('#')
    if raw.lower().startswith('file:'):
        uri = urlsplit(raw)
        raw = uri.path
        if uri.netloc and uri.netloc.lower() != 'localhost':
            raw = ('//' + uri.netloc + raw)
        if re.match(r'^/[A-Za-z]:[\\/]', raw):
            raw = raw[1:]
    raw = unquote(raw, errors='strict')
    anchor = unquote(fragment, errors='strict') or None
    if not raw:
        return None, anchor
    probe = Path(raw)
    if not probe.is_absolute() and not re.match(r'^[A-Za-z]:[\\/]', raw):
        probe = parent / probe
    return probe, anchor
# 前面加 (?<![A-Za-z])：否则 URL 里的 "s://" 会被当成盘符，https 变成 "ttps://"。
ABSOLUTE_PATH = re.compile(r'(?<![A-Za-z])[A-Za-z]:[\\/][^\s)\]"\',;，。、）】|]*')
FRONTMATTER = re.compile(r'^---\s*\n(.*?)\n---\s*\n', re.S)
# 只有 Markdown 类载体才适用 frontmatter 约定；.py 等脚本加 YAML 头会破坏可执行性。
FRONTMATTER_SUFFIXES = frozenset({'.md', '.markdown', '.txt', '.mdown'})
RULE_STATUS_ENUM = {'active', 'history_only'}

# 分级：阻断级不豁免就不能放行；警告与提示只记录。
# 注意分级的判据是"我引用错了"还是"我引用了一个还没登记的依据"：
#   · id 引用写错 / 目标不可达 / 目标已封存 / 锚点断 / 格式非法 = 我引用错了 → 阻断
#   · 指向一个真实存在、但没登记为规则的依据文件 = 该登记，不该阻断（否则一上线就是红灯）
CORPUS_BLOCKING = {'REF_TARGET_UNREGISTERED', 'REF_TARGET_NOT_REGISTERED', 'REF_TARGET_MISSING', 'REF_TARGET_HISTORY',
                   'REF_ANCHOR_BROKEN', 'REF_MALFORMED', 'CATALOG_ROUTE', 'FILE_UNREACHABLE'}
CORPUS_WARNING = {'REF_TARGET_NOT_REGISTERED', 'REF_TARGET_OUTSIDE_SCOPE', 'ABSOLUTE_PATH_REMAINS',
                  'FRONTMATTER_MISSING', 'ID_GAP', 'STATUS_FIELD_MISSING', 'REF_WIKILINK_UNRESOLVED'}
CORPUS_HINT = {'STATUS_NOT_ENUM'}
CORPUS_DEFAULT_ALLOWLIST = Path(__file__).with_name('corpus_allowlist.json')

# Match obsolete column counts for the contract declared on this rule.
# The old separate scene-image, scene and staging fields are obsolete in every format.
OLD_SCENE_COLUMNS = r'场景图\s*[→:：]>?\s*场景\s*[→:：]>?\s*站位'
BAR_STALE_PATTERN = re.compile(r'(?:十|九)栏|' + OLD_SCENE_COLUMNS)
NINE_COLUMN_STALE = re.compile(r'(?:十|八)栏|' + OLD_SCENE_COLUMNS)
TEN_COLUMN_STALE = re.compile(r'(?:九|八)栏|' + OLD_SCENE_COLUMNS)
BAR_HISTORY_MARK = re.compile(r'旧|历史|撤回|废止|不再|已废弃|前版|保留作|此前|原先|曾')
BAR_DEICTIC = re.compile(r'其它|其余|另外|以上|上述|前述|如下|同理')
BAR_LIVE_VERB = re.compile(r'保持|采用|默认|正式|沿用|必须|继续|使用|输出|填写|按本套|统一|规定|应为|即')
BAR_YIELD = re.compile(r'\[\[[A-Za-z0-9_\-]+|共享主项|格式主项|以.{0,20}为准|唯一主项')


def _live_stale_bar(sentence, prompt_contract_version=None):
    """Negation applies to the matched format, never a neighbouring format."""
    pattern = BAR_STALE_PATTERN
    if prompt_contract_version == 'ten-column/1':
        pattern = TEN_COLUMN_STALE
    elif prompt_contract_version in ('1.6.6-a', '1.6.7-a'):
        pattern = NINE_COLUMN_STALE
    for hit in pattern.finditer(sentence):
        before = re.split(r'[，,、]',sentence[:hit.start()])[-1]
        after = re.split(r'[，,、]',sentence[hit.end():])[0]
        if prompt_contract_version == 'ten-column/1' and hit.group() == '九栏':
            if re.search(r'音色(?:视频)?样片(?:的)?$', before) or (
                    re.search(r'(?:已有|既有)$', before) and re.match(r'(?:工程|项目|稿)', after)):
                continue
        if BAR_HISTORY_MARK.search(before+hit.group()+after):
            continue
        prefix = re.split(r'[：:]',before)[-1]
        negative = re.search(r'(?:不|勿|禁止|不得|不能|无需|无须)(?:再|要)?\s*(?:新增|增加|增设|另设|加|采用|使用|执行|输出|写成|改成|拆成|拆回|恢复|要求)?\s*(?:第)?\s*$',prefix)
        if negative and not re.search(r'(?:不能不|不得不)\s*(?:新增|增加|增设|另设|加|采用|使用|执行|输出|写成|改成|拆成|拆回|恢复|要求)?\s*(?:第)?\s*$',prefix):
            continue
        return True
    return False


def project_layer_ids(data):
    """项目层规则 id：从清单 projects 结构推出，零新增字段。"""
    ids = set()
    for profile in (data.get('projects') or {}).values():
        if not isinstance(profile, dict):
            continue
        ids.update(profile.get('always', []))
        for value in (profile.get('stages') or {}).values():
            ids.update(value)
    return ids


def _sentences(text):
    out, buf = [], ''
    for ch in text + '\n':
        if ch in '。！？；\n':
            if buf.strip():
                out.append(buf)
            buf = ''
        else:
            buf += ch
    if buf.strip():
        out.append(buf)
    return out


def _paragraphs(text):
    return [p for p in re.split(r'\n\s*\n', text) if p.strip()]


def _waiver_key(code, target):
    return (code, str(target))


def load_allowlist(path=CORPUS_DEFAULT_ALLOWLIST):
    """显式豁免表：每条须有 code / target / reason，缺一不可。

    豁免必须落盘且带原因，命令行不能临时糊过去；报告里会逐条列出用了哪些。
    """
    if not path or not Path(path).is_file():
        return {}, []
    data = load(path)
    entries = data.get('waivers') if isinstance(data, dict) else data
    if not isinstance(entries, list):
        raise ValueError('CORPUS_ALLOWLIST_INVALID')
    table, malformed = {}, []
    for row in entries:
        if not isinstance(row, dict) or not row.get('code') or not row.get('reason') or 'target' not in row:
            malformed.append(row)
            continue
        table[_waiver_key(row['code'], row['target'])] = row
    if malformed:
        raise ValueError('CORPUS_ALLOWLIST_INVALID:' + str(len(malformed)))
    return table, entries


def _corpus_item(code, severity, target, detail='', line=None):
    row = {'code': code, 'severity': severity, 'target': str(target)}
    if detail:
        row['detail'] = detail
    if line is not None:
        row['line'] = line
    return row


def _semantic_reference_check(entry, text, by_id, by_path, governed_root, registry, emit):
    """Exact object/use checks, deliberately separate from legacy fixtures."""
    sid, path = entry['id'], Path(entry['path'])
    refs, examples = reference_audit.scan_references(text, path)
    registry.examples.extend({'source_id':sid, **r} for r in examples)
    for ref in refs:
        token, line = ref.get('token',ref.get('raw_token','')), ref['line']
        if ref['syntax'] == 'wiki':
            match = RULE_REFERENCE.fullmatch(token)
            if match:
                rid, anchor = match[1], (match[2] or '').strip() or None
                target_entry = by_id.get(rid)
                if target_entry is None:
                    emit('REF_TARGET_UNREGISTERED', sid, token, line)
                    continue
                probe = Path(target_entry['path'])
            else:
                if registry.accept(sid,ref):
                    obj = registry.verified_object(sid,ref)
                    anchor = token[2:-2].partition('#')[2].split('|',1)[0] or None
                    target_path = Path(obj['path'])
                    if anchor and obj['availability'] == 'available' and target_path.is_file():
                        try:
                            _read_region(target_path.read_text(encoding='utf-8-sig'),anchor)
                        except (ValueError,UnicodeError) as exc:
                            emit('REF_ANCHOR_BROKEN',sid,token+' ('+str(exc)+')',line)
                    continue
                emit('REF_WIKILINK_UNRESOLVED' if re.fullmatch(r'\[\[[^\[\]]+\]\]',token) else 'REF_MALFORMED', sid, token, line)
                continue
        else:
            if ref.get('destination') is None or ref.get('parse_error'):
                emit('REF_MALFORMED',sid,ref.get('raw_token','')+' '+ref.get('parse_error',''),line)
                continue
            probe, anchor = local_link_path(ref['destination'], path.parent)
            probe = probe or path
            target_id = by_path.get(key(probe))
            target_entry = by_id.get(target_id) if target_id else None
            if target_entry is None:
                if registry.accept(sid,ref):
                    if anchor and probe.is_file():
                        try:
                            _read_region(probe.read_text(encoding='utf-8-sig'),anchor)
                        except (ValueError,UnicodeError) as exc:
                            emit('REF_ANCHOR_BROKEN',sid,token+' ('+str(exc)+')',line)
                    continue
                if ref['syntax'] == 'absolute':
                    emit('ABSOLUTE_PATH_REMAINS',sid,token,line)
                else:
                    try:
                        inside = probe.resolve().is_relative_to(governed_root)
                    except (OSError,ValueError):
                        inside = False
                    code = ('REF_TARGET_MISSING' if not probe.exists() else 'REF_TARGET_NOT_REGISTERED') if inside else 'REF_TARGET_OUTSIDE_SCOPE'
                    emit(code,sid,token,line)
                continue
        if not probe.is_file():
            emit('REF_TARGET_MISSING',sid,token,line)
            continue
        if target_entry.get('status') != 'active' and entry.get('status') == 'active':
            emit('REF_TARGET_HISTORY',sid,token,line)
            continue
        if anchor:
            try:
                _read_region(probe.read_text(encoding='utf-8-sig'),anchor)
            except (ValueError,UnicodeError) as exc:
                emit('REF_ANCHOR_BROKEN',sid,token+' ('+str(exc)+')',line)
                continue
        registry.rule_references.append({'source_id':sid,'source_sha256':sha(path),'target_id':target_entry['id'],
            'target_status':target_entry['status'],'path':str(probe.resolve()),'sha256':sha(probe),
            'syntax':ref['syntax'],'token':token,'line':line,'anchor':anchor})


def corpus_check(catalog_path=DEFAULT_CATALOG, allowlist_path=CORPUS_DEFAULT_ALLOWLIST):
    """规则库自洽检查：引用、锚点、元数据、编号空洞、清单路由。

    这是"规则正文自己有没有坏掉"的唯一自动检查点。设计上刻意**不**并入
    catalog()：一则避免每次读路由都扫全库，二则一条断锚不该阻断与规则维护
    无关的任务。阻断级问题的收敛靠把它当作机器检查项绑定到规则维护任务的
    交付前检查，而不是靠全局拦截。
    """
    data = load(catalog_path)
    by_id = {e['id']: e for e in data['entries']}
    by_path = {key(e['path']): e['id'] for e in data['entries']}
    try:
        governed_root = declared_scope_root(data)
    except ValueError:
        governed_root = Path(key(catalog_path)).parent
    waivers, _ = load_allowlist(allowlist_path)
    items, used, format_examples = [], set(), []

    def emit(code, target, detail='', line=None, severity=None):
        if (code, str(target)) in waivers or (code, '*') in waivers:
            used.add(_waiver_key(code, str(target)))
            if (code, '*') in waivers:
                used.add(_waiver_key(code, '*'))
            return
        if severity is None:
            severity = ('blocking' if code in CORPUS_BLOCKING
                        else 'warning' if code in CORPUS_WARNING else 'hint')
        items.append(_corpus_item(code, severity, target, detail, line))

    project_layer = project_layer_ids(data)
    registry = reference_audit.RegistryAudit(data,catalog_path,anchor_validator=_read_region)

    for problem in route_invariants(data):
        emit('CATALOG_ROUTE', catalog_path, problem)
    for problem in scope_root_errors(catalog_path, data):
        emit('CATALOG_ROUTE', catalog_path, problem)
    for problem in id_policy_errors(data):
        emit('CATALOG_ROUTE', catalog_path, problem)
    for problem in lifecycle_errors(data):
        emit('CATALOG_ROUTE', catalog_path, problem)

    # 编号空洞：R01..Rmax 之间缺号
    numbers = sorted(int(m.group(1)) for e in data['entries']
                     for m in [re.fullmatch(r'R(\d+)', str(e['id']))] if m)
    if numbers and data.get('id_policy') != 'opaque_sparse':
        for missing in range(numbers[0], numbers[-1] + 1):
            if missing not in numbers:
                emit('ID_GAP', 'R%02d' % missing, '清单未使用的编号')

    for entry in data['entries']:
        rule_id, path = entry['id'], Path(entry['path'])
        if not path.is_file():
            emit('FILE_UNREACHABLE', rule_id, str(path))
            continue
        # frontmatter 是 Markdown 约定。对 .py 等可执行脚本强加 YAML 头会直接破坏
        # 语法（脚本首行必须是 shebang/编码声明/裸代码），因此非 Markdown 条目
        # 只跳过 frontmatter 这一项，其余检查（status/格式栏等）照常执行。
        text = path.read_text(encoding='utf-8-sig', errors='replace')
        wants_frontmatter = path.suffix.lower() in FRONTMATTER_SUFFIXES and entry.get('metadata_carrier') != 'catalog'

        match = FRONTMATTER.match(text) if wants_frontmatter else None
        if wants_frontmatter and not match:
            emit('FRONTMATTER_MISSING', rule_id, str(path))
        elif match:
            fields = {}
            for line in match.group(1).splitlines():
                kv = re.match(r'^([A-Za-z_]+)\s*:\s*(.*)$', line.strip())
                if kv:
                    fields[kv.group(1)] = kv.group(2).strip().strip('"')
            status = fields.get('status')
            if status is None:
                emit('STATUS_FIELD_MISSING', rule_id, str(path))
            elif status not in RULE_STATUS_ENUM:
                emit('STATUS_NOT_ENUM', rule_id, 'status=%s' % status)

        if registry.enabled:
            _semantic_reference_check(entry,text,by_id,by_path,governed_root,registry,emit)
        else:
            # 稳定引用
            for raw in re.finditer(r'\[\[[^\[\]]*\]\]', text):
                token = raw.group(0)
                line_no = text.count('\n', 0, raw.start()) + 1
                hit = RULE_REFERENCE.fullmatch(token)
                if not hit:
                    # 正文里本来就有 Obsidian 风格的双链（用中文页名，不是规则 id）。
                    # 它们不是"写坏了"，只是无法解析成稳定引用——单列一码并只记警告，
                    # 不能按"格式非法"阻断，否则会误伤合法双链。
                    if re.fullmatch(r'\[\[[^\[\]]+\]\]', token):
                        emit('REF_WIKILINK_UNRESOLVED', rule_id, token[:60], line_no)
                    else:
                        emit('REF_MALFORMED', rule_id, token[:60], line_no)
                    continue
                target_id, anchor = hit.group(1), (hit.group(2) or '').strip() or None
                target = by_id.get(target_id)
                if target is None:
                    emit('REF_TARGET_UNREGISTERED', rule_id, token[:60], line_no)
                    continue
                if target.get('status') != 'active' and entry.get('status') == 'active':
                    emit('REF_TARGET_HISTORY', rule_id, token[:60], line_no)
                    continue
                if anchor:
                    try:
                        _read_region(Path(target['path']).read_text(encoding='utf-8-sig')
                                     if Path(target['path']).is_file() else text, anchor)
                    except ValueError as exc:
                        emit('REF_ANCHOR_BROKEN', rule_id, '%s (%s)' % (token[:60], exc), line_no)

            # 只有 Markdown/text 载体解释链接语法；脚本仍核存在性和显式稳定ID。
            for offset, target in markdown_links(text) if wants_frontmatter else ():
                line_no = text.count('\n', 0, offset) + 1
                if target is None:
                    emit('REF_MALFORMED', rule_id, '本地链接语法未闭合或标题非法', line_no)
                    continue
                if re.match(r'^(?:https?://|mailto:|data:|plugin:|app:|codex:)', target, re.I) or not target:
                    continue
                # 迁移后的链接目标本身就是稳定引用（可能带 #锚点），已在上面那一遍查过。
                # 必须先判断整个 target 再 split：否则 '[[R13#锚]]' 会被切成 '[[R13'，
                # 产生大量假的"未登记"。
                whole = target.strip()
                if RULE_REFERENCE.fullmatch(whole) or re.fullmatch(r'\[\[[^\[\]]+\]\]', whole):
                    continue
                try:
                    probe, anchor_part = local_link_path(target, path.parent)
                except (ValueError, UnicodeDecodeError) as exc:
                    emit('REF_MALFORMED', rule_id, '%s (%s)' % (target[:80], exc), line_no)
                    continue
                probe = probe or path
                resolved = key(probe)
                if resolved not in by_path:
                    # 分三种，而不是一律阻断——否则第一次跑就是一百多条永久红灯：
                    #   · 落在治理根内且文件确实没有 = 引用坏了 → 阻断
                    #   · 落在治理根内、文件在、只是没登记为规则 = 该登记 → 警告
                    #   · 落在治理根外（跨树/跨机引用）= 无法在此判真伪 → 警告
                    inside = False
                    try:
                        inside = Path(probe).resolve().is_relative_to(governed_root)
                    except (OSError, ValueError):
                        inside = False
                    if inside:
                        emit('REF_TARGET_MISSING' if not probe.exists() else 'REF_TARGET_NOT_REGISTERED',
                             rule_id, target[:80], line_no)
                    else:
                        emit('REF_TARGET_OUTSIDE_SCOPE', rule_id, target[:80], line_no)
                    continue
                target_entry = by_id[by_path[resolved]]
                # 封存材料内部链接仍是历史证据；现行正文不得依赖封存目标。
                # 只调整状态关系，真实文件缺失/坏锚点等仍按原规则检查。
                if target_entry.get('status') != 'active' and entry.get('status') == 'active':
                    emit('REF_TARGET_HISTORY', rule_id, target[:80], line_no)
                    continue
                if anchor_part and probe.is_file():
                    try:
                        _read_region(probe.read_text(encoding='utf-8-sig'), anchor_part)
                    except (ValueError, UnicodeError) as exc:
                        emit('REF_ANCHOR_BROKEN', rule_id,
                             '%s (%s)' % (target[:60], exc), line_no)

            # 裸绝对路径（只统计，不阻断）
            seen_lines = set()
            for hit in ABSOLUTE_PATH.finditer(text):
                line_no = text.count('\n', 0, hit.start()) + 1
                if line_no in seen_lines:
                    continue
                seen_lines.add(line_no)
                emit('ABSOLUTE_PATH_REMAINS', rule_id, hit.group(0)[:100], line_no)

        # 格式口径漂移：逐句判，句内带历史/撤回标记的不算
        is_project = rule_id in project_layer
        prompt_contract = entry.get('prompt_contract_version')
        if prompt_contract not in (None, '1.6.6-a', '1.6.7-a', 'ten-column/1'):
            emit('PROMPT_CONTRACT_UNKNOWN', rule_id, str(prompt_contract), severity='blocking')
        format_text,fixture_ranges = reference_audit.format_surface(text,path)
        for start,end,kind in fixture_ranges:
            if BAR_STALE_PATTERN.search(text[start:end]):
                format_examples.append({'source_id':rule_id,'path':str(path),'source_sha256':sha(path),
                    'start':start,'end':end,'line':text.count('\n',0,start)+1,
                    'example_reason':kind,'text_sha256':text_sha(text[start:end])})
        for sentence in _sentences(format_text):
            if not _live_stale_bar(sentence, prompt_contract):
                continue
            window = sentence[:16]
            if BAR_DEICTIC.search(window):
                continue
            line_no = format_text.count('\n', 0, format_text.find(sentence)) + 1
            if is_project:
                emit('FORMAT_BAR_STALE', rule_id,
                     '项目层｜%s' % sentence.strip()[:100], line_no,
                     severity='warning' if BAR_LIVE_VERB.search(sentence) else 'hint')
            else:
                emit('FORMAT_BAR_STALE', rule_id, sentence.strip()[:100], line_no,
                     severity='blocking' if BAR_LIVE_VERB.search(sentence) else 'warning')

        # 同段既引权威又复述竞争口径 —— 通用层阻断，项目层只警告。
        # 项目层有权为本剧选择不同口径（如本剧历史沿用十栏），强制阻断会让规则维护
        # 任务在原机上永远无法交付；但分歧必须**单列可见**，不能悄悄放过。
        for para in _paragraphs(format_text):
            stale = any(_live_stale_bar(s, prompt_contract) for s in _sentences(para))
            if stale and BAR_YIELD.search(para):
                line_no = format_text.count('\n', 0, format_text.find(para)) + 1
                emit('FORMAT_BAR_SELF_CONTRADICTORY', rule_id,
                     para.strip()[:110].replace('\n', ' '), line_no,
                     severity='warning' if is_project else 'blocking')

    items.extend(registry.items)
    counts = {}
    for row in items:
        counts[row['code']] = counts.get(row['code'], 0) + 1
    blocking = [row for row in items if row['severity'] == 'blocking']
    # 项目层与共享主项的已登记分歧：单列可见，但不阻断（各剧有权选择不同口径）
    divergence = [{'target': r['target'], 'code': r['code'], 'line': r.get('line'),
                   'detail': r.get('detail', '')[:110]}
                  for r in items
                  if r['code'] in ('FORMAT_BAR_STALE', 'FORMAT_BAR_SELF_CONTRADICTORY')
                  and r['target'] in project_layer]
    return {
        'schema_version': 1,
        'catalog': str(Path(catalog_path).resolve()),
        'checked_entries': len(data['entries']),
        'checked_files': sum(1 for e in data['entries'] if Path(e['path']).is_file()),
        'counts': counts,
        'project_divergences': divergence,
        'reference_registry_checked': registry.enabled,
        'reference_registry_path': registry.registry_path,
        'reference_registry_sha256': registry.registry_sha256,
        'reference_audit_tool_sha256': sha(reference_audit.__file__),
        'verified_references': registry.verified,
        'verified_rule_references': registry.rule_references,
        'unavailable_history_references': registry.unavailable,
        'literal_examples': registry.examples,
        'format_literal_examples': format_examples,
        'blocking': len(blocking),
        'warning': sum(1 for row in items if row['severity'] == 'warning'),
        'hint': sum(1 for row in items if row['severity'] == 'hint'),
        'waivers_used': [{'code': code, 'target': target} for code, target in sorted(used)],
        'waivers_declared': sorted({w.get('code', '') + ':' + str(w.get('target', '')) for w in waivers.values()}),
        'items': items,
        'status': 'BLOCKED' if blocking else 'CORPUS_CURRENT',
        'quality_verified_by_tool': False,
    }


def catalog(path=DEFAULT_CATALOG):
    data = load(path)
    # Build resolved indexes once per fresh catalog load; do not trust cached
    # keys serialized in a catalog or cache across separate filesystem checks.
    data['_closed_keys'] = [key(p) for p in data.get('closed_paths', [])]
    data['_path_status'] = {key(e['path']):e['status'] for e in data['entries']}
    if data.get('publication_status', 'active') != 'active':
        raise ValueError('CURRENT_CATALOG_NOT_ACTIVE')
    entries = data['entries']
    if len({e['id'] for e in entries}) != len(entries) or len({key(e['path']) for e in entries}) != len(entries):
        raise ValueError('DUPLICATE_RULE_ID_OR_PATH')
    if any(e['status'] not in {'active', 'history_only'} for e in entries):
        raise ValueError('INVALID_RULE_STATUS')
    for e in entries:
        if e['status'] == 'active' and blocked(e['path'], data):
            raise ValueError('ACTIVE_RULE_INSIDE_HISTORY:' + e['id'])
    lifecycle = lifecycle_errors(data) + id_policy_errors(data)
    if lifecycle:
        raise ValueError(';'.join(lifecycle))
    return data

def blocked(path, data):
    target = key(path)
    for p in data.get('_closed_keys', [key(p) for p in data.get('closed_paths', [])]):
        if target == p or target.startswith(p.rstrip('\\/') + os.sep):
            return True
    statuses = data.get('_path_status')
    if statuses is None:
        statuses = {key(e['path']):e['status'] for e in data['entries']}
    return statuses.get(target, 'active') != 'active'

def select(data, stages, project=None):
    if not stages or set(stages) - set(data['stages']):
        raise ValueError('UNKNOWN_OR_MISSING_STAGE')
    if project is not None and project not in data.get('projects', {}):
        raise ValueError('UNKNOWN_PROJECT_NO_HISTORY_FALLBACK')
    ids = set(data.get('always', []))
    for stage in stages:
        ids.update(data['stages'][stage])
    if set(data.get('required_for_every_task', [])) - ids:
        raise ValueError('ENTRYPOINT_RULE_MISSING_FROM_ROUTE')
    for stage in stages:
        if set(data.get('required_by_stage', {}).get(stage, [])) - ids:
            raise ValueError('STAGE_DEPENDENCY_MISSING_FROM_ROUTE:' + stage)
    if project is not None:
        profile = data['projects'][project]
        ids.update(profile.get('always', []))
        for stage in stages:
            ids.update(profile.get('stages', {}).get(stage, []))
    entries = {e['id']: e for e in data['entries']}
    if ids - set(entries):
        raise ValueError('CATALOG_TARGET_MISSING')
    selected = [e for e in data['entries'] if e['id'] in ids]
    if any(e['status'] != 'active' or blocked(e['path'], data) for e in selected):
        raise ValueError('HISTORY_RULE_IN_CURRENT_ROUTE')
    return selected

def _entry_applicability(entry):
    """Carry every actual catalog boundary; do not invent a scope whitelist."""
    return {k:v for k,v in entry.items() if k not in {'id','path','purpose','status'}}


def _same_json(left, right):
    # JSON booleans/numbers and missing keys must not compare as equivalent.
    return json.dumps(left,ensure_ascii=False,sort_keys=True,separators=(',',':')) == json.dumps(right,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def plan(catalog_path, stages, project=None, anchors=None):
    data = catalog(catalog_path)
    selected = select(data, stages, project)
    anchors = anchors or {}
    selected_ids = {e['id'] for e in selected}
    if set(anchors) - selected_ids:
        raise ValueError('READING_ANCHOR_RULE_NOT_IN_ROUTE')
    files = []
    for entry in selected:
        default = entry.get('default_reading_anchor','FULL_FILE')
        if not isinstance(default,str) or not default.strip():
            raise ValueError('READING_DEFAULT_ANCHOR_INVALID:'+entry['id'])
        anchor = anchors.get(entry['id'], default)
        source_text = Path(entry['path']).read_text(encoding='utf-8-sig')
        region, _ = _read_region(source_text, anchor)
        row={'id':entry['id'], 'path':entry['path'], 'sha256':sha(entry['path']),
            'purpose':entry['purpose'], 'reading_anchor':region['anchor']}
        applicability=_entry_applicability(entry)
        if applicability:
            row['applicability']=applicability
        files.append(row)
    return {'schema_version': 1, 'status': 'CURRENT_PLAN', 'catalog': str(Path(catalog_path).resolve()),
        'catalog_sha256': sha(catalog_path), 'stages': stages, 'project': project,
        'files': files,
        'reading_performed_by_tool': False, 'historical_rules_selected': False}

def validate_plan(catalog_path, plan_path, required_paths=(), current_user_paths=()):
    problems = []
    try:
        data = catalog(catalog_path)
        supplied = load(plan_path)
        if supplied.get('catalog_sha256') != sha(catalog_path) or key(supplied.get('catalog','')) != key(catalog_path):
            problems.append('READING_CATALOG_CHANGED')
        rows = supplied.get('files', [])
        anchors = {}
        for row in rows:
            if not row.get('reading_anchor'):
                problems.append('READING_REGION_MISSING:' + str(row.get('id')))
            else:
                anchors[row['id']] = row['reading_anchor']
        expected = plan(catalog_path, supplied['stages'], supplied.get('project'), anchors)
        if len({r['id'] for r in rows}) != len(rows) or {r['id'] for r in rows} != {r['id'] for r in expected['files']}:
            problems.append('READING_ROUTE_INCOMPLETE_OR_CHANGED')
        expected_files = {r['id']: r for r in expected['files']}
        for row in rows:
            ref = expected_files.get(row['id'])
            if not ref or key(row['path']) != key(ref['path']) or blocked(row['path'], data):
                problems.append('READING_PATH_NOT_CURRENT:' + row['id'])
            elif row.get('sha256') != ref['sha256']:
                problems.append('READING_SOURCE_CHANGED:' + row['id'])
            elif row.get('reading_anchor') != ref.get('reading_anchor'):
                problems.append('READING_REGION_CHANGED:' + row['id'])
            if ref:
                if row.get('purpose') != ref.get('purpose'):
                    problems.append('READING_PURPOSE_CHANGED:'+row['id'])
                if not _same_json(row.get('applicability',{}),ref.get('applicability',{})):
                    problems.append('READING_APPLICABILITY_CHANGED:'+row['id'])
                scope_keys=set(ref.get('applicability',{})) | {'scope','conditional','source_kind','not_in_default_route','applicable_project','default_reading_anchor'}
                if (set(row) & scope_keys) - set(ref):
                    problems.append('READING_APPLICABILITY_SHADOW_CHANGED:'+row['id'])
        planned = {key(r['path']) for r in rows}
        registered = {key(e['path']):e for e in data['entries']}
        user_paths = {key(p) for p in current_user_paths}
        for path in required_paths:
            if blocked(path, data):
                problems.append('HISTORY_CANNOT_BE_CURRENT_RULE:' + str(path))
            elif key(path) not in registered and key(path) not in user_paths:
                problems.append('UNREGISTERED_CANONICAL_RULE:' + str(path))
            elif key(path) in registered and key(path) not in planned:
                problems.append('DECLARED_RULE_NOT_IN_READING_PLAN:' + str(path))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        problems.append('READING_PLAN_INVALID:' + str(exc))
    return list(dict.fromkeys(problems))

def _read_region(text, anchor):
    lines = text.splitlines(keepends=True)
    if not lines:
        lines = ['']
    if anchor in (None, 'FULL_FILE'):
        start, end = 1, len(lines)
        return {'kind':'full_file', 'anchor':'FULL_FILE', 'start_line':start,
                'end_line':end}, ''.join(lines[start - 1:end])

    requested = str(anchor).strip().lstrip('#').strip()
    if not requested:
        raise ValueError('READING_ANCHOR_EMPTY')
    headings = _find_heading(lines, requested)
    if len(headings) != 1:
        raise ValueError('READING_ANCHOR_NOT_UNIQUE:' + requested)
    start_index, level = headings[0]
    end_index = len(lines)
    for index in range(start_index + 1, len(lines)):
        match = re.match(r'^\s{0,3}(#{1,6})\s+', lines[index])
        if match and len(match.group(1)) <= level:
            end_index = index
            break
    start, end = start_index + 1, end_index
    return {'kind':'markdown_heading', 'anchor':requested, 'start_line':start,
            'end_line':end}, ''.join(lines[start_index:end_index])

def _receipt_context(catalog_path, plan_path):
    return {'catalog_path':str(Path(catalog_path).resolve()),
            'catalog_sha256':sha(catalog_path),
            'plan_path':str(Path(plan_path).resolve()),
            'plan_sha256':sha(plan_path),
            'tool_path':str(Path(__file__).resolve()),
            'tool_sha256':sha(__file__)}

def append_read_receipt(receipt_path, receipt):
    path = Path(receipt_path)
    context = {k:receipt[k] for k in ('catalog_path','catalog_sha256','plan_path','plan_sha256','tool_path','tool_sha256')}
    if path.is_file():
        current = load(path)
        if current.get('schema_version') != 1 or current.get('tool') != 'rule_reader' or not isinstance(current.get('records'), list):
            raise ValueError('READ_RECEIPT_FILE_INVALID')
        if any(current.get(k) != v for k, v in context.items()):
            raise ValueError('READ_RECEIPT_PLAN_CONTEXT_MISMATCH')
    else:
        current = {'schema_version':1, 'tool':'rule_reader', **context, 'records':[]}
    current['records'].append(receipt)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(current, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)
    return current

def validate_read_receipt(catalog_path, plan_path, receipt_path, required_ids=None):
    problems = validate_plan(catalog_path, plan_path)
    if problems:
        return ['READ_RECEIPT_PLAN_INVALID:' + ';'.join(problems)]
    try:
        receipt = load(receipt_path)
        expected_context = _receipt_context(catalog_path, plan_path)
        if receipt.get('schema_version') != 1 or receipt.get('tool') != 'rule_reader':
            problems.append('READ_RECEIPT_SCHEMA_OR_TOOL_INVALID')
        for field, value in expected_context.items():
            if receipt.get(field) != value:
                problems.append('READ_RECEIPT_CONTEXT_MISMATCH:' + field)
        rows = {row['id']:row for row in load(plan_path).get('files', [])}
        required = set(required_ids if required_ids is not None else rows)
        if required - set(rows):
            problems.append('READ_RECEIPT_REQUIRED_RULE_NOT_IN_PLAN')
        records = receipt.get('records')
        if not isinstance(records, list):
            return list(dict.fromkeys(problems + ['READ_RECEIPT_RECORDS_INVALID']))
        seen = set()
        for record in records:
            if not isinstance(record, dict):
                problems.append('READ_RECEIPT_RECORD_INVALID')
                continue
            rule_id = record.get('rule_id')
            if rule_id not in rows:
                problems.append('READ_RECEIPT_RULE_NOT_IN_PLAN:' + str(rule_id))
                continue
            row = rows[rule_id]
            if not _same_json(record.get('applicability',{}),row.get('applicability',{})):
                problems.append('READ_RECEIPT_APPLICABILITY_MISMATCH:'+rule_id)
            if record.get('status') != 'SOURCE_TEXT_LOADED' or record.get('reading_performed_by_tool') is not True:
                problems.append('READ_RECEIPT_NOT_FROM_READ_ACTION:' + rule_id)
            if not record.get('read_action_id') or not record.get('read_at_utc'):
                problems.append('READ_RECEIPT_ACTION_METADATA_MISSING:' + rule_id)
            else:
                try:
                    uuid.UUID(str(record['read_action_id']))
                    read_at = datetime.fromisoformat(str(record['read_at_utc']).replace('Z','+00:00'))
                    if read_at.utcoffset() is None:
                        raise ValueError('timezone_required')
                except (ValueError, TypeError):
                    problems.append('READ_RECEIPT_ACTION_METADATA_INVALID:' + rule_id)
            if record.get('path') != str(Path(row['path']).resolve()) or record.get('source_sha256') != row['sha256']:
                problems.append('READ_RECEIPT_SOURCE_MISMATCH:' + rule_id)
            if any(record.get(k) != v for k, v in expected_context.items()):
                problems.append('READ_RECEIPT_CONTEXT_MISMATCH:' + rule_id)
            region = record.get('region')
            if not isinstance(region, dict):
                problems.append('READ_RECEIPT_REGION_MISSING:' + rule_id)
                continue
            try:
                if region.get('anchor') != row.get('reading_anchor'):
                    problems.append('READ_RECEIPT_REGION_DOES_NOT_MATCH_PLAN:' + rule_id)
                source_text = Path(row['path']).read_text(encoding='utf-8-sig')
                current_region, selected_text = _read_region(source_text, region.get('anchor'))
                if region != current_region:
                    problems.append('READ_RECEIPT_REGION_MISMATCH:' + rule_id)
                if record.get('text_sha256') != text_sha(selected_text):
                    problems.append('READ_RECEIPT_TEXT_MISMATCH:' + rule_id)
                seen.add(rule_id)
            except (OSError, ValueError, TypeError) as exc:
                problems.append('READ_RECEIPT_REGION_INVALID:' + rule_id + ':' + str(exc))
        for rule_id in sorted(required - seen):
            problems.append('READ_RECEIPT_MISSING_RULE:' + rule_id)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        problems.append('READ_RECEIPT_INVALID:' + str(exc))
    return list(dict.fromkeys(problems))

def read_current(catalog_path, rule_id, plan_path, anchor=None):
    errors = validate_plan(catalog_path, plan_path)
    if errors:
        raise ValueError(';'.join(errors))
    candidates = [r for r in load(plan_path)['files'] if r['id'] == rule_id]
    if len(candidates) != 1:
        raise ValueError('RULE_NOT_IN_CURRENT_TASK_PLAN')
    row = candidates[0]
    # Only verified canonical plan fields can enter current-text output.
    # Caller-added flat metadata cannot shadow catalog applicability.
    row={k:row[k] for k in ('id','path','sha256','purpose','reading_anchor','applicability') if k in row}
    planned_anchor = row.get('reading_anchor')
    if not planned_anchor:
        raise ValueError('READING_REGION_MISSING:' + rule_id)
    if anchor is not None and str(anchor).strip().lstrip('#').strip() != planned_anchor:
        if not (anchor == 'FULL_FILE' and planned_anchor == 'FULL_FILE'):
            raise ValueError('READING_ANCHOR_DIFFERS_FROM_PLAN:' + rule_id)
    text = Path(row['path']).read_text(encoding='utf-8-sig')
    region, selected_text = _read_region(text, planned_anchor)
    receipt = {'schema_version':1, 'tool':'rule_reader', 'status':'SOURCE_TEXT_LOADED',
        'reading_performed_by_tool':True, 'read_action_id':str(uuid.uuid4()),
        'read_at_utc':datetime.now(timezone.utc).isoformat(), 'rule_id':rule_id,
        'path':str(Path(row['path']).resolve()), 'source_sha256':row['sha256'],
        **_receipt_context(catalog_path, plan_path), 'region':region,
        'text_sha256':text_sha(selected_text)}
    if row.get('applicability'):
        receipt['applicability']=row['applicability']
    return {**row, 'status':'CURRENT_TEXT', 'region':region, 'text':selected_text,
            'read_receipt':receipt}

def read_history(catalog_path, rule_id, request_path, quote):
    # A textual request is evidence to review, not an automatic human-authentication mechanism.
    data = catalog(catalog_path)
    candidates = [e for e in data['entries'] if e['id'] == rule_id and e['status'] == 'history_only']
    if len(candidates) != 1 or not request_path or not quote:
        raise ValueError('EXPLICIT_USER_HISTORY_REQUEST_REQUIRED')
    request = Path(request_path).read_text(encoding='utf-8-sig')
    if quote not in request or not any(token in quote for token in ('旧','历史','追溯','归档')):
        raise ValueError('HISTORY_REQUEST_QUOTE_MISSING_OR_NOT_EXPLICIT')
    row = candidates[0]
    source = row.get('archive_path', row['path'])
    return {'id':rule_id,'status':'HISTORY_REFERENCE_ONLY','path':source,'sha256':sha(source),
            'request_path':str(request_path),'request_sha256':sha(request_path),'request_quote':quote,
            'cannot_override_current_rules':True,'human_authorization_requires_agent_review':True,
            'text':Path(source).read_text(encoding='utf-8-sig')}

def validate_learning(path, catalog_path=DEFAULT_CATALOG):
    problems = []
    try:
        record = load(path)
        data = catalog(catalog_path)
        if not record.get('observation') or not record.get('affected_scope') or record.get('cause_status') not in {'known','unknown'}:
            problems.append('LEARNING_OBSERVATION_SCOPE_CAUSE_REQUIRED')
        mode = record.get('decision')
        if mode not in {'rule_updated','existing_rule_enforcement','pending'}:
            problems.append('LEARNING_DECISION_REQUIRED')
        if mode == 'pending':
            if not record.get('pending_reason'):
                problems.append('LEARNING_PENDING_REASON_REQUIRED')
        else:
            for field in ('correction_evidence','recheck_evidence','self_check_evidence'):
                refs = record.get(field, [])
                if not refs or any(not Path(r['path']).is_file() or sha(r['path']) != r['sha256'] for r in refs):
                    problems.append('LEARNING_EVIDENCE_MISSING_OR_CHANGED:' + field)
            if mode == 'rule_updated':
                refs = record.get('rule_updates', [])
                active = {e['id']: e for e in data['entries'] if e['status'] == 'active'}
                if not refs:
                    problems.append('LEARNING_RULE_UPDATE_REQUIRED')
                for r in refs:
                    e = active.get(r.get('id'))
                    if not e or r.get('after_sha256') != sha(e['path']) or not r.get('before_path') or not Path(r['before_path']).is_file() or sha(r['before_path']) != r.get('before_sha256') or r['before_sha256'] == r['after_sha256']:
                        problems.append('LEARNING_RULE_VERSION_NOT_UPDATED:' + str(r.get('id')))
            elif not record.get('no_new_rule_reason'):
                problems.append('LEARNING_EXISTING_RULE_REASON_REQUIRED')
        if record.get('media_verified') is True and not record.get('media_evidence'):
            problems.append('LEARNING_MEDIA_EVIDENCE_REQUIRED')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        problems.append('LEARNING_RECORD_INVALID:' + str(exc))
    return list(dict.fromkeys(problems))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['plan','check','read','history','check-learning','refs','route-check','corpus-check'])
    parser.add_argument('--catalog',type=Path,default=DEFAULT_CATALOG)
    parser.add_argument('--stage',action='append',default=[])
    parser.add_argument('--project')
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--id', action='append')
    parser.add_argument('--request',type=Path)
    parser.add_argument('--quote')
    parser.add_argument('--anchor',action='append',help='Plan: RULE_ID=section title (repeatable). Read: optional anchor confirmation')
    parser.add_argument('--receipt',type=Path,help='Append the read action receipt to this JSON file')
    parser.add_argument('--record',type=Path)
    parser.add_argument('--root',action='append',default=[],help='refs: recursively audit Markdown, JSON, Python, JS/TS, YAML and HTML directories or explicit files')
    parser.add_argument('--allow',type=Path,help='corpus-check: explicit waiver file (default: same-dir corpus_allowlist.json)')
    parser.add_argument('--report',type=Path)
    parser.add_argument("--compact", action="store_true", help="Print source text once for read, otherwise a result summary; requires --report")
    args=parser.parse_args()
    if args.compact and args.report is None:
        parser.error("COMPACT_REQUIRES_REPORT")
    if args.command == 'refs' and args.report:
        output_key = key(args.report)
        if output_key == key(args.catalog) or any(not Path(root).is_dir() and key(root) == output_key for root in args.root):
            parser.error('REF_REPORT_MUST_DIFFER_FROM_INPUT')
    compact_required_ids = None
    try:
        if args.command in {'read', 'history'}:
            if args.id and len(args.id) > 1:
                raise ValueError(args.command.upper() + '_ACCEPTS_ONE_ID')
            args.id = args.id[0] if args.id else None
        if args.command=='plan':
            if args.id:
                raise ValueError('PLAN_DOES_NOT_SELECT_BY_ID')
            anchors={}
            for item in args.anchor or []:
                if '=' not in item:
                    raise ValueError('READING_ANCHOR_MUST_BE_RULE_EQUALS_TITLE')
                rule_id, anchor = item.split('=',1)
                if not rule_id.strip() or not anchor.strip() or rule_id.strip() in anchors:
                    raise ValueError('READING_ANCHOR_INVALID_OR_DUPLICATE')
                anchors[rule_id.strip()] = anchor.strip()
            result=plan(args.catalog,args.stage,args.project,anchors)
            if args.compact:
                declared = load(args.catalog)
                if 'required_for_every_task' in declared or 'required_by_stage' in declared:
                    required = set(declared.get('required_for_every_task', []))
                    for stage in result['stages']:
                        required.update(declared.get('required_by_stage', {}).get(stage, []))
                    compact_required_ids = [r['id'] for r in result['files'] if r['id'] in required]
        elif args.command=='check':
            errors=validate_plan(args.catalog,args.plan)
            result={'status':'BLOCKED' if errors else 'CURRENT_PLAN','errors':errors}
        elif args.command=='read':
            if args.receipt is None:
                raise ValueError('READ_REQUIRES_RECEIPT_PATH')
            if args.report and key(args.report) == key(args.receipt):
                raise ValueError('READ_RECEIPT_AND_REPORT_MUST_DIFFER')
            read_anchor=args.anchor[0] if args.anchor else None
            if args.anchor and len(args.anchor) > 1:
                raise ValueError('READ_ACCEPTS_ONE_ANCHOR_CONFIRMATION')
            result=read_current(args.catalog,args.id,args.plan,read_anchor)
            append_read_receipt(args.receipt,result['read_receipt'])
            result['receipt_path']=str(args.receipt.resolve())
            result['receipt_file_sha256']=sha(args.receipt)
        elif args.command=='refs':result=ref_report(args.catalog,args.root or [args.catalog.parent],report_path=args.report)
        elif args.command=='route-check':
            problems=route_invariants(catalog(args.catalog))+scope_root_errors(args.catalog)
            result={'status':'BLOCKED' if problems else 'ROUTE_CURRENT','errors':problems,
                    'quality_verified_by_tool':False}
        elif args.command=='corpus-check':result=corpus_check(args.catalog,args.allow or CORPUS_DEFAULT_ALLOWLIST)
        elif args.command=='history':result=read_history(args.catalog,args.id,args.request,args.quote)
        else:
            errors=validate_learning(args.record,args.catalog)
            result={'status':'BLOCKED' if errors else 'LEARNING_RECORD_CURRENT','errors':errors,'professional_quality_verified':False}
    except (OSError,ValueError,KeyError,TypeError) as exc:result={'status':'BLOCKED','errors':[str(exc)]}
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if args.compact and result.get('status') == 'CURRENT_TEXT':
        print(result['text'], end='')
    elif args.compact:
        shown = {k: result[k] for k in ('status', 'errors', 'problems', 'blocking', 'warning', 'hint', 'checked_files', 'items') if k in result}
        shown.update(report_path=str(args.report.resolve()), report_sha256=sha(args.report))
        if 'files' in result:
            shown['selected_rules'] = len(result['files'])
        if args.command == 'plan' and result.get('status') == 'CURRENT_PLAN' and compact_required_ids is not None:
            shown['required_rule_ids'] = compact_required_ids
        print(json.dumps(shown, ensure_ascii=False))
    else:
        print(json.dumps(result,ensure_ascii=False,indent=2))
    return 1 if result['status']=='BLOCKED' else 0

if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    raise SystemExit(main())
