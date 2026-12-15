import {FADE_MS} from './playback-fade.js'

// One resource lifetime per player: selection invalidation and attachment identity
// are shared with transport controls, not persisted with the queue.
export function createResourceLifecycle({audio,fade,getSource,getView,stopListening,updateBrowser,media,resume,onPrefetch}){
 const resourceState={generation:0,attachment:0,pendingSeek:null,preparing:false,wantPlay:false}
 function unavailable(e){return e?.code==='resource_unavailable'}
 function releaseResource(resource){const source=getSource();source?.cancel?.();source?.release?.(resource)}
 async function loadResource(at,play,fadeIn=false){
   const view=getView()
   const provider=getSource(),n=++resourceState.generation,active=()=>n===resourceState.generation&&getSource()===provider
   provider.cancelPrefetch?.();stopListening();audio.pause();fade.cancel();resourceState.preparing=true;resourceState.wantPlay=play;resourceState.pendingSeek=null
   view.playing=false;view.position=at;view.loading=true;view.error='';view.resourceError=null;view.browser.started=Boolean(!play&&view.resource?.track_id===view.current?.id&&view.browser.started);view.browser.waiting=false;view.browser.playError=false;releaseResource(view.resource);view.resource=null
   const t=view.current,q=view.qualityId
   if(!t){resourceState.preparing=false;return}
   audio.removeAttribute('src');audio.load();view.preparation=provider.preparation(q)
   try{
     const result=provider.load(t,q,{active,onProgress:message=>{if(active())view.preparation=message}})
     const data=result?.then?await result:result
     if(!active()){provider.release?.(data);return}
     const attached=attachResource(data,at,resourceState.wantPlay,fadeIn)
     provider.onAttach?.(data,replacement=>{if(active())attachResource(replacement,view.position,resourceState.wantPlay)})
     await attached;if(!active())return
     onPrefetch()
     provider.describe?.(t,q,description=>{if(active()){view.resource=description;updateBrowser()}},error=>{if(active()&&(unavailable(error)||error?.status===404)){view.resourceError={message:'曲目不可用',code:'resource_unavailable'};view.error=view.resourceError.message}})
   }catch(e){if(!active())return;resourceState.preparing=false;resourceState.pendingSeek=null;view.loading=false;view.playing=false;view.preparation='';view.error=unavailable(e)?'曲目不可用':e.message||'音频准备失败';view.resourceError={message:view.error,code:unavailable(e)?'resource_unavailable':e.code}}
 }
 // All audio resources use the same attachment and playback lifecycle.
 async function attachResource(data,at,play,fadeIn=false){const view=getView();resourceState.attachment++;stopListening();resourceState.preparing=true;audio.pause();fade.cancel();view.resource=data;view.position=at;resourceState.pendingSeek=at>0?at:null;resourceState.wantPlay=play;view.playing=false;view.error='';view.resourceError=null;view.browser.waiting=false;view.browser.playError=false;view.loading=true;view.preparation='';resourceState.preparing=false;audio.src=data.url;audio.load();updateBrowser();media();if(resourceState.wantPlay)await resume(fadeIn,FADE_MS.switchIn);else view.loading=false}
 return {state:resourceState,loadResource,release:releaseResource}
}
