import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createRequire} from 'node:module'
import {signalPath} from '../../../frontend/src/features/playback/signal-observer.js'
import {nativeOutputLabel} from '../../../frontend/src/features/playback/stream-quality.js'
import {nativeSignalPath} from '../../../frontend/src/features/playback/native-diagnostics.js'
import {classifySpec} from '../../../frontend/src/features/playback/signal-spec.js'
import {createNativeConnection} from '../../../frontend/src/features/playback/native-connection.js'
import {queueState,currentTrack,upNextIndices,upNextTracks,queuePosition,queueView} from '../../../frontend/src/features/playback/queue-state.js'
const read=p=>readFileSync(new URL('../../../frontend/src/'+p,import.meta.url),'utf8')
const load=(p,args,result)=>new Function(...Object.keys(args),read(p).replace(/^import .*$/gm,'').replace(/^export /gm,'')+'\nreturn '+result)(...Object.values(args))
// Lightweight fixtures inject an identity view; the real Vue test below exercises deep readonly.
const createPlaybackContract=load('features/playback/playback-contract.js',{readonly:x=>x},'createPlaybackContract')
const snapshot=(epoch,revision,other={})=>({epoch,revision,generation:1,position:0,queue:[],index:-1,...other})
const tick=()=>new Promise(r=>setImmediate(r))
const nativePath=(controller,...args)=>signalPath({playbackTarget:'native',diagnosticFacts:controller.diagnosticFacts},...args)
const browserPath=(controller,...args)=>signalPath({playbackTarget:'browser',diagnosticFacts:controller.diagnosticFacts},...args)
function fixture(realDiagnostics=false){
 const requests=[],timers=new Set(),notices=[];let clock=0
 function defineStore(id,{state,actions,getters}){return()=>{const store={...state(),$patch(v){Object.assign(this,v)},$reset(){Object.assign(this,state())}};for(const [k,fn] of Object.entries(actions))store[k]=fn.bind(store);for(const [k,fn] of Object.entries(getters))Object.defineProperty(store,k,{get:()=>fn(store)});return store}}
 const api=(path,method,data,signal)=>new Promise((resolve,reject)=>requests.push({path,method,data,signal,resolve,reject}))
 const create=(store,request)=>createNativeConnection(store,request,{interval:fn=>{timers.add(fn);return fn},clear:fn=>timers.delete(fn),now:()=>clock})
 const {useNativePlayer,resetNative,nativeRequest}=load('features/playback/native-player.js',{defineStore,api,queueState,currentTrack,upNextIndices,upNextTracks,queuePosition,queueView},'{useNativePlayer,resetNative,nativeRequest}')
 const store=useNativePlayer();let connection
 const controller=load('features/playback/native-controller.js',{useLibrary:()=>({notify:m=>notices.push(m)}),classifySpec,createPlaybackContract,useNativePlayer:()=>store,resetNative,nativeRequest,createNativeConnection:(...args)=>connection=create(...args),nativeSignalPath:realDiagnostics?nativeSignalPath:()=>['native'],nativeOutputLabel},'createNativeController')()
 return {store,connection,controller,requests,timers,notices,reset:()=>controller.clear(),advance(ms){for(let end=clock+ms;clock<end;){clock=Math.min(clock+1000,end);for(const fn of [...timers])fn()}}}
}
test('logout aborts old attachment, ignores its response and drops queued commands even after reattach',async()=>{
 const {store,controller,connection:c,requests,timers,reset}=fixture();c.attach();c.seed(snapshot('one',1));const a=controller.commands.setVolume(.7),b=controller.commands.seek(22);await tick()
 assert.equal(requests.length,1);assert.equal(requests[0].data.epoch,'one');const old=requests[0];reset();assert.equal(old.signal.aborted,true);assert.equal(timers.size,0)
 c.attach();c.seed(snapshot('two',1,{queue:[{id:'new'}]}));old.resolve(snapshot('one',2,{queue:[{id:'old'}]}));assert.equal(await a,null);assert.equal(await b,null);assert.equal(requests.length,1);assert.equal(store.queue[0].id,'new');c.detach()
})
test('old epoch HTTP response cannot roll back confirmed new server epoch or launch queued old commands',async()=>{
 const {store,controller,connection:c,requests}=fixture();c.attach();c.seed(snapshot('one',1));const a=controller.commands.pause(),b=controller.commands.next();await tick();const old=requests[0]
 c.state(snapshot('two',1));await tick();assert.equal(requests[1].path,'/playback/native/state');requests[1].resolve(snapshot('two',2,{position:11}));await tick();assert.equal(store.epoch,'two')
 old.resolve(snapshot('one',200,{position:50}));assert.equal(await a,null);assert.equal(await b,null);assert.equal(requests.length,2);assert.equal(store.position,11);c.state(snapshot('one',201));assert.equal(store.epoch,'two');assert.equal(requests.length,2);c.detach()
})
test('late state keeps newer same-generation position and old generation positions cannot update new track',()=>{
 const {store,connection:c}=fixture();c.attach();c.seed(snapshot('one',2,{position:1}));c.position(snapshot('one',6,{position:15}));c.state(snapshot('one',4,{position:5}));assert.equal(store.position,15);assert.equal(store.revision,6);assert.equal(store.stateRevision,4)
 c.state(snapshot('one',7,{generation:2,position:0}));c.position(snapshot('one',8,{position:55}));assert.equal(store.position,0);c.detach()
})
test('command acknowledged after newer SSE remains successful without overwriting state',async()=>{
 const {store,controller,connection:c,requests}=fixture();c.attach();c.seed(snapshot('one',1,{playing:true}));const task=controller.commands.pause();await tick();c.state(snapshot('one',3,{playing:false,position:20}));requests[0].resolve(snapshot('one',2,{playing:false,position:19}));assert.equal((await task).revision,2);assert.equal(store.position,20);c.detach()
})
test('fallback polls deduplicate and detached SSE and timers do not update state',async()=>{
 const {store,connection:c,requests,timers,advance}=fixture();c.attach();c.seed(snapshot('one',1));assert.equal(timers.size,0);c.disconnected();assert.equal(timers.size,1);advance(3000);for(const fn of timers)fn();assert.equal(requests.length,1);const old=requests[0];c.detach();c.state(snapshot('two',2));old.resolve(snapshot('two',2));await tick();assert.equal(store.epoch,'one');assert.equal(timers.size,0)
})
test('actual controller input policies, public read-only contract and diagnostic ownership',async()=>{
 const calls=[],base={volume:.8,position:4,queue:[],seek:v=>calls.push(['browser.seek',v]),seekCommit:()=>{},setVolume:v=>calls.push(['browser.volume',v]),error:'',privateMethod:()=>assert.fail('private')}
 const browser=load('features/playback/browser-controller.js',{classifySpec,createPlaybackContract,useBrowserPlayer:()=>base,browserStorage:()=>null,playbackPersistence:()=>({clear(){}}),describeSignalPath:ctx=>['browser',ctx.isCurrent],describeSignalToast:()=>'',streamLabel:()=>'-'},'createBrowserController')(null,false)
 const {store,connection:c,requests,controller:native}=fixture()
 assert.equal(browser.store,undefined);assert.equal(browser.commands.privateMethod,undefined);assert.throws(()=>{browser.state.volume=1},TypeError)
 browser.seekInput(1);browser.seekInput(2);browser.seekCommit(2);browser.volumeInput(.5);browser.volumeCommit(.5);assert.deepEqual(calls,[['browser.seek',1],['browser.seek',2],['browser.volume',.5]])
 c.attach();c.seed(snapshot('one',1));native.seekInput(1);native.seekInput(2);native.volumeInput(.5);await tick();assert.equal(requests.length,0);const seek=native.seekCommit(2);await tick();assert.equal(requests[0].data.action,'seek');requests[0].resolve(snapshot('one',2));await seek;const volume=native.volumeCommit(.5);await tick();assert.equal(requests[1].data.action,'volume');requests[1].resolve(snapshot('one',3));await volume;assert.equal(native.diagnosticFacts().valid,false);assert.equal(browser.diagnosticFacts().offline,false);c.detach()
})
test('shared UI and session do not import or inspect a concrete playback target',()=>{
 for(const path of ['app/App.vue','app/session/app-session.js','app/shell/PlaybackSidebar.vue','features/playback/PlaybackView.vue','features/playback/components/PlayerBar.vue','features/playback/components/SeekBar.vue','features/settings/SettingsView.vue','features/settings/components/StreamingSettings.vue']){
  const text=read(path);assert.doesNotMatch(text,/playbackTarget\s*[!=]==?\s*['"]native|\bp\.native\b|acceptNativeState|acceptNativePosition|nativeDisconnected|native-diagnostics|native-player|native\.state|native\.position/,path)
 }
 const facade=read('features/playback/player.js');assert.doesNotMatch(facade,/new Proxy|nativeRequest|setInterval|\.store\b|applyState|applyPosition/)
})


test('healthy SSE has no idle/paused polling; reconnect retains recovery until the complete read succeeds',async()=>{
 const {store,connection:c,requests,timers,advance}=fixture();c.connected();c.attach();const initial=c.refresh();requests[0].resolve(snapshot('one',1,{playing:false}));await initial
 assert.equal(timers.size,0);assert.equal(requests.length,1)
 // Neither a paused snapshot nor hours without any Native events creates a timer.
 c.state(snapshot('one',2,{playing:false}));advance(3600000);assert.equal(timers.size,0);assert.equal(requests.length,1)
 c.disconnected();c.disconnected();assert.equal(timers.size,1);const fallback=[...timers][0];advance(3000);fallback();assert.equal(requests.length,2)
 const old=requests[1];c.connected();assert.equal(timers.size,1);assert.equal(old.signal.aborted,true);assert.equal(requests.length,3)
 requests[2].resolve(snapshot('two',1,{position:8}));await tick();old.resolve(snapshot('one',200,{position:90}));await tick();assert.equal(store.epoch,'two');assert.equal(store.position,8)
 fallback();c.connected();assert.equal(requests.length,3);assert.equal(timers.size,0);c.detach();assert.equal(timers.size,0)
})

test('connection failure before Native entry is remembered, Browser/Native detach clears the fallback',()=>{
 const {connection:c,timers}=fixture();c.disconnected();assert.equal(timers.size,0);c.attach();assert.equal(timers.size,1);c.detach();assert.equal(timers.size,0);c.connected();c.attach();assert.equal(timers.size,0);c.detach()
})

test('new epoch notification supersedes an old REST read; no stale snapshot can replace it',async()=>{
 const {store,connection:c,requests}=fixture();c.attach();c.seed(snapshot('one',1));const old=c.refresh();c.state(snapshot('two',1));c.state(snapshot('two',2));assert.equal(requests.length,2);assert.equal(requests[0].signal.aborted,true)
 requests[0].resolve(snapshot('one',90));await old;requests[1].resolve(snapshot('two',2,{position:15}));await tick();assert.equal(store.epoch,'two');assert.equal(store.position,15);c.detach()
})

test('public Player click path uses the exact attached Native connection; initial state, play, pause and SSE update',async()=>{
 const {store,controller,requests,timers,advance}=fixture();const createPlayer=load('features/playback/player.js',{reactive:x=>x,playbackStateFields:['queue','current','playing','position','error'],playbackCommands:['playTrack','toggle','pause','playList']},'createPlayer')
 const p=createPlayer({native:controller},{getItem:()=> 'native'});p.init();p.transportConnected();const restore=p.restoreSession();assert.equal(requests[0].method,'GET');requests[0].resolve(snapshot('one',1));await restore
 assert.equal(timers.size,0);assert.equal(store.command,undefined);assert.equal(store.playTrack,undefined)
 // Same expression as TrackTable.vue: p.playTrack(props.items,i).
 const t={id:'a',available:1},play=p.playTrack([t],0);await tick();assert.deepEqual(requests[1].data,{action:'play_list',ids:['a'],index:0,shuffle:false,epoch:'one'});assert.equal(requests[1].method,'POST')
 requests[1].resolve(snapshot('one',2,{queue:[t],index:0,playing:true}));await play;assert.equal(p.current.id,'a');assert.equal(p.playing,true)
 // Same expression as PlayerControls.vue when a current track exists.
 const pause=p.current?p.toggle():p.next();await tick();assert.equal(requests[2].data.action,'toggle');requests[2].resolve(snapshot('one',3,{queue:[t],index:0,playing:false}));await pause;assert.equal(p.playing,false)
 const events=p.sessionEvents(()=>{});events['native.state'].receive(snapshot('one',4,{queue:[t],index:0,playing:true}));events['native.position'].receive(snapshot('one',5,{position:17}));assert.equal(p.playing,true);assert.equal(p.position,17);assert.equal(timers.size,1);advance(2000);assert.equal(requests.length,3);p.clearSession();assert.equal(timers.size,0)
})

test('uninitialized Native command and failed initial state read surface a visible error rather than silently dropping the click',async()=>{
 const {store,controller,connection:c,requests}=fixture();assert.equal(await controller.commands.playTrack([{id:'a'}],0),null);assert.match(controller.toast(),/尚未初始化/)
 c.attach();store.error='';const play=controller.commands.playTrack([{id:'a'}],0);await tick();assert.equal(requests[0].method,'GET');requests[0].reject(Error('state unavailable'));assert.equal(await play,null);assert.match(controller.toast(),/state unavailable/);assert.equal(requests.length,1);c.detach()
})


test('entry follows the newest read even when the superseded read returns last',async()=>{
 const {store,connection:c,controller,requests,timers}=fixture();c.connected();c.attach();c.seed(snapshot('old',1));const entering=controller.enter();assert.equal(requests.length,1)
 c.state(snapshot('new',1));assert.equal(requests.length,2);assert.equal(requests[0].signal.aborted,true)
 requests[1].resolve(snapshot('new',2,{position:12}));await tick();requests[0].resolve(snapshot('old',90));await entering;assert.equal(store.epoch,'new');assert.equal(store.position,12);assert.equal(timers.size,0);c.detach()
})
test('Native enter rejects a failed state read and can subsequently retry',async()=>{
 const {controller,connection:c,requests,timers}=fixture();c.connected();const failed=controller.enter();requests[0].reject(Error('offline'));await assert.rejects(failed,/offline/);c.detach()
 const retry=controller.enter();requests[1].resolve(snapshot('one',1));await retry;assert.equal(timers.size,0);c.detach()
})
test('Native exit policy keeps service playing or confirms pause before detaching',async()=>{
 const {store,controller,connection:c,requests}=fixture();c.attach();c.seed(snapshot('one',1,{playing:true}));await controller.leave({keepPlaying:true});assert.equal(requests.length,0);assert.equal(store.playing,true)
 c.attach();c.seed(snapshot('one',2,{playing:true}));const stop=controller.leave({keepPlaying:false});await tick();assert.equal(requests[0].data.action,'pause');requests[0].resolve(snapshot('one',3,{playing:false}));await stop;assert.equal(store.playing,false);assert.equal(await controller.commands.toggle(),null);assert.equal(requests.length,1)
})
test('Browser diagnosis returns formatted transfer summaries without exposing the resource schema',()=>{
 const store={browser:{ready:4,paused:true},resource:{mode:'transcoded',cache_hit:true,source:{size:4*1024**2},stream:{size:2*1024**2}},capabilities:{ffmpeg:true},qualityId:'aac320',resourceError:{message:'example',code:'test'},preparation:'preparing'}
 const browser=load('features/playback/browser-controller.js',{classifySpec,createPlaybackContract,useBrowserPlayer:()=>store,browserStorage:()=>null,playbackPersistence:()=>({}),describeSignalPath:()=>[],describeSignalToast:()=>'',streamLabel:()=>'-',fileSize:n=>(n/1024**2).toFixed(2)+' MiB'},'createBrowserController')(null,false)
 assert.deepEqual(browserPath(browser,null,true).transfer,{sourceSize:'4.00 MiB',streamSize:'2.00 MiB',sizeChange:'减少 50.0%',cache:'命中缓存'});assert.equal(browserPath(browser,null,false).transfer,null);assert.equal(browser.resource,undefined);assert.deepEqual(browser.presentation.notice,{message:'example',code:'test'});assert.equal(browser.qualityControl.streamSize,'2.00 MiB')
 store.resource.mode='local';assert.equal(browserPath(browser,null,true).transfer.cache,'离线下载');store.resource.mode='direct';store.resource.transport='temporary';assert.equal(browserPath(browser,null,true).transfer.cache,'播放缓存')
 const panel=read('features/playback/components/SignalPathPanel.vue');assert.doesNotMatch(panel,/resource\.|cache_hit|fileSize\(/);assert.match(panel,/transfer.sourceSize/)
})

// With the project's actual installed dependencies, exercise Pinia action/getter
// binding and Vue reactivity, not only the light-weight Store fixture above.
const requireFrontend=createRequire(new URL('../../../frontend/package.json',import.meta.url))
let installed=true
try{requireFrontend.resolve('vue');requireFrontend.resolve('pinia')}catch(e){if(e.code!=='MODULE_NOT_FOUND')throw e;installed=false}
test('real Pinia/Vue public player consumers share a connection and dispatch play', {skip:installed?false:'frontend dependencies are not installed'},async()=>{
 const {defineStore,createPinia,setActivePinia,getActivePinia,disposePinia}=requireFrontend('pinia'),{reactive,readonly,watch,nextTick,isReadonly}=requireFrontend('vue')
 const requests=[],timers=new Set(),api=(path,method,data,signal)=>new Promise(resolve=>requests.push({path,method,data,signal,resolve}))
 const {useNativePlayer,resetNative,nativeRequest}=load('features/playback/native-player.js',{defineStore,api,queueState,currentTrack,upNextIndices,upNextTracks,queuePosition,queueView},'{useNativePlayer,resetNative,nativeRequest}')
 const realContract=load('features/playback/playback-contract.js',{readonly},'createPlaybackContract')
 const createNativeController=load('features/playback/native-controller.js',{classifySpec,createPlaybackContract:realContract,useNativePlayer,resetNative,nativeRequest,createNativeConnection:(store,request)=>createNativeConnection(store,request,{interval:fn=>{timers.add(fn);return fn},clear:fn=>timers.delete(fn)}),nativeSignalPath:()=>[],nativeOutputLabel:()=>''},'createNativeController')
 const contract=load('features/playback/playback-contract.js',{readonly},'{playbackStateFields,playbackCommands}')
 const usePlayer=load('features/playback/player.js',{reactive,readonly,getActivePinia,getWorkspace:()=>({online:true}),createBrowserController:()=>({detach(){}}),createNativeController,localStorage:{getItem:()=> 'native'},...contract},'usePlayer')
 const pinia=createPinia();setActivePinia(pinia);const root=usePlayer(),child=usePlayer();assert.equal(root,child)
 let stop=()=>{}
 try{
  root.init();root.transportConnected();const restore=root.restoreSession();requests[0].resolve(snapshot('one',1));await restore
  const seen=[];stop=watch(()=>child.current?.id,id=>seen.push(id))
  const t={id:'a',available:1},task=child.playTrack([t],0);await tick();assert.equal(requests[1].data.action,'play_list');assert.equal(requests[1].data.epoch,'one')
  requests[1].resolve(snapshot('one',2,{queue:[t],index:0,playing:true}));await task;await nextTick();assert.equal(child.playing,true);assert.deepEqual(seen,['a']);assert.equal(timers.size,1);assert.ok(isReadonly(child.queue));assert.ok(isReadonly(child.current));assert.ok(isReadonly(child.queueView));child.queue.push({id:'forbidden'});child.current.id='forbidden';assert.equal(child.queue.length,1);assert.equal(child.current.id,'a')
 }finally{stop();root.disposeMode();disposePinia(pinia)}
})

test('optional diagnostic refresh failure never sets playback error or stops playback',async()=>{
 const {store,controller,connection:c,requests}=fixture();c.attach();c.seed(snapshot('one',1,{playing:true}));const read=controller.observeSignalPath();assert.equal(requests[0].path,'/playback/native/diagnostics');requests[0].reject(Error('optional read failed'));await assert.rejects(read,/optional read failed/);assert.equal(store.error,'');assert.equal(store.playing,true)
 const core=c.refresh();requests[1].reject(Error('core read failed'));await core;assert.equal(store.error,'core read failed');c.detach()
})

test('Native observations survive ordinary revisions and reject old track, device or playback instances',async()=>{
 const {store,controller:native,connection:c,requests}=fixture(true)
 const track={id:'a',codec:'FLAC',bits:24,rate:44100,channels:2,lossless:null}
 const device='coreaudio/DAC',base={queue:[track],index:0,playing:true,generation:1,native:{settings:{device},runtime:null}}
 const runtime={device,source:{format:'s32',samplerate:44100,channels:'stereo','channel-count':2},output:{format:'s32',samplerate:44100,channels:'stereo','channel-count':2},sourceSpec:track,driver:'coreaudio',hardware:{name:'Headphones',physical:{pcm:true,float:true,bits:32,precision:24,rate:96000,channels:2}}}
 c.attach();c.seed(snapshot('one',1,base))
 const request=native.observeSignalPath();assert.equal(requests.at(-1).path,'/playback/native/diagnostics')
 const first={epoch:'one',generation:1,revision:1,playing:true,trackId:'a',device,runtime}
 requests.at(-1).resolve(first);await request
 const nodes=()=>nativePath(native,track,true,{snapshot:first,codecs:{FLAC:true}}).nodes
 assert.match(nodes().find(n=>n.label==='DECODER').title,/32\/44.1/);assert.equal(nodes()[0].tone,'good')
 assert.ok(nodes().some(n=>n.title==='Resampling'))
 c.state(snapshot('one',2,base));c.position(snapshot('one',3,{position:2}))
 assert.match(nodes().find(n=>n.label==='DECODER').title,/32\/44.1/)
 c.state(snapshot('one',4,{...base,playing:false}));assert.equal(nodes().find(n=>n.label==='DECODER').title,'Idle')
 c.state(snapshot('one',5,{...base,generation:2}));assert.equal(nodes().find(n=>n.label==='DECODER').title,'Updating')
 const resumed=native.observeSignalPath();requests.at(-1).resolve({...first,generation:2,revision:5});const second=await resumed
 assert.ok(nativePath(native,track,true,{snapshot:second,codecs:{FLAC:true}}).nodes.some(n=>n.title==='Resampling'))
 c.state(snapshot('one',6,{...base,generation:2,native:{settings:{device:'other'},runtime:null}}));assert.equal(nativePath(native,track,true,{snapshot:second}).nodes[1].title,'Updating')
 assert.equal(requests.length,2);c.detach()
})

test('Native accepts current partial observations and rejects failed or obsolete snapshots',async()=>{
 const {store,controller:native,connection:c,requests}=fixture(true)
 const track={id:'a',codec:'FLAC',bits:24,rate:44100,channels:2},device='coreaudio/DAC',base={queue:[track],index:0,playing:true,generation:1,native:{settings:{device},runtime:null}}
 c.attach();c.seed(snapshot('one',1,base))
 const identity={epoch:'one',generation:1,trackId:'a',device,playing:true}
 const read=async value=>{const pending=native.observeSignalPath();requests.at(-1).resolve(value);return pending}
 assert.equal(await read({...identity,runtime:null}),null)
 assert.equal(await read({...identity,runtime:{hardware:{alive:null,name:null,rate:null}}}),null)
 assert.equal(await read({...identity,generation:0,runtime:{driver:'coreaudio'}}),null)
 const partial={...identity,runtime:{device,hardware:{alive:null,name:'DAC',rate:96000}}}
 assert.deepEqual(await read(partial),partial)
 const nodes=nativePath(native,track,true,{snapshot:partial}).nodes
 assert.equal(nodes.find(n=>n.label==='DECODER').title,'Format unavailable');assert.equal(nodes.at(-1).title,'DAC');assert.equal(nodes.at(-1).tone,'neutral')
 c.state(snapshot('one',2,{...base,generation:2}))
 assert.equal(nativePath(native,track,true,{snapshot:partial,stale:true}).nodes[1].title,'Updating')
 assert.equal(await read(partial),null)
 assert.equal(nativePath(native,track,true,{stale:true}).nodes[1].title,'Format unavailable');assert.equal(store.error,'');assert.equal(store.playing,true);c.detach()
})

test('manual next notice is local to the issuing controller and not playback state',async()=>{
 const {store,controller,connection:c,requests,notices}=fixture();c.attach();c.seed(snapshot('one',1,{playing:true}));const task=controller.commands.next();await tick();requests[0].resolve(snapshot('one',2,{playing:true,notice:'没有下一首曲目'}));await task;assert.deepEqual(notices,['没有下一首曲目']);assert.equal(store.notice,undefined);assert.equal(store.playing,true);c.detach()
})


test('native boundary notices are local rejected results, never successful queue additions',async()=>{
 const {store,controller,connection:c,requests,notices}=fixture();c.attach();c.seed(snapshot('one',1,{queue:[{id:'a',available:1}],index:0,playing:true}));
 assert.equal(controller.commands.add([{id:'a',available:0}]),false);assert.equal(controller.commands.playTrack([{id:'a',available:0}]),false);assert.equal(controller.commands.remove(4),false);assert.equal(controller.commands.playQueueItem(0,'wrong'),false);assert.equal(requests.length,0)
 const add=controller.commands.add([{id:'gone',available:1}]);await tick();requests[0].resolve(snapshot('one',1,{queue:[{id:'a',available:1}],index:0,playing:true,notice:'没有可加入队列的曲目'}));assert.equal(await add,false)
 const prev=controller.commands.prev();await tick();requests[1].resolve(snapshot('one',1,{queue:[{id:'a',available:1}],index:0,playing:true,notice:'已经是第一首'}));assert.equal(await prev,false)
 assert.equal(store.playing,true);assert.equal(store.notice,undefined);assert.deepEqual(notices,['没有可加入队列的曲目','曲目不可用','队列已变化，请重试','队列已变化，请重试','没有可加入队列的曲目','已经是第一首']);c.detach()
})

test('Native PlayBar reads only the published rate and actual Exclusive state without a diagnostic request',()=>{
 const {controller,connection,requests}=fixture();connection.attach();const device='coreaudio/DAC';const runtime={device,hardware:{name:'DAC',rate:96000},exclusive:true}
 connection.seed(snapshot('one',1,{playing:true,native:{settings:{device},runtime}}));assert.equal(controller.output.label,'96 kHz');assert.equal(controller.output.status,'Exclusive');assert.equal(controller.output.sidebarDetail,'96 kHz');assert.equal(controller.output.refresh,undefined);assert.equal(requests.length,0)
 connection.state(snapshot('one',2,{playing:true,native:{settings:{device},runtime:{...runtime,exclusive:false}}}));assert.equal(controller.output.status,'');assert.equal(requests.length,0);connection.detach()
})

test('browser restoration filters only confirmed enabled library snapshots',async()=>{
 const calls=[],store={_initialized:false,init(){this._initialized=true},$reset(){this._initialized=false},loadStreamingSettings:async()=>{},restoreSession(){calls.push('restore')},retainEnabledLibraries(ids){calls.push([...ids])},clearSession(){},disposeMode(){}};
 const factory=load('features/playback/browser-controller.js',{createPlaybackContract:()=>({}),useBrowserPlayer:()=>store},'createBrowserController');
 const browser=factory(null,false);await browser.enter();assert.deepEqual(calls,['restore']);browser.retainEnabledLibraries([]);assert.deepEqual(calls,['restore',[]]);await browser.enter();assert.deepEqual(calls,['restore',[],'restore',[]]);browser.clear();calls.length=0;await browser.enter();assert.deepEqual(calls,['restore']);
 const offline=factory(null,true);calls.length=0;offline.retainEnabledLibraries([]);await offline.enter();assert.deepEqual(calls,['restore']);
})

// The server clock advanced in the reported incident while the original
// EventSource remained unusable. Verify renewal, not repeated REST samples.
test('restart retry renews the old event source and resumes push-driven lyrics',async()=>{
 const {store,connection:c,controller,requests,timers,advance}=fixture()
 const track={id:'a',available:1},base={queue:[track],index:0,playing:false,position:1}
 let renewals=0;controller.events(()=>{},()=>{renewals++;c.disconnected();return true})
 c.connected();c.attach();c.seed(snapshot('old',12,base))
 const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
 const useSyncedLyrics=load('features/playback/synced-lyrics.js',{ref,computed,onScopeDispose:()=>{}},'useSyncedLyrics')
 const lyrics=useSyncedLyrics({target:ref('a'),isCurrent:ref(true),player:store,workspace:{lyrics:async()=>({lines:[{time_ms:1000,text:'old'},{time_ms:8000,text:'one'},{time_ms:10000,text:'two'},{time_ms:12000,text:'three'}]})},session:{override:ref(null)}})
 await lyrics.loadLyrics('a');assert.equal(lyrics.active.value,0)
 const first=controller.commands.toggle();await tick();assert.equal(requests[0].data.epoch,'old');requests[0].reject(Error('Native 播放会话已变化，请重试'));await tick()
 requests[1].resolve(snapshot('new',0,{...base,generation:0}));assert.equal(await first,null);assert.equal(store.epoch,'new');assert.equal(renewals,1)
 const retry=controller.commands.toggle();await tick();assert.equal(requests[2].data.epoch,'new');requests[2].resolve(snapshot('new',1,{...base,playing:true,error:''}));await retry
 assert.equal(store.position,1);assert.equal(store.playing,true)
 advance(1000);assert.equal(requests.length,3)
 c.connected();assert.equal(requests.length,4);assert.equal(requests[3].method,'GET')
 requests[3].resolve(snapshot('new',22,{...base,playing:true,position:8.331672,error:''}));await tick();assert.equal(lyrics.active.value,1)
 c.position({epoch:'new',generation:1,revision:23,position:8.68});assert.equal(store.position,8.68)
 advance(1000);c.position({epoch:'new',generation:1,revision:27,position:10.107628});assert.equal(lyrics.active.value,2)
 advance(1000);c.position({epoch:'new',generation:1,revision:31,position:11.519964});advance(1000);c.position({epoch:'new',generation:1,revision:35,position:12.963263});assert.equal(lyrics.active.value,3)
 for(let rev=36;rev<46;rev++){advance(1000);c.position({epoch:'new',generation:1,revision:rev,position:rev-22})}
 assert.equal(requests.length,4);assert.equal(renewals,1);assert.equal(timers.size,1)
 c.state(snapshot('new',46,{...base,position:23}));assert.equal(timers.size,0);advance(10000);assert.equal(requests.length,4)
 assert.deepEqual(requests.filter(r=>r.method==='POST').map(r=>r.data.epoch),['old','new']);c.detach()
})

test('unknown epoch position triggers full recovery; failed read retries without an SSE state frame',async()=>{
 const {store,connection:c,requests,timers,advance}=fixture();c.connected();c.attach();c.seed(snapshot('old',90,{playing:false}))
 const frame={epoch:'new',generation:1,revision:3,position:6};c.position(frame);c.position({...frame,revision:4,position:7});assert.equal(requests.length,1);assert.equal(store.epoch,'old')
 requests[0].reject(Error('temporarily offline'));await tick();c.position({...frame,revision:5});assert.equal(requests.length,1);assert.equal(timers.size,1)
 advance(3000);assert.equal(requests.length,2);requests[1].resolve(snapshot('new',6,{position:8,playing:true}));await tick();assert.equal(store.epoch,'new');assert.equal(store.position,8)
 c.position({...frame,revision:7,position:9});assert.equal(store.position,9)
 c.position({epoch:'old',generation:1,revision:1000,position:90});c.state(snapshot('old',1001));assert.equal(requests.length,2);assert.equal(store.position,9);c.detach()
})

test('missed generation transition recovers with one read and ignores late old-generation frames',async()=>{
 const {store,connection:c,requests,advance}=fixture();c.connected();c.attach();c.seed(snapshot('one',6,{generation:1,playing:true,position:12}))
 c.position({epoch:'one',generation:2,revision:10,position:3});c.position({epoch:'one',generation:2,revision:11,position:4});assert.equal(requests.length,1);assert.equal(store.generation,1);assert.equal(store.position,12)
 requests[0].resolve(snapshot('one',12,{generation:2,playing:true,position:5}));await tick();assert.equal(store.generation,2);assert.equal(store.position,5)
 c.position({epoch:'one',generation:1,revision:99,position:59});assert.equal(store.position,5);assert.equal(requests.length,1)
 advance(1000);c.position({epoch:'one',generation:2,revision:13,position:6});assert.equal(store.position,6);assert.equal(requests.length,1);c.detach()
})

test('reconnect read failure keeps recovery alive while paused and a hung read cannot block later sync',async()=>{
 const {store,connection:c,requests,timers,advance}=fixture();c.connected();c.attach();c.seed(snapshot('one',1,{playing:false}));c.disconnected();c.connected();assert.equal(requests.length,1)
 requests[0].reject(Error('reconnect failed'));await tick();assert.equal(timers.size,1)
 advance(3000);assert.equal(requests.length,2);const hung=requests[1]
 advance(8000);await tick();assert.equal(hung.signal.aborted,true);assert.equal(timers.size,1)
 advance(1000);assert.equal(requests.length,3);requests[2].resolve(snapshot('two',1,{playing:false,position:12}));await tick();assert.equal(store.epoch,'two');assert.equal(store.position,12);assert.equal(timers.size,0)
 hung.resolve(snapshot('one',900,{position:99}));await tick();assert.equal(store.epoch,'two');assert.equal(store.position,12);c.detach()
})

test('rejected stale positions request transport renewal, never recurring playback REST reads',async()=>{
 const {store,connection:c,requests,advance}=fixture();let renewals=0,available=true
 c.setReconnect(()=>{if(!available)return false;available=false;renewals++;c.disconnected();return true})
 c.connected();c.attach();c.seed(snapshot('one',6,{playing:true,position:2}));c.position({epoch:'one',generation:1,revision:7,position:3})
 for(let i=0;i<3;i++){advance(1000);c.position({epoch:'one',generation:1,revision:6,position:2});c.position({epoch:'one',generation:1,revision:7,position:3})}
 assert.equal(renewals,1);assert.equal(requests.length,0);assert.equal(store.position,3)
 advance(15000);assert.equal(renewals,1);assert.equal(requests.length,0)
 available=true;c.connected();assert.equal(requests.length,1);requests[0].resolve(snapshot('one',15,{playing:true,position:7}));await tick()
 for(let rev=16;rev<25;rev++){advance(1000);c.position({epoch:'one',generation:1,revision:rev,position:rev-8})}
 assert.equal(renewals,1);assert.equal(requests.length,1);c.detach()
})

test('a hung initial state read terminates and releases its attachment timer',async()=>{
 const {store,connection:c,requests,timers,advance}=fixture();c.connected();c.attach();const initial=c.synchronize();assert.equal(requests.length,1)
 advance(8000);assert.equal(requests[0].signal.aborted,true);assert.equal(await initial,null);assert.match(store.error,/无法同步 Native/);assert.equal(timers.size,0)
 const retry=c.synchronize();requests[1].resolve(snapshot('one',1,{playing:false}));assert.equal((await retry).epoch,'one');assert.equal(timers.size,0);c.detach()
})


test('command rejection with a failed refresh recovers the paused epoch without replaying the command',async()=>{
 const {store,connection:c,controller,requests,timers,advance}=fixture();c.connected();c.attach();c.seed(snapshot('old',7,{playing:false}))
 const first=controller.commands.toggle();await tick();requests[0].reject(Error('Native 播放会话已变化，请重试'));await tick();requests[1].reject(Error('state unavailable'));assert.equal(await first,null);assert.equal(timers.size,1)
 advance(3000);assert.equal(requests.length,3);assert.equal(requests[2].method,'GET');requests[2].resolve(snapshot('new',1,{playing:false}));await tick();assert.equal(store.epoch,'new');assert.equal(timers.size,0)
 assert.equal(requests.filter(r=>r.method==='POST').length,1);c.detach()
})

test('reconnect snapshot observes remote pause and stops the monitor',async()=>{
 const {store,connection:c,requests,timers,advance}=fixture();c.setReconnect(()=>{c.disconnected();return true});c.connected();c.attach();c.seed(snapshot('one',1,{playing:true}));advance(3000);assert.equal(requests.length,0)
 c.connected();assert.equal(requests.length,1);requests[0].resolve(snapshot('one',10,{playing:false,position:12}));await tick();assert.equal(store.playing,false);assert.equal(store.position,12);assert.equal(timers.size,0);advance(10000);assert.equal(requests.length,1);c.detach()
})

test('normal reconnect during an old command resync does not renew the already replaced source',async()=>{
 const {connection:c,controller,store,requests}=fixture();let renewals=0;c.setReconnect(()=>{renewals++;return true});c.connected();c.attach();c.seed(snapshot('old',7))
 const first=controller.commands.toggle();await tick();requests[0].reject(Error('old epoch'));await tick();c.disconnected();c.connected();assert.equal(requests.length,3);assert.equal(requests[1].signal.aborted,true)
 requests[2].resolve(snapshot('new',2));assert.equal(await first,null);assert.equal(store.epoch,'new');assert.equal(renewals,0);c.detach()
})
