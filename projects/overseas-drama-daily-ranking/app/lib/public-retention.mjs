import {retentionWindow} from './retention-window.mjs';
import {observationReadingBounds} from './calendar-period.mjs';
import {renderBoardModel} from './owned-store.mjs';
// Public query scope only. Internal closure validation may still read protected older dependencies.
export function observationRetention(observation,at=Date.now()){
 const window=retentionWindow(at),bounds=observationReadingBounds(observation),saved=Number.isSafeInteger(observation?.at_ms)?observation.at_ms:Date.parse(observation?.observed_at),min=bounds?.min_ms??saved,max=bounds?.max_ms??saved;
 const state=!Number.isFinite(min)||!Number.isFinite(max)?'unknown':min>=window.until_ms||max>at||saved>at?'future':max<window.from_ms?'expired':min<window.from_ms?'retention_partial':'available';
 const reason=state==='expired'?'该观测已超出最近30个美东自然日的查询范围':state==='retention_partial'?'该观测的字段读取跨越保留起点，不能作为保留期内完整观测':state==='future'?'该观测的时间尚未到达':state==='unknown'?'该观测缺少可判断保留范围的时钟':null;
 return {...window,state,allowed:state==='available',clock_basis:bounds?'actual_field_readings':'saved_time_only_not_a_statistics_clock',reasons:reason?[reason]:[]};
}
export async function retainedPublicHistory(store,platform,rows,at=Date.now()){
 const values=await Promise.all(rows.map(async row=>({row,observation:await store.raw('own:observation:'+platform+':'+row.id)||row})));
 return values.filter(({observation})=>observationRetention(observation,at).allowed).map(({row})=>row);
}
export async function readRetainedHistory(store,platform,before=Number.MAX_SAFE_INTEGER,limit=80,at=Date.now(),beforeId=null){
 let cursor=before,cursorId=beforeId,scanned=0;const result=[],seen=new Set();
 for(;;){const page=await store.history(platform,cursor,200,cursorId);if(!page.length)break;scanned+=page.length;if(scanned>20000)throw Error('保留期历史索引过大，请先离线整理');
  for(const row of await retainedPublicHistory(store,platform,page,at))if(!seen.has(row.id)){seen.add(row.id);result.push(row);}
  if(result.length>=limit||page.length<200)break;const last=page.at(-1),next=last.at_ms;if(next>cursor||(next===cursor&&cursorId!==null&&last.id<=cursorId))throw Error('历史分页时钟无效');cursor=next;cursorId=last.id;
 }
 return result.slice(0,limit);
}
export function emptyRetainedBoard(platform,{sort,search='',language='all',content='all',limit=20,meta=null,retention}={}){
 const empty=renderBoardModel({platform,meta,current:{id:null,snapshot_id:null,observed_at:null},snapshot:{rows:[]},decorated:[],currentMin:0,currentMax:0},{sort,search,language,content,limit});
 return {...empty,coverage:null,classification_empty_reason:null,baseline_status:retention.reasons.join('；'),retention};
}
export async function retainedPublicBoard(store,platform,board,options,at=Date.now()){
 if(board.calendar)return {...board,history:await readRetainedHistory(store,platform,Number.MAX_SAFE_INTEGER,80,at),retention:board.calendar.retention};
 if(!board.observation_id)return {...board,retention:{...retentionWindow(at),state:'no_observation',allowed:false,reasons:[]},history:await readRetainedHistory(store,platform,Number.MAX_SAFE_INTEGER,80,at)};
 const formal=await store.raw('own:observation:'+platform+':'+board.observation_id),retention=observationRetention(formal||{observed_at:board.observed_at},at);
 if(!retention.allowed)return emptyRetainedBoard(platform,{...options,meta:board.meta,retention});
 return {...board,retention,history:await readRetainedHistory(store,platform,Number.MAX_SAFE_INTEGER,80,at)};
}
