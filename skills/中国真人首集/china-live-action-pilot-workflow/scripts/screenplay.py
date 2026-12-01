"""核内部剧本场次、对白起声和心声决定；取材与表演判断另由故事岗审。"""

from collections import Counter
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import re

from live_action_text import NUMBER, analyze_segment, decimal, need, union_seconds


SCENE = re.compile(r"^(?:#{1,6}\s*)?(1[-－]\d+)[、 ，,：:]+(.+)$")
SPEECH = re.compile(r"([^：:（(]+?)(?:[（(]([^）)]*)[）)])?\s*[:：]\s*(.+)")
FROZEN_SPEECH = re.compile(r"【(对白|画外对白|旁白|内心)｜([^】]+)】(.+)")
ACTOR_TITLE = re.compile(r"# EP001(?: .+)?")
ACTOR_MARK = re.compile(r"## EP[0-9]+-SC")
ACTOR_SCENE = re.compile(r"## (EP001-SC[0-9]{3}) (内外|内|外) · (\S(?:.*\S)?) · (\S(?:.*\S)?)")
ACTOR_VOICE = re.compile(r"([^\s：（）:\[\]#]{1,40})(?:（[^（）\r\n]+）)?：([\s\S]+)")
STANDARD_TITLE = re.compile(r"第1集(?:[：:].+)?")
STANDARD_SCENE = re.compile(r"(1[-－][1-9][0-9]*)[、，,\s]+(.+)")
EPISODE_END = re.compile(r"（本集完）|\(本集完\)")
SCENE_END = re.compile(r"（场景结束）|\(场景结束\)")
PERSON_LIST = re.compile(r"人物\s*[:：]\s*(.+)")
SOUND_TAG = re.compile(r"\[(音效|环境音|BGM|画面文字|弹幕|系统提示|操作界面|提示条|特效)\s*[：:]\s*(.+)\]", re.I)
MAKING_NOTE = re.compile(r"(?:【[^【】]+】)+")
PARENS = r"(?:（[^（）()]+）|\([^（）()]+\))"
PRODUCTION_VOICE = re.compile(rf"([^：:（）()▲【】\[\]#]+?)\s*((?:\s*{PARENS})*)\s*[：:]\s*(\S.*)")
ACTOR_TAG = re.compile(r"\[(VO|OS|SFX|画面文字|连续性|转场)\]\s*(\S[\s\S]*)")
FROZEN_SEGMENT = re.compile(r"第(\d+)集 [A-Z]+段")
CLOCK = re.compile(rf"({NUMBER})\s*秒?\s*[-—–~～至]\s*({NUMBER})\s*秒?")


def add_scene_thoughts(scene, cast, decisions, duration, thoughts, windows):
    need(decisions, scene + " 须分析本场是否需独白。")
    for items in decisions:
        if items[0] == "无":
            need(len(decisions) == 1 and len(items) == 2 and items[1],
                 scene + " 无心声时只写 无｜具体怎样演清。")
            continue
        need(len(items) == 6 and all(items), scene + " 需列声主、随片/后配、全剧时段、原句/采用词、依据和必要理由。")
        role, mode, clock, line, basis, reason = items
        need(role in cast and mode in ("随片", "后配") and not re.search(r"旁白|解说|讲述者", role),
             scene + " 心声只接本场角色当下没说出口的话。")
        span = CLOCK.fullmatch(clock)
        need(span, scene + " 心声须写全剧预计起止秒数。")
        a, b = (decimal(x, "心声落点") for x in span.groups())
        need(a < b <= duration, scene + " 心声落点越界。")
        windows.append((a, b))
        thoughts.append({"speaker": role, "line": line, "mode": "generated" if mode == "随片" else "post",
                         "scene": scene, "start": float(a), "end": float(b), "basis": basis, "reason": reason})


def actor_format(lines):
    if not any(ACTOR_MARK.match(row) or ACTOR_TITLE.fullmatch(row) for row in lines):
        return False
    actual = [row for _, row in actor_rows(lines)]
    return any(ACTOR_MARK.match(row) for row in actual) or (
        any(ACTOR_TITLE.fullmatch(row) for row in actual) and not any(SCENE.fullmatch(row) for row in actual))


def actor_rows(lines):
    comment = False
    for number, row in enumerate(lines, 1):
        if row.startswith("<!--"):
            comment = True
        if comment:
            if "-->" in row:
                need(not row.partition("-->")[2].strip(), f"第{number}行注释结束后请另行写正文。")
                comment = False
            yield number, ""
        else:
            yield number, row
    need(not comment, "演员正文的 Markdown 注释未闭合。")


def standard_format(lines):
    first = next((line for line in lines if line), "")
    return bool(STANDARD_TITLE.fullmatch(first) and not any(
        re.match(r"全剧估演\s*[:：]", line) for line in lines))


def known_voice_prefix(name, cast):
    if name in cast or name in {"旁白", "解说", "讲述者"}:
        return True
    suffix = re.fullmatch(r"(.+?)\s*(VO|OS)", name, re.I)
    return bool(suffix and suffix[1] in cast)


def standard_voice(row, cast, label):
    voice = PRODUCTION_VOICE.fullmatch(row)
    need(voice, label + " 请写 ▲ 动作、角色（短演法）：台词或独立的声音／制作标记。")
    name, qualifiers, line = voice.groups()
    name = name.strip()
    tags = [part[1:-1] for part in re.findall(PARENS, qualifiers)]
    if name not in cast:
        suffix = re.fullmatch(r"(.+?)\s*(VO|OS)", name, re.I)
        if suffix and suffix[1] in cast:
            name = suffix[1]
            tags.insert(0, suffix[2])
    need(name in cast and name not in {"旁白", "解说", "讲述者"},
         label + f" 声主「{name}」须是人物表里的完整姓名，叙述旁白禁用。")
    codes = [re.sub(r"\s+", "", part).upper() for part in tags]
    need(not any(tag in {"VO", "旁白", "解说", "叙述旁白"} for tag in codes),
         label + " 国内真人禁叙述旁白。保留必要剧情信息并写进场内声画。")
    modes = [part for part in codes if part in {"OS", "内心OS", "画外对白"}]
    need(len(modes) <= 1 and not any(part in {"内心", "心声"} for part in codes),
         label + " 请用 OS 标明确说出口的画外对白，用内心OS标未开口的心声，声音标记只写一个。")
    mode = modes[0] if modes else ""
    performance = [part for part, code in zip(tags, codes) if code not in modes]
    return name, line, mode, performance


def standard_scene(rows, scene, cast):
    actions, dialogue, vo, notes = [], [], [], []
    content = [(number, row) for number, row in rows if row]
    for number, row in content:
        label = f"{scene} 第{number}行"
        if SCENE_END.fullmatch(row):
            need(number == content[-1][0], label + " 场景结束只放在本场末行。")
        elif row.startswith("▲"):
            action, bracket, comment = row[1:].partition("【")
            need(action.strip() and "】" not in action and (not bracket or MAKING_NOTE.fullmatch(bracket + comment)),
                 label + " 须有明确的可见动作，附带制作备注须完整写在【】。")
            inline_speech = PRODUCTION_VOICE.fullmatch(action.strip())
            need(not inline_speech or not known_voice_prefix(inline_speech[1].strip(), cast),
                 label + " 台词请从 ▲ 动作中拆成独立声源行。")
            actions.append({"scene": scene, "source_line": number})
        elif MAKING_NOTE.fullmatch(row):
            notes.append({"scene": scene, "source_line": number, "kind": "制作备注", "text": row})
        elif mark := SOUND_TAG.fullmatch(row):
            entry = {"scene": scene, "source_line": number, "kind": mark[1], "text": mark[2]}
            notes.append(entry)
            if mark[1] in {"画面文字", "弹幕", "系统提示", "操作界面", "提示条", "音效", "环境音"}:
                actions.append(entry)
        else:
            role, line, mode, performance = standard_voice(row, cast, label)
            if mode == "内心OS":
                vo.append((role, line, number))
            else:
                dialogue.append({"speaker": role, "line": line, "scene": scene, "source_line": number,
                                 **({"spoken_mode": "offscreen"} if mode else {}),
                                 **({"performance": performance} if performance else {})})
    return actions, dialogue, vo, notes


def analyze_actor_script(path, raw, lines, notes, *, standard=False):
    need(isinstance(notes, dict), "演员正文须附 --scene-thoughts 同版导演交接，记录试读估演、人物和心声决定。")
    digest = sha256(raw).hexdigest()
    need(notes.get("source_sha256") == digest, "导演交接的 source_sha256 与当前演员正文不一致。")
    duration = decimal(notes.get("duration_seconds"), "演员正文试读估演")
    need(duration > 0, "估演须大于零。")
    rows = list(actor_rows(lines))
    title_pattern = STANDARD_TITLE if standard else ACTOR_TITLE
    scene_pattern = STANDARD_SCENE if standard else ACTOR_SCENE
    if standard:
        ends = [i for i, (_, row) in enumerate(rows) if EPISODE_END.fullmatch(row)]
        need(ends and len(ends) == 1 and ends[0] == max(i for i, (_, row) in enumerate(rows) if row),
             "标准演员正文须在本集最后单独写一行（本集完）。")
        rows = rows[:ends[0]]
    sections = [(i, head[1]) for i, (_, row) in enumerate(rows) if (head := scene_pattern.fullmatch(row))]
    ids = [name for _, name in sections]
    need(ids and len(set(ids)) == len(ids), "演员正文须有不重复的场号和完整场头。")
    preamble = [row for _, row in rows[:sections[0][0]] if row]
    need(len(preamble) == 1 and title_pattern.fullmatch(preamble[0]), "演员正文须以第1集标题开篇，场头前仅放标题。")
    decisions = notes.get("scenes")
    need(isinstance(decisions, list) and all(isinstance(scene, dict) for scene in decisions)
         and [scene.get("scene") for scene in decisions] == ids, "导演交接须按实际场号覆盖演员正文。")
    actions, dialogue, thoughts, windows, locations = [], [], [], [], []
    production_notes = []
    stops = [i for i, _ in sections[1:]] + [len(rows)]
    for (start, scene), stop, decision in zip(sections, stops, decisions):
        cast, analysis = decision.get("cast"), decision.get("analysis")
        body = rows[start + 1:stop]
        if standard:
            setting = scene_pattern.fullmatch(rows[start][1])[2]
            time = r"(?:日|夜|晨|暮|早|晚|白天|清晨|凌晨|上午|中午|下午|傍晚|黄昏|深夜|日转暮|夜转晨)"
            sep = r"[、，,\s]+"
            inside = r"(?:内外|内|外)"
            need(re.fullmatch(rf"{time}{sep}{inside}{sep}\S.*|\S.*?{sep}(?:{inside}{sep}{time}|{time}{sep}{inside})", setting),
                 f"{scene} 第{rows[start][0]}行须注明地点、内外和时段。")
            first = next((i for i, (_, row) in enumerate(body) if row), None)
            person = PERSON_LIST.fullmatch(body[first][1]) if first is not None else None
            need(person, f"{scene} 第{rows[start][0]}行场头后须单列人物名单。")
            declared = [name.strip() for name in re.split(r"、|，|,|；|;", person[1])]
            need(all(declared) and len(set(declared)) == len(declared), scene + " 人物名单含空项或重名。")
            need(cast is None or (isinstance(cast, list) and all(isinstance(name, str) for name in cast)
                                  and len(cast) == len(declared) and set(cast) == set(declared)),
                 scene + " 附记人物和正文人物表不一致。")
            cast, body = declared, body[first + 1:]
        need(isinstance(cast, list) and all(isinstance(role, str) and role.strip() for role in cast)
             and len(set(cast)) == len(cast) and isinstance(analysis, list)
             and all(isinstance(row, str) for row in analysis), scene + " 须有已核人物与逐场心声决定。")
        first_action = len(actions)
        vo = []
        locations.append({"scene": scene, "source": str(path.resolve()), "lines": [start + 1, stop],
                          **({"cast": cast, "setting": setting} if standard else {})})
        if standard:
            scene_actions, scene_dialogue, vo, marks = standard_scene(body, scene, cast)
            need(any(row.startswith("▲") for _, row in body), scene + " 缺 ▲ 可拍动作。")
            actions.extend(scene_actions)
            dialogue.extend(scene_dialogue)
            production_notes.extend(marks)
        else:
            for nonblank, group in groupby(body, key=lambda item: bool(item[1])):
                paragraph = list(group)
                if not nonblank:
                    continue
                number = paragraph[0][0]
                text = "\n".join(row for _, row in paragraph)
                label = f"{scene} 第{number}行"
                need(not any(row.startswith(("#", "```", "~~~")) or SCENE.fullmatch(row) for _, row in paragraph),
                     label + " 含多集、未支持的 Markdown 标题、场头或代码块。")
                tag = ACTOR_TAG.fullmatch(text)
                kind = tag[1] if tag else None
                if kind in ("SFX", "画面文字", "连续性", "转场"):
                    need(not any(ACTOR_VOICE.match(row) or row.startswith("[") for _, row in paragraph[1:]),
                         label + " 标签与后面的声音或对白请分段。")
                    continue
                speech = ACTOR_VOICE.fullmatch(tag[2] if tag else text)
                if speech:
                    role, content = speech.groups()
                    need(role in cast and not re.search(r"旁白|解说|讲述者|^VO$", role, re.I),
                         label + f" 声主「{role}」未明确为本场人物。")
                    need(not any(ACTOR_VOICE.match(row) or row.startswith("[") for _, row in paragraph[1:]),
                         label + " 不同声主或标签请分段。")
                    if kind == "VO":
                        vo.append((role, content, number))
                    else:
                        dialogue.append({"speaker": role, "line": content, "scene": scene, "source_line": number,
                                         **({"spoken_mode": "offscreen"} if kind == "OS" else {})})
                else:
                    need(not any(row.startswith("[") or ACTOR_VOICE.match(row)
                                 or ((candidate := PRODUCTION_VOICE.fullmatch(row))
                                     and known_voice_prefix(candidate[1].strip(), cast))
                                 for _, row in paragraph)
                         and not re.match(r"^[^\s：:]{1,40}:\s*\S", text),
                         label + " 含未识别的标签、对白或带冒号的动作，请先核正文语法。")
                    actions.extend({"scene": scene, "source_line": line_number} for line_number, _ in paragraph)
        need(len(actions) > first_action, scene + " 缺可拍动作正文。")
        previous = len(thoughts)
        add_scene_thoughts(scene, cast, [[item.strip() for item in re.split(r"[｜|]", row)]
                                        for row in analysis], duration, thoughts, windows)
        added = thoughts[previous:]
        voice_tag = "内心OS" if standard else "[VO]"
        need([(cue["speaker"], cue["line"]) for cue in added] == [(role, content) for role, content, _ in vo],
             scene + f" 的 {voice_tag} 未逐句对应同版演员本人当下心声，或声主、原句、顺序不符。")
        for cue, (_, _, number) in zip(added, vo):
            cue["source_line"] = number
    amount = union_seconds(windows)
    need(5 * amount <= duration, "剧本试读独白占比超过20%。")
    return {"scenes": ids, "scene_locations": locations, "dialogue": dialogue, "actions": actions,
            "thoughts": thoughts, "duration_seconds": float(duration), "monologue_seconds": float(amount),
            **({"format": "production-scene/1", "production_notes": production_notes} if standard else {})}


def analyze_script(path, notes=None):
    path = Path(path)
    raw = path.read_bytes()
    lines = [line.strip() for line in raw.decode("utf-8-sig").splitlines()]
    if standard_format(lines):
        return analyze_actor_script(path, raw, lines, notes, standard=True)
    if actor_format(lines):
        return analyze_actor_script(path, raw, lines, notes)
    need(notes is None, "旧版内嵌心声的小说剧本沿原入口，无须另附 --scene-thoughts。")
    return analyze_lines(lines)


def analyze_lines(lines, *, thoughts_only=False):
    estimates = [m[1] for line in lines if (m := re.fullmatch(rf"全剧估演\s*[:：]\s*({NUMBER})\s*秒", line))]
    need(len(estimates) == 1, "内部剧本首部须列全剧估演：实际试读秒数。")
    duration = decimal(estimates[0], "全剧估演")
    need(duration > 0, "全剧估演须大于零。")
    sections = [(i, m) for i, line in enumerate(lines) if (m := SCENE.fullmatch(line))]
    need(sections, "须交能排演的首集剧本，各场以 1-1 日 外 地点 之类的场头开场。")
    scene_ids = [m[1] for _, m in sections]
    need(len(set(scene_ids)) == len(scene_ids), "场号重复。")
    thoughts, dialogue, actions, windows = [], [], [], []
    for (start, head), stop in zip(sections, [i for i, _ in sections[1:]] + [len(lines)]):
        scene, setting = head.groups()
        need(re.search("日|夜|晨|晚|昼|昏|午|早", setting) and re.search("内|外", setting)
             and re.sub(r"[日夜晨晚昼昏午早内外、 ，,·/]+", "", setting), scene + " 场头须注明时间、内外和地点。")
        body = lines[start + 1:stop]
        cast = [m[1] for row in body if (m := re.fullmatch(r"人物\s*[:：]\s*(.+)", row))]
        need(len(cast) == 1, scene + " 需有一行人物名单。")
        cast = {name.strip() for name in re.split(r"[、，,；;｜|]", cast[0])}
        need(all(cast) and (thoughts_only or any(row.startswith("▲") and row[1:].strip() for row in body)),
             scene + " 缺人物或 ▲ 可拍动作。")
        decisions = []
        for number, row in enumerate(body, start + 2):
            if row.startswith("▲") and row[1:].strip():
                actions.append({"scene": scene, "source_line": number})
                continue
            if not row or row.startswith(("#", "【", "[", "（", "(")):
                continue
            speech = SPEECH.fullmatch(row)
            if not speech:
                need(not thoughts_only, f"{scene} 第{number}行无法识别，请附逐场来源与原话。")
                continue
            role, note, content = (v.strip() if v else "" for v in speech.groups())
            if role == "人物":
                continue
            if role == "心声分析":
                decisions.append([item.strip() for item in re.split(r"[｜|]", content)])
                continue
            need(role in cast, f"{scene} 声主「{role}」须在本场人物名单；制作备注使用【】。")
            need(not re.search(r"旁白|解说|讲述者|^VO$", role, re.I)
                 and not re.search(r"内心|心声|旁白|\bVO\b", note, re.I), scene + " 叙述旁白禁用，未说出口的心声写入心声分析。")
            dialogue.append({"speaker": role, "line": content, "scene": scene, "source_line": number})
        add_scene_thoughts(scene, cast, decisions, duration, thoughts, windows)
    amount = union_seconds(windows)
    need(5 * amount <= duration, "剧本试读独白占比超过20%。")
    return {"scenes": scene_ids, "dialogue": dialogue, "actions": actions, "thoughts": thoughts,
            "duration_seconds": float(duration), "monologue_seconds": float(amount)}


def adopted_thoughts(files, notes, frozen_source=None):
    from pilot import novel_lines, source_span
    sources = {Path(item["path"]).resolve(): [line.strip() for line in novel_lines(item["path"])]
               for item in files if Path(item["path"]).suffix.lower() in (".md", ".txt", ".docx")}
    need(sources, "请在已定剧本来源登记可读的原稿或带行号的文字转录。")
    actor_sources = [] if frozen_source else [
        path for path, lines in sources.items()
        if actor_format(lines) or (notes and notes.get("source_sha256") and standard_format(lines))]
    if actor_sources:
        need(len(actor_sources) == 1, "演员正文须能定位到唯一一份 MD 或 TXT。")
        path = actor_sources[0]
        need(path == Path(files[0]["path"]).resolve(),
             "演员正文须为首份已定剧本来源，使导演审阅和分镜派工引用同一文件。")
        need(path.suffix.lower() in (".md", ".txt"), "演员正文请交 UTF-8 MD 或 TXT。")
        return analyze_script(path, notes)
    first_lines = {path: next((i for i, row in enumerate(lines, 1) if SCENE.fullmatch(row)), 1)
                   for path, lines in sources.items()}
    last_lines = {path: len(lines) for path, lines in sources.items()}
    if frozen_source is not None:
        need(list(sources) == [frozen_source], "总控台本入口的来源须为冻结回执引用的同一份可读台本。")
        episode_headers = [(i, int(match[1])) for i, row in enumerate(sources[frozen_source], 1)
                           if (match := FROZEN_SEGMENT.fullmatch(row))]
        first = next((i for i, episode in episode_headers if episode == 1), None)
        need(first is not None, "冻结台本缺第1集的分段标题。")
        first_lines[frozen_source] = first
        last_lines[frozen_source] = next((i - 1 for i, episode in episode_headers if i > first and episode != 1),
                                         len(sources[frozen_source]))
        need(notes is not None, "总控台本须附第1集逐场心声和原文范围。")
    if notes is None:
        need(len(sources) == 1, "分文件提供的已定剧本请附 --scene-thoughts 逐场心声附记。")
        try:
            return analyze_lines(next(iter(sources.values())), thoughts_only=True)
        except ValueError as exc:
            raise ValueError(f"采用剧本需核逐场心声。原稿保留，可用 --scene-thoughts 逐场心声附记；{exc}") from exc
    need(isinstance(notes.get("scenes"), list) and notes["scenes"], "逐场心声附记须列 scenes。")
    duration = decimal(notes.get("duration_seconds"), "剧本估演时长")
    need(duration > 0, "估演须大于零。")
    covered = {path: set() for path in sources}
    headings = {path: {i for i, line in enumerate(lines, 1) if SCENE.fullmatch(line)}
                for path, lines in sources.items()}
    scene_ids, thoughts, windows, dialogue = [], [], [], []
    previous = (-1, 0)
    source_order = {path: i for i, path in enumerate(sources)}
    for scene in notes["scenes"]:
        need(isinstance(scene, dict) and isinstance(scene.get("source"), str), "附记须指出已登记的剧本文件。")
        path = Path(scene["source"]).resolve()
        need(path in sources, "附记所指原稿不在已登记剧本中。")
        start, end = source_span(scene.get("lines"), len(sources[path]))
        span = set(range(start, end + 1))
        label = f"{path.name} 第{start}–{end}行"
        if frozen_source:
            need(first_lines[path] <= start <= end <= last_lines[path], label + " 超出已采用的第1集范围。")
        need((source_order[path], start) > previous, label + " 须按来源和场次原顺序登记。")
        previous = (source_order[path], end)
        need(not span & covered[path] and len(span & headings[path]) <= 1, label + " 场次重叠或跨越两个场头。")
        need(any(sources[path][i-1] for i in span), label + " 须指向实际剧本内容。")
        covered[path].update(span)
        roles, analysis = scene.get("cast"), scene.get("analysis")
        need(isinstance(roles, list) and all(isinstance(r, str) and r.strip() for r in roles)
             and isinstance(analysis, list) and all(isinstance(a, str) for a in analysis),
             label + " 需填写人物 cast 与本场决定 analysis。")
        decisions = [[v.strip() for v in re.split(r"[｜|]", a)] for a in analysis]
        add_scene_thoughts(label, roles, decisions, duration, thoughts, windows)
        scene_dialogue = scene.get("dialogue")
        recognized = {}
        source_roles = set(roles)
        for row in sources[path][start - 1:end]:
            if match := re.fullmatch(r"人物\s*[:：]\s*(.+)", row):
                source_roles.update(name.strip() for name in re.split(r"[、，,；;｜|]", match[1]))
        for number in range(start, end + 1):
            row = sources[path][number - 1]
            if frozen_source:
                match = FROZEN_SPEECH.fullmatch(row)
                if match:
                    kind, speaker, line = match.groups()
                    need(kind != "旁白", f"{label} 第{number}行是叙述旁白，须先定可排演的真人剧本。")
                    if kind != "内心":
                        need("、" not in speaker,
                             f"{label} 第{number}行由「{speaker}」联合发声，须先定真人同场演法。")
                        need(speaker in roles, f"{label} 第{number}行声主「{speaker}」漏列于本场人物。")
                        recognized[number] = (speaker, line)
            elif not row.startswith(("▲", "#", "【", "[", "（", "(")):
                match = SPEECH.fullmatch(row)
                if match and match[1].strip() in source_roles:
                    recognized[number] = (match[1].strip(), match[3].strip())
        if scene_dialogue is None:
            need(frozen_source, label + " 请列 dialogue 逐句回指，确实无对白时用空列表。")
            scene_dialogue = [{"line_number": number, "speaker": speaker, "text": line}
                              for number, (speaker, line) in recognized.items()]
        need(isinstance(scene_dialogue, list), label + " 的 dialogue 须为列表。")
        last_number, cursor = start, 0
        remaining = recognized.copy()
        for cue in scene_dialogue:
            need(isinstance(cue, dict), label + " 的 dialogue 项须为对象。")
            number, speaker, line = cue.get("line_number"), cue.get("speaker"), cue.get("text")
            need(type(number) is int and last_number <= number <= end and speaker in roles
                 and isinstance(line, str) and line.strip() == line and line,
                 label + " 的对白须按原顺序给有效行号、声主和完整原句。")
            need(not re.search(r"旁白|解说|讲述者|^VO$", speaker, re.I), label + " 叙述旁白禁用。")
            expected = recognized.get(number)
            if expected:
                need(number in remaining and expected == (speaker, line),
                     f"{label} 第{number}行的对白声主或原句不符。")
                del remaining[number]
            else:
                need(not frozen_source, f"{label} 第{number}行不属于冻结对白。")
            offset = sources[path][number - 1].find(line, cursor if number == last_number else 0)
            need(offset >= 0, f"{label} 第{number}行找不到按顺序出现的原句「{line}」。")
            last_number, cursor = number, offset + len(line)
            dialogue.append({"speaker": speaker, "line": line, "scene": label, "source_line": number})
        need(not remaining, f"{label} 漏列可识别的对白行 {', '.join(map(str, remaining))}。")
        scene_ids.append(label)
    for path, lines in sources.items():
        missing = next((i for i in range(first_lines[path], last_lines[path] + 1)
                        if lines[i-1] and i not in covered[path]), None)
        need(missing is None, f"{path.name} 第{missing}行尚无对应场次的心声分析。")
    amount = union_seconds(windows)
    need(5 * amount <= duration, "剧本试读独白占比超过20%。")
    return {"scenes": scene_ids, "dialogue": dialogue, "thoughts": thoughts,
            "duration_seconds": float(duration), "monologue_seconds": float(amount)}


def check_segment_lines(script, segment):
    """A single sample may cover any passage, but its onsets must follow the approved script."""
    if not script:
        return
    if script["dialogue"] is not None:
        remaining = iter((cue["speaker"], cue["line"]) for cue in script["dialogue"])
        for cue in segment["dialogue"]:
            pair = (cue["speaker"], cue["line"])
            need(any(row == pair for row in remaining),
                 f'{segment["segment"]}段分镜{cue["shot"]:02}起声「{cue["line"]}」的声主、顺序或次数与剧本不符。')
    approved = Counter((r["speaker"], r["line"]) for r in script["thoughts"] if r["mode"] == "generated")
    observed = Counter((r["speaker"], r["line"]) for r in segment["monologues"])
    need(not (observed - approved), segment["segment"] + "段随片独白的声主、原句、方式或次数与剧本不符。")


def compare_to_shots(script, parts, ledger):
    if not script:
        return  # 已有采用剧本与旧项目可按原审稿路径续做。
    actual = []
    thoughts = []
    for part in parts:
        segment = analyze_segment(part)
        for cue in segment["dialogue"]:
            actual.append((cue["speaker"], cue["line"], f'{segment["segment"]}段分镜{cue["shot"]:02}'))
        thoughts.extend(("generated", cue["speaker"], cue["line"]) for cue in segment["monologues"])
    for cue in (ledger or {}).get("intervals", []):
        if cue.get("mode") == "post":
            thoughts.append(("post", cue["speaker"], cue["line"]))
    expected = script["dialogue"]
    for i in range(max(len(actual), len(expected)) if expected is not None else 0):
        observed = actual[i] if i < len(actual) else ("", "", "全集末")
        need(i < len(expected), f'剧本{len(expected)}句已说完，{observed[2]}又起声：{observed[0]}「{observed[1]}」。')
        wanted = expected[i]
        need(observed[:2] == (wanted["speaker"], wanted["line"]),
             f'{observed[2]} 与剧本第{i+1}句（{wanted["scene"]}，第{wanted.get("source_line", "?")}行）不符，'
             f'应为{wanted["speaker"]}「{wanted["line"]}」，实际{observed[0]}「{observed[1]}」。')
    need(Counter(thoughts) == Counter((t["mode"], t["speaker"], t["line"]) for t in script["thoughts"]),
         "分镜随片独白和后配计划的声主、原句、次数或方式与内部剧本心声分析不符。")
