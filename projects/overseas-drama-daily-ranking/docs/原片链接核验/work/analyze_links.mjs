// 覆盖度分析：45 条榜单行 × own:link 缓存匹配（只读，不改库）
import { DatabaseSync } from 'node:sqlite';
import fs from 'node:fs';

const DB = 'runtime-data/dramapulse.sqlite';
const INPUT = '原片链接核验/冻结输入_榜单行_20261015.json';
const OUT = '原片链接核验/work/覆盖度分析_20261015.json';

// 与 app/lib/rankings.mjs 一致（b9fb713）
const OFFICIAL_HOSTS = { tiktok:['tiktok.com'], netshort:['netshort.com'], reelshort:['reelshort.com'], goodshort:['goodshort.com'], dramabox:['dramabox.com','dramaboxdb.com'], dramawave:['mydramawave.com'], shortmax:['shortmax.app'], freereels:['free-reels.com'] };
const WORK_PATHS = {
  tiktok:/^\/@[^/]+\/video\/\d+\/?$/,
  netshort:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?episode\/[^/]+(?:\/[^/]+)?\/?$/i,
  reelshort:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:episodes\/episode-\d+-[^/]+|movie\/[^/]+)\/?$/i,
  goodshort:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:episode\/[^/]+\/\d+[-\w]*|drama\/[^/]+)\/?$/i,
  dramabox:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:drama|video|episode)\/[^/]+(?:\/[^/]+)?\/?$/i,
  dramawave:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:drama|video|episode)\/[^/]+(?:\/[^/]+)?\/?$/i,
  shortmax:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:drama|video|episode)\/[^/]+(?:\/[^/]+)?\/?$/i,
  freereels:/^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?(?:drama|video|episode)\/[^/]+(?:\/[^/]+)?\/?$/i
};
const BOARD_PLATFORM = { 'tiktok-play':'tiktok','reelshort-play':'reelshort','dramabox-play':'dramabox','dramawave-play':'dramawave','goodshort-play':'goodshort','shortmax-play':'shortmax','netshort-collection':'netshort','freereels-collection':'freereels' };

const safeLink = v => { try { const u = new URL(v); return ['http:','https:'].includes(u.protocol) && u.password==='' ? u.toString() : null; } catch { return null; } };
function nativeEntryUrl(platform, value) {
  const safe = safeLink(value); if (!safe) return null;
  const url = new URL(safe), host = url.hostname.replace(/^www\./,'');
  return (OFFICIAL_HOSTS[platform]||[]).some(h => host===h || host.endsWith('.'+h)) && WORK_PATHS[platform]?.test(url.pathname) ? safe : null;
}
function identityInPath(url, workId) {
  try { return new URL(url).pathname.split('/').some(seg => decodeURIComponent(seg).split(/[-_]/).includes(workId)); } catch { return false; }
}
const norm = s => String(s||'').replace(/\s+/g,' ').replace(/[\u2018\u2019]/g,"'").trim().toLowerCase();

const db = new DatabaseSync(DB, { readOnly: true });
const input = JSON.parse(fs.readFileSync(INPUT,'utf8'));
const links = new Map();
for (const r of db.prepare("SELECT key,value FROM ranking_state WHERE key LIKE 'own:link:%'").all()) {
  links.set(r.key, JSON.parse(r.value));
}
// 每平台+语言的标题索引
const titleIndex = new Map();
for (const [key, e] of links) {
  const [, , plat, lang] = key.split(':');
  const k = plat + '|' + lang + '|' + norm(e.original_title);
  if (!titleIndex.has(k)) titleIndex.set(k, []);
  titleIndex.get(k).push({ key, e });
}

function predict(e, row, platform) {
  const checks = {
    exists: true, status_verified: e.status === 'verified', kind_episode: e.kind === 'platform_episode',
    episode1: e.episode_number === 1, checked_at_ok: Number.isFinite(Date.parse(e.checked_at)),
    title_exact: e.original_title === row.original_title, lang_ok: e.language === row.language_code, platform_ok: e.platform === platform,
  };
  const native = nativeEntryUrl(platform, e.url);
  checks.url_native = !!native && native === e.url;
  checks.work_id_in_path = identityInPath(e.url, e.work_id);
  checks.all = Object.values(checks).every(v => v === true);
  return checks;
}

const results = []; const summary = {};
for (const board of input.boards) {
  for (const row of board.rows) {
    const platform = BOARD_PLATFORM[board.board_id];
    const rec = { board_id: board.board_id, source_date: board.source_date, rank: row.rank, title: row.original_title, lang: row.language_code, platform, manju_row_id: row.manju_row_id };
    // 解码提示（仅作候选提示，不作身份依据）
    try { const dec = Buffer.from(row.manju_row_id, 'base64').toString('utf8'); const parts = dec.split('|');
      rec.hint = { decode_ok: parts.length === 3, platform: parts[0], work_id: parts[1], lang: parts[2], hint_consistent: parts[0] === platform && parts[2] === row.language_code };
    } catch { rec.hint = { decode_ok: false }; }
    const candidates = [];
    if (rec.hint.decode_ok && rec.hint.work_id) {
      const key = `own:link:${platform}:${row.language_code}:${rec.hint.work_id}`;
      if (links.has(key)) candidates.push({ via: 'hint_work_id', key, e: links.get(key) });
    }
    for (const { key, e } of (titleIndex.get(platform + '|' + row.language_code + '|' + norm(row.original_title)) || [])) {
      if (!candidates.some(c => c.key === key)) candidates.push({ via: 'title_exact_norm', key, e });
    }
    rec.candidates = candidates.map(c => ({ via: c.via, key: c.key, work_id: c.e.work_id, checks: predict(c.e, row, platform), url: c.e.url, ep: c.e.episode_number ?? null, kind: c.e.kind, method: c.e.method ?? null, missing_fields: ['platform','language','original_title','status','kind','url','evidence_url','checked_at'].filter(f => c.e[f] === undefined).concat(c.e.episode_number === undefined ? ['episode_number'] : []) }));
    const ready = rec.candidates.find(c => c.checks.all);
    rec.verdict = ready ? ('READY_' + ready.via.toUpperCase()) : (rec.candidates.length ? 'ENTRY_BUT_CHECKS_FAIL' : 'NO_LINK');
    results.push(rec);
    summary[rec.verdict] = (summary[rec.verdict] || 0) + 1;
  }
}
fs.mkdirSync('原片链接核验/work', { recursive: true });
fs.writeFileSync(OUT, JSON.stringify({ generated_at: new Date().toISOString(), total: results.length, summary, results }, null, 2));
console.log('total:', results.length, 'summary:', JSON.stringify(summary));
for (const r of results) console.log(`[${r.verdict}] ${r.board_id} #${r.rank} ${r.title} (${r.lang})`);
