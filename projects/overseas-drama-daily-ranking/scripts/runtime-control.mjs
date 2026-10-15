import http from 'node:http';
import net from 'node:net';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash,randomUUID,randomBytes,timingSafeEqual} from 'node:crypto';
import {getRuntimeLogger} from './runtime-log.mjs';

export const RUNTIME_SCHEMA='dramapulse-runtime-v1';
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;
const SECRET_HEX=/^[a-f0-9]{64}$/;
export function runtimeSecretMatches(candidate,expected){
 try{if(typeof candidate!=='string'||typeof expected!=='string'||!SECRET_HEX.test(candidate)||!SECRET_HEX.test(expected))return false;const given=Buffer.from(candidate,'hex'),known=Buffer.from(expected,'hex');return given.byteLength===32&&given.byteLength===known.byteLength&&timingSafeEqual(given,known);}catch{return false;}
}
export const normalizedPath=value=>process.platform==='win32'?path.normalize(value).toLowerCase():path.normalize(value);
export const samePath=(a,b)=>typeof a==='string'&&typeof b==='string'&&normalizedPath(a)===normalizedPath(b);
export const controlPortFor=dataDir=>41000+createHash('sha256').update('dramapulse-control-v1\0'+normalizedPath(dataDir)).digest().readUInt32BE(0)%20000;
export const runtimeFiles=dataDir=>({directory:path.join(dataDir,'.dramapulse-runtime'),state:path.join(dataDir,'.dramapulse-runtime/instance.json'),desired:path.join(dataDir,'.dramapulse-runtime/desired.json'),logs:path.join(dataDir,'.dramapulse-runtime/logs')});
export function assertNode24(version=process.versions.node){const match=/^v?(\d+)\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$/.exec(version);if(!match||Number(match[1])<24)throw new Error('Node.js 24 or newer is required');return Number(match[1]);}
export async function resolveRuntimeConfig(input,{create=false}={}){
 assertNode24();const package_root=await fs.realpath(path.resolve(input.package_root));const requested=path.resolve(input.data_dir||path.join(package_root,'data'));if(create)await fs.mkdir(requested,{recursive:true});const data_dir=await fs.realpath(requested),port=Number(input.port||5173),entry=input.entry||'scripts/start-runtime.mjs';
 if(!Number.isInteger(port)||port<1024||port>65535||port===controlPortFor(data_dir))throw new Error('Invalid runtime port');
 if(typeof entry!=='string'||path.isAbsolute(entry)||entry.includes('\\')||entry.split('/').some(part=>!part||part==='.'||part==='..'))throw new Error('Invalid runtime entry');
 const fullEntry=await fs.realpath(path.join(package_root,entry)),relative=path.relative(package_root,fullEntry);if(relative==='..'||relative.startsWith('..'+path.sep)||path.isAbsolute(relative))throw new Error('Runtime entry escaped package');
 return {package_root,data_dir,port,entry};
}
export const configMatches=(a,b)=>!!a&&!!b&&samePath(a.package_root,b.package_root)&&samePath(a.data_dir,b.data_dir)&&a.port===b.port&&a.entry===b.entry;
export function identityMatches(a,b){return configMatches(a,b)&&a.schema===RUNTIME_SCHEMA&&b.schema===RUNTIME_SCHEMA&&UUID.test(a.instance_id)&&a.instance_id===b.instance_id&&a.pid===b.pid&&a.started_at===b.started_at&&samePath(a.node_path,b.node_path)&&a.control_port===b.control_port;}
export async function atomicRuntimeJSON(file,value){await fs.mkdir(path.dirname(file),{recursive:true});const temp=file+'.pending-'+randomUUID();try{await fs.writeFile(temp,JSON.stringify(value),{flag:'wx',mode:0o600});await fs.rename(temp,file);}finally{await fs.unlink(temp).catch(error=>{if(error.code!=='ENOENT')throw error;});}}
export async function readDesired(config){const file=runtimeFiles(config.data_dir).desired;try{const desired=JSON.parse(await fs.readFile(file,'utf8'));if(desired.schema!=='dramapulse-desired-v1'||!configMatches(desired,config)||typeof desired.enabled!=='boolean')throw new Error('Runtime desired-state identity conflict');return desired;}catch(error){if(error.code==='ENOENT')return null;throw error;}}
export async function writeDesired(config,enabled){await readDesired(config);return atomicRuntimeJSON(runtimeFiles(config.data_dir).desired,{schema:'dramapulse-desired-v1',...config,enabled,updated_at:new Date().toISOString()});}
export async function readRuntimeState(config){
 try{const value=JSON.parse(await fs.readFile(runtimeFiles(config.data_dir).state,'utf8')),id=value.identity;if(value.schema!==RUNTIME_SCHEMA||!configMatches(id,config)||id.schema!==RUNTIME_SCHEMA||!UUID.test(id.instance_id)||!Number.isSafeInteger(id.pid)||id.pid<1||!Number.isFinite(Date.parse(id.started_at))||id.control_port!==controlPortFor(config.data_dir)||!/^([a-f0-9]{64})$/.test(value.secret))throw new Error('Runtime control-file identity conflict');return value;}catch(error){if(error.code==='ENOENT')return null;throw Object.assign(new Error('Runtime control-file identity conflict'),{code:'RUNTIME_STATE_CONFLICT'});}
}
export async function requestRuntime(state,method='GET',endpoint='/health'){
 const port=state.identity.control_port,body=method==='POST'?JSON.stringify({instance_id:state.identity.instance_id}):null;
 return new Promise((resolve,reject)=>{const request=http.request({hostname:'127.0.0.1',port,path:endpoint,method,headers:{host:'127.0.0.1:'+port,origin:'http://127.0.0.1:'+port,...(body?{'Content-Type':'application/json','Content-Length':Buffer.byteLength(body),'X-DramaPulse-Control':state.secret}:{})}},response=>{let bytes=0;const chunks=[];response.on('error',reject);response.on('data',chunk=>{bytes+=chunk.length;if(bytes>16384)request.destroy(new Error('Runtime response limit'));else chunks.push(chunk);});response.on('end',()=>{try{const result=JSON.parse(Buffer.concat(chunks).toString('utf8'));if(response.statusCode!==200&&response.statusCode!==202)throw new Error('Runtime refused control request ('+response.statusCode+')');if(!identityMatches(result.identity,state.identity))throw new Error('Runtime response identity conflict');resolve(result);}catch(error){reject(error);}});});const timeout=setTimeout(()=>request.destroy(new Error('Runtime control timeout')),1500);request.on('close',()=>clearTimeout(timeout));request.on('error',reject);if(body)request.write(body);request.end();});
}
export async function portInUse(port){return new Promise(resolve=>{const socket=net.createConnection({host:'127.0.0.1',port});socket.setTimeout(400);socket.once('connect',()=>{socket.destroy();resolve(true);});socket.once('error',()=>{socket.destroy();resolve(false);});socket.once('timeout',()=>{socket.destroy();resolve(true);});});}
export async function createRuntimeControl({package_root=process.env.DRAMAPULSE_RUNTIME_PACKAGE_ROOT,data_dir=process.env.DRAMAPULSE_DATA_DIR,port=process.env.DRAMAPULSE_PORT,entry=process.env.DRAMAPULSE_RUNTIME_ENTRY||'scripts/start-runtime.mjs',stopDeadlineMs=15000,onStop=async()=>{},exit=code=>process.exit(code),logger=getRuntimeLogger()}={}){
 const config=await resolveRuntimeConfig({package_root,data_dir,port,entry},{create:true});if(!Number.isInteger(stopDeadlineMs)||stopDeadlineMs<200||stopDeadlineMs>120000)throw new Error('Invalid stop deadline');
 const supplied=process.env.DRAMAPULSE_RUNTIME_INSTANCE_ID,identity={schema:RUNTIME_SCHEMA,...config,instance_id:UUID.test(supplied||'')?supplied:randomUUID(),pid:process.pid,node_path:await fs.realpath(process.execPath),started_at:new Date().toISOString(),control_port:controlPortFor(config.data_dir)};
 const secret=randomBytes(32).toString('hex');let loggingFailed=false;try{logger?.registerSecret(secret);}catch{loggingFailed=true;}
 const log=(level,event,detail)=>{try{logger?.write(level,event,detail);}catch{loggingFailed=true;}};
 let phase='starting',closing=false,deadline=null;const controller=new AbortController(),files=runtimeFiles(config.data_dir);
 const health=()=>{try{if(logger?.stats?.().failures>0)loggingFailed=true;}catch{loggingFailed=true;}return {identity,phase,stop_deadline_ms:stopDeadlineMs,logging_failed:loggingFailed};};
 async function removeOwnState(){const current=await readRuntimeState(config).catch(()=>null);if(current&&identityMatches(current.identity,identity)&&current.secret===secret)await fs.unlink(files.state).catch(error=>{if(error.code!=='ENOENT')throw error;});}
 async function close(){if(closing)return;closing=true;try{logger?.deactivate?.();}catch{loggingFailed=true;}await new Promise(resolve=>{server.close(resolve);server.closeIdleConnections();});await removeOwnState();clearTimeout(deadline);}
 async function stop(){if(phase==='stopping')return;phase='stopping';log('info','runtime_stop_requested',{instance_id:identity.instance_id});controller.abort(new Error('Runtime stopping'));
  deadline=setTimeout(()=>{log('error','runtime_stop_deadline',{instance_id:identity.instance_id});exit(2);},stopDeadlineMs);
  try{await onStop({signal:controller.signal,deadline_at:Date.now()+stopDeadlineMs});await close();log('info','runtime_stopped',{instance_id:identity.instance_id});exit(0);}catch{log('error','runtime_stop_failed',{code:'STOP_FAILED'});try{await close();}catch{log('error','runtime_control_close_failed',{code:'CLOSE_FAILED'});}exit(2);}
 }
 const dispatchStop=()=>{void stop().catch(()=>{log('error','runtime_stop_dispatch_failed',{code:'STOP_FAILED'});exit(2);});};
 async function handleRequest(request,send){
  const expectedHost='127.0.0.1:'+identity.control_port,expectedOrigin='http://'+expectedHost;
  if(request.socket.remoteAddress!=='127.0.0.1'||request.headers.host!==expectedHost||request.headers.origin&&request.headers.origin!==expectedOrigin){send(403,{error:'Local runtime origin required'});return;}
  if(request.method==='GET'&&request.url==='/health'){send(200,health());return;}
  if(request.method!=='POST'||request.url!=='/stop'){send(405,{error:'Runtime method refused'});return;}
  const token=request.headers['x-dramapulse-control'];if(request.headers.origin!==expectedOrigin||!runtimeSecretMatches(token,secret)){send(403,{error:'Runtime authorization refused'});return;}
  try{let count=0;const chunks=[];for await(const chunk of request){count+=chunk.length;if(count>1024){send(413,{error:'Runtime body limit'});return;}chunks.push(chunk);}const body=JSON.parse(Buffer.concat(chunks));if(!body||Array.isArray(body)||Object.keys(body).length!==1||body.instance_id!==identity.instance_id){send(409,{error:'Runtime request identity conflict'});return;}}catch{send(400,{error:'Invalid runtime body'});return;}
  try{await writeDesired(config,false);}catch{send(409,{error:'Runtime desired-state conflict'});return;}send(202,health());setImmediate(dispatchStop);
 }
 const server=http.createServer((request,response)=>{
  request.on('error',()=>{});response.on('error',()=>{});
  const send=(status,value)=>{if(response.destroyed||response.writableEnded)return;try{const body=JSON.stringify(value);response.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','Connection':'close'});response.end(body);}catch{response.destroy();}};
  void handleRequest(request,send).catch(()=>{log('error','runtime_control_request_failed',{code:'CONTROL_REQUEST_FAILED'});send(500,{error:'Runtime control request failed'});});
 });
 server.headersTimeout=5000;server.requestTimeout=5000;
 server.on('clientError',(_error,socket)=>{socket.once('error',()=>{});try{if(socket.writable)socket.end('HTTP/1.1 400 Bad Request\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');else socket.destroy();}catch{socket.destroy();}});
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen({host:'127.0.0.1',port:identity.control_port,exclusive:true},resolve);});
 try{const previous=await readRuntimeState(config);if(previous&&!configMatches(previous.identity,config))throw new Error('Existing control state belongs to another runtime');await atomicRuntimeJSON(files.state,{schema:RUNTIME_SCHEMA,identity,secret});}catch(error){await new Promise(resolve=>server.close(resolve));throw error;}
 try{if(logger?.activate?.()===false)loggingFailed=true;}catch{loggingFailed=true;}
 log('info','runtime_control_started',{instance_id:identity.instance_id,public_port:config.port});
 return {identity,shutdownSignal:controller.signal,health,markReady(){if(phase!=='starting')throw new Error('Runtime is not starting');phase='ready';},close,requestStop:stop};
}
