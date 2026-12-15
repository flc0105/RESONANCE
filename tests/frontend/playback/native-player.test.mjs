import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {signalPath} from '../../../frontend/src/features/playback/signal-observer.js'
import {nativeOutputLabel} from '../../../frontend/src/features/playback/stream-quality.js'
import {nativeSignalPath} from '../../../frontend/src/features/playback/native-diagnostics.js'
const read=p=>readFileSync(new URL('../../../frontend/src/'+p,import.meta.url),'utf8')
const playerSource=read('features/playback/player.js').replace(/^import .*$/gm,'').replace(/^export /gm,'')
const contractSource=read('features/playback/playback-contract.js').replace(/^import .*$/gm,'').replace(/^export /gm,'')
const createPlayer=new Function('reactive','readonly',contractSource+'\n'+playerSource+'\nreturn createPlayer')(x=>x,x=>x)
function fixture(initial='browser',online=true){
 const calls=[],storage=new Map([['resonance.playbackTarget',initial]])
 const controller=name=>({state:{volume:name==='native'?.2:.8,queue:[name],error:''},commands:{toggle(){calls.push(name+'.toggle')},dismissError(){}},qualityControl:name==='browser'?{id:'original',select:v=>calls.push(['quality',v])}:null,init(){calls.push(name+'.init')},async prepare(){calls.push(name+'.prepare')},async enter(){calls.push(name+'.restore')},async leave(options){calls.push([name+'.leave',options.keepPlaying]);this.detach()},detach(){calls.push(name+'.detach')},clear(){calls.push(name+'.clear')},diagnosticFacts(){return {name}},toast(){return name}})
 const browser=controller('browser'),native=controller('native')
 const p=createPlayer(online?{browser,native}:{browser},online?{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)}:null)
 return {p,calls,storage,browser,native}
}
test('explicit facade delegates to active controller and never exposes private methods',async()=>{const {p,calls,storage}=fixture();p.init();await p.restoreSession();assert.equal(p.volume,.8);assert.equal((await p.setPlaybackTarget('native')).switched,true);assert.equal(p.volume,.2);assert.deepEqual(p.queue,['native']);assert.ok(calls.includes('browser.detach'));assert.ok(calls.indexOf('native.restore')<calls.indexOf('browser.detach'));assert.equal(p.toggle(),true);assert.equal(calls.at(-1),'native.toggle');assert.equal(storage.get('resonance.playbackTarget'),'native');assert.equal(p.qualityControl,null);assert.deepEqual(p.diagnosticFacts().name,'native');assert.equal(p.$reset,undefined);assert.equal(p.native,undefined);assert.equal(p.resource,undefined);assert.throws(()=>{p.volume=1},TypeError);await p.setPlaybackTarget('browser',{keepPlaying:true});assert.equal(p.volume,.8);p.toggle();assert.equal(calls.at(-1),'browser.toggle');assert.ok(calls.some(x=>Array.isArray(x)&&x[0]==='native.leave'&&x[1]===true));p.disposeMode()})
test('native startup never initializes Browser; offline rejects unavailable native target',async()=>{let f=fixture('native');f.p.init();await f.p.restoreSession();assert.equal(f.p.playbackTarget,'native');assert.ok(!f.calls.includes('browser.init'));f.p.disposeMode();f=fixture('native',false);f.p.init();await f.p.restoreSession();assert.equal(f.p.playbackTarget,'browser');await assert.rejects(f.p.setPlaybackTarget('native'),/不可用/);assert.equal(f.p.playbackTarget,'browser')})
test('switch preflight invalidated on session clear, diagnostics remain readable while switching',async()=>{const {p,calls,native}=fixture();p.init();await p.restoreSession();let resolve,signal;native.prepare=s=>{signal=s;return new Promise(r=>resolve=r)};const switching=p.setPlaybackTarget('native');assert.deepEqual(p.diagnosticFacts().name,'browser');assert.equal(p.toggle(),false);p.clearSession();assert.equal(signal.aborted,true);resolve();await assert.rejects(switching,/会话已结束/);assert.equal(p.playbackTarget,'browser');assert.ok(!calls.includes('native.restore'));p.init();await p.restoreSession();assert.equal(p.switchingTarget,false)})
test('not-ready commands are rejected visibly, failed entry can retry without dispatching early',async()=>{
 const {p,calls,browser}=fixture();p.init();assert.equal(p.lifecycle,'initialized');assert.equal(p.toggle(),false);assert.match(p.error,/尚未就绪/);assert.ok(!calls.includes('browser.toggle'));await assert.rejects(p.setPlaybackTarget('native'),/尚未就绪/)
 let reject;browser.enter=()=>new Promise((_,r)=>reject=r);const entering=p.restoreSession();assert.equal(p.lifecycle,'entering');assert.equal(p.toggle(),false);reject(Error('initial sync failed'));await assert.rejects(entering,/initial sync failed/);assert.equal(p.lifecycle,'failed');assert.match(p.error,/initial sync failed/)
 let resolve;browser.enter=()=>new Promise(r=>resolve=r);const click=p.toggle();assert.equal(p.lifecycle,'entering');assert.ok(!calls.includes('browser.toggle'));resolve();assert.equal(await click,true);assert.equal(p.lifecycle,'ready');assert.equal(calls.at(-1),'browser.toggle');assert.equal(p.error,'')
})
test('failed target entry never stops old mode; failed exit cleans up target and does not persist it',async()=>{
 const {p,calls,storage,browser,native}=fixture();await p.restoreSession();native.enter=async()=>{throw Error('target sync failed')};await assert.rejects(p.setPlaybackTarget('native'),/target sync failed/);assert.equal(p.playbackTarget,'browser');assert.equal(p.lifecycle,'ready');assert.ok(!calls.includes('browser.detach'));assert.equal(storage.get('resonance.playbackTarget'),'browser')
 native.enter=async()=>calls.push('native.restore');browser.leave=async()=>{throw Error('old exit failed')};await assert.rejects(p.setPlaybackTarget('native'),/old exit failed/);assert.equal(p.playbackTarget,'browser');assert.equal(p.lifecycle,'ready');assert.equal(calls.at(-1),'browser.restore');assert.equal(storage.get('resonance.playbackTarget'),'browser')
})
test('configuration success and switch success are separate results; no-device save does not enter',async()=>{
 const {p,native,calls}=fixture();await p.restoreSession();native.configure=async draft=>({settings:draft,canEnter:!!draft.device});native.enter=async()=>{throw Error('state unavailable')}
 const saved=await p.setPlaybackTarget('native',{configuration:{device:null}});assert.equal(saved.configuration.canEnter,false);assert.equal(saved.switched,false);assert.equal(p.playbackTarget,'browser');assert.ok(!calls.includes('native.prepare'))
 await assert.rejects(p.setPlaybackTarget('native',{configuration:{device:'DAC'}}),e=>e.configuration.settings.device==='DAC'&&/配置已保存/.test(e.message));assert.equal(p.lifecycle,'ready');assert.equal(p.playbackTarget,'browser')
})
test('native output label uses physical rate rather than AO rate',()=>{
 const rt={hardware:{rate:44100,name:'DAC'},output:{samplerate:96000,format:'s32',channels:'stereo'},exclusive:true}
 assert.equal(nativeOutputLabel(rt),'44.1 kHz');const steps=nativeSignalPath({codec:'FLAC',bits:24,rate:96000},rt)
 assert.equal(steps.at(-1).title,'DAC');assert.match(steps.at(-1).detail,/44.1 kHz/);assert.equal(steps.at(-1).tone,'neutral')
 assert.match(steps.at(-1).detail,/Nominal/);assert.equal(nativeOutputLabel(null),'—')
})
test('playbar delegates quick output selection and keeps the original signal and quality entries',()=>{const bar=read('features/playback/components/PlayerBar.vue'),settings=read('features/settings/components/NativePlaybackSettings.vue');assert.doesNotMatch(bar,/setPlaybackTarget/);assert.match(bar,/<QualitySelector v-if="p.qualityControl" compact/);assert.match(bar,/p.output.status/);assert.match(bar,/<PlaybackOutputMenu v-if="online"/);assert.doesNotMatch(bar,/exclusive-tag|native-output-pill/);assert.match(settings,/setPlaybackTarget/);assert.match(settings,/输出设备/);assert.match(settings,/独占模式/)})

function settingsFixture({initialPath='',device=null,exclusive=false,exclusiveChannelWorkaround=true,capabilities}={}){
 const calls=[],messages=[],l={notify:m=>messages.push(m)}
 let stored={mpvPath:initialPath,device,exclusive,exclusiveChannelWorkaround}
 const request=async (url,method='GET',data)=>{calls.push([url,method,data]);if(url==='/settings'&&method==='GET')return {...stored};if(url==='/capabilities')return capabilities(data.mpvPath);if(url==='/settings'&&method==='PUT'){stored={...data};return {...stored}};throw Error('unexpected request')}
 const source=read('features/playback/native-controller.js').replace(/^import .*$/gm,'').replace(/^export /gm,'')
 const native=new Function('nativeRequest',source+'\nreturn createNativeConfiguration(nativeRequest)')(request)
 const {p,browser,native:controller}=fixture();controller.configure=native.save;controller.syncConfiguration=async()=>{};controller.prepare=async()=>calls.push(['target','native']);browser.prepare=async()=>calls.push(['target','browser']);p.init();const ready=p.restoreSession()
 const code=read('features/settings/components/NativePlaybackSettings.vue').match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm,'')+'\nreturn {mode,caps,mpvPath,checkedPath,device,exclusive,exclusiveChannelWorkaround,pathChecked,selected,refresh,save,error}'
 const c=new Function('computed','ref','watch','usePlayer','useNativeConfiguration','useLibrary','Globe','Server','defineEmits',code)(fn=>({get value(){return fn()}}),value=>({value}),()=>{},()=>p,()=>({...native,runtime:null}),()=>l,{}, {},()=>()=>{})
 c.mode.value='native';return {c,p,calls,messages,ready}
}
test('Native settings prefill server PATH and save path alone without activating Native',async()=>{
 const {c,p,calls,ready}=settingsFixture({initialPath:'/opt/homebrew/bin/mpv',capabilities:path=>({mpvPath:path,available:true,exclusive:true,devices:[]})})
 await ready;await c.refresh(true);assert.equal(c.mpvPath.value,'/opt/homebrew/bin/mpv');assert.ok(c.pathChecked.value)
 await c.save();assert.equal(p.playbackTarget,'browser');assert.deepEqual(calls.at(-1),['/settings','PUT',{mpvPath:'/opt/homebrew/bin/mpv',device:null,exclusive:false,exclusiveChannelWorkaround:true}])
})
test('Native settings probe draft path, reject stale capabilities and switch only with a selected device',async()=>{
 const {c,p,calls,ready}=settingsFixture({initialPath:'/old/mpv',device:'coreaudio/DAC',exclusive:true,capabilities:path=>path==='/bad/mpv'?{mpvPath:'',available:false,exclusive:false,devices:[],error:'bad'}:{mpvPath:path,available:true,exclusive:false,devices:[{id:'coreaudio/DAC',label:'DAC'}]}})
 await ready;await c.refresh(true);assert.equal(c.exclusive.value,false)
 c.mpvPath.value='/bad/mpv';assert.equal(c.pathChecked.value,false);await c.refresh();assert.equal(c.pathChecked.value,false)
 const count=calls.length;await c.save();assert.equal(calls.length,count+1);assert.match(c.error.value,/bad/);assert.equal(p.playbackTarget,'browser')
 c.mpvPath.value='/custom path/mpv';assert.equal(c.pathChecked.value,false);await c.save();assert.equal(c.mpvPath.value,'/custom path/mpv');assert.equal(c.device.value,'coreaudio/DAC')
 assert.equal(p.playbackTarget,'native');assert.deepEqual(calls.at(-2),['/settings','PUT',{mpvPath:'/custom path/mpv',device:'coreaudio/DAC',exclusive:false,exclusiveChannelWorkaround:true}])
})

test('edited mpv path saves directly even without device, including PATH reset',async()=>{
 const {c,p,calls,ready}=settingsFixture({initialPath:'/old/mpv',capabilities:path=>({mpvPath:path||'/opt/homebrew/bin/mpv',available:true,exclusive:true,devices:[]})})
 await ready;await c.refresh(true);c.mpvPath.value='/new/mpv';await c.save();assert.deepEqual(calls.slice(-2),[['/capabilities','POST',{mpvPath:'/new/mpv'}],['/settings','PUT',{mpvPath:'/new/mpv',device:null,exclusive:false,exclusiveChannelWorkaround:true}]]);assert.equal(p.playbackTarget,'browser')
 c.mpvPath.value='';await c.save();assert.equal(c.mpvPath.value,'/opt/homebrew/bin/mpv');assert.equal(p.playbackTarget,'browser')
 const template=read('features/settings/components/NativePlaybackSettings.vue');assert.match(template,/@submit.prevent="save"/);assert.match(template,/<button type="submit" class="btn primary" :disabled="busy\|\|p.switchingTarget"/)
})
test('a missing device after path change is not silently cleared',async()=>{
 const {c,calls,ready}=settingsFixture({initialPath:'/old/mpv',device:'coreaudio/DAC',exclusive:true,capabilities:path=>({mpvPath:path,available:true,exclusive:true,devices:path==='/old/mpv'?[{id:'coreaudio/DAC',label:'DAC'}]:[]})})
 await ready;await c.refresh(true);c.mpvPath.value='/new/mpv';await c.save();assert.equal(c.device.value,'coreaudio/DAC');assert.match(c.error.value,/不可用/);assert.equal(calls.filter(x=>x[1]==='PUT').length,0)
 c.device.value='';await c.save();assert.equal(calls.at(-1)[2].device,null)
})
const track={codec:'FLAC',lossless:true,bits:24,precision:24,layout:['FL','FR'],rate:96000,channels:2}
const pcm={format:'s32',samplerate:96000,channels:'stereo','channel-count':2}
const physical={pcm:true,bits:32,precision:32,float:false,channels:2,rate:96000}
const fourcc=value=>[...value].reduce((n,c)=>n*256+c.charCodeAt(0),0)
const rt={device:'coreaudio/DAC',driver:'coreaudio_exclusive',source:pcm,output:pcm,hardware:{alive:true,name:'DAC',rate:96000,physical,virtual:physical,transport:fourcc('usb '),hog_pid:123},exclusive:true,volume:100,mute:false,speed:1,speedCorrection:1}
const path=(r=rt,t=track)=>nativeSignalPath(t,r)
const processing=nodes=>nodes.filter(n=>n.label==='PROCESSING')
test('Native format path keeps green observed nodes and always displays actual PCM without certification',()=>{
 const steps=path();assert.deepEqual(steps.map(n=>n.label),['SOURCE','DECODER','NATIVE','OUTPUT']);assert.deepEqual(steps.map(n=>n.tone),Array(4).fill('good'))
 assert.equal(steps[0].title,'FLAC 24/96');assert.equal(steps[1].title,'PCM Int 32/96');assert.equal(steps[1].detail,'mpv · 2 ch');assert.equal(steps[2].title,'CoreAudio Exclusive');assert.equal(steps[2].detail,'PCM Int 32/96 · 2 ch');assert.equal(steps[3].detail,'PCM Int 32/96 · 2 ch')
 assert.doesNotMatch(JSON.stringify(steps),/Bit-perfect/)
})
test('Native software gain stays a detail; Bluetooth restores its output warning',()=>{
 for(const volume of [70,0,100]){
  const nodes=path({...rt,volume,mute:true,hardware:{...rt.hardware,transport:fourcc('blue')}})
  assert.equal(processing(nodes).length,0);assert.equal(nodes.at(-1).tone,'conversion');assert.ok(nodes.at(-1).facts.includes('Player volume: '+volume+'%'));assert.ok(nodes.at(-1).facts.includes('Muted'));assert.ok(nodes.at(-1).facts.includes('Transport: Bluetooth'))
  assert.doesNotMatch(JSON.stringify(nodes),/Bit-perfect|Lossy|Volume Adjustment/)
 }
})
test('Native conversion nodes distinguish both stages, include virtual format and preserve source precision',()=>{
 const resampled={...pcm,samplerate:48000,format:'s16','channel-count':1}
 const hal={...physical,bits:16,precision:16,rate:48000,channels:1}
 const converted=path({...rt,output:resampled,hardware:{...rt.hardware,physical:hal,virtual:hal}})
 assert.deepEqual(processing(converted).map(n=>[n.title,n.detail]),[['Resampling','96 → 48 kHz'],['Channel Conversion','2 → 1 ch'],['Bit Depth Reduction','24 → 16 bit']]);assert.equal(converted.at(-1).detail,'PCM Int 16/48 · 1 ch');assert.equal(converted.at(-1).tone,'conversion')
 const hw=path({...rt,hardware:{...rt.hardware,virtual:{...physical,rate:44100},physical:{...physical,rate:96000}}})
 assert.deepEqual(processing(hw).map(n=>n.detail),['96 → 44.1 kHz','44.1 → 96 kHz'])
 const noVirtual=path({...rt,hardware:{...rt.hardware,virtual:null,physical:{...physical,rate:44100,channels:1}}});assert.deepEqual(processing(noVirtual).map(n=>n.title),['Resampling','Channel Conversion'])
 const sourceDifference=path({...rt,source:{...pcm,samplerate:44100}});assert.match(processing(sourceDifference)[0].detail,/Source → Decoder/)
})
test('Native source classification is independent of output, preview and unavailable observations',()=>{
 for(const codec of ['AAC','MP3','OPUS','VORBIS','AC3','WMAV2']){
  const t={codec,lossless:false,rate:44100,bitrate:320000,channels:2};const nodes=path(null,t);assert.equal(nodes[0].title,`${codec} 320 kbps`);assert.equal(nodes[0].tone,'conversion');assert.match(nodes[0].detail,/Lossy/);assert.equal(nodes.at(-1).tone,'neutral')
  const active=path(rt,{...t,rate:96000});assert.equal(active[0].tone,'conversion');assert.equal(active.at(-1).tone,'conversion')
 }
 assert.deepEqual(path(null).map(n=>n.tone),['good','neutral','neutral','neutral']);assert.deepEqual(path(null,null).map(n=>n.tone),Array(4).fill('neutral'))
 assert.equal(path(null,{codec:'UNKNOWN'})[0].tone,'neutral');assert.equal(path({...rt,exclusive:false,driver:'coreaudio'}).at(-1).tone,'good')
 const partial=path({...rt,source:null,output:null,hardware:null});assert.equal(partial[1].title,'Format unavailable');assert.equal(partial.at(-1).detail,'Output format unavailable')
 const view=read('features/playback/PlaybackView.vue');assert.match(view,/signalIcons\[step.icon\|\|step.label\]/);assert.doesNotMatch(view,/nativeIcons/)
})
test('Native settings use shared rows rather than an inner card',()=>{
 const s=read('features/settings/components/NativePlaybackSettings.vue')
 assert.doesNotMatch(s,/class="native-settings"|\.native-settings\s*\{/)
 for(const label of ['mpv 路径','输出设备','独占模式','设备采样率','最高采样率','实际独占'])assert.match(s,new RegExp('<SettingField[^>]*label="'+label+'"'))
 assert.match(s,/@submit.prevent="save"/);assert.match(s,/type="button"[^>]*@click="refresh\(\)"/)
})

test('Settings reports rejected mode change, and a saved path is retained after failed entry',async()=>{
 const {c,p,calls,messages,ready}=settingsFixture({initialPath:'/old/mpv',device:'coreaudio/DAC',capabilities:path=>({mpvPath:path,available:true,exclusive:true,devices:[{id:'coreaudio/DAC',label:'DAC'}]})})
 await ready;await c.refresh(true);p.setPlaybackTarget=async()=>{throw Error('entry failed')};await c.save();assert.match(c.error.value,/entry failed/);assert.deepEqual(messages,[]);assert.equal(p.playbackTarget,'browser');assert.equal(calls.filter(x=>x[1]==='PUT').length,0)
 p.setPlaybackTarget=async()=>{const e=Error('配置已保存，但模式未完成切换');e.configuration={settings:{mpvPath:'/saved/mpv',device:'coreaudio/DAC',exclusive:false,exclusiveChannelWorkaround:true},capabilities:c.caps.value,canEnter:true};throw e};await c.save();assert.equal(c.mpvPath.value,'/saved/mpv');assert.match(c.error.value,/配置已保存/);assert.deepEqual(messages,[])
})

test('a committed active-mode configuration with failed synchronization does not remain ready',async()=>{
 const {p,native,calls}=fixture('native');await p.restoreSession();native.configure=async draft=>({settings:draft,canEnter:true});native.syncConfiguration=async()=>{throw Error('read failed')}
 await assert.rejects(p.setPlaybackTarget('native',{configuration:{device:'DAC'}}),e=>e.configuration.settings.device==='DAC'&&/状态同步失败/.test(e.message));assert.equal(p.playbackTarget,'native');assert.equal(p.lifecycle,'failed');assert.ok(calls.includes('native.detach'));assert.match(p.error,/read failed/)
 assert.equal(await p.toggle(),true);assert.equal(p.lifecycle,'ready');assert.equal(calls.at(-1),'native.toggle')
})

test('Native precision compares capacities, not padded width; float-to-int is not certified',()=>{
 const float={...pcm,format:'float'},floatHal={...physical,float:true,precision:24}
 const r={...rt,output:float,hardware:{...rt.hardware,virtual:floatHal,physical:floatHal}}
 assert.equal(processing(path(r)).length,0)
 assert.deepEqual(processing(path(r,{...track,bits:32,precision:32})).map(n=>n.title),['Precision Reduction'])
 assert.deepEqual(processing(path(r,{codec:'UNKNOWN',rate:96000,channels:2})).map(n=>n.title),['Sample Format Conversion'])
 assert.deepEqual(processing(path({...rt,source:float})).map(n=>n.title),['Sample Format Conversion'])
 const double={...pcm,format:'double'}
 const narrowed=path({...r,source:double}, {...track,codec:'PCM_F64LE',bits:64,precision:53,sample:{float:true}})
 assert.ok(processing(narrowed).some(n=>n.title==='Precision Reduction'&&n.detail==='53 → 24 effective bits'))
 assert.equal(processing(path({...rt,source:{...pcm,format:'s16'},output:pcm})).filter(n=>n.title==='Bit Depth Reduction').length,1)
 assert.doesNotMatch(JSON.stringify(path({...rt,output:{...pcm,format:'future-pcm'}})),/Bit-perfect/)
 assert.match(path({...rt,output:{...pcm,format:'future-pcm'}}).find(n=>n.label==='NATIVE').detail,/future-pcm/)
 const stale=nativeSignalPath(track,rt,{playing:true,stale:true});assert.equal(stale.at(-1).tone,'neutral');assert.match(stale.at(-1).detail,/Stale/)
})
test('diagnostic failure is omitted, never sent to command error handling',async()=>{
 const {p,browser,calls}=fixture();p.init();await p.restoreSession()
 browser.diagnosticFacts=()=>{throw Error('injected diagnostic failure')}
 browser.observeSignalPath=()=>Promise.reject(Error('optional probe failed'))
 assert.deepEqual(signalPath(p).nodes,[]);assert.equal(await p.observeSignalPath(),null)
 assert.equal(p.error,'');assert.equal(p.toggle(),true);assert.equal(calls.at(-1),'browser.toggle')
})

test('partial HAL virtual dimensions preserve known endpoint differences without green false positives',()=>{
 const hw=rt.hardware
 const missingRate=path({...rt,hardware:{...hw,virtual:{...physical,rate:null},physical:{...physical,rate:44100}}})
 assert.deepEqual(processing(missingRate).map(n=>n.detail),['96 → 44.1 kHz'])
 assert.match(processing(missingRate)[0].facts[0],/mpv output → Physical/)
 const missingPrecision=path({...rt,hardware:{...hw,virtual:{...physical,precision:null},physical:{...physical,bits:16,precision:16}}})
 assert.deepEqual(processing(missingPrecision).map(n=>n.title),['Bit Depth Reduction'])
 const missingChannels=path({...rt,hardware:{...hw,virtual:{...physical,channels:null},physical:{...physical,channels:1}}})
 assert.deepEqual(processing(missingChannels).map(n=>n.title),['Channel Conversion'])
 const mixed=path({...rt,hardware:{...hw,virtual:{...physical,rate:null,channels:1},physical:{...physical,rate:44100}}})
 assert.deepEqual(processing(mixed).map(n=>n.detail),['2 → 1 ch','96 → 44.1 kHz','1 → 2 ch'])
 assert.match(processing(mixed)[2].facts[0],/^Virtual → Physical$/)
 const incomplete=path({...rt,hardware:{...hw,virtual:{...physical,rate:null}}})
 assert.equal(incomplete.at(-1).tone,'neutral');assert.match(incomplete.at(-1).detail,/Virtual format incomplete/)
 assert.equal(path({...rt,driver:null}).find(n=>n.label==='NATIVE').tone,'neutral')
 assert.equal(path({...rt,source:null}).find(n=>n.label==='NATIVE').tone,'neutral')
 assert.equal(path({...rt,hardware:{...hw,physical:{...physical,channels:null}}}).at(-1).tone,'neutral')
})
test('Native unknown device state, unbound facts and stale observations stay distinct',()=>{
 const hw=rt.hardware
 const unknown=path({...rt,hardware:{...hw,alive:null}});assert.equal(unknown.at(-1).title,'DAC');assert.match(unknown.at(-1).detail,/Device status unknown/);assert.equal(unknown.at(-1).tone,'neutral')
 const unbound=path({...rt,device:null,hardware:{...hw,physical:{...physical,rate:44100}}});assert.equal(processing(unbound).length,0);assert.equal(unbound.at(-1).tone,'neutral');assert.match(unbound.at(-1).detail,/Device binding unknown/)
 const disconnected=path({...rt,hardware:{alive:false}});assert.equal(disconnected.at(-1).title,'Disconnected');assert.equal(disconnected.at(-1).tone,'neutral')
 const stale=nativeSignalPath(track,{...rt,hardware:{...hw,physical:{...physical,rate:44100}}},{playing:true,stale:true})
 assert.equal(stale[0].tone,'good');assert.ok(processing(stale).length);assert.ok(stale.slice(1).every(n=>n.tone==='neutral'&&n.detail.includes('Stale')))
})

test('output mode is an icon before lyrics and keeps the anchored non-modal popup',()=>{const bar=read('features/playback/components/PlayerBar.vue'),menu=read('features/playback/components/PlaybackOutputMenu.vue'),settings=read('features/settings/components/NativePlaybackSettings.vue');assert.match(bar,/<QualitySelector[^>]*\/><div class="player-end-actions"><PlaybackOutputMenu v-if="online"\/><RouterLink aria-label="歌词"/);assert.match(menu,/class="icon-btn output-menu-trigger"/);assert.match(menu,/:is="isNative\?Server:Globe"/);assert.match(menu,/mode==='native'\?Server:Globe/);assert.match(settings,/icon:Globe/);assert.match(settings,/icon:Server/);assert.doesNotMatch(menu,/ChevronDown|ui-select-compact|UiDialog|aria-modal="true"/);assert.match(menu,/Teleport to="body"/);assert.match(menu,/listenForMenuDismiss/)})
test('exclusive workaround is a persistent preference, hidden in shared mode',async()=>{
 const {c,calls,ready}=settingsFixture({device:'coreaudio/DAC',exclusive:true,exclusiveChannelWorkaround:false,capabilities:path=>({mpvPath:path,available:true,exclusive:true,devices:[{id:'coreaudio/DAC'}]})})
 await ready;await c.refresh(true);assert.equal(c.exclusiveChannelWorkaround.value,false)
 c.exclusive.value=false;await c.save();assert.equal(calls.filter(x=>x[1]==='PUT').at(-1)[2].exclusiveChannelWorkaround,false)
 c.exclusive.value=true;c.exclusiveChannelWorkaround.value=true;await c.save();assert.equal(calls.filter(x=>x[1]==='PUT').at(-1)[2].exclusiveChannelWorkaround,true)
 const template=read('features/settings/components/NativePlaybackSettings.vue');assert.match(template,/<SettingField v-if="exclusive" label="mpv 声道兼容修正"/);assert.match(template,/v-model="exclusiveChannelWorkaround"/)
})
test('quick output exclusive switch preserves configuration and handles stale settings',async()=>{
 const calls=[],messages=[],capabilities={available:true,exclusive:true,devices:[{id:'coreaudio/DAC'},{id:'coreaudio/other'}]},original={mpvPath:'/bin/mpv',device:'coreaudio/DAC',exclusive:false,exclusiveChannelWorkaround:false},p={playbackTarget:'native',switchingTarget:false,async setPlaybackTarget(target,{configuration}){calls.push([target,configuration]);return {configuration:{settings:{...configuration},capabilities}}}}
 let stored={...original};const native={read:async()=>({...stored})}
 const script=read('features/playback/components/PlaybackOutputMenu.vue').match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm,'')+'\nreturn {settings,caps,open,error,busy,loading,toggleExclusive,chooseDevice}'
 const c=new Function('ref','computed','onBeforeUnmount','useId','useRouter','usePlayer','useLibrary','useNativeConfiguration',script)(value=>({value}),fn=>({get value(){return fn()}}),()=>{},()=>1,()=>({}),()=>p,()=>({notify:m=>messages.push(m)}),()=>native)
 c.settings.value={...original};c.caps.value=capabilities;c.open.value=true
 await c.toggleExclusive();assert.equal(calls.length,1);assert.equal(calls[0][1].exclusive,true);assert.equal(calls[0][1].exclusiveChannelWorkaround,false);assert.equal(c.settings.value.exclusive,true);assert.equal(messages[0],'已启用独占模式')
 stored={...c.settings.value};await c.toggleExclusive();assert.equal(calls.at(-1)[1].exclusive,false)
 stored={...c.settings.value};await c.chooseDevice('coreaudio/other');assert.equal(calls.at(-1)[1].device,'coreaudio/other');assert.equal(calls.at(-1)[1].exclusiveChannelWorkaround,false)
 stored={...c.settings.value,exclusiveChannelWorkaround:true};await c.toggleExclusive();assert.equal(calls.length,3);assert.match(c.error.value,/输出设置已变化/)
 c.caps.value={...capabilities,exclusive:false};await c.toggleExclusive();assert.equal(calls.length,3)
 const template=read('features/playback/components/PlaybackOutputMenu.vue');assert.match(template,/role="switch"[^>]*:aria-checked="settings.exclusive"/);assert.doesNotMatch(template,/DeviceVolumeControl|device-volume/)
})
test('playbar merges exclusive into the audio chip and aligns the three shortcut icons',()=>{
 const bar=read('features/playback/components/PlayerBar.vue');assert.match(bar,/\.player-end \.audio-chip\{[^}]*height:26px/);assert.match(bar,/p\.output\.label\}\}\{\{p\.output\.status==='Exclusive'\?' · Exclusive':''\}\}/);assert.doesNotMatch(bar,/exclusive-tag|native-output-pill/);assert.match(bar,/\.player-end-actions>a\[aria-label\] \.ic,\.player-end-actions :deep\(\.output-menu-trigger \.ic\)\{width:18px;height:18px/)
 assert.match(bar,/<PlaybackOutputMenu v-if="online"\/><RouterLink aria-label="歌词"[^]*?<RouterLink aria-label="队列"/)
})
test('tooltip has a selectable hover surface with delayed departure and side placement',()=>{const tooltip=read('shared/ui/UiTooltip.vue');assert.match(tooltip,/@pointerenter="cancel"/);assert.match(tooltip,/user-select:text;pointer-events:auto/);assert.match(tooltip,/right>=width/);assert.match(tooltip,/setTimeout\(/);assert.match(tooltip,/onBeforeUnmount\(dismiss\)/);assert.doesNotMatch(tooltip,/pointer-events:none/)})

test('Bluetooth and Bluetooth LE warn without inventing codec or PCM processing',()=>{
 const src={...track,bits:16,precision:16,rate:44100}
 const decoded={...pcm,format:'s16',samplerate:44100}
 const output={...decoded,format:'float'}
 const fmt={...physical,bits:32,precision:24,float:true,rate:44100}
 for(const transport of ['blue','blea','usb ','bltn']){
  const r={...rt,source:decoded,output,hardware:{...rt.hardware,name:'Headphones',transport:fourcc(transport),rate:44100,virtual:fmt,physical:fmt}}
  const nodes=path(r,src)
  assert.deepEqual(nodes.map(n=>n.label),['SOURCE','DECODER','NATIVE','OUTPUT'])
  assert.deepEqual(nodes.slice(0,3).map(n=>n.tone),['good','good','good'])
  assert.equal(nodes.at(-1).tone,['blue','blea'].includes(transport)?'conversion':'good')
  assert.doesNotMatch(JSON.stringify(nodes),/Bit-perfect|AAC|SBC|Lossy/)
  assert.equal(path({...r,device:null},src).at(-1).tone,'neutral')
  assert.equal(path({...r,hardware:{...r.hardware,alive:null}},src).at(-1).tone,'neutral')
  assert.equal(nativeSignalPath(src,r,{playing:true,stale:true}).at(-1).tone,'neutral')
 }
})
test('PlayBar reduces only the action group gap without changing icon sizes',()=>{
 const bar=read('features/playback/components/PlayerBar.vue')
 assert.match(bar,/\.player-end-actions\{display:inline-flex;align-items:center;gap:11\.9px;flex:none\}/)
 assert.match(bar,/max-width:980px\)\{\.player-end-actions\{gap:9\.35px\}/)
 assert.match(bar,/min-width:1151px\)\{\.player-end-actions\{gap:7\.65px\}/)
 assert.match(bar,/width:27px;height:27px/)
 assert.match(bar,/width:18px;height:18px/)
})
