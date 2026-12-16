import test from 'node:test'
import {describeSpec,describeStream,classifySpec} from '../../../frontend/src/features/playback/signal-spec.js'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {probeOutput,describeBrowser,describeOutput,describeResource,describePreparation,describeSignalPath} from '../../../frontend/src/features/playback/audio-diagnostics.js'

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
 assert.deepEqual(a,{sampleRate:96000})
 assert.equal(b.sampleRate,44100);assert.ok(created.every(c=>c.closed))
 assert.equal(describeOutput(b,88200), '首选 44.1 kHz · 可能重采样')
 assert.equal(describeOutput(b,44100), '首选 44.1 kHz')
 assert.doesNotMatch(describeOutput(b,undefined,false),/可能重采样/)
})
test('unsupported and failing Web Audio remain unknown; WebKit fallback works',async()=>{
 assert.equal(await probeOutput({}),null)
 assert.equal(await probeOutput({AudioContext:class{constructor(){throw Error('unavailable')}}}),null)
 let closed=false
 const result=await probeOutput({webkitAudioContext:class{sampleRate=48000;destination={maxChannelCount:0};baseLatency=NaN;outputLatency=.01;async close(){closed=true}}})
 assert.deepEqual(result,{sampleRate:48000});assert.ok(closed)
 assert.equal(describeOutput(result,48000), '首选 48 kHz')
 assert.equal(describeOutput(null,88200),'')
})
test('each explicit measurement constructs and closes one context without retaining values',async()=>{
 const {env,devices,created}=fixture();devices.dispatchEvent(new Event('devicechange'));await tick();assert.equal(created.length,0)
 assert.equal((await probeOutput(env)).sampleRate,96000);assert.equal((await probeOutput(env)).sampleRate,44100)
 assert.ok(created.every(c=>c.closed));assert.equal(created.length,2)
})
test('browser display distinguishes genuine pause, readiness, buffering, finish and errors',()=>{
 const b={ready:4,paused:false,started:true,ended:false,playError:false}
 assert.equal(describeBrowser(b,true),'Playing')
 assert.equal(describeBrowser({...b,paused:true},false),'Paused')
 assert.equal(describeBrowser({...b,paused:true,started:false},false),'Ready')
 assert.equal(describeBrowser({...b,ready:1,paused:true,started:false},false),'Preparing')
 assert.equal(describeBrowser({...b,ready:2},true,true),'Buffering')
 assert.equal(describeBrowser({...b,paused:true,ended:true},false),'Finished')
 assert.equal(describeBrowser({...b,playError:true},false),'Playback Error')
})
const flac={codec:'FLAC',lossless:true,bits:24,rate:96000,channels:2,bitrate:4677000,size:155556004}
const r=(stream=flac,extra={})=>({mode:'transcoded',source:flac,stream,...extra})
test('source and stream omit missing and repeated fields, display actual lossy bitrate',()=>{
 assert.equal(describeSpec(flac),'FLAC 24/96')
 assert.equal(describeStream(flac),'148.35 MiB · 2 ch · 4677 kbps')
 const aac={codec:'AAC',lossless:false,rate:48000,bitrate:320000,channels:2,size:1048576}
 assert.equal(describeSpec(aac),'AAC 320 kbps')
 assert.equal(describeStream(aac),'48 kHz · 2 ch · 1.00 MiB')
 assert.equal(describeSpec({codec:'MP3',lossless:false,rate:44100,bitrate:320000}),'MP3 320 kbps')
 assert.equal(describeSpec({codec:'ALAC',lossless:true,bits:24}),'ALAC 24 bit')
 assert.equal(describeSpec({codec:'FLAC',lossless:true,rate:96000}),'FLAC 96 kHz')
 assert.equal(describeSpec({bits:24,rate:96000}),'24/96')
 assert.equal(describeSpec({}),'—');assert.equal(describeSpec(null),'—')
 assert.equal(describeStream({codec:'FLAC',lossless:true,bits:24,rate:96000,channels:0,bitrate:0}),'')
 assert.equal(describeStream(null),'')
})
test('all four direct-play reasons share one label, retain HTTP Range and green',()=>{
 for(const reason of ['Original · Direct Play','FLAC 原规格已在上限内 · Direct Play','AAC 原规格已在上限内 · Direct Play','有损音源保留原编码 · 不转换为 FLAC'])assert.deepEqual(describeResource(r(flac,{mode:'direct',reason})),{label:'SERVER',title:'Direct Play',detail:'HTTP Range',tone:'good'})
})
test('conversion names follow measured differences, not requested profile or reason',()=>{
 for(const [source,stream,title,detail] of [
  [{...flac,codec:'ALAC',lossless:true},flac,'Lossless Conversion','ALAC → FLAC'],
  [{...flac,codec:'ALAC',lossless:true},{...flac,lossless:null},'Audio Conversion','ALAC → FLAC'],
  [flac,{...flac,rate:48000},'Resampling','96 → 48 kHz'],
  [flac,{...flac,bits:16},'Bit Depth Reduction','24 → 16 bit'],
  [flac,{...flac,bits:16,rate:44100},'Audio Conversion','24/96 → 16/44.1'],
  [{...flac,codec:'ALAC',lossless:true}, {...flac,rate:48000},'Audio Conversion','ALAC → FLAC · 96 → 48 kHz'],
  [flac,{...flac,codec:'AAC',lossless:false,bits:0,rate:48000,bitrate:320000},'AAC Encoding','320 kbps'],
  [{codec:'AAC',lossless:false,bitrate:320000},{codec:'AAC',lossless:false,bitrate:128000},'AAC Encoding','320 → 128 kbps'],
  [flac,{...flac,channels:1},'Audio Conversion','2 → 1 ch'],
  [{codec:'FLAC',lossless:true,rate:96000},{codec:'FLAC',lossless:true,rate:48000},'Audio Conversion','96 → 48 kHz'],
  [flac,flac,'Audio Conversion','']
 ]){
  const node=describeResource(r(stream,{source,quality:'original',reason:'FFmpeg',cache_hit:true}))
  assert.deepEqual(node,{label:'SERVER',title,detail:[detail,'HTTP Range','Cached'].filter(Boolean).join(' · '),tone:'conversion'})
 }
})
test('local and temporary cache identify actual resource; keep known conversion visible without claiming unknown offline history',()=>{
 assert.deepEqual(describeResource(r(flac,{mode:'direct',transport:'temporary'})),{label:'LOCAL',title:'Playback Cache',detail:'',tone:'good'})
 assert.deepEqual(describeResource(r({...flac,rate:48000},{transport:'temporary'})),{label:'LOCAL',title:'Playback Cache',detail:'Resampling · 96 → 48 kHz',tone:'conversion'})
 assert.deepEqual(describeResource(r({...flac,bits:16,rate:44100},{mode:'local',quality:'flac44'})),{label:'LOCAL',title:'Offline Download',detail:'Audio Conversion · 24/96 → 16/44.1',tone:'conversion'})
 assert.deepEqual(describeResource(r(flac,{mode:'local',quality:'original'})),{label:'LOCAL',title:'Offline Download',detail:'',tone:'good'})
 assert.deepEqual(describeResource(r(flac,{mode:'local',quality:'flac96'})),{label:'LOCAL',title:'Offline Download',detail:'',tone:'neutral'})
})
test('preparation and failure are confined to actual selected resource',()=>{
 const ctx={isCurrent:true,track:flac,loading:true}
 assert.equal(describePreparation({...ctx,isCurrent:false}).title,'Not Started')
 assert.equal(describePreparation(ctx).title,'Preparing')
 assert.equal(describePreparation({...ctx,preparation:'等待转码…'}).title,'Queued')
 assert.equal(describePreparation({...ctx,preparation:'正在转码…'}).title,'Converting…')
 assert.equal(describePreparation({...ctx,offline:true}).title,'Loading…')
 for(const [message,title] of [['请安装 FFmpeg 和 FFprobe 后再使用转码音质','转码不可用，可使用 Original'],['转码失败或音源已变化，请检查 FFmpeg 并重试。','转码失败，请重试'],['文件或目录不可访问','音源不可用'],['FFprobe 无法读取音源规格','无法读取音源规格'],['other','音频准备失败，请重试']]){
  const resourceError={message};assert.deepEqual(describePreparation({...ctx,resourceError}),{label:'SERVER',title,detail:'',tone:'error'})
  assert.equal(describePreparation({...ctx,isCurrent:false,resourceError}).title,'Not Started')
 }
 assert.equal(describePreparation({...ctx,resourceError:{message:'other',code:'resource_unavailable'}}).title,'音源不可用')
 assert.equal(describePreparation({...ctx,track:{available:0}}).title,'音源不可用')
})
test('output shows only successful manual preference and possible resampling',()=>{
 assert.equal(describeOutput(null,96000),'')
 assert.equal(describeOutput({sampleRate:0},96000),'')
 assert.equal(describeOutput({sampleRate:44100},96000),'首选 44.1 kHz · 可能重采样')
 assert.equal(describeOutput({sampleRate:44100},44100),'首选 44.1 kHz')
 assert.equal(describeOutput({sampleRate:44100},null),'首选 44.1 kHz')
})
test('five real nodes use selected resource only, color conversion and actual playback error',()=>{
 const player={browser:{output:'USB DAC',ready:4,paused:false,started:true},playing:true,outputProbe:{sampleRate:44100},outputProbeAttempted:true}
 const resource=r({...flac,bits:16,rate:44100})
 const ctx={track:flac,resource,player,isCurrent:true,offline:false,output:{output:'USB DAC'},probe:{sampleRate:44100}}
 const nodes=describeSignalPath(ctx)
 assert.deepEqual(nodes.map(n=>n.label),['SOURCE','SERVER','STREAM','BROWSER','OUTPUT'])
 assert.deepEqual(nodes.map(n=>n.tone),['good','conversion','conversion','neutral','neutral'])
 assert.equal(nodes[3].title,'HTMLAudioElement');assert.equal(nodes[3].detail,'Playing');assert.equal(nodes[4].detail,'首选 44.1 kHz')
 const preview=describeSignalPath({...ctx,isCurrent:false});assert.deepEqual(preview.slice(1).map(n=>n.title),['Not Started','—','Idle','—']);assert.equal(preview[4].detail,'')
 player.browser.playError=true;assert.equal(describeSignalPath(ctx)[3].tone,'error')
})
test('Signal Path retains refresh button and observes page-scoped audio changes without creating a Web Audio context',()=>{
 const view=readFileSync(new URL('../../../frontend/src/features/playback/PlaybackView.vue',import.meta.url),'utf8'),panel=readFileSync(new URL('../../../frontend/src/features/playback/components/SignalPathPanel.vue',import.meta.url),'utf8')
 assert.match(view,/@refresh-output="refreshSignal"/);assert.match(panel,/@click="emit\('refresh-output'\)"/)
 assert.doesNotMatch(view+panel,/observeOutput|canProbeOutput|probeOutput|AudioContext|outputObserver|ReadyState|Bit-perfect：未验证/)
 assert.match(view,/signalPath\(p,t.value,isCurrent.value,signalState.value\)/);assert.match(view,/watch\(\[mode,\(\)=>p.playbackTarget,\(\)=>p.lifecycle,signalVisible\]/);assert.match(view,/pollSignal/);assert.match(view,/signalState.value=\{\}/);assert.match(view,/outputRefreshDisabled/);assert.doesNotMatch(view,/signalSession/);assert.doesNotMatch(view,/watch\(\[mode,isCurrent/);assert.doesNotMatch(view,/nativeSignalPath|describeSignalPath/)
 assert.match(panel,/<p v-if="step\[3\]">/)
 assert.match(panel,/<QualitySelector signal-path :current="isCurrent"\/>/)
 assert.match(panel,/step-icon.conversion/);assert.match(panel,/step-icon.error/)
})

test('global playback toast is route independent and controllers have no diagnostic rendering imports',()=>{
 const app=readFileSync(new URL('../../../frontend/src/app/App.vue',import.meta.url),'utf8')
 assert.match(app,/p.toast\(\)/);assert.doesNotMatch(app,/p.toast\(r\.|describeSignalToast/)
 assert.match(app,/:message="l.error\|\|playbackToast\|\|l.notice"/)
 for(const name of ['browser-playback','browser-player','browser-controller','native-controller','player']){
  const source=readFileSync(new URL('../../../frontend/src/features/playback/'+name+'.js',import.meta.url),'utf8')
  assert.doesNotMatch(source,/from ['"].*(?:audio-diagnostics|native-diagnostics|signal-spec|signal-observer)|describeSignalToast|refreshOutput|measurementInterrupted/)
 }
 const diagnostics=readFileSync(new URL('../../../frontend/src/features/playback/audio-diagnostics.js',import.meta.url),'utf8');assert.doesNotMatch(diagnostics,/const lossy=.*\[/)
})

test('Browser source marks lossy even before playback, preserves actual resource and transport colors',()=>{
 const player={browser:{output:'USB DAC',ready:4,paused:false,started:true},playing:true}
 const track={codec:'MP3',lossless:false,rate:44100,bitrate:320000,channels:2,size:1048576}
 const resource={mode:'direct',source:track,stream:track}
 const ctx={track,resource,player,isCurrent:true,offline:false}
 const steps=describeSignalPath(ctx);assert.equal(steps[0].title,'MP3 320 kbps');assert.equal(steps[0].detail,'Lossy · 44.1 kHz · 1.00 MiB · 2 ch');assert.deepEqual(steps.map(n=>n.tone),['conversion','good','good','neutral','neutral'])
 assert.equal(describeSignalPath({...ctx,isCurrent:false})[0].tone,'conversion');assert.equal(describeSignalPath({...ctx,track:{codec:'UNKNOWN'},isCurrent:false})[0].tone,'neutral')
 assert.equal(describeSignalPath({...ctx,track:flac,isCurrent:false})[0].title,'FLAC 24/96')
})

test('dynamic unknown never inherits hardcoded or stale FLAC classification',()=>{
 const spec={codec:'FLAC',lossless:true}
 for(const table of [{},{FLAC:null}])assert.equal(classifySpec(spec,table).lossless,null)
 assert.equal(classifySpec(spec,{FLAC:false}).lossless,false)
 assert.equal(classifySpec({codec:'FUTURE'},{FUTURE:true}).lossless,true)
})
