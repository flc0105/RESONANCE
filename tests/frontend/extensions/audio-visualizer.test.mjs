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

test('responsive renderer keeps 32 actual bands, fits its bounds and removes the report grid',()=>{
 const palette={muted:'#999',high:'#fff',mid:'#5cf',low:'#555',tip:'#fff'}
 for(const [width,height,labelCount] of [[210,132,3],[240,160,3],[320,190,5],[500,240,5],[900,340,9]]){
  const bars=[],labels=[];let gridLines=0
  const gradient={addColorStop(){}}
  const ctx={clearRect(){},fillText(text,x,y){labels.push({text,x,y,align:this.textAlign})},setLineDash(){throw Error('grid must not be drawn')},beginPath(){},moveTo(){},lineTo(){gridLines++},stroke(){},createLinearGradient:()=>gradient,roundRect(x,y,w,h){bars.push({x,y,w,h})},fill(){},fillRect(){}}
  drawSpectrum(ctx,width,height,decodeSpectrum(response('a'),'a'),.05,palette)
  assert.equal(bars.length,32);assert.equal(labels.length,labelCount);assert.equal(gridLines,0)
  assert.ok(bars.every(({x,y,w,h})=>x>=0&&x+w<=width&&y>=18&&y+h<=height-27))
  assert.ok(bars.every(({y})=>Math.abs(y-Math.max(18,Math.min(30,height*.09)))<1e-9))
  assert.ok(bars.every((bar,i)=>!i||bar.x>bars[i-1].x+bars[i-1].w))
  assert.ok(labels.every(({x,y})=>x>=0&&x<=width&&y>=0&&y<height))
  assert.equal(labels[0].text,'50 Hz');assert.equal(labels.at(-1).text,'16k')
  drawSpectrum(ctx,width,height,null,0,palette);assert.equal(bars.length,32)
  drawSpectrum(ctx,width,height,decodeSpectrum(response('a'),'a'),0,palette);assert.equal(bars.length,32)
 }
})

test('display range is -80 to -15 dBFS without changing the decoded matrix or exceeding the plot',()=>{
 const data=decodeSpectrum(response('a'),'a'),bars=[]
 const ctx={clearRect(){},fillText(){},beginPath(){},createLinearGradient:()=>({addColorStop(){}}),roundRect(x,y,w,h){bars.push(h)},fill(){},fillRect(){}}
 const palette={muted:'#999',high:'#fff',mid:'#aaa',low:'#555',tip:'#fff'},height=200,plot=height-27-18
 drawSpectrum(ctx,600,height,data,.025,palette)
 assert.equal(bars.length,32);assert.ok(Math.abs(bars[0]/(plot*.5)-80/65)<1e-10)
 assert.equal(bandValue(data,.025,0),.5)
 bars.length=0;drawSpectrum(ctx,600,height,data,.05*65/80,palette);assert.ok(Math.abs(bars[0]-plot)<1e-10)
 bars.length=0;drawSpectrum(ctx,600,height,data,.05,palette);assert.equal(bars[0],plot)
 bars.length=0;drawSpectrum(ctx,600,height,data,0,palette);assert.equal(bars.length,0)
})

test('visualizer layout uses actual content width and retains the fixed amplitude reference',async()=>{
 const source=await readFile(new URL('../../../frontend/src/extensions/audio_visualizer/VisualizerPage.vue',import.meta.url),'utf8')
 assert.match(source,/container-type:inline-size/);assert.match(source,/@container \(max-width:520px\)/)
 assert.match(source,/grid-template-columns:auto minmax\(0,1fr\)/)
 assert.match(source,/−80 to −15 dBFS/);assert.match(source,/32 bands · 50 Hz–16 kHz/)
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
 const callbacks=[],listeners=new Map(),frames=new Map(),calls=[],painted=[];let mount,dispose,resize,width=800,sequence=0,now=1000,disconnected=0
 const read=s=>s.map(item=>typeof item==='function'?item():item.value)
 const update=()=>{for(const w of callbacks){const next=read(w.sources);if(next.some((v,i)=>v!==w.prev[i])){w.prev=next;w.callback(next)}}}
 const document={hidden:false,documentElement:{},addEventListener:(name,fn)=>listeners.set(name,fn),removeEventListener:name=>listeners.delete(name)}
 const deps={ref:value=>({value}),shallowRef:value=>({value}),computed:fn=>({get value(){return fn()}}),watch:(sources,callback,opts)=>{const prev=read(sources);callbacks.push({sources,callback,prev});if(opts?.immediate)callback(prev)},onMounted:fn=>mount=fn,onBeforeUnmount:fn=>dispose=fn,
  ID:'audio_visualizer',usePlayer:()=>player,dispatch:(id,action,params,signal)=>{const d=deferred();calls.push({...d,id,action,params,signal});return d.promise},createSpectrumRequest,observedPosition,drawSpectrum:(ctx,w,h,data,position)=>painted.push({data,position}),
  document,window:{devicePixelRatio:2},performance:{now:()=>now},getComputedStyle:()=>({getPropertyValue:()=> '#333'}),requestAnimationFrame:fn=>{frames.set(++sequence,fn);return sequence},cancelAnimationFrame:id=>frames.delete(id),ResizeObserver:class{constructor(fn){resize=fn}observe(){}disconnect(){disconnected++}},MutationObserver:class{observe(){}disconnect(){disconnected++}}}
 const setup=new Function(...Object.keys(deps),source+'\nreturn {canvas,visible,observation}')(...Object.values(deps))
 setup.canvas.value={getBoundingClientRect:()=>({width,height:400}),getContext:()=>({setTransform(){}})}
 const settle=async()=>{await Promise.resolve();await Promise.resolve();update()}
 assert.equal(calls.length,0);mount();update();assert.equal(calls.length,1)
 calls[0].resolve(response('a'));await settle();assert.ok(setup.observation.value.data);assert.equal(frames.size,1)
 // Opening and closing the shell sidebar resizes the existing canvas, not its data lifecycle.
 const initialData=setup.observation.value.data;for(const next of [460,800]){width=next;resize();assert.equal(setup.canvas.value.width,next*2);assert.equal(setup.observation.value.data,initialData);assert.equal(calls.length,1);assert.equal(frames.size,1)}
 // A rounded 60 Hz clock should not unintentionally skip every other frame.
 const startPaints=painted.length
 const runFrame=at=>{now=at;const [id,run]=frames.entries().next().value;frames.delete(id);run(now)}
 for(let i=1;i<=24;i++)runFrame(1000+Math.round(i*1000/60*10)/10)
 assert.equal(painted.length-startPaints,24)
 player.position=.001;update()
 const fastStart=now,fastPaints=painted.length
 for(let i=1;i<=48;i++)runFrame(fastStart+Math.round(i*1000/120*10)/10)
 assert.equal(painted.length-fastPaints,24)
 player.playing=false;update();assert.equal(frames.size,0)
 player.position=.025;update();assert.equal(painted.at(-1).position,.025);assert.equal(calls.length,1)
 player.playbackTarget='native';player.playing=true;update();assert.equal(calls.length,1);assert.equal(frames.size,1)
 now+=600;const [id,run]=frames.entries().next().value;frames.delete(id);run(now);assert.equal(frames.size,0)
 player.position=.05;update();assert.equal(frames.size,1)
 player.current={id:'b'};update();assert.equal(calls.length,2);assert.equal(setup.observation.value.data,null)
 document.hidden=true;listeners.get('visibilitychange')();update();assert.ok(calls[1].signal.aborted);assert.equal(frames.size,0)
 calls[1].resolve(response('b'));await settle();assert.equal(setup.observation.value.data,null)
 document.hidden=false;listeners.get('visibilitychange')();update();assert.equal(calls.length,3)
 dispose();update();assert.ok(calls[2].signal.aborted);assert.equal(frames.size,0);assert.equal(disconnected,2);assert.equal(listeners.size,0)
 calls[2].resolve(response('b'));await settle();assert.equal(setup.observation.value.data,null)
})
