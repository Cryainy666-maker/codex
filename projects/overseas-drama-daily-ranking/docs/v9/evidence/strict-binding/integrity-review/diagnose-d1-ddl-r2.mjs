import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {PROJECTION_TRIGGERS} from './frozen-component/projection-integrity.mjs';
const root=path.dirname(fileURLToPath(import.meta.url));process.env.TEMP=path.join(root,'runtime-temp');process.env.TMP=process.env.TEMP;
const {Miniflare}=await import('file:///C:/example/workspace/%E5%BC%80%E5%8F%91/%E6%B5%B7%E5%A4%96%E7%9F%AD%E5%89%A7%E6%AF%8F%E6%97%A5%E6%A6%9C%E5%8D%95/website/node_modules/miniflare/dist/src/index.js');
const mf=new Miniflare({rootPath:root,modules:true,script:'export default {fetch(){return new Response("local");}};',compatibilityDate:'2026-05-15',d1Databases:{DB:'independent-ddl-diagnostic'},d1Persist:path.join(root,'miniflare-ddl-diagnostic'),cachePersist:false,kvPersist:false}),triggers=[],compound=[],params=[],input=[];
try{
 const b=await mf.getD1Database('DB');await b.prepare('CREATE TABLE IF NOT EXISTS ranking_state(key TEXT PRIMARY KEY,value TEXT NOT NULL)').run();
 for(const trigger of PROJECTION_TRIGGERS){try{await b.prepare(trigger.sql).run();triggers.push({name:trigger.name,SQL_bytes:Buffer.byteLength(trigger.sql),accepted:true});}catch(error){triggers.push({name:trigger.name,SQL_bytes:Buffer.byteLength(trigger.sql),accepted:false,message:error.message});}finally{await b.prepare('DROP TRIGGER IF EXISTS '+trigger.name).run();}}
 for(const n of [2,4,5,6,8,9,10,11,15,20,30]){try{const r=await b.prepare(Array.from({length:n},(_,i)=>'SELECT '+i+' AS n').join(' UNION ALL ')).all();compound.push({terms:n,accepted:true,rows:r.results.length});}catch(error){compound.push({terms:n,accepted:false,message:error.message});}}
 for(const n of [100,101]){try{const r=await b.prepare('SELECT '+Array.from({length:n},(_,i)=>'? AS p'+i).join(',')).bind(...Array(n).fill(1)).first();params.push({count:n,accepted:true,columns:Object.keys(r).length});}catch(error){params.push({count:n,accepted:false,message:error.message});}}
 for(const n of [2000000,2000001,2097151,2097152,2097153,2200000]){try{await b.prepare('INSERT OR REPLACE INTO ranking_state VALUES(?,?)').bind('size-probe','x'.repeat(n)).run();input.push({bytes:n,accepted:true});}catch(error){input.push({bytes:n,accepted:false,message:error.message});}}
}finally{await mf.dispose();const report={kind:'Local Miniflare D1 R2 DDL minimal reproduction, not cloud',component_SHA256:'86a26287fb0eb5f44ecd8068656d5442fb82f3f76ccf53c74b80565fdc19ebbf',triggers,compound,parameters_without_expression_depth:params,raw_input_value_bytes:input};await fs.writeFile(path.join(root,'d1-ddl-r2-minimal-reproduction.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));}
