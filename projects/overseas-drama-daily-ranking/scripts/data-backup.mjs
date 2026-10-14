import {DatabaseSync,backup} from 'node:sqlite';
import fs from 'node:fs/promises';
import {constants,createReadStream} from 'node:fs';
import path from 'node:path';
import {createHash,randomUUID} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {acquireDataLock,resetInterrupted} from './local-data.mjs';
import {stableCounter,savedContentCore,restoreIndexedRow,validateObservationClocks} from '../app/lib/owned-store.mjs';
import {identity} from '../app/lib/source-adapters.mjs';

const hash=data=>createHash('sha256').update(data).digest('hex'),hashJson=value=>hash(JSON.stringify(value));
export const MAX_BACKUP_BYTES=2*1024*1024*1024;
async function hashFile(file){const digest=createHash('sha256');for await(const chunk of createReadStream(file,{highWaterMark:1024*1024}))digest.update(chunk);return digest.digest('hex');}
export function validateDatabase(file){
 const db=new DatabaseSync(file,{readOnly:true});
 try{
  const integrity=db.prepare('PRAGMA integrity_check').all();if(integrity.length!==1||Object.values(integrity[0])[0]!=='ok')throw new Error('备份数据库完整性检查失败');
  const columns=db.prepare('PRAGMA table_info(ranking_state)').all();if(columns.length!==2||columns[0].name!=='key'||columns[1].name!=='value'||columns[0].pk!==1)throw new Error('不是本项目数据库');
  const getStatement=db.prepare('SELECT value FROM ranking_state WHERE key=?'),verified=new Set();
  function get(key){const item=getStatement.get(key);if(!item)throw new Error('备份引用缺失：'+String(key).slice(0,120));try{return JSON.parse(item.value);}catch{throw new Error('备份引用不是有效JSON');}}
  function content(ref,platform,id=null){const body=get(ref);if(body.storage_version!==7||id!==null&&body.row?.id!==id||body.row.platform!==platform||identity(body.row)!==body.row.id||body.content_hash!==hashJson(savedContentCore(body))||ref!=='own:content:'+platform+':'+body.content_hash)throw new Error('备份作品引用身份或哈希不一致');return body;}
  function evidence(ref,id){const body=get('own:evidence:'+ref);if(body.id!==id||body.evidence_id!==ref||!ref.startsWith(id+':'))throw new Error('备份原文证据身份不一致');if(!verified.has('e:'+ref)){const {platform,work_id,original_title,language,source_url,synopsis,evidence_scope,tags}=body,raw={platform,work_id,id,original_title,language,source_url,synopsis,evidence_scope,tags};if(body.evidence_hash!==hashJson(raw)||ref!==id+':'+body.evidence_hash.slice(0,24))throw new Error('备份原文证据哈希不一致');verified.add('e:'+ref);}return body;}
  function snapshot(id){const value=get('own:snapshot:'+id);if(value.id!==id)throw new Error('备份快照ID不一致');if(value.storage_version===undefined)return value;
   if(value.storage_version!==7||!Array.isArray(value.row_states)||value.row_count!==value.row_states.length)throw new Error('备份快照格式无效');
   let rows;if(value.storage_encoding==='content-index-v1'){const index=get(value.content_index_ref);if(index.platform!==value.platform||index.index_hash!==hashJson(index.refs)||value.content_index_ref!=='own:content-index:'+value.platform+':'+index.index_hash||index.refs.length!==value.row_count)throw new Error('备份作品索引引用数量或哈希不一致');rows=value.row_states.map((state,i)=>{const body=content(index.refs[i],value.platform);if(body.encoding!=='count-fields-v1')throw new Error('备份作品字段编码不一致');return restoreIndexedRow(body,state);});}else if(value.storage_encoding===undefined)rows=value.row_states.map(state=>{const {content_ref,id,...dynamic}=state;return {...content(content_ref,value.platform,id).row,...dynamic,id};});else throw new Error('备份快照含未知编码');
   if(new Set(rows.map(r=>r.id)).size!==rows.length||hashJson(rows.map(r=>r.id))!==value.row_identity_hash||hashJson(rows.map(stableCounter))!==value.fingerprint)throw new Error('备份快照身份顺序或计数哈希不一致');return {...value,rows};
  }
  let records=0,hasMeta=false,storageVersion=6;
  for(const item of db.prepare('SELECT key,value FROM ranking_state').iterate()){
   let value;try{value=JSON.parse(item.value);}catch{throw new Error('备份记录不是有效JSON');}records++;
   if(value?.storage_version!==undefined){if(value.storage_version!==7)throw new Error('备份含未知存储版本');storageVersion=7;}
   if(/^own:meta:(reelshort|dramabox|goodshort|netshort|shortmax)$/.test(item.key)){hasMeta=true;if(value.current_snapshot_id)snapshot(value.current_snapshot_id);if(value.current_observation_id)get('own:observation:'+value.platform+':'+value.current_observation_id);}
   if(item.key.startsWith('own:snapshot:'))snapshot(item.key.slice('own:snapshot:'.length));
   if(item.key.startsWith('own:evidence-set:')){if(value.storage_version!==7||value.evidence_set_hash!==hashJson(value.refs)||!item.key.endsWith(':'+value.evidence_set_hash))throw new Error('备份原文集合哈希不一致');for(const [id,ref]of Object.entries(value.refs))evidence(ref,id);}
   if(item.key.startsWith('own:observation:')&&value.storage_version===7){
    const snap=snapshot(value.snapshot_id),set=get(value.evidence_set_ref);if(snap.platform!==value.platform||set.evidence_set_hash!==hashJson(set.refs)||value.evidence_set_ref!=='own:evidence-set:'+value.platform+':'+set.evidence_set_hash)throw new Error('备份观测引用范围不一致');
    validateObservationClocks(value,set.refs);
    for(const row of snap.rows){const e=evidence(set.refs[row.id],row.id);if(e.platform!==row.platform||e.work_id!==row.work_id||e.original_title!==row.original_title||e.language!==row.language)throw new Error('备份观测证据与作品身份不一致');const time=value.row_times?.[row.id];if(time!==undefined&&!Number.isFinite(Date.parse(time)))throw new Error('备份字段读取时间无效');}
   }
   if(item.key.startsWith('own:observations:')&&Array.isArray(value))for(const index of value)if(index.index_only)get('own:observation:'+item.key.slice('own:observations:'.length)+':'+index.id);
  }
  if(!hasMeta)throw new Error('数据库尚无本项目独立记录');return {records,storage_version:storageVersion};
 }finally{db.close();}
}
async function absent(file){try{await fs.lstat(file);return false;}catch(e){if(e.code==='ENOENT')return true;throw e;}}
export async function backupData(dataDir,output){
 const lock=await acquireDataLock(dataDir);let db,tmp,manifestHandle,reservedManifest,createdOutput=false,completed=false;const file=path.resolve(output);
 try{
  if(file===lock.file||!await absent(file)||!await absent(file+'.manifest.json'))throw new Error('备份目标已存在或与数据库相同');await fs.mkdir(path.dirname(file),{recursive:true});validateDatabase(lock.file);
  tmp=file+'.pending-'+randomUUID();const handle=await fs.open(tmp,'wx');await handle.close();db=new DatabaseSync(lock.file,{readOnly:true});await backup(db,tmp);db.close();db=null;
  const size=(await fs.stat(tmp)).size;if(size>MAX_BACKUP_BYTES)throw new Error('当前备份和恢复上限为2GiB；未生成不可恢复备份');
  const checks=validateDatabase(tmp),manifest={format:'dramapulse-sqlite-backup-v1',application_version:7,storage_version:checks.storage_version,created_at:new Date().toISOString(),bytes:size,sha256:await hashFile(tmp),records:checks.records};
  manifestHandle=await fs.open(file+'.manifest.json','wx');reservedManifest=file+'.manifest.json';await fs.copyFile(tmp,file,constants.COPYFILE_EXCL);createdOutput=true;
  await manifestHandle.writeFile(JSON.stringify(manifest,null,2));await manifestHandle.sync();await manifestHandle.close();manifestHandle=null;completed=true;return {file,manifest:reservedManifest,...manifest};
 }finally{db?.close();await manifestHandle?.close();if(!completed){if(createdOutput)await fs.unlink(file).catch(()=>{});if(reservedManifest)await fs.unlink(reservedManifest).catch(()=>{});}if(tmp)for(const tempFile of [tmp,tmp+'-wal',tmp+'-shm'])await fs.unlink(tempFile).catch(()=>{});await lock.release();}
}
export async function restoreData(dataDir,input){
 const lock=await acquireDataLock(dataDir);let staged,stagedBase,previous,installed=false,oldSidecars=[];
 try{
  const from=path.resolve(input);if((await fs.realpath(from))===lock.file)throw new Error('恢复来源不能是当前数据库');if((await fs.stat(from)).size>MAX_BACKUP_BYTES)throw new Error('当前备份和恢复上限为2GiB');
  const m=JSON.parse(await fs.readFile(from+'.manifest.json','utf8'));
  if(m.format!=='dramapulse-sqlite-backup-v1'||![6,7].includes(m.application_version)||!Number.isSafeInteger(m.bytes)||m.bytes<1||m.bytes>MAX_BACKUP_BYTES||!Number.isSafeInteger(m.records)||!/^[a-f0-9]{64}$/.test(m.sha256))throw new Error('备份版本、长度或哈希格式校验失败');
  if(!await absent(lock.file))validateDatabase(lock.file);
  stagedBase=staged=path.join(lock.dir,'restore-pending-'+randomUUID()+'.sqlite');await fs.copyFile(from,staged,constants.COPYFILE_EXCL);
  if((await fs.stat(staged)).size!==m.bytes||await hashFile(staged)!==m.sha256)throw new Error('备份长度或哈希校验失败');
  const checks=validateDatabase(staged);if(m.records!==checks.records||m.application_version===6&&checks.storage_version!==6||m.application_version===7&&m.storage_version!==checks.storage_version)throw new Error('备份记录数量或存储版本校验失败');
  const prepared=new DatabaseSync(staged);try{resetInterrupted(prepared);prepared.exec('PRAGMA wal_checkpoint(TRUNCATE)');}finally{prepared.close();}validateDatabase(staged);
  if(!await absent(lock.file)){
   validateDatabase(lock.file);const original=new DatabaseSync(lock.file,{timeout:1000});try{original.exec('PRAGMA wal_checkpoint(TRUNCATE);BEGIN EXCLUSIVE;ROLLBACK');}finally{original.close();}
   previous=path.join(lock.dir,'before-restore-'+new Date().toISOString().replace(/[:.]/g,'-')+'-'+randomUUID().slice(0,8)+'.sqlite');await fs.rename(lock.file,previous);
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
