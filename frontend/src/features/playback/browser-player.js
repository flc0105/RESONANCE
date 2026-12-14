import {defineStore} from 'pinia'
import {watch} from 'vue'
import {browserStorage,playbackPersistence} from '../../app/session/session-state'
import {defaultStreaming} from './stream-quality'
import {queueState,currentTrack,upNextIndices,upNextTracks,queuePosition,queueView,retainAvailableQueue,restoreQueue,replaceQueue,selectShuffle,shuffleCandidate,nextQueueIndex,previousQueueIndex,beginShuffleCycle,materializeShuffleOrder,toggleQueueShuffle,cycleQueueRepeat,addQueueEntries,remapQueueRemoval,removeQueueEntry,moveQueueEntry} from './queue-state.js'
import {RANDOM_BATCH,RANDOM_LOW,clearRollingQueue,rememberRandom,trimRandomHistory,rollingRequest,acceptRollingTracks} from './rolling-queue.js'
import {createPlaybackSource,networkQuality,savedQuality} from './playback-source'
import {createBrowserPlayback} from './browser-playback.js'
let modeCleanup=[],source,persistence
let persistenceActive=false,checkpointTimer=null
let randomGeneration=0, refillPending=null
function invalidateRandom(){randomGeneration++;refillPending=null}
function checkpoint(store){clearTimeout(checkpointTimer);checkpointTimer=null;if(persistenceActive&&!playback.switching)persistence.savePosition(store,source?.listening?.snapshot()??null)}
let playback
function engine(){return playback??=createBrowserPlayback({getSource:()=>source})}
function newListening(track,id,saved){source?.listening?.select(track,id,saved)}
function saveQueue(store){clearTimeout(checkpointTimer);checkpointTimer=null;if(persistenceActive)persistence.saveQueue(store,source?.listening?.snapshot())}

export const useBrowserPlayer=defineStore('browser-player',{
 state:()=>({...queueState(),playing:false,position:0,duration:0,volume:1,fadeEnabled:false,error:'',loading:false,qualityOverride:savedQuality(),streamSettings:{...defaultStreaming},capabilities:{ffmpeg:null,ffprobe:null},resource:null,preparation:'',resourceError:null,...engine().probeState(),browser:{ready:0,network:0,buffered:0,paused:true,ended:false,started:false,waiting:false,playError:false,support:'',output:'System Default',deviceKnown:false}}),
 getters:{current:currentTrack,upNextIndices,upNext:upNextTracks,queuePosition,queueView,qualityId:s=>source?source.qualityId(s):networkQuality(s)},
 actions:{
 init(){
   if(this._initialized)return
   this._initialized=true
   source=playback.createSource(createPlaybackSource,this)
   persistence=playbackPersistence(browserStorage(),source.persistenceSuffix||'')
   const store=this
   const listen=(target,name,fn)=>{
     target?.addEventListener?.(name,fn)
     modeCleanup.push(()=>target?.removeEventListener?.(name,fn))
   }
   const observe=(...args)=>modeCleanup.push(watch(...args))
   observe(()=>store.position,()=>{
     if(persistenceActive&&!checkpointTimer)checkpointTimer=setTimeout(()=>checkpoint(store),1000)
   })
   listen(document,'visibilitychange',()=>{if(document.visibilityState==='hidden')checkpoint(store)})
   playback.mount(this,{
     onCheckpoint:()=>checkpoint(store),onPrefetch:()=>store.schedulePrefetch(),onNewListening:newListening,
     onNext:()=>store.next(),onPrevious:()=>store.prev(),
     onEnded:()=>{if(store.repeat==='one'){newListening(store.current);playback.rewind();checkpoint(store);store.resume(false)}else store.next(true)}
   })
   source.start?.()
   try{const value=Number(localStorage.getItem('resonance.volume')??1);this.volume=Number.isFinite(value)?Math.min(1,Math.max(0,value)):1;this.fadeEnabled=localStorage.getItem('resonance.playbackFade')==='true'}catch{};playback.applyVolume()
 },
 restoreSession(availableTracks){
   if(persistenceActive)return
   const saved=persistence.load()
   let rebuilt=false
   if(saved){
     if(availableTracks)retainAvailableQueue(saved,availableTracks)
     rebuilt=restoreQueue(this,saved,!!source.randomTracks)
     this.position=saved.position;this.duration=this.current?.duration||0
     this.playing=false;this.loading=false;playback.restorePaused();this.resource=null;if(saved.listening?.trackId===this.current?.id&&saved.listening)newListening(this.current,saved.listening.id,saved.listening);this.media()
   }
   persistenceActive=true;source?.listening?.activate();if(saved&&(availableTracks||rebuilt))saveQueue(this)
 },
 clearSession(){persistenceActive=false;clearTimeout(checkpointTimer);checkpointTimer=null;persistence.clear();this.reset();source?.listening?.deactivate()},
 playTrack(items,i=0){const t=items[i];if(!t)return;if(this.current?.id===t.id){this.toggle();return}if(t.available!==0)this.playList(items,i)},
 playQueueItem(i){if(i===this.index){this.toggle();return}return this.manualSwitch(()=>this.select(i,false,true))},
 // Fixed queues (including small random selections) retain their finite repeat semantics.
 playList(items,i=0,shuffle=this.shuffle){
   if(!items.some(t=>t.available!==0)){this.error=source.emptyMessage;return}
   return this.manualSwitch(()=>{this.clearRandomSource();this.replaceQueue(items,i,shuffle)})
 },
 replaceQueue(items,i,shuffle){
   const first=replaceQueue(this,items,i,shuffle)
   if(first===null){this.error=source.emptyMessage;return}
   this.select(first,true,true)
 },
 clearRandomSource(){invalidateRandom();clearRollingQueue(this)},
 async startRandom(selection,isCurrent=()=>true,loaded=null){
   if(!isCurrent())return
   if(loaded&&loaded.length<=RANDOM_BATCH){this.playList(loaded,null,true);return}
   const provider=source;invalidateRandom();const request=randomGeneration
   const result=await provider.randomTracks(selection,[],[],RANDOM_BATCH)
   if(request!==randomGeneration||source!==provider||!isCurrent())return
   if(!result.items.length){this.error=provider.emptyMessage;return}
   this.clearRandomSource()
   if(result.total>result.items.length){this.rollingSelection={...selection};this.rollingTotal=result.total}
   this.replaceQueue(result.items,null,true)
 },
 refillRandom(){
   if(!this.rollingSelection||!source?.randomTracks||this.upNextIndices.length>RANDOM_LOW)return Promise.resolve(false)
   if(refillPending)return refillPending
   const provider=source,request=randomGeneration,{selection,exclude,recent,limit}=rollingRequest(this)
   const active=()=>request===randomGeneration&&source===provider&&!!this.rollingSelection
   const promise=Promise.resolve().then(()=>active()?provider.randomTracks(selection,exclude,recent,limit):null).then(result=>{
     if(!result||!active())return false
     const {added,changed}=acceptRollingTracks(this,result,recent)
     if(added||changed)saveQueue(this)
     if(added)this.schedulePrefetch()
     return added>0
   }).catch(()=>false).finally(()=>{if(refillPending===promise)refillPending=null})
   refillPending=promise;return promise
 },
 shuffleCandidate(){return shuffleCandidate(this)},
 async loadStreamingSettings(){const provider=source;if(!provider?.settings)return;try{const prev=this.qualityId;const data=await provider.settings();if(source!==provider)return;this.streamSettings=data.settings;this.capabilities={ffmpeg:data.ffmpeg,ffprobe:data.ffprobe};if(this.current&&prev!==this.qualityId)this.loadResource(this.position,playback.playIntent());else this.schedulePrefetch()}catch{}},
 updateBrowser(){playback.updateBrowser()},
 observeOutput(){return playback.observeOutput()},
 refreshOutput(){return playback.refreshOutput()},
 async setQuality(value){const previous=this.qualityId;if(!source?.changeQuality?.(this,value)||previous===this.qualityId)return;if(this.current){const at=this.position,play=playback.playIntent(true);await this.loadResource(at,play)}else this.schedulePrefetch()},
 select(i,structural=false,fadeIn=true){
   if(i<0||i>=this.queue.length)return
   playback.stopListening();newListening(null);playback.pauseForChange()
   const changed=selectShuffle(this,i);this.index=i;rememberRandom(this,this.current.id)
   const trimmed=trimRandomHistory(this);newListening(this.current);this.position=0;this.duration=this.current.duration||0;this.media()
   if(structural||changed||trimmed)saveQueue(this);else checkpoint(this)
   this.loadResource(0,true,fadeIn);this.refillRandom()
 },
 loadResource(at,play,fadeIn){return playback.loadResource(at,play,fadeIn)},
 // The same audio engine can be mounted again without retaining old mode callbacks.
 disposeMode(){
   if(!this._initialized)return;this.leaveMode()
   persistenceActive=false;clearTimeout(checkpointTimer);checkpointTimer=null
   source?.dispose?.();source=null;playback.unmount()
   for(const cleanup of modeCleanup)cleanup?.();modeCleanup=[];this._initialized=false
 },
 // Save the active mode's queue, stop the media resource and invalidate pending reads before navigation.
 leaveMode(){invalidateRandom();this.pause(false);checkpoint(this);playback.clearResource({alreadyPaused:true});this.media()},
 resume(useFade=true,duration){return playback.resume(useFade,duration)},
 pause(useFade=true){return playback.pause(useFade)},
 manualSwitch(action){return playback.manualSwitch(action)},
 setFadeEnabled(value){this.fadeEnabled=!!value;try{localStorage.setItem('resonance.playbackFade',String(this.fadeEnabled))}catch{};playback.setFadeEnabled(this.fadeEnabled)},
 toggle(){return playback.toggle()},
 seek(v){return playback.seek(v)},
 schedulePrefetch(){source?.cancelPrefetch?.();const n=this.repeat==='one'?this.index:nextQueueIndex(this);const t=this.queue[n];if(this.resource&&t&&n!==this.index)source?.prefetch?.(t,this.qualityId)},
 toggleShuffle(){
   if(this.rollingSelection)materializeShuffleOrder(this)
   this.clearRandomSource();toggleQueueShuffle(this);this.schedulePrefetch();saveQueue(this)
 },
 setVolume(v){this.volume=Math.max(0,Math.min(1,Number(v)));try{playback.setVolume(this.volume);localStorage.setItem('resonance.volume',String(this.volume))}catch{}},
 add(items,next=false){if(addQueueEntries(this,items,next)){this.schedulePrefetch();saveQueue(this)}},
 next(ended=false,transition=true){
   if(!ended&&transition)return this.manualSwitch(()=>this.next(false,false))
   const n=nextQueueIndex(this)
   if(n>=0){this.select(n,beginShuffleCycle(this),!ended);return}
   if(this.rollingSelection){
     playback.cancelFade()
     const request=randomGeneration,at=this.index,playGeneration=playback.generation
     if(ended){playback.finishEnded();this.media()}
     return this.refillRandom().then(()=>{
       if(request!==randomGeneration||playGeneration!==playback.generation||this.index!==at)return
       const next=this.shuffleCandidate();if(next>=0)ended?this.select(next,false,false):this.manualSwitch(()=>this.select(next,false,true))
       else {playback.cancelFade();if(ended){newListening(null);checkpoint(this)}this.error='暂无可补充的曲目，请重试下一首。'}
     })
   }
   if(ended){newListening(null);playback.finishEnded();checkpoint(this)}else {playback.settleSwitch()}
 },
 prev(transition=true){if(this.position>3){this.seek(0);return}if(transition)return this.manualSwitch(()=>this.prev(false));const i=previousQueueIndex(this);if(i>=0)this.select(i);else this.seek(0)},
 cycleRepeat(){cycleQueueRepeat(this);this.schedulePrefetch();checkpoint(this)},
 remove(i){
   if(i<0||i>=this.queue.length)return
   rememberRandom(this,this.queue[i].id)
   remapQueueRemoval(this,i)
   if(i===this.index){playback.clearResource();removeQueueEntry(this,i);this.position=0;this.duration=0}else removeQueueEntry(this,i)
   if(!this.queue.length)this.clearRandomSource()
   this.shuffleNext=[];saveQueue(this);this.schedulePrefetch();this.refillRandom()
 },
 move(i,d){if(moveQueueEntry(this,i,d)){this.schedulePrefetch();saveQueue(this)}},
 reset(){this.clearRandomSource();playback.clearResource();this.shuffleOrder=[];this.shuffleCursor=-1;this.shuffleNext=[];source?.listening?.reset();this.queue=[];this.index=-1;this.playing=false;this.position=0;this.duration=0;this.loading=false;this.error='';this.media();saveQueue(this)},
 media(){playback.media()}
 }
})
