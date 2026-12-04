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

// One browser-session cache, independent of the Signal Path view. Only the
// playback startup path may call prepare(); a cache hit never delays play().
export function createOutputDiagnostics(env=globalThis){
 let result=null,fresh=false,generation=0,pending=null
 function invalidate(){generation++;fresh=false}
 env.navigator?.mediaDevices?.addEventListener?.('devicechange',invalidate)
 function prepare(){
  if(fresh)return null
  if(!pending){
   const current=generation
   pending=probeOutput(env).then(value=>{
    if(current===generation){result=value;fresh=true}
   }).finally(()=>{pending=null})
  }
  return pending
 }
 return {get result(){return result},get refreshPending(){return generation>0&&!fresh},prepare,invalidate}
}

export function describeBrowser(browser,playing){
 return playing&&browser.ready>=3?'正在播放':browser.ready>=3?'可播放数据已就绪':browser.ready===2?'当前媒体数据已就绪':browser.ready===1?'元数据已就绪':'等待媒体数据'
}

export function describeOutput(probe,streamRate,deviceKnown,refreshPending=false){
 const parts=[]
 if(deviceKnown)parts.push('浏览器报告的设备名称')
 if(probe?.sampleRate)parts.push(`${refreshPending?'上次探测 · ':''}设备首选采样率 ${probe.sampleRate/1000} kHz（Web Audio）`)
 if(probe?.maxChannels)parts.push(`最大 ${probe.maxChannels} ch`)
 if(probe?.baseLatency)parts.push(`基础延迟 ${(probe.baseLatency*1000).toFixed(2)} ms`)
 if(probe?.outputLatency)parts.push(`输出延迟 ${(probe.outputLatency*1000).toFixed(2)} ms`)
 if(!refreshPending&&probe?.sampleRate&&Number(streamRate)>0&&probe.sampleRate!==Number(streamRate))parts.push('与 STREAM 采样率不同，可能重采样')
 if(!probe?.sampleRate)parts.push('设备首选采样率未知')
 if(refreshPending)parts.push('下次播放前刷新')
 return parts.join(' · ')
}
