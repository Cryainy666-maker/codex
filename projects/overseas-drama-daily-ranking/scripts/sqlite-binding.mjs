export function sqliteBinding(database,{canWrite=()=>true}={}){
 if(typeof canWrite!=='function')throw new Error('SQLite写入许可无效');
 const requireWrite=()=>{if(canWrite()!==true)throw Object.assign(new Error('本机服务正在停止，拒绝新的业务写入'),{code:'RUNTIME_STOPPING'});};
 // first/all are read-only SELECT/CTE SELECT call sites in this application.
 // Every DML, including acquisition and cleanup, must use run/runSync/batch.
 const statement=query=>({bind(...args){const runSync=()=>{requireWrite();const result=database.prepare(query).run(...args);return {meta:{changes:Number(result.changes)}};};return {async first(){return database.prepare(query).get(...args)||null;},async all(){return {results:database.prepare(query).all(...args)};},async run(){return runSync();},runSync};}});
 return {prepare:statement,async batch(queries){requireWrite();database.exec('BEGIN IMMEDIATE');try{const results=queries.map(query=>query.runSync());database.exec('COMMIT');return results;}catch(error){database.exec('ROLLBACK');throw error;}}};
}
