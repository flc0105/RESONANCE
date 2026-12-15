import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {extensionEntries} from '../fixtures/extension-fixture.mjs'
import {loadExtensions,registeredPages,registeredActions} from '../../../frontend/src/extensions/registry.js'
import {decodeSpectrum,createSpectrumRequest,bandValue,observedPosition,drawSpectrum} from '../../../frontend/src/extensions/audio_visualizer/spectrum.js'

const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject}}
const response=id=>({trackId:id,bandEdges:Array.from({length:33},(_,i)=>i===32?16000:50*320**(i/32)),frameInterval:.05,frameStart:0,frameCount:2,duration:.1,minDb:-80,frames:btoa(String.fromCharCode(...new Uint8Array(32),...new Uint8Array(32).fill(255)))})

test('registered as a removable independent full-width extension page',async()=>{
 await loadExtensions(await extensionEntries())
 const [page]=registeredPages(['audio_visualizer'])
 assert.equal(page.path,'/extensions/audio_visualizer/spectrum');assert.equal(page.layout,'full');assert.equal(page.navigation,true)
 assert.deepEqual(registeredPages([]),[]);assert.deepEqual(registeredActions(['audio_visualizer'],'track.actions'),[])
})

test('strict bounded data; interpolation uses the source clock and stops at the tail',()=>{
 const data=decodeSpectrum(response('a'),'a')
 assert.equal(bandValue(data,0,0),0);assert.equal(bandValue(data,.025,0),.5);assert.equal(bandValue(data,.05,0),1)
 assert.equal(bandValue(data,.099,31),1);assert.equal(bandValue(data,.1,0),0)
 assert.throws(()=>decodeSpectrum(response('a'),'b'))
 for(const patch of [{frameCount:18001},{frames:'?'},{frameInterval:.01},{duration:1},{bandEdges:[]}] )assert.throws(()=>decodeSpectrum({...response('a'),...patch},'a'))
 assert.equal(observedPosition({position:5,running:true,at:1000},1200),5.2)
 assert.equal(observedPosition({position:5,running:true,at:1000},8000),5.5)
 assert.equal(observedPosition({position:5,running:false,at:1000},8000),5)
})

test('switch, retry, leave and late responses are isolated to the page',async()=>{
 const calls=[],states=[]
 const request=createSpectrumRequest((id,signal)=>{const d=deferred();calls.push({...d,id,signal});return d.promise},state=>states.push(state))
 const first=request.load('a'),second=request.load('b');assert.equal(calls[0].signal.aborted,true)
 calls[0].resolve(response('a'));await first;assert.equal(states.at(-1).loading,true)
 calls[1].reject(Error('busy'));await second;assert.equal(states.at(-1).error,'busy')
 const third=request.load('b');calls[2].resolve(response('b'));await third;assert.ok(states.at(-1).data)
 const fourth=request.load('c');request.clear();assert.equal(calls[3].signal.aborted,true)
 calls[3].resolve(response('c'));await fourth;assert.deepEqual(states.at(-1),{data:null,loading:false,error:''})
})

test('renderer draws 32 bars and only grid for empty or silent data',()=>{
 let bars=0
 const gradient={addColorStop(){}}
 const ctx={clearRect(){},fillText(){},setLineDash(){},beginPath(){},moveTo(){},lineTo(){},stroke(){},createLinearGradient:()=>gradient,roundRect(){bars++},fill(){},fillRect(){}}
 const palette={line:'#333',muted:'#999',high:'#fff',low:'#555',tip:'#fff'}
 drawSpectrum(ctx,900,400,decodeSpectrum(response('a'),'a'),.05,palette);assert.equal(bars,32)
 drawSpectrum(ctx,280,240,null,0,palette);assert.equal(bars,32)
})

test('page observes existing playback and has no independent audio path or timers',async()=>{
 const source=await readFile(new URL('../../../frontend/src/extensions/audio_visualizer/VisualizerPage.vue',import.meta.url),'utf8')
 assert.match(source,/watch\(\[visible,trackId\]/);assert.match(source,/document\.addEventListener\('visibilitychange'/)
 assert.match(source,/onBeforeUnmount\(\(\)=>\{/);assert.match(source,/request\.clear\(\);stop\(\)/)
 assert.match(source,/dispatch\(ID,'spectrum\.read',\{trackId:id\},signal\)/)
 assert.doesNotMatch(source,/AudioContext|setInterval|setTimeout|localStorage|nativeRequest|observeSignalPath|player\.(?:seek|playTrack|pause|resume)\(/)
})

test('actual page setup stops animation and releases data across its visible lifecycle',async()=>{
 const source=(await readFile(new URL('../../../frontend/src/extensions/audio_visualizer/VisualizerPage.vue',import.meta.url),'utf8')).match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
 const player={current:{id:'a'},position:0,playing:true,loading:false,lifecycle:'ready',playbackTarget:'browser'}
 const callbacks=[],listeners=new Map(),frames=new Map(),calls=[],painted=[];let mount,dispose,sequence=0,now=1000,disconnected=0
 const read=s=>s.map(item=>typeof item==='function'?item():item.value)
 const update=()=>{for(const w of callbacks){const next=read(w.sources);if(next.some((v,i)=>v!==w.prev[i])){w.prev=next;w.callback(next)}}}
 const document={hidden:false,documentElement:{},addEventListener:(name,fn)=>listeners.set(name,fn),removeEventListener:name=>listeners.delete(name)}
 const deps={ref:value=>({value}),shallowRef:value=>({value}),computed:fn=>({get value(){return fn()}}),watch:(sources,callback,opts)=>{const prev=read(sources);callbacks.push({sources,callback,prev});if(opts?.immediate)callback(prev)},onMounted:fn=>mount=fn,onBeforeUnmount:fn=>dispose=fn,
  ID:'audio_visualizer',usePlayer:()=>player,dispatch:(id,action,params,signal)=>{const d=deferred();calls.push({...d,id,action,params,signal});return d.promise},createSpectrumRequest,observedPosition,drawSpectrum:(ctx,w,h,data,position)=>painted.push({data,position}),
  document,window:{devicePixelRatio:2},performance:{now:()=>now},getComputedStyle:()=>({getPropertyValue:()=> '#333'}),requestAnimationFrame:fn=>{frames.set(++sequence,fn);return sequence},cancelAnimationFrame:id=>frames.delete(id),ResizeObserver:class{observe(){}disconnect(){disconnected++}},MutationObserver:class{observe(){}disconnect(){disconnected++}}}
 const setup=new Function(...Object.keys(deps),source+'\nreturn {canvas,visible,observation}')(...Object.values(deps))
 setup.canvas.value={getBoundingClientRect:()=>({width:800,height:400}),getContext:()=>({setTransform(){}})}
 const settle=async()=>{await Promise.resolve();await Promise.resolve();update()}
 assert.equal(calls.length,0);mount();update();assert.equal(calls.length,1)
 calls[0].resolve(response('a'));await settle();assert.ok(setup.observation.value.data);assert.equal(frames.size,1)
 player.playing=false;update();assert.equal(frames.size,0)
 player.position=.025;update();assert.equal(painted.at(-1).position,.025);assert.equal(calls.length,1)
 player.playbackTarget='native';player.playing=true;update();assert.equal(calls.length,1);assert.equal(frames.size,1)
 now=2000;const [id,run]=frames.entries().next().value;frames.delete(id);run(now);assert.equal(frames.size,0)
 player.position=.05;update();assert.equal(frames.size,1)
 player.current={id:'b'};update();assert.equal(calls.length,2);assert.equal(setup.observation.value.data,null)
 document.hidden=true;listeners.get('visibilitychange')();update();assert.ok(calls[1].signal.aborted);assert.equal(frames.size,0)
 calls[1].resolve(response('b'));await settle();assert.equal(setup.observation.value.data,null)
 document.hidden=false;listeners.get('visibilitychange')();update();assert.equal(calls.length,3)
 dispose();update();assert.ok(calls[2].signal.aborted);assert.equal(frames.size,0);assert.equal(disconnected,2);assert.equal(listeners.size,0)
 calls[2].resolve(response('b'));await settle();assert.equal(setup.observation.value.data,null)
})
