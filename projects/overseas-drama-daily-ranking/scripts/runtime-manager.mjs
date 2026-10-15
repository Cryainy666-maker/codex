import fs from 'node:fs/promises';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {randomUUID} from 'node:crypto';
import {pathToFileURL,fileURLToPath} from 'node:url';
import {format} from 'node:util';
import {assertNode24,resolveRuntimeConfig,readRuntimeState,readDesired,writeDesired,requestRuntime,runtimeFiles,portInUse,identityMatches} from './runtime-control.mjs';
import {createRuntimeLogger,setRuntimeLogger} from './runtime-log.mjs';
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
export async function runtimeStatus(config){const state=await readRuntimeState(config);if(!state)return {status:'stopped',reason:'no_control_state'};for(let attempt=0;attempt<4;attempt++){try{const result=await requestRuntime(state);return {status:result.phase,identity:result.identity,stop_deadline_ms:result.stop_deadline_ms};}catch(error){if(error.code==='ECONNREFUSED')return {status:'stopped',reason:'stale_control_state'};if(error.code!=='ECONNRESET'||attempt===3)throw error;await delay(60);}}}
export async function startRuntime(config,{nodePath=process.execPath,startTimeoutMs=10000}={}){
 assertNode24();const first=await runtimeStatus(config);if(first.status==='ready')return {status:'already_running',identity:first.identity};if(first.status==='stopping')throw new Error('Runtime is stopping');
 if(await portInUse(config.port)){const second=await runtimeStatus(config);if(second.status==='ready')return {status:'already_running',identity:second.identity};if(second.status!=='starting')throw Object.assign(new Error('Public port is occupied by another or unidentified process'),{code:'PORT_CONFLICT'});}
 await writeDesired(config,true);
 if(first.status!=='starting'){
  const executable=await fs.realpath(path.resolve(nodePath));
  const args=[fileURLToPath(import.meta.url),'run','--package-root',config.package_root,'--data-dir',config.data_dir,'--port',String(config.port),'--entry',config.entry,'--instance-id',randomUUID()];
  const child=spawn(executable,args,{cwd:config.package_root,detached:true,windowsHide:true,stdio:'ignore'});
  await new Promise((resolve,reject)=>{child.once('spawn',resolve);child.once('error',reject);});child.unref();
 }
 const deadline=Date.now()+startTimeoutMs;while(Date.now()<deadline){const state=await runtimeStatus(config);if(state.status==='ready')return {status:'started',identity:state.identity};await delay(80);}
 throw Object.assign(new Error('Runtime did not become ready; inspect bounded runtime log'),{code:'START_TIMEOUT'});
}
export async function stopRuntime(config,{timeoutMs=20000}={}){
 const current=await runtimeStatus(config);if(current.status==='stopped'){await writeDesired(config,false);return {status:'already_stopped'};}
 const state=await readRuntimeState(config);if(!state)throw new Error('Runtime control state disappeared');if(!identityMatches(state.identity,current.identity))throw new Error('Runtime instance changed before stop');await requestRuntime(state,'POST','/stop');
 const deadline=Date.now()+timeoutMs;while(Date.now()<deadline){try{const next=await runtimeStatus(config);if(next.status==='stopped')return {status:'stopped',instance_id:current.identity.instance_id};if(next.identity.instance_id!==current.identity.instance_id)throw new Error('Runtime instance changed during stop');}catch(error){if(error.code==='ECONNREFUSED')return {status:'stopped',instance_id:current.identity.instance_id};throw error;}await delay(80);}
 throw Object.assign(new Error('Runtime stop deadline elapsed; no PID-based kill was attempted'),{code:'STOP_TIMEOUT'});
}
export async function runConfiguredRuntime(config,{instanceId}={}){
 assertNode24();const desired=await readDesired(config);if(!desired?.enabled)return {status:'disabled'};
 const logger=createRuntimeLogger(runtimeFiles(config.data_dir).logs,{deferred:true});setRuntimeLogger(logger);
 for(const [name,level]of [['log','info'],['info','info'],['warn','warn'],['error','error']])console[name]=(...args)=>{try{return logger.write(level,'console',{message:format(...args)});}catch{return false;}};
 process.env.DRAMAPULSE_RUNTIME_MANAGED='1';process.env.DRAMAPULSE_RUNTIME_PACKAGE_ROOT=config.package_root;process.env.DRAMAPULSE_RUNTIME_ENTRY=config.entry;process.env.DRAMAPULSE_DATA_DIR=config.data_dir;process.env.DRAMAPULSE_PORT=String(config.port);process.env.DRAMAPULSE_RUNTIME_INSTANCE_ID=instanceId||randomUUID();
 logger.write('info','runtime_bootstrap',{package_root:config.package_root,data_dir:config.data_dir,port:config.port});
 try{await import(pathToFileURL(path.join(config.package_root,config.entry)).href);}catch(error){logger.write('error','runtime_bootstrap_failed',{code:error.code||'BOOTSTRAP_FAILED'});try{process.stderr.write(JSON.stringify({error:error.code||'BOOTSTRAP_FAILED',detail:'Runtime bootstrap refused; inspect runtime status and bounded log'})+'\n');}catch{}process.exit(1);}
 return {status:'running',pid:process.pid};
}
function parse(argv){const [command,...rest]=argv,options={};for(let i=0;i<rest.length;i+=2){if(!['--package-root','--data-dir','--port','--entry','--node','--instance-id'].includes(rest[i])||!rest[i+1]||Object.hasOwn(options,rest[i]))throw new Error('Invalid runtime arguments');options[rest[i]]=rest[i+1];}return {command,options};}
export async function runtimeCLI(argv){const {command,options}=parse(argv);if(!['start','status','stop','run'].includes(command))throw new Error('Use start/status/stop/run');const packageRoot=await fs.realpath(options['--package-root']||path.resolve(import.meta.dirname,'..')),dataDir=path.resolve(options['--data-dir']||path.join(packageRoot,'data'));if(command==='status'||command==='stop'){try{await fs.stat(dataDir);}catch(error){if(error.code==='ENOENT')return {status:command==='stop'?'already_stopped':'stopped',reason:'data_directory_not_initialized'};throw error;}}const config=await resolveRuntimeConfig({package_root:packageRoot,data_dir:dataDir,port:options['--port'],entry:options['--entry']},{create:command==='start'});if(command==='start')return startRuntime(config,{nodePath:options['--node']});if(command==='status')return runtimeStatus(config);if(command==='stop')return stopRuntime(config);return runConfiguredRuntime(config,{instanceId:options['--instance-id']});}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url))runtimeCLI(process.argv.slice(2)).then(result=>console.log(JSON.stringify(result))).catch(error=>{console.error(JSON.stringify({error:error.code||'RUNTIME_REFUSED',detail:error.message}));process.exitCode=1;});
