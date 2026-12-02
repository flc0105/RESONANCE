import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {probeOutput,observeOutput,describeBrowser,describeOutput} from '../frontend/src/audio-diagnostics.js'

function fixture(rates=[96000,44100,48000]){
 const env=new EventTarget(),devices=new EventTarget(),created=[]
 env.navigator={mediaDevices:devices}
 env.AudioContext=class{
  constructor(...args){assert.equal(args.length,0);this.sampleRate=rates[created.length];this.destination={maxChannelCount:2};this.baseLatency=256/this.sampleRate;this.outputLatency=0;this.closed=false;created.push(this)}
  async close(){this.closed=true}
  createMediaElementSource(){assert.fail('must not connect the player')}
  resume(){assert.fail('must not start a probe stream')}
 }
 return {env,devices,created}
}
const tick=()=>new Promise(r=>setTimeout(r,0))
test('default device probe reads native preferences and releases its context',async()=>{
 const {env,created}=fixture();const a=await probeOutput(env),b=await probeOutput(env)
 assert.deepEqual(a,{sampleRate:96000,maxChannels:2,baseLatency:256/96000,outputLatency:null})
 assert.equal(b.sampleRate,44100);assert.ok(created.every(c=>c.closed))
 assert.match(describeOutput(b,88200,false),/44.1 kHz.*最大 2 ch.*基础延迟 5.80 ms.*可能重采样/)
 assert.doesNotMatch(describeOutput(b,44100,true),/可能重采样|输出延迟 0/)
 assert.doesNotMatch(describeOutput(b,undefined,false),/可能重采样/)
})
test('unsupported and failing Web Audio remain unknown; WebKit fallback works',async()=>{
 assert.equal(await probeOutput({}),null)
 assert.equal(await probeOutput({AudioContext:class{constructor(){throw Error('unavailable')}}}),null)
 let closed=false
 const result=await probeOutput({webkitAudioContext:class{sampleRate=48000;destination={maxChannelCount:0};baseLatency=NaN;outputLatency=.01;async close(){closed=true}}})
 assert.deepEqual(result,{sampleRate:48000,maxChannels:null,baseLatency:null,outputLatency:.01});assert.ok(closed)
 assert.match(describeOutput(result,48000,true),/输出延迟 10.00 ms/)
 assert.match(describeOutput(null,88200,false),/设备首选采样率未知/)
})
test('opening, focus, device change and manual refresh cannot probe while playing or loading',async()=>{
 const {env,devices,created}=fixture();const received=[];let safe=false
 const observer=observeOutput(x=>received.push(x?.sampleRate??null),()=>safe,env)
 await observer.refresh();env.dispatchEvent(new Event('focus'));devices.dispatchEvent(new Event('devicechange'));await observer.refresh(true);await tick()
 assert.equal(created.length,0);assert.ok(received.every(x=>x===null))
 safe=true;await observer.refresh();assert.equal(created.length,1);assert.equal(received.at(-1),96000)
 safe=false;await observer.refresh(true);assert.equal(created.length,1);assert.equal(received.at(-1),96000)
 safe=true;await observer.refresh();assert.equal(created.length,2);assert.equal(received.at(-1),44100)
 observer.dispose()
})
test('device preferences survive leaving Signal Path and switching tracks; device change invalidates even while closed',async()=>{
 const {env,devices,created}=fixture();const received=[];let safe=true
 const open=()=>observeOutput(x=>received.push(x?.sampleRate??null),()=>safe,env)
 let observer=open();await observer.refresh();observer.dispose()
 safe=false;observer=open();await observer.refresh();env.dispatchEvent(new Event('focus'));await tick();assert.equal(created.length,1);assert.equal(received.at(-1),96000)
 observer.dispose();devices.dispatchEvent(new Event('devicechange'));observer=open();await observer.refresh();assert.equal(received.at(-1),null);assert.equal(created.length,1)
 safe=true;await observer.refresh();assert.equal(received.at(-1),44100);assert.equal(created.length,2)
 devices.dispatchEvent(new Event('devicechange'));await tick();assert.equal(received.at(-1),48000);assert.equal(created.length,3)
 observer.dispose();devices.dispatchEvent(new Event('devicechange'));env.dispatchEvent(new Event('focus'));await observer.refresh();assert.equal(created.length,3)
})
test('focus refreshes device preferences when idle and defers refresh during playback',async()=>{
 const {env,created}=fixture();let safe=true;const received=[]
 const observer=observeOutput(x=>received.push(x?.sampleRate??null),()=>safe,env)
 await observer.refresh();env.dispatchEvent(new Event('focus'));await tick();assert.equal(created.length,2);assert.equal(received.at(-1),44100)
 safe=false;env.dispatchEvent(new Event('focus'));await tick();assert.equal(created.length,2);assert.equal(received.at(-1),44100)
 safe=true;await observer.refresh();assert.equal(created.length,3);assert.equal(received.at(-1),48000);observer.dispose()
})
test('in-flight probes are shared, stale device results are discarded and disposed views stay silent',async()=>{
 let finish;const gate=new Promise(r=>finish=r);let count=0
 const env=new EventTarget(),devices=new EventTarget();env.navigator={mediaDevices:devices}
 env.AudioContext=class{constructor(){this.sampleRate=++count*44100}close(){return count===1?gate:Promise.resolve()}}
 const received=[];const observer=observeOutput(x=>received.push(x?.sampleRate??null),()=>true,env)
 const first=observer.refresh();const second=observer.refresh(true);assert.equal(count,1)
 devices.dispatchEvent(new Event('devicechange'));finish();await Promise.all([first,second]);await tick();assert.equal(count,2);assert.deepEqual(received,[88200])
 observer.dispose();await observer.refresh(true);assert.deepEqual(received,[88200]);assert.equal(count,2)
})
test('unsupported probe is cached, and playback never starts a second context when the device changes mid-probe',async()=>{
 let finish,count=0,safe=true;const gate=new Promise(r=>finish=r);const env=new EventTarget(),devices=new EventTarget();env.navigator={mediaDevices:devices}
 env.AudioContext=class{constructor(){count++;this.sampleRate=48000}close(){return gate}}
 const results=[];const observer=observeOutput(x=>results.push(x),()=>safe,env)
 const pending=observer.refresh();safe=false;devices.dispatchEvent(new Event('devicechange'));finish();await pending;await tick();assert.equal(count,1);assert.equal(results.at(-1),null)
 safe=true;await observer.refresh();assert.equal(count,2);assert.equal(results.at(-1).sampleRate,48000);observer.dispose()
 let attempts=0;const unavailable={AudioContext:class{constructor(){attempts++;throw Error('no device')}}};const other=observeOutput(x=>assert.equal(x,null),()=>true,unavailable)
 await other.refresh();await other.refresh();assert.equal(attempts,1);await other.refresh(true);assert.equal(attempts,2);other.dispose()
})
test('browser display reports media readiness without format prediction',()=>{
 assert.match(describeBrowser({support:'probably',ready:4},true),/^正在播放$/)
 assert.match(describeBrowser({support:'probably',ready:4},false),/可播放数据已就绪/)
 assert.match(describeBrowser({support:'maybe',ready:1},false),/^元数据已就绪$/)
 assert.match(describeBrowser({support:'',ready:0},false),/^等待媒体数据$/)
 assert.match(describeBrowser({support:'probably',ready:2},true),/当前媒体数据已就绪/)
})
test('Signal Path reuses current player data and refresh button, not inspected track playback',()=>{
 const view=readFileSync(new URL('../frontend/src/views/PlaybackView.vue',import.meta.url),'utf8')
 assert.match(view,/if\(view!==\x27signal\x27\|\|!current\)return/)
 assert.match(view,/onCleanup\(\(\)=>\{observer.dispose\(\)/)
 assert.match(view,/@click="refreshOutput\(\)"/)
 assert.match(view,/observeOutput\(result=>\{outputProbe.value=result\},\(\)=>p.canProbeOutput\(\)\)/)
 assert.match(view,/if\(p.canProbeOutput\(\)\)p.detectOutput\(\)/)
 assert.match(view,/if\(outputObserver&&p.canProbeOutput\(\)\)refreshOutput\(false\)/)
 assert.match(view,/describeBrowser\(b,p.playing\)/)
 assert.match(view,/describeOutput\(outputProbe.value,ss\?\.rate,b.deviceKnown\)/)
 assert.doesNotMatch(view,/内部 PCM 规格未公开|缓冲至|音质为上限|文件大小为实际|FFprobe/)
 assert.match(view,/ReadyState \${b.ready}/)
 assert.match(view,/Bit-perfect：未验证/)
 assert.match(view,/<QualitySelector\/>/)
 assert.doesNotMatch(describeOutput({sampleRate:96000,maxChannels:2,baseLatency:256/96000},96000,false),/实际设备|硬件输出规格未知/)
})
