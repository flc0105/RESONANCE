import {describeSpec,describeSource,isLosslessSource,isLossySource,sourceLossless,sourceSample,sourcePrecision,sampleFormat,codec,khz,join} from './signal-spec.js'
export function nativeOutputLabel(runtime){return join(['Native',khz(runtime?.hardware?.rate)])}
export function nativeOutputStatus(runtime){try{if(nativeFidelity(runtime?.sourceSpec,runtime)===true)return 'Bit-perfect'}catch{/* An unavailable diagnostic cannot affect playback. */}return runtime?.exclusive?'Exclusive':''}
// PCM container width is not the source's effective precision.
const known=n=>Number.isFinite(n)&&n>0
const compare=(a,b)=>known(a)&&known(b)?a===b:null
const precision=params=>params?.sample?.precision
const sameLayout=(a,b)=>Array.isArray(a)&&a.length&&Array.isArray(b)&&b.length?a.length===b.length&&a.every((v,i)=>v===b[i]):null
const sufficient=(bits,capacity)=>known(bits)&&known(capacity)?capacity>=bits:null
const tone=checks=>checks.includes(false)?'conversion':checks.every(x=>x===true)?'good':'neutral'
const pcm=params=>params?.sample?describeSpec({codec:params.sample.float?'PCM Float':'PCM',bits:params.sample.bits,rate:params.samplerate}):join([params?.format,khz(params?.samplerate)])||'—'
const channels=n=>known(n)?`${n} ch`:''
const processing=(title,detail,icon='conversion')=>({label:'PROCESSING',title,detail,icon,tone:'conversion'})
function changes(a,b,bits,capacity){
 const nodes=[]
 if(compare(a?.samplerate,b?.samplerate)===false)nodes.push(processing('Resampling',`${a.samplerate/1000} → ${khz(b.samplerate)}`))
 if(sufficient(bits,capacity)===false)nodes.push(processing('Bit Depth Reduction',`${bits} → ${capacity} bit`))
 if(compare(a?.['channel-count'],b?.['channel-count'])===false)nodes.push(processing('Channel Conversion',`${a['channel-count']} → ${b['channel-count']} ch`))
 else if(sameLayout(a?.layout,b?.layout)===false)nodes.push(processing('Channel Conversion',`${a.channels} → ${b.channels}`))
 return nodes
}
// mpv's public channel representation; only normalize the common named
// layouts and explicit standard speaker sequences. Unknown stays unknown.
const layouts={mono:['FC'],stereo:['FL','FR'],'2.1':['FL','FR','LFE'],'5.1':['FL','FR','FC','LFE','BL','BR'],'5.1(side)':['FL','FR','FC','LFE','SL','SR'],'7.1':['FL','FR','FC','LFE','BL','BR','SL','SR']}
const speakerIds=new Set('FL FR FC LFE BL BR FLC FRC BC SL SR TC TFL TFC TFR TBL TBC TBR DL DR WL WR SDL SDR LFE2 TSL TSR BFC BFL BFR'.split(' '))
export function channelLayout(value){
 if(typeof value==='string'&&Object.hasOwn(layouts,value))return layouts[value]
 const ids=Array.isArray(value)?value:typeof value==='string'?value.toUpperCase().split(/[-+]/):[]
 return ids.length&&ids.every(id=>speakerIds.has(id))&&new Set(ids).size===ids.length?ids:null
}
function sourceLayout(track,decoded){
 const raw=track?.layout??track?.channel_layout
 if(raw!=null&&raw!=='')return channelLayout(raw)
 // FLAC defines mono/stereo channel assignments. Only use the conventional
 // assignment if the decoder reports it too; never infer arbitrary layouts
 // from channel count alone. This is a host-path inference, not a measurement.
 if(codec(track)==='FLAC'){
  const conventional=track.channels===1?layouts.mono:track.channels===2?layouts.stereo:null
  if(sameLayout(conventional,decoded?.layout)===true)return conventional
 }
 return null
}
const observed=params=>params?{...params,sample:sampleFormat(params.format),layout:channelLayout(params.channels)}:null
const fourcc=value=>[...value].reduce((n,c)=>n*256+c.charCodeAt(0),0)
const lossyTransport=new Set([fourcc('blue'),fourcc('blea')])
const hostTransport=new Set([fourcc('usb '),fourcc('bltn')])
function sourceFacts(track,runtime){
 const indexed=runtime?.sourceSpec?{...track,...runtime.sourceSpec}:track
 const decoded=observed(runtime?.source)
 return {...indexed,lossless:sourceLossless(indexed),precision:sourcePrecision(indexed),sample:sourceSample(indexed),layout:sourceLayout(indexed,decoded)}
}
// Preserve every v334 fidelity check, but run only in presentation. This
// verdict is never sent back to the playback engine or used to accept output.
export function nativeFidelity(track,runtime){
 if(!runtime)return null
 track=sourceFacts(track,runtime)
 const hw=runtime.hardware||{},src=observed(runtime.source)||{},out=observed(runtime.output)||{},phys=hw.physical||{},virtual=hw.virtual||{}
 if(track.lossless===false||lossyTransport.has(hw.transport))return false
 const gain=[[runtime.volume,100],[runtime.mute,false],[runtime.speed,1],[runtime.speedCorrection,1]]
 if(gain.some(([v,w])=>v!=null&&v!==w))return false
 const rates=[track.rate,src.samplerate,out.samplerate,hw.rate,phys.rate,virtual.rate]
 const counts=[track.channels,src['channel-count'],out['channel-count'],phys.channels,virtual.channels]
 const ls=[track.layout,src.layout,out.layout],knownLayouts=ls.filter(Boolean)
 const widths=[precision(src),precision(out),phys.precision,virtual.precision]
 if(new Set(rates.filter(known)).size>1||new Set(counts.filter(known)).size>1||knownLayouts.some(v=>sameLayout(v,knownLayouts[0])===false))return false
 if(track.lossless===true&&known(track.precision)&&widths.some(v=>known(v)&&v<track.precision))return false
 if(runtime.driver!=='coreaudio_exclusive'||!runtime.exclusive||runtime.targetMatch!==true||!phys.pcm||!virtual.pcm||!hostTransport.has(hw.transport))return null
 if(track.lossless!==true||!known(track.precision)||![...rates,...counts,...widths].every(known)||ls.some((v,i)=>!v||v.length!==counts[i])||gain.some(([v])=>v==null))return null
 if(track.sample?.float&&[src.sample,out.sample,virtual,phys].some(f=>f?.float!==true))return null
 return true
}
export function nativeSignalPath(track,runtime){
 const fidelity=nativeFidelity(track,runtime)
 track=sourceFacts(track,runtime)
 const decoded=observed(runtime?.source),out=observed(runtime?.output),hw=runtime?.hardware,phys=hw?.physical
 const driver=runtime?.driver==='coreaudio_exclusive'?'CoreAudio Exclusive':runtime?.driver==='coreaudio'?'CoreAudio Shared':runtime?.driver||'Idle'
 const lossy=isLossySource(track),lossless=isLosslessSource(track),confirmed=fidelity===true&&!lossy
 const decoderTone=confirmed?'good':tone([compare(track?.rate,decoded?.samplerate),compare(track?.channels,decoded?.['channel-count']),sameLayout(track?.layout,decoded?.layout),lossless?sufficient(track?.precision,precision(decoded)):null])
 const outputPrecision=lossless?track?.precision:precision(decoded)
 const nativeTone=confirmed?'good':tone([compare(decoded?.samplerate,out?.samplerate),compare(decoded?.['channel-count'],out?.['channel-count']),sameLayout(decoded?.layout,out?.layout),sufficient(outputPrecision,precision(out))])
 const source=describeSource(track)
 const nodes=[source,{label:'DECODER',title:decoded?pcm(decoded):runtime?'—':'Idle',detail:runtime?'mpv':'',tone:decoderTone}]
 // Only observed mpv gain is evidence; no slider percentage or unity-gain node.
 if(runtime?.mute===true||runtime?.volume===0)nodes.push(processing('Volume Adjustment','Muted','volume'))
 else if(known(runtime?.volume)&&runtime.volume!==100)nodes.push(processing('Volume Adjustment',`≈ ${(60*Math.log10(runtime.volume/100)).toFixed(1)} dB`,'volume'))
 if(decoded&&out)nodes.push(...changes(decoded,out,outputPrecision,precision(out)))
 const sameFormat=decoded&&out&&decoded.sample?.bits===out.sample?.bits&&decoded.sample?.float===out.sample?.float&&compare(decoded.samplerate,out.samplerate)===true&&compare(decoded['channel-count'],out['channel-count'])===true&&sameLayout(decoded.layout,out.layout)===true
 const outDetail=out&&(!sameFormat||nativeTone!=='good')?join([pcm(out),channels(out['channel-count'])]):''
 nodes.push({label:'NATIVE',title:driver,detail:outDetail,tone:nativeTone})
 const hardwareRate=known(phys?.rate)?phys.rate:hw?.rate
 const hardwareSpec=phys?.pcm?describeSpec({codec:phys.float?'PCM Float':'PCM',bits:phys.bits,rate:phys.rate}):khz(hardwareRate)
 if(out&&phys?.pcm){
  const physical={samplerate:phys.rate,'channel-count':phys.channels}
  const bits=known(outputPrecision)&&known(precision(out))?Math.min(outputPrecision,precision(out)):undefined
  nodes.push(...changes(out,physical,bits,phys.precision))
 }
 const converted=nodes.some(n=>n.tone==='conversion'&&n.label!=='SOURCE')
 nodes.push({label:'OUTPUT',title:hw?.name||'—',detail:join([hardwareSpec==='—'?'':hardwareSpec,channels(phys?.channels),phys?.pcm&&!known(phys.rate)&&known(hw?.rate)?`Nominal ${khz(hw.rate)}`:'',confirmed&&!converted?'Bit-perfect':'']),tone:lossy||converted||fidelity===false?'conversion':confirmed?'good':'neutral'})
 // A preview track has no running output; do not propagate its source verdict.
 if(!runtime)nodes.at(-1).tone='neutral'
 return nodes
}
