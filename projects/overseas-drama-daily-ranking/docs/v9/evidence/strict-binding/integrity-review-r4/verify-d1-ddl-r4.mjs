import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {PROJECTION_TRIGGERS,ensureProjectionIntegrity,projectionIntegrityAvailable} from './frozen-component/projection-integrity.mjs';
const root=path.dirname(fileURLToPath(import.meta.url));await fs.mkdir(path.join(root,'runtime-temp'),{recursive:true});process.env.TEMP=path.join(root,'runtime-temp');process.env.TMP=process.env.TEMP;
const sha=createHash('sha256').update(await fs.readFile(path.join(root,'frozen-component/projection-integrity.mjs'))).digest('hex');assert.equal(sha,'6b8e665a753357e264197774513a302ad161b19159c373b8f257459a29eef4ca');
const {Miniflare}=await import('file:///C:/example/workspace/%E5%BC%80%E5%8F%91/%E6%B5%B7%E5%A4%96%E7%9F%AD%E5%89%A7%E6%AF%8F%E6%97%A5%E6%A6%9C%E5%8D%95/website/node_modules/miniflare/dist/src/index.js');
const mf=new Miniflare({rootPath:root,modules:true,script:'export default {fetch(){return new Response("local");}};',compatibilityDate:'2026-05-15',d1Databases:{DB:'independent-r4-ddl'},d1Persist:path.join(root,'miniflare-r4-ddl'),cachePersist:false,kvPersist:false}),triggers=[];let firstEnsure;
try{
 const b=await mf.getD1Database('DB');await b.prepare('CREATE TABLE IF NOT EXISTS ranking_state(key TEXT PRIMARY KEY,value TEXT NOT NULL)').run();
 for(const trigger of PROJECTION_TRIGGERS){try{await b.prepare(trigger.sql).run();triggers.push({name:trigger.name,SQL_bytes:Buffer.byteLength(trigger.sql),accepted:true});}catch(error){triggers.push({name:trigger.name,SQL_bytes:Buffer.byteLength(trigger.sql),accepted:false,message:error.message});}finally{await b.prepare('DROP TRIGGER IF EXISTS '+trigger.name).run();}}
 try{const installed=await ensureProjectionIntegrity(b);firstEnsure={success:true,batch_results:installed.length,available:await projectionIntegrityAvailable(b),definitions:(await b.prepare("SELECT name FROM sqlite_master WHERE type='trigger' ORDER BY name").all()).results};assert.equal(firstEnsure.available,true);assert.equal(firstEnsure.definitions.length,6);}catch(error){firstEnsure={success:false,message:error.message};}
}finally{await mf.dispose();const report={kind:'R4 actual LOCAL Miniflare D1: independent individual DDL and first ensure',component_SHA256:sha,triggers,first_ensure:firstEnsure,cloud:false,real_DB:false,source_network_requests:0,author_tests_counted:0};await fs.writeFile(path.join(root,'d1-ddl-r4-independent.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));if(triggers.some(item=>!item.accepted)||!firstEnsure?.success)process.exitCode=1;}
