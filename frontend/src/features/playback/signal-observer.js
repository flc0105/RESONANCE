import {probeOutput,describeSignalPath} from './audio-diagnostics.js'
import {nativeSignalPath} from './native-diagnostics.js'
import {classifySpec} from './signal-spec.js'
import {fileSize} from './stream-quality.js'

// A measurement is not a playback command. Reuse the execution identity to
// reject a result when the transport changes, even if it is paused again.
let measuring=false
export function canMeasureOutput(state){return !!state?.active&&state.paused&&!state.playing&&!state.loading&&!state.preparing&&!state.wantPlay}
export async function measureOutput(read,probe=probeOutput){
 if(measuring)return null
 let before
 try{before=read()}catch{return null}
 if(!canMeasureOutput(before))return null
 measuring=true
 try{const result=await probe(),after=read();return canMeasureOutput(after)&&before.revision===after.revision?result:null}
 catch{return null}
 finally{measuring=false}
}
const transfer=resource=>{
  if(!resource?.stream)return null
  const source=resource.source?.size,stream=resource.stream.size
  return {sourceSize:fileSize(source),streamSize:fileSize(stream),sizeChange:source?(stream<=source?'减少 ':'增加 ')+Math.abs((1-stream/source)*100).toFixed(1)+'%':'未知',cache:resource.mode==='local'?'离线下载':resource.transport==='temporary'?'播放缓存':resource.mode==='transcoded'?(resource.cache_hit?'命中缓存':'已转码完成'):'无需转码'}
 }
export function signalPath(player,track,isCurrent,diagnostic){
 const qualityPanel=player.playbackTarget==='browser'
 try{
  const facts=player.diagnosticFacts(diagnostic?.snapshot),codecs=diagnostic?.codecs
  if(!qualityPanel){
   const valid=isCurrent&&facts.valid,rt=valid?facts.runtime:null,runtime=rt?{...rt,sourceSpec:classifySpec(rt.sourceSpec,codecs)}:null
   return {nodes:nativeSignalPath(classifySpec(track,codecs),runtime,{playing:isCurrent&&facts.playing,stale:valid&&diagnostic?.stale,updating:!valid&&(!diagnostic?.stale||!!diagnostic?.snapshot)}),qualityPanel,transfer:null}
  }
  const raw=isCurrent?facts.resource:null,resource=raw?{...raw,source:classifySpec(raw.source,codecs),stream:classifySpec(raw.stream,codecs)}:null
  return {nodes:describeSignalPath({track:classifySpec(track,codecs),resource,player:facts.player,isCurrent,offline:facts.offline,output:diagnostic?.snapshot,probe:diagnostic?.probe}),qualityPanel,transfer:isCurrent?transfer(raw):null}
 }catch{return {nodes:[],qualityPanel,transfer:null}}
}

// One request at a time; a visible page owns the abort signal and the timer.
export function pollSignal(read,accept,signal,{delay=1000,schedule=setTimeout,cancel=clearTimeout}={}){
 let timer=null,pending=false
 const stop=()=>{if(timer!==null)cancel(timer);timer=null}
 async function refresh(){
  if(signal.aborted||pending)return
  stop();pending=true
  let value=null
  try{value=await read(signal)}catch{/* A failed diagnostic is only a missing observation. */}
  finally{pending=false}
  if(signal.aborted)return
  accept(value)
  timer=schedule(refresh,delay)
 }
 signal.addEventListener('abort',stop,{once:true})
 void refresh()
 return refresh
}
