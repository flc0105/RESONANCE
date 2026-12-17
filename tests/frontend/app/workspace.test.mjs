import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile,readdir,mkdtemp,cp,rm,writeFile,stat} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,dirname,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {readOnlineLyrics,saveOnlineLyricOffset} from '../../../frontend/src/features/playback/lyrics-resource.js'
const src=fileURLToPath(new URL('../../../frontend/src/',import.meta.url))
const code=async name=>(await readFile(join(src,name),'utf8')).replace(/^import .*\n/gm,'').replace(/^export /gm,'')
const instantiate=(text,args,result)=>new Function(...Object.keys(args),text+'\nreturn '+result)(...Object.values(args))
const tick=()=>new Promise(r=>setTimeout(r,0))
// Model synchronous observation of the public snapshot in framework-free session tests.
function observeSnapshot(store){
 let value=store.enabledLibraryIds;const observers=new Set()
 Object.defineProperty(store,'enabledLibraryIds',{get:()=>value,set:next=>{if(next===value)return;value=next;for(const notify of observers)notify(next)}})
 return (get,notify,options)=>{assert.equal(options.flush,'sync');assert.equal(get(),value);observers.add(notify);return ()=>observers.delete(notify)}
}

test('online session works on its own; local session restores downloads without API, timers or online observers',async()=>{
 const onlineText=await code('app/session/app-session.js'),localText=await code('features/offline/app-session.js')
 function setup(mode,enabled=true){
  const calls=[],mounted=[],unmounted=[],listeners=new Map(),timers=[],sources=[];let eligible=true,busy=false
  class EventSource{constructor(url){this.url=url;this.handlers=new Map();sources.push(this)}addEventListener(name,fn){this.handlers.set(name,fn)}emit(name,data){this.handlers.get(name)?.({data:JSON.stringify(data)})}close(){this.closed=true}}
  const window={addEventListener:(n,fn)=>listeners.set(n,fn),removeEventListener:(n,fn)=>{if(listeners.get(n)===fn)listeners.delete(n)}}
  const record=(n,...args)=>calls.push([n,...args]),p={init(){},sessionEvents(){return {}},transportConnected(){},transportDisconnected(){},restoreSession:items=>record('restore',items),clearSession:()=>record('clear'),disposeMode:()=>record('dispose')}
  const l={invalidateRefresh(){},resetLibrarySnapshot(){},refresh:async()=>record('refresh'),fail:e=>record('error',e.message),notify:t=>record('notify',t)}
  const api=async(path)=>{record('api',path);return {authenticated:true,must_change_password:false}}
  const core=instantiate(onlineText,{watch:()=>()=>{},ref:v=>({value:v}),onMounted:fn=>mounted.push(fn),onUnmounted:fn=>unmounted.push(fn),api,clearFolder:()=>record('folder'),libraryPositions:{clear:()=>record('positions')},window,EventSource,setTimeout:(fn,delay)=>{timers.push({fn,delay});return timers.length},clearTimeout:()=>{}},'{useAppSession,createOnlineSession}')
  const args={...core,isOffline:()=>mode,eligible:()=>eligible,access:v=>{eligible=v;record('access',v)},enterOffline:async()=>record('enterOffline'),enterOnline:async()=>record('enterOnline'),localTracks:async()=>[{id:'saved'}],useDownloads:()=>({reset:()=>record('resetDownloads'),busy:()=>busy}),window}
  const feature=enabled?instantiate(localText,args,'useOfflineAppSession'):core.useAppSession
  const session=feature({p,l,storage:{},onKey:()=>{}});mounted.forEach(fn=>fn())
  return {session,calls,listeners,timers,sources,dispose:()=>unmounted.forEach(fn=>fn()),deny:()=>{eligible=false},setBusy:v=>{busy=v}}
 }
 const base=setup(false,false);await tick();assert.equal(base.session.ready.value,true);assert.equal(base.session.auth.value,true);assert.deepEqual(base.calls.map(c=>c[0]),['api','refresh','restore']);assert.equal(base.timers.length,0);assert.equal(base.sources.length,1);assert.equal(base.sources[0].url,'/api/events');assert.equal(base.session.switchMode,undefined);base.dispose();assert.equal(base.listeners.size,0);assert.equal(base.sources[0].closed,true)
 const online=setup(false);await tick();assert.ok(online.calls.some(c=>c[0]==='access'&&c[1]===true));online.setBusy(true);await online.session.switchMode();assert.ok(online.calls.some(c=>c[0]==='notify'));online.setBusy(false);await online.session.switchMode();assert.ok(online.calls.some(c=>c[0]==='enterOffline'));online.listeners.get('auth-expired')();assert.equal(online.session.auth.value,false);assert.ok(online.calls.some(c=>c[0]==='access'&&c[1]===false));online.dispose();assert.equal(online.listeners.size,0)
 const local=setup(true);await tick();assert.equal(local.session.ready.value,true);assert.equal(local.session.auth.value,true);assert.deepEqual(local.calls,[['restore',[{id:'saved'}]]]);assert.equal(local.timers.length,0);assert.equal(local.sources.length,0);assert.deepEqual([...local.listeners.keys()],['storage']);local.deny();local.listeners.get('storage')();await tick();assert.equal(local.session.auth.value,false);assert.ok(local.calls.some(c=>c[0]==='enterOnline'));assert.ok(!local.calls.some(c=>c[0]==='api'));local.dispose();assert.equal(local.listeners.size,0)
})

test('SSE snapshots restore active scans, completion refreshes, and reconnect does not poll',async()=>{
 const text=await code('app/session/app-session.js'),sources=[],timers=[],calls=[]
 class EventSource{constructor(url){this.url=url;this.handlers=new Map();sources.push(this)}addEventListener(n,fn){this.handlers.set(n,fn)}emit(n,v){this.handlers.get(n)?.({data:JSON.stringify(v)})}close(){this.closed=true}}
 const create=instantiate(text,{watch:()=>()=>{},EventSource,api:async(path)=>{calls.push(path);return {authenticated:true}},setTimeout:(fn,delay)=>{timers.push({fn,delay});return timers.length},clearTimeout:()=>{},window:{addEventListener(){},removeEventListener(){}}},'createOnlineSession')
 const lifecycle=new AbortController(),l={invalidateRefresh(){},resetLibrarySnapshot(){},scan:{running:false},refresh:async()=>calls.push('refresh'),notify:s=>calls.push(s),fail:e=>assert.fail(e.message)},ctx={p:{init(){},sessionEvents(){return {}},transportConnected(){calls.push("sse.open")},transportDisconnected(){calls.push("sse.error")},restoreSession(){}},l,auth:{value:false},mustChange:{value:false},signal:lifecycle.signal,expire(){session.expire()},onKey(){},clearLibrarySession(){}}
 const session=create(ctx);await session.accept({authenticated:true});assert.equal(sources.length,1);assert.equal(timers.length,0)
 const first=sources[0];first.onopen();assert.equal(calls.at(-1),'sse.open');first.emit('snapshot',{'scan.state':{running:true,processed:12}});await tick();assert.deepEqual(l.scan,{running:true,processed:12});assert.equal(calls.filter(x=>x==='refresh').length,2)
 first.emit('scan.state',{running:false,processed:30});first.emit('library.changed',{running:false,processed:30});await tick();assert.equal(l.scan.running,false);assert.equal(calls.filter(x=>x==='refresh').length,3);assert.equal(calls.filter(x=>typeof x==='string'&&!x.startsWith('/')&&x!=='refresh'&&!x.startsWith('sse.')).length,1);assert.equal(timers.length,0)
 first.emit('collection.changed',{source:'old',target:'new'});await tick();assert.equal(calls.filter(x=>x==='refresh').length,4);assert.equal(calls.filter(x=>typeof x==='string'&&!x.startsWith('/')&&x!=='refresh'&&!x.startsWith('sse.')).length,1);
 first.onerror();assert.equal(calls.at(-1),'sse.error');assert.equal(first.closed,true);assert.equal(timers[0].delay,1000);await timers[0].fn();assert.equal(sources.length,2);assert.equal(calls.filter(x=>x==='/session').length,1)
 first.emit('scan.state',{running:true,processed:99});assert.equal(l.scan.running,false)
 const second=sources[1];second.onopen();assert.equal(calls.at(-1),'sse.open');second.emit('snapshot',{'scan.state':{running:false,processed:45}});await tick();assert.equal(l.scan.processed,45);assert.equal(calls.filter(x=>x==='refresh').length,5);assert.ok(!calls.includes('/scan'))
 second.onerror();assert.equal(timers[1].delay,1000);session.dispose();await timers[1].fn();assert.equal(sources.length,2);assert.equal(second.closed,true)
})

test('consumer renewal replaces the exact shared EventSource through normal reconnect and ignores old events',async()=>{
 const sources=[],timers=[],calls=[];let renew
 class EventSource{constructor(url){this.url=url;this.handlers=new Map();sources.push(this)}addEventListener(n,fn){this.handlers.set(n,fn)}emit(n,v){this.handlers.get(n)?.({data:JSON.stringify(v)})}close(){this.closed=true}}
 const create=instantiate(await code('app/session/app-session.js'),{watch:()=>()=>{},EventSource,api:async(path)=>{calls.push(path);return {authenticated:true}},setTimeout:(fn,delay)=>{timers.push({fn,delay});return timers.length},clearTimeout:()=>{},window:{removeEventListener(){}}},'createOnlineSession')
 const p={init(){},sessionEvents(_,fn){renew=fn;return {'test.position':{receive:v=>calls.push(v)}}},transportConnected(){calls.push('open')},transportDisconnected(){calls.push('closed')},restoreSession(){}}
 const l={invalidateRefresh(){},resetLibrarySnapshot(){},refresh:async()=>{},notify(){},fail:e=>assert.fail(e.message)}
 const session=create({p,l,auth:{value:false},mustChange:{value:false},signal:new AbortController().signal,clearLibrarySession(){}});await session.accept({authenticated:true})
 const old=sources[0];old.onopen();assert.equal(renew(),true);assert.equal(renew(),false);assert.equal(old.closed,true);assert.equal(timers.length,1)
 old.onerror();old.emit('test.position','old');assert.equal(timers.length,1);assert.ok(!calls.includes('old'))
 await timers[0].fn();assert.equal(sources.length,2);const fresh=sources[1];fresh.onopen();fresh.emit('test.position','new');assert.equal(calls.at(-1),'new');assert.equal(calls.filter(x=>x==='/session').length,1)
 session.dispose();assert.equal(renew(),false);assert.equal(fresh.closed,true)
})

test('one library snapshot state rejects superseded SSE, settings and parallel refresh results',async()=>{
 const requests=[],writes=[],sources=[],applied=[],queue=['A','B']
 const api=(path,method,data)=>path==='/settings'?new Promise((resolve,reject)=>writes.push({resolve,reject,method,data})):path==='/stats'?new Promise((resolve,reject)=>requests.push({resolve,reject})):Promise.resolve(path==='/playlists'?[]:{favorites:[],album_favorites:[],counts:{}})
 const definition=instantiate(await code('features/library/library.js'),{defineStore:(name,value)=>value,api},'useLibrary')
 const l=definition.state();for(const [name,fn] of Object.entries(definition.actions))l[name]=fn
 l.fail=e=>applied.push(e.message);l.notify=()=>{}
 class EventSource{constructor(){this.handlers=new Map();sources.push(this)}addEventListener(n,fn){this.handlers.set(n,fn)}emit(n,v){this.handlers.get(n)?.({data:JSON.stringify(v)})}close(){}}
 const create=instantiate(await code('app/session/app-session.js'),{watch:observeSnapshot(l),EventSource,api,window:{addEventListener(){},removeEventListener(){}},setTimeout,clearTimeout},'createOnlineSession')
 const p={init(){},sessionEvents(){return {}},restoreSession(){},retainEnabledLibraries(ids){applied.push(ids);for(let i=queue.length-1;i>=0;i--)if(!ids.includes(queue[i]))queue.splice(i,1)}}
 // Session registration and later refresh can use different receivers for the same store state.
 const session=create({p,l:new Proxy(l,{}),auth:{value:false},mustChange:{value:false},signal:new AbortController().signal,clearLibrarySession(){}})
 const stats=ids=>({libraries:ids.map(id=>({id}))})
 const accepting=session.accept({authenticated:true});requests.shift().resolve(stats(['A','B']));await accepting
 assert.deepEqual(applied,[['A','B']]);const source=sources[0]
 source.emit('collection.changed',{});const old=requests.shift()
 source.emit('collection.changed',{});old.resolve(stats(['A']));await tick()
 assert.deepEqual(queue,['A','B']);assert.equal(applied.length,1)
 requests.shift().resolve(stats(['A','B']));await tick();assert.equal(applied.length,2)
 const stale=l.refresh();const staleRequest=requests.shift();const saving=l.saveLibraries([{id:'A',enabled:true},{id:'B',enabled:true}])
 const during=l.refresh();requests.shift().resolve(stats(['A']));await during
 const write=writes.shift();assert.equal(write.method,'PATCH');assert.deepEqual(write.data,{libraries:[{id:'A',enabled:true},{id:'B',enabled:true}]});write.resolve(write.data);await saving;const latest=l.refresh();requests.shift().resolve(stats(['A','B']));await latest
 staleRequest.resolve(stats(['A']));await stale;assert.deepEqual(queue,['A','B']);assert.equal(applied.length,4)
 const older=l.refresh();const olderRequest=requests.shift();const newer=l.refresh();requests.shift().resolve(stats(['A','B']));await newer
 olderRequest.resolve(stats([]));await older;assert.deepEqual(queue,['A','B']);assert.equal(applied.length,5)
 const failure=l.refresh();requests.shift().reject(Error('network'));await assert.rejects(failure,/network/);assert.deepEqual(queue,['A','B'])
 const confirmed=l.saveLibraries([{id:'A',enabled:true},{id:'B',enabled:false}]);source.emit('collection.changed',{});const ownEvent=requests.shift();const committed=writes.shift();committed.resolve(committed.data);await confirmed;assert.deepEqual(queue,['A']);assert.deepEqual(applied.at(-1),['A'])
 const afterSaveFailure=l.refresh();requests.shift().reject(Error('network'));await assert.rejects(afterSaveFailure,/network/);assert.deepEqual(queue,['A']);ownEvent.reject(Error('SSE failed'));await tick();assert.deepEqual(queue,['A'])
 const empty=l.refresh();requests.shift().resolve(stats([]));await empty;assert.deepEqual(queue,[]);assert.deepEqual(applied.at(-1),[])
 const pending=l.refresh();const pendingRequest=requests.shift();session.dispose();pendingRequest.resolve(stats(['A']));await pending;assert.deepEqual(applied.at(-1),[])
})

test('scan command response cannot overwrite newer SSE state',async()=>{
 let resolve;const api=()=>new Promise(r=>resolve=r),store=instantiate(await code('features/library/library.js'),{defineStore:(name,definition)=>definition,api},'useLibrary')
 const state=store.state(),start=store.actions.start.call(state);state.scan={running:false,processed:9};resolve({running:true,processed:0});await start;assert.deepEqual(state.scan,{running:false,processed:9})
})

test('scan sends optional scope through one existing command without GET polling',async()=>{
 const calls=[],api=async(...args)=>{calls.push(args);return {running:true}},store=instantiate(await code('features/library/library.js'),{defineStore:(name,definition)=>definition,api},'useLibrary'),state=store.state()
 await store.actions.start.call(state);await store.actions.start.call(state,false,{library_id:'r'});await store.actions.start.call(state,false,{library_id:'r',folder:'A/B'});await store.actions.start.call(state,true)
 assert.deepEqual(calls,[['/scan','POST',{force:false}],['/scan','POST',{force:false,library_id:'r'}],['/scan','POST',{force:false,library_id:'r',folder:'A/B'}],['/scan','POST',{force:true}]])
})

test('workspace supplies one common set of views with independent resource sources and optional download UI',async()=>{
 const core=instantiate(await code('app/workspace.js'),{useAppSession:()=>{},readOnlineLyrics,saveOnlineLyricOffset},'{onlineWorkspace,configureWorkspace,getWorkspace}')
 const names=['Download','PlayCircle','MicVocal','Ellipsis','DownloadDialog','DownloadMenuItem','CacheSettings'];const icons=Object.fromEntries(names.map(n=>[n,n]))
 const localDetails=async id=>({id,local:true}),localLyrics=async id=>({id,lines:[]}),localCover=async id=>new Blob([id]);const useDownloads=()=>({});const useOfflineAppSession=()=>{}
 const feature=instantiate(await code('features/offline/workspace.js'),{...icons,...core,localDetails,localLyrics,localCover,useDownloads,useOfflineAppSession,offlinePaths:['/downloads','/now-playing','/lyrics','/queue','/info','/signal','/menu']},'createOfflineWorkspace')
 const groups=[{label:'LIBRARY',items:[['/albums','专辑']]},{label:'PLAYBACK',items:[['/now-playing','正在播放']]}]
 assert.equal(core.getWorkspace().downloads,null);assert.equal(core.getWorkspace().homePath(),'/home');assert.equal(core.getWorkspace().details('a/b',p=>p),'/tracks/a%2Fb')
 const online=feature(false);assert.equal(online.downloads.Dialog,'DownloadDialog');assert.equal(online.downloads.MenuItem,'DownloadMenuItem');assert.equal(online.downloads.Settings,'CacheSettings');assert.equal(online.cover('hash',false),'/api/artwork/hash');assert.equal(await (await online.cover('id',true)).text(),'id');assert.deepEqual(online.navigationGroups(groups)[0].items.map(x=>x[0]),['/albums','/downloads'])
 const offline=feature(true);assert.equal(offline.online,false);assert.equal(offline.saveLyricOffset,null);assert.equal(online.saveLyricOffset,saveOnlineLyricOffset);assert.equal(offline.downloads,null);assert.deepEqual(await offline.details('a',()=>assert.fail('network')), {id:'a',local:true});assert.deepEqual(await offline.lyrics('a',()=>assert.fail('network')),{id:'a',lines:[]});assert.equal(await (await offline.cover('id')).text(),'id');assert.deepEqual(offline.navigationGroups(groups).flatMap(g=>g.items.map(x=>x[0])),['/downloads','/now-playing']);assert.equal(offline.homePath(),'/downloads');core.configureWorkspace(offline);assert.equal(core.getWorkspace(),offline);core.configureWorkspace();assert.equal(core.getWorkspace().downloads,null)
})

test('physical removal of the feature leaves no dangling frontend imports and default mounting has no download route',async()=>{
 const dir=await mkdtemp(join(tmpdir(),'resonance-detach-'))
 try{
  await cp(src,join(dir,'frontend/src'),{recursive:true});await cp(resolve(src,'../package.json'),join(dir,'frontend/package.json'));await cp(resolve(src,'../../contracts'),join(dir,'contracts'),{recursive:true});await cp(resolve(src,'../../backend/extensions'),join(dir,'backend/extensions'),{recursive:true});const root=join(dir,'frontend/src'),main=join(root,'main.js')
  await rm(join(root,'features/offline'),{recursive:true,force:true})
  const raw=await readFile(main,'utf8'),detached=raw.replace(/^import \{startOfflineSupport\}.*\n/m,'').replace('startOfflineSupport(mountApplication)','mountApplication()')
  assert.notEqual(raw,detached);await writeFile(main,detached)
  async function walk(path){for(const entry of await readdir(path,{withFileTypes:true})){const file=join(path,entry.name);if(entry.isDirectory())await walk(file);else if(/\.(?:js|vue|mjs)$/.test(entry.name)){
    const text=await readFile(file,'utf8');assert.doesNotMatch(text,/from ['"][^'"\n]*features\/offline|\bisOffline\(/,file)
    const imports=[...text.matchAll(/(?:\bfrom\s*|\bimport\s*(?:\(\s*)?)['"](\.[^'"\n]+)['"]/g)]
    for(const [,specifier] of imports){const target=resolve(dirname(file),specifier.split('?')[0]);const choices=[target,target+'.js',target+'.vue',join(target,'index.js')];let exists=false;for(const choice of choices){try{if((await stat(choice)).isFile()){exists=true;break}}catch{}}assert.ok(exists,`${file}: missing ${specifier}`)}
  }}}
  await walk(root)
  let options,mounted=0,guard,remember,folderRedirects=0,remembered=0
  const makeRouter=o=>{options=o;return {options:o,beforeEach:fn=>guard=fn,afterEach:fn=>remember=fn,isReady:async()=>{}}}
  const args={loadExtensions:async()=>{},explicitPageRoutes:()=>[],installContextHold:()=>{},createApp:()=>({use(){return this},mount(){mounted++}}),createPinia:()=>({}),disposePinia:()=>{},createRouter:makeRouter,createWebHistory:()=>({kind:'history'}),App:{},LibraryView:{},FoldersView:{},PlaybackView:{},SettingsView:{},PlaylistsView:{},MenuView:{},browserStorage:()=>({}),folderRedirect:()=>{folderRedirects++;return null},rememberFolder:()=>remembered++,withoutListSort:()=>null}
  const routes=(await readFile(join(root,'app/router.js'),'utf8')).replace(/^import .*\n/gm,'').replace('export const routes=','const routes=')
  await new Function(...Object.keys(args),routes+'\n'+detached.replace(/^import .*\n/gm,'').replace(/\nmountApplication\(\)\s*$/,'\nreturn mountApplication()'))(...Object.values(args))
  assert.equal(options.history.kind,'history');assert.equal(mounted,1);assert.ok(options.routes.some(x=>x.path==='/albums'));assert.ok(!options.routes.some(x=>x.path==='/downloads'));assert.equal(options.routes[0].redirect,'/home');assert.equal(guard({path:'/folders'}),true);remember({},null,null);assert.equal(folderRedirects,1);assert.equal(remembered,1)
 }finally{await rm(dir,{recursive:true,force:true})}
})


test('album favorite state is independent, guarded and refreshed from collection API',async()=>{
 const calls=[],errors=[],notices=[];let release,reject=false
 const api=async(path,method,data)=>{calls.push([path,method,data]);if(method==='PUT'){if(reject)throw new Error('write failed');await new Promise(r=>release=r);return {favorite:data.favorite}}if(path==='/collection')return {favorites:['track'],album_favorites:['album'],counts:{}};if(path==='/stats')return {libraries:[]};return []}
 const store=instantiate(await code('features/library/library.js'),{defineStore:(name,definition)=>definition,api},'useLibrary'),state=Object.assign(store.state(),store.actions);state.notify=s=>notices.push(s);state.fail=e=>errors.push(e.message)
 await store.actions.refresh.call(state);assert.deepEqual(state.albumFavorites,['album']);assert.deepEqual(state.favorites,['track'])
 const remove=store.actions.toggleAlbumFavorite.call(state,'album');assert.equal(state.albumFavoriteBusy.album,true);await store.actions.toggleAlbumFavorite.call(state,'album');assert.equal(calls.filter(c=>c[1]==='PUT').length,1);release();await remove
 assert.deepEqual(state.albumFavorites,[]);assert.deepEqual(state.favorites,['track']);assert.equal(state.albumFavoriteRevision,1);assert.equal(state.collectionRevision,0);assert.equal(state.albumFavoriteBusy.album,undefined)
 reject=true;await store.actions.toggleAlbumFavorite.call(state,'album');assert.deepEqual(state.albumFavorites,[]);assert.equal(state.albumFavoriteRevision,1);assert.deepEqual(errors,['write failed']);assert.equal(state.albumFavoriteBusy.album,undefined)
 reject=false;const add=store.actions.toggleAlbumFavorite.call(state,'album');release();await add;assert.deepEqual(state.albumFavorites,['album']);assert.equal(state.albumFavoriteRevision,2);assert.deepEqual(calls.filter(c=>c[1]==='PUT').at(-1),['/albums/album/favorite','PUT',{favorite:true}]);assert.equal(notices.length,2)
})

test('successful playlist writes survive failed list refresh and errors have independent reset timers',async()=>{
 const calls=[],notices=[],pending=new Map();let nextTimer=0,failRefresh=true,failWrite=false
 const playlist={id:1,name:'Created',items:[]},updated={...playlist,items:[{id:'a'}]}
 const api=async(path,method)=>{calls.push([path,method]);if(method==='POST'){if(failWrite)throw Error('write failed');return path==='/playlists'?playlist:updated}if(failRefresh)throw Error('refresh failed');return [{id:1,name:'Created',count:1}]}
 const store=instantiate(await code('features/library/library.js'),{defineStore:(name,definition)=>definition,api,setTimeout:fn=>{const id=++nextTimer;pending.set(id,fn);return id},clearTimeout:id=>pending.delete(id)},'useLibrary')
 const vm=Object.assign(store.state(),store.actions);vm.notify=s=>notices.push(s)
 assert.equal(await vm.create('Created'),playlist);assert.deepEqual(vm.playlists,[{id:1,name:'Created',count:0}]);assert.ok(vm.error)
 vm.choose([{id:'a'}]);await vm.addTo(1);assert.equal(vm.dialog,null);assert.equal(notices.length,1);assert.equal(vm.playlists[0].count,1);assert.equal(calls.filter(c=>c[1]==='POST').length,2)
 vm.fail(Error('first'));const old=[...pending.keys()][0];vm.fail(Error('second'));assert.ok(!pending.has(old));assert.equal(vm.error,'second');assert.equal(pending.size,1);[...pending.values()][0]();assert.equal(vm.error,'')
 vm.choose([{id:'b'}]);failWrite=true;await assert.rejects(vm.addTo(1),/write failed/);assert.equal(vm.dialog[0].id,'b');assert.equal(notices.length,1)
 failWrite=false;failRefresh=false;await vm.addTo(1);assert.equal(vm.dialog,null);assert.equal(notices.length,2)
})

 test('successful stats refresh survives unrelated collection failure',async()=>{
 const api=async path=>{if(path==='/stats')return {libraries:[{id:'A'}]};if(path==='/collection')throw Error('collection failed');return []}
 const d=instantiate(await code('features/library/library.js'),{defineStore:(_,d)=>d,api},'useLibrary'),l=d.state();for(const [name,fn] of Object.entries(d.actions))l[name]=fn.bind(l)
 await assert.rejects(l.refresh(),/collection failed/);assert.deepEqual(l.enabledLibraryIds,['A']);assert.deepEqual(l.stats.libraries,[{id:'A'}])
 })

 test('library writes serialize locally and cannot cross session boundaries',async()=>{
 const writes=[],api=(path,method,data)=>new Promise((resolve,reject)=>writes.push({resolve,reject,data}))
 const d=instantiate(await code('features/library/library.js'),{defineStore:(_,d)=>d,api},'useLibrary'),l=d.state();for(const [name,fn] of Object.entries(d.actions))l[name]=fn.bind(l)
 const applied=[];observeSnapshot(l)(()=>l.enabledLibraryIds,ids=>{if(ids!==null)applied.push(ids)},{flush:'sync'});const old=l.saveLibraries([{id:'OLD',enabled:true}]);await assert.rejects(l.saveLibraries([]),/current library operation/);l.resetLibrarySnapshot();const current=l.saveLibraries([{id:'A',enabled:true}]);const finish=()=>{const write=writes.shift();write.resolve(write.data)};finish();await old;assert.deepEqual(applied,[]);l.invalidateRefresh();finish();await current;assert.deepEqual(applied,[['A']]);const failed=l.saveLibraries([]);writes.shift().reject(Error('failed'));await assert.rejects(failed,/failed/);assert.deepEqual(applied,[['A']]);const next=l.saveLibraries([{id:'B',enabled:true}]);finish();await next;assert.deepEqual(applied,[['A'],['B']])
 })

 test('committed settings do not fail when the local playback consumer throws',async()=>{
 const response={libraries:[{id:'A',enabled:true}],new_library_ids:['A']}
 const api=async(path)=>path==='/stats'?{libraries:[{id:'A'}]}:path==='/playlists'?[]:path==='/collection'?{favorites:[],album_favorites:[],counts:{}}:response
 const d=instantiate(await code('features/library/library.js'),{defineStore:(_,d)=>d,api},'useLibrary'),l=d.state();for(const [name,fn] of Object.entries(d.actions))l[name]=fn.bind(l)
 const errors=[];l.fail=e=>errors.push(e.message)
 const create=instantiate(await code('app/session/app-session.js'),{watch:observeSnapshot(l),EventSource:class{addEventListener(){}close(){}},api,window:{removeEventListener(){}},setTimeout,clearTimeout},'createOnlineSession')
 const p={init(){},sessionEvents(){return {}},restoreSession(){},retainEnabledLibraries(){throw Error('playback failure')}}
 const session=create({p,l,auth:{value:false},mustChange:{value:false},signal:new AbortController().signal,clearLibrarySession(){}})
 await session.accept({authenticated:true});errors.length=0
 try{assert.equal(await l.saveLibraries(response.libraries),response);assert.deepEqual(errors,['playback failure']);assert.equal(l.libraryWrite,null)}finally{session.dispose()}
 })
