import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {nativeSignalPath,nativeOutputLabel,nativeOutputStatus,nativeFidelity,channelLayout} from '../../../frontend/src/features/playback/native-diagnostics.js'
const read=p=>readFileSync(new URL('../../../frontend/src/'+p,import.meta.url),'utf8')
const playerSource=read('features/playback/player.js').replace(/^import .*$/gm,'').replace(/^export /gm,'')
const contractSource=read('features/playback/playback-contract.js').replace(/^import .*$/gm,'').replace(/^export /gm,'')
const createPlayer=new Function('reactive','readonly',contractSource+'\n'+playerSource+'\nreturn createPlayer')(x=>x,x=>x)
function fixture(initial='browser',online=true){
 const calls=[],storage=new Map([['resonance.playbackTarget',initial]])
 const controller=name=>({state:{volume:name==='native'?.2:.8,queue:[name],error:''},commands:{toggle(){calls.push(name+'.toggle')},dismissError(){}},qualityControl:name==='browser'?{id:'original',select:v=>calls.push(['quality',v])}:null,init(){calls.push(name+'.init')},async prepare(){calls.push(name+'.prepare')},async enter(){calls.push(name+'.restore')},async leave(options){calls.push([name+'.leave',options.keepPlaying]);this.detach()},detach(){calls.push(name+'.detach')},clear(){calls.push(name+'.clear')},signalPath(){return {nodes:[name],qualityPanel:name==='browser',transfer:null}},toast(){return name}})
 const browser=controller('browser'),native=controller('native')
 const p=createPlayer(online?{browser,native}:{browser},online?{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)}:null)
 return {p,calls,storage,browser,native}
}
test('explicit facade delegates to active controller and never exposes private methods',async()=>{const {p,calls,storage}=fixture();p.init();await p.restoreSession();assert.equal(p.volume,.8);assert.equal((await p.setPlaybackTarget('native')).switched,true);assert.equal(p.volume,.2);assert.deepEqual(p.queue,['native']);assert.ok(calls.includes('browser.detach'));assert.ok(calls.indexOf('native.restore')<calls.indexOf('browser.detach'));assert.equal(p.toggle(),true);assert.equal(calls.at(-1),'native.toggle');assert.equal(storage.get('resonance.playbackTarget'),'native');assert.equal(p.qualityControl,null);assert.deepEqual(p.signalPath().nodes,['native']);assert.equal(p.$reset,undefined);assert.equal(p.native,undefined);assert.equal(p.resource,undefined);assert.throws(()=>{p.volume=1},TypeError);await p.setPlaybackTarget('browser',{keepPlaying:true});assert.equal(p.volume,.8);p.toggle();assert.equal(calls.at(-1),'browser.toggle');assert.ok(calls.some(x=>Array.isArray(x)&&x[0]==='native.leave'&&x[1]===true));p.disposeMode()})
test('native startup never initializes Browser; offline rejects unavailable native target',async()=>{let f=fixture('native');f.p.init();await f.p.restoreSession();assert.equal(f.p.playbackTarget,'native');assert.ok(!f.calls.includes('browser.init'));f.p.disposeMode();f=fixture('native',false);f.p.init();await f.p.restoreSession();assert.equal(f.p.playbackTarget,'browser');await assert.rejects(f.p.setPlaybackTarget('native'),/不可用/);assert.equal(f.p.playbackTarget,'browser')})
test('switch preflight invalidated on session clear, diagnostics remain readable while switching',async()=>{const {p,calls,native}=fixture();p.init();await p.restoreSession();let resolve,signal;native.prepare=s=>{signal=s;return new Promise(r=>resolve=r)};const switching=p.setPlaybackTarget('native');assert.deepEqual(p.signalPath().nodes,['browser']);assert.equal(p.toggle(),false);p.clearSession();assert.equal(signal.aborted,true);resolve();await assert.rejects(switching,/会话已结束/);assert.equal(p.playbackTarget,'browser');assert.ok(!calls.includes('native.restore'));p.init();await p.restoreSession();assert.equal(p.switchingTarget,false)})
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
 assert.equal(nativeOutputLabel(rt),'Native · 44.1 kHz');const steps=nativeSignalPath({codec:'FLAC',bits:24,rate:96000},rt)
 assert.equal(steps.at(-1).title,'DAC');assert.match(steps.at(-1).detail,/44.1 kHz/);assert.equal(steps.at(-1).tone,'conversion')
 assert.equal(nativeOutputStatus({...transparent,sourceSpec:track}),'Bit-perfect');assert.equal(nativeOutputStatus(rt),'Exclusive');assert.equal(nativeOutputStatus(null),'');assert.equal(nativeOutputLabel(null),'Native')
})
test('settings owns mode selection; playbar only replaces quality information',()=>{const bar=read('features/playback/components/PlayerBar.vue'),settings=read('features/settings/components/NativePlaybackSettings.vue');assert.doesNotMatch(bar,/setPlaybackTarget/);assert.match(bar,/<QualitySelector v-if="p.qualityControl" compact/);assert.match(bar,/p.output.status/);assert.match(settings,/setPlaybackTarget/);assert.match(settings,/输出设备/);assert.match(settings,/独占模式/)})

function settingsFixture({initialPath='',device=null,exclusive=false,capabilities}={}){
 const calls=[],messages=[],l={notify:m=>messages.push(m)}
 let stored={mpvPath:initialPath,device,exclusive}
 const request=async (url,method='GET',data)=>{calls.push([url,method,data]);if(url==='/settings'&&method==='GET')return {...stored};if(url==='/capabilities')return capabilities(data.mpvPath);if(url==='/settings'&&method==='PUT'){stored={...data};return {...stored}};throw Error('unexpected request')}
 const source=read('features/playback/native-controller.js').replace(/^import .*$/gm,'').replace(/^export /gm,'')
 const native=new Function('nativeRequest',source+'\nreturn createNativeConfiguration(nativeRequest)')(request)
 const {p,browser,native:controller}=fixture();controller.configure=native.save;controller.syncConfiguration=async()=>{};controller.prepare=async()=>calls.push(['target','native']);browser.prepare=async()=>calls.push(['target','browser']);p.init();const ready=p.restoreSession()
 const code=read('features/settings/components/NativePlaybackSettings.vue').match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm,'')+'\nreturn {mode,caps,mpvPath,checkedPath,device,exclusive,pathChecked,selected,refresh,save,error}'
 const c=new Function('computed','ref','watch','usePlayer','useNativeConfiguration','useLibrary','Monitor','AudioLines',code)(fn=>({get value(){return fn()}}),value=>({value}),()=>{},()=>p,()=>({...native,runtime:null}),()=>l,{}, {})
 c.mode.value='native';return {c,p,calls,messages,ready}
}
test('Native settings prefill server PATH and save path alone without activating Native',async()=>{
 const {c,p,calls,ready}=settingsFixture({initialPath:'/opt/homebrew/bin/mpv',capabilities:path=>({mpvPath:path,available:true,exclusive:true,devices:[]})})
 await ready;await c.refresh(true);assert.equal(c.mpvPath.value,'/opt/homebrew/bin/mpv');assert.ok(c.pathChecked.value)
 await c.save();assert.equal(p.playbackTarget,'browser');assert.deepEqual(calls.at(-1),['/settings','PUT',{mpvPath:'/opt/homebrew/bin/mpv',device:null,exclusive:false}])
})
test('Native settings probe draft path, reject stale capabilities and switch only with a selected device',async()=>{
 const {c,p,calls,ready}=settingsFixture({initialPath:'/old/mpv',device:'coreaudio/DAC',exclusive:true,capabilities:path=>path==='/bad/mpv'?{mpvPath:'',available:false,exclusive:false,devices:[],error:'bad'}:{mpvPath:path,available:true,exclusive:false,devices:[{id:'coreaudio/DAC',label:'DAC'}]}})
 await ready;await c.refresh(true);assert.equal(c.exclusive.value,false)
 c.mpvPath.value='/bad/mpv';assert.equal(c.pathChecked.value,false);await c.refresh();assert.equal(c.pathChecked.value,false)
 const count=calls.length;await c.save();assert.equal(calls.length,count+1);assert.match(c.error.value,/bad/);assert.equal(p.playbackTarget,'browser')
 c.mpvPath.value='/custom path/mpv';assert.equal(c.pathChecked.value,false);await c.save();assert.equal(c.mpvPath.value,'/custom path/mpv');assert.equal(c.device.value,'coreaudio/DAC')
 assert.equal(p.playbackTarget,'native');assert.deepEqual(calls.at(-2),['/settings','PUT',{mpvPath:'/custom path/mpv',device:'coreaudio/DAC',exclusive:false}])
})

test('edited mpv path saves directly even without device, including PATH reset',async()=>{
 const {c,p,calls,ready}=settingsFixture({initialPath:'/old/mpv',capabilities:path=>({mpvPath:path||'/opt/homebrew/bin/mpv',available:true,exclusive:true,devices:[]})})
 await ready;await c.refresh(true);c.mpvPath.value='/new/mpv';await c.save();assert.deepEqual(calls.slice(-2),[['/capabilities','POST',{mpvPath:'/new/mpv'}],['/settings','PUT',{mpvPath:'/new/mpv',device:null,exclusive:false}]]);assert.equal(p.playbackTarget,'browser')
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
const rt={driver:'coreaudio_exclusive',source:pcm,output:pcm,hardware:{name:'DAC',rate:96000,physical,virtual:physical,transport:fourcc('usb '),hog_pid:123},exclusive:true,targetMatch:true,volume:100,mute:false,speed:1,speedCorrection:1}
const transparent=rt
const path=(r=rt,t=track)=>nativeSignalPath(t,r)
const processing=nodes=>nodes.filter(n=>n.label==='PROCESSING')
test('Native unity gain uses four nodes, consistent compact specs and no redundant driver detail',()=>{
 const steps=path();assert.deepEqual(steps.map(n=>n.label),['SOURCE','DECODER','NATIVE','OUTPUT']);assert.deepEqual(steps.map(n=>n.tone),Array(4).fill('good'))
 assert.equal(steps[0].title,'FLAC 24/96');assert.equal(steps[1].title,'PCM 32/96');assert.equal(steps[1].detail,'mpv');assert.equal(steps[2].title,'CoreAudio Exclusive');assert.equal(steps[2].detail,'');assert.equal(steps[3].detail,'PCM 32/96 · 2 ch · Bit-perfect')
 const differentContainer=path({...rt,source:{...pcm,format:'float',sample:{bits:32,precision:24,float:true}}});assert.equal(differentContainer[1].title,'PCM Float 32/96');assert.equal(differentContainer[2].detail,'PCM 32/96 · 2 ch');assert.equal(processing(differentContainer).length,0)
})
test('Native observed gain inserts processing only for nonunity or mute',()=>{
 const adjusted=path({...rt,volume:70});assert.deepEqual(adjusted.map(n=>n.label),['SOURCE','DECODER','PROCESSING','NATIVE','OUTPUT']);assert.equal(adjusted[2].title,'Volume Adjustment');assert.equal(adjusted[2].detail,'≈ -9.3 dB');assert.equal(adjusted[2].icon,'volume');assert.equal(adjusted[2].tone,'conversion');assert.equal(adjusted.at(-1).tone,'conversion');assert.doesNotMatch(adjusted.at(-1).detail,/Bit-perfect/)
 for(const r of [{...rt,volume:0},{...rt,mute:true}])assert.equal(processing(path(r))[0].detail,'Muted')
 assert.equal(processing(path({...rt,volume:null,mute:null})).length,0)
})
test('Native conversion nodes distinguish AO and physical changes without treating padding as loss',()=>{
 const converted=path({...rt,output:{...pcm,samplerate:48000,format:'s16',sample:{bits:16,precision:16,float:false}},hardware:{...rt.hardware,rate:48000,physical:{...rt.hardware.physical,bits:24,rate:48000}}})
 assert.deepEqual(processing(converted).map(n=>[n.title,n.detail]),[['Resampling','96 → 48 kHz'],['Bit Depth Reduction','24 → 16 bit']]);assert.equal(converted.at(-1).detail,'PCM 24/48 · 2 ch')
 const hw=path({...rt,hardware:{...rt.hardware,rate:44100,physical:{...rt.hardware.physical,bits:16,precision:16,rate:44100}}});assert.deepEqual(processing(hw).map(n=>n.title),['Resampling','Bit Depth Reduction']);assert.equal(hw.at(-1).detail,'PCM 16/44.1 · 2 ch')
 const channels=path({...rt,output:{...pcm,channels:'mono',layout:[2],'channel-count':1},hardware:{...rt.hardware,physical:{...rt.hardware.physical,channels:1}}});assert.equal(processing(channels)[0].detail,'2 → 1 ch')
})
test('Native source lossy is yellow independently of playback, unknown and preview are not confirmed',()=>{
 for(const codec of ['AAC','MP3','OPUS','VORBIS','AC3','WMAV2']){
  const t={codec,lossless:false,rate:44100,bitrate:320000,channels:2};const nodes=path(null,t);assert.equal(nodes[0].title,`${codec} 320 kbps`);assert.equal(nodes[0].tone,'conversion');assert.match(nodes[0].detail,/Lossy/);assert.equal(nodes.at(-1).tone,'neutral')
  const active=path({...rt},t);assert.equal(active[0].tone,'conversion');assert.equal(active.at(-1).tone,'conversion')
 }
 assert.deepEqual(path(null).map(n=>n.tone),['good','neutral','neutral','neutral']);assert.deepEqual(path(null,null).map(n=>n.tone),Array(4).fill('neutral'))
 assert.equal(path(null,{codec:'UNKNOWN'})[0].tone,'neutral');assert.equal(path({...rt,exclusive:false,driver:'coreaudio'}).at(-1).tone,'neutral')
 assert.equal(path({...rt,source:null,output:null,hardware:null}).at(-1).detail,'')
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
 p.setPlaybackTarget=async()=>{const e=Error('配置已保存，但模式未完成切换');e.configuration={settings:{mpvPath:'/saved/mpv',device:'coreaudio/DAC',exclusive:false},capabilities:c.caps.value,canEnter:true};throw e};await c.save();assert.equal(c.mpvPath.value,'/saved/mpv');assert.match(c.error.value,/配置已保存/);assert.deepEqual(messages,[])
})

test('a committed active-mode configuration with failed synchronization does not remain ready',async()=>{
 const {p,native,calls}=fixture('native');await p.restoreSession();native.configure=async draft=>({settings:draft,canEnter:true});native.syncConfiguration=async()=>{throw Error('read failed')}
 await assert.rejects(p.setPlaybackTarget('native',{configuration:{device:'DAC'}}),e=>e.configuration.settings.device==='DAC'&&/状态同步失败/.test(e.message));assert.equal(p.playbackTarget,'native');assert.equal(p.lifecycle,'failed');assert.ok(calls.includes('native.detach'));assert.match(p.error,/read failed/)
 assert.equal(await p.toggle(),true);assert.equal(p.lifecycle,'ready');assert.equal(calls.at(-1),'native.toggle')
})

test('Native fidelity uses raw observations: retain all prior loss and unknown checks',()=>{
 const check=(r=rt,t=track)=>nativeFidelity(t,r)
 assert.equal(check(),true)
 assert.equal(check({...rt,sourceSpec:undefined}, {codec:'FLAC',lossless:true,bits:24,rate:96000,channels:2}),true)
 for(const patch of [{volume:70},{mute:true},{speed:.9},{speedCorrection:1.01},{output:{...pcm,format:'s16'}},{source:{...pcm,format:'s16'}},{output:{...pcm,samplerate:48000}},{output:{...pcm,'channel-count':1}},{output:{...pcm,channels:'FR+FL'}}]){
  assert.equal(check({...rt,...patch}),false);assert.equal(check({...rt,...patch,exclusive:false}),false)
 }
 assert.equal(check({...rt,hardware:{...rt.hardware,transport:fourcc('blue')}}),false)
 assert.equal(check({...rt,hardware:{...rt.hardware,transport:fourcc('blea')}}),false)
 assert.equal(check({...rt,hardware:{...rt.hardware,physical:{...physical,bits:16,precision:16}}}),false)
 assert.equal(check({...rt,hardware:{...rt.hardware,virtual:{...physical,rate:16000,channels:1,precision:16}}}),false)
 for(const patch of [{exclusive:false},{driver:'coreaudio'},{volume:null},{speedCorrection:null},{targetMatch:null},{source:null},{output:{...pcm,format:'unknown'}},{hardware:{...rt.hardware,virtual:null}},{hardware:{...rt.hardware,physical:null}},{hardware:{...rt.hardware,transport:0}}])assert.equal(check({...rt,...patch}),null)
 assert.equal(check({...rt,output:{...pcm,format:'float'}}),true)
 assert.equal(check({...rt,output:{...pcm,format:'float'}},{...track,bits:32,precision:32}),false)
 assert.equal(check(rt,{...track,codec:'UNKNOWN',lossless:null}),null)
 assert.equal(check(rt,{...track,codec:'MP3',lossless:false}),false)
 assert.equal(check(rt,{...track,codec:'PCM_F32LE',bits:32,precision:24,sample:{float:true}}),null)
 assert.deepEqual(channelLayout('stereo'),channelLayout('fl-fr'))
 assert.notDeepEqual(channelLayout('stereo'),channelLayout('FR+FL'))
 assert.notDeepEqual(channelLayout('5.1'),channelLayout('5.1(side)'))
 assert.equal(channelLayout('2 channels'),null)
 assert.equal(channelLayout('unrecognized'),null)
 assert.equal(path({...rt,output:{...pcm,format:'future-pcm'}}).at(-1).tone,'neutral')
 assert.match(path({...rt,output:{...pcm,format:'future-pcm'}})[2].detail,/future-pcm/)
})
test('diagnostic failure is omitted, never sent to command error handling',async()=>{
 const {p,browser,calls}=fixture();p.init();await p.restoreSession()
 browser.signalPath=()=>{throw Error('injected diagnostic failure')}
 browser.observeSignalPath=()=>Promise.reject(Error('optional probe failed'))
 Object.defineProperty(browser,'output',{get(){throw Error('optional read failed')}})
 assert.deepEqual(p.signalPath().nodes,[]);await p.observeSignalPath();await p.refreshOutput()
 assert.equal(p.error,'');assert.equal(p.toggle(),true);assert.equal(calls.at(-1),'browser.toggle')
})
