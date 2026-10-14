export function sqliteBinding(database){
 const statement=query=>({bind(...args){const runSync=()=>{const result=database.prepare(query).run(...args);return {meta:{changes:Number(result.changes)}};};return {async first(){return database.prepare(query).get(...args)||null;},async all(){return {results:database.prepare(query).all(...args)};},async run(){return runSync();},runSync};}});
 return {prepare:statement,async batch(queries){database.exec('BEGIN IMMEDIATE');try{const results=queries.map(query=>query.runSync());database.exec('COMMIT');return results;}catch(error){database.exec('ROLLBACK');throw error;}}};
}
