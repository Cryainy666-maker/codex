import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const root=path.dirname(fileURLToPath(import.meta.url));
await fs.mkdir(path.join(root,'runtime-temp'),{recursive:true});
process.env.TEMP=path.join(root,'runtime-temp');process.env.TMP=process.env.TEMP;
const {Miniflare}=await import('file:///C:/example/workspace/%E5%BC%80%E5%8F%91/%E6%B5%B7%E5%A4%96%E7%9F%AD%E5%89%A7%E6%AF%8F%E6%97%A5%E6%A6%9C%E5%8D%95/website/node_modules/miniflare/dist/src/index.js');
const mf=new Miniflare({rootPath:root,modules:true,script:'export default { async fetch(){ return new Response("local-only"); } };',compatibilityDate:'2026-05-15',d1Databases:{DB:'integrity-independent-probe'},d1Persist:path.join(root,'miniflare-probe-db'),cachePersist:false,kvPersist:false});
try{const b=await mf.getD1Database('DB');console.log(JSON.stringify({ready:String(await mf.ready),query:await b.prepare('SELECT 1 AS n').first(),create:await b.prepare('CREATE TABLE IF NOT EXISTS ranking_state(key TEXT PRIMARY KEY,value TEXT NOT NULL)').run(),local:true,previous_probe:'sqlite_version() is not authorized by local D1; not a component query'}));}finally{await mf.dispose();}
