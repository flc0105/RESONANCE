import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {probeOutput,createOutputDiagnostics,describeBrowser,describeOutput} from '../frontend/src/audio-diagnostics.js'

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
test('cache is passive until playback startup; device changes only invalidate',async()=>{
 const {env,devices,created}=fixture(),cache=createOutputDiagnostics(env)
 assert.equal(cache.result,null);env.dispatchEvent(new Event('focus'));devices.dispatchEvent(new Event('devicechange'));cache.invalidate();await tick();assert.equal(created.length,0)
 await cache.prepare();assert.equal(cache.result.sampleRate,96000);assert.ok(created[0].closed)
 assert.equal(cache.prepare(),null);env.dispatchEvent(new Event('focus'));assert.equal(cache.prepare(),null);assert.equal(created.length,1)
 devices.dispatchEvent(new Event('devicechange'));assert.equal(cache.result.sampleRate,96000);assert.equal(cache.refreshPending,true);assert.match(describeOutput(cache.result,44100,false,true),/上次探测.*下次播放前刷新/);assert.doesNotMatch(describeOutput(cache.result,44100,false,true),/可能重采样/);await tick();assert.equal(created.length,1)
 await cache.prepare();assert.equal(cache.result.sampleRate,44100);cache.invalidate();assert.equal(cache.result.sampleRate,44100);assert.equal(cache.refreshPending,true);await cache.prepare();assert.equal(cache.result.sampleRate,48000);assert.equal(cache.refreshPending,false)
 assert.ok(created.every(c=>c.closed));assert.equal(created.length,3)
})
test('in-flight probe is shared and invalidated device results are discarded',async()=>{
 let finish;const gate=new Promise(r=>finish=r);let count=0
 const env=new EventTarget(),devices=new EventTarget();env.navigator={mediaDevices:devices}
 env.AudioContext=class{constructor(){this.sampleRate=++count*44100}close(){return count===1?gate:Promise.resolve()}}
 const cache=createOutputDiagnostics(env),first=cache.prepare(),second=cache.prepare();assert.equal(first,second);assert.equal(count,1)
 devices.dispatchEvent(new Event('devicechange'));finish();await first;assert.equal(cache.result,null);assert.equal(count,1)
 await cache.prepare();assert.equal(cache.result.sampleRate,88200);assert.equal(cache.prepare(),null)
})
test('unsupported or failing probes are cached until invalidated',async()=>{
 let attempts=0;const cache=createOutputDiagnostics({AudioContext:class{constructor(){attempts++;throw Error('no device')}}})
 await cache.prepare();assert.equal(cache.result,null);assert.equal(cache.prepare(),null);assert.equal(attempts,1);cache.invalidate();await cache.prepare();assert.equal(attempts,2)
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
 assert.match(view,/@click="p.refreshOutput\(\)"/)
 assert.doesNotMatch(view,/observeOutput|canProbeOutput|probeOutput|AudioContext|outputObserver/)
 assert.match(view,/describeBrowser\(b,p.playing\)/)
 assert.match(view,/describeOutput\(p.outputProbe,ss\?\.rate,b.deviceKnown,p.outputProbePending\)/)
 assert.doesNotMatch(view,/内部 PCM 规格未公开|缓冲至|音质为上限|文件大小为实际|FFprobe/)
 assert.match(view,/ReadyState \${b.ready}/)
 assert.match(view,/Bit-perfect：未验证/)
 assert.match(view,/<QualitySelector\/>/)
 assert.doesNotMatch(describeOutput({sampleRate:96000,maxChannels:2,baseLatency:256/96000},96000,false),/实际设备|硬件输出规格未知/)
})
