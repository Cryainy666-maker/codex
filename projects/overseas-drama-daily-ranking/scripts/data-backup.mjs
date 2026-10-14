import {DatabaseSync,backup}from'node:sqlite';
import fs from'node:fs/promises';
import {constants} from'node:fs';
import path from'node:path';
import{createHash,randomUUID}from'node:crypto';
import{fileURLToPath}from'node:url';
import{acquireDataLock,resetInterrupted}from'./local-data.mjs';

const hash=data=>createHash('sha256').update(data).digest('hex');
export const MAX_BACKUP_BYTES=256*1024*1024;
export function validateDatabase(file){
 const db=new DatabaseSync(file,{readOnly:true});
 try{const integrity=db.prepare('PRAGMA integrity_check').all();if(integrity.length!==1||Object.values(integrity[0])[0]!=='ok')throw new Error('备份数据库完整性检查失败');
  const columns=db.prepare('PRAGMA table_info(ranking_state)').all();if(columns.length!==2||columns[0].name!=='key'||columns[1].name!=='value'||columns[0].pk!==1)throw new Error('不是本项目数据库');
  const rows=db.prepare('SELECT key,value FROM ranking_state').all();if(!rows.some(r=>/^own:meta:(reelshort|dramabox|goodshort|netshort|shortmax)$/.test(r.key)))throw new Error('数据库尚无本项目独立记录');
  for(const row of rows){try{JSON.parse(row.value);}catch{throw new Error('备份记录不是有效JSON');}}return {records:rows.length};
 }finally{db.close();}
}
async function absent(file){try{await fs.lstat(file);return false;}catch(e){if(e.code==='ENOENT')return true;throw e;}}
export async function backupData(dataDir,output){
 const lock=await acquireDataLock(dataDir);let db,tmp,manifestHandle,reservedManifest,createdOutput=false,completed=false;const file=path.resolve(output);
 try{if(file===lock.file||!await absent(file)||!await absent(file+'.manifest.json'))throw new Error('备份目标已存在或与数据库相同');await fs.mkdir(path.dirname(file),{recursive:true});validateDatabase(lock.file);
  tmp=file+'.pending-'+randomUUID();const handle=await fs.open(tmp,'wx');await handle.close();db=new DatabaseSync(lock.file,{readOnly:true});await backup(db,tmp);db.close();db=null;
  if((await fs.stat(tmp)).size>MAX_BACKUP_BYTES)throw new Error('当前备份和恢复上限为256MiB；未生成不可恢复备份');
  const checks=validateDatabase(tmp),data=await fs.readFile(tmp),manifest={format:'dramapulse-sqlite-backup-v1',application_version:6,created_at:new Date().toISOString(),bytes:data.byteLength,sha256:hash(data),records:checks.records};
  manifestHandle=await fs.open(file+'.manifest.json','wx');reservedManifest=file+'.manifest.json';
  await fs.copyFile(tmp,file,constants.COPYFILE_EXCL);createdOutput=true;
  await manifestHandle.writeFile(JSON.stringify(manifest,null,2));await manifestHandle.sync();await manifestHandle.close();manifestHandle=null;completed=true;return {file,manifest:reservedManifest,...manifest};
 }finally{db?.close();await manifestHandle?.close();if(!completed){if(createdOutput)await fs.unlink(file).catch(()=>{});if(reservedManifest)await fs.unlink(reservedManifest).catch(()=>{});}if(tmp)for(const tempFile of [tmp,tmp+'-wal',tmp+'-shm'])await fs.unlink(tempFile).catch(()=>{});await lock.release();}
}
export async function restoreData(dataDir,input){
 const lock=await acquireDataLock(dataDir);let staged,stagedBase,previous,installed=false,oldSidecars=[];
 try{const from=path.resolve(input);if(from===lock.file)throw new Error('恢复来源不能是当前数据库');if((await fs.stat(from)).size>MAX_BACKUP_BYTES)throw new Error('当前备份和恢复上限为256MiB');const [manifestText,data]=await Promise.all([fs.readFile(from+'.manifest.json','utf8'),fs.readFile(from)]);const m=JSON.parse(manifestText);
  if(m.format!=='dramapulse-sqlite-backup-v1'||m.application_version!==6||m.bytes!==data.length||m.sha256!==hash(data))throw new Error('备份版本、长度或哈希校验失败');const originalChecks=validateDatabase(from);if(m.records!==originalChecks.records)throw new Error('备份记录数量校验失败');
  if(!await absent(lock.file))validateDatabase(lock.file);
  stagedBase=staged=path.join(lock.dir,'restore-pending-'+randomUUID()+'.sqlite');await fs.writeFile(staged,data,{flag:'wx'});validateDatabase(staged);const prepared=new DatabaseSync(staged);try{resetInterrupted(prepared);prepared.exec('PRAGMA wal_checkpoint(TRUNCATE)');}finally{prepared.close();}validateDatabase(staged);
  if(!await absent(lock.file)){
   validateDatabase(lock.file);
   const original=new DatabaseSync(lock.file,{timeout:1000});try{original.exec('PRAGMA wal_checkpoint(TRUNCATE);BEGIN EXCLUSIVE;ROLLBACK');}finally{original.close();}
   previous=path.join(lock.dir,'before-restore-'+new Date().toISOString().replace(/[:.]/g,'-')+'-'+randomUUID().slice(0,8)+'.sqlite');
   await fs.rename(lock.file,previous);
   for(const suffix of ['-wal','-shm'])if(!await absent(lock.file+suffix)){await fs.rename(lock.file+suffix,previous+suffix);oldSidecars.push(suffix);}
  }
  await fs.rename(staged,lock.file);staged=null;installed=true;return {restored:lock.file,previous_database:previous||null,records:m.records,scheduler_enabled:false,old_active_jobs_revoked:true};
 }catch(error){if(previous&&!installed){for(const suffix of oldSidecars)await fs.rename(previous+suffix,lock.file+suffix);await fs.rename(previous,lock.file);}throw error;
 }finally{if(stagedBase)for(const file of [stagedBase,stagedBase+'-wal',stagedBase+'-shm'])await fs.unlink(file).catch(()=>{});await lock.release();}
}
async function cli(){
 const [command,...args]=process.argv.slice(2),values={};for(let i=0;i<args.length;i+=2){if(!['--data-dir','--out','--from'].includes(args[i])||!args[i+1]||values[args[i]])throw new Error('参数无效');values[args[i]]=args[i+1];}
 const dir=values['--data-dir']||process.env.DRAMAPULSE_DATA_DIR||'data';
 if(command==='backup'){const out=values['--out']||path.join('backups','dramapulse-'+new Date().toISOString().replace(/[:.]/g,'-')+'.sqlite');console.log(JSON.stringify(await backupData(dir,out),null,2));}
 else if(command==='restore'&&values['--from'])console.log(JSON.stringify(await restoreData(dir,values['--from']),null,2));else throw new Error('用法：node scripts/data-backup.mjs backup [--out 文件] 或 restore --from 备份文件；先关闭本机服务。');
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url))cli().catch(e=>{console.error(e.message);process.exitCode=1;});
