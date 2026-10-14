import{fileURLToPath}from'node:url';
import path from'node:path';
if(Number(process.versions.node.split('.')[0])<24)throw new Error('请安装Node.js24或更新版本。');
process.chdir(path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..'));
await import('./local-server.mjs');
