import {createBrowserPlayback} from '../../../frontend/src/features/playback/browser-playback.js'
import * as queueState from '../../../frontend/src/features/playback/queue-state.js'
import * as rollingQueue from '../../../frontend/src/features/playback/rolling-queue.js'
// Exercise the actual store action code with a controlled media element/API.
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import * as quality from '../../../frontend/src/features/playback/stream-quality.js'
import {measureOutput,canMeasureOutput} from '../../../frontend/src/features/playback/signal-observer.js'
import {probeOutput,describeSignalPath} from '../../../frontend/src/features/playback/audio-diagnostics.js'
import {FADE_MS} from '../../../frontend/src/features/playback/playback-fade.js'
import {ListeningSession} from '../../../frontend/src/features/playback/listening.js'
import {playbackPersistence} from '../../../frontend/src/app/session/session-state.js'
import {webcrypto} from 'node:crypto'
import {createRequire} from 'node:module'
const text=(await readFile(new URL('../../../frontend/src/features/playback/browser-player.js',import.meta.url),'utf8')).replace(/^import .*\n/gm,'').replace('export const useBrowserPlayer=','const usePlayer=')+'\nreturn usePlayer'
const prepareText=(await readFile(new URL('../../../frontend/src/features/playback/stream-resource.js',import.meta.url),'utf8')).replace(/^import .*\n/gm,'').replace('export async function','async function')+'\nreturn prepareStream'
const loadSource=async path=>(await readFile(new URL('../../../frontend/src/'+path,import.meta.url),'utf8')).replace(/^import .*\n/gm,'').replace(/^export /gm,'')
const networkText=await loadSource('features/playback/playback-source.js')+'\nreturn {createNetworkPlayback,createPlaybackSource,configurePlaybackSource,networkQuality,savedQuality}'
const localText=await loadSource('features/offline/playback.js')+'\nreturn {createLocalPlayback,createCachedNetworkPlayback,clearPlaybackCache}'
const probes=new WeakMap()
const measure=p=>measureOutput(()=>p.transportSnapshot(),probes.get(p))
function setup({offline=false,stored=new Map(),localGate,localFail=false,temp=false,withoutFeature=false,randomTracks,storageFailure,outputContext,framework}={}){
 let state,now=0;const outputEvents=[],notices=[];const requests=[],gates=new Map(),released=[],timers=[],fallbacks=[],clearedTimers=new Set();let watchStops=0;const storage=stored
 class FakeAudio extends EventTarget{constructor(){super();this.paused=true;this.currentTime=0;this.duration=120;this.readyState=4;this.networkState=1;this.buffered={length:0};this.playbackRate=1;this.ended=false;this.src=''}pause(){this.paused=true;this.dispatchEvent(new Event('pause'))}play(){outputEvents.push(['play',this.src]);this.paused=false;this.dispatchEvent(new Event('playing'));return Promise.resolve()}load(){this.currentTime=0;if(this.src)this.dispatchEvent(new Event('loadedmetadata'))}getAttribute(){return this.src}removeAttribute(){this.src=''}canPlayType(){return 'probably'}}
 const api=async(path,method,body)=>{requests.push({path,body,method});if(path==='/quality-profiles')return {settings:{...quality.defaultStreaming},ffmpeg:false,ffprobe:false};if(method==='HEAD'){const g=gates.get(path+':HEAD');if(g)await g;return {}};if(path==='/tracks/random')return randomTracks(body);if(body&&path==='/stream/prepare'){const g=gates.get(body.track_id+':'+body.quality);if(g&&!body.prefetch)await g;return {state:'ready',track_id:body.track_id,quality:body.quality,mode:'direct',source:{size:1000},stream:{mime:'audio/flac',size:1000},url:'/api/stream/'+body.track_id+'?quality='+body.quality}}return {}}
 const defineStore=framework?.defineStore||((_name,opt)=>()=>{if(state)return state;state=opt.state();for(const [name,get] of Object.entries(opt.getters))Object.defineProperty(state,name,{get:()=>get(state)});for(const [name,action] of Object.entries(opt.actions))state[name]=action.bind(state);return state})
 const lib=()=>({notify:m=>notices.push(m),recordPlay:async body=>{requests.push({path:'/play-events',body})}});const listeners={};const win={addEventListener(name,fn){listeners[name]=fn},removeEventListener(name,fn){if(listeners[name]===fn)delete listeners[name]}};const devices=new EventTarget();const nav={mediaDevices:devices};const local={get length(){return storage.size},key:i=>[...storage.keys()][i],getItem:k=>storage.get(k),setItem:(k,v)=>{if(storageFailure?.(k,v))throw new Error('QuotaExceededError');storage.set(k,v)},removeItem:k=>storage.delete(k)}
 if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto})
 const interval=(fn,ms)=>{timers.push({fn,ms});return timers.length},clear=id=>{if(id!=null)clearedTimers.add(id)}
 const network=new Function('api','useLibrary','ListeningSession','qualityOptions','prepareStream','localStorage','window','setInterval','clearInterval',networkText)(api,lib,ListeningSession,quality.qualityOptions,new Function('api',prepareText)(api),local,win,interval,clear)
 const feature=withoutFeature?null:new Function('createNetworkPlayback','localResource','releaseLocal','temporaryCache','clearTemporary',localText)(network.createNetworkPlayback,async id=>{if(localGate)await localGate(id);if(localFail)throw new Error('missing local audio');return {track_id:id,quality:'aac256',mode:'local',source:{size:1000},stream:{size:100,mime:'audio/mp4'},url:'blob:'+id}},r=>{if(r?.mode==='local')released.push(r.url)},()=>({stop(){},destroy(){},clear:async()=>{},start:(r,fn)=>{if(temp)fallbacks.push({r,fn})}}),async()=>{})
 function choose(value){network.configurePlaybackSource(feature?(value?feature.createLocalPlayback:feature.createCachedNetworkPlayback):undefined)}
 choose(offline)
 const audio=new FakeAudio()
 const usePlayer=new Function('defineStore','defaultStreaming',...Object.keys(queueState),...Object.keys(rollingQueue),'localStorage','window','watch','document','browserStorage','playbackPersistence','createPlaybackSource','networkQuality','savedQuality','createBrowserPlayback','useLibrary',text)(defineStore,quality.defaultStreaming,...Object.values(queueState),...Object.values(rollingQueue),local,win,framework?.watch||(()=>()=>watchStops++),win,()=>local,playbackPersistence,network.createPlaybackSource,network.networkQuality,network.savedQuality,options=>createBrowserPlayback({...options,audio,navigator:nav,window:win,now:()=>now}),lib)
 const init=p=>{p.init();probes.set(p,()=>probeOutput({AudioContext:outputContext?.(outputEvents)}));return p};const p=init(usePlayer());return {advance(seconds,mediaSeconds=seconds){now+=seconds*1000;audio.currentTime+=mediaSeconds;audio.dispatchEvent(new Event('timeupdate'))},p,audio,devices,outputEvents,notices,requests,gates,released,timers,listeners,storage,fallbacks,clearedTimers,watchStops:()=>watchStops,remount(value){offline=value;choose(value);state=null;return init(usePlayer())}}
}
const a={id:'a',library_id:'A',duration:120,codec:'FLAC',size:1000},b={id:'b',library_id:'B',duration:120,codec:'FLAC',size:1000}
const tick=()=>new Promise(resolve=>setTimeout(resolve,0))
test('switch quality preserves position and paused state',async()=>{const {p,audio}=setup();p.playList([a,b]);await tick();p.seek(42);p.pause();await p.setQuality('aac256');assert.equal(audio.currentTime,42);assert.equal(p.position,42);assert.equal(audio.paused,true);assert.equal(p.resource.quality,'aac256');p.reset()})
test('old asynchronous preparation cannot replace newly selected track',async()=>{const {p,audio,gates}=setup();await p.setQuality('aac256');let release;gates.set('a:aac256',new Promise(r=>release=r));p.playList([a,b]);p.select(1);await tick();release();await tick();assert.equal(p.current.id,'b');assert.equal(p.resource.track_id,'b');assert.match(audio.src,/\/b\?/);p.reset()})
test('next track is prefetched and no original fallback occurs on preparation error',async()=>{const {p,requests,audio,gates}=setup();await p.setQuality('aac256');p.playList([a,b]);await new Promise(r=>setTimeout(r,300));assert.ok(requests.some(x=>x.body?.prefetch&&x.body.track_id==='b'));let reject;gates.set('a:aac128',new Promise((_,r)=>reject=r));const sw=p.setQuality('aac128');reject(new Error('transcode failed'));await sw;assert.equal(audio.src,'');assert.equal(p.resource,null);assert.match(p.error,/transcode failed/);p.reset()})

const la={...a,available:1,download_quality:'aac256'},lb={...b,available:1,download_quality:'aac256'}
test('offline uses the actual same player, seeks, shuffles, loops, and never calls online APIs',async()=>{
 const {p,audio,requests,released,timers}=setup({offline:true});p.restoreSession([la,lb]);p.playList([la,lb]);await tick();assert.equal(audio.src,'blob:a');assert.equal(p.resource.mode,'local');assert.equal(p.playing,true);assert.equal(p.qualityId,'aac256');p.seek(42);assert.equal(audio.currentTime,42);p.pause();assert.equal(p.playing,false);await p.resume();p.toggleShuffle();p.next();await tick();assert.equal(p.current.id,'b');assert.equal(audio.src,'blob:b');assert.deepEqual(released,['blob:a']);p.cycleRepeat();p.cycleRepeat();assert.equal(p.repeat,'one');audio.ended=true;audio.dispatchEvent(new Event('ended'));await tick();assert.equal(p.current.id,'b');assert.equal(audio.currentTime,0);await p.setQuality('flac96');await p.loadStreamingSettings();assert.equal(p.qualityId,'aac256');assert.equal(timers.length,0);assert.deepEqual(requests,[]);p.reset();assert.deepEqual(released,['blob:a','blob:b'])
})
test('offline asynchronous read cannot replace newly selected audio; stale Blob is released',async()=>{
 let release;const gate=new Promise(r=>release=r);const {p,audio,released,requests}=setup({offline:true,localGate:id=>id==='a'?gate:Promise.resolve()});p.playList([la,lb]);p.select(1);await tick();release();await tick();assert.equal(p.current.id,'b');assert.equal(audio.src,'blob:b');assert.deepEqual(released,['blob:a']);assert.deepEqual(requests,[]);p.reset()
})
test('missing local file fails without falling back to network',async()=>{const {p,requests,audio}=setup({offline:true,localFail:true});p.playList([la]);await tick();assert.equal(audio.src,'');assert.match(p.error,/missing local audio/);assert.deepEqual(requests,[]);p.reset()})
test('offline restores its own saved queue and removes deleted downloads',async()=>{
 const storage=new Map();const online=setup({stored:storage});online.p.restoreSession();online.p.playList([a]);await tick();online.p.seek(17);online.listeners.pagehide();const local=setup({offline:true,stored:storage});local.p.restoreSession([la,lb]);local.p.playList([la,lb],1);await tick();local.p.seek(45);local.listeners.pagehide();const again=setup({offline:true,stored:storage});again.p.restoreSession([lb]);assert.equal(again.p.current.id,'b');assert.equal(again.p.position,45);assert.equal(again.p.queue.length,1);await again.p.resume();assert.equal(again.audio.currentTime,45);assert.deepEqual(again.requests,[]);const onlineAgain=setup({stored:storage});onlineAgain.p.restoreSession();assert.equal(onlineAgain.p.current.id,'a');assert.equal(onlineAgain.p.position,17);again.p.reset();online.p.reset();local.p.reset();onlineAgain.p.reset()
})
test('temporary fallback shares attachment and preserves position and pause state',async()=>{
 const {p,audio,fallbacks}=setup({temp:true});p.playList([a,b]);await tick();assert.equal(fallbacks.length,1);p.seek(39);p.pause();fallbacks[0].fn('blob:temporary');await tick();assert.equal(audio.src,'blob:temporary');assert.equal(audio.currentTime,39);assert.equal(audio.paused,true);assert.equal(p.resource.transport,'temporary');p.select(1);await tick();fallbacks[0].fn('blob:stale');assert.match(audio.src,/\/b/);p.reset()
})

test('mode switch stops media without discarding the saved queue and cancels late local reads',async()=>{
 let finish;const gate=new Promise(r=>finish=r);const {p,audio,released,storage}=setup({offline:true,localGate:id=>id==='b'?gate:Promise.resolve()});p.restoreSession([la,lb]);p.playList([la,lb]);await tick();p.seek(23);p.leaveMode();assert.equal(audio.src,'');assert.equal(p.position,23);assert.equal(p.queue.length,2);assert.deepEqual(released,['blob:a']);const restored=setup({offline:true,stored:storage});restored.p.restoreSession([la,lb]);assert.equal(restored.p.position,23);p.select(1);p.leaveMode();finish();await tick();assert.equal(audio.src,'');assert.deepEqual(released,['blob:a','blob:b']);p.reset();restored.p.reset()
})

test('mode remount preserves both sessions and removes old player listeners and online timers',async()=>{
 const ctx=setup(),{p,audio,requests,clearedTimers,listeners}=ctx;p.restoreSession();p.playList([a,b]);await tick();p.seek(32);p.disposeMode();assert.equal(audio.src,'');assert.deepEqual([...clearedTimers].sort(),[1,2]);assert.equal(ctx.watchStops(),1);assert.equal(listeners.online,undefined);assert.equal(listeners.pagehide,undefined)
 const local=ctx.remount(true);local.restoreSession([la,lb]);const onlineRequestCount=requests.length;local.playList([la,lb],1);await tick();local.seek(18);audio.currentTime=19;audio.dispatchEvent(new Event('timeupdate'));assert.equal(local.position,19);assert.equal(p.position,32);assert.equal(requests.length,onlineRequestCount);local.disposeMode();assert.equal(ctx.watchStops(),2)
 const online=ctx.remount(false);online.restoreSession();assert.equal(online.current.id,'a');assert.equal(online.position,32);online.disposeMode();const localAgain=ctx.remount(true);localAgain.restoreSession([la,lb]);assert.equal(localAgain.current.id,'b');assert.equal(localAgain.position,19);localAgain.disposeMode()
})


test('default network source plays and prefetches without loading any offline module',async()=>{
 const {p,audio,requests,fallbacks,timers}=setup({withoutFeature:true,temp:true});p.playList([a,b]);assert.match(audio.src,/\/api\/stream\/a/);await tick();assert.equal(p.resource.quality,'original');await p.setQuality('aac256');await new Promise(r=>setTimeout(r,300));assert.equal(p.resource.quality,'aac256');assert.ok(requests.some(x=>x.body?.prefetch&&x.body.track_id==='b'));assert.equal(fallbacks.length,0);assert.equal(timers.length,2);p.disposeMode()
})
test('network lease and play-event timers stay with the network source and cannot run after disposal',async()=>{
 const {p,audio,requests,timers}=setup();p.playList([a]);await tick();p.resource.key='lease-key';timers[0].fn();assert.ok(requests.some(x=>x.path==='/stream/status/lease-key?lease=1'));p.disposeMode();const count=requests.length;timers[0].fn();timers[1].fn();await tick();assert.equal(requests.length,count)
})

test('the extracted online observer records listening through the original API without affecting local playback',async()=>{
 const online=setup({withoutFeature:true});online.p.playList([{...a,duration:20}]);await tick();for(let i=1;i<=50;i++)online.advance(.4);await tick();assert.equal(online.requests.filter(x=>x.path==='/play-events').length,1);online.p.disposeMode()
 const local=setup({offline:true});local.p.playList([{...la,duration:20}]);await tick();for(let i=1;i<=50;i++){local.audio.currentTime=i*.4;local.audio.dispatchEvent(new Event('timeupdate'))}await tick();assert.deepEqual(local.requests,[]);local.p.disposeMode()
})
test('Original plays and attaches temporary cache without a description request',async()=>{
 const {p,audio,requests,fallbacks}=setup({temp:true});p.playList([a]);await tick();fallbacks[0].fn('blob:temporary');await tick();assert.equal(requests.filter(x=>x.path==='/stream/prepare').length,0);assert.equal(p.resource.url,'blob:temporary');assert.equal(p.resource.transport,'temporary');assert.equal(p.resource.key,undefined);assert.equal(audio.src,'blob:temporary');p.disposeMode()
})

test('Web never probes automatically; only explicit paused measurements construct a context',async()=>{
 const {p,devices,outputEvents,remount}=setup({outputContext:events=>class{constructor(){events.push(['construct']);this.sampleRate=48000}async close(){events.push(['close'])}}})
 p.playList([a,b]);await tick();assert.deepEqual(outputEvents.map(e=>e[0]),['play']);assert.equal(await measure(p),null)
 p.pause();assert.deepEqual(await measure(p),{sampleRate:48000});assert.equal(outputEvents.filter(e=>e[0]==='construct').length,1)
 await p.resume();p.next();await tick();p.seek(12);devices.dispatchEvent(new Event('devicechange'));await tick();assert.equal(outputEvents.filter(e=>e[0]==='construct').length,1)
 p.pause();assert.deepEqual(await measure(p),{sampleRate:48000});assert.equal(outputEvents.filter(e=>e[0]==='construct').length,2);assert.equal(p.outputProbe,undefined)
 p.disposeMode();const next=remount(false);next.playList([a]);await tick();assert.equal(outputEvents.filter(e=>e[0]==='construct').length,2);next.disposeMode()
})
test('pending manual diagnostic never blocks play, pause, resume, seek, next or reset',async()=>{
 let release;const gate=new Promise(r=>release=r)
 const {p,audio}=setup({outputContext:events=>class{constructor(){events.push(['construct']);this.sampleRate=44100}async close(){await gate;events.push(['close'])}}})
 const probe=measure(p);p.playList([a,b]);await tick();assert.equal(audio.paused,false)
 p.pause();assert.equal(audio.paused,true);await p.resume();assert.equal(audio.paused,false)
 p.select(1);await tick();assert.equal(audio.paused,false);assert.equal(p.current.id,'b');p.seek(10);assert.equal(p.position,10)
 release();assert.equal(await probe,null);p.reset();assert.equal(audio.paused,true);p.disposeMode()
})
test('manual output measurement is single-flight and discards a result interrupted by rapid resume/pause',async()=>{
 let finish;const gate=new Promise(r=>finish=r)
 const {p,outputEvents,remount}=setup({outputContext:events=>class{constructor(){events.push(['construct']);this.sampleRate=96000}async close(){await gate;events.push(['close'])}}})
 p.playList([a]);await tick();p.pause();assert.equal(canMeasureOutput(p.transportSnapshot()),true)
 const probe=measure(p);assert.equal(await measure(p),null)
 await p.resume();p.pause();assert.equal(canMeasureOutput(p.transportSnapshot()),true)
 p.disposeMode();const next=remount(false);assert.equal(await measure(next),null)
 assert.equal(outputEvents.filter(e=>e[0]==='construct').length,1)
 finish();assert.equal(await probe,null);assert.deepEqual(await measure(next),{sampleRate:96000});assert.equal(outputEvents.filter(e=>e[0]==='construct').length,2);next.disposeMode()
})
test('manual probe interrupted by a resume and pause on the same resource is discarded',async()=>{
 let finish;const gate=new Promise(r=>finish=r)
 const {p,outputEvents}=setup({outputContext:events=>class{constructor(){events.push(['construct']);this.sampleRate=48000}async close(){await gate}}})
 p.playList([a]);await tick();p.pause();const pending=measure(p);await p.resume();p.pause();finish();assert.equal(await pending,null);assert.equal(outputEvents.filter(e=>e[0]==='construct').length,1);p.disposeMode()
})
test('quality change during paused manual probe does not wait for it',async()=>{
 let finish;const gate=new Promise(r=>finish=r)
 const {p,audio,outputEvents}=setup({outputContext:events=>class{constructor(){events.push(['construct']);this.sampleRate=96000}async close(){await gate;events.push(['close'])}}})
 p.playList([a]);await tick();p.pause();const probe=measure(p);await p.setQuality('aac256');await p.resume();await tick();assert.equal(audio.paused,false);assert.equal(p.resource.quality,'aac256');assert.match(outputEvents.at(-1)[1],/aac256/);finish();assert.equal(await probe,null);p.disposeMode()
})
test('temporary resource replacement does not wait for pending manual probe',async()=>{
 let finish;const gate=new Promise(r=>finish=r)
 const {p,audio,fallbacks,outputEvents}=setup({temp:true,outputContext:events=>class{constructor(){events.push(['construct']);this.sampleRate=48000}async close(){await gate;events.push(['close'])}}})
 const probe=measure(p);p.playList([a]);await tick();assert.equal(fallbacks.length,1);fallbacks[0].fn('blob:temporary');await tick();assert.equal(audio.paused,false);assert.deepEqual(outputEvents.at(-1),['play','blob:temporary']);finish();assert.equal(await probe,null);p.disposeMode()
})
test('probe construction failure never blocks media and ordinary next does not retry',async()=>{
 const {p,outputEvents}=setup({outputContext:events=>class{constructor(){events.push(['construct']);throw Error('no Web Audio')}}})
 assert.equal(await measure(p),null);p.playList([a,b]);await tick();assert.equal(p.playing,true);assert.equal(outputEvents.filter(e=>e[0]==='construct').length,1)
 assert.equal(await measure(p),null);p.next();await tick();assert.equal(outputEvents.filter(e=>e[0]==='construct').length,1);assert.equal(p.current.id,'b');assert.equal(p.playing,true);p.disposeMode()
})
test('row, queue and reload preserve the same listening UUID, explicit new queue and completed replay create new UUIDs',async()=>{
 const storage=new Map(),one=setup({stored:storage});one.p.restoreSession();one.p.playList([a,b]);await tick();one.advance(20);one.p.pause();await tick()
 const first=one.requests.find(r=>r.path==='/play-events').body;assert.equal(first.segments[0].seconds,20)
 const saved=JSON.parse(storage.get('resonance.playback.v1'));assert.equal(saved.listening.id,first.session_id)
 one.p.playTrack([a]);await tick();assert.equal(one.audio.currentTime,20);assert.equal(one.p.queue.length,2);one.advance(15);one.p.playQueueItem(0);await tick();assert.equal(one.p.playing,false)
 assert.equal(one.requests.filter(r=>r.path==='/play-events').at(-1).body.session_id,first.session_id)
 one.listeners.pagehide();one.p.disposeMode()
 const two=setup({stored:storage});two.p.restoreSession();assert.equal(two.p.position,35);await two.p.resume();await tick();two.advance(10);two.p.pause();await tick();assert.equal(two.requests.filter(r=>r.path==='/play-events').at(-1).body.session_id,first.session_id)
 two.p.playList([a]);await tick();two.advance(15);two.p.pause();await tick();const restart=two.requests.filter(r=>r.path==='/play-events').at(-1).body.session_id;assert.notEqual(restart,first.session_id)
 await two.p.resume();two.advance(105);two.audio.ended=true;two.audio.dispatchEvent(new Event('ended'));await tick();assert.equal(playbackPersistence({getItem:k=>storage.get(k)}).load().listening,null)
 two.audio.ended=false;two.audio.paused=true;two.p.disposeMode();const three=setup({stored:storage});three.p.restoreSession();await three.p.resume();await tick();assert.equal(three.audio.currentTime,0);three.advance(15);three.p.pause();await tick();assert.notEqual(three.requests.filter(r=>r.path==='/play-events').at(-1).body.session_id,restart);three.p.disposeMode()
})

const shuffleRows=Array.from({length:6},(_,i)=>({...a,id:`shuffle-${i}`}))
test('split play starts sequentially or from a random first entry; shuffle visits each queue entry once and stops',async()=>{
 const {p,audio}=setup();p.restoreSession();const original=Math.random
 try{Math.random=()=>0;p.playList(shuffleRows,null,true)}finally{Math.random=original}
 await tick();assert.equal(p.shuffle,true);assert.notEqual(p.index,0);assert.deepEqual(p.queue.map(t=>t.id),shuffleRows.map(t=>t.id))
 const seen=[p.index];while(p.upNext.length){const expected=p.upNextIndices[0];p.next();await tick();assert.equal(p.index,expected);seen.push(p.index)}
 assert.equal(new Set(seen).size,shuffleRows.length);assert.equal(seen.length,shuffleRows.length)
 audio.ended=true;audio.dispatchEvent(new Event('ended'));await tick();assert.equal(p.index,seen.at(-1));assert.equal(p.playing,false)
 p.playList(shuffleRows,0,false);await tick();assert.equal(p.shuffle,false);assert.equal(p.index,0);assert.deepEqual(p.upNextIndices,[1,2,3,4,5]);p.disposeMode()
})
test('shuffle repeat-all creates another full permutation without repeating the boundary; repeat-one still loops current',async()=>{
 const {p,audio}=setup();p.playList(shuffleRows,null,true);await tick();p.cycleRepeat();assert.equal(p.repeat,'all')
 while(p.upNext.length){p.next();await tick()}
 const last=p.index,planned=p.shuffleCandidate();assert.notEqual(planned,last);assert.equal(p.shuffleCandidate(),planned)
 p.next();await tick();assert.equal(p.index,planned);const seen=[p.index]
 while(p.upNext.length){p.next();await tick();seen.push(p.index)}
 assert.equal(new Set(seen).size,shuffleRows.length)
 p.cycleRepeat();assert.equal(p.repeat,'one');const same=p.index;audio.ended=true;audio.dispatchEvent(new Event('ended'));await tick();assert.equal(p.index,same);assert.equal(p.position,0);p.disposeMode()
})
test('shuffle preserves previous/next order and queue entry identities across move, remove, add and reload',async()=>{
 const storage=new Map(),first=setup({stored:storage}),p=first.p;p.restoreSession();p.playList(shuffleRows,null,true);await tick()
 const start=p.current.id;p.next();await tick();const second=p.current.id;p.prev();await tick();assert.equal(p.current.id,start);p.next();await tick();assert.equal(p.current.id,second)
 const before=p.upNext.map(t=>t.id),move=p.upNextIndices[0];p.move(move,1);[before[0],before[1]]=[before[1],before[0]];assert.deepEqual(p.upNext.map(t=>t.id),before);assert.equal(p.current.id,second);assert.deepEqual(p.queueView.map(x=>x.i),p.shuffleOrder)
 const removed=p.upNextIndices[1],removedId=p.queue[removed].id;p.remove(removed);assert.deepEqual(p.upNext.map(t=>t.id),before.filter(id=>id!==removedId))
 p.add([{...a,id:'added'},{...a,id:'unavailable',available:0}]);assert.deepEqual(new Set(p.upNext.map(t=>t.id)),new Set([...before.filter(id=>id!==removedId),'added']))
 const savedOrder=[...p.shuffleOrder],savedCursor=p.shuffleCursor,pending=p.upNext.map(t=>t.id);first.listeners.pagehide();p.disposeMode()
 const restored=setup({stored:storage});restored.p.restoreSession();assert.deepEqual(restored.p.shuffleOrder,savedOrder);assert.equal(restored.p.shuffleCursor,savedCursor);assert.deepEqual(restored.p.upNext.map(t=>t.id),pending)
 restored.p.remove(restored.p.index);assert.equal(restored.p.index,-1);assert.deepEqual(restored.p.upNext.map(t=>t.id),pending);restored.p.next();await tick();assert.equal(restored.p.current.id,pending[0]);restored.p.disposeMode()
})
test('shuffle prefetch and manual Up Next selection use the actual planned entries, including duplicate IDs',async()=>{
 const {p,requests}=setup();p.playList([a,b,{...a}],null,true);await tick();await p.setQuality('aac256');await new Promise(r=>setTimeout(r,300))
 const planned=p.upNextIndices[0];assert.ok(requests.some(x=>x.body?.prefetch&&x.body.track_id===p.queue[planned].id));p.next();await tick();assert.equal(p.index,planned)
 assert.equal(p.upNext.length,1);const last=p.upNextIndices[0];p.select(last);await tick();assert.equal(p.index,last);assert.equal(p.upNext.length,0);assert.equal(new Set(p.shuffleOrder).size,3);p.disposeMode()
})
test('offline shuffle restores the surviving entries and does not replay visited entries after a download disappears',async()=>{
 const rows=shuffleRows.map(t=>({...t,available:1,download_quality:'aac256'})),storage=new Map(),one=setup({offline:true,stored:storage});one.p.restoreSession(rows);one.p.playList(rows,null,true);await tick();one.p.next();await tick();const current=one.p.current.id,remaining=one.p.upNext.map(t=>t.id),deleted=remaining[0];one.listeners.pagehide();one.p.disposeMode()
 const two=setup({offline:true,stored:storage});two.p.restoreSession(rows.filter(t=>t.id!==deleted));assert.equal(two.p.current.id,current);assert.deepEqual(two.p.upNext.map(t=>t.id),remaining.slice(1));two.p.next();await tick();assert.equal(two.p.current.id,remaining[1]);assert.deepEqual(two.requests,[]);two.p.disposeMode()
})

const bigRows=Array.from({length:1200},(_,i)=>({...a,id:`r-${i}`,title:`Track ${i}`,available:1}))
function randomSample({exclude,recent,limit}){
 const blocked=new Set(exclude),history=new Set(recent),eligible=bigRows.filter(t=>!blocked.has(t.id)),fresh=eligible.filter(t=>!history.has(t.id))
 return {total:bigRows.length,items:(fresh.length?fresh:eligible).slice(0,limit)}
}
test('rolling shuffle requests bounded batches, keeps real order and history, and restores the source',async()=>{
 const storage=new Map(),ctx=setup({stored:storage,randomTracks:async body=>randomSample(body)}),p=ctx.p;p.restoreSession()
 await p.startRandom({favorite:true,q:'a'});await tick();assert.equal(p.queue.length,100);assert.equal(p.upNextIndices.length,99);assert.equal(p.upNext.length,50);assert.equal(p.queueView.length,100)
 assert.deepEqual(ctx.requests.filter(r=>r.path==='/tracks/random').map(r=>r.body.limit),[100])
 const seen=[p.current.id];let max=0
 for(let i=0;i<250;i++){p.next();await tick();assert.ok(!seen.slice(-100).includes(p.current.id));seen.push(p.current.id);max=Math.max(max,p.queue.length);assert.ok(p.shuffleCursor<=100);assert.ok(p.upNextIndices.length<=100);assert.equal(new Set(p.upNextIndices.map(j=>p.queue[j].id)).size,p.upNextIndices.length)}
 assert.ok(max<=201);assert.ok(ctx.requests.filter(r=>r.path==='/tracks/random').length>=3);assert.ok(ctx.requests.filter(r=>r.path==='/tracks/random').every(r=>r.body.limit<=100&&r.body.recent.length<=100&&r.body.exclude.length<=21))
 const current=p.current.id,next=p.upNext[0].id;ctx.listeners.pagehide();p.disposeMode();const restored=setup({stored:storage,randomTracks:async body=>randomSample(body)});restored.p.restoreSession();assert.equal(restored.p.current.id,current);assert.deepEqual(restored.p.rollingSelection,{favorite:true,q:'a'});assert.equal(restored.p.upNext[0].id,next);restored.p.next();await tick();assert.equal(restored.p.current.id,next);restored.p.disposeMode()
})
test('rolling refill keeps pending order, retries after failure, and rejects stale responses after switching queues',async()=>{
 let resolver,calls=0;const ctx=setup({randomTracks:async body=>{calls++;if(calls===1)return randomSample(body);if(calls===2)throw new Error('network');return new Promise(resolve=>resolver=()=>resolve(randomSample(body)))}}),p=ctx.p
 await p.startRandom({source:'Qobuz'});await tick();for(let i=0;i<79;i++){p.next();await tick()}assert.equal(p.upNextIndices.length,20);assert.equal(calls,2)
 const next=p.upNext[0].id;p.next();await tick();assert.equal(p.current.id,next);assert.equal(calls,3);const pending=p.upNext.map(t=>t.id);p.add([{...a,id:'manual'}]);assert.deepEqual(p.upNext.map(t=>t.id),[...pending,'manual'])
 p.playList([a,b],0,false);resolver();await tick();assert.deepEqual(p.queue.map(t=>t.id),['a','b']);assert.equal(p.rollingSelection,null);p.disposeMode()
})
test('small shuffle keeps finite queue and original ordering, stale first request is discarded',async()=>{
 let release;const ctx=setup({randomTracks:body=>new Promise(resolve=>release=()=>resolve(randomSample(body)))}),p=ctx.p
 await p.startRandom({playlist:'3'},()=>true,shuffleRows);assert.deepEqual(p.queue.map(t=>t.id),shuffleRows.map(t=>t.id));assert.equal(p.rollingSelection,null);assert.deepEqual(ctx.requests.filter(r=>r.path==='/tracks/random'),[])
 const stale=p.startRandom({favorite:true});p.playList([a,b],0,false);release();await stale;assert.equal(p.current.id,'a');assert.equal(p.rollingSelection,null);p.disposeMode()
})
test('normal transitions and pagehide never rewrite the structural queue, quota failure preserves previous session',async()=>{
 let writes=0,fail=false;const storage=new Map(),ctx=setup({stored:storage,storageFailure:(key)=>{if(key==='resonance.playback.v1'){writes++;return fail}return false}}),p=ctx.p;p.restoreSession();p.playList(bigRows,0,false);await tick();assert.equal(writes,1)
 for(let i=0;i<10;i++){p.next();await tick()}p.cycleRepeat();ctx.listeners.pagehide();assert.equal(writes,1);const before=new Map(storage)
 fail=true;p.playList([a,b],0,false);await tick();assert.equal(writes,2);p.next();await tick();ctx.listeners.pagehide();assert.equal(writes,2);assert.equal(storage.get('resonance.playback.v1'),before.get('resonance.playback.v1'));assert.equal(storage.get('resonance.playback.position.v1'),before.get('resonance.playback.position.v1'));p.disposeMode()
 const restored=setup({stored:storage});restored.p.restoreSession();assert.equal(restored.p.current.id,'r-10');assert.equal(restored.p.repeat,'all');restored.p.disposeMode()
})

test('play next and append preserve existing sequential and shuffled order including multi-track additions and duplicates',async()=>{
 const extra=[{...a,id:'manual-1'},{...a,id:'manual-2'}],tail={...a,id:'tail'},missing={...a,id:'missing',available:0}
 for(const shuffle of [false,true]){
  const storage=new Map(),ctx=setup({stored:storage}),p=ctx.p;p.restoreSession();p.playList(shuffleRows,1,shuffle);await tick()
  const current=p.current.id,before=p.upNext.map(t=>t.id)
  p.add(extra,true);p.add([tail,missing]);assert.equal(p.current.id,current);assert.deepEqual(p.upNext.map(t=>t.id),[...extra.map(t=>t.id),...before,tail.id]);assert.deepEqual(p.queueView.filter(x=>x.position>p.queuePosition).map(x=>x.song.id),p.upNext.map(t=>t.id))
  const order=p.upNext.map(t=>t.id);p.add([extra[0]],true);assert.deepEqual(p.upNext.map(t=>t.id),[extra[0].id,...order]);p.add([missing],true);assert.deepEqual(p.upNext.map(t=>t.id),[extra[0].id,...order])
  ctx.listeners.pagehide();p.disposeMode();const restored=setup({stored:storage});restored.p.restoreSession();assert.equal(restored.p.current.id,current);assert.deepEqual(restored.p.upNext.map(t=>t.id),[extra[0].id,...order]);restored.p.next();await tick();assert.equal(restored.p.current.id,extra[0].id);restored.p.disposeMode()
 }
 const {p}=setup();p.add([a,b]);p.add(extra,true);assert.equal(p.index,-1);assert.deepEqual(p.upNext.map(t=>t.id),[...extra.map(t=>t.id),a.id,b.id]);p.next();await tick();assert.equal(p.current.id,extra[0].id);p.disposeMode()
})

test('rolling shuffle manual next and tail survive a pending refill and are not reshuffled',async()=>{
 let calls=0,finish;const storage=new Map(),ctx=setup({stored:storage,randomTracks:body=>++calls===1?Promise.resolve(randomSample(body)):new Promise(r=>finish=()=>r(randomSample(body)))}),p=ctx.p;p.restoreSession();await p.startRandom({favorite:true});await tick()
 for(let i=0;i<79;i++){p.next();await tick()}
 assert.equal(calls,2);assert.equal(p.upNextIndices.length,20)
 const before=p.upNext.map(t=>t.id),head={...a,id:'manual-head'},tail={...a,id:'manual-tail'}
 p.add([head],true);p.add([tail]);assert.deepEqual(p.upNext.map(t=>t.id),[head.id,...before,tail.id]);finish();await tick();assert.equal(p.upNextIndices.length,100)
 assert.deepEqual(p.upNext.slice(0,22).map(t=>t.id),[head.id,...before,tail.id]);assert.equal(new Set(p.upNextIndices.map(i=>p.queue[i].id)).size,100)
 p.next();await tick();assert.equal(p.current.id,head.id);ctx.listeners.pagehide();p.disposeMode();const restored=setup({stored:storage,randomTracks:async body=>randomSample(body)});restored.p.restoreSession();assert.equal(restored.p.current.id,head.id);assert.deepEqual(restored.p.upNext.slice(0,21).map(t=>t.id),[...before,tail.id]);restored.p.disposeMode()
})

// Real store events feed the Signal Path without changing playback actions.
test('Signal Path follows actual media events, output probing and resource failures',async()=>{
 const {p,audio,gates}=setup({outputContext:()=>class{sampleRate=44100;async close(){}}})
 let probe=null;const nodes=()=>describeSignalPath({track:p.current,resource:p.resource,player:p,isCurrent:true,offline:false,probe})
 p.playList([a]);await tick();assert.equal(nodes()[3].detail,'Playing');assert.equal(nodes()[4].detail,'');assert.equal(await measure(p),null)
 p.pause();probe=await measure(p);assert.equal(nodes()[4].detail,'首选 44.1 kHz');await p.resume()
 audio.readyState=2;audio.dispatchEvent(new Event('waiting'));assert.equal(nodes()[3].detail,'Buffering')
 audio.readyState=4;audio.dispatchEvent(new Event('canplay'));assert.equal(nodes()[3].detail,'Buffering')
 audio.dispatchEvent(new Event('playing'));assert.equal(nodes()[3].detail,'Playing')
 p.pause();assert.equal(nodes()[3].detail,'Paused');await p.setQuality('aac256');assert.equal(nodes()[3].detail,'Paused')
 await p.resume();audio.ended=true;audio.paused=true;audio.dispatchEvent(new Event('ended'));assert.equal(nodes()[3].detail,'Finished')
 audio.ended=false;audio.dispatchEvent(new Event('error'));assert.equal(nodes()[3].detail,'Playback Error');assert.equal(nodes()[3].tone,'error')
 let reject;gates.set('a:aac128',new Promise((_,r)=>reject=r));const change=p.setQuality('aac128');reject(new Error('请安装 FFmpeg 和 FFprobe 后再使用转码音质'));await change
 assert.equal(nodes()[1].title,'转码不可用，可使用 Original');assert.equal(nodes()[1].tone,'error');assert.equal(nodes()[3].title,'Idle')
 p.reset();assert.equal(p.resourceError,null);p.disposeMode()
})
test('fade is disabled by default, preference survives mount, and manual transitions cancel stale work',async()=>{
 const storage=new Map(),{p,audio}=setup({stored:storage});p.setVolume(.6);assert.equal(p.fadeEnabled,false);p.playList([a,b]);await tick();assert.equal(audio.volume,.6);p.setFadeEnabled(true);assert.equal(storage.get('resonance.playbackFade'),'true')
 const pause=p.pause();assert.equal(audio.paused,false);await p.resume();await pause;await new Promise(r=>setTimeout(r,FADE_MS.resume+80));assert.equal(audio.paused,false);assert.equal(audio.volume,.6)
 const next=p.next();await next;await new Promise(r=>setTimeout(r,FADE_MS.switchIn+80));assert.equal(p.current.id,'b');assert.equal(audio.volume,.6)
 const pending=p.pause();p.reset();await pending;await new Promise(r=>setTimeout(r,FADE_MS.pause+80));assert.equal(audio.paused,true);assert.equal(audio.volume,.6);assert.equal(p.current,null)
 const restored=setup({stored:storage});assert.equal(restored.p.fadeEnabled,true);restored.p.setFadeEnabled(false);assert.equal(storage.get('resonance.playbackFade'),'false');restored.p.reset()
})
test('quick skips create no listening event; resumed subthreshold session qualifies at fifteen seconds',async()=>{
 const {p,requests,advance}=setup();p.playList([a,b]);await tick();advance(8);p.pause();await tick();assert.equal(requests.filter(x=>x.path==='/play-events').length,0);await p.resume();advance(7);await tick();assert.equal(requests.filter(x=>x.path==='/play-events').length,1);assert.equal(requests.find(x=>x.path==='/play-events').body.segments.reduce((n,s)=>n+s.seconds,0),15);p.next();await tick();advance(4);p.reset();await tick();assert.equal(requests.filter(x=>x.path==='/play-events').length,1)
})
test('subthreshold session buffer restores across page reload without sending a premature record',async()=>{
 const storage=new Map();const one=setup({stored:storage});one.p.restoreSession();one.p.playList([a]);await tick();one.advance(8);one.listeners.pagehide();assert.equal(one.requests.filter(r=>r.path==='/play-events').length,0);one.p.disposeMode()
 const two=setup({stored:storage});two.p.restoreSession();await two.p.resume();await tick();two.advance(7);await tick();const event=two.requests.find(r=>r.path==='/play-events')?.body;assert.ok(event);assert.equal(event.segments.reduce((n,s)=>n+s.seconds,0),15);two.p.disposeMode()
})

// The engine must not deliver a device enumeration from a disposed mode.
test('pending browser output detection cannot overwrite the next mode projection',async()=>{
 const ctx=setup({offline:true}),{p,devices}=ctx
 let release;devices.enumerateDevices=()=>new Promise(r=>release=r)
 const old=p.readOutput();assert.equal(typeof release,'function');p.disposeMode()
 devices.enumerateDevices=async()=>[{kind:'audiooutput',deviceId:'default',label:'New output'}]
 const next=ctx.remount(false);assert.equal((await next.readOutput()).output,'New output')
 release([{kind:'audiooutput',deviceId:'default',label:'Old output'}]);assert.equal(await old,null);assert.equal(next.browser.output,undefined);assert.equal((await next.readOutput()).output,'New output');next.disposeMode()
})


test('browser observation supplies actual media position, monotonic time and playback rate',async()=>{
 const {p,audio,requests,advance}=setup({withoutFeature:true});p.playList([a]);await tick();audio.playbackRate=2;advance(8,16);await tick();
 const event=requests.find(r=>r.path==='/play-events')?.body;assert.ok(event);assert.equal(event.segments.reduce((n,s)=>n+s.seconds,0),16);assert.ok(Math.abs(event.segments[0].end-event.segments[0].start-8)<.01);p.disposeMode()
})

test('manual next at end reports the boundary without a fade or interruption; automatic end stays quiet',async()=>{
 const {p,audio,outputEvents,notices}=setup();p.playList([a]);await tick();p.setFadeEnabled(true);const count=outputEvents.length,volume=audio.volume;
 assert.equal(p.next(),false);assert.deepEqual(notices,['没有下一首曲目']);assert.equal(p.error,'');assert.equal(audio.paused,false);assert.equal(audio.volume,volume);assert.equal(outputEvents.length,count);assert.equal(p.current.id,'a');
 p.error='';p.next(true);assert.equal(p.error,'');assert.equal(notices.length,1);assert.equal(p.playing,false);p.disposeMode()
})


test('browser boundary notices preserve playback and suppress false queue success',async()=>{
 const {p,audio,notices}=setup();p.playList([a,b]);await tick();const before=p.queue.slice()
 assert.equal(p.prev(),false);assert.equal(notices.at(-1),'已经是第一首');assert.equal(audio.paused,false)
 assert.equal(p.add([{...a,available:0}]),false);assert.equal(notices.at(-1),'没有可加入队列的曲目')
 assert.equal(p.playTrack([{...b,available:0}]),false);assert.equal(notices.at(-1),'曲目不可用')
 for(const action of [()=>p.remove(99),()=>p.move(0,-1),()=>p.playQueueItem(0,'other'),()=>p.remove(1,'other')]){assert.equal(action(),false);assert.equal(notices.at(-1),'队列已变化，请重试')}
 assert.deepEqual(p.queue,before);assert.equal(p.current.id,'a');assert.equal(p.playing,true)
 p.seek(1);const count=notices.length;p.prev();assert.equal(p.position,0);assert.equal(notices.length,count)
 p.add([{...b,available:0},a]);assert.equal(p.queue.length,3);p.reset()
})
test('browser preparation rejects drag inputs without repeat notifications and notifies once on commit',async()=>{
 const {p,gates,notices}=setup();await p.setQuality('aac256');let finish;gates.set('a:aac256',new Promise(r=>finish=r));p.playList([a]);
 assert.equal(p.seek(20),false);assert.equal(p.seek(30),false);assert.deepEqual(notices,[])
 assert.equal(p.seekCommit(true),false);assert.deepEqual(notices,['音源准备中，请稍后调整播放进度']);assert.equal(p.position,0)
 finish();await tick();p.seek(40);p.seekCommit();assert.equal(p.position,40);assert.equal(notices.length,1);p.reset()
})
test('Original success has no prepare or HEAD; actual media failure verifies the resource once',async()=>{
 const {p,audio,gates,requests}=setup();p.playTrack([a]);await tick();assert.equal(p.playing,true);assert.equal(requests.filter(x=>x.path==='/stream/prepare'||x.method==='HEAD').length,0)
 let reject;gates.set('/stream/a:HEAD',new Promise((_,r)=>reject=r));audio.dispatchEvent(new Event('error'));audio.dispatchEvent(new Event('error'));await tick();assert.equal(requests.filter(x=>x.method==='HEAD').length,1);reject(Object.assign(Error('Track not found'),{status:404}));await tick();assert.equal(p.error,'曲目不可用');assert.equal(p.resourceError.code,'resource_unavailable');assert.equal(requests.filter(x=>x.path==='/stream/prepare').length,0);p.disposeMode()
})
test('Original late availability failure cannot poison the next track or change an actual playback success',async()=>{
 const {p,audio,gates,requests}=setup();p.playTrack([a,b]);await tick();let reject;gates.set('/stream/a:HEAD',new Promise((_,r)=>reject=r));audio.dispatchEvent(new Event('error'));await tick();p.next();await tick();reject(Object.assign(Error('Track not found'),{status:404}));await tick();assert.equal(p.current.id,'b');assert.equal(p.playing,true);assert.equal(p.error,'');assert.equal(p.resourceError,null);assert.equal(requests.filter(x=>x.path==='/stream/prepare').length,0);p.disposeMode()
})
test('transcode initial prepare 404 retains resource-unavailable feedback without an extra request',async()=>{
 const {p,gates,requests}=setup();await p.setQuality('aac256');let reject;gates.set('a:aac256',new Promise((_,r)=>reject=r));p.playTrack([a]);await tick();reject(Object.assign(Error('Track not found'),{status:404}));await tick();assert.equal(p.error,'曲目不可用');assert.equal(p.resourceError.code,'resource_unavailable');assert.equal(requests.filter(x=>x.path==='/stream/prepare'&&x.body?.track_id==='a').length,1);assert.equal(requests.filter(x=>x.method==='HEAD').length,0);p.disposeMode()
})


test('Original recovery ignores late missing-file response and permission refusal does not probe',async()=>{
 const {p,audio,gates,requests}=setup();p.playTrack([a]);await tick();let reject;gates.set('/stream/a:HEAD',new Promise((_,r)=>reject=r));audio.dispatchEvent(new Event('error'));await tick();assert.equal(requests.filter(x=>x.method==='HEAD').length,1);await p.resume();reject(Object.assign(Error('Not found'),{status:404}));await tick();assert.equal(p.playing,true);assert.equal(p.error,'');assert.equal(p.resourceError,null)
 p.pause();audio.play=()=>Promise.reject(Object.assign(Error('Denied'),{name:'NotAllowedError'}));await p.resume();assert.match(p.error,/播放未开始/);await tick();assert.equal(requests.filter(x=>x.method==='HEAD').length,1);p.error='';await p.resume();assert.match(p.error,/播放未开始/);p.disposeMode()
})

test('library allowlist removes current and deleted library queue entries from persistence',async()=>{
 const {p,storage,audio}=setup();p.restoreSession();p.playList([a,b]);await tick();assert.equal(audio.paused,false);p.retainEnabledLibraries(['B']);assert.deepEqual(p.queue.map(t=>t.id),['b']);assert.equal(p.current,null);assert.equal(p.playing,false);assert.equal(audio.paused,true);assert.equal(audio.src,'');const reloaded=setup({stored:storage});reloaded.p.restoreSession();assert.deepEqual(reloaded.p.queue.map(t=>t.id),['b']);p.reset();reloaded.p.reset()
})

 test('all Online queue entrances obey latest enabled libraries, including late random results',async()=>{
 let release;const {p}=setup({randomTracks:()=>new Promise(r=>release=r)});p.restoreSession();p.retainEnabledLibraries(['A','B']);p.playList([a]);await tick()
 const request=p.startRandom({});p.retainEnabledLibraries(['A']);release({items:[b],total:1});await request;assert.deepEqual(p.queue.map(t=>t.id),['a'])
 p.add([b]);assert.deepEqual(p.queue.map(t=>t.id),['a']);p.playList([b]);assert.deepEqual(p.queue.map(t=>t.id),['a']);p.playTrack([b]);assert.deepEqual(p.queue.map(t=>t.id),['a'])
 p.retainEnabledLibraries([]);p.add([a,b]);assert.deepEqual(p.queue,[]);p.retainEnabledLibraries(['B']);p.playList([a,b],1);assert.equal(p.current.id,'b');assert.deepEqual(p.queue.map(t=>t.id),['b']);p.disposeMode()
 })

 test('same allowlist does not cancel a valid random request; disable invalidates pending refill',async()=>{
 let release,calls=0;const {p}=setup({randomTracks:()=>{calls++;return new Promise(r=>release=r)}});p.restoreSession();p.retainEnabledLibraries(['A','B']);const first=p.startRandom({});p.retainEnabledLibraries(['B','A']);release({items:bigRows.slice(0,100),total:200});await first;assert.equal(p.queue.length,100)
 for(let i=0;i<79;i++){p.next();await tick()}assert.equal(calls,2);const old=release;p.retainEnabledLibraries(['A']);old({items:[b],total:101});await tick();assert.ok(p.queue.every(t=>t.library_id==='A'));assert.equal(p.upNextIndices.length,20)
 const refill=p.refillRandom();await tick();release({items:[b,{...a,id:'fresh'}],total:101});await refill;assert.ok(p.queue.some(t=>t.id==='fresh'));assert.ok(!p.queue.some(t=>t.id==='b'));p.disposeMode()
 })
 test('known allowlist filters persisted Online queue before restore and leaves Offline independent',async()=>{
 const storage=new Map(),online=setup({stored:storage});online.p.restoreSession();online.p.playList([a,b],1);await tick();online.p.disposeMode()
 const restored=setup({stored:storage});restored.p.retainEnabledLibraries(['A']);restored.p.restoreSession();assert.deepEqual(restored.p.queue.map(t=>t.id),['a']);assert.equal(restored.p.current,null);restored.p.disposeMode()
 const local=setup({offline:true});local.p.retainEnabledLibraries([]);local.p.restoreSession([la,lb]);local.p.playList([la,lb]);await tick();assert.deepEqual(local.p.queue.map(t=>t.id),['a','b']);assert.equal(local.p.current.id,'a');assert.deepEqual(local.requests,[]);local.p.disposeMode()
 })


// Run the normal save path through real Vue/Pinia when the frontend dependencies
// are installed. Only HTTP, the media element and browser storage are simulated.
test('real Vue/Pinia: library save and refresh stop the currently playing disabled library',async t=>{
 const require=createRequire(new URL('../../../frontend/package.json',import.meta.url))
 let vue,piniaModule
 try{vue=require('vue');piniaModule=require('pinia')}catch(e){if(e.code==='MODULE_NOT_FOUND'){t.skip('install frontend dependencies with npm ci to run the Vue/Pinia integration');return}throw e}
 const {createPinia,setActivePinia,disposePinia,defineStore}=piniaModule,{watch,ref,reactive,readonly}=vue
 const pinia=createPinia();setActivePinia(pinia)
 const {p:browser,audio,storage}=setup({framework:{defineStore,watch}})
 let libraries=[{id:'A',enabled:true},{id:'B',enabled:true}]
 const api=async(path,method,body)=>{
  if(path==='/settings'&&method==='PATCH'){libraries=body.libraries;return {libraries,new_library_ids:[]}}
  if(path==='/stats')return {libraries:libraries.filter(x=>x.enabled)}
  if(path==='/playlists')return []
  if(path==='/collection')return {favorites:[],album_favorites:[],counts:{}}
  throw Error('Unexpected API '+path)
 }
 const make=async(path,args,expression)=>new Function(...Object.keys(args),(await loadSource(path))+'\nreturn '+expression)(...Object.values(args))
 const useLibrary=await make('features/library/library.js',{defineStore,api},'useLibrary'),l=useLibrary(pinia)
 const contract=await make('features/playback/playback-contract.js',{readonly},'{createPlaybackContract,playbackStateFields,playbackCommands}')
 const controller=await make('features/playback/browser-controller.js',{createPlaybackContract:contract.createPlaybackContract,useBrowserPlayer:()=>browser},'createBrowserController')
 const player=await make('features/playback/player.js',{reactive,readonly,...contract},'createPlayer')
 const p=player({browser:controller(pinia,false)},null)
 class EventSource{addEventListener(){}close(){}}
 const create=await make('app/session/app-session.js',{watch,EventSource,api,window:{removeEventListener(){}},setTimeout,clearTimeout},'createOnlineSession')
 const session=create({p,l,auth:ref(false),mustChange:ref(false),signal:new AbortController().signal,clearLibrarySession(){}})
 try{
  await session.accept({authenticated:true});assert.deepEqual([...browser.enabledLibraries],['A','B'])
  await p.playList([a,b],1);await tick();assert.equal(browser.playing,true);assert.equal(audio.paused,false);assert.equal(browser.current.id,'b')
  await l.saveLibraries([{id:'A',enabled:true},{id:'B',enabled:false}]);assert.deepEqual([...browser.enabledLibraries],['A']);assert.deepEqual(browser.queue.map(t=>t.id),['a']);assert.equal(browser.current,null);assert.equal(browser.playing,false);assert.equal(audio.paused,true);assert.equal(audio.src,'')
  assert.deepEqual(JSON.parse(storage.get('resonance.playback.v1')).queue.map(t=>t.id),['a'])
  await p.playList([a]);await tick();assert.equal(browser.playing,true)
  libraries=[{id:'A',enabled:false},{id:'B',enabled:true}];await l.refresh();assert.deepEqual([...browser.enabledLibraries],['B']);assert.equal(browser.queue.length,0);assert.equal(audio.paused,true);assert.equal(audio.src,'')
 }finally{session.dispose();p.disposeMode();disposePinia(pinia)}
})
