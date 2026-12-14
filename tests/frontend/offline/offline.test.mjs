import {readFeatureSource} from '../fixtures/feature-page-fixture.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {createBrowserPlayback} from '../../../frontend/src/features/playback/browser-playback.js'
const memory=new Map()
globalThis.localStorage={getItem:k=>memory.get(k)??null,setItem:(k,v)=>memory.set(k,String(v)),removeItem:k=>memory.delete(k)}
const state=await import('../../../frontend/src/features/offline/state.js')
const {access,eligible,write,cachePolicy,chooseOffline,setOffline}=state
const {fetchBlob,download}=await import('../../../frontend/src/features/offline/download.js')
const {temporaryCache}=await import('../../../frontend/src/features/offline/temporary.js')
// Use the actual browser observation adapter with a controlled media element.
const observation=audio=>createBrowserPlayback({audio}).createSource(context=>context.mediaObservation,{})
const {save,list,listIds,get,remove,clearTemporary}=await import('../../../frontend/src/features/offline/storage.js')
const {localTrack,localResource,releaseLocal,localDetails,localLyrics}=await import('../../../frontend/src/features/offline/provider.js')
const wait=ms=>new Promise(r=>setTimeout(r,ms))
// In-memory IndexedDB API double tests transaction boundaries; it is not a browser integration test.
const dataStores=new Map(),reads=[];let dbOpened=0
function fakeIndexedDB(){return {open(){dbOpened++;const r={};queueMicrotask(()=>{r.result={objectStoreNames:{contains:n=>dataStores.has(n)},createObjectStore:n=>dataStores.set(n,new Map()),transaction(names){const work=[];const tx={objectStore(name){assert.ok(names.includes(name));const data=dataStores.get(name);return {put(value,id){work.push(()=>data.set(id,value))},get(id){reads.push([name,id]);const result={};work.push(()=>result.result=data.get(id));return result},getAllKeys(){reads.push([name,'keys']);const result={};work.push(()=>result.result=[...data.keys()]);return result},getAll(){reads.push([name,'all']);const result={};work.push(()=>result.result=[...data.values()]);return result},delete(id){work.push(()=>data.delete(id))},clear(){work.push(()=>data.clear())}}},abort(){tx.cancelled=true;tx.onabort?.()}};queueMicrotask(()=>{if(tx.cancelled)return;for(const fn of work)fn();tx.oncomplete?.()});return tx},close(){}};r.onupgradeneeded?.();r.onsuccess?.()});return r}}}
globalThis.indexedDB=fakeIndexedDB()
const audioBlob=new Blob([new Uint8Array([1,2,3,4])],{type:'audio/flac'}),picture=new Blob(['image'],{type:'image/jpeg'}),lyrics={mode:'sidecar',lines:[{time_ms:0,text:'original',translation:'translated'}]}
const meta={id:'a',track:{id:'a',title:'Song',cover:'hash',codec:'FLAC',bits:24,rate:96000,available:0,tags:[['TITLE','Song']]},stream:{codec:'FLAC',bits:16,rate:44100,size:4,mime:'audio/flac'},quality:'flac44',bytes:9}

test('explicit offline startup makes no network probe, fallback and revocation distinguish connectivity',async()=>{
 memory.clear();access(true);write('mode','offline');let n=0
 assert.equal(await chooseOffline(()=>{n++;throw Error('network')}),true);assert.equal(n,0)
 write('mode',null);assert.equal(await chooseOffline(()=>Promise.reject(Error('offline'))),true)
 assert.equal(await chooseOffline(()=>Promise.resolve({authenticated:true,must_change_password:false})),false);assert.equal(eligible(),true)
 assert.equal(await chooseOffline(()=>Promise.resolve({authenticated:false})),false);assert.equal(eligible(),false)
 assert.equal(await chooseOffline(()=>{assert.fail('unauthenticated must not probe')}),false)
 access(true);assert.equal(await chooseOffline(()=>Promise.resolve({authenticated:true,must_change_password:true})),false);assert.equal(eligible(),false)
 access(true);assert.equal(await chooseOffline(()=>Promise.reject(Object.assign(Error('denied'),{status:403}))),false);assert.equal(eligible(),false)
})
test('complete audio fetch reports progress and rejects partial, wrong type and truncated data',async()=>{
 const original=globalThis.fetch,signal=new AbortController().signal,payload=new Uint8Array([1,2,3,4]);let measured=0
 try{globalThis.fetch=async()=>new Response(payload,{status:200,headers:{'Content-Type':'audio/flac','Content-Length':'4'}})
  const result=await fetchBlob('/audio',signal,4,(n,total)=>{measured=n;assert.equal(total,4)});assert.equal(result.size,4);assert.equal(measured,4);assert.equal(result.type,'audio/flac')
  globalThis.fetch=async()=>new Response(payload,{status:206,headers:{'Content-Type':'audio/flac'}});await assert.rejects(fetchBlob('/audio',signal,4),/206/)
  globalThis.fetch=async()=>new Response(payload,{headers:{'Content-Type':'text/html'}});await assert.rejects(fetchBlob('/audio',signal,4),/资源类型/)
  globalThis.fetch=async()=>new Response(payload,{headers:{'Content-Type':'audio/flac','Content-Length':'5'}});await assert.rejects(fetchBlob('/audio',signal,5),/不完整/)
 }finally{globalThis.fetch=original}
})
test('range is default: no complete file fetch or IndexedDB access',async()=>{
 memory.clear();assert.equal(cachePolicy(),'range');const previous=globalThis.fetch;let calls=0
 globalThis.fetch=async()=>{calls++;throw Error('unexpected')}
 try{const audio=new EventTarget();const cache=temporaryCache(observation(audio));cache.start({url:'/api/stream/a'},()=>assert.fail('unexpected fallback'));audio.dispatchEvent(new Event('waiting'));audio.dispatchEvent(new Event('error'));cache.destroy();await wait(5);assert.equal(calls,0);assert.equal(dbOpened,0)}finally{globalThis.fetch=previous}
})
test('offline track fidelity describes downloaded stream, not the original source',()=>{
 const source={...meta.track,lossless:true};
 assert.equal(localTrack({...meta,track:source,stream:{...meta.stream,lossless:false}}).lossless,false)
 assert.equal(localTrack({...meta,track:source,stream:{...meta.stream,lossless:true}}).lossless,true)
 assert.equal(localTrack({...meta,track:source,stream:{...meta.stream,lossless:undefined}}).lossless,null)
})
test('download stores metadata without audio reads in list, local provider returns actual specs and original source, cover and dual-line lyrics',async()=>{
 memory.clear();access(true);await save(meta,audioBlob,picture,lyrics);reads.length=0;assert.deepEqual(await list(),[meta]);assert.deepEqual(reads,[['tracks','all']]);reads.length=0;assert.deepEqual(await listIds(),['a']);assert.deepEqual(reads,[['tracks','keys']]);assert.equal(localTrack(meta).rate,44100);assert.equal(localTrack(meta).available,1)
 setOffline(true);assert.deepEqual(await localLyrics('a'),lyrics);assert.deepEqual((await localDetails('a')).tags,meta.track.tags)
 const resource=await localResource('a');assert.equal(resource.source.rate,96000);assert.equal(resource.stream.rate,44100);assert.equal(resource.mode,'local');assert.equal((await (await fetch(resource.url)).blob()).size,4);assert.equal((await (await fetch(resource.artworkUrl)).blob()).size,5);releaseLocal(resource);await assert.rejects(fetch(resource.url))
 await remove(['a']);assert.deepEqual(await list(),[]);for(const name of ['audio','covers','lyrics'])assert.equal(await get(name,'a'),undefined);await assert.rejects(localResource('a'),/缺失/)
 setOffline(false);access(false);await assert.rejects(localResource('a'),/登录/)
})
test('download commits complete audio, lyrics, artwork and original metadata, cancellation preserves prior copy',async()=>{
 memory.clear();access(true);const old=globalThis.fetch,requests=[];let abortAtLyrics=false;const controller=new AbortController()
 const json=v=>new Response(JSON.stringify(v),{headers:{'Content-Type':'application/json'}})
 globalThis.fetch=async(path,options)=>{requests.push(path);if(options.signal?.aborted)throw new DOMException('aborted','AbortError');if(path==='/api/tracks/a')return json(meta.track);if(path==='/api/stream/prepare')return json({state:'ready',stream:meta.stream,url:'/api/stream/a'});if(path==='/api/stream/a')return new Response(audioBlob,{headers:{'Content-Type':'audio/flac','Content-Length':'4'}});if(path==='/api/lyrics/a'){if(abortAtLyrics)controller.abort();return json(lyrics)}if(path==='/api/artwork/hash')return new Response(picture,{headers:{'Content-Type':'image/jpeg'}});throw Error(path)}
 try{let progress=[];await download('a','flac44',new AbortController().signal,v=>progress.push(v));assert.equal((await get('audio','a')).size,4);assert.equal((await get('covers','a')).size,5);assert.deepEqual(await get('lyrics','a'),lyrics);assert.equal((await get('tracks','a')).quality,'flac44');assert.ok(progress.includes('100%'));assert.deepEqual(requests,['/api/tracks/a','/api/stream/prepare','/api/stream/a','/api/lyrics/a','/api/artwork/hash']);abortAtLyrics=true;await assert.rejects(download('a','original',controller.signal,()=>{}),e=>e.name==='AbortError');assert.equal((await get('tracks','a')).quality,'flac44');await remove(['a'])}finally{globalThis.fetch=old}
})
test('full cache fetches complete current file, handles error fallback, clearing does not touch saved downloads',async()=>{
 memory.clear();write('cache','full');const original=globalThis.fetch;let calls=0,url
 globalThis.fetch=async()=>{calls++;return new Response(audioBlob,{headers:{'Content-Type':'audio/flac','Content-Length':'4'}})}
 const audio=new EventTarget();audio.paused=false;audio.readyState=4;audio.error=null
 try{await clearTemporary();await save(meta,audioBlob,picture,lyrics);const cache=temporaryCache(observation(audio));cache.start({url:'/api/stream/a',stream:{size:4}},v=>url=v);for(let i=0;i<50&&!(await get('temporary','current'));i++)await wait(5);await wait(0);assert.equal((await get('temporary','current')).size,4);assert.equal(calls,1)
  audio.error={code:2};audio.dispatchEvent(new Event('error'));await wait(0);assert.match(url,/^blob:/);await cache.clear();assert.equal(await get('temporary','current'),undefined);assert.equal((await get('audio','a')).size,4);cache.destroy();await wait(0);await remove(['a'])
 }finally{globalThis.fetch=original}
})
test('same player and existing playback UI are the only playback implementations; shell builds original index',async()=>{
 const src=readFeatureSource
 const main=await src('app/router.js'),bootstrap=await src('features/offline/bootstrap.js'),view=await src('features/offline/DownloadsView.vue'),build=await src('features/offline/build.mjs'),player=await src('features/playback/player.js'),browser=await src('features/playback/browser-playback.js')
 assert.match(main,/component:PlaybackView/);assert.match(bootstrap,/createMemoryHistory/);assert.match(bootstrap,/offlinePaths.includes/);assert.doesNotMatch(player,/isOffline|features\/offline|IndexedDB/);assert.match(view,/usePlayer\(\)/);assert.match(view,/p.playList\(/);assert.doesNotMatch(view,/new Audio|<audio|timeupdate|currentTime|mediaSession/);assert.match(build,/new URL\('\.\.\/\.\.\/\.\.\/'/);assert.doesNotMatch(player,/new Audio\(|audio\.|resourceState|addEventListener\(['"](?:playing|timeupdate)/);assert.equal((browser.match(/new Audio\(/g)||[]).length,1);assert.doesNotMatch(browser,/isOffline|features\/offline|IndexedDB/)
})

// UI-independent task lifecycle tests; the same coordinator drives the dialog and manager.
const {createDownloadJobs,downloadState,pendingJob}=await import('../../../frontend/src/features/offline/download-jobs.js')
const track=(id,available=1)=>({id,title:'Track '+id,artist:'Artist',available})
function deferredDownload(){
 const calls=[],saved=new Set()
 const execute=(id,quality,signal,progress)=>new Promise((resolve,reject)=>{
  const call={id,quality,signal,progress,resolve:()=>{saved.add(id);resolve()},reject};calls.push(call)
  signal.addEventListener('abort',()=>reject(new DOMException('Cancelled','AbortError')),{once:true})
 })
 return {calls,saved,execute,loadSaved:async()=>[...saved]}
}
function setupJobs(){const state=downloadState(),io=deferredDownload();let allowed=true;const jobs=createDownloadJobs(state,{...io,allowed:()=>allowed});return {state,jobs,...io,deny:()=>{allowed=false}}}
async function submit(jobs){const count=await jobs.submit();await wait(0);return count}
test('confirmation closes immediately, progress stays in the application queue',async()=>{
 const {state,jobs,calls}=setupJobs();await jobs.request([track('a')]);assert.equal(calls.length,0);await assert.rejects(jobs.request([track('b')]),/当前下载弹窗/)
 jobs.close();assert.equal(calls.length,0);await jobs.request([track('a')]);state.dialog.quality='flac48';assert.equal(await submit(jobs),1)
 assert.equal(state.dialog,null);assert.equal(calls.length,1);assert.equal(calls[0].quality,'flac48');assert.equal(jobs.status('a'),'pending');calls[0].progress('35%');assert.equal(state.jobs[0].progress,'35%')
 calls[0].resolve();await wait(0);assert.equal(jobs.status('a'),'saved');assert.equal(state.revision,1);assert.equal(jobs.busy(),false)
})
test('batch and single requests skip committed and pending IDs, serialize jobs, and skip unavailable tracks',async()=>{
 const {state,jobs,calls,saved}=setupJobs();saved.add('existing');await jobs.request([track('a'),track('a'),track('existing'),track('b'),track('missing',0)]);assert.deepEqual(state.dialog.tracks.map(t=>t.id),['a','b'])
 state.dialog.quality='aac256';assert.equal(await submit(jobs),2);assert.deepEqual(state.jobs.map(j=>j.status),['running','queued']);assert.equal(calls.length,1)
 await jobs.request([track('a'),track('existing'),track('c')]);assert.deepEqual(state.dialog.tracks.map(t=>t.id),['c']);state.dialog.quality='original';assert.equal(await submit(jobs),1);assert.equal(calls.length,1)
 await assert.rejects(jobs.request([track('a')]),/已下载或正在下载/);await assert.rejects(jobs.request([track('existing')]),/已下载或正在下载/);assert.equal(state.dialog,null)
 calls[0].resolve();await wait(0);assert.equal(calls[1].id,'b');assert.equal(calls[1].quality,'aac256');calls[1].resolve();await wait(0);assert.equal(calls[2].id,'c');assert.equal(calls[2].quality,'original');calls[2].resolve();await wait(0);assert.equal(state.revision,3);assert.ok(state.jobs.every(j=>j.status==='done'));assert.equal(jobs.busy(),false)
})
test('saved menu status survives restart, deletion makes the track downloadable, and confirmation rechecks storage',async()=>{
 const {state,jobs,calls,saved}=setupJobs();saved.add('a');await jobs.refreshSaved();assert.equal(jobs.status('a'),'saved');await assert.rejects(jobs.request([track('a')]),/已下载/);assert.equal(calls.length,0)
 saved.delete('a');jobs.removed(['a']);assert.equal(jobs.status('a'),'available');await jobs.request([track('a')]);saved.add('a');assert.equal(await submit(jobs),0);assert.match(state.dialog.error,/已下载/);assert.equal(calls.length,0);jobs.close()
 await jobs.request([track('b'),track('c')]);saved.add('c');assert.equal(await submit(jobs),1);assert.equal(calls[0].id,'b');calls[0].resolve();await wait(0);assert.equal(jobs.status('b'),'saved');assert.equal(jobs.status('c'),'saved')
})
test('double confirmation and a download completed in another page while queued never start duplicate work',async()=>{
 const {state,jobs,calls,saved}=setupJobs();await jobs.request([track('a'),track('b')]);const [first,second]=await Promise.all([jobs.submit(),jobs.submit()]);assert.deepEqual([first,second],[2,0]);await wait(0);assert.equal(calls.length,1);saved.add('b');calls[0].resolve();await wait(0);assert.equal(calls.length,1);assert.equal(jobs.status('b'),'saved');assert.equal(state.jobs[1].status,'done')
})
test('storage read failure blocks request or submission without starting a download',async()=>{
 const state=downloadState(),io=deferredDownload();let failed=true;const jobs=createDownloadJobs(state,{...io,allowed:()=>true,loadSaved:async()=>{if(failed)throw Error('index failed');return []}})
 await assert.rejects(jobs.request([track('a')]),/index failed/);failed=false;await jobs.request([track('a')]);failed=true;assert.equal(await jobs.submit(),0);assert.equal(state.dialog.error,'index failed');assert.equal(io.calls.length,0)
})
test('cancel queued and active jobs, retain error/cancel state, and allow retry',async()=>{
 const {state,jobs,calls}=setupJobs();await jobs.request([track('a'),track('b'),track('c')]);await submit(jobs)
 jobs.cancel(state.jobs[1].id);assert.equal(state.jobs[1].status,'cancelled');jobs.cancel(state.jobs[0].id);assert.equal(calls[0].signal.aborted,true);await wait(0);assert.equal(state.jobs[0].status,'cancelled');assert.equal(calls[1].id,'c');assert.equal(state.revision,0)
 calls[1].reject(Error('network'));await wait(0);assert.equal(state.jobs[2].status,'failed');assert.equal(state.jobs[2].error,'network');assert.equal(jobs.busy(),false)
 await jobs.request([track('c')]);await submit(jobs);assert.equal(state.jobs.filter(j=>j.track.id==='c').length,1);calls[2].resolve();await wait(0);assert.equal(state.revision,1);jobs.clearFinished();assert.deepEqual(state.jobs,[])
})
test('quota stops pending writes and sign-out aborts the active transfer',async()=>{
 const {state,jobs,calls,deny}=setupJobs();await jobs.request([track('a'),track('b')]);await submit(jobs);calls[0].reject(new DOMException('quota','QuotaExceededError'));await wait(0);assert.equal(state.jobs[0].error,'存储空间不足');assert.equal(state.jobs[1].status,'cancelled');assert.equal(calls.length,1);assert.equal(state.revision,0)
 await jobs.request([track('c'),track('d')]);await submit(jobs);assert.equal(calls.length,2);deny();jobs.reset();assert.equal(calls[1].signal.aborted,true);await wait(0);assert.equal(state.dialog,null);assert.deepEqual(state.jobs,[]);assert.equal(jobs.busy(),false);await assert.rejects(jobs.request([track('e')]),/连接音乐库/);assert.equal(calls.length,2)
})
test('both track menus use the same status component and the dialog reuses shared UI without progress',async()=>{
 const src=readFeatureSource
 const table=await src('features/library/components/TrackTable.vue'),folders=await src('features/folders/FoldersView.vue'),app=await src('app/App.vue'),manager=await src('features/offline/DownloadsView.vue'),dialog=await src('features/offline/DownloadDialog.vue'),menu=await src('features/offline/DownloadMenuItem.vue'),select=await src('shared/ui/UiSelect.vue'),toast=await src('shared/ui/UiToast.vue')
 assert.match(table,/<DownloadMenuItem/);assert.match(folders,/<DownloadMenuItem/);assert.match(menu,/downloads.status/);assert.match(menu,/已下载/);assert.match(menu,/下载队列中/);assert.doesNotMatch(table,/path:'\/downloads',query:/)
 assert.match(app,/<DownloadDialog v-if="DownloadDialog"\/>/);assert.match(app,/<UiToast/);assert.match(await src('features/offline/app-session.js'),/downloads\.reset\(\)/);assert.match(toast,/<RouterLink/)
 assert.match(dialog,/<UiDialog/);assert.match(dialog,/<UiSelect/);assert.doesNotMatch(dialog,/<select|DownloadTasks|<progress/);assert.match(dialog,/downloads\.submit\(\)/);assert.match(dialog,/已加入下载队列/);assert.match(select,/closest\('dialog\[open\]'\)/);assert.match(select,/<Teleport :to="popupTarget">/)
 assert.match(manager,/<DownloadTasks :jobs="tasks"/);assert.match(manager,/downloads\.state\.revision/);assert.doesNotMatch(manager,/\/tracks\?|selectFromRoute|searchTask|onBeforeUnmount|下载音乐|搜索下载曲目/)
 for(const view of ['features/library/LibraryView.vue','features/folders/FoldersView.vue','features/collections/PlaylistsView.vue'])assert.match(await src(view),/downloads\.request\(/)
})
test('manual offline switch requires no fetch or document navigation, online switch checks server',async()=>{
 memory.clear();access(true);setOffline(false);const original=globalThis.fetch,changes=[];state.setModeNavigator(async v=>{changes.push(v);setOffline(v)})
 try{globalThis.fetch=async()=>{throw Error('network down')};await state.enterOffline();assert.equal(state.isOffline(),true);assert.equal(state.read('mode'),'offline');assert.deepEqual(changes,[true]);await assert.rejects(state.enterOnline(),/服务器不可达/);assert.deepEqual(changes,[true]);globalThis.fetch=async()=>new Response(JSON.stringify({authenticated:true,must_change_password:false}));await state.enterOnline();assert.equal(state.isOffline(),false);assert.equal(state.read('mode'),null);assert.deepEqual(changes,[true,false])}finally{globalThis.fetch=original;setOffline(false)}
})

test('production shell keeps the root document and remounts shared routes without a new navigation',async()=>{
 const raw=await readFile(new URL('../../../frontend/src/main.js',import.meta.url),'utf8'),bootstrap=await readFile(new URL('../../../frontend/src/features/offline/bootstrap.js',import.meta.url),'utf8')
 const routes=await readFile(new URL('../../../frontend/src/app/router.js',import.meta.url),'utf8')
 const code=routes.replace(/^import .*\n/gm,'').replace('export const routes=','const routes=')+'\n'+bootstrap.replace(/^import .*\n/gm,'').replace('export async function','async function').replaceAll('import.meta.env','env')+'\n'+raw.replace(/^import .*\n/gm,'').replace(/\nstartOfflineSupport\(mountApplication\)\s*$/,'\nreturn startOfflineSupport(mountApplication)')
 let mode=false,navigate,mounts=0,unmounts=0,destroyed=0,disposed=0;const kinds=[],paths=[]
 const location={pathname:'/',hash:''},history={replaceState(_a,_b,url){paths.push(url);const u=new URL(url,'http://local');location.pathname=u.pathname;location.hash=u.hash}}
 const makeHistory=kind=>()=>({kind,destroy(){destroyed++}})
 const createRouter=options=>({options,beforeEach(){},afterEach(){},isReady:async()=>{},replace:async()=>{}})
 const createApp=()=>({use(plugin){if(plugin.options)kinds.push(plugin.options.history.kind);return this},mount(){mounts++},unmount(){unmounts++}})
 const args={loadExtensions:async()=>{},explicitPageRoutes:()=>[],installContextHold:()=>{},env:{VITE_OFFLINE_SHELL:'1',DEV:false},createApp,createPinia:()=>({}),disposePinia:()=>disposed++,createRouter,createWebHistory:makeHistory('history'),createWebHashHistory:makeHistory('hash'),createMemoryHistory:makeHistory('memory'),App:{},LibraryView:{},FoldersView:{},PlaybackView:{},SettingsView:{},PlaylistsView:{},MenuView:{},DownloadsView:{},configureWorkspace:()=>{},createOfflineWorkspace:()=>({}),configurePlaybackSource:()=>{},createLocalPlayback:()=>{},createCachedNetworkPlayback:()=>{},chooseOffline:async()=>false,setOffline:v=>{mode=v},isOffline:()=>mode,offlinePaths:['/downloads'],homePath:()=>mode?'/downloads':'/home',eligible:()=>true,read:()=>null,setModeNavigator:fn=>{navigate=fn},browserStorage:()=>null,folderRedirect:()=>null,rememberFolder:()=>{},location,history}
 await new Function(...Object.keys(args),code)(...Object.values(args));assert.equal(location.pathname,'/');assert.equal(location.hash,'#/home');assert.equal(mounts,1)
 await navigate(true);assert.equal(location.pathname,'/');assert.equal(location.hash,'#/downloads');assert.equal(mode,true);await navigate(false);assert.equal(location.pathname,'/');assert.equal(location.hash,'#/home');assert.equal(mode,false)
 assert.deepEqual(kinds,['hash','memory','hash']);assert.deepEqual(paths,['/#/home','/#/downloads','/#/home']);assert.equal(mounts,3);assert.equal(unmounts,2);assert.equal(destroyed,2);assert.equal(disposed,2)
})


test('shell refresh is explicit; no automatic login prefetch or obsolete URL rewrite',async()=>{
 const src=readFeatureSource
 const app=await src('app/App.vue'),main=await src('main.js'),settings=await src('features/offline/CacheSettings.vue'),offline=await src('features/offline/state.js')
 assert.doesNotMatch(app,/warmShell/);assert.doesNotMatch(main,/location.hash.slice\(1\)/);assert.doesNotMatch(offline,/beforeNavigate/)
 assert.match(settings,/if\(await warmShell\(\)\)/);assert.match(settings,/if\(location.pathname==='\/'\)location.reload\(\);else location.replace\('\/'\)/);assert.doesNotMatch(settings,/history.replaceState/)
})


test('browser media observations expose only facts and unsubscribe from all four notifications',()=>{
 const audio=new EventTarget();Object.assign(audio,{paused:true,readyState:2,error:null})
 const media=observation(audio),calls=[]
 assert.deepEqual(media.snapshot(),{paused:true,ready:false,failed:false})
 const names=['waiting','error','playing','pause']
 const unsubscribe=media.subscribe(Object.fromEntries(names.map(name=>[name,(...args)=>{assert.deepEqual(args,[]);calls.push(name)}])))
 for(const name of names)audio.dispatchEvent(new Event(name))
 assert.deepEqual(calls,names)
 Object.assign(audio,{paused:false,readyState:3,error:{code:2}})
 assert.deepEqual(media.snapshot(),{paused:false,ready:true,failed:true})
 unsubscribe();for(const name of names)audio.dispatchEvent(new Event(name));assert.deepEqual(calls,names)
})

test('full cache waits for persistent buffering, cancels on pause, and releases on destroy',async()=>{
 memory.clear();write('cache','full');const previous=globalThis.fetch;let url,calls=0
 globalThis.fetch=async()=>new Response(audioBlob,{headers:{'Content-Type':'audio/flac','Content-Length':'4'}})
 const audio=new EventTarget();Object.assign(audio,{paused:false,readyState:4,error:null})
 const cache=temporaryCache(observation(audio))
 try{
   await clearTemporary();cache.start({url:'/api/stream/a',stream:{size:4}},v=>{calls++;url=v})
   for(let i=0;i<50&&!(await get('temporary','current'));i++)await wait(5);await wait(0)
   assert.equal((await get('temporary','current')).size,4)
   audio.readyState=2;audio.dispatchEvent(new Event('waiting'));audio.paused=true;audio.dispatchEvent(new Event('pause'))
   await wait(1550);assert.equal(calls,0)
   audio.paused=false;audio.dispatchEvent(new Event('waiting'));await wait(1550);assert.equal(calls,1);assert.match(url,/^blob:/)
   cache.destroy();audio.dispatchEvent(new Event('error'));await wait(0);assert.equal(calls,1);await assert.rejects(previous(url));assert.equal(await get('temporary','current'),undefined)
 }finally{cache.destroy();globalThis.fetch=previous}
})
