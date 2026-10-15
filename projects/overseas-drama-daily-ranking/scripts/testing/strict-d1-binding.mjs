// Independent OFFLINE limit model. This is not a Cloudflare emulator or a billing meter.
import {randomUUID} from 'node:crypto';

export const STRICT_PROFILE=Object.freeze({
 newKVBytesExclusive:128*1024,maxBindParams:100,maxSQLBytes:100000,
 maxQueryResultBytes:2*1024*1024,maxBindingResultBytes:2*1024*1024,maxLikePatternBytes:50,
 traceLimit:100,shapeLimit:100
});
export class StrictBindingError extends Error{
 constructor(code,message,details={}){super(message);this.name='StrictBindingError';this.code=code;this.details=details;}
}
const bytes=value=>Buffer.byteLength(value,'utf8');
const json=value=>JSON.stringify(value,(_key,item)=>typeof item==='bigint'?item.toString():item instanceof Uint8Array?Array.from(item):item);
const jsonBytes=value=>bytes(json(value));
const fail=(code,message,details)=>{throw new StrictBindingError(code,message,details);};

// Lexes enough SQL to identify literal/bound LIKE/GLOB patterns without changing
// SQLite matching semantics. Unsupported dynamic patterns are rejected explicitly.
function tokensOf(sql){
 const tokens=[],named=new Map();let i=0,slots=0;
 while(i<sql.length){
  const ch=sql[i];if(/\s/.test(ch)){i++;continue;}
  if(sql.startsWith('--',i)){const end=sql.indexOf('\n',i+2);i=end<0?sql.length:end+1;continue;}
  if(sql.startsWith('/*',i)){const end=sql.indexOf('*/',i+2);if(end<0)fail('SQL_LEX','Unterminated SQL comment');i=end+2;continue;}
  if(ch==="'"||ch==='"'||ch==='`'||ch==='['){
   const endChar=ch==='['?']':ch;let value='',closed=false;i++;
   while(i<sql.length){if(sql[i]===endChar){if(sql[i+1]===endChar&&ch!=='['){value+=endChar;i+=2;continue;}i++;closed=true;break;}value+=sql[i++];}
   if(!closed)fail('SQL_LEX','Unterminated SQL quote');tokens.push({kind:ch==="'"?'string':'quoted',value});continue;
  }
  if(ch==='?'){
   const match=/^\?(\d*)/.exec(sql.slice(i)),slot=match[1]?Number(match[1]):slots+1;
   if(!Number.isSafeInteger(slot)||slot<1)fail('BIND_COUNT','Invalid SQLite parameter index');
   slots=Math.max(slots,slot);tokens.push({kind:'param',slot});i+=match[0].length;continue;
  }
  if(':@$'.includes(ch)&&/[a-zA-Z_]/.test(sql[i+1]||'')){
   const match=/^[:@$][a-zA-Z_][a-zA-Z_0-9]*/.exec(sql.slice(i)),name=match[0];
   if(!named.has(name))named.set(name,++slots);tokens.push({kind:'param',slot:named.get(name)});i+=name.length;continue;
  }
  const word=/^[a-zA-Z_][a-zA-Z_0-9]*/.exec(sql.slice(i));
  if(word){tokens.push({kind:'word',value:word[0].toUpperCase()});i+=word[0].length;continue;}
  const number=/^\d+(?:\.\d+)?/.exec(sql.slice(i));
  if(number){tokens.push({kind:'number',value:number[0]});i+=number[0].length;continue;}
  if(sql.startsWith('||',i)){tokens.push({kind:'symbol',value:'||'});i+=2;continue;}
  tokens.push({kind:'symbol',value:ch});i++;
 }
 return {tokens,slots};
}
function patternExpression(tokens,start,params){
 function atom(at){
  const token=tokens[at];if(!token)return null;
  if(token.kind==='string'||token.kind==='number')return {value:token.value,next:at+1};
  if(token.kind==='param'){
   const value=params[token.slot-1];if(value===undefined)return null;
   if(value!==null&&!['string','number','bigint'].includes(typeof value))return null;
   return {value,next:at+1};
  }
  if(token.kind==='word'&&token.value==='NULL')return {value:null,next:at+1};
  if(token.value==='('){const inner=expression(at+1);return inner&&tokens[inner.next]?.value===')'?{value:inner.value,next:inner.next+1}:null;}
  return null;
 }
 function expression(at){let left=atom(at);if(!left)return null;while(tokens[left.next]?.value==='||'){const right=atom(left.next+1);if(!right)return null;left={value:left.value===null||right.value===null?null:String(left.value)+String(right.value),next:right.next};}return left;}
 return expression(start);
}
function validatePatterns(tokens,params,limit){
 for(let i=0;i<tokens.length;i++){
  const token=tokens[i];if(token.kind!=='word'||!['LIKE','GLOB'].includes(token.value))continue;
  const firstArg=tokens[i+1]?.value==='('?patternExpression(tokens,i+2,params):null;
  const isFunction=!!firstArg&&tokens[firstArg.next]?.value===',',result=isFunction?firstArg:patternExpression(tokens,i+1,params);
  if(!result||(isFunction&&tokens[result.next]?.value!==',')||['||','+','-','*','/','('].includes(tokens[result?.next]?.value))fail('PATTERN_UNSUPPORTED','Strict model requires a literal/bound/concatenated LIKE or GLOB pattern',{operator:token.value});
  const length=result.value===null?0:bytes(String(result.value));
  if(length>limit)fail('PATTERN_BYTES','LIKE/GLOB pattern exceeds strict byte limit',{actual:length,limit});
 }
}

export function createStrictD1Binding(database,options={}){
 const limits={...STRICT_PROFILE,...options.limits},records=new WeakMap();
 for(const [key,value]of Object.entries(limits))if(!Number.isSafeInteger(value)||value<=0)throw new TypeError('Invalid strict limit '+key);
 let hooks=options.hooks||{},disposed=false,callSequence=0,statementSequence=0,savepointSequence=0;
 const prefix='strict_'+randomUUID().replaceAll('-','');
 // TEMP triggers protect all SQL write shapes, including json_each INSERT SELECT.
 // They never inspect or rewrite a pre-existing large value during a read.
 database.exec(`CREATE TEMP TRIGGER ${prefix}_insert BEFORE INSERT ON main.ranking_state WHEN length(CAST(NEW.value AS BLOB))>=${limits.newKVBytesExclusive} BEGIN SELECT RAISE(ABORT,'STRICT_D1_KV_VALUE_LIMIT'); END;
 CREATE TEMP TRIGGER ${prefix}_update BEFORE UPDATE OF value ON main.ranking_state WHEN length(CAST(NEW.value AS BLOB))>=${limits.newKVBytesExclusive} BEGIN SELECT RAISE(ABORT,'STRICT_D1_KV_VALUE_LIMIT'); END;`);
 const changeState=()=>{metrics.measurement_sql++;return database.prepare('SELECT total_changes() AS total,changes() AS direct').get();};
 const makeMetrics=()=>({
  classification:'Offline Node SQLite application-SQL model; not D1 billing/CPU/network quotas',
  prepare_calls:0,bind_calls:0,binding_calls:0,binding_successes:0,binding_failures:0,batch_calls:0,
  sql_statement_attempts:0,sql_statements_executed:0,sql_statements_completed:0,sql_statements_failed:0,
  bound_parameters_total:0,max_bound_parameters:0,max_sql_bytes:0,
  returned_json_bytes:0,produced_statement_result_bytes:0,returned_rows:0,
  max_statement_result_bytes:0,max_binding_result_bytes:0,
  sqlite_executed_direct_changes:0,sqlite_executed_total_changes:0,
  sqlite_committed_direct_changes:0,sqlite_committed_total_changes:0,
  sqlite_rolled_back_direct_changes:0,sqlite_rolled_back_total_changes:0,
  administrative_sql:0,measurement_sql:0,fault_injection_sql:0,fault_injection_total_changes:0,
  rejected_limits:{},sql_shapes:[],trace:[]
 });
 let metrics=makeMetrics(),shapeIndex=new Map();
 const trace=event=>{if(metrics.trace.length<limits.traceLimit)metrics.trace.push(event);};
 const reject=error=>{if(error instanceof StrictBindingError)metrics.rejected_limits[error.code]=(metrics.rejected_limits[error.code]||0)+1;};
 const checked=fn=>{try{return fn();}catch(error){reject(error);throw error;}};
 const ensure=()=>{if(disposed)throw new Error('Strict binding disposed');};
 const faultContext=details=>({...details,executeFaultSQL(sql,params=[]){
  metrics.fault_injection_sql++;const before=changeState().total,result=database.prepare(sql).run(...params);metrics.fault_injection_total_changes+=changeState().total-before;return {changes:Number(result.changes)};
 }});
 const invoke=(name,details)=>{if(!hooks[name])return;const result=hooks[name](faultContext(details));if(result&&typeof result.then==='function')throw new TypeError('Fault hooks must be synchronous');};
 const administrative=sql=>{metrics.administrative_sql++;database.exec(sql);};
 const convert=error=>String(error?.message).includes('STRICT_D1_KV_VALUE_LIMIT')?new StrictBindingError('KV_VALUE_BYTES','New KV value must be smaller than strict limit',{exclusive_limit:limits.newKVBytesExclusive}):error;
 function resultSize(value,code='QUERY_RESULT_BYTES'){
  const length=jsonBytes(value);if(length>limits.maxQueryResultBytes)fail(code,'Statement result exceeds strict response byte limit',{actual:length,limit:limits.maxQueryResultBytes});return length;
 }
 function prepare(sql){
  ensure();metrics.prepare_calls++;
  return checked(()=>{
   if(typeof sql!=='string')throw new TypeError('SQL must be a string');
   const length=bytes(sql);if(length>limits.maxSQLBytes)fail('SQL_BYTES','SQL exceeds strict byte limit',{actual:length,limit:limits.maxSQLBytes});
   const parsed=tokensOf(sql);if(parsed.slots>limits.maxBindParams)fail('BIND_COUNT','SQL placeholder index exceeds strict bound parameter limit',{actual:parsed.slots,limit:limits.maxBindParams});
   function statement(params=[]){
    const result={
     bind(...next){ensure();metrics.bind_calls++;return checked(()=>{if(next.length>limits.maxBindParams)fail('BIND_COUNT','Too many bound parameters',{actual:next.length,limit:limits.maxBindParams});return statement(next);});},
     async first(column){return call('first',[result],column);},
     async all(){return call('all',[result]);},
     async run(){return call('run',[result]);}
    };
    records.set(result,{sql,params:[...params],tokens:parsed.tokens,length});return result;
   }
   return statement();
  });
 }
 function execute(record,method,context){
  const {sql,params,tokens,length}=record;metrics.sql_statement_attempts++;statementSequence++;
  checked(()=>validatePatterns(tokens,params,limits.maxLikePatternBytes));
  invoke('beforeStatement',{...context,statement_index:context.index,statement_sequence:statementSequence,sql,params});
  const before=changeState(),rows=[];let complete=false,direct=0,total=0,statement,iterator,nativeEnd;
  metrics.sql_statements_executed++;metrics.bound_parameters_total+=params.length;
  metrics.max_bound_parameters=Math.max(metrics.max_bound_parameters,params.length);metrics.max_sql_bytes=Math.max(metrics.max_sql_bytes,length);
  let shape=shapeIndex.get(sql);if(shape)shape.count++;else if(shapeIndex.size<limits.shapeLimit){shape={sql,count:1};shapeIndex.set(sql,shape);metrics.sql_shapes.push(shape);}
  try{
   statement=database.prepare(sql);
   if(method==='run'&&statement.columns().length===0){
    const native=statement.run(...params);nativeEnd=changeState();total=nativeEnd.total-before.total;direct=total?Number(native.changes):0;
   }else{
    let rowBytes=2;iterator=statement.iterate(...params);
    for(const row of iterator){
     rowBytes+=jsonBytes(row)+(rows.length?1:0);
     if(rowBytes>limits.maxQueryResultBytes)fail('QUERY_RESULT_BYTES','Rows exceed strict response byte limit',{actual_at_least:rowBytes,limit:limits.maxQueryResultBytes});
     rows.push(row);if(method==='first')break;
    }
    iterator.return?.();iterator=null;
    nativeEnd=changeState();total=nativeEnd.total-before.total;direct=total?nativeEnd.direct:0;
   }
   const result={success:true,results:rows,meta:{changes:direct}};
   const returned=method==='first'?(rows[0]??null):result;
   const length=resultSize(returned);metrics.max_statement_result_bytes=Math.max(metrics.max_statement_result_bytes,length);metrics.produced_statement_result_bytes+=length;
   complete=true;metrics.sql_statements_completed++;
   invoke('afterStatement',{...context,statement_index:context.index,statement_sequence:statementSequence,sql,params,result});
   return {result,first:rows[0]??null,rows:rows.length,bytes:length};
  }catch(original){
   metrics.sql_statements_failed++;const error=convert(original);if(!complete)reject(error);throw error;
  }finally{
   iterator?.return?.();const after=nativeEnd||changeState();total=after.total-before.total;
   // Capture the native end before afterStatement hooks, so deliberate fault
   // writes are not counted as application mutations.
   if(!nativeEnd&&total)direct=after.direct;
   metrics.sqlite_executed_direct_changes+=direct;metrics.sqlite_executed_total_changes+=total;
   context.changes.direct+=direct;context.changes.total+=total;
   trace({call:context.call_id,index:context.index,method,completed:complete,sql_bytes:length,params:params.length,sqlite_direct_changes:direct,sqlite_total_changes:total});
  }
 }
 async function call(method,statements,column){
  ensure();metrics.binding_calls++;if(method==='batch')metrics.batch_calls++;
  const call_id=++callSequence,changes={direct:0,total:0};let begun=false,savepoint;
  try{
   const inputs=statements.map(statement=>{const record=records.get(statement);if(!record)throw new TypeError('Foreign prepared statement');return record;});
   invoke('beforeCall',{call_id,method,statements:inputs.map(({sql,params})=>({sql,params}))});
   savepoint=prefix+'_'+(++savepointSequence);administrative('SAVEPOINT '+savepoint);begun=true;
   const results=inputs.map((record,index)=>execute(record,method==='batch'?'all':method,{call_id,method,index,changes}));
   let value=method==='batch'?results.map(item=>item.result):method==='first'?results[0].first:results[0].result;
   if(method==='first'&&column!==undefined&&value!==null){if(!Object.hasOwn(value,column))throw new Error('D1_COLUMN_NOTFOUND: '+column);value=value[column];}
   const length=jsonBytes(value);metrics.max_binding_result_bytes=Math.max(metrics.max_binding_result_bytes,length);
   if(length>limits.maxBindingResultBytes)fail('BINDING_RESULT_BYTES','Binding result exceeds strict response byte limit',{actual:length,limit:limits.maxBindingResultBytes});
   invoke('beforeCommit',{call_id,method,result:value});administrative('RELEASE '+savepoint);begun=false;
   metrics.sqlite_committed_direct_changes+=changes.direct;metrics.sqlite_committed_total_changes+=changes.total;
   metrics.binding_successes++;metrics.returned_json_bytes+=length;metrics.returned_rows+=results.reduce((sum,item)=>sum+item.rows,0);
   return value;
  }catch(error){
   if(begun){administrative('ROLLBACK TO '+savepoint);administrative('RELEASE '+savepoint);metrics.sqlite_rolled_back_direct_changes+=changes.direct;metrics.sqlite_rolled_back_total_changes+=changes.total;}
   metrics.binding_failures++;if(error instanceof StrictBindingError&&!['QUERY_RESULT_BYTES','KV_VALUE_BYTES','PATTERN_BYTES','PATTERN_UNSUPPORTED'].includes(error.code))reject(error);throw error;
  }
 }
 return {
  prepare,async batch(statements){if(!Array.isArray(statements))throw new TypeError('batch expects an array');return call('batch',statements);},
  snapshotMetrics(){return structuredClone({...metrics,limits});},
  resetMetrics(){metrics=makeMetrics();shapeIndex=new Map();},
  setFaultHooks(next={}){hooks=next;},
  dispose(){if(disposed)return;database.exec(`DROP TRIGGER IF EXISTS temp.${prefix}_insert;DROP TRIGGER IF EXISTS temp.${prefix}_update;`);disposed=true;}
 };
}
