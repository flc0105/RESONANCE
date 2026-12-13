import {readFeatureSource} from './feature-page-fixture.mjs'
import {Mount} from '../frontend/src/extensions/extension-contracts.js'
import {ID as demoID} from '../frontend/src/extensions/demo/index.js'
import {ID as moraID} from '../frontend/src/extensions/mora_tag_validator/index.js'
import {ID as artworkID} from '../frontend/src/extensions/apple_artist_artwork/index.js'
import {FLAC_VALIDATION_MOUNT} from '../frontend/src/extensions/shared/flac-contracts.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {loadExtensions,readExtensionDeclarations,extensionLoadError,registeredActions,registeredPages,pageContext,extensionName,explicitPageRoutes} from '../frontend/src/extensions/registry.js'

import {extensionEntries} from './extension-fixture.mjs'
await loadExtensions(await extensionEntries())

const src=file=>readFile(new URL('../frontend/src/extensions/'+file,import.meta.url),'utf8')
const ref=value=>({value})
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject}}
const flush=()=>new Promise(resolve=>setImmediate(resolve))

test('only mutually registered actions appear at their own mount',()=>{
  assert.deepEqual(registeredActions([],'track.actions'),[])
  assert.deepEqual(registeredActions(['other'],'track.actions'),[])
  assert.deepEqual(registeredActions(['demo'],'artist.avatar'),[])
  const [action]=registeredActions(['demo'],'track.actions')
  assert.equal(action.key,'demo:track-info');assert.equal(typeof action.component,'function')
})

// Exercise the actual host source with controlled Vue lifecycle and network adapters.
async function hostFixture(dispatch=async()=>{}){
  let allowed=false,cleanup,callback,provided
  const calls=[],loads=[],navigated=[]
  const source=(await src('host.js')).replace(/^import .*\n/gm,'').replace(/export function /g,'function ')
  const dependencies={
    inject:()=>provided,provide:(_,value)=>provided=value,shallowRef:ref,
    watch:(get,fn)=>{callback=()=>{cleanup?.();cleanup=undefined;fn(get(),undefined,f=>cleanup=f)};callback()},
    api:(path,method,data,signal)=>{const d=deferred();calls.push({...d,path,method,data,signal});return d.promise},
    registeredPages,pageContext,extensionLoadError,dispatch,
    registeredActions:(ids,mount,context)=>registeredActions(ids,mount,context).map(a=>({...a,component:()=>{const d=deferred();loads.push(d);return d.promise}}))
  }
  const {provideExtensions,useExtensions}=new Function(...Object.keys(dependencies),source+'\nreturn {provideExtensions,useExtensions}')(...Object.values(dependencies))
  const host=provideExtensions(()=>allowed,{push:route=>navigated.push(route)});assert.equal(useExtensions(),host)
  return {host,calls,loads,navigated,access(value){allowed=value;callback()},dispose(){cleanup?.()}}
}

test('session registry fetch is skipped offline and discarded on logout or unmount',async()=>{
  const {host,calls,access,dispose}=await hostFixture()
  assert.equal(calls.length,0);assert.deepEqual(host.actions('track.actions'),[])
  access(true);assert.equal(calls[0].path,'/extensions')
  access(false);assert.equal(calls[0].signal.aborted,true)
  calls[0].resolve(['demo']);await flush();assert.deepEqual(host.actions('track.actions'),[])
  access(true);calls[1].resolve(['demo']);await flush();assert.equal(host.actions('track.actions').length,2)
  dispose();assert.equal(calls[1].signal.aborted,true);assert.deepEqual(host.actions('track.actions'),[])
})

test('host opens selected context, ignores stale imports and retries errors',async()=>{
  const {host,calls,loads,access}=await hostFixture()
  access(true);calls[0].resolve(['demo']);await flush();const [action]=host.actions('track.actions')
  const first=host.open(action,{trackId:'A'});host.close();const second=host.open(action,{trackId:'B'})
  loads[0].resolve({default:'A component'});await first;assert.equal(host.active.value.context.trackId,'B');assert.equal(host.active.value.component,null)
  loads[1].reject(new Error('load failed'));await second;assert.equal(host.active.value.error,'load failed')
  const retry=host.open(action,{trackId:'B'});loads[2].resolve({default:'B component'});await retry
  assert.equal(host.active.value.component,'B component')
  access(false);assert.equal(host.active.value,null);await host.open(action,{trackId:'C'});assert.equal(loads.length,3)
})

test('Demo requests selected ID, renders returned data and cancels stale requests',async()=>{
  const source=(await src('demo/DemoDialog.vue')).match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  let mount,dispose;const calls=[]
  const deps={ID:demoID,Mount,ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,defineProps:()=>({context:{trackId:'selected / B'}}),dispatch:(extension,action,params,signal)=>{const d=deferred();calls.push({...d,extension,action,params,signal});return d.promise}}
  const state=new Function(...Object.keys(deps),source+'\nreturn {track,loading,error,load}')(...Object.values(deps))
  const first=mount();assert.equal(calls[0].extension,'demo');assert.equal(calls[0].action,'track.info');assert.deepEqual(calls[0].params,{trackId:'selected / B'});assert.equal(state.loading.value,true)
  calls[0].reject(new Error('not found'));await first;assert.equal(state.error.value,'not found');assert.equal(state.loading.value,false)
  const second=state.load();const third=state.load();assert.equal(calls[1].signal.aborted,true)
  calls[1].resolve({id:'old'});await second;assert.equal(state.track.value,null)
  calls[2].resolve({id:'selected / B',title:'Backend title'});await third;assert.equal(state.track.value.title,'Backend title')
  const fourth=state.load();dispose();assert.equal(calls[3].signal.aborted,true);calls[3].resolve({id:'late'});await fourth;assert.equal(state.track.value,null)
})

test('TrackTable mount forwards the clicked row without changing the playing track',async()=>{
  const text=await readFile(new URL('../frontend/src/features/library/components/TrackTable.vue',import.meta.url),'utf8')
  const source=text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  const opened=[],calls=[],action=registeredActions(['demo'],'track.actions')[0]
  const deps={Mount,ref,computed:fn=>({get value(){return fn()}}),watch:()=>{},onMounted:()=>{},onUnmounted:()=>{},nextTick:async()=>{},
    getWorkspace:()=>({}),useExtensions:()=>({actions:mount=>registeredActions(['demo'],mount),open:(...args)=>opened.push(args)}),
    defineProps:()=>({items:[{id:'A'},{id:'B'}]}),defineEmits:()=> (...args)=>calls.push(args),
    usePlayer:()=>({current:{id:'A'},add:(...args)=>calls.push(args)}),useLibrary:()=>({notify:(...args)=>calls.push(args)})}
  const state=new Function(...Object.keys(deps),source+'\nreturn {menu,openMenu,extensionAction,extensionActions}')(...Object.values(deps))
  let focused=0;const button={getBoundingClientRect:()=>({right:100,bottom:100}),focus:()=>focused++}
  await state.openMenu({currentTarget:button},{id:'B',title:'B'},1)
  assert.equal(state.extensionActions.value[0].key,action.key)
  state.extensionAction(action)
  assert.deepEqual(opened,[[action,{trackId:'B'}]]);assert.equal(state.menu.value,null);assert.equal(focused,1);assert.deepEqual(calls,[])
})

test('integrity contributes only album and folder actions, without altering Demo',()=>{
  for(const mount of ['album.actions','folder.actions']){
    assert.deepEqual(registeredActions(['demo'],mount),[])
    const [action]=registeredActions(['demo','audio_integrity'],mount)
    assert.equal(action.label,'Audio Integrity Checker');assert.equal(action.dialogClass,'scan-report-dialog')
  }
  assert.equal(registeredActions(['demo','audio_integrity'],'track.actions')[0].key,'demo:track-info')
  assert.deepEqual(registeredActions(['audio_integrity'],'track.actions'),[])
})

test('album and folder menus forward the selected scope to the common host',async()=>{
  const albumText=await readFeatureSource('features/library/LibraryView.vue')
  const section=albumText.slice(albumText.indexOf('const albumActions='),albumText.indexOf('async function action(kind)'))
  const action=registeredActions(['audio_integrity'],'album.actions')[0],opened=[]
  const deps={Mount,computed:fn=>({get value(){return fn()}}),downloads:null,FileAudio:'FileAudio',ListStart:'ListStart',ListPlus:'ListPlus',Plus:'Plus',Puzzle:'Puzzle',Pencil:'Pencil',editingAlbum:ref(''),albumExtensionActions:ref([action]),extensions:{open:(...args)=>opened.push(args)},route:{params:{id:'album-B'}},album:ref({album:'Selected Album'})}
  const albumState=new Function(...Object.keys(deps),section+'return {albumActions,albumAction}')(...Object.values(deps))
  assert.equal(albumState.albumActions.value.at(-1).key,action.key);albumState.albumAction(action.key)
  assert.deepEqual(opened,[[action,{albumId:'album-B',name:'Selected Album'}]])
  const folderText=await readFeatureSource('features/folders/FoldersView.vue')
  const folderFn=folderText.slice(folderText.indexOf('function closeMenu()'),folderText.indexOf('async function openMenu('))
  const folderAction=registeredActions(['audio_integrity'],'folder.actions')[0],menu=ref({root:'R',path:'sub/disc',name:'disc'})
  const {extensionAction}=new Function('menu','extensions',folderFn+'return {extensionAction}')(menu,deps.extensions)
  extensionAction(folderAction);assert.equal(menu.value,null)
  assert.deepEqual(opened.at(-1),[folderAction,{rootId:'R',path:'sub/disc',name:'disc'}])
  menu.value={root:'R',path:'sub/song.flac',track:{id:'T'}};extensionAction(folderAction);assert.equal(opened.length,2)
  assert.match(folderText,/<template v-if="!menu.track"><button v-for="a in folderExtensionActions\.filter/)
})

async function integrityFixture(extensionId='audio_integrity'){
  const text=await src('shared/ScanReport.vue'),source=text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  let dispose;const calls=[],timers=[]
  const watchers=new Map(),observedRef=value=>({get value(){return value},set value(next){value=next;watchers.get(this)?.()}})
  const deps={Mount,ref:observedRef,watch:(r,fn)=>watchers.set(r,fn),computed:fn=>({get value(){return fn()}}),onBeforeUnmount:f=>dispose=f,defineProps:()=>({context:{rootId:'R',path:'sub',name:'Folder'},extensionId,labels:{no_md5:'无 MD5'}}),ShieldCheck:{},AlertTriangle:{},CheckCircle2:{},Clock:{},FileAudio:{},StopCircle:{},Search:{},setTimeout:(fn,ms)=>{assert.equal(ms,900);timers.push(fn);return timers.length},clearTimeout:()=>{},dispatch:(extension,action,params,signal)=>{const d=deferred();calls.push({...d,extension,action,params,signal});return d.promise}}
  const state=new Function(...Object.keys(deps),source+'\nreturn {report,error,start,stop,refresh,changeFilter,page,goPage,currentPage,pageCount,pageNumbers,running,percent,keyword,filtering}')(...Object.values(deps))
  return {state,calls,timers,dispose:()=>dispose()}
}

test('integrity report starts once, pages results, and cancels on close',async()=>{
  const {state,calls,dispose}=await integrityFixture()
  const first=state.start();await state.start();assert.equal(calls.length,1);assert.equal(calls[0].action,'scan.start');assert.deepEqual(calls[0].params,{rootId:'R',path:'sub',name:'Folder'})
  calls[0].resolve({id:'job',state:'running',processed:0,total:130});await flush()
  assert.equal(calls[1].action,'scan.report');assert.deepEqual(calls[1].params,{scanId:'job',filter:'problems',offset:0,q:''})
  calls[1].resolve({id:'job',state:'running',processed:64,total:130,result_total:64});await first
  assert.equal(state.percent.value,49)
  state.changeFilter('all');assert.equal(calls[2].params.filter,'all');assert.equal(calls[2].params.offset,0)
  state.page(50);assert.equal(calls.length,3)
  calls[2].resolve({id:'job',state:'running',processed:64,total:130,result_total:64});await flush()
  state.page(50);assert.equal(calls[3].params.filter,'all');assert.equal(calls[3].params.offset,50)
  calls[3].resolve({id:'job',state:'running',processed:128,total:130,result_total:128});await flush();assert.equal(state.report.value.processed,128)
  dispose();assert.equal(calls[4].action,'scan.cancel');assert.deepEqual(calls[4].params,{scanId:'job'});calls[4].resolve({})
})

test('closing while scan creation is pending cancels the returned job',async()=>{
  const {state,calls,dispose}=await integrityFixture();const first=state.start();dispose()
  calls[0].resolve({id:'late',state:'running'});await flush();assert.equal(calls[1].action,'scan.cancel');assert.deepEqual(calls[1].params,{scanId:'late'})
  calls[1].resolve({});await first;assert.equal(state.report.value,null)
})

 test('integrity pagination shows meaningful counts and bounded page numbers',async()=>{
  const {state,calls}=await integrityFixture()
  state.report.value={id:'job',state:'complete',result_total:95}
  assert.equal(state.pageCount.value,2);assert.deepEqual(state.pageNumbers.value,[1,2])
  state.report.value.result_total=1200;assert.deepEqual(state.pageNumbers.value,[1,2,'gap-24',24])
  state.goPage(12);assert.equal(state.currentPage.value,12);assert.deepEqual(state.pageNumbers.value,[1,'gap-11',11,12,13,'gap-24',24])
  assert.equal(calls[0].params.offset,550);state.goPage(25);assert.equal(calls.length,1)
 })


test('mora registers album, folder and FLAC validation actions',async()=>{
  for(const mount of ['album.actions','folder.actions']){
    const actions=registeredActions(['audio_integrity','mora_tag_validator'],mount)
    assert.deepEqual(actions.map(a=>a.label),['Audio Integrity Checker','mora Tag Validator'])
    assert.equal(registeredActions(['mora_tag_validator'],mount)[0].key,`mora_tag_validator:${mount}`)
  }
  assert.deepEqual(registeredActions([], 'flac-manager.validation'),[])
  assert.deepEqual(registeredActions(['audio_integrity','album_organizer'],'flac-manager.validation'),[])
  const [validation]=registeredActions(['mora_tag_validator'],'flac-manager.validation')
  assert.equal(validation.label,'Structure Validation');assert.equal(validation.dialogClass,'fm-tool-dialog');assert.equal(validation.descriptionKey,'rel')
  assert.deepEqual(registeredActions(['mora_tag_validator'],'track.actions'),[])
  const mora=await src('mora_tag_validator/MoraDialog.vue'),integrity=await src('audio_integrity/IntegrityDialog.vue')
  assert.match(mora,/:extension-id="ID"/)
  assert.match(integrity,/:extension-id="ID"/)
})

test('registered FLAC validator dispatches the selected original snapshot and discards closed requests',async()=>{
  const source=(await src('mora_tag_validator/StructureValidation.vue')).match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  let mount,dispose;const calls=[]
  const deps={ID:moraID,Mount,ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,defineProps:()=>({context:{trackId:'T',token:'snapshot',rel:'file.flac'}}),dispatch:(extension,action,params,signal)=>{const d=deferred();calls.push({...d,extension,action,params,signal});return d.promise}}
  const state=new Function(...Object.keys(deps),source+'\nreturn {result,loading,error,load}')(...Object.values(deps))
  const first=mount();assert.equal(calls[0].extension,'mora_tag_validator');assert.equal(calls[0].action,'structure.validate');assert.deepEqual(calls[0].params,{trackId:'T',token:'snapshot'})
  calls[0].reject(new Error('reload'));await first;assert.equal(state.error.value,'reload')
  const retry=state.load();calls[1].resolve({applicable:false});await retry;assert.deepEqual(state.result.value,{applicable:false})
  const pending=state.load();dispose();assert.equal(calls[2].signal.aborted,true);calls[2].resolve({applicable:true,passed:true});await pending;assert.equal(state.result.value,null)
  const {host,calls:requests,loads,access}=await hostFixture()
  access(true);requests[0].resolve(['mora_tag_validator']);await flush()
  const [action]=host.actions('flac-manager.validation');const opening=host.open(action,{trackId:'T',token:'snapshot',rel:'file.flac'});loads[0].resolve({default:'validation'});await opening
  assert.equal(host.active.value.context.rel,'file.flac')
  const disable=host.manage('mora_tag_validator',false);requests[1].resolve([{id:'mora_tag_validator',enabled:false,state:'disabled'}]);await disable
  assert.equal(host.active.value,null);assert.deepEqual(host.actions('flac-manager.validation'),[])
  await host.open(action,{});assert.equal(loads.length,1)
})

for(const plugin of ['audio_integrity','mora_tag_validator'])test(`${plugin} report search resets page, persists through polling and ignores stale requests`,async()=>{
  const {state,calls,timers,dispose}=await integrityFixture(plugin)
  const first=state.start();calls[0].resolve({id:'job',state:'running'});await flush()
  calls[1].resolve({id:'job',state:'running',result_total:130});await first
  state.goPage(3);assert.equal(state.currentPage.value,3)
  state.keyword.value='君が & mix';assert.equal(state.currentPage.value,1);assert.equal(calls[2].signal.aborted,true)
  const params=call=>{assert.equal(call.extension,plugin);return new URLSearchParams(call.params)}
  assert.equal(params(calls[3]).get('q'),'君が & mix');assert.equal(params(calls[3]).get('offset'),'0')
  state.keyword.value='Brave';assert.equal(calls[3].signal.aborted,true)
  calls[4].resolve({id:'job',state:'running',result_total:60});await flush()
  calls[3].resolve({id:'job',state:'running',result_total:0});calls[2].resolve({id:'job',state:'running',result_total:130});await flush()
  assert.equal(state.report.value.result_total,60);assert.equal(state.pageCount.value,2)
  state.goPage(2);assert.equal(params(calls[5]).get('q'),'Brave');assert.equal(params(calls[5]).get('offset'),'50')
  calls[5].resolve({id:'job',state:'running',result_total:65});await flush()
  timers.at(-1)();assert.equal(params(calls[6]).get('q'),'Brave');assert.equal(params(calls[6]).get('offset'),'50')
  state.changeFilter('all');assert.equal(params(calls[7]).get('filter'),'all');assert.equal(params(calls[7]).get('offset'),'0');assert.equal(params(calls[7]).get('q'),'Brave')
  calls[7].resolve({id:'job',state:'complete',result_total:3});await flush()
  state.keyword.value='';assert.equal(params(calls[8]).get('q'),'');calls[8].resolve({id:'job',state:'complete',result_total:130});await flush();assert.equal(state.pageCount.value,3);dispose()
})

test('registered pages are gated by server IDs, and context is declared rather than inferred',()=>{
  assert.deepEqual(registeredPages([]),[])
  assert.deepEqual(registeredPages(['audio_integrity','mora_tag_validator']),[])
  const [track,library]=registeredPages(['demo'])
  assert.equal(track.path,'/extensions/demo/track-info')
  assert.equal(library.path,'/extensions/demo/library')
  assert.equal(track.component,registeredActions(['demo'],'track.actions')[0].component)
  assert.equal(track.navigation,undefined);assert.equal(library.navigation,true)
  assert.deepEqual(pageContext(track,{trackId:'selected / B',ignored:'x'}),{trackId:'selected / B'})
  for(const source of [{},{trackId:''},{trackId:['A','B']},{trackId:2}])assert.equal(pageContext(track,source),null)
  assert.deepEqual(pageContext(library,{trackId:'not needed'}),{})
})

test('page action navigates without loading a dialog and only forwards declared context',async()=>{
  const {host,calls,loads,navigated,access}=await hostFixture()
  access(true);assert.equal(host.status.value,'loading');calls[0].resolve(['demo']);await flush()
  assert.equal(host.status.value,'ready');assert.equal(host.pages().length,2)
  const [dialog,page]=host.actions('track.actions')
  const opening=host.open(dialog,{trackId:'A'})
  await host.open(page,{trackId:'B',unrelated:'ignored'})
  loads[0].resolve({default:'stale dialog'});await opening
  assert.equal(host.active.value,null)
  assert.deepEqual(navigated,[{path:'/extensions/demo/track-info',query:{trackId:'B'}}])
  await host.open(page,{});assert.equal(navigated.length,1)
  access(false);assert.equal(host.status.value,'idle');assert.deepEqual(host.pages(),[])
  await host.open(page,{trackId:'C'});assert.equal(navigated.length,1)
})

// Exercise the actual page host with a controlled route and async component imports.
async function pageFixture(){
  const source=(await src('ExtensionPage.vue')).match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  const route={name:'extension-page',path:'/extensions/demo/track-info',fullPath:'/extensions/demo/track-info?trackId=A',query:{trackId:'A'}}
  const status=ref('loading'),loads=[],redirects=[];let online=true,ids=['demo'],callback,cleanup
  const host={status,pages:()=>registeredPages(ids).map(p=>({...p,component:()=>{const d=deferred();loads.push({...d,id:p.id});return d.promise}}))}
  const deps={Mount,ref,shallowRef:ref,provide:(key,value)=>{assert.equal(key,'extensionPageActions');assert.equal(value.value,null)},computed:fn=>({get value(){return fn()}}),useRoute:()=>route,useRouter:()=>({replace:p=>redirects.push(p)}),useExtensions:()=>host,pageContext,getWorkspace:()=>({online,homePath:()=>online?'/albums':'/downloads'}),watch:(sources,fn)=>{callback=()=>{cleanup?.();return fn(sources.map(x=>typeof x==='function'?x():x.value),undefined,f=>cleanup=f)};callback()}}
  const state=new Function(...Object.keys(deps),source+'\nreturn {component,context,error,page}')(...Object.values(deps))
  return {state,route,status,loads,redirects,change:()=>callback(),dispose:()=>cleanup?.(),setIds:v=>ids=v,setOnline:v=>online=v}
}
test('page host waits for registry; handles direct links, context changes and stale imports',async()=>{
  const {state,route,status,loads,redirects,change,dispose}=await pageFixture()
  assert.equal(loads.length,0);assert.deepEqual(redirects,[])
  status.value='ready';const first=change();assert.equal(loads[0].id,'track-info')
  route.query={trackId:'B'};route.fullPath=route.path+'?trackId=B';const second=change()
  loads[0].resolve({default:'old A'});await first;assert.equal(state.component.value,null)
  loads[1].resolve({default:'B'});await second;assert.equal(state.component.value,'B');assert.deepEqual(state.context.value,{trackId:'B'})
  route.query={};route.fullPath=route.path;await change();assert.match(state.error.value,/上下文/);assert.equal(state.component.value,null)
  route.path=route.fullPath='/extensions/demo/library';const third=change();assert.deepEqual(state.context.value,{})
  loads[2].reject(new Error('import failed'));await third;assert.equal(state.error.value,'import failed')
  const retry=change();dispose();loads[3].resolve({default:'late'});await retry;assert.equal(state.component.value,null)
  route.name=undefined;route.path=route.fullPath='/folders';await change();assert.deepEqual(redirects,[])
})
test('page host denies unregistered and offline pages without importing them',async()=>{
  const {route,status,loads,redirects,change,setIds,setOnline}=await pageFixture()
  status.value='ready';setIds([]);await change();assert.deepEqual(redirects,['/albums']);assert.equal(loads.length,0)
  setOnline(false);setIds(['demo']);await change();assert.deepEqual(redirects,['/albums','/downloads']);assert.equal(loads.length,0)
  setOnline(true);status.value='error';await change();assert.equal(loads.length,0)
})

test('context-free demo reads configured roots and only their first-level directories; aborts on exit',async()=>{
  const source=(await src('demo/DemoLibraryPage.vue')).match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  let mount,dispose;const calls=[]
  const deps={ID:demoID,Mount,ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,dispatch:(extension,action,params,signal)=>{const d=deferred();calls.push({...d,extension,action,params,signal});return d.promise}}
  const state=new Function(...Object.keys(deps),source+'\nreturn {roots,loading,error,load}')(...Object.values(deps))
  const first=mount();assert.equal(calls[0].action,'library.list')
  calls[0].resolve([{id:'R / A',name:'Online',online:true},{id:'off',name:'Offline',online:false},{id:'broken',name:'Error',online:true}]);await flush()
  assert.equal(calls[1].action,'library.folders');assert.deepEqual(calls[1].params,{rootId:'R / A'})
  calls[1].resolve([{name:'一级',rel:'一级',directory:true}]);await flush()
  assert.deepEqual(calls[2].params,{rootId:'broken'});calls[2].reject(new Error('offline now'));await first
  assert.deepEqual(state.roots.value.map(r=>[r.name,r.children.map(x=>x.name),r.error]),[['Online',['一级'],''],['Offline',[],''],['Error',[],'offline now']]);assert.equal(state.loading.value,false)
  const second=state.load();dispose();assert.equal(calls[3].signal.aborted,true);calls[3].resolve([{id:'late',online:true}]);await second;assert.equal(calls.length,4);assert.deepEqual(state.roots.value,[])
  const third=state.load();calls[4].reject(new Error('stats failed'));await third;assert.equal(state.error.value,'stats failed')
})

test('desktop and mobile navigation use the same declared context-free page contribution',async()=>{
  const source=(await readFile(new URL('../frontend/src/app/nav.js',import.meta.url),'utf8')).replace(/^import .*\n/gm,'').replace(/export /g,'')
  const names='House Disc3 Users Music FolderTree Database AudioLines MicVocal ListMusic Info Settings Ellipsis PlayCircle Library Heart Puzzle Shapes ContactRound PenLine'.split(' ')
  const navigationGroups=new Function('getWorkspace',...names,source+'\nreturn navigationGroups')(()=>({}),...names)
  const items=navigationGroups(registeredPages(['demo'])).at(-1)
  assert.equal(items.label,'EXTENSIONS');assert.deepEqual(items.items,[['/extensions/demo/library','Demo · 目录库','Puzzle']])
  assert.equal(navigationGroups([]).some(g=>g.label==='EXTENSIONS'),false)
  for(const file of ['app/App.vue','app/MenuView.vue'])assert.match(await readFile(new URL('../frontend/src/'+file,import.meta.url),'utf8'),/computed\(\(\)=>navigationGroups\(extensions.pages\(\)\)\)/)
})

const extensionItems=(demoEnabled=true,integrityEnabled=true)=>[
  {id:'demo',enabled:demoEnabled,state:demoEnabled?'enabled':'disabled'},
  {id:'audio_integrity',enabled:integrityEnabled,state:integrityEnabled?'enabled':'disabled'},
  {id:'mora_tag_validator',enabled:true,state:'enabled'}
]
test('manager immediately updates all mounts, closes active components and rejects stale imports',async()=>{
  const {host,calls,loads,access}=await hostFixture();access(true)
  const load=host.manage();assert.equal(calls[1].path,'/extensions/manage')
  calls[1].resolve(extensionItems());await load
  calls[0].resolve(['demo']);await flush() // older startup response must not override manager
  assert.equal(host.actions('folder.actions').length,2)
  const dialog=host.open(host.actions('track.actions')[0],{trackId:'A'})
  const disable=host.manage('demo',false)
  assert.equal(calls[2].method,'PUT');assert.deepEqual(calls[2].data,{enabled:false})
  await host.manage('mora_tag_validator',false);assert.equal(calls.length,3)
  calls[2].resolve(extensionItems(false,true));await disable
  assert.equal(host.active.value,null);assert.deepEqual(host.actions('track.actions'),[]);assert.deepEqual(host.pages(),[])
  loads[0].resolve({default:'stale'});await dialog;assert.equal(host.active.value,null)
  const enable=host.manage('demo',true);calls[3].resolve(extensionItems());await enable
  assert.equal(host.pages().length,2);assert.equal(host.actions('track.actions').length,2)
  const off=host.manage('audio_integrity',false);calls[4].resolve(extensionItems(true,false));await off
  for(const mount of ['album.actions','folder.actions'])assert.deepEqual(host.actions(mount).map(a=>a.extensionId),['mora_tag_validator'])
})
test('manager handles immediate enable, errors, session invalidation and empty registry',async()=>{
  const {host,calls,access}=await hostFixture();access(true);calls[0].resolve(['mora_tag_validator']);await flush()
  const load=host.manage();calls[1].resolve(extensionItems(false,false));await load
  const enable=host.manage('demo',true);calls[2].resolve(extensionItems(true,false));await enable
  assert.equal(host.pages().length,2);assert.equal(host.management.value[0].enabled,true)
  const failed=host.manage('demo',false);calls[3].reject(new Error('disk full'));await flush();assert.equal(calls[4].path,'/extensions/manage');calls[4].resolve(extensionItems(true,false));await failed
  assert.equal(host.management.value[0].enabled,true);assert.equal(host.managementError.value,'disk full');assert.equal(host.managing.value,false)
  const pending=host.manage('mora_tag_validator',false);access(false);assert.equal(calls[5].signal.aborted,true)
  access(true);calls[6].resolve(['demo']);await flush();calls[5].resolve([]);await pending
  assert.equal(host.management.value,null);assert.equal(host.pages().length,2);assert.equal(host.managing.value,false)
  const empty=host.manage();calls[7].resolve([]);await empty;assert.deepEqual(host.management.value,[]);assert.deepEqual(host.pages(),[])
})
test('management labels describe the actual lifecycle states, and management remains available outside the plugin registry',async()=>{
  const source=(await src('ExtensionSettings.vue')).match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  const deps={Mount,computed:fn=>({get value(){return fn()}}),onMounted:()=>{},useExtensions:()=>({actions:()=>[]}),extensionName,extensionLoadError}
  const label=new Function(...Object.keys(deps),source+'\nreturn stateLabel')(...Object.values(deps))
  assert.deepEqual(['enabled','disabled','stopping'].map(state=>label({state})),['已启用','已停用','停用中'])
  assert.equal(extensionName('mora_tag_validator'),'mora Tag Validator');assert.equal(extensionName('other'),'other')
  assert.match(await readFile(new URL('../frontend/src/features/settings/SettingsView.vue',import.meta.url),'utf8'),/<ExtensionSettings v-if="getWorkspace\(\).online"\/>/)
  assert.match(await src('ExtensionSettings.vue'),/role="switch" :aria-checked="item.enabled"/)
  assert.match(await src('ExtensionPage.vue'),/watch\(\[\(\)=>host.status.value,\(\)=>route.fullPath,\(\)=>!!page.value,retry\]/)
})

test('active extension page unmounts and discards a pending import when disabled',async()=>{
  const {state,status,loads,redirects,change,setIds}=await pageFixture()
  status.value='ready';const loading=change()
  setIds([]);await change();assert.equal(state.component.value,null);assert.deepEqual(redirects,['/albums'])
  loads[0].resolve({default:'disabled page'});await loading;assert.equal(state.component.value,null)
  setIds(['demo']);const reenabled=change();loads[1].resolve({default:'enabled page'});await reenabled
  assert.equal(state.component.value,'enabled page');setIds([]);await change();assert.equal(state.component.value,null)
})


test('dispatch wrapper sends exactly one envelope and preserves errors and result fields',async()=>{
  const source=(await src('dispatch.js')).replace(/^import .*\n/gm,'').replace('export async function','async function')
  const calls=[],api=async(...args)=>{calls.push(args);return {ok:true,data:{processed:64,items:[]}}}
  const dispatch=new Function('api',source+'\nreturn dispatch')(api)
  const signal=new AbortController().signal
  assert.deepEqual(await dispatch('audio_integrity','scan.report',{scanId:'X'},signal),{processed:64,items:[]})
  assert.deepEqual(calls,[['/extensions/dispatch','POST',{extension:'audio_integrity',action:'scan.report',params:{scanId:'X'}},signal,{headers:{'X-Resonance-Extension':'audio_integrity','X-Resonance-Action':'scan.report'}}]])
  const error=new Error('Extension unavailable');error.status=404
  const failed=new Function('api',source+'\nreturn dispatch')(async()=>{throw error})
  await assert.rejects(failed('demo','track.info',{}),e=>e===error&&e.status===404)
})

test('Apple artwork is independent, artist-only and hidden when disabled',async()=>{
  const id='apple_artist_artwork',actions=registeredActions([id],'artist.actions')
  assert.equal(actions.length,1);assert.equal(actions[0].extensionId,id)
  assert.equal(extensionName(id),'Apple Music Artist Artwork')
  assert.deepEqual(registeredActions(['demo','audio_integrity','mora_tag_validator'],'artist.actions'),[])
  assert.deepEqual(registeredActions([id],'album.actions'),[])
  assert.deepEqual(registeredPages([id]),[])
  const text=await readFile(new URL('../frontend/src/features/library/components/ArtistActions.vue',import.meta.url),'utf8')
  const code=text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  const opened=[],props={artist:{id:123,name:'Local artist',custom_avatar:true}}
  const deps={Mount,ref,computed:f=>({get value(){return f()}}),defineProps:()=>props,defineEmits:()=>()=>{},useLibrary:()=>({}),useExtensions:()=>({actions:mount=>registeredActions([id],mount),open:(...args)=>opened.push(args)}),Upload:'upload',Download:'download',Trash2:'delete',Star:'star',StarOff:'staroff',Puzzle:'puzzle'}
  const state=new Function(...Object.keys(deps),code+'\nreturn {actions,select}')(...Object.values(deps))
  assert.deepEqual(state.actions.value.map(a=>a.key),['pin','upload',actions[0].key,'original','delete'])
  state.select(actions[0].key);assert.deepEqual(opened,[[actions[0],{artistId:123,name:'Local artist'}]])
})

test('Apple dialog auto search, direct URL bypass, stale preview and confirmed apply',async()=>{
  const text=await src('apple_artist_artwork/AppleArtworkDialog.vue')
  const code=text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  let mount,dispose;const calls=[],events=[],library={revision:0,notify:s=>events.push(s),fail:e=>events.push(e.message)}
  const deps={ID:artworkID,Mount,ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,defineProps:()=>({context:{artistId:5,name:'Local artist'}}),defineEmits:()=>s=>events.push(s),useLibrary:()=>library,dispatch:(extension,action,params,signal)=>{const d=deferred();calls.push({...d,extension,action,params,signal});return d.promise}}
  const state=new Function(...Object.keys(deps),code+'\nreturn {term,country,hits,preview,search,loadPreview,apply,imageReady,imageFailed,loaded,failed,error,saving}')(...Object.values(deps))
  const first=mount();assert.equal(calls[0].action,'artist.search');assert.deepEqual(calls[0].params,{term:'Local artist',country:'jp'})
  calls[0].resolve([{id:'1',url:'https://music.apple.com/jp/artist/-/1'}]);await first
  const old=state.loadPreview(state.hits.value[0].url)
  state.term.value='https://music.apple.com/us/artist/-/2';const direct=state.search();assert.equal(calls[1].signal.aborted,true)
  assert.equal(calls[2].action,'artist.preview');assert.deepEqual(calls[2].params,{artistId:5,url:state.term.value})
  calls[1].resolve({previewId:'old'});await old;assert.equal(state.preview.value,null)
  calls[2].resolve({previewId:'confirmed',image:'https://is1.mzstatic.com/image/thumb/a/640x640bb.jpg'});await direct
  await state.apply();assert.equal(calls.length,3)
  state.loaded({target:{getAttribute:()=>state.preview.value.image}})
  const save=state.apply();assert.equal(calls[3].action,'artist.apply');assert.deepEqual(calls[3].params,{artistId:5,previewId:'confirmed'})
  await state.apply();assert.equal(calls.length,4);calls[3].resolve({ok:true});await save
  assert.equal(library.revision,1);assert.deepEqual(events,['头像已更新','close']);dispose()
})


test('Apple artwork uses a single custom action row while other extensions retain the host footer',async()=>{
  const actions=registeredActions(['apple_artist_artwork'],'artist.actions')
  assert.equal(actions[0].customFooter,true)
  for(const mount of ['track.actions','album.actions','folder.actions']){
    for(const action of registeredActions(['demo','audio_integrity','mora_tag_validator'],mount))assert.equal(action.customFooter,undefined)
  }
  const host=await src('ExtensionHost.vue'),dialog=await src('apple_artist_artwork/AppleArtworkDialog.vue')
  assert.match(host,/<template v-if="!active\?\.component\|\|!active.action.customFooter" #footer>/)
  assert.match(dialog,/<div v-if="selected" class="apple-preview" :class="\{'is-loading':previewing\|\|\(preview&&!imageReady&&!imageFailed\)\}">/)
  assert.match(dialog,/<div v-if="preview&&!imageFailed" v-show="imageReady" class="apple-image">/)
  assert.match(dialog,/<div class="ui-dialog-actions apple-controls"><button[^>]+>关闭<\/button><button[^>]+@click="apply"/)
  assert.match(dialog,/!preview\?\.previewId\|\|!imageReady\|\|imageFailed/)
  assert.doesNotMatch(dialog,/ImageIcon/)
})


test('Apple preview loading uses a centered status and no image placeholder',async()=>{
  const dialog=await src('apple_artist_artwork/AppleArtworkDialog.vue')
  assert.match(dialog,/<p v-if="previewing\|\|\(preview&&!imageReady&&!imageFailed\)" class="apple-loading muted" role="status"><span class="apple-spinner" aria-hidden="true"><\/span>正在加载…<\/p>/)
  assert.match(dialog,/\.apple-preview\.is-loading\{align-self:stretch;align-content:center;min-height:96px\}/)
  assert.match(dialog,/@media\(prefers-reduced-motion:reduce\)\{\.apple-spinner\{animation:none\}\}/)
})


test('extension page exposes an empty-safe title action target without a separate row',async()=>{
  const source=await src('ExtensionPage.vue')
  assert.match(source,/provide\('extensionPageActions',headerActions\)/)
  assert.match(source,/<div class="section-head">[\s\S]*?<h1>[\s\S]*?<\/h1><\/div><div ref="headerActions" class="extension-page-actions"\/><\/div>/)
  assert.match(source,/\.extension-page-actions:empty\{display:none\}/)
})

test('dialog result is returned exactly once and old sessions cannot return or close the new one',async()=>{
  const {host,calls,loads,access}=await hostFixture();const results=[]
  access(true);calls[0].resolve(['online_metadata_manager']);await flush()
  const [action]=host.actions('album.meta.description')
  const first=host.open(action,{albumId:'A'},data=>results.push(data));loads[0].resolve({default:'panel'});await first
  const old=host.active.value
  const second=host.open(action,{albumId:'B'},data=>results.push(data));loads[1].resolve({default:'panel'});await second
  old.acceptResult('stale');old.dismiss();assert.equal(host.active.value.context.albumId,'B');assert.deepEqual(results,[])
  const current=host.active.value;current.acceptResult('new');current.acceptResult('duplicate');assert.equal(host.active.value,null);assert.deepEqual(results,['new'])
  const third=host.open(action,{albumId:'C'},data=>results.push(data));loads[2].reject(new Error('failed'));await third
  const failed=host.active.value;const retry=host.open(failed.action,failed.context,failed.onResult);loads[3].resolve({default:'panel'});await retry
  host.active.value.acceptResult('retry');assert.deepEqual(results,['new','retry'])
  const fourth=host.open(action,{albumId:'D'},data=>results.push(data));loads[4].resolve({default:'panel'});await fourth
  const logout=host.active.value;access(false);logout.acceptResult('after logout');assert.deepEqual(results,['new','retry'])
})


test('Metadata Manager contributes settings only at plugin management, independent of Downloader',async()=>{
  const [qobuzSettings]=registeredActions(['qobuz_downloader'],'extension.settings');assert.equal(qobuzSettings.id,'settings');assert.equal(qobuzSettings.ownsDialog,true);assert.equal(qobuzSettings.extensionId,'qobuz_downloader')
  assert.deepEqual(registeredActions(['album_organizer'],'extension.settings'),[])
  const [action]=registeredActions(['online_metadata_manager'],'extension.settings')
  assert.equal(action.label,'Online Metadata Manager 设置');assert.equal(action.extensionId,'online_metadata_manager');assert.equal(action.ownsDialog,true)
  const management=await src('ExtensionSettings.vue'),host=await src('ExtensionHost.vue'),panel=await src('shared/catalog/MetadataPanel.vue'),wrapper=await src('online_metadata_manager/MetadataSettings.vue')
  assert.match(management,/actions\(Mount.EXTENSION_SETTINGS\)/);assert.match(management,/a.extensionId===item.id&&item.state==='enabled'/);assert.match(management,/@click="open\(action,\{\}\)"/)
  assert.match(host,/<component v-if="active\?\.action.ownsDialog&&active.component"/);assert.match(host,/<UiDialog v-else/)
  assert.match(wrapper,/settingsComponents\[entry.settings\]/);assert.doesNotMatch(wrapper,/QobuzSettings|qobuzRequest/);assert.doesNotMatch(panel,/QobuzSettings|settingsOpen|Qobuz 设置/)
  const f=await hostFixture();f.access(true);f.calls[0].resolve(['online_metadata_manager']);await flush();const [settings]=f.host.actions('extension.settings');const opened=f.host.open(settings,{});f.loads[0].resolve({default:'settings component'});await opened;assert.equal(f.host.active.value.component,'settings component');f.host.active.value.dismiss();assert.equal(f.host.active.value,null);f.access(false)
})

// Run the actual extension action and host, including dismissal, retry and abort.
test('extension invocation owns confirmation and cancellation without returning unconfirmed metadata',async()=>{
  const conflict={provider:'apple',title:'Song',tagIsrc:'JPABC2512345',remoteIsrc:'USABC2512345'}
  const data={results:{description:{meta:{description:'New'},source:'apple'}},isrcConflicts:[conflict],providerLabels:{apple:'Apple Music'}}
  const dispatched=[]
  const {host,calls,loads,access,dispose}=await hostFixture(async(...args)=>{dispatched.push(args);return data})
  access(true);calls[0].resolve(['online_metadata_manager']);await flush()
  const action=host.actions('album.meta.batch')[0],context={albumId:'a',scope:'album'}
  const invoke=(signal)=>host.invoke(action,context,signal)
  let pending=invoke();await flush();assert.equal(host.active.value.action.mount,'metadata-manager.batch.confirm');assert.equal(host.active.value.context.conflicts[0].providerLabel,'Apple Music')
  assert.deepEqual(dispatched[0].slice(0,3),['online_metadata_manager','metadata.batch',{albumId:'a',scope:'album'}])
  loads[0].reject(new Error('load failed'));await flush();assert.equal(host.active.value.error,'load failed')
  const retry=host.retry();loads[1].resolve({default:'confirmation'});await retry;assert.equal(host.active.value.component,'confirmation')
  host.active.value.acceptResult(false);assert.equal(await pending,undefined);assert.equal(host.active.value,null)
  pending=invoke();await flush();loads[2].resolve({default:'confirmation'});await flush();host.active.value.acceptResult(true);assert.deepEqual((await pending).edits,[{operation:'set',scope:'album',field:'description',value:'New',source:'apple'}])
  pending=invoke();await flush();host.close();assert.equal(await pending,undefined);loads[3].resolve({default:'stale'});await flush();assert.equal(host.active.value,null)
  const controller=new AbortController();pending=invoke(controller.signal);await flush();controller.abort();assert.equal(await pending,undefined);loads[4].resolve({default:'stale'});await flush();assert.equal(host.active.value,null)
  pending=invoke();await flush();access(false);assert.equal(await pending,undefined);loads[5].resolve({default:'stale'});await flush();assert.equal(host.active.value,null)
  assert.equal(await invoke(),undefined);dispose()
})

test('FLAC Manager contributes only declared scopes, preserves route and disappears when disabled',async()=>{
  const id='flac_manager',track={id:'T',codec:'FLAC',available:1}
  const context={trackId:'T',track}
  const [a]=registeredActions([id],Mount.TRACK_ACTIONS,context)
  assert.equal(a.label,'管理 FLAC');assert.equal(a.icon,'file-audio')
  for(const t of [{...track,available:0},{...track,codec:'AAC'}])assert.deepEqual(registeredActions([id],Mount.TRACK_ACTIONS,{trackId:'T',track:t}),[])
  const [page]=registeredPages([id]);assert.equal(page.path,'/flac-manager');assert.equal(page.layout,'full');assert.equal(pageContext(page,{scope:'track'}),null)
  assert.deepEqual(pageContext(page,a.pageContext(context)),{scope:'track',id:'T'})
  const [folder]=registeredActions([id],Mount.FOLDER_ACTIONS)
  assert.deepEqual(pageContext(page,folder.pageContext({rootId:'R',path:''})),{scope:'folder',root:'R',folder:''})
  assert.equal(explicitPageRoutes().find(p=>p.path===page.path).meta.extensionPage,true)
  const {host,calls,navigated,access}=await hostFixture();access(true);calls[0].resolve([id,'mora_tag_validator']);await flush()
  await host.open(a,context);assert.deepEqual(navigated,[{path:'/flac-manager',query:{scope:'track',id:'T'}}])
  const off=host.manage(id,false);calls[1].resolve([{id,state:'disabled'},{id:'mora_tag_validator',state:'enabled'}]);await off
  assert.deepEqual(host.actions(Mount.TRACK_ACTIONS,context),[]);assert.equal(host.location(a,context),null);await host.open(a,context);assert.equal(navigated.length,1)
  assert.equal(host.actions(FLAC_VALIDATION_MOUNT).length,1)
})

test('FLAC original picture transport preserves bytes and constrains Blob MIME',async()=>{
  const {imageBlob}=await import('../frontend/src/extensions/flac_manager/transport.js')
  const base64=Buffer.from([0,128,255,17]).toString('base64')
  for(const [mime,expected] of [['image/png','image/png'],['image/svg+xml','application/octet-stream']]){
    const blob=imageBlob({mime,base64});assert.equal(blob.type,expected);assert.deepEqual([...new Uint8Array(await blob.arrayBuffer())],[0,128,255,17])
  }
})

 test('private extension mounts do not leak into the core contract',()=>{
  assert.equal(Object.hasOwn(Mount,'FLAC_VALIDATION'),false)
  assert.equal(Object.hasOwn(Mount,'METADATA_BATCH_CONFIRM'),false)
  assert.equal(registeredActions(['mora_tag_validator'],FLAC_VALIDATION_MOUNT).length,1)
  assert.equal(registeredActions(['online_metadata_manager'],'metadata-manager.batch.confirm').length,1)
 })

test('declaration import rejection and malformed manifest are isolated from valid plugins',async()=>{
 const valid={id:'valid',name:'Valid'}
 const result=await readExtensionDeclarations({'./broken/index.js':()=>import('data:text/javascript,throw new Error("manifest startup failed")'),'./invalid/index.js':async()=>({ID:'invalid',NAME:'Invalid',default:{actions:[null]}}),'./valid/index.js':async()=>({ID:'valid',NAME:'Valid',default:{actions:[],pages:[]}})},{'./broken/extension.json':{id:'broken',name:'Broken'},'./invalid/extension.json':{id:'invalid',name:'Invalid'},'./valid/extension.json':valid})
 assert.deepEqual(result.extensions,[{id:'valid',name:'Valid',order:100,actions:[],pages:[]}]);assert.match(result.errors.broken,/manifest startup failed/);assert.match(result.errors.invalid,/Invalid extension declaration/)
 assert.equal(extensionLoadError('demo'),'');assert.equal(registeredActions(['demo'],'track.actions').length,2)
 assert.equal(registeredPages(['flac_manager']).length,1)
})

test('physical removal and new declarations need no fixed frontend registry entries',async()=>{
  const {mkdtemp,writeFile,copyFile,mkdir,rm}=await import('node:fs/promises')
  const {tmpdir}=await import('node:os');const {join}=await import('node:path');const {pathToFileURL}=await import('node:url')
  const root=await mkdtemp(join(tmpdir(),'resonance-no-plugins-'))
  try{
    await writeFile(join(root,'package.json'),'{"type":"module"}')
    await copyFile(new URL('../frontend/src/extensions/registry.js',import.meta.url),join(root,'registry.js'))
    const url=pathToFileURL(root+'/');const empty=await import(url.href+'registry.js?empty')
    await empty.loadExtensions(await extensionEntries(url,url));assert.deepEqual(empty.registeredPages(['demo']),[]);assert.deepEqual(empty.explicitPageRoutes(),[]);assert.equal(empty.extensionLoadError('demo'),'')
    await mkdir(join(root,'fresh'));await writeFile(join(root,'fresh/index.js'),`import spec from './extension.json' with {type:'json'};export const {id:ID,name:NAME}=spec;export default {pages:[{id:'main',component:()=>null}]}`);await writeFile(join(root,'fresh/extension.json'),JSON.stringify({id:'fresh',name:'Fresh'}))
    const fresh=await import(url.href+'registry.js?fresh');await fresh.loadExtensions(await extensionEntries(url,url));assert.equal(fresh.registeredPages(['fresh'])[0].extensionId,'fresh')
  }finally{await rm(root,{recursive:true,force:true})}
})


test('display name changes preserve all fixed IDs, actions, routes and plugin-owned requests',async()=>{
 const {mkdtemp,cp,writeFile,readFile,rm}=await import('node:fs/promises')
 const {tmpdir}=await import('node:os');const {join}=await import('node:path');const {pathToFileURL}=await import('node:url')
 const root=await mkdtemp(join(tmpdir(),'resonance-fixed-identity-'))
 try{
   const project=new URL('../',import.meta.url)
   for(const dir of ['frontend','backend','contracts'])await cp(new URL(dir+'/',project),join(root,dir),{recursive:true,filter:source=>!source.includes('node_modules')&&!source.includes('__pycache__')&&!source.includes('/dist/')})
   const front=pathToFileURL(join(root,'frontend/src/extensions')+'/'),back=pathToFileURL(join(root,'backend/extensions')+'/')
   const before=await extensionEntries(front,back),changed=[]
   for(const [path,manifest] of Object.entries(before.manifests)){
     const {id,name}=manifest
     assert.equal(new URL(path).pathname.split('/').at(-2),id)
     assert.deepEqual(Object.keys(manifest).sort(),['id','name','order'])
     await writeFile(new URL(path),JSON.stringify({...manifest,name:'测试 '+name}))
     changed.push({id,name})
   }
   assert.equal(changed.length,9)
   const registry=await import(front.href+'registry.js')
   const input=await extensionEntries(front,back);await registry.loadExtensions(input)
   for(const {id,name} of changed){
     const entry=await import(front.href+id+'/index.js')
     assert.equal(entry.ID,id);assert.equal(entry.NAME,'测试 '+name);assert.equal(registry.extensionName(id),'测试 '+name)
     assert.equal(registry.extensionLoadError(id),'')
     for(const action of entry.default.actions||[]){
       assert.ok(registry.registeredActions([id],action.mount).some(a=>a.id===action.id&&a.extensionId===id&&a.key===id+':'+a.id))
     }
     for(const page of entry.default.pages||[]){
       const actual=registry.registeredPages([id]).find(p=>p.id===page.id)
       assert.equal(actual.extensionId,id);assert.equal(actual.path,page.path||`/extensions/${id}/${page.id}`)
     }
   }
   assert.equal(registry.registeredActions(['online_metadata_manager'],'extension.settings')[0].label,'测试 Online Metadata Manager 设置')
   assert.equal(registry.registeredPages(['qobuz_downloader'])[0].label,'测试 Qobuz Downloader')
   assert.equal(registry.registeredActions(['mora_tag_validator'],'flac-manager.validation')[0].extensionId,'mora_tag_validator')
   assert.equal(registry.registeredPages(['flac_manager'])[0].path,'/flac-manager')
   // Evaluate the real component request functions with their fixed imported bindings.
   const wrappers=[['demo','DemoDialog.vue','track.info'],['demo','DemoLibraryPage.vue','library.list'],['mora_tag_validator','StructureValidation.vue','structure.validate'],['album_organizer','OrganizerDialog.vue','call'],['online_metadata_manager','MetadataSettings.vue','call'],['online_metadata_manager','MetadataSettings.vue','providerRequest'],['online_metadata_manager','MetadataBatchPage.vue','call'],['online_metadata_manager','MetadataFieldPanel.vue','request'],['online_metadata_manager','AssociationPanel.vue','request'],['qobuz_downloader','QobuzPage.vue','call'],['qobuz_downloader','QobuzPublish.vue','call'],['netease_lyrics','OnlineLyricsDialog.vue','call']]
   for(const [folder,file,action] of wrappers){
     const {ID}=await import(front.href+folder+'/index.js'),text=await readFile(new URL(folder+'/'+file,front),'utf8')
     assert.match(text,/import \{ID(?:,NAME)?\} from '\.\/index\.js'/)
     const calls=[],dispatch=(...args)=>calls.push(args),controller=new AbortController(),track={trackId:'track'}
     if(['track.info','library.list','structure.validate'].includes(action)){
       const line=text.split('\n').find(l=>l.includes(`dispatch(ID,'${action}'`));assert.ok(line)
       const expression=line.slice(line.indexOf('dispatch('));new Function('ID','dispatch','props','request',expression)(ID,dispatch,{context:{trackId:'track',token:'snapshot'}},controller)
     }else{
       const line=text.split('\n').find(l=>l.includes(`const ${action}=`)||l.includes(`,${action}=`));assert.ok(line)
       const definition='const '+line.slice(line.indexOf(action+'='));const fn=new Function('ID','dispatch','controller','track','MetadataAction',definition+';return '+action)(ID,dispatch,controller,track,{PROVIDER_SETTINGS:'provider.settings'})
       if(action==='providerRequest')fn('qobuz','settings.get',{},controller.signal);else fn('probe',{})
     }
     assert.equal(calls[0][0],ID,folder+'/'+file)
   }
   const apple=await readFile(new URL('apple_artist_artwork/AppleArtworkDialog.vue',front),'utf8');assert.match(apple,/extension=ID/)
   for(const [folder,file] of [['mora_tag_validator','MoraDialog.vue'],['audio_integrity','IntegrityDialog.vue']])assert.match(await readFile(new URL(folder+'/'+file,front),'utf8'),/:extension-id="ID"/)
   const requests=[],oldFetch=globalThis.fetch
   try{
     globalThis.fetch=async(url,options)=>{requests.push({url,options});return {ok:true,json:async()=>({ok:true,data:{}})}}
     const transport=await import(front.href+'flac_manager/transport.js');await transport.call('inspect',{id:'test'})
     assert.equal(requests[0].options.headers['X-Resonance-Extension'],'flac_manager');assert.equal(JSON.parse(requests[0].options.body).extension,'flac_manager')
   }finally{globalThis.fetch=oldFetch}
   const [path,manifest]=Object.entries(input.manifests)[0]
   const mismatched=await registry.readExtensionDeclarations(input.entries,{...input.manifests,[path]:{...manifest,id:'wrong_owner'}})
   assert.match(mismatched.errors[manifest.id],/Invalid extension declaration/);assert.equal(mismatched.extensions.length,8)
   const duplicate=await registry.readExtensionDeclarations(input.entries,{...input.manifests,[`other/${manifest.id}/extension.json`]:manifest})
   assert.ok(duplicate.errors[manifest.id]);assert.equal(duplicate.extensions.length,8)
 }finally{await rm(root,{recursive:true,force:true})}
})
