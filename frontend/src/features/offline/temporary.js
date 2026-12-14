import {cachePolicy} from './state.js'
import {fetchBlob} from './download.js'
import {putTemporary,clearTemporary} from './storage.js'
// Only the current resource is retained. No additional fetch or storage access in Range mode.
export function temporaryCache(media){
  let task=null,timer=null,serial=Promise.resolve()
  const persist=fn=>{const result=serial.catch(()=>{}).then(fn);serial=result.catch(()=>{});return result}
  function stop(){clearTimeout(timer);if(!task)return;const old=task;task=null;old.controller.abort();if(old.url)URL.revokeObjectURL(old.url);persist(clearTemporary).catch(()=>{})}
  function fallback(t){if(t!==task||!t?.blob||t.url)return;t.url=URL.createObjectURL(t.blob);t.onFallback(t.url)}
  function waiting(){const t=task;if(!t||media.snapshot().paused)return;clearTimeout(timer);timer=setTimeout(()=>{const {paused,ready}=media.snapshot();if(!paused&&!ready)fallback(t)},1500)}
  const unsubscribe=media.subscribe({waiting,error:()=>{const t=task;if(t)queueMicrotask(()=>fallback(t))},playing:()=>clearTimeout(timer),pause:()=>clearTimeout(timer)})
  return {stop,destroy(){stop();unsubscribe()},async clear(){clearTimeout(timer);if(task?.url){task.blob=null;task.controller.abort()}else stop();await persist(clearTemporary)},start(resource,onFallback){
    stop();if(cachePolicy()!=='full'||!resource?.url)return
    const t={controller:new AbortController(),blob:null,url:null,onFallback};task=t
    persist(clearTemporary).catch(()=>{})
    fetchBlob(resource.url,t.controller.signal,resource.stream?.size).then(async blob=>{
      if(task!==t)return
      await persist(()=>task===t?putTemporary(blob):undefined)
      if(task!==t||t.controller.signal.aborted)return;t.blob=blob;const {failed,ready}=media.snapshot();if(failed)fallback(t);else if(!ready)waiting()
    }).catch(()=>{})
  }}
}
