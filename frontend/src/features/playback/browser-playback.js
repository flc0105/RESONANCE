import {createPlaybackFade,FADE_MS} from './playback-fade.js'
import {createResourceLifecycle} from './resource-lifecycle.js'
import {bindMediaSession,clearMediaSession,browserMediaSnapshot,audioOutput,publishMediaSession} from './browser-media.js'

// Browser execution owns the media element and its lifetime. The view is the
// reactive playback projection; queue decisions enter only through callbacks.
export function createBrowserPlayback({getSource,audio=new Audio(),navigator:nav=globalThis.navigator,window:win=globalThis.window,now=()=>performance.now()}={}){
 audio.preload='metadata'
 const fade=createPlaybackFade(audio)
 let view,host,cleanup=[],switching=false,mountRevision=0,playAttempt=0
 const source=()=>getSource()
 function updateBrowser(){view.browser=browserMediaSnapshot(audio,view.browser)}
 function media(){publishMediaSession(nav,view,source())}
 async function readOutput(){const revision=mountRevision,output=await audioOutput(nav,audio);return view&&revision===mountRevision?output:null}
 function transportSnapshot(){return {active:!!view,paused:!!view&&view.browser.paused&&audio.paused,playing:!!view?.playing,loading:!!view?.loading,preparing:resourceState.preparing,wantPlay:resourceState.wantPlay,revision:`${mountRevision}:${resourceState.generation}:${resourceState.attachment}:${playAttempt}`}}
 function pauseForChange(){switching=true;try{audio.pause()}finally{fade.cancel();switching=false}}
 const {state:resourceState,loadResource,release:releaseResource}=createResourceLifecycle({audio,fade,getSource,getView:()=>view,stopListening,updateBrowser,media,resume,onPrefetch:()=>host.onPrefetch()})
 function listeningObservation(){return {position:audio.currentTime,now:now(),rate:audio.playbackRate}}
 function startListening(track){const listening=source()?.listening;if(listening)listening.start(track,listeningObservation())}
 function sample(){const listening=source()?.listening;if(listening&&!resourceState.preparing&&resourceState.pendingSeek===null)listening.sample(listeningObservation())}
 function stopListening(){if(!audio.seeking)sample();source()?.listening?.stop()}
 // Sources receive playback facts and buffer notifications, never the media element.
 const mediaObservation={
   snapshot:()=>({paused:audio.paused,ready:audio.readyState>=3,failed:!!audio.error}),
   subscribe(callbacks){
     const listeners=[]
     for(const name of ['waiting','error','playing','pause']){
       const callback=callbacks[name];if(!callback)continue
       const listener=()=>callback();audio.addEventListener(name,listener);listeners.push([name,listener])
     }
     return ()=>{for(const [name,listener] of listeners)audio.removeEventListener(name,listener)}
   }
 }
 function createSource(factory,sourceView){return factory({getResource:()=>sourceView.resource,prefetchEnabled:()=>sourceView.streamSettings.prefetch,mediaObservation})}
 function reportMediaError(message,checkAvailability=false){
   if(view.browser.playError&&view.error)return
   view.browser.playError=true;view.error=message
   const owner=view,provider=source(),resource=view.resource,revision=mountRevision,generation=resourceState.generation,attachment=resourceState.attachment,attempt=playAttempt
   if(!checkAvailability||!provider?.checkResource)return
   const current=()=>view===owner&&source()===provider&&revision===mountRevision&&generation===resourceState.generation&&attachment===resourceState.attachment&&attempt===playAttempt&&view.browser.playError&&view.error===message
   // The media element does not expose the HTTP status. Verify only a failed
   // media load, against the same resource, without preparing it again.
   Promise.resolve().then(()=>current()?provider.checkResource(resource):null).catch(error=>{
     if(current()&&(error?.status===404||error?.code==='resource_unavailable')){
       view.resourceError={message:'曲目不可用',code:'resource_unavailable'};view.error=view.resourceError.message
     }
   })
 }
 function mount(state,callbacks){
   view=state;host=callbacks;mountRevision++
   const listen=(target,name,fn)=>{target?.addEventListener?.(name,fn);cleanup.push(()=>target?.removeEventListener?.(name,fn))}
   listen(win,'pagehide',()=>{if(!audio.paused&&!audio.seeking)sample();source()?.listening?.pagehide?.();host.onCheckpoint()})
   listen(audio,'timeupdate',()=>{
     if(resourceState.preparing||resourceState.pendingSeek!==null||!view.resource)return
     view.position=audio.currentTime
     if(!audio.seeking&&!audio.paused)sample()
   })
   listen(audio,'durationchange',()=>{if(!resourceState.preparing&&Number.isFinite(audio.duration))view.duration=audio.duration})
   listen(audio,'playing',()=>{
     if(resourceState.preparing)return
     const newSession=source()?.listening&&!source().listening.snapshot()
     startListening(view.current)
     view.browser.started=true;view.browser.waiting=false;view.browser.playError=false;view.playing=true;view.loading=false;view.error='';view.resourceError=null;media();if(newSession)host.onCheckpoint()
   })
   listen(audio,'pause',()=>{
     if(resourceState.preparing||!audio.paused)return
     stopListening();view.browser.waiting=false;view.playing=false;media();host.onCheckpoint()
   })
   listen(audio,'waiting',()=>{if(!resourceState.preparing){stopListening();view.browser.waiting=true;view.loading=true}})
   listen(audio,'canplay',()=>{if(!resourceState.preparing)view.loading=false})
   listen(audio,'ended',()=>{
     if(resourceState.preparing||!audio.ended)return
     fade.cancel();stopListening();view.position=audio.currentTime
     host.onEnded()
   })
   listen(audio,'error',()=>{
     if(resourceState.preparing||!view.current||!audio.getAttribute('src'))return
     resourceState.wantPlay=false;fade.cancel();source()?.listening?.stop();view.loading=false;view.playing=false
     reportMediaError('无法播放此文件，请检查文件、登录状态或浏览器格式支持。',true)
   })
   listen(audio,'seeking',()=>source()?.listening?.stop())
   listen(audio,'seeked',()=>{
     if(!resourceState.preparing&&!audio.paused&&!audio.seeking&&audio.readyState>=3)startListening()
     media()
   })
   listen(audio,'loadedmetadata',()=>{
     if(resourceState.preparing)return
     if(resourceState.pendingSeek!==null){try{audio.currentTime=Math.min(audio.duration||view.duration,resourceState.pendingSeek)}catch{}resourceState.pendingSeek=null}
     updateBrowser()
   })
   for(const event of ['progress','loadeddata','canplay','play','playing','waiting','pause','ended','seeking','seeked','emptied','error'])listen(audio,event,()=>updateBrowser())
   bindMediaSession(nav,{resume,pause,next:()=>host.onNext(),prev:()=>host.onPrevious(),seek,get position(){return view.position}})
 }
 function unmount(){
   mountRevision++;resourceState.generation++;resourceState.wantPlay=false;resourceState.preparing=false;resourceState.pendingSeek=null
   for(const remove of cleanup)remove();cleanup=[];clearMediaSession(nav);view=null;host=null
 }
 function restorePaused(){resourceState.wantPlay=false}
 function applyVolume(){fade.cancel();fade.setVolume(view.volume)}
 function setVolume(value){fade.setVolume(value)}
 function setFadeEnabled(value){if(!value){fade.cancel();if(!resourceState.wantPlay)audio.pause()}}
 function playIntent(includeMissing=false){return resourceState.preparing||(includeMissing&&!view.resource)?resourceState.wantPlay:!audio.paused}
 function rewind(){audio.currentTime=0;view.position=0}
 function cancelFade(){fade.cancel()}
 function finishEnded(){resourceState.wantPlay=false;view.playing=false;view.loading=false}
 function settleSwitch(){if(!resourceState.wantPlay&&!audio.paused)audio.pause();fade.cancel()}
 function clearResource({alreadyPaused=false}={}){
   resourceState.generation++;resourceState.wantPlay=false;resourceState.preparing=false;resourceState.pendingSeek=null
   source()?.cancelPrefetch?.();stopListening();host.onNewListening(null);releaseResource(view.resource)
   view.resource=null;view.preparation='';view.resourceError=null;if(!alreadyPaused)pauseForChange();audio.removeAttribute('src');audio.load();view.playing=false;view.loading=false
 }
 async function resume(useFade=true,duration=FADE_MS.resume){
   const n=resourceState.generation,attached=resourceState.attachment
   if(!view.current)return
   playAttempt++
   if(resourceState.preparing){resourceState.wantPlay=true;return}
   if(!view.resource||audio.error){if(source()?.listening&&!source().listening.snapshot()&&view.duration>0&&view.position>=view.duration)view.position=0;loadResource(view.position,true,useFade);return}
   resourceState.wantPlay=true;view.browser.playError=false
   fade.cancel(false)
   const fadeToken=fade.revision
   if(audio.ended){if(!source()?.listening?.snapshot())host.onNewListening(view.current);host.onCheckpoint()}
   const smooth=view.fadeEnabled&&useFade
   if(smooth&&audio.paused)fade.setGain(0);else if(!smooth)fade.setGain(1)
   try{await audio.play();if(n===resourceState.generation&&attached===resourceState.attachment&&fadeToken===fade.revision&&resourceState.wantPlay&&smooth)fade.to(1,duration)}catch(e){if(n===resourceState.generation&&attached===resourceState.attachment&&fadeToken===fade.revision){fade.cancel();if(e.name!=='AbortError'){view.loading=false;reportMediaError('播放未开始，请再次点击播放或检查文件。',!!audio.error||e.name==='NotSupportedError')}}}
 }
 function pause(useFade=true){
   resourceState.wantPlay=false;fade.cancel(false)
   if(!useFade||!view.fadeEnabled||audio.paused||resourceState.preparing){audio.pause();fade.cancel();return}
   const n=resourceState.generation,attached=resourceState.attachment,operation=fade.to(0,FADE_MS.pause),token=fade.revision
   return operation.then(done=>{if(done&&token===fade.revision&&n===resourceState.generation&&attached===resourceState.attachment&&!resourceState.wantPlay){audio.pause();fade.cancel()}})
 }
 function manualSwitch(action){
   if(!view.fadeEnabled||audio.paused||resourceState.preparing||!view.resource)return action()
   const n=resourceState.generation,attached=resourceState.attachment,operation=fade.to(0,FADE_MS.switchOut),token=fade.revision
   return operation.then(done=>{
     if(!done||token!==fade.revision||n!==resourceState.generation||attached!==resourceState.attachment)return
     const result=action()
     // A queue entry may disappear during the fade; do not strand the old
     // resource at zero gain if no new resource was selected.
     if(n===resourceState.generation&&attached===resourceState.attachment&&token===fade.revision){if(!resourceState.wantPlay&&!audio.paused)audio.pause();fade.cancel()}
     return result
   })
 }
 function toggle(){if(!view.current)return;if(resourceState.preparing){resourceState.wantPlay=!resourceState.wantPlay;return}(audio.paused||view.fadeEnabled&&!resourceState.wantPlay)?resume():pause()}
 function canSeek(){return !resourceState.preparing&&resourceState.pendingSeek===null}
 function seek(v){if(view.current&&Number.isFinite(Number(v))){if(!canSeek())return false;fade.cancel();if(view.fadeEnabled&&!resourceState.wantPlay&&!audio.paused)audio.pause();const t=Math.max(0,Math.min(view.duration||0,Number(v)));if(!view.resource){view.position=t;media();return}try{stopListening();audio.currentTime=t;view.position=t}catch{}}}
 return {createSource,mount,unmount,readOutput,transportSnapshot,media,restorePaused,applyVolume,setVolume,setFadeEnabled,playIntent,rewind,cancelFade,finishEnded,settleSwitch,clearResource,loadResource,resume,pause,manualSwitch,toggle,seek,canSeek,pauseForChange,stopListening,get generation(){return resourceState.generation},get switching(){return switching}}
}
