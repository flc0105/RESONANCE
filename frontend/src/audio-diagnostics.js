// Probe the default output preference without connecting the playback element.
const positive=value=>Number.isFinite(value)&&value>0?value:null
export async function probeOutput(env=globalThis){
 const Context=env.AudioContext||env.webkitAudioContext
 if(!Context)return null
 let context
 try{
  context=new Context()
  return {sampleRate:positive(context.sampleRate),maxChannels:positive(context.destination?.maxChannelCount),baseLatency:positive(context.baseLatency),outputLatency:positive(context.outputLatency)}
 }catch{return null}
 finally{if(context)try{await context.close()}catch{}}
}

// Only observe while Signal Path is inspecting the current track. Ignore late probes.
export function observeOutput(onResult,env=globalThis){
 let revision=0,disposed=false
 async function refresh(){
  if(disposed)return
  const current=++revision
  const result=await probeOutput(env)
  if(!disposed&&current===revision)onResult(result)
 }
 const devices=env.navigator?.mediaDevices
 devices?.addEventListener?.('devicechange',refresh)
 env.addEventListener?.('focus',refresh)
 return {refresh,dispose(){
  disposed=true;revision++
  devices?.removeEventListener?.('devicechange',refresh)
  env.removeEventListener?.('focus',refresh)
 }}
}

export function describeBrowser(browser,playing){
 const support=({probably:'预计支持（probably）',maybe:'可能支持（maybe）'})[browser.support]||'未确认'
 const readiness=playing&&browser.ready>=3?'正在播放':browser.ready>=3?'可播放数据已就绪':browser.ready===2?'当前媒体数据已就绪':browser.ready===1?'元数据已就绪':'等待媒体数据'
 return `格式支持：${support} · ${readiness}`
}

export function describeOutput(probe,streamRate,deviceKnown){
 const parts=[]
 if(deviceKnown)parts.push('浏览器报告的设备名称')
 if(probe?.sampleRate)parts.push(`设备首选采样率 ${probe.sampleRate/1000} kHz（Web Audio）`)
 if(probe?.maxChannels)parts.push(`最大 ${probe.maxChannels} ch`)
 if(probe?.baseLatency)parts.push(`基础延迟 ${(probe.baseLatency*1000).toFixed(2)} ms`)
 if(probe?.outputLatency)parts.push(`输出延迟 ${(probe.outputLatency*1000).toFixed(2)} ms`)
 if(probe?.sampleRate&&Number(streamRate)>0&&probe.sampleRate!==Number(streamRate))parts.push('与 STREAM 采样率不同，可能重采样')
 if(!probe?.sampleRate)parts.push('设备首选采样率未知')
 parts.push(deviceKnown?'实际硬件规格未知':'实际设备或硬件输出规格未知')
 return parts.join(' · ')
}
