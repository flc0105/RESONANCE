import {FADE_MS} from './playback-fade.js'

// One resource lifetime per player: selection invalidation and attachment identity
// are shared with transport controls, not persisted with the queue.
export function createResourceLifecycle({audio,fade,getSource,stopListening}){
 const resourceState={generation:0,attachment:0,pendingSeek:null,preparing:false,wantPlay:false}
 function releaseResource(resource){const source=getSource();source?.cancel?.();source?.release?.(resource)}
 const actions={
 async loadResource(at,play,fadeIn=false){
   const provider=getSource(),n=++resourceState.generation,active=()=>n===resourceState.generation&&getSource()===provider
   provider.cancelPrefetch?.();stopListening();audio.pause();fade.cancel();resourceState.preparing=true;resourceState.wantPlay=play;resourceState.pendingSeek=null
   this.playing=false;this.position=at;this.loading=true;this.error='';this.resourceError=null;this.browser.started=Boolean(!play&&this.resource?.track_id===this.current?.id&&this.browser.started);this.browser.waiting=false;this.browser.playError=false;releaseResource(this.resource);this.resource=null
   const t=this.current,q=this.qualityId
   if(!t){resourceState.preparing=false;return}
   audio.removeAttribute('src');audio.load();this.preparation=provider.preparation(q)
   try{
     const result=provider.load(t,q,{active,onProgress:message=>{if(active())this.preparation=message}})
     const data=result?.then?await result:result
     if(!active()){provider.release?.(data);return}
     const attached=this.attachResource(data,at,resourceState.wantPlay,fadeIn)
     provider.onAttach?.(data,replacement=>{if(active())this.attachResource(replacement,this.position,resourceState.wantPlay)})
     await attached;if(!active())return
     this.schedulePrefetch()
     provider.describe?.(t,q,description=>{if(active()){this.resource=description;this.updateBrowser()}})
   }catch(e){if(!active())return;resourceState.preparing=false;resourceState.pendingSeek=null;this.loading=false;this.playing=false;this.preparation='';this.error=e.message||'音频准备失败';this.resourceError={message:this.error,code:e.code}}
 },
 // All audio resources use the same attachment and playback lifecycle.
 async attachResource(data,at,play,fadeIn=false){resourceState.attachment++;stopListening();resourceState.preparing=true;audio.pause();fade.cancel();this.resource=data;this.position=at;resourceState.pendingSeek=at>0?at:null;resourceState.wantPlay=play;this.playing=false;this.error='';this.resourceError=null;this.browser.waiting=false;this.browser.playError=false;this.loading=true;this.preparation='';resourceState.preparing=false;audio.src=data.url;audio.load();this.updateBrowser();this.detectOutput();this.media();if(resourceState.wantPlay)await this.resume(fadeIn,FADE_MS.switchIn);else this.loading=false},
 }
 return {state:resourceState,actions,release:releaseResource}
}
