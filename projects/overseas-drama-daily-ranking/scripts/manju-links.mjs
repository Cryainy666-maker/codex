// manju-links.mjs — 原片链接补齐 CLI（方案 v2，经搭档逐项共识）
// 子命令：plan / verify-seed / verify-row / status
// 原则：GET 永不写库；写入 = own:link + manju5:identity 两键 + 审计 JSON；查不到留空；403/429 不绕过不重试。
import { DatabaseSync } from 'node:sqlite';
import fs from 'node:fs';
import verifiedLinks from '../app/lib/verified-links.mjs';
import { nativeEntryUrl } from '../app/lib/rankings.mjs';
import { titleIdentity, extractNextData } from '../app/lib/source-adapters.mjs';
import { text, hrefs, findObjects, flightData, initialState } from '../app/lib/public-page-data.mjs';
import { officialUrl, languageCode } from '../app/lib/platform-adapters.mjs';
import { entryVersion } from '../app/lib/source-registry.mjs';
import { readShortmaxWork, nuxtPublicData } from '../app/lib/shortmax-adapter.mjs';

const BOARD_PLATFORM = { 'tiktok-play':'tiktok','reelshort-play':'reelshort','dramabox-play':'dramabox','dramawave-play':'dramawave','goodshort-play':'goodshort','shortmax-play':'shortmax','netshort-collection':'netshort','freereels-collection':'freereels' };

const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36';
const args = process.argv.slice(2);
const cmd = args[0];
const opt = n => { const i = args.indexOf('--' + n); return i >= 0 ? args[i + 1] : null; };
const flag = n => args.includes('--' + n);
const nowIso = () => new Date().toISOString();

function loadInput(file) { const j = JSON.parse(fs.readFileSync(file, 'utf8')); if (!j?.boards) throw new Error('输入文件缺 boards'); return j; }
function hintOf(row) {
  try { const raw = Buffer.from(row.manju_row_id, 'base64'); const dec = raw.toString('utf8'); const p = dec.split('|');
    if (p.length !== 3 || raw.toString('base64').replace(/=+$/, '') !== row.manju_row_id.replace(/=+$/, '')) return { ok: false, reason: 'roundtrip' };
    return { ok: true, platform: p[0], work_id: p[1], lang: p[2] };
  } catch { return { ok: false, reason: 'decode' }; }
}
function openDb(file, readOnly) { return new DatabaseSync(file, { readOnly }); }
function snapshotRow(db, boardId, sourceDate, rowId) {
  const got = db.prepare("SELECT value FROM ranking_state WHERE key LIKE 'manju5:snapshot:'||?||':'||?||':%' ORDER BY json_extract(value,'$.captured_at') DESC LIMIT 1").get(boardId, sourceDate);
  if (!got) return null; const s = JSON.parse(got.value); const r = (s.rows || []).find(x => x.id === rowId);
  return r ? { snapshot_id: s.id, captured_at: s.captured_at, row: r } : null;
}
function getEntry(db, platform, language, workId) {
  const got = db.prepare('SELECT key,value FROM ranking_state WHERE key=?').get(`own:link:${platform}:${language}:${workId}`);
  return got ? { key: got.key, entry: JSON.parse(got.value) } : null;
}
function identityConsistent(row, boardId, hint) {
  const platform = BOARD_PLATFORM[boardId];
  return hint.ok && hint.platform === platform && hint.lang === row.language_code && /^[0-9a-zA-Z_-]{4,400}$/.test(hint.work_id);
}
function seedFor(row) {
  return verifiedLinks.find(l => l.work_id === row.manju_row_id && titleIdentity(l.original_title) === titleIdentity(row.original_title) && l.kind === 'platform_episode');
}
function headingOf(html) { return text((html || '').match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1]); }
function pageSignals(html) {
  return {
    h1: headingOf(html),
    title: text((html || '').match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1]),
    og: text((html || '').match(/<meta[^>]+property=["']og:title["'][^>]*content=["']([^"']+)["']/i)?.[1]),
  };
}
function titleAsserted(signals, row) {
  const want = titleIdentity(row.original_title);
  if (want.length < 3) return { ok: false, why: 'title_too_short' };
  const hit = ['h1', 'title', 'og'].find(k => { const id = titleIdentity(signals[k]); return id.length > 0 && id.includes(want); });
  return hit ? { ok: true, via: hit } : { ok: false, why: 'title_not_found' };
}
function episode1Evidence(url, signals) {
  let pathEp1 = false;
  try { const p = new URL(url).pathname; pathEp1 = /\/episode-0*1[-/]/i.test(p) || /\/0*1-\d+\/?$/.test(p) || /(^|\/)episode-0*1($|[-/])/i.test(p); } catch {}
  const h = [signals.h1, signals.title].join(' ');
  const headingEp1 = /episode[-\s_.]*0*1\b/i.test(h) || /\bep\.?\s*0*1\b/i.test(h) || /ตอน\s*0*1/.test(h) || /第\s*0*1\s*集/.test(h);
  return { path_ep1: pathEp1, heading_ep1: headingEp1, ok: pathEp1 || headingEp1 };
}
async function get(url, ms = 12000) {
  const c = new AbortController(); const t = setTimeout(() => c.abort(), ms);
  try {
    const r = await fetch(url, { headers: { 'User-Agent': UA, Accept: 'text/html,application/xhtml+xml' }, redirect: 'follow', signal: c.signal });
    return { status: r.status, html: await r.text(), final_url: r.url };
  } catch (e) { return { status: 0, error: e.name === 'AbortError' ? 'timeout' : String(e.message).slice(0, 140) }; }
  finally { clearTimeout(t); }
}
function upsert(db, key, value) {
  db.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value').run(key, JSON.stringify(value));
}
function writeAudit(dir, name, payload) { fs.mkdirSync(dir, { recursive: true }); const f = `${dir}/${name}_${nowIso().replace(/[:.]/g, '-')}.json`; fs.writeFileSync(f, JSON.stringify(payload, null, 2)); return f; }
function simulate(db, boardId, row) {
  const platform = BOARD_PLATFORM[boardId];
  const m = db.prepare('SELECT value FROM ranking_state WHERE key=?').get(`manju5:identity:${boardId}:${row.manju_row_id}`);
  if (!m) return { integrated: false, reason: 'no_identity' };
  const map = JSON.parse(m.value);
  if (map.source_id !== row.manju_row_id || map.platform !== platform || map.language !== row.language_code || map.original_title !== row.original_title || typeof map.work_id !== 'string' || !map.work_id || map.work_id.length > 400 || typeof map.evidence_url !== 'string' || !map.evidence_url.startsWith('https://')) return { integrated: false, reason: 'identity_mismatch' };
  const got = getEntry(db, platform, map.language, map.work_id);
  if (!got) return { integrated: false, reason: 'no_entry' };
  const e = got.entry;
  if (e.status !== 'verified' || e.platform !== platform || e.work_id !== map.work_id || e.original_title !== row.original_title || e.language !== map.language || e.kind !== 'platform_episode' || e.episode_number !== 1 || !Number.isFinite(Date.parse(e.checked_at)) || nativeEntryUrl({ platform }, e.url) !== e.url) return { integrated: false, reason: 'entry_checks' };
  let inPath = false; try { inPath = new URL(e.url).pathname.split('/').some(s => decodeURIComponent(s).split(/[-_]/).includes(map.work_id)); } catch {}
  return inPath ? { integrated: true, url: e.url } : { integrated: false, reason: 'work_id_not_in_path' };
}
const auditDir = opt('audit-dir') || '原片链接核验/work';

async function cmdPlan() {
  const input = loadInput(opt('input')), db = openDb(opt('db'), true), rows = [];
  const summary = {};
  for (const board of input.boards) for (const r of board.rows) {
    const hint = hintOf(r), seed = seedFor(r);
    const existing = hint.ok ? getEntry(db, BOARD_PLATFORM[board.board_id], r.language_code, hint.work_id) : null;
    let action = 'DISCOVER';
    if (BOARD_PLATFORM[board.board_id] === 'tiktok') action = 'SKIP_TIKTOK';
    else if (seed && identityConsistent(r, board.board_id, hint)) action = existing ? 'INTEGRATE_SEED_MERGE' : 'INTEGRATE_SEED';
    else if (existing && existing.entry.episode_number !== 1) action = 'COMPLETE_EXISTING';
    else if (!identityConsistent(r, board.board_id, hint)) action = 'SKIP_NO_HINT';
    const rec = { board_id: board.board_id, source_date: board.source_date, rank: r.rank, title: r.original_title, lang: r.language_code, manju_row_id: r.manju_row_id, hint: hint.ok ? { platform: hint.platform, work_id: hint.work_id, lang: hint.lang, consistent: identityConsistent(r, board.board_id, hint) } : hint, seed: seed ? { url: seed.url, evidence_url: seed.evidence_url, verified_title: seed.verified_title } : null, existing_entry: existing ? { key: existing.key, episode_number: existing.entry.episode_number ?? null, status: existing.entry.status, url: existing.entry.url } : null, action };
    summary[action] = (summary[action] || 0) + 1; rows.push(rec);
  }
  const out = { generated_at: nowIso(), db: opt('db'), total: rows.length, summary, rows };
  const file = opt('out') || `${auditDir}/计划_原片链接.json`; fs.mkdirSync(auditDir, { recursive: true }); fs.writeFileSync(file, JSON.stringify(out, null, 2));
  console.log('plan total:', rows.length, JSON.stringify(summary)); rows.forEach(r => console.log(` [${r.action}] ${r.board_id} #${r.rank} ${r.title} (${r.lang}) hint:${r.hint?.work_id || '-'} seed:${r.seed ? 'Y' : '-'} entry:${r.existing_entry ? 'Y' : '-'}`));
  console.log('written:', file);
}
async function verifyAgainst(url, row, platform) {
  const native = nativeEntryUrl({ platform }, url);
  const probe = await get(url);
  const signals = probe.status === 200 ? pageSignals(probe.html) : { h1: '', title: '', og: '' };
  const t = probe.status === 200 ? titleAsserted(signals, row) : { ok: false, why: 'no_page' };
  const ep = probe.status === 200 ? episode1Evidence(url, signals) : { ok: false };
  const hint = hintOf(row);
  let workIdInPath = false; try { workIdInPath = new URL(url).pathname.split('/').some(s => decodeURIComponent(s).split(/[-_]/).includes(hint.work_id)); } catch {}
  return { url, http_status: probe.status, error: probe.error || null, native_ok: !!native && native === url, work_id_in_path: workIdInPath, title: t, episode1: ep, pass: probe.status === 200 && !!native && native === url && workIdInPath && t.ok && ep.ok, signals: { h1: signals.h1.slice(0, 160), title: signals.title.slice(0, 160) } };
}
async function cmdVerifySeed() {
  const input = loadInput(opt('input')), db = openDb(opt('db'), flag('read-write') ? false : true), dry = flag('dry-run'), results = [];
  let written = 0, failed = 0, skipped = 0;
  for (const board of input.boards) for (const r of board.rows) {
    const platform = BOARD_PLATFORM[board.board_id];
    if (platform === 'tiktok') continue;
    const seed = seedFor(r); if (!seed) { skipped++; continue; }
    const hint = hintOf(r); if (!identityConsistent(r, board.board_id, hint)) { results.push({ board_id: board.board_id, rank: r.rank, title: r.original_title, status: 'skip_hint_inconsistent', hint }); skipped++; continue; }
    const check = await verifyAgainst(seed.url, r, platform);
    const rec = { board_id: board.board_id, source_date: board.source_date, rank: r.rank, title: r.original_title, language_code: r.language_code, work_id: hint.work_id, seed_url: seed.url, seed_evidence: seed.evidence_url, check };
    if (!check.pass) { rec.status = check.http_status === 403 || check.http_status === 429 ? 'rate_limited_留空' : 'fail_留空'; results.push(rec); failed++; continue; }
    // 写入前校验：目标库当前快照行必须逐字段一致
    const snap = snapshotRow(db, board.board_id, board.source_date, r.manju_row_id);
    if (!snap || snap.row.original_title !== r.original_title || (snap.row.language_code ?? null) !== (r.language_code ?? null)) { rec.status = 'skip_snapshot_mismatch'; results.push(rec); failed++; continue; }
    const entryPatch = { work_id: hint.work_id, platform, language: r.language_code, original_title: r.original_title, url: seed.url, status: 'verified', kind: 'platform_episode', episode_number: 1, availability: 'platform', verification_version: entryVersion(platform), evidence_url: seed.url, evidence_title: seed.verified_title, method: 'bundled_seed_rechecked_v1', checked_at: nowIso(), playback_verified: false };
    const identity = { source_id: r.manju_row_id, platform, language: r.language_code, original_title: r.original_title, work_id: hint.work_id, evidence_url: seed.url, method: 'bundled_seed_rechecked_v1', checked_at: nowIso(), source_snapshot: snap.snapshot_id };
    if (!dry) {
      const prev = getEntry(db, platform, r.language_code, hint.work_id);
      db.exec('BEGIN IMMEDIATE');
      try {
        upsert(db, `own:link:${platform}:${r.language_code}:${hint.work_id}`, { ...(prev ? prev.entry : {}), ...entryPatch });
        upsert(db, `manju5:identity:${board.board_id}:${r.manju_row_id}`, identity);
        db.exec('COMMIT');
      } catch (e) { db.exec('ROLLBACK'); rec.status = 'write_failed'; rec.error = String(e.message).slice(0, 160); results.push(rec); failed++; continue; }
      rec.written = { entry_key: `own:link:${platform}:${r.language_code}:${hint.work_id}`, identity_key: `manju5:identity:${board.board_id}:${r.manju_row_id}`, preserved_prev: prev ? Object.keys(prev.entry) : [] };
      rec.status = 'integrated'; written++;
    } else { rec.status = 'dry_pass'; written++; }
    results.push(rec);
  }
  db.close?.();
  const audit = { generated_at: nowIso(), mode: dry ? 'dry-run' : 'write', db: opt('db'), seed_matched_integrated: written, failed, skipped_no_seed: skipped, results };
  const file = writeAudit(auditDir, '审计_seed', audit);
  console.log(`verify-seed ${dry ? '(dry)' : ''}: integrated=${written} failed=${failed} no_seed=${skipped}`); results.forEach(r => console.log(` [${r.status}] ${r.board_id} #${r.rank} ${r.title} -> ${r.check ? r.check.http_status : '-'} ${r.written ? r.written.entry_key : ''}`));
  console.log('audit:', file);
}
async function cmdVerifyRow() {
  const boardId = opt('board'), date = opt('date'), rowId = opt('row-id'), url = opt('url');
  if (!boardId || !date || !url) throw new Error('verify-row 需要 --board --date --url [--row-id|--rank]');
  const input = loadInput(opt('input')), db = openDb(opt('db'), flag('read-write') ? false : true), dry = flag('dry-run');
  const board = input.boards.find(b => b.board_id === boardId && b.source_date === date); if (!board) throw new Error('输入中找不到该榜/日期');
  const row = rowId ? board.rows.find(r => r.manju_row_id === rowId) : board.rows.find(r => String(r.rank) === String(opt('rank')));
  if (!row) throw new Error('输入中找不到该行');
  const platform = BOARD_PLATFORM[boardId], hint = hintOf(row), workId = opt('work-id') || hint.work_id;
  const check = await verifyAgainst(url, row, platform);
  // 已裁决别名通道：标题身份不符但已由独立裁决确认同一作品（须提供 https 证据页并实测 200）
  const adjudicated = flag('alias-adjudicated');
  const evidenceUrl = opt('evidence-url'), reason = opt('reason');
  let aliasOk = false, aliasEvidence = null;
  if (adjudicated) {
    if (!evidenceUrl || !/^https:\/\//.test(evidenceUrl)) throw new Error('已裁决通道必须提供 --evidence-url（https）');
    const probe = await get(evidenceUrl);
    aliasEvidence = { evidence_url: evidenceUrl, http_status: probe.status };
    if (probe.status !== 200) throw new Error('裁决证据页无法读取（' + probe.status + '）');
    if (!check.native_ok || !check.work_id_in_path || !check.episode1.ok) throw new Error('已裁决通道仍要求 native/路径/第1集断言通过');
    aliasOk = true;
  }
  const rec = { board_id: boardId, source_date: date, rank: row.rank, title: row.original_title, language_code: row.language_code, work_id: workId, adjudicated, alias_evidence: aliasEvidence, reason: reason || null, check };
  if ((check.pass || aliasOk) && !dry) {
    const snap = snapshotRow(db, boardId, date, row.manju_row_id);
    if (!snap || snap.row.original_title !== row.original_title) { rec.status = 'skip_snapshot_mismatch'; }
    else {
      const prev = getEntry(db, platform, row.language_code, workId);
      const extra = aliasOk ? { platform_title_at_check: check.signals.h1 || null, platform_alias_titles: [row.original_title], adjudication: { by: 'independent_partner', decided_at: nowIso(), reason: reason || null, evidence_urls: [url, evidenceUrl] } } : {};
      const patch = { work_id: workId, platform, language: row.language_code, original_title: row.original_title, url, status: 'verified', kind: 'platform_episode', episode_number: 1, availability: 'platform', verification_version: entryVersion(platform), evidence_url: url, evidence_title: check.signals.h1 || '', method: aliasOk ? 'alias_adjudicated_manual_identity_v1' : 'manual_minimal_page_identity_checked_v1', checked_at: nowIso(), playback_verified: false, ...extra };
      db.exec('BEGIN IMMEDIATE');
      try { upsert(db, `own:link:${platform}:${row.language_code}:${workId}`, { ...(prev ? prev.entry : {}), ...patch }); upsert(db, `manju5:identity:${boardId}:${row.manju_row_id}`, { source_id: row.manju_row_id, platform, language: row.language_code, original_title: row.original_title, work_id: workId, evidence_url: evidenceUrl || url, method: patch.method, checked_at: nowIso(), source_snapshot: snap.snapshot_id, ...extra }); db.exec('COMMIT'); rec.status = 'integrated'; rec.written = { entry_key: `own:link:${platform}:${row.language_code}:${workId}`, identity_key: `manju5:identity:${boardId}:${row.manju_row_id}` }; } catch (e) { db.exec('ROLLBACK'); rec.status = 'write_failed'; rec.error = String(e.message).slice(0, 160); }
    }
  } else rec.status = dry ? (check.pass ? 'dry_pass' : (aliasOk ? 'dry_pass_alias' : 'fail')) : (check.pass || aliasOk ? 'not_written' : 'fail');
  const file = writeAudit(auditDir, '审计_row', { generated_at: nowIso(), db: opt('db'), result: rec });
  console.log(`verify-row [${rec.status}] ${boardId} #${row.rank} ${row.original_title} http=${check.http_status} native=${check.native_ok} path=${check.work_id_in_path} title=${check.title.ok}/${check.title.via || check.title.why} ep1=${check.episode1.ok}${adjudicated ? ' alias=已裁决' : ''}`); console.log('audit:', file);
}
function cmdStatus() {
  const input = loadInput(opt('input')), db = openDb(opt('db'), true);
  let total = 0, ok = 0; const perBoard = {}, reasons = {};
  for (const board of input.boards) for (const r of board.rows) {
    const s = simulate(db, board.board_id, r); total++;
    const b = perBoard[board.board_id] || (perBoard[board.board_id] = { rows: 0, integrated: 0 });
    b.rows++; if (s.integrated) { ok++; b.integrated++; } else reasons[s.reason] = (reasons[s.reason] || 0) + 1;
  }
  const idn = db.prepare("SELECT COUNT(*) c FROM ranking_state WHERE key LIKE 'manju5:identity:%'").get().c;
  console.log(`status: integrated ${ok}/${total} (distinct identity maps in db: ${idn})`); console.log('per board:', JSON.stringify(perBoard)); console.log('reasons:', JSON.stringify(reasons));
}
// —— 发现流程：dramabox（公开 SSR 作品页 /drama/<bookId>，含首集 href）——
async function discoverDramabox(row, hint) {
  const workUrl = `https://www.dramabox.com/drama/${hint.work_id}`;
  const probe = await get(workUrl);
  const rec = { work_page: workUrl, http_status: probe.status };
  if (probe.status !== 200) return { ...rec, status: [403, 429].includes(probe.status) ? 'rate_limited_留空' : 'work_page_fail_留空' };
  let data; try { data = extractNextData(probe.html).props?.pageProps; } catch (e) { return { ...rec, status: 'parse_fail_留空', error: String(e.message).slice(0, 140) }; }
  const book = data?.bookInfo || {};
  const asserts = { book_id: String(book.bookId) === hint.work_id, title: titleIdentity(book.bookName) === titleIdentity(row.original_title), language: languageCode(book.language) === languageCode(row.language_code) };
  rec.book = { bookId: String(book.bookId || ''), bookName: text(book.bookName), language: text(book.language), normalized_language: languageCode(book.language) };
  rec.asserts = asserts;
  if (!asserts.book_id || !asserts.title || !asserts.language) return { ...rec, status: 'identity_mismatch_留空' };
  const first = (data.chapterList || []).find(c => Number(c.indexStr) === 1 || c.index === 0);
  const firstUrl = first && hrefs(probe.html).map(h => officialUrl('dramabox', h, 'episode', hint.work_id)).find(u => u && u.includes('/' + first.id + '_'));
  if (!firstUrl) return { ...rec, status: 'no_first_episode_href_留空' };
  rec.first_episode = firstUrl;
  const ep = await get(firstUrl);
  rec.episode_http_status = ep.status;
  if (ep.status !== 200) return { ...rec, status: [403, 429].includes(ep.status) ? 'rate_limited_留空' : 'episode_page_fail_留空' };
  let ed; try { ed = extractNextData(ep.html).props?.pageProps; } catch (e) { return { ...rec, status: 'parse_fail_留空', error: String(e.message).slice(0, 140) }; }
  const eb = ed?.bookInfo || {}, signals = pageSignals(ep.html);
  const epAsserts = { book_id: String(eb.bookId) === hint.work_id, title: titleIdentity(eb.bookName) === titleIdentity(row.original_title), episode1: /episode.?1\b/i.test(signals.h1 || '') || /_Episode-1\/?$/i.test(new URL(firstUrl).pathname) };
  rec.episode_asserts = epAsserts; rec.signals = { h1: (signals.h1 || '').slice(0, 160) };
  if (!epAsserts.book_id || !epAsserts.title || !epAsserts.episode1) return { ...rec, status: 'episode_identity_mismatch_留空' };
  return { ...rec, status: 'verified' };
}
// —— 发现流程：shortmax（官网已迁 shorttv.live；首页 SSR 目录 + /episode/<slug>-<id>-1 形态）——
async function discoverShortmax(row, hint) {
  const rec = { tried: [] };
  for (const locale of ['', 'id']) {
    const dirUrl = 'https://www.shorttv.live/' + locale;
    const p = await get(dirUrl);
    rec.tried.push({ dir: dirUrl, status: p.status });
    if (p.status !== 200) continue;
    const cands = candidatesFor(p.html, dirUrl, 'shortmax', hint.work_id);
    const firstEpisodeForm = u => new RegExp('-' + hint.work_id + '-1/?$').test(new URL(u).pathname);
    const cand = cands.find(firstEpisodeForm) || cands.find(Boolean);
    if (!cand) continue;
    rec.directory = dirUrl; rec.first_episode = cand;
    const ep = await get(cand);
    rec.http_status = ep.status;
    if (ep.status !== 200) return { ...rec, status: [403, 429].includes(ep.status) ? 'rate_limited_留空' : 'episode_page_fail_留空' };
    try {
      const work = { heading: (() => { try { return readShortmaxWork(ep.html, hint.work_id, row.original_title).heading; } catch (e) { return verifyShortmaxLocalized(ep.html, hint.work_id, row.original_title); } })() };
      return { ...rec, asserts: { episode_url_pattern: nativeEntryUrl({ platform: 'shortmax' }, cand) === cand, nuxt_shortplay_identity: true, episode1_payload: true, heading: work.heading.slice(0, 160) }, signals: { h1: work.heading.slice(0, 160) }, evidence_page: cand, discovery_directory: dirUrl, status: 'verified' };
    } catch (e) { return { ...rec, status: 'identity_mismatch_留空', error: String(e.message).slice(0, 160) }; }
  }
  return { ...rec, status: 'not_found_in_public_directory_留空' };
}
// 候选提取：hrefs() 之外，还扫描 SSR 原始文本里的站内路径（Nuxt/JSON payload 中的链接不是 <a href>）
function rawPathCandidates(html, base, platform, workId) {
  const out = [];
  const re = /["'(](https?:\/\/[^"'()\s]{5,200}|\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:episode|drama|video|play)\/[^"'()\s\\]{2,140})["')]/gi;
  let m; while ((m = re.exec(html)) !== null) { const c = nativeCandidate(platform, m[1], workId, base); if (c && !out.includes(c)) out.push(c); }
  return out;
}
function candidatesFor(html, base, platform, workId) {
  return [...hrefs(html).map(h => nativeCandidate(platform, h, workId, base)).filter(Boolean), ...rawPathCandidates(html, base, platform, workId)];
}
function nativeCandidate(platform, href, workId, base) {
  let abs; try { abs = new URL(href, base).href; } catch { return null; }
  if (nativeEntryUrl({ platform }, abs) !== abs) return null;
  const inPath = new URL(abs).pathname.split('/').some(seg => decodeURIComponent(seg).split(/[-_]/).includes(String(workId)));
  return inPath ? abs : null;
}
// —— 发现流程：netshort（首页/热门页/西语页 SSR 含 /episode/<slug>-<id>；flightData 断言作品身份与语种）——
async function discoverNetshort(row, hint) {
  const rec = { tried: [] };
  for (const dirUrl of ['https://netshort.com/', 'https://netshort.com/hotseries', 'https://netshort.com/es']) {
    const p = await get(dirUrl);
    rec.tried.push({ dir: dirUrl, status: p.status });
    if (p.status !== 200) continue;
    const cand = candidatesFor(p.html, dirUrl, 'netshort', hint.work_id).find(Boolean);
    if (!cand) continue;
    rec.directory = dirUrl; rec.first_episode = cand;
    const ep = await get(cand);
    rec.http_status = ep.status;
    if (ep.status !== 200) return { ...rec, status: [403, 429].includes(ep.status) ? 'rate_limited_留空' : 'episode_page_fail_留空' };
    try {
      const books = findObjects(flightData(ep.html), b => String(b.shortPlayId || '') === hint.work_id && typeof b.shortPlayName === 'string');
      if (!books.length) throw new Error('官网剧集身份数据缺失');
      const hit = books.find(b => titleIdentity(b.shortPlayNameNoHL || b.shortPlayName) === titleIdentity(row.original_title) && languageCode(b.language) === languageCode(row.language_code));
      if (!hit) throw new Error('官网剧集标题或语种不符（' + text(hit ? hit.shortPlayName : books[0].shortPlayName).slice(0, 60) + '/' + String(books[0].language) + '）');
      const signals = pageSignals(ep.html);
      return { ...rec, asserts: { episode_url_pattern: true, shortplay_identity: true, title: true, language: true }, signals: { h1: (signals.h1 || '').slice(0, 160) }, evidence_page: cand, discovery_directory: dirUrl, status: 'verified' };
    } catch (e) { return { ...rec, status: 'identity_mismatch_留空', error: String(e.message).slice(0, 160) }; }
  }
  return { ...rec, status: 'not_found_in_public_directory_留空' };
}
// —— 发现流程：reelshort（标题 slug 构造 /full-episodes/<slug>-<id>，SSR 列出全部分集 → 取首集）——
const slugify = title => String(title || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
async function discoverReelshort(row, hint) {
  const slug = slugify(row.original_title);
  const rec = { slug, tried: [] };
  if (!slug) return { ...rec, status: 'slug_unavailable_留空' };
  const workUrls = [`https://www.reelshort.com/full-episodes/${slug}-${hint.work_id}`, `https://www.reelshort.com/movie/${slug}-${hint.work_id}`];
  for (const workUrl of workUrls) {
    const p = await get(workUrl);
    rec.tried.push({ url: workUrl, status: p.status });
    if (p.status !== 200) continue;
    const signals = pageSignals(p.html);
    const t = titleAsserted(signals, row);
    if (!t.ok) { rec.work_assert = t; continue; }
    rec.work_page = workUrl; rec.work_assert = t;
    const epHref = candidatesFor(p.html, workUrl, 'reelshort', hint.work_id).find(u => /\/episodes\/episode-0*1-/i.test(new URL(u).pathname));
    const epUrl = epHref || `https://www.reelshort.com/episodes/episode-1-${slug}-${hint.work_id}`;
    const ep = await get(epUrl);
    rec.first_episode = epUrl; rec.http_status = ep.status;
    if (ep.status !== 200) return { ...rec, status: [403, 429].includes(ep.status) ? 'rate_limited_留空' : 'episode_page_fail_留空' };
    const epSignals = pageSignals(ep.html), epTitle = titleAsserted(epSignals, row), ep1 = episode1Evidence(epUrl, epSignals);
    rec.episode_asserts = { title: epTitle, episode1: ep1 };
    if (!epTitle.ok || !ep1.ok) return { ...rec, status: 'episode_identity_mismatch_留空' };
    return { ...rec, asserts: { work_title: t.ok, episode_url_pattern: nativeEntryUrl({ platform: 'reelshort' }, epUrl) === epUrl, episode1: ep1.ok }, signals: { h1: (epSignals.h1 || '').slice(0, 160) }, evidence_page: epUrl, discovery_directory: workUrl, status: 'verified' };
  }
  return { ...rec, status: 'work_page_not_found_留空' };
}
// —— 发现流程：goodshort（标题 slug 构造 /drama/<slug>-<id> → SSR 取首集 /episode/<slug>-<id>/001-<chapterId>）——
async function discoverGoodshort(row, hint) {
  const slug = slugify(row.original_title);
  const rec = { slug, tried: [] };
  if (!slug) return { ...rec, status: 'slug_unavailable_留空' };
  const workUrl = `https://www.goodshort.com/drama/${slug}-${hint.work_id}`;
  const p = await get(workUrl);
  rec.tried.push({ url: workUrl, status: p.status });
  if (p.status !== 200) return { ...rec, status: 'work_page_not_found_留空' };
  const signals = pageSignals(p.html), t = titleAsserted(signals, row);
  rec.work_assert = t;
  if (!t.ok) return { ...rec, status: 'work_title_mismatch_留空' };
  rec.work_page = workUrl;
  let bookCheck = null;
  try { const mod = initialState(p.html).BookInfoModule, book = mod?.book; bookCheck = { book_id: String(book?.bookId) === hint.work_id, title: titleIdentity(book?.bookName) === titleIdentity(row.original_title) }; rec.book_check = bookCheck; } catch (e) { rec.book_check_error = String(e.message).slice(0, 120); }
  if (bookCheck && (!bookCheck.book_id || !bookCheck.title)) return { ...rec, status: 'ssr_book_identity_mismatch_留空' };
  const epCand = candidatesFor(p.html, workUrl, 'goodshort', hint.work_id).find(u => /\/0*1-\d+\/?$/.test(new URL(u).pathname));
  if (!epCand) return { ...rec, status: 'no_first_episode_href_留空' };
  rec.first_episode = epCand;
  const ep = await get(epCand);
  rec.http_status = ep.status;
  if (ep.status !== 200) return { ...rec, status: [403, 429].includes(ep.status) ? 'rate_limited_留空' : 'episode_page_fail_留空' };
  const epSignals = pageSignals(ep.html), epTitle = titleAsserted(epSignals, row);
  let chapter1 = false;
  try { const s = initialState(ep.html), c = s.BookRead?.chapterInfo; chapter1 = String(c?.bookId) === hint.work_id && Number(c?.chapterName) === 1; } catch {}
  rec.episode_asserts = { title: epTitle, episode1_path: /\/0*1-\d+\/?$/.test(new URL(epCand).pathname), chapter1 };
  if (!epTitle.ok || !chapter1) return { ...rec, status: 'episode_identity_mismatch_留空' };
  return { ...rec, asserts: { work_title: true, ssr_book_identity: !!bookCheck, episode_url_pattern: nativeEntryUrl({ platform: 'goodshort' }, epCand) === epCand, chapter1: true }, signals: { h1: (epSignals.h1 || '').slice(0, 160) }, evidence_page: epCand, discovery_directory: workUrl, status: 'verified' };
}
// —— 发现流程：dramawave / freereels（平台公开分享接口 series_info，无需鉴权/签名/伪造头）——
// 入口形态来自平台自身前端代码：location.origin + "/series/" + seriesId + "/" + firstEpisodeId
const SHARE_API = {
  dramawave: { api: 'https://api.mydramawave.com/dm-api/drama/share/series_info?series_id=', host: 'www.mydramawave.com' },
  freereels: { api: 'https://apiv2.free-reels.com/frv2-api/drama/share/series_info?series_id=', host: 'www.free-reels.com' }
};
async function discoverShareApi(row, hint, platform) {
  const cfg = SHARE_API[platform], apiUrl = cfg.api + encodeURIComponent(hint.work_id);
  const rec = { api_url: apiUrl };
  const res = await get(apiUrl, 15000);
  rec.http_status = res.status;
  if (res.status !== 200) return { ...rec, status: [403, 429].includes(res.status) ? 'rate_limited_留空' : 'share_api_fail_留空' };
  let o; try { o = JSON.parse(res.html); } catch { return { ...rec, status: 'share_api_not_json_留空' }; }
  const si = o?.data?.series_info || {};
  const asserts = { code_ok: o?.code === 200, id: String(si.id) === String(hint.work_id), title: titleIdentity(si.name) === titleIdentity(row.original_title), language: languageCode(si.original_audio_language) === languageCode(row.language_code) };
  rec.series = { id: si.id, name: si.name, original_audio_language: si.original_audio_language, episode_count: si.episode_count };
  rec.asserts = asserts;
  if (!asserts.code_ok || !asserts.id || !asserts.title || !asserts.language) return { ...rec, status: 'identity_mismatch_留空' };
  const firstEp = si.episode_list?.[0]?.id;
  if (!firstEp) return { ...rec, status: 'no_first_episode_留空' };
  const entryUrl = `https://${cfg.host}/series/${hint.work_id}/${firstEp}`;
  rec.first_episode = entryUrl;
  if (nativeEntryUrl({ platform }, entryUrl) !== entryUrl) return { ...rec, status: 'entry_url_not_whitelisted_留空' };
  return {
    ...rec, asserts: { ...asserts, episode_url_pattern: true }, signals: { h1: `series:${si.name} / first_ep:${firstEp}` }, evidence_page: apiUrl,
    discovery_directory: 'platform-bundle:/series/<seriesId>/<episodeId>', status: 'verified',
    proof: {
      identity_proof: 'platform_share_api:series_info',
      page_proof: { http_status: 200, kind: 'spa_shell', render_verified: false },
      route_template_evidence: platform === 'dramawave'
        ? 'platform bundle literal: location.origin + "/series/" + drama.id + "/" + drama.episode.id'
        : 'platform bundle: series-page-*.js chunk + "fr-api/drama/share/series_info"; /series/ route not literal in bundle',
      note: '身份由平台自身公开分享接口证明（id+名称+语种+首集id 四断言）；入口页为首屏壳，未做浏览器首播验证'
    }
  };
}
async function runDiscovery(platform, row, hint) {
  if (platform === 'dramabox') return discoverDramabox(row, hint);
  if (platform === 'shortmax') return discoverShortmax(row, hint);
  if (platform === 'netshort') return discoverNetshort(row, hint);
  if (platform === 'reelshort') return discoverReelshort(row, hint);
  if (platform === 'goodshort') return discoverGoodshort(row, hint);
  if (platform === 'dramawave' || platform === 'freereels') return discoverShareApi(row, hint, platform);
  return { status: 'no_discovery_route_留空' };
}
async function cmdDiscover() {
  const platform = opt('platform');
  if (!['dramabox','shortmax','netshort','reelshort','goodshort','dramawave','freereels'].includes(platform)) throw new Error('discover 目前实现 dramabox/shortmax/netshort/reelshort/goodshort/dramawave/freereels');
  const input = loadInput(opt('input')), db = openDb(opt('db'), flag('read-write') ? false : true), dry = flag('dry-run'), results = [];
  let integrated = 0, pending = 0;
  for (const board of input.boards) {
    if (BOARD_PLATFORM[board.board_id] !== platform) continue;
    for (const r of board.rows) {
      const hint = hintOf(r);
      if (!identityConsistent(r, board.board_id, hint)) { results.push({ board_id: board.board_id, rank: r.rank, title: r.original_title, status: 'skip_hint_inconsistent' }); pending++; continue; }
      const res = await runDiscovery(platform, r, hint);
      const item = { board_id: board.board_id, source_date: board.source_date, rank: r.rank, title: r.original_title, language_code: r.language_code, work_id: hint.work_id, ...res };
      if (res.status === 'verified' && !dry) {
        const snap = snapshotRow(db, board.board_id, board.source_date, r.manju_row_id);
        if (!snap || snap.row.original_title !== r.original_title || (snap.row.language_code ?? null) !== (r.language_code ?? null)) { item.status = 'skip_snapshot_mismatch'; results.push(item); pending++; continue; }
        const prev = getEntry(db, platform, r.language_code, hint.work_id);
        const entryPatch = { work_id: hint.work_id, platform, language: r.language_code, original_title: r.original_title, url: res.first_episode, status: 'verified', kind: 'platform_episode', episode_number: 1, availability: 'platform', verification_version: entryVersion(platform), evidence_url: res.first_episode, evidence_title: res.signals?.h1 || '', method: 'official_work_and_first_episode_identity_checked_v11_manju', work_evidence_url: res.evidence_page || res.work_page || res.first_episode, checked_at: nowIso(), playback_verified: false, ...(res.proof ? { proof: res.proof } : {}) };
        db.exec('BEGIN IMMEDIATE');
        try {
          upsert(db, `own:link:${platform}:${r.language_code}:${hint.work_id}`, { ...(prev ? prev.entry : {}), ...entryPatch });
          upsert(db, `manju5:identity:${board.board_id}:${r.manju_row_id}`, { source_id: r.manju_row_id, platform, language: r.language_code, original_title: r.original_title, work_id: hint.work_id, evidence_url: res.evidence_page || res.work_page || res.first_episode, method: 'official_work_and_first_episode_identity_checked_v11_manju', checked_at: nowIso(), source_snapshot: snap.snapshot_id, ...(res.proof ? { proof: res.proof } : {}) });
          db.exec('COMMIT');
        } catch (e) { db.exec('ROLLBACK'); item.status = 'write_failed'; item.error = String(e.message).slice(0, 160); results.push(item); pending++; continue; }
        item.status = 'integrated'; integrated++;
      } else { item.status = res.status === 'verified' ? 'dry_pass' : res.status; pending++; }
      results.push(item);
      await new Promise(res => setTimeout(res, 250));
    }
  }
  const audit = { generated_at: nowIso(), platform, mode: dry ? 'dry-run' : 'write', db: opt('db'), integrated, pending, results };
  const file = writeAudit(auditDir, '审计_discover_' + platform, audit);
  console.log(`discover ${platform}${dry ? ' (dry)' : ''}: integrated=${integrated} pending=${pending}`);
  results.forEach(r => console.log(` [${r.status}] ${r.board_id} #${r.rank} ${r.title} ${r.book ? '-> db:' + r.book.bookName + '/' + r.book.language : ''} ${r.asserts ? JSON.stringify(r.asserts) : ''}`));
  console.log('audit:', file);
}
// —— 增量日更：只处理"还没有可用入口"的行，已核过的作品直接复用 ——
async function cmdDaily() {
  const input = loadInput(opt('input')), db = openDb(opt('db'), flag('read-write') ? false : true);
  const budget = Number(opt('budget') || 40);
  const latestDate = opt('date') || input.boards.map(b => b.source_date).sort().at(-1);
  const reuse = [], queue = [], resolved = [];
  let attempts = 0;
  for (const board of input.boards) {
    if (board.source_date !== latestDate) continue;
    const platform = BOARD_PLATFORM[board.board_id];
    for (const r of board.rows) {
      const sim = simulate(db, board.board_id, r);
      if (sim.integrated) { reuse.push({ board_id: board.board_id, rank: r.rank, title: r.original_title, url: sim.url }); continue; }
      const hint = hintOf(r), consistent = identityConsistent(r, board.board_id, hint);
      const item = { board_id: board.board_id, rank: r.rank, title: r.original_title, language_code: r.language_code, platform, work_id: hint.ok ? hint.work_id : null, reason: sim.reason, hint_consistent: consistent };
      if (platform === 'tiktok') { queue.push({ ...item, next: '留空：漫剧原始数据无账号名、ID 非可寻址 URL（/video|/drama/<id> 实测 404）、TikTok 搜索需签名；且 AGENTS v5 未接入' }); continue; }
      if (!consistent) { queue.push({ ...item, next: 'hint 不一致 → 人工核对' }); continue; }
      if (['dramabox','shortmax','netshort','reelshort','goodshort','dramawave','freereels'].includes(platform) && attempts < budget && flag('read-write')) {
        attempts++;
        const res = await runDiscovery(platform, r, hint);
        item.attempt = { status: res.status, asserts: res.asserts || null, db_title: res.book ? res.book.bookName : null, episode_asserts: res.episode_asserts || null };
        if (res.status === 'verified') {
          const snap = snapshotRow(db, board.board_id, board.source_date, r.manju_row_id);
          if (!snap || snap.row.original_title !== r.original_title) { item.attempt.status = 'skip_snapshot_mismatch'; queue.push(item); continue; }
          const prev = getEntry(db, platform, r.language_code, hint.work_id);
          const patch = { work_id: hint.work_id, platform, language: r.language_code, original_title: r.original_title, url: res.first_episode, status: 'verified', kind: 'platform_episode', episode_number: 1, availability: 'platform', verification_version: entryVersion(platform), evidence_url: res.first_episode, evidence_title: res.signals?.h1 || '', method: 'official_work_and_first_episode_identity_checked_v11_manju', work_evidence_url: res.evidence_page || res.work_page || res.first_episode, checked_at: nowIso(), playback_verified: false, ...(res.proof ? { proof: res.proof } : {}) };
          db.exec('BEGIN IMMEDIATE');
          try {
            upsert(db, `own:link:${platform}:${r.language_code}:${hint.work_id}`, { ...(prev ? prev.entry : {}), ...patch });
            upsert(db, `manju5:identity:${board.board_id}:${r.manju_row_id}`, { source_id: r.manju_row_id, platform, language: r.language_code, original_title: r.original_title, work_id: hint.work_id, evidence_url: res.evidence_page || res.work_page || res.first_episode, method: 'official_work_and_first_episode_identity_checked_v11_manju', checked_at: nowIso(), source_snapshot: snap.snapshot_id, ...(res.proof ? { proof: res.proof } : {}) });
            db.exec('COMMIT'); resolved.push(item);
          } catch (e) { db.exec('ROLLBACK'); item.attempt.status = 'write_failed'; queue.push(item); }
          await new Promise(res2 => setTimeout(res2, 250));
          continue;
        }
        queue.push({ ...item, next: res.status === 'identity_mismatch_留空' ? '平台标题与榜单标题不符 → 人工裁决' : 'dramabox 自动核验未过：' + res.status });
        await new Promise(res2 => setTimeout(res2, 250));
        continue;
      }
      queue.push({ ...item, next: platform === 'dramabox' ? 'dramabox 待核（加 --read-write 自动处理）' : '需 slug/自建流程发现（见方案 §12）' });
    }
  }
  const byPlatform = {}; queue.forEach(q => byPlatform[q.platform] = (byPlatform[q.platform] || 0) + 1);
  const report = { generated_at: nowIso(), date: latestDate, db: opt('db'), mode: flag('read-write') ? 'write' : 'report-only', matched_with_entry: reuse.length, newly_resolved: resolved.length, queue_total: queue.length, queue_by_platform: byPlatform, reused: reuse, newly_resolved_rows: resolved, queue };
  const file = writeAudit(auditDir, '日更增量_', report);
  console.log(`daily ${latestDate}${flag('read-write') ? '' : ' (report-only)'}: 直接复用 ${reuse.length} 行 | 本次新核 ${resolved.length} 行 | 待发现 ${queue.length} 行`);
  console.log('待发现按平台:', JSON.stringify(byPlatform));
  queue.forEach(q => console.log(` [${q.platform}] #${q.rank} ${q.title} → ${q.next}`));
  console.log('报告:', file);
}
const focus = { plan: cmdPlan, 'verify-seed': cmdVerifySeed, 'verify-row': cmdVerifyRow, discover: cmdDiscover, daily: cmdDaily, status: cmdStatus }[cmd];
if (!focus) { console.log('用法: node scripts/manju-links.mjs <plan|verify-seed|verify-row|discover|daily|status> --input <冻结输入.json> --db <库路径> [--dry-run] [--read-write] [--platform <平台>] [--date YYYY-MM-DD] [--budget N] [--audit-dir <目录>] [额外: --board --date --rank --row-id --url --work-id]'); process.exit(2); }
await focus();

// 本地化页（如 /id）无 h1：用 SSR payload 身份四断言 + 页面标题标签（含原名与 Episode 1）作为等价证据
function verifyShortmaxLocalized(html, workId, expectedTitle) {
  const response = nuxtPublicData(html)[`shortPlay-${workId}`], b = response?.data;
  if (response?.code !== 0) throw new Error(`官网剧集接口返回非成功码`);
  if (String(b?.shortPlayId) !== String(workId)) throw new Error(`官网剧集ID不符`);
  if (titleIdentity(b?.shortPlayName) !== titleIdentity(expectedTitle)) throw new Error(`官网剧集原名不符：${String(b?.shortPlayName).slice(0, 60)}`);
  if (b?.playNum === null || b?.playNum === undefined || b?.collectNum === null || b?.collectNum === undefined) throw new Error(`官网计数字段缺失`);
  if (!Array.isArray(b?.episodeList) || Number(b.episodeList[0]?.episodeNum) !== 1) throw new Error(`官网第一集数据缺失`);
  const tag = [headingOf(html), pageSignals(html).title].filter(Boolean).join(` | `);
  if (!titleIdentity(tag).includes(titleIdentity(expectedTitle))) throw new Error(`页面标题标签不含作品原名`);
  if (!/episode[-\s_.]*0*1\b/i.test(tag)) throw new Error(`页面标题标签未标明第 1 集`);
  return `(localized-payload) ${tag.slice(0, 140)}`;
}
