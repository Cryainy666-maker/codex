"""The editor's local, one-row-per-episode view of a verified series-status report."""
import hashlib
import html
import os
import tempfile
from pathlib import Path


TITLES = {
    'ready_to_claim': '待配', 'in_progress': '配音中', 'needs_recording': '待配',
    'needs_review': '待复核', 'pending_cost': '待核费用', 'audio_ready_for_edit': '可剪',
    'no_narration': '无需后配', 'single_silent_shot': '整集一镜无词（已复核）', 'needs_authorization': '待全剧授权',
    'source_changed': '台本待核', 'check_audio': '录音待核', 'generated_with_video': '随视频生成',
}
STYLES = """
:root{color-scheme:light;font:16px/1.6 "Source Sans 3","Microsoft YaHei",sans-serif;color:#202b29;background:#f4f5f1}
*{box-sizing:border-box}body{max-width:76rem;margin:0 auto;padding:3rem 4vw}h1{margin:0;font-size:2rem}
p{margin:.35rem 0 1.4rem;color:#4b5753}.scroll{overflow-x:auto;border:1px solid #ced5ce;border-radius:.55rem}
table{background:white;width:100%;border-collapse:collapse;text-align:left}th,td{padding:.65rem 1rem;vertical-align:top;border-bottom:1px solid #dae0d9}
thead{background:#e6ece6}tbody th,.state{white-space:nowrap}a{color:#07569b;text-underline-offset:.15em}
a:focus-visible,summary:focus-visible{outline:3px solid #245cba}details{max-width:44rem}summary{cursor:pointer;color:#334b43}
ul{margin:.35rem 0;padding-left:1.2rem}.ready{color:#126443;font-weight:bold}.pending{color:#86460a}
"""
def safe(value):
    return html.escape(str(value), quote=True)


def local_link(target, label):
    if isinstance(target, dict):
        target = target.get('path')
    if not target:
        return ''
    path = Path(target)
    if not path.is_absolute() or str(path).startswith(('\\\\','//')) or not path.exists():
        return ''
    return f'<a href="{safe(path.resolve().as_uri())}">{safe(label)}</a>'


def review_detail(row):
    text = row.get('text') or row.get('id') or '录音'
    reasons = []
    for issue in row.get('issues') or []:
        if not isinstance(issue, dict):
            reasons.append(str(issue))
            continue
        code = issue.get('code')
        if code == 'uncertain_transcription':
            for part in issue.get('parts', []):
                reasons.append(f"待复听 {part.get('heard','')}（{part.get('start','?')}–{part.get('end','?')} 秒）")
        elif code == 'words_differ':
            change = issue.get('expected', issue.get('original', ''))
            heard = issue.get('heard', issue.get('actual', ''))
            reasons.append(f'原词与转写有出入（{change} / {heard}）')
        else:
            reasons.append(str(issue.get('detail') or code or '待复查'))
    quality = row.get('quality_review') or {}
    if quality.get('verdict') == 'fail':
        reasons.append(quality.get('note') or '音质待处理')
    if not reasons:
        reasons.append('缺少可用录音' if not row.get('wav') else '待复听或确认音质')
    label = (str(row['segment'])+' 段 · ') if row.get('segment') else ''
    target = local_link(row.get('mp3') or row.get('wav'), '试听')
    return f'<li>{safe(label+text)}　{target}<br>{safe("；".join(reasons))}</li>'


def render_overview(state, result):
    lines = []
    fees = []
    for row in result.get('episodes', []):
        status = row['narration']
        label = TITLES.get(status, status)
        links = [local_link(row.get('folder'),'本集文件夹'), local_link(row.get('cue_sheet'),'本集台本'),
                 local_link(row.get('receipt') or row.get('pending_receipt'),'剪辑对照')]
        issues = row.get('issues') or []
        details = safe(row.get('issue') or '')
        if issues:
            contents = ''.join(review_detail(item) for item in issues)
            details += f'<details><summary>{len(issues)} 条待处理</summary><ul>{contents}</ul></details>'
        seconds = row.get('seconds')
        duration = f'{seconds:.2f} 秒' if isinstance(seconds, (float,int)) and seconds > 0 else '—'
        css = 'ready' if status == 'audio_ready_for_edit' else 'pending' if details else ''
        cost, pending = row.get('actual_millicredits'), row.get('pending_cost_count')
        if type(cost) is int or type(pending) is int:
            charge = f'{cost / 1000:g} 积分' if type(cost) is int else '实扣待核'
            if type(pending) is int and pending > 0:
                charge += f'，{pending} 笔待核'
            fees.append(f'第 {safe(row["episode"])} 集 {charge}')
        lines.append(f'<tr><th scope="row">第 {safe(row["episode"])} 集</th><td class="state {css}">{safe(label)}</td>'
                     f'<td>{duration}</td><td>{"　".join(x for x in links if x) or "—"}</td><td>{details or "—"}</td></tr>')
    title = '分集配音交剪表'
    summary = str(state.get('project_id', ''))
    if result.get('paused'):
        summary += ' · 项目已暂停'
    if result.get('status') == 'NO_FROZEN_SCRIPT_MASTER':
        summary += ' · 等待全剧台本定稿'
    budget = result.get('budget_millicredits')
    if type(budget) is int:
        fees.insert(0,f'全剧授权上限 {budget / 1000:g} 积分')
    billing = ('<details><summary>查看授权和各集已回传的费用</summary><ul>'+
               ''.join(f'<li>{entry}</li>' for entry in fees)+'</ul></details>') if fees else ''
    master = local_link(result.get('readable_script'), '打开全剧台本')
    return (f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>{STYLES}</style><main><h1>{title}</h1><p>{safe(summary)}　{master}</p>'
            '<div class="scroll"><table><thead><tr><th>集数</th><th>声音进度</th><th>实测时长</th>'
            '<th>本集材料</th><th>需要处理</th></tr></thead><tbody>'+''.join(lines)+'</tbody></table></div>'+billing+'</main></html>\n')


def write_overview(state, result, path):
    out = Path(path).resolve()
    if out.suffix.lower() != '.html':
        raise ValueError('SERIES_OVERVIEW_HTML_REQUIRED')
    project_key = hashlib.sha256(str(Path(state['project_root']).resolve()).encode()).hexdigest()
    prefix = f'<!-- series-overview {project_key} '
    def header(body):
        return f'{prefix}{hashlib.sha256(body).hexdigest()} -->'.encode()
    body = render_overview(state, result).encode('utf-8')
    payload = header(body) + b'\n' + body
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with out.open('xb') as stream:
            stream.write(payload)
        return str(out)
    except FileExistsError:
        previous = out.read_bytes()
        marker, _, old_body = previous.partition(b'\n')
        if marker != header(old_body):
            raise ValueError('SERIES_OVERVIEW_WOULD_OVERWRITE_OTHER_FILE')
        if payload != previous:
            with tempfile.NamedTemporaryFile(dir=out.parent,delete=False) as stream:
                temp = Path(stream.name)
                stream.write(payload)
            try:
                os.replace(temp, out)
            finally:
                temp.unlink(missing_ok=True)
    return str(out)
