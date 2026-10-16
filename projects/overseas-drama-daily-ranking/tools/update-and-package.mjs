// update-and-package.mjs —— 一条命令完成"更新数据 → 补原片链接 → 重新打包"
// 用法：node tools/update-and-package.mjs [--date YYYY-MM-DD] [--port 5196] [--skip-fetch] [--skip-links]
// 说明：
//  - 抓取走本机服务的 POST /api/manju/fetch（与页面"读取"按钮同一条路径，含冷却与校验）
//  - 补链接走 scripts/manju-links.mjs 的 discover（逐平台，身份不符一律留空，带审计）
//  - 打包走 tools/build-release-package.mjs（含打包后自检）
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { execFileSync, spawn } from 'node:child_process';

const ROOT = path.resolve('D:/ai/workbuddy/开发/海外短剧每日榜单');
const SRC = path.join(ROOT, 'website');
const NODE = 'C:/Users/JT/.workbuddy/binaries/node/versions/24.22.0/node-v24.22.0-win-x64/node.exe';
const DB = path.join(ROOT, 'runtime-data', 'dramapulse.sqlite');
const arg = (n, d = null) => { const i = process.argv.indexOf('--' + n); return i >= 0 ? process.argv[i + 1] : d; };
const flag = n => process.argv.includes('--' + n);
const PORT = Number(arg('port', 5196));
const LINKS_DIR = path.join(ROOT, '原片链接核验');
const PLATFORMS = ['dramabox', 'shortmax', 'netshort', 'reelshort', 'goodshort', 'dramawave', 'freereels'];
const run = (args, cwd = SRC) => execFileSync(NODE, args, { cwd, stdio: 'pipe', encoding: 'utf8' });
const log = (...a) => console.log(...a);
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function api(pathname, body) {
  const res = await fetch(`http://127.0.0.1:${PORT}${pathname}`, body === undefined
    ? {}
    : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const text = await res.text();
  let json = null; try { json = JSON.parse(text); } catch { }
  return { status: res.status, json, text };
}
async function up(ms = 500) { for (let i = 0; i < 40; i++) { try { const r = await api('/api/runtime/health'); if (r.status === 200) return true; } catch { } await sleep(ms); } return false; }

// 0) 确保有一个可用实例（已在跑就复用，否则自己起一个，结束再关）
let own = null;
let health = null; try { health = await api('/api/runtime/health'); } catch { }
if (!(health && health.status === 200)) {
  log(`[0] 未检测到运行中的实例，启动一个（端口 ${PORT}，数据目录 runtime-data）`);
  own = spawn(NODE, ['scripts/local-server.mjs'], {
    cwd: SRC, stdio: 'ignore',
    env: { ...process.env, DRAMAPULSE_PORT: String(PORT), DRAMAPULSE_DATA_DIR: path.join(ROOT, 'runtime-data') }
  });
  if (!await up()) { own.kill(); throw new Error('本机服务启动失败'); }
} else log('[0] 复用已在运行的实例');

const report = { started_at: new Date().toISOString(), date: arg('date'), fetched: [], link_runs: [], totals: {}, package: null };
const before = run(['scripts/manju-links.mjs', 'status', '--input', path.join(LINKS_DIR, '冻结输入_榜单行_20261015.json'), '--db', DB]);
log('[1] 更新前状态：', before.trim().split('\n')[0]);

// 1) 抓取当日 8 榜前五
const ov = (await api('/api/manju/overview')).json;
const date = arg('date') || ov?.today;
report.date = date;
if (!flag('skip-fetch')) {
  log(`[2] 抓取 ${date} 的 8 个榜前五（逐榜，含冷却与来源校验）`);
  for (const b of ov.boards) {
    try {
      const r = await api('/api/manju/fetch', { board_id: b.id, date });
      const ok = r.status === 200 && r.json?.ok;
      const rows = ok ? (r.json.snapshot?.rows?.length ?? 0) : 0;
      report.fetched.push({ board: b.id, status: r.status, ok: !!ok, rows, detail: ok ? null : (r.json?.detail || r.text.slice(0, 120)) });
      log(`    ${b.name.padEnd(10)} ${ok ? '成功 ' + rows + ' 条' : '未成功：' + (r.json?.detail || r.status)}`);
    } catch (e) { report.fetched.push({ board: b.id, error: String(e.message).slice(0, 120) }); log(`    ${b.name} 异常：${String(e.message).slice(0, 80)}`); }
    await sleep(1200);
  }
} else log('[2] 跳过抓取（--skip-fetch）');

// 2) 导出该日期的冻结输入（供链接核验使用）
const stamp = date.replace(/-/g, '');
const inputFile = path.join(LINKS_DIR, `冻结输入_榜单行_${stamp}.json`);
{
  const script = `
const {DatabaseSync}=require('node:sqlite');const fs=require('fs');
const db=new DatabaseSync(${JSON.stringify(DB)},{readOnly:true});
const combos=db.prepare("SELECT json_extract(value,'$.board_id') b, json_extract(value,'$.source_date') d FROM ranking_state WHERE key LIKE 'manju5:snapshot:%' AND json_extract(value,'$.source_date')=? GROUP BY b,d ORDER BY b,d").all(${JSON.stringify(date)});
const out={generated_at:new Date().toISOString(),source_db:'runtime-data/dramapulse.sqlite',note:'冻结输入：每榜取最新快照',boards:[]};
let total=0;
for(const c of combos){
  const row=db.prepare("SELECT key,value FROM ranking_state WHERE key LIKE 'manju5:snapshot:'||?||':'||?||':%' ORDER BY json_extract(value,'$.captured_at') DESC LIMIT 1").get(c.b,c.d);
  const s=JSON.parse(row.value);
  const rows=s.rows.map((r,i)=>({rank:i+1,manju_row_id:r.id,original_title:r.original_title,language_code:r.language_code||null,delta:r.delta,total:r.total,entry_url:null}));
  total+=rows.length;
  out.boards.push({board_id:c.b,source_date:c.d,snapshot_id:s.id,captured_at:s.captured_at,integrity_sha256:s.integrity_sha256,rows});
}
out.total_rows=total;
fs.writeFileSync(${JSON.stringify(inputFile)},JSON.stringify(out,null,2));
console.log('exported',total,'rows /',out.boards.length,'boards');
`;
  fs.writeFileSync(path.join(ROOT, 'tools', '_export_input.cjs'), script, 'utf8');
  const exported = run([path.join(ROOT, 'tools', '_export_input.cjs')], ROOT).trim();
  log('[3] 导出冻结输入：', exported);
  const m = exported.match(/exported\s+(\d+)\s+rows/);
  const rowsExported = m ? Number(m[1]) : 0;
  if (rowsExported === 0) {
    log('[!] 该日期没有任何快照（来源尚未发布或抓取失败）→ 快停：不补链接、不重新打包，保留现有发布包');
    if (own) own.kill();
    report.aborted = { reason: 'no_snapshot_for_date', date, fetched: report.fetched };
    report.finished_at = new Date().toISOString();
    fs.writeFileSync(path.join(ROOT, '发布版', `更新记录_${stamp}_中止_${Date.now()}.json`), JSON.stringify(report, null, 2), 'utf8');
    process.exit(2);
  }
}

// 3) 逐平台补齐原片链接（只处理缺身份映射的行；身份不符留空）
if (!flag('skip-links')) {
  log('[4] 逐平台补齐原片链接（身份断言不过一律留空）');
  for (const p of PLATFORMS) {
    try {
      const out = run(['scripts/manju-links.mjs', 'discover', '--platform', p, '--input', inputFile, '--db', DB, '--read-write']);
      const line = out.trim().split('\n').find(l => l.startsWith('discover')) || out.trim().split('\n')[0] || '';
      report.link_runs.push({ platform: p, summary: line });
      log('    ' + line);
    } catch (e) { report.link_runs.push({ platform: p, error: String(e.message).slice(0, 160) }); log(`    ${p} 异常：${String(e.message).slice(0, 100)}`); }
  }
} else log('[4] 跳过链接补齐（--skip-links）');

// 4) 更新后状态
{
  const after = run(['scripts/manju-links.mjs', 'status', '--input', inputFile, '--db', DB]);
  const m = after.match(/integrated\s+(\d+)\/(\d+)/);
  report.totals = { integrated: m ? Number(m[1]) : null, rows: m ? Number(m[2]) : null, status_line: after.trim().split('\n')[0] };
  log('[5] 更新后状态：', report.totals.status_line);
}

// 5) 重新打包 + 自检 + 哈希
{
  log('[6] 重新打包（含打包后自检）');
  const out = run([path.join(ROOT, 'tools', 'build-release-package.mjs')], ROOT);
  const zipLine = out.split('\n').find(l => l.startsWith('zip：')) || '';
  const shaLine = out.split('\n').find(l => l.startsWith('zip sha256：')) || '';
  const zipPath = zipLine.replace('zip：', '').replace(/\s+\d.*$/, '').trim();
  report.package = { path: zipPath, sha256: shaLine.replace('zip sha256：', '').trim(), log_tail: out.trim().split('\n').slice(-4) };
  log('    ' + zipLine.trim());
  log('    ' + shaLine.trim());
}

if (own) { own.kill(); log('[7] 已关闭本次自启的实例'); }
report.finished_at = new Date().toISOString();
const reportFile = path.join(ROOT, '发布版', `更新记录_${stamp}_${Date.now()}.json`);
fs.writeFileSync(reportFile, JSON.stringify(report, null, 2), 'utf8');
log('[8] 更新记录：', reportFile);
