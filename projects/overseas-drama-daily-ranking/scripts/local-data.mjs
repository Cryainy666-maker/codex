import net from 'node:net';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {normalizeOfficialSchedule} from '../app/lib/schedule-policy.mjs';

export async function canonicalDataDir(value=process.env.DRAMAPULSE_DATA_DIR||'data'){
 const dir=path.resolve(value);await fs.mkdir(dir,{recursive:true});return fs.realpath(dir);
}
export async function acquireDataLock(dataDir){
 const dir=await canonicalDataDir(dataDir),file=path.join(dir,'dramapulse.sqlite');
 let canonical=file;try{canonical=await fs.realpath(file);}catch(e){if(e.code!=='ENOENT')throw e;}
 const identity=process.platform==='win32'?canonical.toLowerCase():canonical;
 const port=20000+createHash('sha256').update(identity).digest().readUInt32BE(0)%20000;
 const server=net.createServer(socket=>socket.destroy());
 await new Promise((resolve,reject)=>{server.once('error',e=>reject(new Error(e.code==='EADDRINUSE'?'该数据库正在由本机服务、采集或恢复程序使用，请先关闭它。':'无法取得本机数据库运行锁。')));server.listen({host:'127.0.0.1',port,exclusive:true},resolve);});
 return {dir,file:canonical,release:()=>new Promise(resolve=>server.close(resolve))};
}
export function resetInterrupted(database,at=Date.now(),{preserveOfficialSchedule=false}={}){
 const jobs=database.prepare("SELECT key,value FROM ranking_state WHERE key LIKE 'own:job:%'").all();let interrupted=0;
 const update=database.prepare('UPDATE ranking_state SET value=? WHERE key=?');
 database.exec('BEGIN IMMEDIATE');try{
  for(const item of jobs){const job=JSON.parse(item.value);if(['queued','running','partial'].includes(job.status)){job.status='failed';job.error='本机进程已停止；本次采集终止，历史已保留';job.completed_at=new Date(at).toISOString();delete job.token;delete job.catalog_checkpoint;update.run(JSON.stringify(job),item.key);interrupted++;}}
  database.prepare("DELETE FROM ranking_state WHERE key LIKE 'own:active:%' OR key LIKE 'own:lease:%' OR key='manju5:lock:provider'").run();
  database.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value').run('own:local:scheduler',JSON.stringify({enabled:false}));
  if(!preserveOfficialSchedule){const previous=database.prepare('SELECT value FROM ranking_state WHERE key=?').get('own:official:schedule');const config=normalizeOfficialSchedule(previous?JSON.parse(previous.value):null);database.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value').run('own:official:schedule',JSON.stringify({...config,version:8,enabled:false,reset_at:new Date(at).toISOString()}));}
  database.exec('COMMIT');
 }catch(e){database.exec('ROLLBACK');throw e;}return interrupted;
}
