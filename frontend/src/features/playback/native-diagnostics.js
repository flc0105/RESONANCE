import {describeSpec,describeSource,isLosslessSource,isLossySource,khz,join} from './signal-spec.js'
export function nativeOutputLabel(runtime){return join(['Native',khz(runtime?.hardware?.rate)])}
export function nativeOutputStatus(runtime){return runtime?.bitPerfect===true?'Bit-perfect':runtime?.exclusive?'Exclusive':''}
// PCM container width is not the source's effective precision.
const known=n=>Number.isFinite(n)&&n>0
const compare=(a,b)=>known(a)&&known(b)?a===b:null
const formatOf=format=>({u8:[8,8],s16:[16,16],s32:[32,32],float:[32,24],double:[64,53]})[format?.replace(/p$/,'')]
const precision=format=>formatOf(format)?.[1]
const sufficient=(bits,capacity)=>known(bits)&&known(capacity)?capacity>=bits:null
const tone=checks=>checks.includes(false)?'conversion':checks.every(x=>x===true)?'good':'neutral'
const pcm=(format,rate)=>describeSpec({codec:format==='float'||format==='floatp'||format==='double'||format==='doublep'?'PCM Float':'PCM',bits:formatOf(format)?.[0],rate})
const channels=n=>known(n)?`${n} ch`:''
const processing=(title,detail,icon='conversion')=>({label:'PROCESSING',title,detail,icon,tone:'conversion'})
function changes(a,b,bits,capacity){
 const nodes=[]
 if(compare(a?.samplerate,b?.samplerate)===false)nodes.push(processing('Resampling',`${a.samplerate/1000} → ${khz(b.samplerate)}`))
 if(sufficient(bits,capacity)===false)nodes.push(processing('Bit Depth Reduction',`${bits} → ${capacity} bit`))
 if(compare(a?.['channel-count'],b?.['channel-count'])===false)nodes.push(processing('Channel Conversion',`${a['channel-count']} → ${b['channel-count']} ch`))
 else if(a?.channels&&b?.channels&&a.channels!==b.channels)nodes.push(processing('Channel Conversion',`${a.channels} → ${b.channels}`))
 return nodes
}
export function nativeSignalPath(track,runtime){
 const decoded=runtime?.source,out=runtime?.output,hw=runtime?.hardware,phys=hw?.physical
 const driver=runtime?.driver==='coreaudio_exclusive'?'CoreAudio Exclusive':runtime?.driver==='coreaudio'?'CoreAudio Shared':runtime?.driver||'Idle'
 const lossy=isLossySource(track),lossless=isLosslessSource(track),confirmed=runtime?.bitPerfect===true&&!lossy
 const decoderTone=confirmed?'good':tone([compare(track?.rate,decoded?.samplerate),compare(track?.channels,decoded?.['channel-count']),lossless?sufficient(track?.bits,precision(decoded?.format)):null])
 const outputPrecision=lossless?track?.bits:precision(decoded?.format)
 const nativeTone=confirmed?'good':tone([compare(decoded?.samplerate,out?.samplerate),compare(decoded?.['channel-count'],out?.['channel-count']),decoded?.channels&&out?.channels?decoded.channels===out.channels:null,sufficient(outputPrecision,precision(out?.format))])
 const source=describeSource(track)
 const nodes=[source,{label:'DECODER',title:decoded?pcm(decoded.format,decoded.samplerate):runtime?'—':'Idle',detail:runtime?'mpv':'',tone:decoderTone}]
 // Only observed mpv gain is evidence; no slider percentage or unity-gain node.
 if(runtime?.mute===true||runtime?.volume===0)nodes.push(processing('Volume Adjustment','Muted','volume'))
 else if(known(runtime?.volume)&&runtime.volume!==100)nodes.push(processing('Volume Adjustment',`≈ ${(60*Math.log10(runtime.volume/100)).toFixed(1)} dB`,'volume'))
 if(decoded&&out)nodes.push(...changes(decoded,out,outputPrecision,precision(out.format)))
 const sameFormat=decoded&&out&&decoded.format===out.format&&compare(decoded.samplerate,out.samplerate)===true&&compare(decoded['channel-count'],out['channel-count'])===true
 const outDetail=out&&(!sameFormat||nativeTone!=='good')?join([pcm(out.format,out.samplerate),channels(out['channel-count'])]):''
 nodes.push({label:'NATIVE',title:driver,detail:outDetail,tone:nativeTone})
 const hardwareRate=known(phys?.rate)?phys.rate:hw?.rate
 const hardwareSpec=phys?.pcm?describeSpec({codec:phys.float?'PCM Float':'PCM',bits:phys.bits,rate:phys.rate}):khz(hardwareRate)
 if(out&&phys?.pcm){
  const physical={samplerate:phys.rate,'channel-count':phys.channels}
  const bits=known(outputPrecision)&&known(precision(out.format))?Math.min(outputPrecision,precision(out.format)):undefined
  nodes.push(...changes(out,physical,bits,phys.float?Math.min(phys.bits,24):phys.bits))
 }
 const converted=nodes.some(n=>n.tone==='conversion'&&n.label!=='SOURCE')
 nodes.push({label:'OUTPUT',title:hw?.name||'—',detail:join([hardwareSpec==='—'?'':hardwareSpec,channels(phys?.channels),phys?.pcm&&!known(phys.rate)&&known(hw?.rate)?`Nominal ${khz(hw.rate)}`:'',confirmed&&!converted?'Bit-perfect':'']),tone:lossy||converted||runtime?.bitPerfect===false?'conversion':confirmed?'good':'neutral'})
 // A preview track has no running output; do not propagate its source verdict.
 if(!runtime)nodes.at(-1).tone='neutral'
 return nodes
}
