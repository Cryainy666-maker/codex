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
const ZIP = path.join(ROOT, '发布版', `${NAME}.zip`);
const DB_SRC = path.join(ROOT, 'runtime-data', 'dramapulse.sqlite');

const sha256 = p => crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const rm = p => fs.rmSync(p, { recursive: true, force: true });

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
rm(OUT); fs.mkdirSync(OUT, { recursive: true });
for (const rel of closure) {
  const dst = path.join(OUT, rel);
  fs.mkdirSync(path.dirname(dst), { recursive: true });
  fs.copyFileSync(path.join(SRC, rel), dst);
}
fs.cpSync(path.join(SRC, 'local-dist'), path.join(OUT, 'local-dist'), { recursive: true });
fs.mkdirSync(path.join(OUT, 'data'), { recursive: true });
// 先做一次一致性 checkpoint，让发布库成为单文件（不含 -wal/-shm 残留）
const staged = path.join(ROOT, '发布版', '_stage.sqlite');
rm(staged); rm(staged + '-wal'); rm(staged + '-shm');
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

// 3) 启动脚本
fs.writeFileSync(path.join(OUT, 'START_WINDOWS.cmd'), [
  '@echo off',
  'chcp 65001 >nul',
  'cd /d "%~dp0"',
  'set DRAMAPULSE_PORT=5180',
  'set DRAMAPULSE_DATA_DIR=%~dp0data',
  'where node >nul 2>nul || (echo [错误] 未找到 Node.js，请先安装 Node 24 或更高版本：https://nodejs.org/ & pause & exit /b 1)',
  'echo 正在启动 DramaPulse 本地版（原片链接版）...',
  'echo 浏览器打开： http://127.0.0.1:5180',
  'node scripts\\local-server.mjs',
  'pause',
  ''
].join('\r\n'), 'utf8');
fs.writeFileSync(path.join(OUT, 'START_MAC_LINUX.sh'), [
  '#!/bin/sh',
  'cd "$(dirname "$0")"',
  'export DRAMAPULSE_PORT=5180',
  'export DRAMAPULSE_DATA_DIR="$(pwd)/data"',
  'command -v node >/dev/null 2>&1 || { echo "[错误] 未找到 Node.js，请先安装 Node 24 或更高版本"; exit 1; }',
  'echo "正在启动 DramaPulse 本地版（原片链接版）..."',
  'echo "浏览器打开： http://127.0.0.1:5180"',
  'exec node scripts/local-server.mjs',
  ''
].join('\n'), 'utf8');

// 4) 使用说明
fs.writeFileSync(path.join(OUT, 'README.md'), `# DramaPulse 海外短剧每日榜单 · 本地部署版（原片链接版）

**版本**：${NAME} ｜ **冻结时间**：2026-10-16 ｜ **源码基线**：b9fb713 + WorkBuddy 原片链接改动

## 一、怎么跑起来

1. 安装 **Node.js 24 或更高版本**（官方安装包：https://nodejs.org/ ）——**不需要** npm install、不需要联网安装依赖
2. 启动：
   - Windows：双击 \`START_WINDOWS.cmd\`
   - macOS / Linux：终端执行 \`sh START_MAC_LINUX.sh\`
3. 浏览器打开 **http://127.0.0.1:5180**

端口被占用时，改启动脚本里的 \`DRAMAPULSE_PORT\`（换一个大于 1024 的端口）。

## 二、包里有什么

| 目录/文件 | 说明 |
|---|---|
| \`data/dramapulse.sqlite\` | 内置冻结数据：8 个平台 2026-10-15 前 5 名（共 40 条）+ DramaBox 2026-10-14 前 5 名，其中 **40 条已接入原片观看入口** |
| \`local-dist/\` | 前端构建产物（与发布时一致，带哈希） |
| \`scripts/\`、\`app/lib/\` | 本机服务与数据模块（纯 Node，无第三方依赖） |
| \`VERSION.json\` | 版本信息与关键文件 SHA256，可用于校验包完整性 |

## 三、行为说明（重要）

- **自动采集默认关闭**：本包不会自动联网抓取任何平台；\`own:official:schedule.enabled = false\`
- **只在本机可访问**：服务只监听 127.0.0.1，且校验 Host 头；不对局域网/外网开放
- **不含任何账号、令牌或真实凭据**
- 手动"读取"按钮只在具备本机写入权限时可用；数据来源为公开页面/公开接口
- 观看入口指向平台官方剧集页（首集直达）；标记为"待核"的作品**故意留空**，不猜不补

## 四、常见问题

- **打开是空白/报错**：确认 Node ≥ 24（\`node -v\`），并用启动脚本启动（脚本会设置数据目录与端口）
- **想看某天的榜**：页面顶部可选日期（最近 30 个纽约自然日，取决于库里已保存的观测）
- **数据是否会变**：不会自动变；这是冻结版。要更新需要本机具备更新条件（见项目 \`AGENTS.md\`）
`);

// 5) 版本与文件核对
const manifest = {
  package: NAME,
  frozen_at: new Date().toISOString(),
  base_source_commit: 'b9fb71378fff795923c5839a9e3264c02aa7d2a9',
  workbuddy_delta: ['app/lib/rankings.mjs（白名单：shorttv.live / dramawave+freereels 加 series 路由）', 'scripts/manju-links.mjs（原片链接核验与发现 CLI）'],
  runtime: 'Node.js >= 24（使用 node:sqlite，无需 npm install）',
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
  if (keys !== 3377 || snaps < 1 || ids < 1) throw new Error('发布库自检未通过：键数 ' + keys + ' 快照 ' + snaps + ' 映射 ' + ids);
  console.log('打包后自检通过：数据文件名 OK ｜ 键数', keys, '｜ 榜单快照', snaps, '｜ 身份映射', ids);
}

// 6) 打包 zip（用 Python zipfile：正斜杠路径，跨平台可解压）
rm(ZIP);
execFileSync('C:/Users/JT/.workbuddy/binaries/python/versions/3.13.12/python.exe',
  [path.join(ROOT, 'tools', 'zip_package.py'), OUT, ZIP], { stdio: 'pipe' });

console.log('包目录：', OUT);
console.log('zip：', ZIP, (fs.statSync(ZIP).size / 1048576).toFixed(2) + 'MB');
console.log('zip sha256：', sha256(ZIP));
console.log('闭包文件数：', closure.length, '｜ DB sha256：', manifest.assets['data/dramapulse.sqlite']);
