import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {nativeSignalPath,nativeOutputLabel,nativeOutputStatus} from '../../../frontend/src/features/playback/native-diagnostics.js'
const read=p=>readFileSync(new URL('../../../frontend/src/'+p,import.meta.url),'utf8')
function fixture(initial='browser',online=true){
 const calls=[],storage=new Map([['resonance.playbackTarget',initial]]),state={epoch:'one',revision:1,native:{settings:{device:'coreaudio/DAC'}}}
 const store=name=>({volume:name==='native'?.2:.8,queue:[name],$onAction(){return()=>{}},$reset(){calls.push(name+'.reset')},init(){this._initialized=true;calls.push(name+'.init')},disposeMode(){this._initialized=false;calls.push(name+'.dispose')},restoreSession(){calls.push(name+'.restore')},async loadStreamingSettings(){calls.push(name+'.streaming')},applyState(){calls.push(name+'.state')},applyPosition(){calls.push(name+'.position')},toggle(){calls.push(name+'.toggle')},leaveMode(){calls.push(name+'.leave')},clearSession(){calls.push(name+'.clear')}})
 const browser=store('browser'),native=store('native')
 const code=read('features/playback/player.js').replace(/^import .*$/gm,'').replace('export function usePlayer','function usePlayer')+'\nreturn usePlayer'
 const use=new Function('reactive','getActivePinia','useBrowserPlayer','useNativePlayer','nativeRequest','getWorkspace','localStorage','setInterval','clearInterval','browserStorage','playbackPersistence',code)(x=>x,()=>({}),()=>browser,()=>native,async path=>path==='/capabilities'?{available:true,devices:[{id:'coreaudio/DAC'}]}:state,()=>({online}),{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},()=>1,()=>{},()=>null,()=>({clear(){calls.push('storage.clear')}}))
 return {p:use(),calls,storage}
}
test('switch targets without sharing queue, volume, streaming or command ownership',async()=>{const {p,calls,storage}=fixture();p.init();await p.restoreSession();assert.equal(p.volume,.8);await p.setPlaybackTarget('native');assert.equal(p.volume,.2);assert.deepEqual(p.queue,['native']);assert.ok(calls.includes('browser.dispose'));p.toggle();assert.equal(calls.at(-1),'native.toggle');assert.equal(storage.get('resonance.playbackTarget'),'native');await p.setPlaybackTarget('browser');assert.equal(p.volume,.8);p.toggle();assert.equal(calls.at(-1),'browser.toggle');p.disposeMode()})
test('native startup never initializes Browser; offline ignores saved native target',async()=>{let f=fixture('native');f.p.init();await f.p.restoreSession();assert.equal(f.p.playbackTarget,'native');assert.ok(!f.calls.includes('browser.init'));f.p.disposeMode();f=fixture('native',false);f.p.init();await f.p.restoreSession();assert.equal(f.p.playbackTarget,'browser');await f.p.setPlaybackTarget('native');assert.equal(f.p.playbackTarget,'browser')})
test('native state and position events are ignored when Browser owns controls',async()=>{const {p,calls}=fixture();p.init();await p.restoreSession();p.acceptNativeState({});p.acceptNativePosition({});assert.ok(!calls.includes('native.state'));assert.ok(!calls.includes('native.position'));await p.setPlaybackTarget('native');p.acceptNativePosition({});assert.equal(calls.at(-1),'native.position');p.disposeMode()})
test('native output shows hardware rate rather than AO rate, and bit-perfect is conditional',()=>{const rt={device:'coreaudio/DAC',hardware:{rate:44100,name:'DAC'},output:{samplerate:96000,format:'s32',channels:'stereo'},exclusive:true,bitPerfect:false};assert.equal(nativeOutputLabel(rt),'Native · 44.1 kHz');const steps=nativeSignalPath({codec:'FLAC',bits:24,rate:96000},rt,.7);assert.equal(steps.at(-1).title,'DAC');assert.match(steps.at(-1).detail,/44.1 kHz/);assert.equal(steps.at(-1).tone,'conversion');assert.match(steps[2].title,/-9\.3 dB/);assert.equal(nativeOutputStatus({...rt,bitPerfect:true}),'Bit-perfect');assert.equal(nativeOutputStatus(rt),'Exclusive');assert.equal(nativeOutputStatus(null),'');assert.equal(nativeSignalPath({}, {...rt,bitPerfect:true},1).at(-1).tone,'good');assert.equal(nativeOutputLabel(null),'Native')})
test('settings owns mode selection; playbar only replaces quality information',()=>{const bar=read('features/playback/components/PlayerBar.vue'),settings=read('features/settings/components/NativePlaybackSettings.vue');assert.doesNotMatch(bar,/setPlaybackTarget/);assert.match(bar,/<QualitySelector v-if="p.playbackTarget!=='native'" compact/);assert.match(bar,/nativeOutputStatus\(p.native\?\.runtime\)/);assert.match(settings,/setPlaybackTarget/);assert.match(settings,/输出设备/);assert.match(settings,/独占模式/)})

function settingsFixture({initialPath='',device=null,exclusive=false,capabilities}={}){
 const calls=[],messages=[],p={playbackTarget:'browser',async setPlaybackTarget(mode){calls.push(['target',mode]);this.playbackTarget=mode},async refreshOutput(){}},l={notify:m=>messages.push(m)}
 let stored={mpvPath:initialPath,device,exclusive}
 const request=async (url,method='GET',data)=>{calls.push([url,method,data]);if(url==='/settings'&&method==='GET')return {...stored};if(url==='/capabilities')return capabilities(data.mpvPath);if(url==='/settings'&&method==='PUT'){stored={...data};return {...stored}};throw Error('unexpected request')}
 const code=read('features/settings/components/NativePlaybackSettings.vue').match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm,'')+'\nreturn {mode,caps,mpvPath,checkedPath,device,exclusive,pathChecked,selected,refresh,save,error}'
 const c=new Function('computed','ref','watch','usePlayer','useLibrary','nativeRequest','Monitor','AudioLines',code)(fn=>({get value(){return fn()}}),value=>({value}),()=>{},()=>p,()=>l,request,{}, {})
 c.mode.value='native';return {c,p,calls,messages}
}
test('Native settings prefill server PATH and save path alone without activating Native',async()=>{
 const {c,p,calls}=settingsFixture({initialPath:'/opt/homebrew/bin/mpv',capabilities:path=>({mpvPath:path,available:true,exclusive:true,devices:[]})})
 await c.refresh(true);assert.equal(c.mpvPath.value,'/opt/homebrew/bin/mpv');assert.ok(c.pathChecked.value)
 await c.save();assert.equal(p.playbackTarget,'browser');assert.deepEqual(calls.at(-1),['/settings','PUT',{mpvPath:'/opt/homebrew/bin/mpv',device:null,exclusive:false}])
})
test('Native settings probe draft path, reject stale capabilities and switch only with a selected device',async()=>{
 const {c,p,calls}=settingsFixture({initialPath:'/old/mpv',device:'coreaudio/DAC',exclusive:true,capabilities:path=>path==='/bad/mpv'?{mpvPath:'',available:false,exclusive:false,devices:[],error:'bad'}:{mpvPath:path,available:true,exclusive:false,devices:[{id:'coreaudio/DAC',label:'DAC'}]}})
 await c.refresh(true);assert.equal(c.exclusive.value,false)
 c.mpvPath.value='/bad/mpv';assert.equal(c.pathChecked.value,false);await c.refresh();assert.equal(c.pathChecked.value,false)
 const count=calls.length;await c.save();assert.equal(calls.length,count+1);assert.match(c.error.value,/bad/);assert.equal(p.playbackTarget,'browser')
 c.mpvPath.value='/custom path/mpv';assert.equal(c.pathChecked.value,false);await c.save();assert.equal(c.mpvPath.value,'/custom path/mpv');assert.equal(c.device.value,'coreaudio/DAC')
 assert.equal(p.playbackTarget,'native');assert.deepEqual(calls.at(-2),['/settings','PUT',{mpvPath:'/custom path/mpv',device:'coreaudio/DAC',exclusive:false}])
})

test('edited mpv path saves directly even without device, including PATH reset',async()=>{
 const {c,p,calls}=settingsFixture({initialPath:'/old/mpv',capabilities:path=>({mpvPath:path||'/opt/homebrew/bin/mpv',available:true,exclusive:true,devices:[]})})
 await c.refresh(true);c.mpvPath.value='/new/mpv';await c.save();assert.deepEqual(calls.slice(-2),[['/capabilities','POST',{mpvPath:'/new/mpv'}],['/settings','PUT',{mpvPath:'/new/mpv',device:null,exclusive:false}]]);assert.equal(p.playbackTarget,'browser')
 c.mpvPath.value='';await c.save();assert.equal(c.mpvPath.value,'/opt/homebrew/bin/mpv');assert.equal(p.playbackTarget,'browser')
 const template=read('features/settings/components/NativePlaybackSettings.vue');assert.match(template,/@submit.prevent="save"/);assert.match(template,/<button type="submit" class="btn primary" :disabled="busy\|\|p.switchingTarget"/)
})
test('a missing device after path change is not silently cleared',async()=>{
 const {c,calls}=settingsFixture({initialPath:'/old/mpv',device:'coreaudio/DAC',exclusive:true,capabilities:path=>({mpvPath:path,available:true,exclusive:true,devices:path==='/old/mpv'?[{id:'coreaudio/DAC',label:'DAC'}]:[]})})
 await c.refresh(true);c.mpvPath.value='/new/mpv';await c.save();assert.equal(c.device.value,'coreaudio/DAC');assert.match(c.error.value,/不可用/);assert.equal(calls.filter(x=>x[1]==='PUT').length,0)
 c.device.value='';await c.save();assert.equal(calls.at(-1)[2].device,null)
})
test('native diagnostic labels distinguish decoder, software gain, AO and physical output',()=>{
 const rt={device:'coreaudio/DAC',driver:'coreaudio_exclusive',source:{samplerate:96000,format:'s32'},output:{samplerate:48000,format:'s32',channels:'stereo'},hardware:{name:'DAC',rate:48000,physical:{pcm:true,bits:24,channels:2}},exclusive:true,bitPerfect:false};const steps=nativeSignalPath({codec:'FLAC',bits:24,rate:96000},rt,.7);assert.equal(steps[1].title,'PCM · s32 · 96 kHz');assert.equal(steps[2].title,'70% · -9.3 dB');assert.equal(steps[3].title,'CoreAudio Exclusive');assert.equal(steps[3].tone,'conversion');assert.equal(steps[4].title,'DAC');assert.match(steps[4].detail,/48 kHz · 24 bit PCM · 2 ch/);assert.equal(nativeSignalPath({},null,1)[4].title,'—')
})

test('native signal output retains exclusive and bit-perfect text in the existing output step',()=>{
 const runtime={hardware:{name:'DAC',rate:96000},exclusive:true,bitPerfect:true};const track={codec:'FLAC',bits:24,rate:96000};const detail=rt=>nativeSignalPath(track,rt,1).at(-1).detail;assert.equal(detail(runtime),'96 kHz · Exclusive · Bit-perfect');assert.equal(detail({...runtime,exclusive:false,bitPerfect:false}),'96 kHz · Shared · Not Bit-perfect');assert.equal(detail({...runtime,bitPerfect:null}),'96 kHz · Exclusive · Bit-perfect 未知');assert.equal(detail(null),'');assert.deepEqual(nativeSignalPath(track,runtime,1).map(x=>x.tone),['good','good','good','good','good']);assert.equal(nativeSignalPath(track,runtime,.7)[2].tone,'conversion')
})


test('Native tone follows evidence: unity gain, actual conversion, unknown and idle',()=>{
 const track={codec:'FLAC',bits:24,rate:96000,channels:2}
 const pcm={format:'s32',samplerate:96000,channels:'stereo','channel-count':2}
 const rt={source:pcm,output:pcm,hardware:{name:'DAC',rate:96000},exclusive:true,bitPerfect:true}
 const tones=(r,v,t=track)=>nativeSignalPath(t,r,v).map(x=>x.tone)
 assert.deepEqual(tones(rt,1),['good','good','good','good','good'])
 assert.deepEqual(tones({...rt,bitPerfect:false},.7),['good','good','conversion','good','conversion'])
 assert.deepEqual(tones({...rt,bitPerfect:null,exclusive:false},1),['good','good','good','good','neutral'])
 assert.deepEqual(tones({...rt,bitPerfect:false,output:{...pcm,samplerate:48000}},1),['good','good','good','conversion','conversion'])
 assert.deepEqual(tones({...rt,bitPerfect:false,output:{...pcm,format:'s16'}},1),['good','good','good','conversion','conversion'])
 assert.deepEqual(tones({...rt,bitPerfect:null,source:null,output:null},undefined),['good','neutral','neutral','neutral','neutral'])
 assert.deepEqual(tones(null,1),['good','neutral','neutral','neutral','neutral'])
 assert.deepEqual(tones(null,1,null),Array(5).fill('neutral'))
})
test('Native settings use shared rows rather than an inner card',()=>{
 const s=read('features/settings/components/NativePlaybackSettings.vue')
 assert.doesNotMatch(s,/class="native-settings"|\.native-settings\s*\{/)
 for(const label of ['mpv 路径','输出设备','独占模式','设备采样率','最高采样率','实际独占'])assert.match(s,new RegExp('<SettingField[^>]*label="'+label+'"'))
 assert.match(s,/@submit.prevent="save"/);assert.match(s,/type="button"[^>]*@click="refresh\(\)"/)
})
