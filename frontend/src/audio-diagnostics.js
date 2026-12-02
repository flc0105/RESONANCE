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

// Device preferences belong to the browser session, not the inspected track.
const outputCaches=new WeakMap()
function outputCache(env){
 let cache=outputCaches.get(env)
 if(!cache){
  cache={result:null,fresh:false,generation:0,pending:null}
  outputCaches.set(env,cache)
  // Keep invalidation active even when Signal Path is closed.
  env.navigator?.mediaDevices?.addEventListener?.('devicechange',()=>{
   cache.generation++;cache.fresh=false;cache.result=null
  })
 }
 return cache
}

// Observe only the current Signal Path. Probe at idle times and share in-flight work.
export function observeOutput(onResult,canProbe,env=globalThis){
 const cache=outputCache(env)
 let revision=0,disposed=false
 async function refresh(force=false){
  if(disposed)return
  const current=++revision
  if(force&&!cache.pending)cache.fresh=false
  while(!disposed&&current===revision&&canProbe()&&!cache.fresh){
   if(!cache.pending){
    const generation=cache.generation
    cache.pending=probeOutput(env).then(result=>{
     if(cache.generation===generation){cache.result=result;cache.fresh=true}
    }).finally(()=>{cache.pending=null})
   }
   await cache.pending
  }
  if(!disposed&&current===revision)onResult(cache.result)
 }
 const update=()=>refresh(),focus=()=>refresh(true)
 const devices=env.navigator?.mediaDevices
 devices?.addEventListener?.('devicechange',update)
 env.addEventListener?.('focus',focus)
 return {refresh,dispose(){
  disposed=true;revision++
  devices?.removeEventListener?.('devicechange',update)
  env.removeEventListener?.('focus',focus)
 }}
}

export function describeBrowser(browser,playing){
 return playing&&browser.ready>=3?'正在播放':browser.ready>=3?'可播放数据已就绪':browser.ready===2?'当前媒体数据已就绪':browser.ready===1?'元数据已就绪':'等待媒体数据'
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
 return parts.join(' · ')
}
