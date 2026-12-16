import {ID as qobuzID} from '../../../frontend/src/extensions/qobuz_downloader/index.js'
import {ID as metadataID} from '../../../frontend/src/extensions/online_metadata_manager/index.js'
import {SettingsAction} from '../../../frontend/src/extensions/extension-contracts.js'
import {MetadataAction} from '../../../frontend/src/extensions/shared/catalog/contracts.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {loadExtensions,registeredPages,registeredActions,extensionName,pageContext} from '../../../frontend/src/extensions/registry.js'
import {extensionEntries} from '../fixtures/extension-fixture.mjs'
await loadExtensions(await extensionEntries())

import {activeStates,writeStates,publishStates,stepFor,queueRows} from '../../../frontend/src/extensions/qobuz_downloader/workspace.js'
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const source=async name=>(await readFile(new URL('../../../frontend/src/extensions/'+(name==='QobuzSettings'?'shared/catalog/providers/qobuz/Settings.vue':'qobuz_downloader/'+name+'.vue'),import.meta.url),'utf8')).match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
async function fixture(name,vars,dispatch,extra={}){
  let mounted,unmounted;const emitted=[]
  const props={...extra.props}
  if(name==='QobuzSettings'){
    const path=props.metadataOnly?'online_metadata_manager/MetadataSettings.vue':'qobuz_downloader/QobuzPage.vue'
    const text=await readFile(new URL('../../../frontend/src/extensions/'+path,import.meta.url),'utf8')
    const name=props.metadataOnly?'providerRequest':'call'
    const definition=text.split('\n').find(line=>line.startsWith('const '+name+'='))
    assert.ok(definition);assert.match(text,props.metadataOnly?/providerRequest\(entry.provider,action,params,signal\)/:/:request="call"/)
    const request=new Function('ID','dispatch','controller','SettingsAction','MetadataAction',definition+';return '+name)(props.metadataOnly?metadataID:qobuzID,dispatch,new AbortController(),SettingsAction,MetadataAction)
    props.request=props.metadataOnly?(action,params,signal)=>request('qobuz',action,params,signal):request
  }
  const deps={ID:qobuzID,SettingsAction,MetadataAction,ref,computed,inject:()=>ref(null),activeStates,writeStates,publishStates,stepFor,queueRows,onMounted:f=>mounted=f,onBeforeUnmount:f=>unmounted=f,dispatch,
    defineProps:()=>props,defineExpose:()=>{},defineEmits:()=> (...a)=>emitted.push(a),
    useLibrary:()=>({start:async()=>{},fail:()=>{}}),useRouter:()=>({push:()=>{}}),setTimeout:()=>0,clearTimeout:()=>{},...extra.deps}
  const state=new Function(...Object.keys(deps),await source(name)+'\nreturn {'+vars+'}')(...Object.values(deps))
  return {state,mounted,unmounted,emitted}
}
test('Qobuz download size formatter imports link against real modules',async()=>{
  const page=new URL('../../../frontend/src/extensions/qobuz_downloader/QobuzPage.vue',import.meta.url)
  const text=await readFile(page,'utf8')
  const imports=[...text.matchAll(/^import\s+\{[^}]+\}\s+from\s+['"](\.\.\/\.\.\/(?:shared\/format\/media|features\/folders\/folder-data)\.js)['"]/gm)]
  assert.ok(imports.length)
  // Evaluate the real import statements: a removed named export fails ESM linking,
  // unlike the script fixture below which strips imports before evaluating setup.
  const linked=imports.map(([statement,path])=>statement.replace(path,new URL(path,page).href)).join('\n')
  await import('data:text/javascript,'+encodeURIComponent(linked))
  assert.ok(imports.every(([,path])=>path==='../../shared/format/media.js'))
  const {byteSize}=await import(new URL('../../shared/format/media.js',page))
  assert.equal(byteSize(0),'0 B')
  assert.equal(byteSize(1024),'1.0 KiB')
  assert.equal(byteSize(10485760),'10.0 MiB')
  assert.equal(byteSize(1073741824),'1.0 GiB')
  assert.equal(byteSize(undefined),'—')
  for(const field of ['t.progress.bytes','t.progress.total','t.progress.speed','t.actual.size'])assert.ok(text.includes(`byteSize(${field})`))
})
test('Qobuz is a context-free independently managed navigation page',()=>{
  const [page]=registeredPages(['qobuz_downloader']);assert.equal(page.path,'/extensions/qobuz_downloader/download');assert.equal(page.navigation,true)
  assert.deepEqual(pageContext(page,{}),{});assert.equal(extensionName('qobuz_downloader'),'Qobuz Downloader');assert.deepEqual(registeredActions(['qobuz_downloader'],'album.actions'),[])
  assert.equal(registeredPages(['demo']).some(p=>p.extensionId==='qobuz_downloader'),false)
})
test('page downloads only explicitly selected tracks and never cancels on unmount',async()=>{
  const calls=[];let pending
  const dispatch=async(id,action,params,signal)=>{calls.push({id,action,params,signal});if(action==='settings.get')return {app_id:'123456789',has_secret:true,has_token:true};if(action==='task.list')return [];if(action==='task.start')return {id:'j'};if(action==='album.preview')return new Promise(resolve=>pending=resolve);throw Error(action)}
  const {state,mounted,unmounted}=await fixture('QobuzPage','target,preview,selected,format,focusId,busy,lookup,start,invalidate,toggle,refreshTasks,newTask',dispatch)
  await mounted();state.target.value='album';const lookup=state.lookup();pending({previewId:'a',album:{streamable:true},tracks:[{id:'1',streamable:true},{id:'2',streamable:true},{id:'3',streamable:false}]});await lookup
  assert.deepEqual(state.selected.value,['1','2']);state.toggle('2',false);state.format.value=6;await state.start();assert.equal(state.focusId.value,'j');assert.deepEqual(calls.find(c=>c.action==='task.start').params,{previewId:'a',trackIds:['1'],formatId:6})
  await state.newTask();state.target.value='another';const late=state.lookup();state.invalidate();pending({previewId:'late',tracks:[]});await late;assert.equal(state.preview.value,null)
  unmounted();assert.equal(calls.every(c=>c.signal.aborted),true);assert.equal(calls.some(c=>c.action==='task.pause'),false)
})
test('settings keep cached token masked and require explicit secret candidate selection',async()=>{
  const calls=[];const dispatch=async(id,action,params)=>{calls.push({id,action,params});if(action==='settings.get')return {app_id:'123456789',has_secret:true,has_token:true,max_retries:5,retry_delay:2};if(action==='settings.discover')return params.field==='app_id'?{app_id:'987654321'}:{candidates:[{label:'a',value:'first'},{label:'b',value:'second'}]};if(action==='settings.test')return {language:'ja'};if(action==='settings.save')return {app_id:params.app_id,has_secret:true,has_token:true};throw Error(action)}
  const {state,mounted,unmounted,emitted}=await fixture('QobuzSettings','form,saved,candidates,candidate,discover,selectSecret,params,test,save,status',dispatch,{props:{target:'album'}})
  await mounted();assert.equal(state.form.value.token,'');assert.equal('token' in state.params(),false)
  await state.discover('app_id');assert.equal(state.form.value.app_id,'987654321');await state.discover('app_secret');assert.equal(state.form.value.app_secret,'');assert.equal(state.candidates.value.length,2)
  state.selectSecret('b');assert.equal(state.params().app_secret,'second');await state.test();assert.match(state.status.value,/ja/);await state.save();assert.equal(calls.at(-1).action,'settings.save');assert.equal('token' in calls.at(-1).params,false);assert.deepEqual(emitted.map(e=>e[0]),['saved','close']);unmounted()
})
test('publication uses the shared picker selection and only requests metadata on click',async()=>{
  const calls=[],coreCalls=[];const job={id:'j',folder:'Artist - Album (2026) [Qobuz] [FLAC 16-44]',cleanup:true,tracks:[{id:'1',filename:'01-Title',defaultFilename:'01-Title'}],plan:null}
  const libraries=[{id:'off',online:false},{id:'r',online:true,path:'/music',name:'Music'}]
  const api=async(path,method,data,signal)=>{coreCalls.push({path,signal});assert.equal(path,'/stats');return {libraries}}
  const dispatch=async(id,action,params)=>{calls.push({id,action,params});if(action==='task.publish')return {id:'j'};if(action==='track.metadata')return {tags:[{key:'TITLE',value:'Title'}]};throw Error(action)}
  const {state,mounted,unmounted,emitted}=await fixture('QobuzPublish','task,libraries,destination,folder,names,cleanup,publish,resetNames,showMetadata,metadata,saveDraft',dispatch,{props:{job},deps:{api}})
  await mounted();assert.deepEqual(state.destination.value,{library_id:'r',rel:''});assert.equal(coreCalls.length,1);assert.equal(calls.length,0);await state.showMetadata('1');assert.equal(state.metadata.value.tags[0].value,'Title');await state.showMetadata('1');assert.equal(calls.filter(c=>c.action==='track.metadata').length,1);state.destination.value={library_id:'r',rel:'Japanese'};state.names.value['1']='01-Edited';state.folder.value='New';state.cleanup.value=false;await state.publish()
  assert.deepEqual(calls.at(-1).params,{taskId:'j',library_id:'r',rel:'Japanese',folder:'New',names:{'1':'01-Edited'},cleanup:false});assert.deepEqual(emitted.map(e=>e[0]),['draft','submitting','published','submitting']);unmounted();assert.equal(coreCalls[0].signal.aborted,true)
  const previous={...job,plan:{library_id:'r',rel:'Saved'}};const restored=await fixture('QobuzPublish','destination',dispatch,{props:{job:previous},deps:{api}});await restored.mounted();assert.deepEqual(restored.state.destination.value,{library_id:'r',rel:'Saved'});restored.unmounted()
})


test('Qobuz task polling runs only for active jobs and restarts after explicit refresh',async()=>{
  let rows=[],next=0,listCalls=0;const timers=new Map()
  const dispatch=async(id,action)=>{if(action==='settings.get')return {app_id:'123456789',has_secret:true,has_token:true};if(action==='task.list'){listCalls++;return rows}if(action==='task.resume'){rows=[{id:'a',state:'queued'}];return {id:'a'}}throw Error(action)}
  const {state,mounted,unmounted}=await fixture('QobuzPage','jobs,refreshTasks,taskAction',dispatch,{deps:{setTimeout:f=>{const id=++next;timers.set(id,f);return id},clearTimeout:id=>timers.delete(id)}})
  const tick=async()=>{assert.equal(timers.size,1);const [id,fn]=timers.entries().next().value;timers.delete(id);await fn()}
  await mounted();assert.equal(listCalls,1);assert.equal(timers.size,0)
  for(const status of ['paused','awaiting','download_failed','publish_failed','completed']){rows=[{id:'a',state:status}];await state.refreshTasks();assert.equal(timers.size,0)}
  await state.taskAction({id:'a'},'task.resume');assert.equal(timers.size,1)
  for(const status of ['downloading','pausing','publish_queued','publishing']){rows=[{id:'a',state:status}];await tick();assert.equal(timers.size,1)}
  rows=[{id:'a',state:'completed'}];await tick();assert.equal(timers.size,0)
  rows=[{id:'a',state:'queued'}];await state.refreshTasks();await state.refreshTasks();assert.equal(timers.size,1)
  unmounted();assert.equal(timers.size,0);const count=listCalls;await state.refreshTasks();assert.equal(listCalls,count)
})

test('Qobuz settings pass unsaved proxy to discovery and test, and persist or clear on save',async()=>{
  const calls=[],proxy='socks5h://127.0.0.1:7891';const dispatch=async(id,action,params)=>{calls.push({action,params});if(action==='settings.get')return {app_id:'123456789',proxy:'http://127.0.0.1:7890',has_token:true,has_secret:true,max_retries:5,retry_delay:2};if(action==='settings.discover')return {app_id:'123456789'};if(action==='settings.test')return {language:'ja'};if(action==='settings.save')return params;throw Error(action)}
  const {state,mounted}=await fixture('QobuzSettings','form,discover,test,save',dispatch)
  await mounted();assert.equal(state.form.value.proxy,'http://127.0.0.1:7890');state.form.value.proxy=proxy
  await state.discover('app_id');assert.equal(calls.at(-1).params.proxy,proxy)
  await state.test();assert.equal(calls.at(-1).params.proxy,proxy)
  await state.save();assert.equal(calls.at(-1).params.proxy,proxy)
  state.form.value.proxy='';await state.save();assert.equal(calls.at(-1).params.proxy,'')
})

 test('stepper and 100-track queue keep stable identities and completed tracks last',()=>{
 const tracks=Array.from({length:100},(_,i)=>({id:String(i),title:'Same title',actual:i<2?{bits:16,rate:44100}:null}));const job={state:'downloading',tracks,completed:2,progress:{trackId:'2',bytes:50,total:100}};
 assert.equal(stepFor(null),0);assert.equal(stepFor(job),1);assert.equal(stepFor({...job,state:'awaiting'}),2);assert.equal(stepFor({...job,state:'completed'}),3);
 let rows=queueRows(job);assert.equal(rows.length,100);assert.equal(rows[0].id,'2');assert.equal(rows[0].status,'active');assert.deepEqual(rows.slice(-2).map(t=>t.id),['0','1']);
 tracks[2].actual={bits:16,rate:44100};job.progress=null;rows=queueRows(job);assert.equal(rows.length,100);assert.deepEqual(rows.slice(-3).map(t=>t.id),['0','1','2']);
 assert.equal(queueRows({...job,state:'publishing',completed:1})[0].id,'1');assert.ok(queueRows({...job,state:'completed'}).every(t=>t.status==='done'))
 })

test('step navigation is read-only, follows live progress and preserves per-task drafts',async()=>{
  const calls=[];const tracks=[{id:'1',title:'One',actual:{bits:16,rate:44100}},{id:'2',title:'Two',actual:{bits:16,rate:44100}}];let jobs=[{id:'a',state:'awaiting',tracks,total:2,completed:2},{id:'b',state:'queued',tracks,total:2,completed:0}];const dispatch=async(id,action,params)=>{calls.push({action,params});if(action==='settings.get')return {app_id:'123',has_secret:true,has_token:true};if(action==='task.list'){const focus=params.taskId??'a';return jobs.map(j=>j.id===focus?j:Object.fromEntries(Object.entries(j).filter(([k])=>k!=='tracks')))}throw Error(action)}
  const {state:s,mounted,unmounted}=await fixture('QobuzPage','job,step,view,isNew,rows,shownCompleted,selectStep,selectTask,newTask,refreshTasks,drafts,saveDraft,setSubmitting,focusId,others,history,target,format',dispatch)
  await mounted();assert.equal(s.step.value,2);assert.equal(s.view.value,2);assert.equal(s.isNew.value,false);const count=calls.length;
  s.selectStep(0);assert.equal(s.view.value,0);s.selectStep(3);assert.equal(s.view.value,0);s.selectStep(1);assert.equal(s.shownCompleted.value,2);assert.ok(s.rows.value.every(t=>t.status==='done'));assert.equal(calls.length,count);
  jobs[0]={...jobs[0],state:'publishing',completed:0};await s.refreshTasks();assert.equal(s.view.value,1);assert.equal(s.shownCompleted.value,2);assert.ok(s.rows.value.every(t=>t.status==='done'));s.selectStep(2);jobs[0]={...jobs[0],state:'completed',completed:2};await s.refreshTasks();assert.equal(s.view.value,3);s.selectStep(2);assert.equal(s.view.value,2);
  s.saveDraft('a',{folder:'Edited A'});await s.selectTask('b');assert.equal(s.view.value,1);s.saveDraft('b',{folder:'Edited B'});s.setSubmitting(true);await s.newTask();assert.equal(s.focusId.value,'b');s.setSubmitting(false);await s.newTask();assert.equal(s.isNew.value,true);assert.equal(s.target.value,'');assert.equal(s.format.value,27);assert.equal(s.others.value.length,1);assert.equal(s.history.value.length,1);await s.selectTask('a');assert.equal(s.view.value,3);assert.equal(s.drafts.value.a.folder,'Edited A');assert.equal(s.drafts.value.b.folder,'Edited B');assert.ok(calls.every(c=>['task.list','settings.get'].includes(c.action)));unmounted()
})

test('publication draft survives unmount and remount, without metadata prefetch or destination fallback',async()=>{
  const libraries=[{id:'r',online:true,path:'/music'},{id:'other',online:true,path:'/other'}],job={id:'a',folder:'Original',cleanup:true,tracks:[{id:'1',filename:'01-Title'}],plan:null};const calls=[];const dispatch=async(...a)=>{calls.push(a);throw Error('unexpected')};const api=async()=>({libraries});
  const first=await fixture('QobuzPublish','destination,folder,names,cleanup',dispatch,{props:{job},deps:{api}});await first.mounted();first.state.destination.value={library_id:'r',rel:'Japanese'};first.state.folder.value='Edited';first.state.names.value['1']='01-Edited';first.state.cleanup.value=false;first.unmounted();const draft=first.emitted.find(e=>e[0]==='draft')[2];
  libraries[0].online=false;const second=await fixture('QobuzPublish','destination,folder,names,cleanup,publish',dispatch,{props:{job,draft},deps:{api}});await second.mounted();assert.deepEqual(second.state.destination.value,{library_id:'r',rel:'Japanese'});assert.equal(second.state.folder.value,'Edited');assert.deepEqual(second.state.names.value,{'1':'01-Edited'});assert.equal(second.state.cleanup.value,false);await second.state.publish();assert.equal(calls.length,0);second.unmounted()
})


test('completed tasks never take initial focus and remain available only in history',async()=>{
  const completed={id:'old',state:'completed',tracks:[{id:'1',actual:{bits:16,rate:44100}}]},active={id:'new',state:'awaiting',tracks:[]};let jobs=[completed],calls=[];
  const dispatch=async(id,action,params)=>{calls.push({action,params});if(action==='settings.get')return {app_id:'123',has_secret:true,has_token:true};if(action==='task.list'){const focus=params.taskId??(jobs.find(j=>j.state!=='completed')||jobs[0])?.id;return jobs.map(j=>j.id===focus?j:Object.fromEntries(Object.entries(j).filter(([k])=>k!=='tracks')))}throw Error(action)};
  const vars='focusId,job,isNew,step,view,others,history,taskGroups,selectTask,newTask,refreshTasks,toggleGroup';
  let f=await fixture('QobuzPage',vars,dispatch);await f.mounted();let s=f.state;assert.equal(s.isNew.value,true);assert.equal(s.step.value,0);assert.equal(s.job.value,null);assert.equal(s.others.value.length,0);assert.deepEqual(s.history.value.map(j=>j.id),['old']);assert.deepEqual(s.taskGroups.value.map(g=>[g.id,g.open]),[['history',false]]);
  await s.toggleGroup('history');assert.equal(s.taskGroups.value[0].open,true);await s.selectTask('old');assert.equal(s.view.value,3);assert.equal(s.job.value.id,'old');await s.newTask();assert.equal(s.isNew.value,true);assert.equal(s.others.value.length,0);assert.equal(s.history.value.length,1);f.unmounted();
  jobs=[completed,active];f=await fixture('QobuzPage',vars,dispatch);await f.mounted();s=f.state;assert.equal(s.focusId.value,'new');assert.equal(s.step.value,2);assert.equal(s.others.value.length,0);assert.equal(s.history.value.length,1);
  await s.newTask();assert.deepEqual(s.taskGroups.value.map(g=>[g.id,g.open]),[['others',false],['history',false]]);await s.toggleGroup('others');assert.deepEqual(s.taskGroups.value.map(g=>[g.id,g.open]),[['others',true],['history',false]]);jobs=[completed,{...active,state:'completed'}];await s.refreshTasks();assert.equal(s.isNew.value,true);assert.equal(s.others.value.length,0);assert.equal(s.history.value.length,2);assert.deepEqual(s.taskGroups.value.map(g=>[g.id,g.open]),[['history',false]]);assert.ok(calls.every(c=>['task.list','settings.get'].includes(c.action)));f.unmounted();
});




test('completed publication scans only its saved destination including multi-disc children',async()=>{
 const calls=[],job={id:'finished',state:'completed',tracks:[],plan:{library_id:'r',rel:'Japanese',folder:'Release'}}
 const dispatch=async(id,action,params)=>{if(action==='settings.get')return {};if(action==='task.list')return [job];if(action==='task.detail'){assert.equal(params.taskId,'finished');return job}throw Error(action)}
 const l={scan:{running:false},start:async(...args)=>calls.push(args),fail:e=>assert.fail(e.message)}
 const f=await fixture('QobuzPage','selectTask,scan',dispatch,{deps:{useLibrary:()=>l}});await f.mounted();await f.state.selectTask('finished');await f.state.scan();assert.deepEqual(calls,[[false,{library_id:'r',folder:'Japanese/Release'}]]);f.unmounted()
})

test('metadata-only settings use Metadata Manager dispatch independently and never require a secret',async()=>{
  const calls=[];const dispatch=async(id,action,params)=>{calls.push({id,action,params});return params.action.endsWith('get')?{app_id:'123456789',has_secret:false,has_token:true,max_retries:5,retry_delay:2}:params.action.endsWith('test')?{language:'ja'}:params.params}
  const {state,mounted}=await fixture('QobuzSettings','form,test,save,params',dispatch,{props:{metadataOnly:true,target:'album'}})
  await mounted();await state.test();await state.save();assert.ok(calls.every(c=>c.id==='online_metadata_manager'&&c.action==='provider.settings'&&c.params.provider==='qobuz'));assert.ok(calls.every(c=>!('app_secret' in c.params.params)&&!('token' in c.params.params)))
})

test('plugin management opens the same Qobuz connection settings without introducing a core dependency',async()=>{
  const [action]=registeredActions([qobuzID],'extension.settings');assert.equal(action.id,'settings');assert.equal(action.ownsDialog,true);assert.equal(action.extensionId,qobuzID)
  assert.deepEqual(registeredActions([],'extension.settings'),[])
  const text=await readFile(new URL('../../../frontend/src/extensions/qobuz_downloader/ConnectionSettings.vue',import.meta.url),'utf8')
  const code=text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  const calls=[],events=[],controller=new AbortController()
  const dispatch=(...args)=>{calls.push(args);return {app_id:'123',has_secret:true,has_token:true}}
  const request=new Function('ID','dispatch','defineEmits',code+'\nreturn request')(qobuzID,dispatch,()=>event=>events.push(event))
  for(const operation of [SettingsAction.GET,SettingsAction.TEST,SettingsAction.SAVE,SettingsAction.DISCOVER])await request(operation,{},controller.signal)
  assert.ok(calls.every(([id,,params,signal])=>id===qobuzID&&signal===controller.signal));assert.match(text,/import QobuzSettings from '..\/shared\/catalog\/providers\/qobuz\/Settings.vue'/);assert.match(text,/<QobuzSettings :request="request" @close="emit\('close'\)"\/>/)
})
