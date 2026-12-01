import {cachePolicy} from './state.js'
import {fetchBlob} from './download.js'
import {putTemporary,clearTemporary} from './storage.js'
// Only the current resource is retained. No additional fetch or storage access in Range mode.
export function temporaryCache(audio){
  let task=null,timer=null,serial=Promise.resolve()
  const persist=fn=>{const result=serial.catch(()=>{}).then(fn);serial=result.catch(()=>{});return result}
  function stop(){clearTimeout(timer);if(!task)return;const old=task;task=null;old.controller.abort();if(old.url)URL.revokeObjectURL(old.url);persist(clearTemporary).catch(()=>{})}
  function fallback(){const t=task;if(!t?.blob||t.url)return;t.url=URL.createObjectURL(t.blob);t.onFallback(t.url)}
  function waiting(){if(!task||audio.paused)return;clearTimeout(timer);timer=setTimeout(()=>{if(!audio.paused&&audio.readyState<3)fallback()},1500)}
  const listeners={waiting,error:()=>{if(task)queueMicrotask(fallback)},playing:()=>clearTimeout(timer),pause:()=>clearTimeout(timer)}
  for(const [name,fn] of Object.entries(listeners))audio.addEventListener(name,fn)
  return {stop,destroy(){stop();for(const [name,fn] of Object.entries(listeners))audio.removeEventListener(name,fn)},async clear(){clearTimeout(timer);if(task?.url){task.blob=null;task.controller.abort()}else stop();await persist(clearTemporary)},start(resource,onFallback){
    stop();if(cachePolicy()!=='full'||!resource?.url)return
    const t={controller:new AbortController(),blob:null,url:null,onFallback};task=t
    persist(clearTemporary).catch(()=>{})
    fetchBlob(resource.url,t.controller.signal,resource.stream?.size).then(async blob=>{
      if(task!==t)return
      await persist(()=>task===t?putTemporary(blob):undefined)
      if(task!==t||t.controller.signal.aborted)return;t.blob=blob;if(audio.error)fallback();else if(audio.readyState<3)waiting()
    }).catch(()=>{})
  }}
}
