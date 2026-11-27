"""Exact, source-bound reference evidence; a registry is never a waiver.

Only the objects and source tokens actually declared here are accepted.  Every
audit rechecks their current bytes/type, current source bytes and quoted use.
The scanner exposes full tokens, so directories and line-level exceptions
cannot accidentally accept neighbouring references.
"""
import argparse
import ast
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

TEXT_SUFFIXES = {'.md', '.markdown', '.mdown', '.txt'}
EXTERNAL = re.compile(r'^(?:https?://|mailto:|data:|plugin:|app:|codex:)', re.I)
DRIVE_START = re.compile(r'(?<![A-Za-z])[A-Za-z]:[\\/]')
WIKI = re.compile(r'\[\[[^\[\]]*\]\]')
LINK_START = re.compile(r'(?<!\\)\[(?:\\.|[^\]\\\n])*\]\(')
SHA = re.compile(r'[0-9a-fA-F]{64}')
KINDS = {'evidence', 'research_input', 'history', 'runtime_path', 'path_fact'}
ARTIFACTS = {'evidence', 'research_input', 'historical_source', 'runtime_path'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def path_key(path):
    return os.path.normcase(str(Path(path).resolve()))


def directory_sha(path):
    """Version the exact directory's direct names/types, not arbitrary children."""
    rows = [(p.name, 'directory' if p.is_dir() else 'file' if p.is_file() else 'other')
            for p in Path(path).iterdir()]
    payload = json.dumps(sorted(rows), ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def _code_ranges(text):
    ranges, fence, offset = [], None, 0
    for line in text.splitlines(keepends=True):
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line.rstrip('\r\n'))
        if fence:
            ranges.append((offset, offset + len(line), 'fenced_json' if fence[2] == 'json' else 'fenced'))
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= fence[1] and not marker[2].strip():
                fence = None
        elif marker and (marker[1][0] != '`' or '`' not in marker[2]):
            fence = (marker[1][0], len(marker[1]), marker[2].strip().split()[0].lower() if marker[2].strip() else '')
            ranges.append((offset, offset + len(line), 'fenced_json' if fence[2] == 'json' else 'fenced'))
        offset += len(line)
    chars = list(text)
    for start, end, _ in ranges:
        chars[start:end] = ['\n' if c == '\n' else '\r' if c == '\r' else ' ' for c in chars[start:end]]
    surface = ''.join(chars)
    for comment in re.finditer(r'<!--.*?-->', surface, re.S):
        ranges.append((comment.start(), comment.end(), 'comment'))
        chars[comment.start():comment.end()] = ['\n' if c == '\n' else '\r' if c == '\r' else ' '
                                                for c in chars[comment.start():comment.end()]]
    surface, pos = ''.join(chars), 0
    while pos < len(surface):
        opening = re.search(r'`+', surface[pos:])
        if not opening:
            break
        start, end = pos + opening.start(), pos + opening.end()
        closing = re.search(r'(?<!`)`{' + str(end-start) + r'}(?!`)', surface[end:])
        if closing:
            pos = end + closing.end()
            ranges.append((start, pos, 'inline'))
        else:
            pos = end
    return sorted(ranges)


def _python_literal_ranges(text):
    """AST-only fixture recognition; no Python is executed by this scanner."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return [], []
    parents = {child:parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    offsets, offset = [], 0
    lines = text.splitlines(keepends=True)
    for line in lines:
        offsets.append(offset)
        offset += len(line)
    literals, fixtures = [], []
    for node in ast.walk(tree):
        if not isinstance(node,ast.Constant) or not isinstance(node.value,str) or not hasattr(node,'end_lineno'):
            continue
        # AST columns are UTF-8 bytes, while the reference offsets are chars.
        def index(lineno, column):
            return offsets[lineno-1]+len(lines[lineno-1].encode('utf-8')[:column].decode('utf-8'))
        start, end = index(node.lineno,node.col_offset), index(node.end_lineno,node.end_col_offset)
        parent = parents.get(node)
        docstring = isinstance(parent,ast.Expr) and isinstance(parents.get(parent),(ast.Module,ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and parents[parent].body[0] is parent
        if not docstring:
            literals.append((start,end,'python_literal'))
        chain, ancestor = [], parent
        while ancestor is not None:
            chain.append(ancestor)
            ancestor = parents.get(ancestor)
        test_function = any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and re.search(r'^test_|self.?test|fixture|mock',n.name,re.I) for n in chain)
        assign = next((n for n in chain if isinstance(n,(ast.Assign,ast.AnnAssign))),None)
        targets = assign.targets if isinstance(assign,ast.Assign) else [assign.target] if assign else []
        runtime_temp = any(isinstance(n,ast.Name) and n.id.lower() in {'temp_root','temp_dir','temporary_root'} for target in targets for n in ast.walk(target))
        if test_function and not runtime_temp and not docstring:
            fixtures.append((start,end,'python_fixture'))
    return literals, fixtures


def _mask(text, ranges):
    chars = list(text)
    for start, end, *_ in ranges:
        for i in range(start, end):
            if chars[i] not in '\r\n':
                chars[i] = ' '
    return ''.join(chars)


def reference_surface(text):
    return _mask(text, _code_ranges(text))


def format_surface(text, source_path):
    """Mask only AST-proven test literal data for format diagnostics.

    This is a separate view: reference identity/use scanning never receives
    it. Docstrings, non-test render/template strings and other source text
    remain visible. Invalid Python is conservative and masks nothing.
    """
    fixtures = []
    if Path(source_path).suffix.lower()=='.py':
        candidates = _python_literal_ranges(text)[1]
        try:
            tree=ast.parse(text)
            parents={child:parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
            lines=text.splitlines(keepends=True)
            offsets,offset=[],0
            for line in lines:
                offsets.append(offset)
                offset+=len(line)
            for node in ast.walk(tree):
                if not isinstance(node,ast.Constant) or not isinstance(node.value,str):
                    continue
                owner=parents.get(node)
                while owner is not None and not isinstance(owner,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    owner=parents.get(owner)
                # The nearest owner must be an actual test/selftest function.
                # A nested render function or a vaguely named mock/fixture
                # production function does not inherit a whole outer skip.
                if owner is None or not re.search(r'^test_|^_?self_?test$',owner.name,re.I):
                    continue
                start=offsets[node.lineno-1]+len(lines[node.lineno-1].encode('utf-8')[:node.col_offset].decode('utf-8'))
                end=offsets[node.end_lineno-1]+len(lines[node.end_lineno-1].encode('utf-8')[:node.end_col_offset].decode('utf-8'))
                if any(a==start and b==end for a,b,_ in candidates):
                    fixtures.append((start,end,'python_ast_test_literal'))
        except SyntaxError:
            pass
    return _mask(text,fixtures), fixtures


def wiki_occurrences(text, source_path):
    """Inline real IDs remain dependencies; only explicit placeholders vanish."""
    ranges = _code_ranges(text)
    # Fenced code is literal syntax.  Inline code often names an actual rule,
    # and therefore is not globally hidden for the stable-ID check.
    suffix = Path(source_path).suffix.lower()
    mask_ranges = [r for r in ranges if r[2] != 'inline'] if suffix in TEXT_SUFFIXES else []
    if suffix == '.py':
        mask_ranges.extend(_python_literal_ranges(text)[0])
    surface = _mask(text, mask_ranges)
    for hit in WIKI.finditer(surface):
        enclosing = next((r for r in ranges if r[0] <= hit.start() < r[1]), None)
        token = hit.group()
        placeholder = bool(re.fullmatch(r'\[\[(?:规则ID|RULE_ID|rule_id|ID)(?:#[^\]]+)?\]\]', token))
        if enclosing and enclosing[2] == 'inline' and placeholder:
            continue
        yield {'syntax':'wiki','start':hit.start(),'end':hit.end(),'token':token,
               'raw_token':token,'destination':token}


def markdown_occurrences(text):
    """Balanced Markdown destinations, with original ranges and full tokens."""
    surface = reference_surface(text)
    for hit in LINK_START.finditer(surface):
        start, i, depth, escaped, angle = hit.end(), hit.end(), 0, False, False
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
        row = {'syntax': 'markdown', 'start': hit.start(), 'end': min(i+1, len(text)),
               'raw_token': text[hit.start():min(i+1, len(text))], 'destination': None}
        if i == len(surface) or angle:
            yield row
            continue
        payload = surface[start:i].strip()
        if payload.startswith('<'):
            end = re.search(r'(?<!\\)>', payload)
            if not end:
                yield row
                continue
            tail = payload[end.end():].strip()
            if tail and not re.fullmatch(r'"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27|\([^()]*\)', tail):
                yield row
                continue
            destination = payload[1:end.start()]
        else:
            destination = re.sub(r'\s+(?:"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27|\([^()]*\))\s*$', '', payload)
        row['destination'] = re.sub(r'\\([()\[\]<>])', r'\1', destination)
        row['token'] = row['destination']
        yield row


def local_path(destination, parent):
    raw, _, fragment = destination.partition('#')
    if raw.lower().startswith('file:'):
        uri = urlsplit(raw)
        raw = uri.path
        if uri.netloc and uri.netloc.lower() != 'localhost':
            raw = '//' + uri.netloc + raw
        if re.match(r'^/[A-Za-z]:[\\/]', raw):
            raw = raw[1:]
    raw = unquote(raw, errors='strict')
    anchor = unquote(fragment, errors='strict') or None
    if not raw:
        return None, anchor
    probe = Path(raw)
    if not probe.is_absolute() and not re.match(r'^[A-Za-z]:[\\/]', raw):
        probe = Path(parent) / probe
    return probe, anchor


def _line_context(text, start):
    before = text.rfind('\n', 0, start) + 1
    after = text.find('\n', start)
    return text[before:after if after >= 0 else len(text)].rstrip('\r')


def _absolute_end(text, start, enclosing=None):
    """Quotes/backticks/angles delimit space-containing paths unambiguously."""
    limit = enclosing[1] if enclosing else text.find('\n', start)
    if limit < 0:
        limit = len(text)
    preceding = text[start-1:start]
    if preceding in {'"', "'", '<', '`', '“', '‘'}:
        delimiter = {'<':'>','“':'”','‘':'’'}.get(preceding,preceding)
        ending = text.find(delimiter, start)
        if ending >= 0 and ending <= limit:
            return ending
    end = start
    while end < limit:
        ch = text[end]
        if ch in '\r\n`"\'<>;,，。；、）】|”’':
            break
        # Bare whitespace is part of a path only when followed by more path
        # text.  A conjunction/quoted prose begins a new context, not a suffix.
        if ch.isspace() and re.match(r'\s+(?:与|和|或|及|为|是|等|但|则|并|而|--|[A-Za-z]:[\\/]|https?://|\[)', text[end:]):
            break
        end += 1
    return end


def _is_absolute_example(token, context, enclosing, text, start, suffix):
    if enclosing and enclosing[2] == 'fenced_json':
        return True
    if text[start-1:start] == '“' and re.search(r'(?:都)?不能单独(?:作为命中依据|判(?:范围|适用))',context):
        return True
    if enclosing and re.search(r'(?:\.\.\.|…|<[^>]+>|\{[^}]+\})', token, re.I):
        return True
    # An inline path used as a real location is not literal-example code.
    # Explicit example prose applies to this token, never the whole line.
    prefix = context[:max(0, context.find(token))]
    prefix = re.split(r'[。；！？;]',prefix)[-1]
    if enclosing and enclosing[2] == 'fenced':
        nearby = text[max(0, start-250):start]
        return bool(re.search(r'(?:示例|例如|样例|夹具|pytest fixture|测试夹具|example|fixture)', nearby, re.I))
    if enclosing and re.search(r'(?:示例|例如|样例|夹具|占位|example|fixture)', prefix, re.I):
        return True
    if suffix == '.py' and re.search(r'(?:fixture|mock|example|dummy)', context, re.I):
        return True
    return False


def scan_references(text, source_path):
    """Return offset-bound references and a separate literal-example layer.

    All absolute paths are returned complete; Markdown destination ranges are
    consumed once, avoiding the former duplicate ABSOLUTE_PATH_REMAINS hit.
    """
    path, rows, examples = Path(source_path), [], []
    suffix, ranges = path.suffix.lower(), _code_ranges(text)
    python_literals, python_fixtures = _python_literal_ranges(text) if suffix == '.py' else ([],[])
    markdown = list(markdown_occurrences(text)) if suffix in TEXT_SUFFIXES else []
    for row in markdown:
        target = row['destination']
        if target is None or (target and not EXTERNAL.match(target) and not WIKI.fullmatch(target.strip())):
            rows.append(row)
    rows.extend(wiki_occurrences(text, path))
    wiki_starts = {r['start'] for r in rows if r['syntax']=='wiki'}
    for hit in WIKI.finditer(text):
        if hit.start() not in wiki_starts:
            examples.append({'syntax':'wiki','start':hit.start(),'end':hit.end(),
                             'token':hit.group(),'raw_token':hit.group(),'destination':hit.group(),
                             'example_reason':'literal_wiki_example'})
    # Link destinations, labels and comments already have a dedicated meaning.
    consumed = [(r['start'], r['end'], 'markdown') for r in markdown]
    consumed += [(r['start'], r['end'], 'wiki') for r in rows if r['syntax'] == 'wiki']
    consumed += [r for r in ranges if r[2] == 'comment']
    for hit in DRIVE_START.finditer(text):
        start = hit.start()
        if any(lo <= start < hi for lo, hi, *_ in consumed):
            continue
        enclosing = next((r for r in ranges if r[0] <= start < r[1]), None)
        end = _absolute_end(text, start, enclosing)
        token = text[start:end].rstrip()
        # JSON/Python display escapes are syntax, not extra path separators.
        if suffix in {'.py', '.json'} or enclosing:
            token = token.replace('\\\\', '\\')
        context = _line_context(text, start)
        row = {'syntax': 'absolute', 'start': start, 'end': start+len(text[start:end].rstrip()),
               'token': token, 'raw_token': text[start:end].rstrip(), 'destination': token}
        if any(a <= start < b for a,b,*_ in python_fixtures) or _is_absolute_example(token, context, enclosing, text, start, suffix):
            row['example_reason'] = 'explicit_literal_example'
            examples.append(row)
        else:
            rows.append(row)
    for row in rows + examples:
        row['line'] = text.count('\n', 0, row['start']) + 1
        row['context'] = _line_context(text, row['start'])
        if row['syntax'] != 'wiki' and row.get('destination'):
            try:
                target, anchor = local_path(row['destination'], path.parent)
                row['resolved_path'] = str((target or path).resolve())
                row['anchor'] = anchor
            except (OSError, ValueError, UnicodeError) as exc:
                row['parse_error'] = str(exc)
    return sorted(rows, key=lambda r: r['start']), sorted(examples, key=lambda r: r['start'])


def _frontmatter(text):
    match = re.match(r'^---\s*\n(.*?)\n---\s*\n', text, re.S)
    fields = {}
    if match:
        for line in match[1].splitlines():
            kv = re.match(r'^([A-Za-z_]+)\s*:\s*(.*)$', line.strip())
            if kv:
                fields[kv[1]] = kv[2].strip().strip('"\'')
    return fields


def _json_scalar_ranges(text):
    """JSON data stays data: locate each real scalar and its exact key path."""
    try:
        json.loads(text)
        decoder, rows = json.JSONDecoder(), []

        def skip(i):
            while i < len(text) and text[i].isspace():
                i += 1
            return i

        def value(i, keys):
            i = skip(i)
            if text[i] == '{':
                i = skip(i+1)
                if text[i] == '}':
                    return i+1
                while True:
                    key, i = decoder.raw_decode(text, i)
                    i = skip(i)
                    i = value(i+1, keys+[key])
                    i = skip(i)
                    if text[i] == '}':
                        return i+1
                    i = skip(i+1)
            if text[i] == '[':
                i, index = skip(i+1), 0
                if text[i] == ']':
                    return i+1
                while True:
                    i = skip(value(i, keys+[index]))
                    if text[i] == ']':
                        return i+1
                    i, index = skip(i+1), index+1
            scalar, end = decoder.raw_decode(text, i)
            rows.append((i, end, keys, scalar))
            return end

        value(0, [])
        return rows
    except (ValueError, TypeError, IndexError, RecursionError):
        # This is purpose evidence only. A parse failure never masks any path.
        return []


def _semantic_views(quote, ref):
    """Keep source offsets while separating reference nouns from operators.

    Destination names are identity, never command/purpose evidence. The
    directive view replaces all reference nodes with markers. The purpose
    view retains visible labels in the verified quote, so an explicitly
    grouped delivery/source list still has its stated common purpose.
    """
    pos = ref.get('_usage_offset', quote.find(ref.get('raw_token', '')))
    if pos < 0:
        pos = quote.find(ref.get('token', ''))
    nodes = list(markdown_occurrences(quote))
    consumed = [(r['start'],r['end']) for r in nodes]
    for hit in WIKI.finditer(quote):
        if not any(a <= hit.start() < b for a,b in consumed):
            nodes.append({'syntax':'wiki','start':hit.start(),'end':hit.end(),'raw_token':hit.group()})
            consumed.append((hit.start(),hit.end()))
    ranges = _code_ranges(quote)
    for hit in DRIVE_START.finditer(quote):
        if not any(a <= hit.start() < b for a,b in consumed):
            enclosing = next((r for r in ranges if r[0] <= hit.start() < r[1]),None)
            end = _absolute_end(quote,hit.start(),enclosing)
            nodes.append({'syntax':'absolute','start':hit.start(),'end':end})
            consumed.append((hit.start(),end))
    commands, purpose, label = list(quote), list(quote), ''
    for node in nodes:
        start,end = node['start'],node['end']
        current = start <= pos < end
        raw = quote[start:end]
        own_label = ''
        if node['syntax']=='markdown':
            found = re.match(r'\[((?:\\.|[^\]\\])*)\]',raw)
            own_label = found[1] if found else ''
        elif node['syntax']=='wiki':
            wiki = raw[2:-2]
            own_label = wiki.split('|',1)[-1] if '|' in wiki else wiki.split('#',1)[0]
        masked = ['\n' if c=='\n' else '\r' if c=='\r' else ' ' for c in raw]
        commands[start:end] = masked
        purpose[start:end] = masked
        commands[start] = '\ufff0' if current else '\ufff1'
        purpose[start:start+len(own_label)] = list(own_label)
        if current:
            label = own_label
            pos = start
    return ''.join(commands), ''.join(purpose), pos, label


def _negated_command(prefix, start):
    before = prefix[:start]
    if re.search(r'(?:不能不|不得不)\s*$',before):
        return False
    return bool(re.search(r'(?:不|勿|禁止|不得|不能|不再|无须|无需|不必)(?:要|再)?\s*$',before))


def _reference_commands(view, pos):
    """Operators must actually select this node, including explicit lists."""
    lo = max(view.rfind(c,0,pos) for c in '。；！？\n')+1
    endings = [view.find(c,pos) for c in '。；！？\n']
    hi = min((x for x in endings if x>=0),default=len(view))
    before,after = view[lo:pos],view[pos+1:hi]
    # Marked sibling nodes are allowed only in a coordinated object list.
    # Ordinary words such as "本页及当前真实输入" cannot silently retarget it.
    tail = r'[\s`*《》\[\]（）()"\x27“”‘’、,，和与及\ufff1]*$'
    read = re.search(r'(?:必须|须|应|先|优先|实际)?\s*(?:读取|阅读|打开|研读|查阅|读)\s*(?:(?:当前|本轮|对应|本剧|该|这份)(?:原文|输入|资料|规则|方法|规范|流程|技能)?)?'+tail,before)
    select = re.search(r'(?:必须|须|应|先|优先)?\s*(?P<operator>采用|按|依据|以)\s*(?:(?:本|该|这份)?(?:规则|方法|规范|流程|技能))?'+tail,before)
    strong = re.search(r'(?:必须|须|应|先|优先)?\s*(?:遵守|执行)\s*(?:(?:本|该|这份)?(?:规则|方法|规范|流程|技能))?'+tail,before)
    read = bool(read and not _negated_command(before,read.start()))
    select = bool(select and not _negated_command(before,select.start()))
    strong = bool(strong and not _negated_command(before,strong.start()))
    post = re.match(r'[\s`*"\x27“”‘’]*(?:(?:是|为|作为|应为)\s*)?(?:唯一(?:专业)?(?:规则|规范|方法|流程|技能|主项)|(?:现行|当前)(?:执行)?依据|必须(?:遵守|执行)|(?:作为|用作).{0,8}(?:现行|执行).{0,8}依据)',after)
    return read,select,strong or bool(post),lo,hi


def _usage_problem(kind, quote, ref, obj, known_paths, target_text, source_status='active'):
    """Conservative proof from current source text plus actual target identity."""
    key = path_key(obj['path'])
    if key in known_paths:
        return 'REF_RULE_DEPENDENCY_DISGUISED'
    historical_relationship = (source_status == 'history_only' and kind == 'history' and
                               obj['status'] == 'history_only' and obj['artifact_kind'] == 'historical_source')
    # The historical source's catalog identity is independently validated.
    # Its old imperative wording is still retained literally, but cannot enter
    # a current read plan.  Exact source/token/object checks have already run;
    # this changes only the effect of that historically recorded instruction.
    if historical_relationship:
        return None
    command_view,visible_quote,pos,label = _semantic_views(quote,ref)
    read,select,strong,lo,hi = _reference_commands(command_view,pos)
    clause = visible_quote[lo:hi]
    # A historical heading describes retained source identity. It never
    # cancels a new live instruction selecting a reference below that heading.
    tracing_condition = bool(re.search(r'(?:仅|只).{0,28}(?:用户|明确).{0,18}追溯.{0,12}(?:时|才)',command_view[lo:pos]))
    historical = bool(re.search(r'仅.{0,24}(?:历史|追溯|证据)|只.{0,18}(?:历史|追溯|证据)|不.{0,24}(?:作为|作|用于).{0,18}(?:现行|执行|开工|读取).{0,12}(?:依据|入口|依赖)|已(?:废弃|撤回)|缺件',clause))
    historical_scope = bool(re.search(r'下表.{0,30}(?:仅|只).{0,40}(?:当时|历史).{0,40}证据.{0,40}不.{0,20}(?:依赖|入口)',visible_quote))
    rule_label = bool(re.search(r'规则|规范|方法|流程|技能|预检|必读|读取协议|ROLE|SKILL',label,re.I))
    before,after = command_view[lo:pos],command_view[pos+1:hi]
    # Selecting an audio directory or a novel is not selecting a method.
    # The source must assign actual rule/method authority to this selected
    # node, or require execution of the rule/process after selecting it.
    authority_before = bool(re.search(r'(?:技术|执行|现行|当前|唯一|专业)?(?:规则|规范|方法|流程|技能|主项)(?:以|按|依据|为|是|在|见|指向|请见|参考|来源为)?[\s`*"\x27“”‘’]*$',before))
    authority_after = bool(re.match(r'[\s`*"\x27“”‘’]*(?:(?:为|是|作|作为)(?:当前|现行|唯一)?(?:规则|规范|方法|流程|技能|主项|执行依据)|(?:执行|遵守).{0,20}(?:当前|现行|规则|规范|方法|流程))',after))
    strong = strong or authority_before or (select and (rule_label or authority_after))
    # A retired paragraph can retain its old handoff instruction literally.
    # This requires explicit paragraph-level replacement, exact historical
    # object identity, and no new "current/this round" instruction at the node.
    paragraph_break = command_view.rfind('\n\n',0,pos)
    paragraph_start = paragraph_break+2 if paragraph_break>=0 else 0
    retired_paragraph = bool(re.search(r'(?:此段|本段|该段).{0,25}保留.{0,30}历史.{0,90}已被.{0,65}替代',command_view[paragraph_start:pos],re.S))
    current_command = bool(re.search(r'(?:当前|现在|本轮|现行|仍须|重新).{0,12}(?:先读|必须|遵守|执行|按|读取|阅读)',before) or re.search(r'(?:执行|遵守).{0,10}(?:当前|现行)',after))
    retired_instruction = (retired_paragraph and not current_command and kind=='history' and obj['status']=='history_only' and obj['artifact_kind']=='historical_source')
    required_json_role = any(isinstance(k,str) and k.lower() in {'required_rule','required_rules','execution_rule','execution_rules','active_rule','active_rules','execution_method','mandatory_skill','mandatory_skills'} for k in ref.get('_json_path',[]))
    if required_json_role or ((strong or (read and (rule_label or kind in {'history','path_fact','runtime_path'}) and not tracing_condition)) and not retired_instruction):
        return 'REF_RULE_DEPENDENCY_DISGUISED'
    fields = _frontmatter(target_text)
    explicit_rule = (fields.get('status') == 'active' and
                     (fields.get('reading_level') in {'P0', 'P1', 'P2', 'P3'} or
                      fields.get('memory_level') in {'core', 'domain_rule', 'method'}))
    # status:active alone, a filename, and a research report are insufficient.
    target_obligation = bool(re.search(r'(?:本规则|本规范|唯一主项|本方法|适用范围).{0,80}(?:必须|执行|遵守|先读|读取)|(?:必须|遵守).{0,24}(?:本规则|本规范)', target_text, re.S))
    if explicit_rule and target_obligation and not (kind == 'history' and (historical or historical_scope or tracing_condition or retired_instruction)):
        return 'REF_RULE_DEPENDENCY_DISGUISED'
    current_input_action = bool(re.match(r'[\s`*"\x27“”‘’]*(?:替换|改写|编写|生成|制作|填写|排时|拍摄|绘制|映射)',after))
    if select and current_input_action and kind=='evidence' and not strong:
        # A current adopted creative/input plan needs that input identity;
        # miscellaneous evidence words elsewhere cannot supply it by label.
        return 'REFERENCE_USAGE_UNKNOWN'
    proof = {
        'evidence': r'证据|报告|记录|状态|交付|交接|审计|复查|核验|日志|回执|批次|归档|备份|学习|对照|冻结|检查|回读|已.{0,16}(?:完成|保存|输出)',
        'research_input': r'原文|原始|原件|附件|小说|剧本|素材|输入|角色|资产|参考|目录|来源|片名|改编|索引|原图|资料|方案|衔接|提示词|音频|手册|场景|三视图|母图|身份映射|正文|主稿|创作|剧情|主线|开场|本批用户决定|项目入口|辅助.{0,12}(?:接点|技术|判断)',
        'history': r'历史|旧|追溯|原附件|原始DOCX|封存|安装包|归档|原路径|snapshot|backup',
        'runtime_path': r'路径|位置|目录|配置|运行|临时|缓存|托管|存放|保存|temp|TEMP_ROOT|记忆|不移动|安装|根目录|工作根|Codex核心|部署|下载',
        'path_fact': r'不存在|缺失|缺件|移走|旧路径|已删除|原盘|历史路径|旧迁移.{0,12}(?:路径|前缀)',
    }
    # The whole verified quote can clarify an antecedent; it cannot invent
    # proof from registration labels, IDs, arbitrary neighbouring documents.
    if not re.search(proof[kind], visible_quote, re.I):
        return 'REFERENCE_USAGE_UNKNOWN'
    unavailable_proof = re.search(r'不存在|缺失|缺件|不可达|未恢复|未找回|已删除|移走|旧迁移.{0,12}(?:路径|前缀).{0,40}现在对应',visible_quote)
    if obj['availability'] == 'unavailable' and (kind not in {'history', 'path_fact'} or not unavailable_proof):
        return 'REFERENCE_UNAVAILABLE_USED_AS_CURRENT'
    return None


class RegistryAudit:
    def __init__(self, catalog_data, catalog_path, anchor_validator=None):
        self.enabled = 'reference_registry' in catalog_data
        self.items, self.verified, self.unavailable, self.examples, self.rule_references = [], [], [], [], []
        self.objects, self.bindings, self.valid_objects = {}, {}, {}
        self.source_cache, self.ref_cache, self.target_text = {}, {}, {}
        self.catalog = catalog_data
        self.anchor_validator = anchor_validator
        self.registry_path, self.registry_sha256 = None, None
        self.by_id = {e['id']: e for e in catalog_data.get('entries', [])}
        self.known_paths = {path_key(e['path']): e for e in catalog_data.get('entries', [])}
        if not self.enabled:
            return
        configured = catalog_data.get('reference_registry')
        if not isinstance(configured, str) or not Path(configured).is_absolute():
            self.problem('REFERENCE_REGISTRY_INVALID', str(catalog_path), 'absolute registry path required')
            return
        try:
            self.registry_path = str(Path(configured).resolve())
            self.registry_sha256 = sha(configured)
            registry = json.loads(Path(configured).read_text(encoding='utf-8-sig'))
            if not isinstance(registry, dict) or registry.get('schema_version') != 1 or not isinstance(registry.get('objects'), list) or not isinstance(registry.get('bindings'), list):
                raise ValueError('schema_version=1 / objects[] / bindings[] required')
        except (OSError, ValueError, TypeError) as exc:
            self.problem('REFERENCE_REGISTRY_INVALID', configured, str(exc))
            return
        paths = set()
        for obj in registry['objects']:
            if not isinstance(obj, dict):
                self.problem('REFERENCE_REGISTRY_INVALID', configured, 'object must be a mapping')
                continue
            oid = str(obj.get('id', ''))
            try:
                p = Path(obj['path'])
                valid = bool(oid and p.is_absolute() and obj.get('object_type') in {'file','directory','path_fact'} and obj.get('availability') in {'available','unavailable'} and obj.get('artifact_kind') in ARTIFACTS and obj.get('status') in {'active','history_only'} and str(obj.get('purpose','')).strip())
                if not valid:
                    raise ValueError('invalid object identity/type/purpose/status')
                pk = path_key(p)
                if oid in self.objects or pk in paths:
                    raise ValueError('duplicate object id or exact path')
                self.objects[oid] = obj
                paths.add(pk)
                self._check_object(obj)
            except (KeyError, OSError, TypeError, ValueError) as exc:
                self.problem('REFERENCE_REGISTRY_INVALID', oid or configured, str(exc))
        for index, binding in enumerate(registry['bindings']):
            if not isinstance(binding, dict):
                self.problem('REFERENCE_REGISTRY_INVALID', configured, 'binding must be a mapping')
                continue
            sid, token = binding.get('source_id'), binding.get('token')
            try:
                if sid not in self.by_id or binding.get('object_id') not in self.objects or binding.get('syntax') not in {'markdown','wiki','absolute'} or not isinstance(token,str) or not token or binding.get('usage_kind') not in KINDS or not SHA.fullmatch(str(binding.get('source_sha256',''))) or not isinstance(binding.get('source_quote'),str) or not binding['source_quote']:
                    raise ValueError('invalid binding identity/token/use/source evidence')
                bk = (sid, binding['syntax'], token)
                bucket = self.bindings.setdefault(bk,[])
                if any({k:v for k,v in row.items() if not k.startswith('_')} == binding for row in bucket):
                    raise ValueError('duplicate exact source binding')
                bucket.append(binding)
                self._check_binding(binding)
            except (KeyError, OSError, TypeError, ValueError) as exc:
                self.problem('REFERENCE_REGISTRY_INVALID', str(sid or configured), str(exc))

    def problem(self, code, target, detail='', line=None, severity='blocking'):
        row = {'code':code,'severity':severity,'target':str(target),'detail':detail}
        if line is not None:
            row['line'] = line
        self.items.append(row)

    def _check_object(self, obj):
        oid, p = obj['id'], Path(obj['path'])
        if obj['availability'] == 'unavailable':
            if not str(obj.get('unavailable_reason','')).strip():
                self.problem('REFERENCE_REGISTRY_INVALID', oid, 'unavailable_reason required')
            elif p.exists():
                self.problem('REFERENCE_AVAILABILITY_CHANGED', oid, str(p))
            elif obj['status'] != 'history_only':
                self.problem('REFERENCE_REGISTRY_INVALID', oid, 'unavailable object must be history_only')
            else:
                self.valid_objects[oid] = True
            return
        if not p.exists():
            self.problem('REFERENCE_OBJECT_MISSING', oid, str(p))
            return
        typ = obj['object_type']
        if typ == 'path_fact' or (typ == 'file' and not p.is_file()) or (typ == 'directory' and not p.is_dir()):
            self.problem('REFERENCE_OBJECT_TYPE_CHANGED', oid, str(p))
            return
        if typ == 'file':
            expected = str(obj.get('sha256',''))
            if not SHA.fullmatch(expected):
                self.problem('REFERENCE_REGISTRY_INVALID', oid, 'file sha256 required')
                return
            if sha(p) != expected.lower():
                self.problem('REFERENCE_CONTENT_CHANGED', oid, str(p))
                return
            if p.suffix.lower() in TEXT_SUFFIXES:
                self.target_text[oid] = p.read_text(encoding='utf-8-sig', errors='replace')
        if typ == 'directory' and 'directory_sha256' in obj:
            if not SHA.fullmatch(str(obj['directory_sha256'])) or directory_sha(p) != str(obj['directory_sha256']).lower():
                self.problem('REFERENCE_CONTENT_CHANGED', oid, str(p))
                return
        self.valid_objects[oid] = True

    def _source(self, sid):
        if sid not in self.source_cache:
            p = Path(self.by_id[sid]['path'])
            self.source_cache[sid] = (sha(p), p.read_text(encoding='utf-8-sig', errors='replace'))
            self.ref_cache[sid] = scan_references(self.source_cache[sid][1], p)[0]
            if p.suffix.lower() == '.json':
                scalars = _json_scalar_ranges(self.source_cache[sid][1])
                for ref in self.ref_cache[sid]:
                    ref['_json_path'] = next((keys for lo,hi,keys,_ in scalars if lo <= ref['start'] < hi),[])
        return self.source_cache[sid]

    def _check_binding(self, binding):
        sid, token = binding['source_id'], binding['token']
        try:
            source_sha, text = self._source(sid)
        except OSError as exc:
            self.problem('REFERENCE_SOURCE_UNREACHABLE', sid, str(exc))
            return
        if source_sha != binding['source_sha256'].lower():
            self.problem('REFERENCE_SOURCE_CHANGED', sid, token)
            return
        quote = binding['source_quote']
        usage_quote = binding.get('usage_quote', quote)
        candidates = [r for r in self.ref_cache[sid] if r['syntax'] == binding['syntax'] and token in (r.get('token'), r.get('raw_token'), r.get('destination'))]
        if not candidates or quote not in text or not isinstance(usage_quote,str) or usage_quote not in text or quote not in usage_quote:
            self.problem('REFERENCE_BINDING_CHANGED', sid, token)
            return
        obj = self.objects[binding['object_id']]
        if not self.valid_objects.get(obj['id']):
            return
        successful, pinned = [], False
        quote_ranges = [(m.start(),m.end()) for m in re.finditer(re.escape(quote),text)]
        usage_ranges = [(m.start(),m.end()) for m in re.finditer(re.escape(usage_quote),text)]
        for ref in candidates:
            # Exact destination tokens can be decoded JSON strings while the
            # exact source quote contains their escaped spelling. Both are
            # still pinned to this complete parsed node, never a text prefix.
            pair = next(((qr,ur) for qr in quote_ranges for ur in usage_ranges
                         if ur[0] <= qr[0] <= ref['start'] and
                         ref['end'] <= qr[1] <= ur[1]),None)
            if pair is None:
                continue
            quote_range,usage_range = pair
            pinned = True
            if ref['syntax'] != 'wiki' and (not ref.get('resolved_path') or path_key(ref['resolved_path']) != path_key(obj['path'])):
                self.problem('REFERENCE_DESTINATION_MISMATCH', sid, token, ref['line'])
                continue
            # Wiki source identity is explicit in the complete token.  A
            # historic note must still match the target basename or relative
            # suffix, preventing a same-name object in another tree appearing.
            if ref['syntax'] == 'wiki':
                wiki_name = token[2:-2].split('#',1)[0].split('|',1)[0].replace('\\','/')
                target = str(obj['path']).replace('\\','/')
                if not (target.endswith('/'+wiki_name) or target.endswith('/'+wiki_name+'.md')):
                    self.problem('REFERENCE_DESTINATION_MISMATCH', sid, token, ref['line'])
                    continue
                candidates_by_path = {path_key(other['path']) for other in list(self.objects.values()) + list(self.by_id.values())
                                      if str(other['path']).replace('\\','/').endswith('/'+wiki_name) or str(other['path']).replace('\\','/').endswith('/'+wiki_name+'.md')}
                if len(candidates_by_path) != 1:
                    self.problem('REFERENCE_WIKI_AMBIGUOUS', sid, token, ref['line'])
                    continue
            anchor = ref.get('anchor') if ref['syntax'] != 'wiki' else token[2:-2].partition('#')[2].split('|',1)[0]
            if anchor and obj['availability'] == 'available' and obj['object_type'] == 'file' and self.anchor_validator:
                try:
                    target_text = self.target_text.get(obj['id'])
                    if target_text is None:
                        target_text = Path(obj['path']).read_text(encoding='utf-8-sig')
                    self.anchor_validator(target_text,anchor)
                except (ValueError,UnicodeError) as exc:
                    self.problem('REF_ANCHOR_BROKEN', sid, token+' ('+str(exc)+')',ref['line'])
                    continue
            issue = _usage_problem(binding['usage_kind'], usage_quote, {**ref,'_usage_offset':ref['start']-usage_range[0]}, obj, self.known_paths, self.target_text.get(obj['id'],''),source_status=self.by_id[sid].get('status','active'))
            if issue:
                self.problem(issue, sid, token, ref['line'], 'warning' if issue == 'REFERENCE_USAGE_UNKNOWN' else 'blocking')
                continue
            successful.append(ref)
        if successful:
            binding['_verified_offsets'] = {r['start'] for r in successful}
        elif not pinned:
            self.problem('REFERENCE_BINDING_CHANGED', sid, token)

    def verified_object(self, sid, ref):
        for token in (ref.get('token'), ref.get('raw_token'), ref.get('destination')):
            for binding in self.bindings.get((sid, ref['syntax'], token),[]):
                if ref['start'] in binding.get('_verified_offsets', set()):
                    return self.objects[binding['object_id']]
        return None

    def accept(self, sid, ref):
        """Accept only this exact verified source token; never a whole line."""
        if not self.enabled:
            return False
        found = []
        for token in (ref.get('token'), ref.get('raw_token'), ref.get('destination')):
            for binding in self.bindings.get((sid, ref['syntax'], token),[]):
                if ref['start'] in binding.get('_verified_offsets', set()):
                    found.append(binding)
        if not found:
            return False
        binding = found[0]
        obj = self.objects[binding['object_id']]
        row = {'source_id':sid,'source_sha256':binding['source_sha256'], 'object_id':obj['id'],
               'source_status':self.by_id[sid].get('status','active'),
               'path':obj['path'],'object_type':obj['object_type'],'syntax':ref['syntax'],
               'token':ref.get('token',ref.get('raw_token')),'line':ref['line'],
               'usage_kind':binding['usage_kind'],'sha256':obj.get('sha256'),
               'source_quote':binding['source_quote'],'usage_quote':binding.get('usage_quote',binding['source_quote']),
               'purpose':obj['purpose'],'artifact_kind':obj['artifact_kind'],'status':obj['status'],
               'availability':obj['availability']}
        layer = self.unavailable if obj['availability'] == 'unavailable' else self.verified
        if row not in layer:
            if obj['availability'] == 'unavailable':
                row['availability'] = 'unavailable'
                row['unavailable_reason'] = obj['unavailable_reason']
            layer.append(row)
        return True


def inventory(catalog_path):
    data = json.loads(Path(catalog_path).read_text(encoding='utf-8-sig'))
    out, examples = [], []
    for entry in data['entries']:
        path = Path(entry['path'])
        if not path.is_file():
            continue
        text = path.read_text(encoding='utf-8-sig', errors='replace')
        refs, skipped = scan_references(text, path)
        for row in refs:
            out.append({'source_id':entry['id'],'source_path':str(path),'source_sha256':sha(path),**row})
        for row in skipped:
            examples.append({'source_id':entry['id'],'source_path':str(path),**row})
    return {'schema_version':1,'status':'REFERENCE_INVENTORY','references':out,'literal_examples':examples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['inventory'])
    parser.add_argument('--catalog', type=Path, required=True)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    result = inventory(args.catalog)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.report:
        args.report.write_text(rendered, encoding='utf-8')
    print(rendered)
    return 0


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    raise SystemExit(main())
