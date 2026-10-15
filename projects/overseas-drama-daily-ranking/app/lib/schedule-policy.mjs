import {SOURCES} from './source-registry.mjs';

export const SCHEDULE_KEY='own:official:schedule';
export const LEGACY_SCHEDULE_SOURCES=Object.freeze(['reelshort','dramabox','goodshort','netshort','shortmax']);
export const DEFAULT_SCHEDULE_SOURCES=Object.freeze(['sceneweaver']);
export const schedulableSources=()=>SOURCES.filter(s=>s.enabled&&s.schedule_enabled!==false);
export function assertSavedSchedule(saved){
 if(!saved||typeof saved!=='object'||Array.isArray(saved)||typeof saved.enabled!=='boolean'||![7,8].includes(saved.version))throw new Error('计划版本或开关无效');
 if(saved.version===8)validateScheduleSources(saved.source_ids,{enabled:saved.enabled});
 return saved;
}
export function validateScheduleSources(value,{enabled=false}={}){
 if(!Array.isArray(value)||value.length>SOURCES.length||new Set(value).size!==value.length||value.some(id=>typeof id!=='string'||!schedulableSources().some(s=>s.id===id))||enabled&&!value.length)throw new Error('请选择有效且不重复的自动采集平台；开启时至少选择一个');
 const wanted=new Set(value);return SOURCES.filter(s=>wanted.has(s.id)).map(s=>s.id);
}
/** Virtual compatibility only: reading a legacy plan must never add a new source or write storage. */
export function normalizeOfficialSchedule(saved){
 const common={version:8,enabled:false,source_ids:[...DEFAULT_SCHEDULE_SOURCES],timezone:'Asia/Shanghai',integer_interval_seconds:600,directory_daily_time:'13:10',third_party_updates:false};
 if(saved===null||saved===undefined)return common;
 try{
  assertSavedSchedule(saved);
  const source_ids=saved.version===7?[...LEGACY_SCHEDULE_SOURCES]:validateScheduleSources(saved.source_ids,{enabled:saved.enabled});
  return {...common,enabled:saved.enabled,source_ids,...(saved.updated_at?{updated_at:saved.updated_at}:{}),...(saved.reset_at?{reset_at:saved.reset_at}:{}),...(saved.version===7?{legacy_version:7}:{})};
 }catch{return {...common,enabled:false,source_ids:[],config_error:'自动计划设置无效，已停止调度；请重新选择平台并保存'};}
}

/** Same permit at acquisition, every source request and the atomic publication boundary. */
export function scheduleWriteGuard(owner){
 if(owner?.mode!=='scheduled')return '';
 const ids=owner.platform==='all'?owner.platforms:[owner.platform],allowed=schedulableSources().map(s=>s.id);
 if(!Array.isArray(ids)||!ids.length||new Set(ids).size!==ids.length||ids.some(id=>!allowed.includes(id)))return ' AND 0';
 // All literals below are selected from this source registry, never from request text.
 const quoted=values=>values.map(id=>"'"+id+"'").join(','),legacy=ids.every(id=>LEGACY_SCHEDULE_SOURCES.includes(id));
 const permitted=ids.map(id=>"EXISTS (SELECT 1 FROM json_each(sc.value,'$.source_ids') WHERE type='text' AND value='"+id+"')").join(' AND ');
 return " AND EXISTS (SELECT 1 FROM ranking_state sc WHERE sc.key='"+SCHEDULE_KEY+"' AND json_type(sc.value,'$.enabled')='true' AND ((json_extract(sc.value,'$.version')=7 AND "+(legacy?'1':'0')+") OR (json_extract(sc.value,'$.version')=8 AND json_type(sc.value,'$.source_ids')='array' AND json_array_length(sc.value,'$.source_ids')>0 AND NOT EXISTS (SELECT 1 FROM json_each(sc.value,'$.source_ids') WHERE type!='text' OR value NOT IN ("+quoted(allowed)+")) AND (SELECT count(*) FROM json_each(sc.value,'$.source_ids'))=(SELECT count(DISTINCT value) FROM json_each(sc.value,'$.source_ids')) AND "+permitted+")))";
}
