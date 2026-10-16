// update-data-and-links.mjs —— 接收方自助更新（在部署包内运行）
// 做三件事：①抓当天 8 榜前五 ②自动补齐新上榜作品的原片入口（身份断言不过一律留空）③汇报
// 不需要联网安装任何依赖；需要本机能访问漫剧有数与各平台的公开页面。
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const PKG = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const DB = path.join(PKG, 'data', 'dramapulse.sqlite');
const PORT = Number(process.env.DRAMAPULSE_PORT || 5180);
const arg = n => { const i = process.argv.indexOf('--' + n); return i >= 0 ? process.argv[i + 1] : null; };
const flag = n => process.argv.includes('--' + n);
const PLATFORMS = ['dramabox', 'shortmax', 'netshort', 'reelshort', 'goodshort', 'dramawave', 'freereels'];
const sleep = ms => new Promise(r => setTimeout(r, ms));
const log = (...a) => console.log(...a);
const nodeExe = process.execPath;

async function api(pathname, body) {
  const res = await fetch(`http://127.0.0.1:${PORT}${pathname}`, body === undefined
    ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const text = await res.text();
  let json = null; try { json = JSON.parse(text); } catch { }
  return { status: res.status, json, text };
}
async function healthy(ms = 400) {
  for (let i = 0; i < 30; i++) { try { const r = await api('/api/runtime/health'); if (r.status === 200) return true; } catch { } await sleep(ms); }
  return false;
}
function runCli(args) { return new Promise(resolve => {
  const p = spawn(nodeExe, [path.join(PKG, 'scripts', 'manju-links.mjs'), ...args], { cwd: PKG });
  let out = ''; p.stdout.on('data', d => out += d); p.stderr.on('data', d => out += d);
  p.on('close', code => resolve({ code, out }));
}); }

log('=======================================================');
log('  DramaPulse 数据与原片链接 自助更新');
log('=======================================================');

// 0) 服务：在跑就复用，否则临时起一个
let own = null;
if (!await healthy(300)) {
  log('[0] 本机服务未运行，临时启动一个（结束时自动关闭）');
  own = spawn(nodeExe, [path.join(PKG, 'scripts', 'local-server.mjs')], {
    cwd: PKG, stdio: 'ignore',
    env: { ...process.env, DRAMAPULSE_PORT: String(PORT), DRAMAPULSE_DATA_DIR: path.join(PKG, 'data') }
  });
  if (!await healthy()) { own.kill(); log('[×] 本机服务启动失败，请先双击 START_HERE.cmd 确认能打开网站'); process.exit(1); }
} else log('[0] 复用正在运行的本机服务');

const report = { at: new Date().toISOString(), date: null, fetched: [], link_runs: [], totals: null };
const ov = (await api('/api/manju/overview')).json;
const date = arg('date') || ov?.today;
report.date = date;
log(`[1] 目标日期：${date}（纽约自然日）${arg('date') ? '（手动指定）' : ''}`);

// 1) 抓当天榜
if (flag('skip-fetch')) log('[2] 跳过抓取（--skip-fetch），只用库里已有快照补链接');
else {
  log('[2] 抓取当天 8 个榜前五（逐榜，源端有冷却，请耐心等待）');
  for (const b of ov.boards) {
    try {
      const r = await api('/api/manju/fetch', { board_id: b.id, date });
      const ok = r.status === 200 && r.json?.ok;
      const n = ok ? (r.json.snapshot?.rows?.length ?? 0) : 0;
      report.fetched.push({ board: b.id, ok: !!ok, rows: n, detail: ok ? null : (r.json?.detail || r.text.slice(0, 100)) });
      log(`    ${b.name.padEnd(10)} ${ok ? '成功 ' + n + ' 条' : '未成功：' + (r.json?.detail || r.status)}`);
    } catch (e) { report.fetched.push({ board: b.id, error: String(e.message).slice(0, 100) }); log(`    ${b.name} 异常`); }
    await sleep(1200);
  }
}

// 2) 导出冻结输入（从本包数据里取该日最新快照）
const inputFile = path.join(PKG, 'data', `_update_input_${date.replace(/-/g, '')}.json`);
{
  const { DatabaseSync } = await import('node:sqlite');
  const db = new DatabaseSync(DB, { readOnly: true });
  const combos = db.prepare("SELECT json_extract(value,'$.board_id') b, json_extract(value,'$.source_date') d FROM ranking_state WHERE key LIKE 'manju5:snapshot:%' AND json_extract(value,'$.source_date')=? GROUP BY b,d ORDER BY b,d").all(date);
  const out = { generated_at: new Date().toISOString(), source_db: 'data/dramapulse.sqlite', boards: [] };
  let total = 0;
  for (const c of combos) {
    const row = db.prepare("SELECT value FROM ranking_state WHERE key LIKE 'manju5:snapshot:'||?||':'||?||':%' ORDER BY json_extract(value,'$.captured_at') DESC LIMIT 1").get(c.b, c.d);
    const s = JSON.parse(row.value);
    const rows = s.rows.map((r, i) => ({ rank: i + 1, manju_row_id: r.id, original_title: r.original_title, language_code: r.language_code || null, delta: r.delta, total: r.total, entry_url: null }));
    total += rows.length;
    out.boards.push({ board_id: c.b, source_date: c.d, snapshot_id: s.id, captured_at: s.captured_at, integrity_sha256: s.integrity_sha256, rows });
  }
  out.total_rows = total;
  db.close();
  fs.writeFileSync(inputFile, JSON.stringify(out, null, 2), 'utf8');
  log(`[3] 本日已保存快照：${out.boards.length} 个榜 / ${total} 条`);
  if (total === 0) {
    log('[!] 今天还没有抓到此日期的榜（源端通常在北京时间晚上才发布当日榜）→ 稍后再试，未改动任何数据');
    if (own) own.kill();
    process.exit(2);
  }
}

// 3) 逐平台补齐原片入口
log('[4] 自动补齐新上榜作品的原片入口（核对作品身份与首集页，核不过的一律留空）');
for (const p of PLATFORMS) {
  const { out } = await runCli(['discover', '--platform', p, '--input', inputFile, '--db', DB, '--read-write']);
  const line = out.split('\n').find(l => l.startsWith('discover')) || '(无输出)';
  report.link_runs.push({ platform: p, summary: line });
  log('    ' + line);
}

// 4) 汇总
const { out: statusOut } = await runCli(['status', '--input', inputFile, '--db', DB]);
report.totals = statusOut.trim().split('\n')[0];
log('[5] ' + report.totals);
{
  const { DatabaseSync } = await import('node:sqlite');
  const db = new DatabaseSync(DB, { readOnly: true });
  const perBoard = db.prepare("SELECT json_extract(value,'$.board_id') b, COUNT(*) c FROM ranking_state WHERE key LIKE 'manju5:snapshot:%' AND json_extract(value,'$.source_date')=? GROUP BY b").all(date);
  const ids = db.prepare("SELECT COUNT(*) c FROM ranking_state WHERE key LIKE 'manju5:identity:%'").get().c;
  db.close();
  report.boards_saved = perBoard; report.identity_total = ids;
}
const recFile = path.join(PKG, 'data', `更新记录_${date.replace(/-/g, '')}.json`);
fs.writeFileSync(recFile, JSON.stringify(report, null, 2), 'utf8');

log('-------------------------------------------------------');
log(`完成。共 ${report.fetched.filter(f => f.ok).length}/8 榜抓取成功；身份映射累计 ${report.identity_total} 条。`);
log(`提示：新上榜但未通过身份核对的作品会显示“待核”并保持空白（这是有意设计，不猜不补）。`);
log(`TikTok 榜因无公开可核来源，始终留空。`);
log(`回到浏览器刷新 http://127.0.0.1:${PORT} 即可看到最新榜单与原片入口。`);
log(`记录文件：data/更新记录_${date.replace(/-/g, '')}.json`);
if (own) { own.kill(); log('（临时启动的服务已关闭）'); }
