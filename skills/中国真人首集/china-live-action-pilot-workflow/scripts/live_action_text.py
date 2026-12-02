"""真人十栏与独白声窗。所有时长的比较使用十进制原值。"""

from hashlib import sha256
from pathlib import Path
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import re
from unicodedata import category


FOOTER = "对白只以演员同期声音和口型呈现，不把台词画成文字。禁止生成或烧录字幕、对白文字、自动字幕、双语翻译、字幕条、标题、解说浮字或水印。"
SOURCE_TEXT_TAIL = "生成约束：不生成背景音乐；所需鼓点与节拍按逐镜音效栏执行，不压过台词与关键音效；不额外生成字幕、介绍卡或其它非剧情文字；仅保留采用剧本明确要求展示且本镜按原文指定的片名、屏幕、信件或标牌文字，不自行添加或改写；保留有依据的自然物理声与环境声，以及逐镜明确选用的短设计强调音。"
HEAD = "本段必要约束 出场角色 群像参考 场景 道具 音频 全局场景 延续画面 声音".split()
COLS = "衔接 转场 镜头 运镜 场景与站位 画面 人声与动物声 音效 独白 对白".split()
SPEECH_RATE = Decimal("5.5")
SEGMENT_MAX_SECONDS = Decimal("30")
SHOT_REVIEW_SECONDS = Decimal("2")
MAX_CONTIGUOUS_WORDLESS_SECONDS = Decimal("2")
PURE_REACTION_MAX_SECONDS = Decimal("0.8")
PURE_REACTION = re.compile(r"^(?:【|\[)?纯反应(?:镜头|镜)?(?:】|\]|[:：\s，,]|$)")
CONTINUOUS_CAMERA = re.compile(r"连续摄影|同一(?:镜头|镜内)|一镜到底|不切镜|未切镜|不停机|长镜头延续")
CUT_CAMERA = re.compile(r"硬切|切到|切至|直接切换|跳切|换机位|(?:并非|不是|并不|不是用|不采用)(?:一镜到底|连续摄影|同一镜头|不切镜)")
NUMBER = r"\d+(?:\.\d+)?"
SPAN = rf"({NUMBER})\s*秒?\s*[-—–~～至]\s*({NUMBER})\s*秒"
SEG = re.compile(rf"第\s*0*1\s*集\s*[｜|·]?\s*([^\s｜|]+?)段\s*[｜|·]?\s*(?:计划)?\s*({NUMBER})\s*秒")
SHOT = re.compile(rf"分镜\s*(\d+)\s*[｜|（(]?\s*{SPAN}\s*[）)]?")
HEADER_FIELD = re.compile(r"^(" + "|".join(HEAD) + r")\s*[:：](.*)$")
COLUMN_FIELD = re.compile(r"^(" + "|".join(COLS) + r")\s*[:：](.*)$")
BOUND_VOICE = re.compile(r"Audio[0-9]+")
VOICE_ALIAS = re.compile(r"voice[A-Za-z0-9_-]+\s*[（(](.+)[）)]", re.I)
QUOTE = re.compile(r"[“「『\"](.+?)[”」』\"]")
VOICE_CLOCK = re.compile(rf"^(?:(?:本镜|本段|段内)\s*)?(?:{SPAN}|{NUMBER}\s*秒)(?:起|开始)?\s*[，,｜|：:]?\s*")
DIALOGUE_WINDOW = re.compile(rf"^(本镜|本段|段内)?\s*(?:{SPAN}|({NUMBER})\s*秒\s*(?:起|开始))")
NEXT_VOICE = re.compile(r"(?<=[。；;”」』\"])\s*(?=(?:本镜|本段|段内)\s*\d|[（(](?:画外)?现场对白[）)])")
CONTINUES = re.compile(r"(?:延续|接上|接完|接续)(?:上一镜|前镜|上镜|前一镜|上句|前句|上一句|同一|上段|上一段)")
QUOTED_CONTINUATION = re.compile(r"(?:延续|接上|接完|接续)(?:上一镜|前镜|上镜|前一镜|上段|上一段)[^。；：:，,]{0,14}(?:原句|对白|独白|台词|同一句)")


TRANSLATE_LINE = re.compile(
    r"^(?:请|须|先)?(?:临场|临时|现场)?(?:先)?"
    r"(?:(?:将|把)(?:本句|这句|这句话|原句|本段对白|这段对白|对白|台词))?"
    r"(?:翻译|改译|译|翻)(?:为|成)"
)
DIALOGUE_AS_VOICE_SAMPLE = re.compile(
    r"^(?:请|须)?(?:直接)?(?:将|把|使用|用|拿)(?:这段|这条|本段)?"
    r"(?:(?:已录|已审|正式)*对白轨|剧情混音|混音对白轨|整段原声|旧成片原声|成片系统播报)"
    r"(?:直接|拿来)?(?:当作?|用作|作为?|充当)(?:角色|纯)?音色(?:参考|样音)?"
)


def need(ok, message):
    if not ok:
        raise ValueError(message)


def decimal(value, name):
    try:
        number = Decimal(str(value))
    except (ValueError, TypeError, InvalidOperation):
        raise ValueError(name + "必须为可核的秒数。") from None
    need(number.is_finite() and number >= 0, name + "必须为有限非负秒数。")
    return number


def segment_duration_error(name, duration):
    return f"第1集 {name}段 {duration} 秒，超过单个生成段的 {SEGMENT_MAX_SECONDS} 秒上限。请按真实声画接点重新分配。"


def check_segment_duration(name, value):
    duration = decimal(value, "本段时长")
    need(duration <= SEGMENT_MAX_SECONDS, segment_duration_error(name, duration))
    return duration


def hold_cue(camera, visible):
    """Read an explicit end beat from the shot, preserving the author's exact picture text."""
    if "留镜至" not in camera:
        return ""
    cue = re.search(r'(?:^|[，,。；;：:\s])留镜至\s*(?:“([^“”\n]+)”|"([^"\n]+)"|「([^「」\n]+)」)', camera)
    need(camera.count("留镜至") == 1 and cue, "镜头栏须只写一次留镜至“本镜画面实引”。")
    quote = next(part for part in cue.groups() if part is not None)
    words = "".join(c for c in quote if c.isalpha())
    need(len(words) >= 2 and quote == quote.strip() and
         words not in {"无", "待定", "动作", "反应", "表情", "变化", "结束", "动作完成", "表演结束", "情绪到位"}
         and quote in visible, "留镜至须逐字引用本镜画面里具体可见的动作或变化。")
    return quote


def continuous_camera(transition, join, method=None):
    if CUT_CAMERA.search(transition + "\n" + join):
        return False
    for text in (transition, join) if method is None else (method,):
        if CONTINUOUS_CAMERA.search(text) and any(ch.isalnum() for ch in CONTINUOUS_CAMERA.sub("", text)):
            return True
    return False


def check_camera_timing(records, *, open_end=False, open_start=False, signed_review=False):
    """A number or a card boundary only ends a take if the next shot cuts."""
    runs = []
    for record in records:
        for shot in record["shots"]:
            visual = shot["visual"]
            if not runs or not continuous_camera(visual["转场"], visual["衔接"]):
                runs.append([])
            runs[-1].append((record["segment"], shot))
    for index, run in enumerate(runs):
        if open_end and index == len(runs) - 1:
            continue
        name, last = run[-1]
        seconds = sum(Decimal(shot["duration_text"]) for _, shot in run)
        pure = all(PURE_REACTION.match(shot["visual"]["镜头"]) for _, shot in run)
        if open_start and index == 0:
            first = run[0][1]["visual"]
            if continuous_camera(first["转场"], first["衔接"]):
                pure = False  # The predecessor decides whether the whole take is pure reaction.
        limit = PURE_REACTION_MAX_SECONDS if pure else SHOT_REVIEW_SECONDS
        if seconds <= limit or last.get("hold_cue"):
            continue
        # Only the project's signed photo rows can establish that a whole run is
        # protected source footage/graphics. Its original individual limits still apply.
        if signed_review and len(run) > 1 and all(
                shot.get("hold_cue") or Decimal(shot["duration_text"]) <= (
                    PURE_REACTION_MAX_SECONDS if PURE_REACTION.match(shot["visual"]["镜头"]) else SHOT_REVIEW_SECONDS)
                for _, shot in run):
            continue
        location = f"{name}段分镜{last['number']:02} "
        if len(run) > 1:
            raise ValueError(f"{location}同一连续摄影合计{seconds:g}秒，超过{limit}秒。请在末镜引用可见落点。")
        if pure:
            raise ValueError(f"{location}纯反应镜默认至多{limit}秒。需留镜时引用本镜具体可见的反应变化。")
        raise ValueError(f"{location}为{seconds:g}秒，超过{limit}秒。需留镜时在镜头栏引用本镜画面中的落点。")


def fields(lines, pattern, order, label):
    rows = {}
    current = None
    for raw in lines:
        match = pattern.fullmatch(raw.strip())
        if match:
            current = match[1]
            need(current not in rows, label + "重复：" + current)
            rows[current] = match[2].strip()
        else:
            need(current is not None, label + "含额外正文：" + raw)
            if order == COLS:
                need(raw != raw.lstrip(), label + "只接十个栏目；补充同栏内容请缩进。")
                need(not re.match(r"^[\w]+[:：]", raw.strip()), label + "含十栏以外的栏目。")
            rows[current] += "\n" + raw.strip()
    need(list(rows) == order and all(v.strip() for v in rows.values()), label + "缺栏、栏为空或次序错误。")
    return rows


def voice_table(value, legacy):
    if value.strip() == "无" or (legacy and value.strip() == "无。"):
        return {}
    voices = {}
    for row in value.strip().splitlines():
        separator = r"[=＝:：｜|]" if legacy else "｜"
        match = re.fullmatch(r"([^=＝:：｜|]+?)\s*" + separator + r"\s*(.+)", row.strip())
        need(match, "段首音频逐行写角色名与固定文字音色或 Audio 代号，无发声写无。")
        role = match[1].strip()
        desc = match[2].strip()
        alias = VOICE_ALIAS.fullmatch(desc)
        if alias and legacy:
            desc = alias[1].strip()
        if legacy:
            desc = re.sub(r"^(?:固定音色|音色描述|音色)\s*[:：]\s*", "", desc)
        need(not alias or legacy, "新稿直接写固定音色原文，旧占位码只可在旧稿只读检查中使用。")
        need(role and role not in voices and desc and desc not in ("无", "待定", "同上", "沿用上段", "同前")
             and (BOUND_VOICE.fullmatch(desc) or not re.fullmatch(r"(?:voice|audio)[\w-]*", desc, re.I))
             and not re.search(r"https?://|\.(?:wav|mp3|m4a)(?:\s|$)", desc, re.I),
             "音色须按真实角色写固定文字描述或采用的 Audio 代号：" + row)
        voices[role] = desc
    return voices


def narration(text):
    # Ignore actual lines of dialogue, and explicit directions suppressing narration.
    prose = QUOTE.sub("", text)
    prose = re.sub(r"(?:零|无|禁止|不(?:加|用|含|设|配|要|生成|使用|出现)?)\s*(?:叙述性?|解说)?旁白", "", prose)
    return re.search(r"旁白|讲述者\s*[:：]|解说(?:员|声|词)\s*[:：]", prose)


def speaker_for(text, voices):
    pre = QUOTE.split(text, maxsplit=1)[0]
    # Match the owner near the head of the speech attribution, outside delivery notes.
    pre = VOICE_CLOCK.sub("", pre)
    pre = re.sub(r"^(?:[（(][^）)]*[）)]\s*)+", "", pre)
    pre = re.sub(r"^(?:(?:内心OS|内心独白|现场对白|画外现场对白|画外对白|内心声)[，,：:\s]*)+", "", pre, flags=re.I)
    names = [n for n in voices if pre.startswith(n) and
             (len(n) == len(pre) or re.match(r"[\s（(：:，,｜|·的]", pre[len(n)]))]
    if not names:
        names = [n for n in voices if pre.startswith(n) and
                 (pre[len(n):].startswith(("音色", "独白")) or CONTINUES.match(pre[len(n):]))]
    need(len(names) == 1, "声栏须点名段首已定义音色的真实角色：" + text)
    role = names[0]
    explicit = re.search(r"(?:固定音色|音色描述|音色)\s*[:：]\s*([^）)｜|；;]+)", pre)
    if explicit:
        need(explicit[1].strip() == voices[role], role + "镜内音色描述与段首不一致，语气另写。")
    legacy = re.search(r"\bvoice[\w-]+\s*[（(]([^）)]+)[）)]", pre, re.I)
    if legacy:
        base = voices[role]
        stated = legacy[1].strip()
        need(stated == base or stated.startswith((base + "，", base + ",")), role + "镜内音色与段首不符。")
    elif not explicit:
        for note in re.findall(r"[（(]([^）)]+)[）)]", pre):
            if re.search(r"音色|音区|音质|男声|女声|童声|声线|咬字", note) and not note.startswith(("语气", "情绪", "演法")):
                need(note == voices[role], role + "的固定音色要与段首逐字相同，本句语气另写。")
    return role


def check_spoken_directions(labels, location):
    # Only inspect explicit directions outside the quoted adopted line.
    for label in labels:
        cue = re.sub(r"^(?:演法|语气|情绪)\s*[:：]\s*", "", label)
        for clause in re.split(r"[，,。；;]", cue):
            clause = clause.strip()
            need(not TRANSLATE_LINE.match(clause),
                 location + "演法要求临场翻译台词。按已审语言逐字说原句。")
            need(not DIALOGUE_AS_VOICE_SAMPLE.match(clause),
                 location + "演法把对白轨或剧情原声当作音色参考。请按交接记录核素材用途。")


def speech_events(value):
    for line in value.strip().splitlines():
        # Protect time instructions spoken as dialogue from becoming a second onset.
        mask = QUOTE.sub(lambda m: " " * (len(m[0]) - 1) + m[0][-1], line)
        starts = [0, *(m.start() for m in NEXT_VOICE.finditer(mask)), len(line)]
        for start, end in zip(starts, starts[1:]):
            yield line[start:end].strip()


def speech_window(value, start):
    match = DIALOGUE_WINDOW.match(value)
    if not match:
        return None, None
    clock, first, last, onset = match.groups()
    origin = Decimal(0) if clock in ("本段", "段内") else start
    begin = origin + decimal(first or onset, "对白起点")
    finish = origin + decimal(last, "对白终点") if last is not None else None
    return begin, finish


def check_dialogue_window(value, start, end, location, *, begins_here, prior_end, lane="对白"):
    begin, finish = speech_window(value, start)
    need(begin is not None, location + lane + "须写本镜或本段的实际起声/续声时码。")
    need(not begins_here or begin >= start, location + lane + "起声早于本镜，原句应放在起声的镜头。")
    if lane == "独白":
        need(finish is not None or (not begins_here and prior_end is not None),
             location + "随片独白须写明确的起止声窗。")
    if not begins_here and prior_end is not None:
        need(max(start, begin) < prior_end, location + "前一处" + lane + "已结束，不能再标同一句跨镜延续。")
        need(finish is None or finish <= prior_end, location + "续声超出已标明的原句终点。")
        if finish is None:
            finish = prior_end
    need(max(start, begin) < (min(end, finish) if finish is not None else end),
         location + lane + "声窗在本镜内没有正时长。请调整切点，保留真实台词或原声续句。")
    return prior_end if not begins_here and prior_end is not None else finish


def silence_scope(receipt, project_id=None):
    if receipt is None:
        return {}
    need(isinstance(receipt, dict) and receipt.get("schema") == "china-pilot/necessary-silence/1"
         and isinstance(receipt.get("project_id"), str) and receipt["project_id"].strip()
         and (project_id is None or receipt["project_id"] == project_id), "默戏须有本项目的采用记录。")
    source = receipt.get("authorization")
    need(isinstance(source, dict)
         and all(isinstance(source.get(k), str) and source[k].strip() for k in ("path", "sha256", "quote")),
         "默戏须回指含明确许可原句的采用文件。")
    path = Path(source["path"])
    need(path.is_absolute() and path.is_file(), "默戏许可文件不可读。")
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == source["sha256"]
         and source["quote"] in raw.decode("utf-8-sig"), "默戏许可原句或文件已变化。")
    rows = receipt.get("segments")
    need(isinstance(rows, dict) and rows, "默戏须登记实际段、镜号及画面用途。")
    return rows


def silence_shots(name, text, scope):
    if name not in scope:
        return {}
    entry = scope[name]
    need(isinstance(entry, dict) and entry.get("sha256") == sha256(text.encode("utf8")).hexdigest(),
         name + "段默戏依据与当前复制块不符。")
    rows = entry.get("shots")
    need(isinstance(rows, list) and rows, name + "段默戏缺镜号。")
    result = {}
    for row in rows:
        need(isinstance(row, dict) and type(row.get("shot")) is int and row["shot"] > 0
             and row["shot"] not in result and all(isinstance(row.get(k), str) and row[k].strip()
                for k in ("trigger", "picture", "result")),
             name + "段默戏须给不重复的正整数镜号、触发、画面实引和结果。")
        result[row["shot"]] = row
    return result


def analyze_segment(text, *, legacy_voices=False, shot_dialogue=False, shot_timing=False, historical_timing=False,
                    silence=None, batch_timing=False):
    lines = [line for line in text.splitlines() if line.strip()]
    need(not any(re.match(r"^ {0,3}(?:`{3,}|~{3,})", line) for line in lines), "单段正文不能夹带代码围栏。")
    need(lines[-2:] == [SOURCE_TEXT_TAIL, FOOTER] and text.count(SOURCE_TEXT_TAIL) == text.count(FOOTER) == 1,
         "每段末尾依次独占两行：生成约束原文、真人防字幕原文，各一次。")
    seg = SEG.fullmatch(lines[0].strip())
    need(seg, "段首须有第1集、段号和本段总秒数。")
    name, duration = seg[1], check_segment_duration(seg[1], seg[2])
    positions = [i for i, line in enumerate(lines[:-2]) if SHOT.fullmatch(line.strip())]
    need(positions and positions[0] > 2, "缺分镜号/时码或独立段首。")
    header = lines[1:positions[0]]
    first = next((i for i, line in enumerate(header) if HEADER_FIELD.fullmatch(line.strip())), None)
    need(first is not None and first > 0, "段首缺统一开场或拍摄字段。")
    info = fields(header[first:], HEADER_FIELD, HEAD, "段首")
    voices = voice_table(info["音频"], legacy_voices)
    approved_silence = silence_shots(name, text, silence or {}) if shot_dialogue else {}
    speaking = set()
    need(not narration("\n".join(header)), "真人原片不能另加面向观众的叙述旁白。")
    cues, shots, dialogue, last_voice = [], [], [], {}
    speech_windows = []
    audible_windows = []
    review_risks = []
    previous = Decimal(0)
    speech_ends = {}
    incoming_dialogue = None
    for ordinal, (index, stop) in enumerate(zip(positions, positions[1:] + [len(lines) - 2]), 1):
        shot = SHOT.fullmatch(lines[index].strip())
        start, end = decimal(shot[2], "镜头开始"), decimal(shot[3], "镜头结束")
        need(int(shot[1]) == ordinal and start == previous and start < end,
             f"{name}段分镜{ordinal:02}须连续编号，段内从0秒首尾相接。")
        previous = end
        values = fields(lines[index + 1:stop], COLUMN_FIELD, COLS, f"分镜{ordinal:02}")
        need(not any(narration(v) for v in values.values()), "逐镜十栏中发现叙述旁白。")
        location = f"{name}段分镜{ordinal:02} "
        held_until = ""
        if shot_dialogue or (shot_timing and not historical_timing):
            held_until = hold_cue(values["镜头"], values["画面"])
        if shot_timing and historical_timing:
            length = end - start
            need(length <= SHOT_REVIEW_SECONDS,
                 f"{location}为{length:g}秒，超过{SHOT_REVIEW_SECONDS}秒。需留镜时在镜头栏引用本镜画面中的落点。")
        has_words = False
        spoken_durations = []
        continuing_after = False
        for lane in ("独白", "对白"):
            for text_line in speech_events(values[lane]):
                if text_line.rstrip("。") == "无":
                    continue
                role = speaker_for(text_line, voices)
                speaking.add(role)
                directions = QUOTE.sub("", text_line)
                if lane == "独白":
                    need("后配" not in directions, "后配心声须在块外列声主、原句、落点，复制块内独白写无。")
                    need(not re.search(r"(?:现场|门外|电话|画外)对白|有声自言自语", directions),
                         "可被现场听到的原话应写对白。")
                else:
                    need(not re.search(r"内心(?:OS|独白|声)|角色心声|旁人听不到", directions, re.I),
                         "未说出口的角色心声应写独白。")
                quoted = QUOTE.findall(text_line)
                if shot_dialogue:
                    need(all(any(char.isalnum() for char in line) for line in quoted),
                         location + lane + "原句须有可发声的词。")
                if quoted:
                    begin, finish = speech_window(text_line, start)
                    speech_windows.append((ordinal, lane, role, "".join(quoted), begin, finish))
                continuation = CONTINUES.search(QUOTE.split(text_line, maxsplit=1)[0])
                if not quoted:
                    need(continuation or "延续" in text_line, "起声处须注明真实声主及完整引号原句。")
                    prior_segment = ordinal == 1 and lane == "对白" and re.search(r"上(?:一)?段|前段", text_line)
                    need(prior_segment or last_voice.get(lane) in ((role, ordinal - 1), (role, ordinal)),
                         "跨镜声音须承接相邻镜已起声的同一角色。")
                    if prior_segment and shot_dialogue:
                        begin, finish = speech_window(text_line, start)
                        need(incoming_dialogue is None and lane not in last_voice and begin == 0,
                             location + "跨段续声须从段首接上原句。")
                        incoming_dialogue = (role, finish)
                    if lane == "独白":
                        need(cues and cues[-1]["speaker"] == role, "心声延续镜缺已开始的角色原句。")
                        cues[-1]["until"] = str(end)
                else:
                    need(not QUOTED_CONTINUATION.search(QUOTE.split(text_line, maxsplit=1)[0]),
                         "延续上一镜时只标承接，原句只在起声处写一次。")
                if quoted and lane == "独白":
                    window = re.search(r"(本段|段内|本镜)?\s*" + SPAN, QUOTE.split(text_line, maxsplit=1)[0])
                    for original in quoted:
                        cue = {"speaker": role, "line": original, "from": str(start), "until": str(end)}
                        if window:
                            origin = start if window[1] == "本镜" else Decimal(0)
                            cue["window"] = [str(origin + decimal(v, "独白声窗")) for v in (window[2], window[3])]
                        cues.append(cue)
                labels = re.findall(r"[（(]([^）)]+)[）)]", QUOTE.split(text_line, maxsplit=1)[0])
                if shot_dialogue:
                    directions_only = re.findall(r"[（(]([^）)]+)[）)]", directions)
                    check_spoken_directions(directions_only, location + lane + " ")
                if lane == "独白" and shot_dialogue:
                    need(not any(re.match(r"(?:拟声|气声)(?:[，,：:]|$)", label) for label in labels),
                         location + "拟声和气声不充角色独白。")
                    speech_ends[lane] = check_dialogue_window(
                        text_line, start, end, location, begins_here=bool(quoted),
                        prior_end=speech_ends.get(lane), lane=lane)
                    has_words = True
                if lane == "对白":
                    if shot_dialogue:
                        need(not any(re.match(r"(?:随片|后配)?(?:内心|心声|独白)|(?:后配|拟声|气声)(?:[，,：:]|$)", label)
                                     for label in labels),
                             location + "对白只记角色实际说出口的话，心声、后配和拟声不充逐镜对白。")
                        speech_ends[lane] = check_dialogue_window(
                            text_line, start, end, location, begins_here=bool(quoted),
                            prior_end=speech_ends.get(lane))
                        has_words = True
                    dialogue.extend({"speaker": role, "line": line, "shot": ordinal} for line in quoted)
                if shot_dialogue:
                    local_start, local_end = speech_window(text_line, start)
                    sentence_end = speech_ends.get(lane)
                    if not quoted and sentence_end is not None and sentence_end > end:
                        continuing_after = True
                    boundaries = [t for t in (local_end, sentence_end) if t is not None]
                    covered_start = max(start, local_start)
                    covered_end = min(end, *boundaries) if boundaries else None
                    spoken_durations.append(covered_end - covered_start if covered_end is not None else None)
                    if covered_end is not None and covered_start < covered_end:
                        audible_windows.append((covered_start, covered_end))
                last_voice[lane] = (role, ordinal)
        if shot_dialogue:
            quiet = approved_silence.pop(ordinal, None)
            if quiet is None:
                need(has_words, location + "缺可听见的角色对白或随片独白，须接原声或提供本镜已采用的必要默戏证明。")
            else:
                need(not has_words and not any(t > start for t in speech_ends.values() if t is not None),
                     location + "实际仍有原声，不应登记无词默戏。")
                need(quiet["picture"] in values["画面"], location + "默戏引用在本镜画面中找不到。")
                review_risks.append({"id": f"默戏-{ordinal:02}", "shot": ordinal, "detail":
                    f"已提交必要默戏依据。触发 {quiet['trigger']}，画面「{quiet['picture']}」，结果 {quiet['result']}。核首次观看能否读懂。"})
            if continuing_after and "纯反应" in values["镜头"] and "听完整句" in values["镜头"]:
                review_risks.append({"id": f"反应-{ordinal:02}", "shot": ordinal,
                                     "detail": "镜头写听完整句，本镜承接的原声仍在后镜继续，核实际触发词。"})
            if (spoken_durations and all(t is not None for t in spoken_durations)
                    and sum(spoken_durations) * SPEECH_RATE < 1):
                review_risks.append({"id": f"短声窗-{ordinal:02}", "shot": ordinal,
                                     "detail": f"本镜可核的台词/心声交集共 {sum(spoken_durations):g} 秒，"
                                               "核这段原声和实际切到的画面。"})
            if values["衔接"].startswith("承接前镜仍在发生的声音或动作"):
                review_risks.append({"id": f"衔接-{ordinal:02}", "shot": ordinal,
                                     "detail": "衔接为通用句，从实际前镜末态核本镜第一拍。"})
        shots.append({"number": ordinal, "start": float(start), "end": float(end), "duration_text": str(end - start),
                      **({"hold_cue": held_until} if held_until else {}),
                      "visual": {column: values[column] for column in COLS[:6]}})
    if not batch_timing and (shot_dialogue or (shot_timing and not historical_timing)):
        check_camera_timing([{"segment": name, "shots": shots}])
    if shot_dialogue and not batch_timing:
        wordless_pacing(audible_windows, duration, name + "段")
    need(not approved_silence, name + "段默戏登记含不存在的镜号。")
    need(previous == duration, "末镜结束秒数与段首总时长不一致。")
    if not legacy_voices:
        need(set(voices) == speaking,
             "段首音频只列本段实际有随片对白或独白的人；无人发声时应写音频：无。")
    declared = re.search(r"(?:^|[。；;])\s*(?:本段(?:一共|共有|有|共)?\s*)?([一二两三四五六七八九十]|[0-9]+)\s*位\s*发声人物",
                         info["本段必要约束"])
    if shot_dialogue and declared:
        stated = declared[1]
        count = int(stated) if stated.isascii() else "一二三四五六七八九十".index(stated.replace("两", "二")) + 1
        if count != len(voices):
            review_risks.append({"id": "段首声主", "shot": None, "blocking": True,
                                 "detail": f"段首写了 {count} 位发声人物，实际音频列 {len(voices)} 位。"
                                           "核段首约束、声栏与有口型的角色。"})
    tail = last_voice.get("对白")
    outgoing_dialogue = (tail[0], speech_ends.get("对白")) if tail and tail[1] == len(shots) else None
    return {"incoming_dialogue": incoming_dialogue, "outgoing_dialogue": outgoing_dialogue,
            "segment": name, "duration_seconds": float(duration), "duration_text": str(duration), "voices": voices,
            "monologues": cues, "dialogue": dialogue, "shots": shots, "speech_windows": speech_windows,
            "review_risks": review_risks, "audible_windows": audible_windows}


def speech_rate_report(records):
    lines = []
    for record in records:
        for shot, lane, speaker, line, start, end in record["speech_windows"]:
            row = {"segment": record["segment"], "shot": shot, "lane": lane, "speaker": speaker,
                   "line": line, "start": float(start) if start is not None else None,
                   "end": float(end) if end is not None else None}
            spoken = [char for char in line if char.isalnum() or category(char).startswith("S") or char in "%‰&@#"]
            if not spoken or any(not re.fullmatch(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U000323af]", char)
                                 for char in spoken):
                row["status"] = "核实际念法"
            else:
                count = len(spoken)
                minimum = (count / SPEECH_RATE).quantize(Decimal("0.01"), rounding=ROUND_CEILING)
                row.update(spoken_units=count, minimum_seconds=float(minimum))
                if start is None or end is None:
                    row["status"] = "核整句起止"
                else:
                    row["status"] = "声窗偏短" if (end - start) * SPEECH_RATE < count else "可容纳净台词"
            lines.append(row)
    return {"units_per_second": float(SPEECH_RATE), "lines": lines}


def joined_windows(windows):
    merged = []
    for start, end in sorted(windows):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def wordless_pacing(windows, duration, label):
    """Count actual uncovered timeline, not the number of individually exempted shots."""
    cursor = Decimal(0)
    gaps = []
    for start, end in joined_windows(windows):
        need(0 <= start < end <= duration, f"{label}发声区间超出有效时长。")
        if start > cursor:
            gaps.append((cursor, start))
        cursor = end
    if cursor < duration:
        gaps.append((cursor, duration))
    if gaps:
        a, b = max(gaps, key=lambda pair: pair[1] - pair[0])
        need(b - a <= MAX_CONTIGUOUS_WORDLESS_SECONDS,
             f"{label}连续默戏/空镜 {a:g}–{b:g}秒（{b-a:g}秒），超过{MAX_CONTIGUOUS_WORDLESS_SECONDS:g}秒；"
             "必要默戏登记不豁免。压缩停顿或接原对白，确有需要才用简短心声。")
    return {"max_seconds": float(MAX_CONTIGUOUS_WORDLESS_SECONDS),
            "longest_seconds": float(max((b - a for a, b in gaps), default=Decimal(0))),
            "gaps": [[float(a), float(b)] for a, b in gaps]}


def segment_wordless(record):
    return wordless_pacing(record["audible_windows"], decimal(record["duration_text"], "段长"),
                           record["segment"] + "段")


def union_seconds(windows):
    return sum((end - start for start, end in joined_windows(windows)), Decimal(0))


def audit_episode(parts, *, segments=None, ledger=None, complete=True, measured_duration_seconds=None,
                  planned_ledger=None, legacy_voices=False, shot_dialogue=False, silence=None, signed_review=False,
                  adjacent_wordless=False):
    """Plan uses segment-local seconds. Measured windows use the verified final export timeline."""
    records = [analyze_segment(text, legacy_voices=legacy_voices, shot_dialogue=shot_dialogue,
                               silence=silence, batch_timing=True) for text in parts]
    if shot_dialogue:
        check_camera_timing(records, signed_review=signed_review)
    names = [row["segment"] for row in records]
    need(len(names) == len(set(names)), "同一条审核中的段号重复。")
    if segments is not None and records:
        need(list(segments) == names, "采用段号、顺序与整稿不一致。")
    if complete and shot_dialogue:
        tail = None
        remaining = None
        for row in records:
            location = row["segment"] + "段分镜01 "
            incoming = row["incoming_dialogue"]
            if remaining is not None and remaining > 0:
                need(incoming, location + "上一段原句尚未说完，须标原声续句。")
            if incoming:
                role, until = incoming
                need(tail and tail[0] == role, location + "续声须接上一段末镜同一声主的原句。")
                need(remaining is None or remaining >= 0, location + "上段原句已在段末切镜前结束。")
                if remaining is not None and remaining > 0 and until is not None:
                    need(until <= remaining, location + "跨段续声超过原句声明的终点。")
            tail = row["outgoing_dialogue"]
            remaining = (tail[1] - decimal(row["duration_text"], "段长")
                         if tail and tail[1] is not None else None)
        need(remaining is None or remaining <= 0, "末段原句的声窗超出整集结尾。")
    ledger = {"basis": "plan", "intervals": []} if ledger is None else ledger
    need(isinstance(ledger, dict) and ledger.get("basis") in ("plan", "measured")
         and isinstance(ledger.get("intervals"), list), "独白账表需要 basis 和 intervals 数组。")
    basis = ledger["basis"]
    if measured_duration_seconds is not None:
        need(basis == "measured", "成片审核须用实测独白账表。")
    if basis == "measured":
        need(measured_duration_seconds is not None, "实测占比须传当前已核对的导出视频流秒数。")
        total = decimal(measured_duration_seconds, "导出时长")
    else:
        total = sum((decimal(row["duration_text"], "段长") for row in records), Decimal(0))
    need(total > 0, "没有可核分母或样段。")
    offsets, durations, voices = {}, {}, {}
    offset = Decimal(0)
    for row in records:
        name = row["segment"]
        offsets[name] = offset
        durations[name] = decimal(row["duration_text"], "段长")
        offset += durations[name]
        for role, desc in row["voices"].items():
            need(role not in voices or voices[role] == desc, role + "的固定音色或原生引用跨段不一致。")
            voices[role] = desc

    evidence = list(ledger["intervals"])
    approved = {(r["segment"], "generated", c["speaker"], c["line"])
                for r in records for c in r["monologues"]}
    if planned_ledger is not None:
        need(isinstance(planned_ledger, dict) and planned_ledger.get("basis") == "plan"
             and isinstance(planned_ledger.get("intervals"), list),
             "成片须回指同版的计划声窗表。")
        for moment in planned_ledger["intervals"]:
            need(isinstance(moment, dict) and all(isinstance(moment.get(k), str) and moment[k].strip()
                 for k in ("mode", "segment", "speaker", "line")), "采用计划账表的声主或原句不完整。")
            if moment["mode"] == "post":
                approved.add((moment["segment"], "post", moment["speaker"], moment["line"]))
                if moment.get("voice"):
                    need(moment["speaker"] not in voices or voices[moment["speaker"]] == moment["voice"],
                         "计划后配角色音色不一致。")
                    voices[moment["speaker"]] = moment["voice"]
    windows = []
    local = {r["segment"]: [] for r in records}
    unknown = []
    for row in evidence:
        need(isinstance(row, dict) and row.get("mode") in ("generated", "post"), "独白声窗须标 generated 或 post。")
        name, role, line = (row.get(k) for k in ("segment", "speaker", "line"))
        need(all(isinstance(v, str) and v.strip() for v in (name, role, line)), "独白声窗缺段号、声主或原句。")
        start, end = decimal(row.get("start"), "声窗起点"), decimal(row.get("end"), "声窗终点")
        need(start < end, "独白声窗起点须早于终点。")
        if basis == "measured":
            need(end <= total, "实测心声超出当前导出视频时间轴。")
            if records or segments is not None:
                need(name in (names or segments), "实测独白段号不在本片。")
            if records:
                need((name, row["mode"], role, line) in approved, "实听声主、原句或生成/后配方式与采用稿件不一致。")
            if row.get("voice"):
                need(isinstance(row["voice"], str) and row["voice"].strip() and
                     (role not in voices or voices[role] == row["voice"]), "实测记录中的角色文字音色与采用描述不一致。")
                voices[role] = row["voice"]
            windows.append((start, end))
            continue
        need(name in durations and end <= durations[name], "计划心声超出有效段时间轴。")
        record = records[names.index(name)]
        if row["mode"] == "generated":
            need(role in record["voices"], "随片独白声主未在本段音频中声明采用音色：" + role)
            need(any(c["speaker"] == role and c["line"] == line and decimal(c["from"], "镜头起点") <= start
                     and end <= decimal(c["until"], "镜头终点") for c in record["monologues"]),
                 "随片心声与本段独白栏的声主、原句或落点不符。")
        else:
            voice = row.get("voice", voices.get(role))
            need(isinstance(voice, str) and voice.strip(), "纯后配角色在块外留固定文字音色：" + role)
            need(role not in voices or voices[role] == voice, "后配角色固定音色和全片已有描述不一致：" + role)
            voices[role] = voice
            for cue in record["monologues"]:
                if role == cue["speaker"] and line == cue["line"]:
                    need(end <= decimal(cue["from"], "镜头起点") or start >= decimal(cue["until"], "镜头终点"),
                         "同一处后配原句同时写进了生成独白栏。")
        local[name].append((row["mode"], role, line, start, end))
        windows.append((offsets[name] + start, offsets[name] + end))
    if basis == "plan":
        for row in records:
            name = row["segment"]
            for cue in row["monologues"]:
                a, b = decimal(cue["from"], "镜头起点"), decimal(cue["until"], "镜头终点")
                supplied = [(s, e) for mode, role, line, s, e in local[name] if mode == "generated"
                            and (role, line) == (cue["speaker"], cue["line"]) and a <= s < e <= b]
                if cue.get("window"):
                    start, end = (decimal(x, "镜内心声时窗") for x in cue["window"])
                    need(a <= start < end <= b, "随片心声时窗超出起声及延续镜。")
                    need(not supplied or (start, end) in supplied, "复制块独白落点与声窗表不一致。")
                    if not supplied:
                        windows.append((offsets[name] + start, offsets[name] + end))
                elif not supplied:
                    unknown.append((name, cue["speaker"], cue["line"]))
    concentration = {}
    if basis == "plan":
        for name in names:
            start = offsets[name]
            length = durations[name]
            intervals = joined_windows((max(a, start) - start, min(b, start + length) - start)
                                       for a, b in windows if a < start + length and b > start)
            amount_here = union_seconds(intervals)
            complete_here = not any(segment == name for segment, *_ in unknown)
            concentration[name] = {
                "seconds": float(amount_here) if complete_here else None,
                "ratio": float(amount_here / length) if complete_here else None,
                "longest_seconds": float(max((b - a for a, b in intervals), default=0)) if complete_here else None,
            }
    pacing = None
    if basis == "plan" and shot_dialogue:
        # The raw card must stand on its own. Planned ADR/post voice is only
        # credited to the complete edited timeline, never to a raw generation.
        per_segment = {row["segment"]: segment_wordless(row) for row in records}
        pacing = {"segments": per_segment}
        if complete or adjacent_wordless:
            absolute = [(offsets[row["segment"]] + a, offsets[row["segment"]] + b)
                        for row in records for a, b in row["audible_windows"]]
            raw = wordless_pacing(absolute, total, "整集原声（含跨段）")
            pacing.update({"raw_episode": raw,
                           "edit_episode": wordless_pacing(absolute + windows, total, "整集计划成片")})
    elif basis == "measured" and "dialogue_intervals" in ledger:
        heard = ledger["dialogue_intervals"]
        need(isinstance(heard, list), "实听对白区间须使用 dialogue_intervals 数组。")
        measured = []
        scripted_words = {(cue["speaker"], cue["line"]) for row in records for cue in row["dialogue"]}
        for cue in heard:
            need(isinstance(cue, dict) and all(isinstance(cue.get(k), str) and cue[k].strip()
                 for k in ("speaker", "line")), "实听对白须登记声主、原句和实听时间。")
            if records:
                need((cue["speaker"], cue["line"]) in scripted_words,
                     "实听对白覆盖须对应采用稿的声主和原句，不能以旁白、拟声或未采用台词填空。")
            a = decimal(cue.get("start"), "实听对白起点")
            b = decimal(cue.get("end"), "实听对白终点")
            need(a < b <= total, "实听对白区间无效或超出成片。")
            measured.append((a, b))
        pacing = {"measured_episode": wordless_pacing(measured + windows, total, "实际成片（含跨段）")}
    amount = union_seconds(windows)
    if complete:
        need(not unknown, "完整文字稿须给每句随片心声的落点。")
        need(5 * amount <= total, "整集独白占用超过20%，请调整对应心声。")
    return {"basis": basis, "status": "episode_checked" if complete else "pending_episode",
            "duration_seconds": float(total), "monologue_seconds": float(amount) if not unknown else None,
            "ratio": float(amount / total) if complete else None, "voices": voices, "segments": names,
            "unknown_windows": unknown, "monologue_by_segment": concentration,
            **({"dialogue_pacing": pacing} if pacing is not None else {}),
            "performance_holds": [{"segment": record["segment"], "shot": shot["number"], "start": shot["start"],
                                   "end": shot["end"], "cue": shot["hold_cue"]}
                                  for record in records for shot in record["shots"] if "hold_cue" in shot]}
