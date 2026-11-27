"""Read the adopted segment and locate native audio cues in sentence-onset exports."""
import json
import re
from decimal import Decimal
from html.parser import HTMLParser


CONTRACT = 'sentence-onset/1'
SERIAL = 'sentence-onset/2'
CONTRACTS = (CONTRACT, SERIAL)
SHOT = re.compile(r'^分镜([0-9]+) [^\n]+秒\n(?=衔接：)', re.M)
AUDIO = re.compile(r'(?<![A-Za-z0-9_])Audio\d+(?![A-Za-z0-9_])')
ONSET = re.compile(r'(?:Audio\d+|voice[A-Z]+)（')
CARRY = re.compile(r'延续上一镜(?:旁白|内心独白)[，；。]')
QUOTE = '）：“'
SECOND_ONSET = re.compile(r'”[\s；;，,。]*(?:（[^\n）]*）)?(?:Audio\d+|voice[A-Z]+)（[^\n]*?）：“')


class PromptBlock(HTMLParser):
    """The native exporter stores each copy block as escaped text in one pre."""

    def __init__(self, segment):
        super().__init__(convert_charrefs=True)
        self.id = 'prompt-' + segment
        self.inside = False
        self.found = False
        self.contract = None
        self.lines = None
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if self.inside:
            if tag == 'br':
                self.parts.append('\n')
                return
            raise ValueError('采用 HTML 的分段复制块含未识别标记')
        fields = dict(attrs)
        if tag == 'pre' and fields.get('id') == self.id:
            if self.found or len(attrs) != len(fields):
                raise ValueError('采用 HTML 的分段复制块或属性重复')
            self.inside = self.found = True
            self.contract = fields.get('data-narration-binding')
            if self.contract in CONTRACTS:
                try:
                    self.lines = json.loads(fields['data-narration-lines'])
                except (KeyError, ValueError):
                    raise ValueError('采用 HTML 缺少可核对的逐镜旁白源句') from None
                if self.contract == CONTRACT and (not isinstance(self.lines, list) or not self.lines or not all(
                        row in (['none'], ['continue']) or (isinstance(row, list) and len(row) == 2
                        and row[0] == 'start' and isinstance(row[1], str) and row[1]) for row in self.lines)):
                    raise ValueError('采用 HTML 的逐镜旁白源句格式无效')
            elif 'data-narration-lines' in fields:
                raise ValueError('采用 HTML 遗失了旁白绑定契约')

    def handle_endtag(self, tag):
        if tag == 'pre':
            self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.parts.append(data)

    def extract(self, source):
        self.feed(source)
        self.close()
        if not self.found or self.inside:
            raise ValueError('采用 HTML 没有完整的目标分段复制块：' + self.id)
        if self.contract is not None and self.contract not in CONTRACTS:
            raise ValueError('未识别的旁白绑定契约')
        return ''.join(self.parts), self.contract, self.lines


def cue_positions(source, adopted=None):
    """Return declared narration starts and spoken ranges where codes are literal."""
    # Keep offsets intact while excluding arbitrary source-language lines (even
    # a literal field heading) from the native prompt grammar.
    structure = source
    cursor = 0
    for row in adopted or []:
        if row[0] != 'start':
            continue
        utterance = re.compile(r'^旁白：（[^\n]*?）(?:Audio\d+|voice[A-Z]+)（[^\n]*?' + re.escape(QUOTE)
                               + '(' + re.escape(row[1]) + ')”(?=\n对白：)', re.M)
        found = utterance.search(source, cursor)
        if not found:
            raise ValueError('起声镜的完整原句与采用 HTML 中的逐镜源句不符')
        a, b = found.span(1)
        structure = structure[:a] + ' ' * (b - a) + structure[b:]
        cursor = found.end()
    headers = list(SHOT.finditer(structure))
    if not headers:
        raise ValueError('新版旁白正文缺少分镜及其衔接栏')
    if adopted is not None and len(adopted) != len(headers):
        raise ValueError('采用 HTML 的旁白分镜数与正文不一致')
    cues, literals = [], []
    for i, header in enumerate(headers):
        number = int(header[1])
        if number != i + 1:
            raise ValueError('分镜编号不连续')
        end = headers[i + 1].start() if i + 1 < len(headers) else len(source)
        tail = structure[header.end():end]
        if i + 1 == len(headers):
            tail = tail.partition('\n\n生成约束：')[0]
        lanes = re.search(r'\n旁白：(.*?)\n对白：(.*)', tail, re.S)
        if not lanes:
            raise ValueError(f'分镜{number:02d}缺少旁白或对白栏')
        offset = header.end() + lanes.start(1)
        narration = lanes[1]
        code_pos = None
        kind = None
        if narration == '无':
            role = 'none'
        else:
            prefix = re.match(r'（[^\n]*?）', narration)
            if not prefix:
                raise ValueError(f'分镜{number:02d}缺少旁白声型/口型指令')
            if prefix.group().startswith('（VO '):
                kind = 'VO'
            elif prefix.group() == '（画内人物与动物不说台词、不按本镜旁白或内心声对口型）':
                kind = 'OS'
            else:
                raise ValueError(f'分镜{number:02d}旁白声型须明确为 VO 或 OS')
            command = narration[prefix.end():]
            if CARRY.match(command):
                if (not cues or cues[-1]['role'] == 'none' or cues[-1]['kind'] != kind
                        or (kind == 'VO') != command.startswith('延续上一镜旁白')):
                    raise ValueError(f'分镜{number:02d}续句缺少相邻的同类起声或续声镜')
                if '\n' in command or AUDIO.search(command) or re.search(r'voice[A-Z]+（', command) or QUOTE in command:
                    raise ValueError(f'分镜{number:02d}续句中出现音色标签或新句起声')
                role = 'continue'
            else:
                directive, sep, spoken = command.partition(QUOTE)
                if (not sep or not spoken.endswith('”') or '\n' in directive
                        or not ONSET.match(directive)
                        or SECOND_ONSET.search(spoken)):
                    raise ValueError(f'分镜{number:02d}旁白须只起一句，续上一句与另起一句应排在不同镜')
                codes = list(AUDIO.finditer(directive))
                if (len(codes) > 1 or (codes and codes[0].start() != 0)
                        or CARRY.search(directive)):
                    raise ValueError(f'分镜{number:02d}旁白说法中重复起声或挂音色')
                if codes:
                    code_pos = offset + prefix.end()
                start = offset + prefix.end() + len(directive) + len(QUOTE)
                literals.append((start, offset + len(narration) - 1))
                role = 'start'
        actual = [role, source[start:offset + len(narration) - 1]] if role == 'start' else [role]
        if adopted is not None and actual != adopted[i]:
            raise ValueError(f'分镜{number:02d}旁白起声、接续或原句与采用来源不一致')
        cues.append({'shot': number, 'role': role, 'kind': kind, 'audio_offset': code_pos,
                     'lane_start': offset, 'lane_end': offset + len(narration)})
        # New-contract dialogue retains the inherited rendering, including
        # multiple dialogue rows. Only the quoted source text stays literal.
        literals.extend(dialogue_literals(lanes[2], header.end() + lanes.start(2)))
    return cues, literals


def dialogue_literals(dialogue, offset):
    dialogue = dialogue.rstrip()
    start = 0
    for bound in list(re.finditer(r'\n    (?=[^\n]*?（)', dialogue)) + [None]:
        stop = bound.start() if bound else len(dialogue)
        row = dialogue[start:stop]
        pos = row.find(QUOTE)
        if pos >= 0 and row.endswith('”'):
            yield offset + start + pos + len(QUOTE), offset + stop - 1
        if bound:
            start = bound.end()


VOICE_TAG = re.compile(r'Audio[0-9]+|voice[A-Z]+')
DIRECTION_TAG = re.compile(r'(?i:audio)[0-9]+|voice[A-Z]+')
MOUTH = '画内人物与动物不说台词、不按本镜旁白或内心声对口型）'
SECONDS = r'([0-9]+(?:\.[0-9]{1,2})?)'
SERIAL_SHOT = re.compile(r'^分镜([0-9]+) ' + SECONDS + '—' + SECONDS + r'秒\n(?=衔接：)', re.M)
WINDOW = re.compile('本镜' + SECONDS + '—' + SECONDS + '秒，')
SEGMENT_WINDOW = re.compile('本段' + SECONDS + '—' + SECONDS + '秒，')


def serial_positions(source, adopted):
    """Consume each adopted utterance by length before looking for any later markup."""
    if not isinstance(adopted, list) or not adopted:
        raise ValueError('连续旁白须有采用的逐镜原句、声型和音色记录')
    pos = 0
    cues, literals = [], []
    previous = None
    segment_clock = None
    sentence_end = Decimal(0)
    shot_end = Decimal(0)
    for number, entries in enumerate(adopted, 1):
        if not isinstance(entries, list):
            raise ValueError('连续旁白的每镜记录须为有序数组')
        for entry in entries:
            if (not isinstance(entry, list) or not entry or
                    not ((entry[0] == 'start' and len(entry) == 4 and isinstance(entry[1], str) and entry[1])
                         or (entry[0] == 'continue' and len(entry) == 3)) or
                    entry[-2] not in ('vo', 'os') or not isinstance(entry[-1], str)
                    or not VOICE_TAG.fullmatch(entry[-1])):
                raise ValueError('连续旁白的起声或续声记录格式无效')
        header = SHOT.search(source, pos)
        timing = SERIAL_SHOT.match(source, header.start()) if header else None
        if not timing or int(timing[1]) != number:
            raise ValueError(f'分镜{number:02d}的编号或时间与采用记录不符')
        shot_start = Decimal(timing[2])
        if shot_start != shot_end:
            raise ValueError(f'分镜{number:02d}起点须等于前镜终点，首镜须从0秒开始')
        shot_end = Decimal(timing[3])
        duration = shot_end - shot_start
        # Absolute cut times and local windows are rounded separately to 0.01 s.
        shown_limit = duration + (Decimal('0.01') if shot_start else 0)
        if segment_clock:
            carries = bool(entries and entries[0][0] == 'continue')
            if carries != (sentence_end > shot_start):
                raise ValueError(f'分镜{number:02d}的续声与前句段内声窗不符')
        intro = re.match(r'(?:(?!^分镜[0-9]+ |^对白：).)*?^旁白：', source[header.end():], re.S | re.M)
        if not intro or duration <= 0:
            raise ValueError(f'分镜{number:02d}缺少旁白栏或有效时间')
        pos = header.end() + intro.end()
        kinds = {entry[-2] for entry in entries}
        mouth_label = ('VO 画外旁白；' if kinds == {'vo'} else
                       'VO 画外旁白／内心OS；' if len(kinds) == 2 else '')
        prefix = '（' + mouth_label + MOUTH if entries else '无'
        if not source.startswith(prefix, pos):
            raise ValueError(f'分镜{number:02d}的旁白声型或口型指令与采用记录不符')
        if not entries:
            cues.append(dict(shot=number, role='none', kind=None, audio_offset=None,
                             lane_start=pos, lane_end=pos + len(prefix)))
            previous = None
        pos += len(prefix)
        window_end = Decimal(0)
        for index, entry in enumerate(entries):
            role, kind, voice = entry[0], entry[-2], entry[-1]
            if index:
                if not source.startswith('\n    ', pos):
                    raise ValueError(f'分镜{number:02d}的逐句分隔或起声数不符')
                pos += 5
            lane_start = pos
            if role == 'start':
                absolute = SEGMENT_WINDOW.match(source, pos)
                if segment_clock is None:
                    segment_clock = absolute is not None
                if segment_clock:
                    if not absolute:
                        raise ValueError(f'分镜{number:02d}起声须沿统一的本段时钟')
                    start, end = Decimal(absolute[1]), Decimal(absolute[2])
                    if not max(shot_start, sentence_end) <= start < min(shot_end, end):
                        raise ValueError(f'分镜{number:02d}的段内声窗乱序、重叠或在错误镜头起声')
                    sentence_end, pos = end, absolute.end()
            if not segment_clock and len(entries) > 1:
                window = WINDOW.match(source, pos)
                if not window or not window_end <= Decimal(window[1]) < Decimal(window[2]) <= shown_limit:
                    raise ValueError(f'分镜{number:02d}缺少有序、不重叠且在本镜内的声窗')
                window_end = Decimal(window[2])
                pos = window.end()
            audio_offset = None
            if role == 'start':
                line_end = source.find('\n', pos)
                quote = source.find(QUOTE, pos, line_end if line_end >= 0 else len(source))
                if quote < 0 or not source.startswith(voice + '（', pos):
                    raise ValueError(f'分镜{number:02d}旁白起声音色与采用记录不符')
                direction = source[pos + len(voice) + 1:quote]
                acting = direction if voice.startswith('Audio') else direction.partition('）（')[2]
                if (not direction or DIRECTION_TAG.search(direction) or CARRY.search(direction)
                        or (len(kinds) == 2 and not acting.startswith('VO；' if kind == 'vo' else '内心OS；'))):
                    raise ValueError(f'分镜{number:02d}的旁白说法含重复标签或声型不符')
                audio_offset = pos if voice.startswith('Audio') else None
                start = quote + len(QUOTE)
                end = start + len(entry[1])
                if not source.startswith(entry[1] + '”', start):
                    raise ValueError(f'分镜{number:02d}起声原句与采用记录不符')
                literals.append((start, end))
                pos = end + 1
            else:
                end = source.find('\n', pos)
                carry = source[pos:end] if end >= 0 else ''
                prefix = '延续上一镜' + ('旁白' if kind == 'vo' else '内心独白') + '，'
                if (index or previous != (kind, voice) or not carry.startswith(prefix)
                        or '保持同一声线和气息，不重新起句' not in carry
                        or DIRECTION_TAG.search(carry) or QUOTE in carry):
                    raise ValueError(f'分镜{number:02d}只能接续上一镜末句的声音')
                pos = end
            cues.append(dict(shot=number, ordinal=index + 1, role=role, kind=kind.upper(),
                             audio_offset=audio_offset, lane_start=lane_start, lane_end=pos))
            previous = kind, voice
        if not source.startswith('\n对白：', pos):
            raise ValueError(f'分镜{number:02d}旁白有漏句、多句或多余指令')
        pos += len('\n对白：')
        following = SHOT.search(source, pos)
        end = following.start() if following else len(source)
        dialogue = source[pos:end].partition('\n\n生成约束：')[0]
        if entries and dialogue.strip() != '无':
            raise ValueError(f'分镜{number:02d}旁白与对白同时出现')
        literals.extend(dialogue_literals(dialogue, pos))
        pos = end
    if pos != len(source):
        raise ValueError('旁白记录与正文分镜数不一致')
    if segment_clock and sentence_end > shot_end:
        raise ValueError('末句段内声窗超过本段')
    return cues, literals
