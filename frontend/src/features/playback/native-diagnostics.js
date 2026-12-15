import {describeSpec,describeSource,sourcePrecision,sourceSample,sampleFormat,khz,join} from './signal-spec.js'
export function nativeOutputLabel(runtime){return khz(runtime?.hardware?.rate)||'—'}

const known=n=>Number.isFinite(n)&&n>0
const channels=n=>known(n)?`${n} ch`:''
const pcm=p=>p?.sample?describeSpec({codec:p.sample.float?'PCM Float':'PCM Int',bits:p.sample.bits,rate:p.rate}):join([p?.format,khz(p?.rate)])||'—'
const mpvFormat=p=>p?{rate:p.samplerate,channels:p['channel-count'],format:p.format,sample:sampleFormat(p.format)}:null
const halFormat=p=>p?.pcm?{rate:p.rate,channels:p.channels,sample:typeof p.float==='boolean'&&known(p.bits)?{bits:p.bits,float:p.float,precision:p.precision}:null}:null
const processing=(title,detail)=>({label:'PROCESSING',title,detail,icon:'conversion',tone:'conversion'})
const complete=p=>known(p?.rate)&&known(p?.channels)&&known(p?.sample?.precision)

// Compare observed formats and carry the narrowest known precision capacity
// through wider containers. This describes format capacity, not sample values.
function changes(a,b,required,location){
 const nodes=[]
 const add=(title,detail,dimension)=>{const node=processing(title,detail);if(location)node.facts=[location(dimension)];nodes.push(node)}
 if(!a||!b)return {nodes,required:null}
 if(known(a.rate)&&known(b.rate)&&a.rate!==b.rate)add('Resampling',`${a.rate/1000} → ${khz(b.rate)}`,'rate')
 if(known(a.channels)&&known(b.channels)&&a.channels!==b.channels)add('Channel Conversion',`${a.channels} → ${b.channels} ch`,'channels')
 const x=a.sample,y=b.sample
 if(!known(x?.precision)||!known(y?.precision))return {nodes,required:null}
 // Float-to-float capacity is explicit; float-to-integer is a representation
 // change even when the integer width is large enough for the significand.
 const bits=known(required)?Math.min(required,x.precision):null
 const different=x.float!==y.float
 if(x.float&&y.float&&y.precision<x.precision)add('Precision Reduction',`${x.precision} → ${y.precision} effective bits`,'sample')
 else if(known(bits)&&bits>y.precision)add(different||x.float?'Precision Reduction':'Bit Depth Reduction',different||x.float?`${bits} → ${y.precision} effective bits`:`${bits} → ${y.precision} bit`,'sample')
 else if(different&&(x.float||!known(bits)))add('Sample Format Conversion',`${x.float?'Float':'Int'}${x.bits} → ${y.float?'Float':'Int'}${y.bits}`,'sample')
 else if(!known(bits)&&!different&&!x.float&&y.precision<x.precision)add('Sample Format Conversion',`Int${x.bits} → Int${y.bits} · precision unknown`,'sample')
 return {nodes,required:known(bits)?Math.min(bits,y.precision):null}
}
const fourcc=value=>[...value].reduce((n,c)=>n*256+c.charCodeAt(0),0)
const transportNames=new Map([['usb ','USB'],['blue','Bluetooth'],['blea','Bluetooth LE'],['bltn','Built-in'],['hdmi','HDMI'],['dprt','DisplayPort'],['airp','AirPlay']].map(([key,label])=>[fourcc(key),label]))
const formatDetail=p=>p?join([pcm(p),channels(p.channels)]):''
function outputDetails(runtime,out,virtual,physical){
 const hw=runtime?.hardware
 const transport=transportNames.get(hw?.transport)||(hw?.transport!=null?'Other':null)
 return [transport?`Transport: ${transport}`:'',out?`mpv output: ${formatDetail(out)}`:'',virtual?`Virtual: ${formatDetail(virtual)}`:'',physical?`Physical: ${formatDetail(physical)}`:'',known(hw?.rate)?`Nominal: ${khz(hw.rate)}`:'',runtime?.device&&!known(physical?.rate)&&known(hw?.rate)&&known(out?.rate)&&hw.rate!==out.rate?'Possible resampling · nominal rate':'',Number.isFinite(runtime?.volume)?`Player volume: ${runtime.volume}%`:'',runtime?.mute===true?'Muted':''].filter(Boolean)
}
export function nativeSignalPath(track,runtime,{playing=!!runtime,stale=false,updating=false}={}){
 const indexed=runtime?.sourceSpec?{...track,...runtime.sourceSpec}:track
 const source=describeSource(indexed),decoded=mpvFormat(runtime?.source),out=mpvFormat(runtime?.output),hw=runtime?.hardware,physical=halFormat(hw?.physical),virtual=halFormat(hw?.virtual)
 const idle=!playing?'Idle':updating?'Updating':'Format unavailable'
 const driver=runtime?.driver==='coreaudio_exclusive'?'CoreAudio Exclusive':runtime?.driver==='coreaudio'?'CoreAudio Shared':runtime?.driver||(!playing?'Idle':updating?'Updating':'Driver unknown')
 const srcBits=sourcePrecision(indexed),srcSample=sourceSample(indexed)
 const srcFormat={rate:indexed?.rate,channels:indexed?.channels,sample:known(srcBits)&&srcSample?{...srcSample,bits:indexed.bits,precision:srcBits}:null}
 const sourceChange=decoded?changes(srcFormat,decoded,srcBits):{nodes:[],required:null}
 const player=changes(decoded,out,sourceChange.required)
 // Only compare mpv and HAL when IPC confirmed the selected device. For a
 // partial virtual format, compare known endpoints per dimension, not per object.
 const bound=!!runtime?.device,alive=hw?.alive===true||hw?.alive===1,disconnected=hw?.alive===false||hw?.alive===0
 const bridge=virtual&&out?{rate:known(virtual.rate)?virtual.rate:out.rate,channels:known(virtual.channels)?virtual.channels:out.channels,sample:known(virtual.sample?.precision)?virtual.sample:out.sample}:virtual
 const systemA=bound&&!disconnected?changes(out,virtual||physical,player.required,()=>virtual?'mpv output → Virtual':'mpv output → Physical · virtual unavailable'):{nodes:[],required:null}
 const systemB=bound&&!disconnected&&virtual?changes(bridge,physical,known(virtual.sample?.precision)?systemA.required:player.required,dimension=>known(dimension==='sample'?virtual.sample?.precision:virtual[dimension])?'Virtual → Physical':'mpv output → Physical · intermediate field unavailable'):{nodes:[]}
 const bridgeIncomplete=!complete(virtual)
 const first=[...sourceChange.nodes.map(n=>({...n,detail:join([n.detail,'Source → Decoder'])})),...player.nodes]
 const system=[...systemA.nodes,...systemB.nodes]
 // A known Bluetooth transport is a warning, not a claim about its codec.
 // Preserve warnings from known upstream changes without a fidelity verdict.
 const wireless=hw?.transport===fourcc('blue')||hw?.transport===fourcc('blea')
 const outputWarning=playing&&bound&&alive&&(wireless||source.tone==='conversion'||first.length>0||system.length>0)
 const stageTone=(ready,nodes)=>!stale&&nodes.length?'conversion':!stale&&ready?'good':'neutral'
 const hardwareSpec=physical?formatDetail(physical):hw?.physical&&!hw.physical.pcm?'Non-PCM':hw?join([known(hw.rate)?`Nominal ${khz(hw.rate)}`:'','Output format unavailable']):playing&&!updating?'Output format unavailable':''
 const nodes=[source,
  {label:'DECODER',title:decoded?pcm(decoded):idle,detail:decoded?join(['mpv',channels(decoded.channels)]):'',tone:stageTone(complete(decoded)&&complete(srcFormat),sourceChange.nodes)},
  ...first,
  {label:'NATIVE',title:driver,detail:formatDetail(out),tone:stageTone(!!runtime?.driver&&complete(decoded)&&complete(out),player.nodes)},
  ...system,
  {label:'OUTPUT',title:disconnected?'Disconnected':hw?.name||(!playing?'Idle':updating?'Updating':'—'),detail:join([hardwareSpec,hw&&hw.alive==null?'Device status unknown':'',hw&&!bound?'Device binding unknown':'',hw&&!disconnected&&bridgeIncomplete?(virtual?'Virtual format incomplete':'Virtual format unavailable'):'',physical&&!complete(physical)?'Physical format incomplete':'']),tone:outputWarning?'conversion':stageTone(bound&&alive&&!!runtime?.driver&&complete(decoded)&&complete(out)&&complete(virtual)&&complete(physical),system),facts:outputDetails(runtime,out,virtual,physical)}]
 // Stale applies to the whole runtime observation, not the static SOURCE.
 return stale?nodes.map((node,i)=>i?{...node,tone:'neutral',detail:join([node.detail,'Stale'])}:node):nodes
}
