import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {registeredActions} from '../frontend/src/extensions/registry.js'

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
async function hostFixture(){
  let allowed=false,cleanup,callback,provided
  const calls=[],loads=[]
  const source=(await src('host.js')).replace(/^import .*\n/gm,'').replace(/export function /g,'function ')
  const dependencies={
    inject:()=>provided,provide:(_,value)=>provided=value,shallowRef:ref,
    watch:(get,fn)=>{callback=()=>{cleanup?.();cleanup=undefined;fn(get(),undefined,f=>cleanup=f)};callback()},
    api:(path,method,data,signal)=>{const d=deferred();calls.push({...d,path,signal});return d.promise},
    registeredActions:(ids,mount)=>registeredActions(ids,mount).map(a=>({...a,component:()=>{const d=deferred();loads.push(d);return d.promise}}))
  }
  const {provideExtensions,useExtensions}=new Function(...Object.keys(dependencies),source+'\nreturn {provideExtensions,useExtensions}')(...Object.values(dependencies))
  const host=provideExtensions(()=>allowed);assert.equal(useExtensions(),host)
  return {host,calls,loads,access(value){allowed=value;callback()},dispose(){cleanup?.()}}
}

test('session registry fetch is skipped offline and discarded on logout or unmount',async()=>{
  const {host,calls,access,dispose}=await hostFixture()
  assert.equal(calls.length,0);assert.deepEqual(host.actions('track.actions'),[])
  access(true);assert.equal(calls[0].path,'/extensions')
  access(false);assert.equal(calls[0].signal.aborted,true)
  calls[0].resolve(['demo']);await flush();assert.deepEqual(host.actions('track.actions'),[])
  access(true);calls[1].resolve(['demo']);await flush();assert.equal(host.actions('track.actions').length,1)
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
  const deps={ref,onMounted:f=>mount=f,onBeforeUnmount:f=>dispose=f,defineProps:()=>({context:{trackId:'selected / B'}}),api:(path,method,data,signal)=>{const d=deferred();calls.push({...d,path,signal});return d.promise}}
  const state=new Function(...Object.keys(deps),source+'\nreturn {track,loading,error,load}')(...Object.values(deps))
  const first=mount();assert.equal(calls[0].path,'/extensions/demo/tracks/selected%20%2F%20B');assert.equal(state.loading.value,true)
  calls[0].reject(new Error('not found'));await first;assert.equal(state.error.value,'not found');assert.equal(state.loading.value,false)
  const second=state.load();const third=state.load();assert.equal(calls[1].signal.aborted,true)
  calls[1].resolve({id:'old'});await second;assert.equal(state.track.value,null)
  calls[2].resolve({id:'selected / B',title:'Backend title'});await third;assert.equal(state.track.value.title,'Backend title')
  const fourth=state.load();dispose();assert.equal(calls[3].signal.aborted,true);calls[3].resolve({id:'late'});await fourth;assert.equal(state.track.value,null)
})

test('TrackTable mount forwards the clicked row without changing the playing track',async()=>{
  const text=await readFile(new URL('../frontend/src/components/TrackTable.vue',import.meta.url),'utf8')
  const source=text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  const opened=[],calls=[],action=registeredActions(['demo'],'track.actions')[0]
  const deps={ref,computed:fn=>({get value(){return fn()}}),watch:()=>{},onMounted:()=>{},onUnmounted:()=>{},nextTick:async()=>{},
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
    const [action]=registeredActions(['demo','integrity'],mount)
    assert.equal(action.label,'音频完整性检查');assert.equal(action.dialogClass,'scan-report-dialog')
  }
  assert.equal(registeredActions(['demo','integrity'],'track.actions')[0].key,'demo:track-info')
  assert.deepEqual(registeredActions(['integrity'],'track.actions'),[])
})

test('album and folder menus forward the selected scope to the common host',async()=>{
  const albumText=await readFile(new URL('../frontend/src/views/LibraryView.vue',import.meta.url),'utf8')
  const section=albumText.slice(albumText.indexOf('const albumActions='),albumText.indexOf('async function action(kind)'))
  const action=registeredActions(['integrity'],'album.actions')[0],opened=[]
  const deps={computed:fn=>({get value(){return fn()}}),downloads:null,FileAudio:'FileAudio',ListPlus:'ListPlus',Plus:'Plus',Puzzle:'Puzzle',albumExtensionActions:ref([action]),extensions:{open:(...args)=>opened.push(args)},route:{params:{id:'album-B'}},album:ref({album:'Selected Album'})}
  const albumState=new Function(...Object.keys(deps),section+'return {albumActions,albumAction}')(...Object.values(deps))
  assert.equal(albumState.albumActions.value.at(-1).key,action.key);albumState.albumAction(action.key)
  assert.deepEqual(opened,[[action,{albumId:'album-B',name:'Selected Album'}]])
  const folderText=await readFile(new URL('../frontend/src/views/FoldersView.vue',import.meta.url),'utf8')
  const folderFn=folderText.slice(folderText.indexOf('function closeMenu()'),folderText.indexOf('async function openMenu('))
  const folderAction=registeredActions(['integrity'],'folder.actions')[0],menu=ref({root:'R',path:'sub/disc',name:'disc'})
  const {extensionAction}=new Function('menu','extensions',folderFn+'return {extensionAction}')(menu,deps.extensions)
  extensionAction(folderAction);assert.equal(menu.value,null)
  assert.deepEqual(opened.at(-1),[folderAction,{rootId:'R',path:'sub/disc',name:'disc'}])
  menu.value={root:'R',path:'sub/song.flac',track:{id:'T'}};extensionAction(folderAction);assert.equal(opened.length,2)
  assert.match(folderText,/<template v-if="!menu.track"><button v-for="a in folderExtensionActions"/)
})

async function integrityFixture(endpoint='/extensions/integrity/scans'){
  const text=await src('shared/ScanReport.vue'),source=text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  let dispose;const calls=[],timers=[]
  const watchers=new Map(),observedRef=value=>({get value(){return value},set value(next){value=next;watchers.get(this)?.()}})
  const deps={ref:observedRef,watch:(r,fn)=>watchers.set(r,fn),computed:fn=>({get value(){return fn()}}),onBeforeUnmount:f=>dispose=f,defineProps:()=>({context:{rootId:'R',path:'sub',name:'Folder'},endpoint,labels:{no_md5:'无 MD5'}}),ShieldCheck:{},AlertTriangle:{},CheckCircle2:{},Clock:{},FileAudio:{},StopCircle:{},Search:{},query:p=>new URLSearchParams(p).toString(),setTimeout:fn=>{timers.push(fn);return timers.length},clearTimeout:()=>{},api:(path,method,data,signal)=>{const d=deferred();calls.push({...d,path,method,data,signal});return d.promise}}
  const state=new Function(...Object.keys(deps),source+'\nreturn {report,error,start,stop,refresh,changeFilter,page,goPage,currentPage,pageCount,pageNumbers,running,percent,keyword,filtering}')(...Object.values(deps))
  return {state,calls,timers,dispose:()=>dispose()}
}

test('integrity report starts once, pages results, and cancels on close',async()=>{
  const {state,calls,dispose}=await integrityFixture()
  const first=state.start();await state.start();assert.equal(calls.length,1);assert.equal(calls[0].method,'POST');assert.deepEqual(calls[0].data,{rootId:'R',path:'sub',name:'Folder'})
  calls[0].resolve({id:'job',state:'running',processed:0,total:130});await flush()
  assert.match(calls[1].path,/job\?filter=problems&offset=0/)
  calls[1].resolve({id:'job',state:'running',processed:64,total:130,result_total:64});await first
  assert.equal(state.percent.value,49)
  state.changeFilter('all');assert.match(calls[2].path,/filter=all&offset=0/)
  state.page(50);assert.equal(calls.length,3)
  calls[2].resolve({id:'job',state:'running',processed:64,total:130,result_total:64});await flush()
  state.page(50);assert.match(calls[3].path,/filter=all&offset=50/)
  calls[3].resolve({id:'job',state:'running',processed:128,total:130,result_total:128});await flush();assert.equal(state.report.value.processed,128)
  dispose();assert.equal(calls[4].method,'DELETE');assert.match(calls[4].path,/\/job$/);calls[4].resolve({})
})

test('closing while scan creation is pending cancels the returned job',async()=>{
  const {state,calls,dispose}=await integrityFixture();const first=state.start();dispose()
  calls[0].resolve({id:'late',state:'running'});await flush();assert.equal(calls[1].method,'DELETE');assert.match(calls[1].path,/\/late$/)
  calls[1].resolve({});await first;assert.equal(state.report.value,null)
})

 test('integrity pagination shows meaningful counts and bounded page numbers',async()=>{
  const {state,calls}=await integrityFixture()
  state.report.value={id:'job',state:'complete',result_total:95}
  assert.equal(state.pageCount.value,2);assert.deepEqual(state.pageNumbers.value,[1,2])
  state.report.value.result_total=1200;assert.deepEqual(state.pageNumbers.value,[1,2,'gap-24',24])
  state.goPage(12);assert.equal(state.currentPage.value,12);assert.deepEqual(state.pageNumbers.value,[1,'gap-11',11,12,13,'gap-24',24])
  assert.match(calls[0].path,/offset=550/);state.goPage(25);assert.equal(calls.length,1)
 })


test('mora is separately registered and contributes only album and folder actions',async()=>{
  for(const mount of ['album.actions','folder.actions']){
    const actions=registeredActions(['integrity','mora'],mount)
    assert.deepEqual(actions.map(a=>a.label),['音频完整性检查','mora 标准标签检查'])
    assert.equal(registeredActions(['mora'],mount)[0].key,`mora:${mount}`)
  }
  assert.deepEqual(registeredActions(['mora'],'track.actions'),[])
  const mora=await src('mora/MoraDialog.vue'),integrity=await src('integrity/IntegrityDialog.vue')
  assert.match(mora,/endpoint="\/extensions\/mora\/scans"/)
  assert.match(integrity,/endpoint="\/extensions\/integrity\/scans"/)
})

for(const plugin of ['integrity','mora'])test(`${plugin} report search resets page, persists through polling and ignores stale requests`,async()=>{
  const {state,calls,timers,dispose}=await integrityFixture(`/extensions/${plugin}/scans`)
  const first=state.start();calls[0].resolve({id:'job',state:'running'});await flush()
  calls[1].resolve({id:'job',state:'running',result_total:130});await first
  state.goPage(3);assert.equal(state.currentPage.value,3)
  state.keyword.value='君が & mix';assert.equal(state.currentPage.value,1);assert.equal(calls[2].signal.aborted,true)
  const params=call=>new URL(call.path,'http://localhost').searchParams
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
