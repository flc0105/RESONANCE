const khz=rate=>rate>0?`${rate/1000} kHz`:''
const join=parts=>parts.filter(Boolean).join(' · ')
export function nativeOutputLabel(runtime){return join(['Native',khz(runtime?.hardware?.rate)])}
export function nativeOutputStatus(runtime){return runtime?.bitPerfect===true?'Bit-perfect':runtime?.exclusive?'Exclusive':''}
// Use the existing Signal Path palette: confirmed unchanged, known processing,
// or insufficient evidence. OUTPUT is the end-to-end verdict, not a DAC fault.
const known=n=>Number.isFinite(n)&&n>0
const compare=(a,b)=>known(a)&&known(b)?a===b:null
const precision=format=>({s16:16,s32:32,float:24,double:53})[format?.replace(/p$/,'')]
const sufficient=(bits,format)=>known(bits)&&known(precision(format))?precision(format)>=bits:null
const tone=checks=>checks.includes(false)?'conversion':checks.every(x=>x===true)?'good':'neutral'
const lossless=new Set(['FLAC','ALAC','WAV','AIFF','APE','WAVPACK'])
export function nativeSignalPath(track,runtime,volume){
 const src=track?join([track.codec||'PCM',join([track.bits?`${track.bits} bit`:'',khz(track.rate)]).replace(' · ',' / ')]):'—'
 const decoded=runtime?.source,out=runtime?.output,hw=runtime?.hardware,phys=hw?.physical
 const gain=volume===0?'−∞ dB':Number.isFinite(volume)&&volume>0?`${(60*Math.log10(volume)).toFixed(1)} dB`:'—'
 const driver=runtime?.driver==='coreaudio_exclusive'?'CoreAudio Exclusive':runtime?.driver==='coreaudio'?'CoreAudio':runtime?.driver||'Idle'
 const confirmed=runtime?.bitPerfect===true
 const decoderTone=confirmed?'good':tone([compare(track?.rate,decoded?.samplerate),compare(track?.channels,decoded?.['channel-count']),sufficient(track?.bits,decoded?.format),lossless.has(track?.codec?.toUpperCase())?true:null])
 const outputPrecision=lossless.has(track?.codec?.toUpperCase())?track?.bits:precision(decoded?.format)
 const nativeTone=confirmed?'good':tone([compare(decoded?.samplerate,out?.samplerate),compare(decoded?.['channel-count'],out?.['channel-count']),decoded?.channels&&out?.channels?decoded.channels===out.channels:null,sufficient(outputPrecision,out?.format)])
 return [
  {label:'SOURCE',title:src,detail:track?'Original':'',tone:track&&(track.codec||known(track.rate))?'good':'neutral'},
  {label:'DECODER',title:runtime?(decoded?join(['PCM',decoded.format,khz(decoded.samplerate)]):'—'):'Idle',detail:runtime?'mpv':'',tone:decoderTone},
  {label:'VOLUME',title:runtime?join([Number.isFinite(volume)?`${Math.round(volume*100)}%`:'',gain]):'—',detail:runtime?'Software Volume':'',tone:runtime&&Number.isFinite(volume)?volume===1?'good':'conversion':'neutral'},
  {label:'NATIVE',title:driver,detail:join([khz(out?.samplerate),out?.format,out?.channels]),tone:nativeTone},
  {label:'OUTPUT',title:hw?.name||'—',detail:join([khz(hw?.rate),phys?.pcm&&phys.bits?`${phys.bits} bit ${phys.float?'Float':'PCM'}`:'',phys?.channels?`${phys.channels} ch`:'',runtime?(runtime.exclusive?'Exclusive':'Shared'):'',runtime?.bitPerfect===true?'Bit-perfect':runtime?.bitPerfect===false?'Not Bit-perfect':runtime?'Bit-perfect 未知':'']),tone:confirmed?'good':runtime?.bitPerfect===false?'conversion':'neutral'}
 ]
}
