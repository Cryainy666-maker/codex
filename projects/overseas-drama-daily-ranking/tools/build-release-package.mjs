// 打包「本地部署版」：冻结当前版本 → 生成免 npm install 的独立运行包
// 用法：node tools/build-release-package.mjs
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';

const ROOT = path.resolve('D:/ai/workbuddy/开发/海外短剧每日榜单');
const SRC = path.join(ROOT, 'website');
const NAME = 'DramaPulse_local_v14_20261016';
const OUT = path.join(ROOT, '发布版', NAME);
const ZIP = path.join(ROOT, '发布版', `${NAME}_all-in-one.zip`);
const DB_SRC = path.join(ROOT, 'runtime-data', 'dramapulse.sqlite');

const sha256 = p => crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const rm = p => { try { fs.rmSync(p, { recursive: true, force: true }); } catch (e) { console.log("[warn] 删除被环境拦截，跳过：" + p); } };

// 1) 计算运行时闭包（相对 import，无 npm 依赖）
const seen = new Set();
function walk(file) {
  const dir = path.dirname(file);
  let text; try { text = fs.readFileSync(file, 'utf8'); } catch { return; }
  for (const m of text.matchAll(/from\s+'([^']+)'/g)) {
    const spec = m[1];
    if (spec.startsWith('node:')) continue;
    if (!spec.startsWith('.')) throw new Error('发现 npm 依赖，发布包需重新评估：' + spec + ' 于 ' + file);
    const abs = path.resolve(dir, spec);
    if (!seen.has(abs)) { seen.add(abs); walk(abs); }
  }
}
const entry = path.join(SRC, 'scripts', 'local-server.mjs');
seen.add(entry); walk(entry);
const closure = [...seen].map(p => path.relative(SRC, p));

// 2) 建立包目录
fs.mkdirSync(OUT, { recursive: true });   // 不删除旧目录（环境禁止批量删除），文件按名覆盖
for (const rel of closure) {
  const dst = path.join(OUT, rel);
  fs.mkdirSync(path.dirname(dst), { recursive: true });
  fs.copyFileSync(path.join(SRC, rel), dst);
}
fs.cpSync(path.join(SRC, 'local-dist'), path.join(OUT, 'local-dist'), { recursive: true });
// 2.5) 自助/自动更新所需文件
fs.copyFileSync(path.join(SRC, 'scripts', 'manju-links.mjs'), path.join(OUT, 'scripts', 'manju-links.mjs'));
fs.mkdirSync(path.join(OUT, 'tools'), { recursive: true });
fs.copyFileSync(path.join(ROOT, 'tools', 'update-data-and-links.mjs'), path.join(OUT, 'tools', 'update-data-and-links.mjs'));
for (const f of ['unattended-update.cmd', 'start-site-silent.cmd']) {
  fs.copyFileSync(path.join(ROOT, 'tools', 'templates', f), path.join(OUT, 'tools', f));
}
// .ps1 必须带 UTF-8 BOM：Windows PowerShell 5.1 对无 BOM 文件按本地代码页解码，中文注释会导致语法错误
for (const f of ['install-auto-update.ps1', 'uninstall-auto-update.ps1', 'install-autostart-site.ps1']) {
  const text = fs.readFileSync(path.join(ROOT, 'tools', 'templates', f), 'utf8');
  fs.writeFileSync(path.join(OUT, 'tools', f), '\uFEFF' + text, 'utf8');
}
for (const f of ['INSTALL_AUTO_UPDATE.cmd', 'UNINSTALL_AUTO_UPDATE.cmd', 'INSTALL_AUTOSTART_SITE.cmd']) {
  fs.copyFileSync(path.join(ROOT, 'tools', 'templates', f), path.join(OUT, f));
}

fs.mkdirSync(path.join(OUT, 'data'), { recursive: true });
// 先做一次一致性 checkpoint，让发布库成为单文件（不含 -wal/-shm 残留）
const staged = path.join(ROOT, '发布版', '_stage.sqlite');
rm(staged); rm(staged + '-wal'); rm(staged + '-shm');   // 旧暂存件（失败也不影响）
fs.copyFileSync(DB_SRC, staged);
if (fs.existsSync(DB_SRC + '-wal')) fs.copyFileSync(DB_SRC + '-wal', staged + '-wal');
if (fs.existsSync(DB_SRC + '-shm')) fs.copyFileSync(DB_SRC + '-shm', staged + '-shm');
{
  const { DatabaseSync } = await import('node:sqlite');
  const db = new DatabaseSync(staged);
  const before = db.prepare('SELECT COUNT(*) c FROM ranking_state').get().c;
  db.exec('PRAGMA wal_checkpoint(TRUNCATE)');
  db.exec('VACUUM');
  const after = db.prepare('SELECT COUNT(*) c FROM ranking_state').get().c;
  const sched = db.prepare("SELECT value FROM ranking_state WHERE key='own:official:schedule'").get();
  db.close();
  if (before !== after) throw new Error('checkpoint 前后键数不一致');
  const cfg = sched ? JSON.parse(sched.value) : { enabled: false };
  if (cfg.enabled) throw new Error('发布库的自动采集必须是关闭状态');
  console.log('发布库校验：键数', after, '｜ 自动采集 enabled =', cfg.enabled);
}
fs.copyFileSync(staged, path.join(OUT, 'data', 'dramapulse.sqlite'));
rm(staged); rm(staged + '-wal'); rm(staged + '-shm');

// 4.5) 内置便携 Node 运行时（Windows x64）—— 接收方无需另装前置
const NODE_SRC = 'C:/Users/JT/.workbuddy/binaries/node/versions/24.22.0/node-v24.22.0-win-x64';
const NODE_VER = 'v24.22.0';
const NODE_ZIP_SHA = 'f9683a19877e12a9b167305c8db71040d812876359de21f0d2e97c3f321f80c3';
if (!fs.existsSync(path.join(NODE_SRC, 'node.exe'))) throw new Error('缺少便携 Node 运行时：' + NODE_SRC);
fs.mkdirSync(path.join(OUT, 'runtime'), { recursive: true });
fs.copyFileSync(path.join(NODE_SRC, 'node.exe'), path.join(OUT, 'runtime', 'node.exe'));
fs.copyFileSync(path.join(NODE_SRC, 'LICENSE'), path.join(OUT, 'runtime', 'LICENSE-Node.js.txt'));
fs.writeFileSync(path.join(OUT, 'runtime', 'NOTICE.txt'), [
  '本目录内含 Node.js 便携运行时（Windows x64），用于本程序免安装运行。',
  'Node.js 版本：' + NODE_VER,
  '官方来源：https://nodejs.org/dist/latest-v24.x/node-' + NODE_VER + '-win-x64.zip',
  '官方 zip SHA256：' + NODE_ZIP_SHA + '（下载后已与官网 SHASUMS256.txt 核对一致）',
  'node.exe SHA256：' + sha256(path.join(OUT, 'runtime', 'node.exe')),
  'Node.js 版权与许可：见同目录 LICENSE-Node.js.txt（MIT 类许可，允许再分发）',
  '本程序与 Node.js 项目无隶属关系；此处仅作运行时随附。'
].join('\r\n'), 'utf8');

// 3) 启动脚本
// 3) 启动脚本：START_HERE.cmd 为唯一入口（双击即用，自动开浏览器）
fs.writeFileSync(path.join(OUT, 'UPDATE_LINKS.cmd'), [
  '@echo off',
  'chcp 65001 >nul',
  'cd /d "%~dp0"',
  'set DRAMAPULSE_PORT=5180',
  'set DRAMAPULSE_DATA_DIR=%~dp0data',
  'set "NODEEXE=%~dp0runtime\\node.exe"',
  'if exist "%NODEEXE%" goto run',
  'set "NODEEXE=node"',
  'where node >nul 2>nul || (echo [错误] 未找到运行时，请重新解压 & pause & exit /b 1)',
  ':run',
  'echo 正在更新榜单数据并补齐原片入口，过程约 1-3 分钟，请勿关闭窗口...',
  '"%NODEEXE%" tools\\update-data-and-links.mjs',
  'echo.',
  'echo 完成后回到浏览器刷新 http://127.0.0.1:5180 即可看到最新内容。',
  'pause',
  ''
].join('\r\n'), 'utf8');
const winLauncher = [
  '@echo off',
  'chcp 65001 >nul',
  'cd /d "%~dp0"',
  'set DRAMAPULSE_PORT=5180',
  'set DRAMAPULSE_DATA_DIR=%~dp0data',
  'set "NODEEXE=%~dp0runtime\\node.exe"',
  'if exist "%NODEEXE%" goto run',
  'set "NODEEXE=node"',
  'where node >nul 2>nul || (echo [错误] 未找到 Node.js；本包应自带 runtime\\node.exe，若缺失请重新解压 & pause & exit /b 1)',
  ':run',
  'echo ============================================================',
  'echo   DramaPulse 海外短剧每日榜单 - 本地版（原片链接版）',
  'echo.',
  'echo   正在启动... 启动完成后浏览器会自动打开下面的地址：',
  'echo      http://127.0.0.1:5180',
  'echo.',
  'echo   * 没自动打开？手动把上面这行地址复制到浏览器里即可。',
  'echo   * 关掉这个黑色窗口 = 关闭网站。',
  'echo ============================================================',
  'if "%DRAMAPULSE_NO_OPEN%"=="1" goto skipopen',
  'start "" "http://127.0.0.1:5180"',
  ':skipopen',
  '"%NODEEXE%" scripts\\local-server.mjs',
  'echo.',
  'echo 服务已停止。按任意键关闭窗口。',
  'pause',
  ''
].join('\r\n');
fs.writeFileSync(path.join(OUT, 'START_HERE.cmd'), winLauncher, 'utf8');
fs.writeFileSync(path.join(OUT, 'START_WINDOWS.cmd'), winLauncher, 'utf8');
fs.writeFileSync(path.join(OUT, 'START_MAC_LINUX.sh'), [
  '#!/bin/sh',
  'cd "$(dirname "$0")"',
  'export DRAMAPULSE_PORT=5180',
  'export DRAMAPULSE_DATA_DIR="$(pwd)/data"',
  'if [ -x "./runtime/node" ]; then NODEEXE="./runtime/node"; else NODEEXE="node"; fi',
  'command -v "$NODEEXE" >/dev/null 2>&1 || { echo "[提示] macOS / Linux 未自带运行时，请安装 Node.js 24+ 后再运行（Windows 版已内置运行时）"; exit 1; }',
  'echo "正在启动 DramaPulse 本地版（原片链接版）..."',
  'echo "浏览器打开： http://127.0.0.1:5180"',
  'exec "$NODEEXE" scripts/local-server.mjs',
  ''
].join('\n'), 'utf8');

// 4) 使用说明
// 4) 使用说明：中文纯文本（带 BOM，记事本直接可读）+ README.md
// 说明文档：读模板文件 + 占位符替换（避免在 JS 模板字符串里处理反引号）
const renderTemplate = (rel, vars = {}) => fs.readFileSync(path.join(ROOT, 'tools', 'templates', rel), 'utf8')
  .replace(/\{\{(\w+)\}\}/g, (m, k) => (k in vars ? String(vars[k]) : m));
fs.writeFileSync(path.join(OUT, '如何打开网站_先看我.txt'), '\uFEFF' + renderTemplate('QUICKSTART.txt').replace(/\n/g, '\r\n'), 'utf8');
fs.writeFileSync(path.join(OUT, 'README.md'), renderTemplate('README.md', { NAME, NODE_VER }), 'utf8');

// 5) 版本与文件核对
const manifest = {
  package: NAME,
  frozen_at: new Date().toISOString(),
  base_source_commit: 'b9fb71378fff795923c5839a9e3264c02aa7d2a9',
  workbuddy_delta: ['app/lib/rankings.mjs（白名单：shorttv.live / dramawave+freereels 加 series 路由）', 'scripts/manju-links.mjs（原片链接核验与发现 CLI）'],
  runtime: 'Windows x64：内置便携 Node.js ' + NODE_VER + '（免安装）；macOS/Linux：需自备 Node ≥ 24',
  bundled_runtime: {
    platform: 'win-x64',
    node_version: NODE_VER,
    path: 'runtime/node.exe',
    node_exe_sha256: sha256(path.join(OUT, 'runtime', 'node.exe')),
    official_zip_sha256: NODE_ZIP_SHA,
    official_source: 'https://nodejs.org/dist/latest-v24.x/node-' + NODE_VER + '-win-x64.zip',
    license_file: 'runtime/LICENSE-Node.js.txt',
    note: '与 Node.js 项目无隶属关系；随附运行时仅用于本程序免安装启动'
  },
  entry: 'scripts/local-server.mjs',
  default_port: 5180,
  schedule_enabled: false,
  assets: {
    'local-dist/index.html': sha256(path.join(OUT, 'local-dist', 'index.html')),
    'data/dramapulse.sqlite': sha256(path.join(OUT, 'data', 'dramapulse.sqlite'))
  },
  file_count: closure.length + 3,
  closure_files: closure.length,
  notes: ['本包不含数据库以外的凭据；不含发布/云端能力', '原片入口：40/45（TikTok 5 行按项目规约留空）']
};
for (const p of fs.readdirSync(path.join(OUT, 'local-dist', 'assets'))) {
  manifest.assets['local-dist/assets/' + p] = sha256(path.join(OUT, 'local-dist', 'assets', p));
}
fs.writeFileSync(path.join(OUT, 'VERSION.json'), JSON.stringify(manifest, null, 2), 'utf8');

// 5.5) 打包后自检：数据文件名 / 键数 / 榜单快照 / 身份映射
{
  const { DatabaseSync } = await import('node:sqlite');
  const shipped = path.join(OUT, 'data', 'dramapulse.sqlite');
  if (!fs.existsSync(shipped)) throw new Error('发布包缺少数据文件 data/dramapulse.sqlite');
  const vdb = new DatabaseSync(shipped, { readOnly: true });
  const keys = vdb.prepare('SELECT COUNT(*) c FROM ranking_state').get().c;
  const snaps = vdb.prepare("SELECT COUNT(*) c FROM ranking_state WHERE key LIKE 'manju5:snapshot:%'").get().c;
  const ids = vdb.prepare("SELECT COUNT(*) c FROM ranking_state WHERE key LIKE 'manju5:identity:%'").get().c;
  vdb.close();
  for (const ext of ['-wal', '-shm']) { const p = shipped + ext; if (fs.existsSync(p)) fs.rmSync(p); }
  if (keys < 1000 || snaps < 1 || ids < 1) throw new Error('发布库自检未通过：键数 ' + keys + ' 快照 ' + snaps + ' 映射 ' + ids);
  console.log('打包后自检通过：数据文件名 OK ｜ 键数', keys, '｜ 榜单快照', snaps, '｜ 身份映射', ids);
}

// 6) 打包 zip（用 Python zipfile：正斜杠路径，跨平台可解压；Python 侧会覆盖旧文件）
execFileSync('C:/Users/JT/.workbuddy/binaries/python/versions/3.13.12/python.exe',
  [path.join(ROOT, 'tools', 'zip_package.py'), OUT, ZIP], { stdio: 'pipe' });

console.log('包目录：', OUT);
console.log('zip：', ZIP, (fs.statSync(ZIP).size / 1048576).toFixed(2) + 'MB');
console.log('zip sha256：', sha256(ZIP));
console.log('闭包文件数：', closure.length, '｜ DB sha256：', manifest.assets['data/dramapulse.sqlite']);
