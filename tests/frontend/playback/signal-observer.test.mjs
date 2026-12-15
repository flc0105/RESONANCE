import test from 'node:test'
import assert from 'node:assert/strict'
import {pollSignal} from '../../../frontend/src/features/playback/signal-observer.js'
const tick=()=>new Promise(r=>setImmediate(r))
test('Native observer samples immediately, waits one second after completion, never overlaps and aborts on exit',async()=>{
 const abort=new AbortController(),requests=[],timers=new Map(),values=[];let seq=0
 const refresh=pollSignal(signal=>new Promise(resolve=>requests.push({signal,resolve})),value=>values.push(value),abort.signal,{schedule:(fn,ms)=>{assert.equal(ms,1000);const id=++seq;timers.set(id,fn);return id},cancel:id=>timers.delete(id)})
 assert.equal(requests.length,1);assert.equal(timers.size,0);await refresh();assert.equal(requests.length,1)
 requests[0].resolve('full');await tick();assert.deepEqual(values,['full']);assert.equal(timers.size,1)
 void [...timers.values()][0]();assert.equal(requests.length,2);assert.equal(timers.size,0);await refresh();assert.equal(requests.length,2)
 requests[1].resolve(null);await tick();assert.deepEqual(values,['full',null]);assert.equal(timers.size,1)
 void refresh();assert.equal(requests.length,3);assert.equal(timers.size,0);abort.abort();assert.equal(requests[2].signal.aborted,true);requests[2].resolve('late');await tick();assert.deepEqual(values,['full',null]);assert.equal(timers.size,0);await refresh();assert.equal(requests.length,3)
})

import {readFileSync} from 'node:fs'
const page=readFileSync(new URL('../../../frontend/src/features/playback/PlaybackView.vue',import.meta.url),'utf8')
const body=page.slice(page.indexOf('const signalPending=ref(false)'),page.indexOf('const signalIcons='))
function pageFixture(){
 const devices=new EventTarget(),deviceReads=[],codecReads=[],probes=[],watches=[],unmounted=[]
 const p={playbackTarget:'browser',lifecycle:'ready',playing:false,output:{refreshDisabled:false},transportSnapshot:()=>({paused:!p.output.refreshDisabled}),observeSignalPath:()=>new Promise(resolve=>deviceReads.push(resolve))}
 const mode={value:'signal'},isCurrent={value:true}
 const fixture=new Function('ref','computed','p','mode','t','isCurrent','offline','api','navigator','document','onMounted','onUnmounted','watch','pollSignal','signalPath','canMeasureOutput','measureOutput',body+'\nreturn {signalState,signalPending,startSignalSnapshot,clearSignalSnapshot,refreshSignal}')(value=>({value}),fn=>({get value(){return fn()}}),p,mode,{value:{}},isCurrent,false,()=>new Promise(resolve=>codecReads.push(resolve)),{mediaDevices:devices},new EventTarget(),()=>{},fn=>unmounted.push(fn),(...args)=>watches.push(args),pollSignal,()=>({}),s=>s.paused,()=>new Promise(resolve=>probes.push(resolve)))
 return {...fixture,p,devices,deviceReads,codecReads,probes,watches,unmounted}
}
test('Web page owns its probe result and device listener; no auto measure on entry, playback or device change',async()=>{
 const f=pageFixture();f.startSignalSnapshot(false)
 assert.equal(f.probes.length,0);assert.equal(f.codecReads.length,1);assert.equal(f.deviceReads.length,1)
 f.codecReads[0]({codecs:{FLAC:true}});f.deviceReads[0]({output:'DAC'});await tick()
 f.p.output.refreshDisabled=true;await f.refreshSignal();assert.equal(f.probes.length,0)
 f.p.output.refreshDisabled=false;const pending=f.refreshSignal();assert.equal(f.probes.length,1);f.probes[0]({sampleRate:96000});await pending;assert.equal(f.signalState.value.probe.sampleRate,96000)
 f.devices.dispatchEvent(new Event('devicechange'));assert.equal(f.signalState.value.probe,null);assert.equal(f.probes.length,1)
 f.deviceReads.at(-1)({output:'Headphones'});await tick();assert.equal(f.signalState.value.snapshot.output,'Headphones')
 const late=f.refreshSignal();assert.equal(f.probes.length,2);f.clearSignalSnapshot();const count=f.deviceReads.length;f.devices.dispatchEvent(new Event('devicechange'));assert.equal(f.deviceReads.length,count)
 f.startSignalSnapshot(false);assert.deepEqual(f.signalState.value,{});assert.equal(f.signalPending.value,true);await f.refreshSignal();assert.equal(f.probes.length,2);f.probes[1]({sampleRate:44100});await late;assert.equal(f.signalState.value.probe,undefined)
 f.clearSignalSnapshot();assert.equal(f.codecReads.length,2)
})
test('Web device change during a manual measurement discards the old preference',async()=>{
 const f=pageFixture();f.startSignalSnapshot(false);f.codecReads[0]({codecs:{FLAC:true}});f.deviceReads[0]({output:'Old'});await tick()
 const pending=f.refreshSignal();f.devices.dispatchEvent(new Event('devicechange'));f.probes[0]({sampleRate:96000});await pending;assert.equal(f.signalState.value.probe,null)
 f.deviceReads[1]({output:'New'});await tick();assert.equal(f.signalState.value.snapshot.output,'New');f.clearSignalSnapshot()
})

test('Web unsuccessful manual measurement is local feedback and retryable',async()=>{
 const f=pageFixture();f.startSignalSnapshot(false);f.codecReads[0]({codecs:{FLAC:true}});f.deviceReads[0]({output:'DAC'});await tick()
 const first=f.refreshSignal();f.probes[0](null);await first;assert.equal(f.signalState.value.probeFailed,true);assert.equal(f.signalState.value.probe,null)
 const second=f.refreshSignal();assert.equal(f.signalState.value.probeFailed,false);f.probes[1]({sampleRate:44100});await second;assert.equal(f.signalState.value.probe.sampleRate,44100);f.clearSignalSnapshot();assert.deepEqual(f.signalState.value,{})
})

test('Native page retains stale observation on failed refresh and replaces it with current partial facts',async()=>{
 const f=pageFixture();f.p.playbackTarget='native';f.p.playing=true;f.startSignalSnapshot(true)
 const full={runtime:{source:{samplerate:44100},output:{samplerate:44100}}};f.deviceReads[0](full);await tick()
 assert.equal(f.signalState.value.snapshot,full);assert.equal(f.signalState.value.stale,false)
 await f.refreshSignal();f.deviceReads[1](null);await tick();assert.equal(f.signalState.value.snapshot,full);assert.equal(f.signalState.value.stale,true)
 const partial={runtime:{hardware:{name:'DAC'}}};await f.refreshSignal();f.deviceReads[2](partial);await tick();assert.equal(f.signalState.value.snapshot,partial);assert.equal(f.signalState.value.stale,false)
 f.p.playing=false;await f.refreshSignal();await tick();assert.equal(f.signalState.value.snapshot,null);assert.equal(f.signalState.value.stale,false);assert.equal(f.deviceReads.length,3);f.clearSignalSnapshot()
})
