import path from 'node:path';
import {createHash} from 'node:crypto';
const quoteWindows=value=>'"'+value.replace(/(\\*)"/g,'$1$1\\"').replace(/(\\+)$/,'$1$1')+'"';
const quotePowerShell=value=>"'"+value.replace(/'/g,"''")+"'";
export function windowsPowerShellScript(text){if(typeof text!=='string')throw new Error('PowerShell script text required');return '\ufeff'+text.replace(/^\ufeff+/,'').replace(/\r\n|\r|\n/g,'\r\n');}
export function buildWindowsLoginPlan(config,{userSID,nodePath}={}){
 if(!/^S-1-\d+(?:-\d+)+$/.test(userSID||'')||!path.isAbsolute(nodePath||''))throw new Error('Explicit current-user SID and absolute Node path required');
 const task_name='DramaPulse-'+createHash('sha256').update(userSID+'\0'+config.package_root+'\0'+config.data_dir).digest('hex').slice(0,20);
 const argv=[path.join(config.package_root,'scripts/runtime-manager.mjs'),'run','--package-root',config.package_root,'--data-dir',config.data_dir,'--port',String(config.port),'--entry',config.entry];
 return {schema:'dramapulse-login-plan-v1',task_name,userSID,principal:{LogonType:'Interactive',RunLevel:'Limited'},action:{Execute:nodePath,Arguments:argv.map(quoteWindows).join(' '),WorkingDirectory:config.package_root,argument_array:argv},trigger:{kind:'AtLogOn',User:userSID},settings:{ExecutionTimeLimit:'PT0S',MultipleInstances:'IgnoreNew',RestartCount:3,RestartInterval:'PT1M',DisallowStartIfOnBatteries:false,StopIfGoingOnBatteries:false,RunOnlyIfNetworkAvailable:false,WakeToRun:false,Hidden:false},registration_performed:false,console_visibility:'Requires actual Windows launch check; TaskSettings.Hidden does not hide the process console'};
}
export function renderRegistrationScript(plan){
 if(plan?.schema!=='dramapulse-login-plan-v1'||plan.principal?.LogonType!=='Interactive'||plan.principal?.RunLevel!=='Limited')throw new Error('Invalid local login plan');
 return windowsPowerShellScript("$ErrorActionPreference = 'Stop'\r\n"+
  '$v12Name = '+quotePowerShell(plan.task_name)+'\r\n'+
  "if (Get-ScheduledTask -TaskName $v12Name -ErrorAction SilentlyContinue) { throw 'Task name already exists; inspect ownership before any update.' }\r\n"+
  '$v12Principal = New-ScheduledTaskPrincipal -UserId '+quotePowerShell(plan.userSID)+' -LogonType Interactive -RunLevel Limited\r\n'+
  '$v12Action = New-ScheduledTaskAction -Execute '+quotePowerShell(plan.action.Execute)+' -Argument '+quotePowerShell(plan.action.Arguments)+' -WorkingDirectory '+quotePowerShell(plan.action.WorkingDirectory)+'\r\n'+
  '$v12Settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable\r\n'+
  '$v12Trigger = New-ScheduledTaskTrigger -AtLogOn -User '+quotePowerShell(plan.userSID)+'\r\n'+
  'Register-ScheduledTask -TaskName $v12Name -Principal $v12Principal -Action $v12Action -Settings $v12Settings -Trigger $v12Trigger | Out-Null\r\n');
}
