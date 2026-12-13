import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
const src=await readFile(new URL('../frontend/src/features/playback/waveform.js',import.meta.url),'utf8')
const code=src.replace(/^import .*\n/gm,'').replace(/^export /gm,'')+'\nreturn {seekBarStyle,useWaveform,waveformPath,compactWaveformPath}'
const tick=()=>new Promise(resolve=>setImmediate(resolve))
function setup(initial, api){
  const storage=new Map(initial?[['resonance.seekBarStyle',initial]]:[]),disposers=[]
  function ref(value){const watchers=[];return {watchers,get value(){return value},set value(v){if(v===value)return;value=v;for(const f of watchers)f(v)}}}
  const watch=(r,cb,opts)=>{r.watchers.push(cb);if(opts?.immediate)cb(r.value)}
  const localStorage={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)}
  const result=new Function('ref','shallowRef','watch','onScopeDispose','localStorage','api','setTimeout',code)(ref,ref,watch,fn=>disposers.push(fn),localStorage,api,fn=>queueMicrotask(fn))
  return {...result,ref,storage,disposers}
}
test('ordinary style is default and stored preference is restored',()=>{
 const a=setup(null,()=>assert.fail('unrequested analysis'));assert.equal(a.seekBarStyle.value,'default');a.useWaveform(a.ref(null));a.seekBarStyle.value='waveform';assert.equal(a.storage.get('resonance.seekBarStyle'),'waveform');assert.equal(setup('waveform').seekBarStyle.value,'waveform');assert.equal(setup('bad').seekBarStyle.value,'default')
})
test('both seekbars share the request; old response and disabled style cannot replace current data',async()=>{
 const calls=[];const a=setup('waveform',(path,method,data,signal)=>new Promise(resolve=>calls.push({path,signal,resolve})))
 const wanted=a.ref('first');const one=a.useWaveform(wanted),two=a.useWaveform(wanted);assert.equal(one,two);assert.equal(calls.length,1)
 wanted.value='next';assert.equal(calls.length,2);assert.equal(calls[0].signal.aborted,true);calls[1].resolve({levels:[0,255]});await tick();calls[0].resolve({levels:[100]});await tick();assert.deepEqual(one.value,{id:'next',levels:[0,255]})
 wanted.value=null;assert.equal(one.value,null);assert.equal(calls[1].signal.aborted,true)
})
test('busy retries only; invalid response or failure uses ordinary seekbar',async()=>{
 let calls=0;const a=setup('waveform',async()=>{calls++;if(calls===1)throw Object.assign(new Error(),{status:503});return {levels:[1,255]}});const one=a.useWaveform(a.ref('x'));await tick();assert.equal(calls,2);assert.deepEqual(one.value.levels,[1,255])
 const b=setup('waveform',async()=>({levels:[-1]}));assert.equal(b.useWaveform(b.ref('x')).value,null);await tick();assert.equal(b.useWaveform(b.ref('x')).value,null)
 const c=setup('waveform',async()=>{throw new Error('network')});const w=c.useWaveform(c.ref('x'));await tick();assert.equal(w.value,null)
})
test('last mounted consumer disposal cancels pending data',async()=>{
 let signal,resolve;const a=setup('waveform',(p,m,d,s)=>{signal=s;return new Promise(r=>resolve=r)});const w=a.useWaveform(a.ref('x'));a.useWaveform(a.ref('x'));a.disposers[0]();assert.equal(signal.aborted,false);a.disposers[1]();assert.equal(signal.aborted,true);resolve({levels:[255]});await tick();assert.equal(w.value,null)
})
test('energy pooling gives rounded narrow bars and preserves dynamic contrast',()=>{
 const a=setup();const d=a.waveformPath([0,0,64,64,255,255],3);assert.equal((d.match(/M/g)||[]).length,3);assert.equal((d.match(/Q/g)||[]).length,12);assert.match(d,/M166.67 15.25/);assert.match(d,/M500.00 12.24/);assert.match(d,/M833.33 1.00/);assert.doesNotMatch(d,/NaN|Infinity/)
 const flat=a.waveformPath([0,255,64,64],2);assert.match(flat,/M250.00 1.00/);assert.match(flat,/M750.00 10.68/)
 assert.equal(a.waveformPath([],100),'')
})
test('shared seekbar keeps native input, no offline request, and settings use shared preference',async()=>{
 const seek=await readFile(new URL('../frontend/src/features/playback/components/SeekBar.vue',import.meta.url),'utf8');const settings=await readFile(new URL('../frontend/src/features/settings/SettingsView.vue',import.meta.url),'utf8');assert.equal((seek.match(/type="range"/g)||[]).length,1);assert.match(seek,/getWorkspace\(\)\.online/);assert.match(seek,/@input="p\.seek\(\$event\.target\.value\)"/);assert.match(settings,/v-model="seekBarStyle"/)
})

test('compact waveform uses available pixels for thin bars and real detail',()=>{
 const a=setup(),levels=Array.from({length:512},(_,i)=>i%256)
 for(const width of [90,240,300,600,900,1800]){
  const d=a.compactWaveformPath(levels,width),count=Math.min(512,Math.floor(width/3))
  assert.equal((d.match(/M/g)||[]).length,count)
  // First bar center and right edge give half the drawn width in SVG units.
  const [,center,right]=d.match(/^M([\d.]+) [\d.]+H[\d.]+Q([\d.]+) /).map(Number)
  assert.ok(Math.abs((right-center)*2*width/1000-1.15)<.05)
  assert.doesNotMatch(d,/NaN|Infinity/)
 }
 assert.equal(a.compactWaveformPath([],600),'')
 assert.equal(a.compactWaveformPath(levels,0),'')
 assert.equal(a.compactWaveformPath(levels,NaN),'')
 assert.equal((a.compactWaveformPath([0,255],600).match(/M/g)||[]).length,2)
 assert.equal(a.waveformPath(levels,96),a.waveformPath(levels,96,.40))
})
test('compact waveform observes its track width while large keeps the original path',async()=>{
 const seek=await readFile(new URL('../frontend/src/features/playback/components/SeekBar.vue',import.meta.url),'utf8')
 const bar=await readFile(new URL('../frontend/src/features/playback/components/PlayerBar.vue',import.meta.url),'utf8')
 assert.match(seek,/props.large\?waveformPath\(levels,96\):compactWaveformPath\(levels,artWidth.value\)/)
 assert.match(seek,/new ResizeObserver\(measure\)/);assert.match(seek,/observer\?\.disconnect\(\)/)
 assert.doesNotMatch(bar,/\.player:has\(\.wave-seek\)/);assert.doesNotMatch(bar,/grid-template-columns/)
})
