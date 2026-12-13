import {defineStore} from 'pinia'
import {markRaw,watch} from 'vue'
import {browserStorage,playbackPersistence} from '../../app/session/session-state'
import {defaultStreaming} from './stream-quality'
import {newShuffleOrder,nextShuffleOrder,validShuffleState,remapShuffle,sequentialNext} from './queue-order.js'
import {createPlaybackSource,networkQuality,savedQuality} from './playback-source'
import {createPlaybackFade,FADE_MS} from './playback-fade.js'
import {createOutputDiagnostics} from './audio-diagnostics'
const outputDiagnostics=createOutputDiagnostics()
const audio=markRaw(new Audio()); audio.preload='metadata'
const fade=createPlaybackFade(audio)
let modeCleanup=[],source,persistence
let persistenceActive=false,checkpointTimer=null,switching=false
const RANDOM_BATCH=100, RANDOM_LOW=20, RANDOM_HISTORY=100
let randomGeneration=0, refillPending=null
function invalidateRandom(){randomGeneration++;refillPending=null}
function checkpoint(store){clearTimeout(checkpointTimer);checkpointTimer=null;if(persistenceActive&&!switching)persistence.savePosition(store,source?.listening?.snapshot()??null)}
function pauseForChange(){switching=true;try{audio.pause()}finally{fade.cancel();switching=false}}
let generation=0,pendingSeek=null,preparing=false,wantPlay=false
let attachment=0,outputStart=null
function probingOutput(){return outputStart?.generation===generation&&outputStart.attachment===attachment}
function releaseResource(resource){source?.cancel?.();source?.release?.(resource)}
function sample(){if(!preparing&&pendingSeek===null)source?.listening?.sample()}
function stopListening(){if(!audio.seeking)sample();source?.listening?.stop()}
function newListening(track,id,saved){source?.listening?.select(track,id,saved)}
function saveQueue(store){clearTimeout(checkpointTimer);checkpointTimer=null;if(persistenceActive)persistence.saveQueue(store,source?.listening?.snapshot())}

export const usePlayer=defineStore('player',{
 state:()=>({queue:[],index:-1,playing:false,position:0,duration:0,volume:1,fadeEnabled:false,shuffle:false,repeat:'off',error:'',loading:false,qualityOverride:savedQuality(),streamSettings:{...defaultStreaming},capabilities:{ffmpeg:null,ffprobe:null},resource:null,preparation:'',resourceError:null,shuffleOrder:[],shuffleCursor:-1,shuffleNext:[],rollingSelection:null,rollingTotal:0,rollingRecent:[],outputProbe:outputDiagnostics.result,outputProbePending:outputDiagnostics.refreshPending,outputProbeAttempted:outputDiagnostics.attempted,browser:{ready:0,network:0,buffered:0,paused:true,ended:false,started:false,waiting:false,playError:false,support:'',output:'System Default',deviceKnown:false}}),
 getters:{current:s=>s.queue[s.index]||null,upNextIndices:s=>s.shuffle?s.shuffleOrder.slice(s.shuffleCursor+1):Array.from({length:Math.max(0,s.queue.length-s.index-1)},(_,i)=>s.index+i+1),upNext:s=>s.upNextIndices.slice(0,50).map(i=>s.queue[i]),
 queuePosition:s=>s.shuffle?s.shuffleCursor:s.index,
 queueView:s=>{
   const cursor=s.queuePosition,start=Math.max(0,cursor-100),end=Math.min(s.queue.length,cursor+101)
   return Array.from({length:Math.max(0,end-start)},(_,k)=>{const position=start+k,i=s.shuffle?s.shuffleOrder[position]:position;return {i,position,song:s.queue[i]}})
 },qualityId:s=>source?source.qualityId(s):networkQuality(s)},
 actions:{
 init(){
   if(this._initialized)return
   this._initialized=true
   this.syncOutputProbe()
   source=createPlaybackSource(audio,this)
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
   listen(window,'pagehide',()=>{if(!audio.paused&&!audio.seeking)sample();source?.listening?.pagehide?.();checkpoint(store)})
   listen(document,'visibilitychange',()=>{if(document.visibilityState==='hidden')checkpoint(store)})
   listen(audio,'timeupdate',()=>{
     if(preparing||pendingSeek!==null||!store.resource)return
     store.position=audio.currentTime
     if(!audio.seeking&&!audio.paused)sample()
   })
   listen(audio,'durationchange',()=>{if(!preparing&&Number.isFinite(audio.duration))store.duration=audio.duration})
   listen(audio,'playing',()=>{
     if(preparing)return
     const newSession=source?.listening&&!source.listening.snapshot()
     source?.listening?.start(store.current)
     store.browser.started=true;store.browser.waiting=false;store.browser.playError=false;store.playing=true;store.loading=false;store.error='';store.media();if(newSession)checkpoint(store)
   })
   listen(audio,'pause',()=>{
     if(preparing||!audio.paused)return
     stopListening();store.browser.waiting=false;store.playing=false;store.media();checkpoint(store)
   })
   listen(audio,'waiting',()=>{if(!preparing){stopListening();store.browser.waiting=true;store.loading=true}})
   listen(audio,'canplay',()=>{if(!preparing)store.loading=false})
   listen(audio,'ended',()=>{
     if(preparing||!audio.ended)return
     fade.cancel();stopListening();store.position=audio.currentTime
     if(store.repeat==='one'){newListening(store.current);audio.currentTime=0;store.position=0;checkpoint(store);store.resume(false)}
     else store.next(true)
   })
   listen(audio,'error',()=>{
     if(preparing||!store.current||!audio.getAttribute('src'))return
     wantPlay=false;fade.cancel();source?.listening?.stop();store.loading=false;store.playing=false
     store.browser.playError=true;store.error='无法播放此文件，请检查文件、登录状态或浏览器格式支持。'
   })
   listen(audio,'seeking',()=>source?.listening?.stop())
   listen(audio,'seeked',()=>{
     if(!preparing&&!audio.paused&&!audio.seeking&&audio.readyState>=3)source?.listening?.start()
     store.media()
   })
   listen(audio,'loadedmetadata',()=>{
     if(preparing)return
     if(pendingSeek!==null){try{audio.currentTime=Math.min(audio.duration||store.duration,pendingSeek)}catch{}pendingSeek=null}
     store.updateBrowser()
   })
   for(const event of ['progress','loadeddata','canplay','play','playing','waiting','pause','ended','seeking','seeked','emptied','error'])listen(audio,event,()=>store.updateBrowser())
   listen(navigator.mediaDevices,'devicechange',()=>{store.syncOutputProbe();store.detectOutput()})
   source.start?.()
   try{const value=Number(localStorage.getItem('resonance.volume')??1);this.volume=Number.isFinite(value)?Math.min(1,Math.max(0,value)):1;this.fadeEnabled=localStorage.getItem('resonance.playbackFade')==='true'}catch{};fade.cancel();fade.setVolume(this.volume)
   if('mediaSession' in navigator){
     const handlers={play:()=>this.resume(),pause:()=>this.pause(),nexttrack:()=>this.next(),previoustrack:()=>this.prev(),seekto:d=>this.seek(d.seekTime),seekbackward:d=>this.seek(this.position-(d.seekOffset||10)),seekforward:d=>this.seek(this.position+(d.seekOffset||10))}
     for(const [action,fn] of Object.entries(handlers)){try{navigator.mediaSession.setActionHandler(action,fn)}catch{}}
   }
 },
 restoreSession(availableTracks){
   if(persistenceActive)return
   const saved=persistence.load()
   let rebuilt=false
   if(saved){
     if(availableTracks){
       const map=new Map(availableTracks.map(t=>[t.id,t])),indices=[],queue=[]
       for(const t of saved.queue){indices.push(map.has(t.id)?queue.length:-1);if(map.has(t.id))queue.push(map.get(t.id))}
       if(saved.shuffleOrder){const remapped=remapShuffle(saved.shuffleOrder,saved.shuffleCursor,indices);saved.shuffleOrder=remapped.order;saved.shuffleCursor=remapped.cursor}
       saved.index=indices[saved.index]??-1;saved.queue=queue;if(saved.index<0)saved.position=0
     }
     this.queue=saved.queue;this.index=saved.index;this.position=saved.position;this.duration=this.current?.duration||0;this.shuffle=saved.shuffle;this.repeat=saved.repeat
     if(source.randomTracks&&this.shuffle){this.rollingSelection=saved.rollingSelection;this.rollingTotal=saved.rollingTotal;this.rollingRecent=saved.rollingRecent}
     if(this.shuffle&&validShuffleState(saved.shuffleOrder,saved.shuffleCursor,this.queue.length,this.index)){this.shuffleOrder=saved.shuffleOrder;this.shuffleCursor=saved.shuffleCursor;this.shuffleNext=[]}else {this.resetShuffle(this.index);rebuilt=this.shuffle}
     this.playing=false;this.loading=false;wantPlay=false;this.resource=null;if(saved.listening?.trackId===this.current?.id&&saved.listening)newListening(this.current,saved.listening.id,saved.listening);this.media()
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
   const list=items.filter(t=>t.available!==0);if(!list.length){this.error=source.emptyMessage;return}
   const first=i===null&&shuffle?-1:items[i]?.available!==0&&items[i]?items.slice(0,i).filter(t=>t.available!==0).length:0
   this.queue=list;this.shuffle=shuffle;this.resetShuffle(first)
   this.select(first<0?this.shuffleOrder[0]:first,true,true)
 },
 clearRandomSource(){invalidateRandom();this.rollingSelection=null;this.rollingTotal=0;this.rollingRecent=[]},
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
 rememberRandom(id){if(this.rollingSelection&&id)this.rollingRecent=[...this.rollingRecent.filter(t=>t!==id),id].slice(-RANDOM_HISTORY)},
 trimRandomHistory(){
   if(!this.rollingSelection||this.shuffleCursor<=RANDOM_HISTORY)return false
   // Trim in chunks so normal track transitions remain small checkpoint writes.
   const keep=new Set(this.shuffleOrder.slice(this.shuffleCursor-50)),map=[],queue=[]
   this.queue.forEach((t,i)=>{map.push(keep.has(i)?queue.length:-1);if(keep.has(i))queue.push(t)})
   const {order,cursor}=remapShuffle(this.shuffleOrder,this.shuffleCursor,map)
   this.index=map[this.index]??-1;this.queue=queue;this.shuffleOrder=order;this.shuffleCursor=cursor
   return true
 },
 refillRandom(){
   if(!this.rollingSelection||!source?.randomTracks||this.upNextIndices.length>RANDOM_LOW)return Promise.resolve(false)
   if(refillPending)return refillPending
   const provider=source,request=randomGeneration,selection={...this.rollingSelection}
   const exclude=[...new Set([this.current?.id,...this.upNextIndices.map(i=>this.queue[i].id)].filter(Boolean))]
   const recent=[...this.rollingRecent],limit=RANDOM_BATCH-this.upNextIndices.length
   const active=()=>request===randomGeneration&&source===provider&&!!this.rollingSelection
   const promise=Promise.resolve().then(()=>active()?provider.randomTracks(selection,exclude,recent,limit):null).then(result=>{
     if(!result||!active())return false
     const blocked=new Set([this.current?.id,...this.upNextIndices.map(i=>this.queue[i].id),...this.rollingRecent.filter(id=>!recent.includes(id))])
     const items=[];const room=RANDOM_BATCH-this.upNextIndices.length
     for(const t of result.items){if(items.length>=room)break;if(t.available!==0&&!blocked.has(t.id)){blocked.add(t.id);items.push(t)}}
     const oldLength=this.queue.length,changed=this.rollingTotal!==result.total
     this.rollingTotal=result.total
     if(items.length){this.queue.push(...items);this.shuffleOrder.push(...items.map((_,i)=>oldLength+i));this.shuffleNext=[]}
     if(items.length||changed)saveQueue(this)
     if(items.length)this.schedulePrefetch()
     return items.length>0
   }).catch(()=>false).finally(()=>{if(refillPending===promise)refillPending=null})
   refillPending=promise;return promise
 },
 resetShuffle(first=-1){this.shuffleOrder=this.shuffle?newShuffleOrder(this.queue.length,first):[];this.shuffleCursor=this.shuffle&&first>=0?0:-1;this.shuffleNext=[]},
 selectShuffle(i){
   if(!this.shuffle)return false
   const at=this.shuffleOrder.indexOf(i)
   if(at<0){this.resetShuffle(i);return true}
   // An explicit jump to an unplayed entry promotes it to the next position.
   const promoted=at>this.shuffleCursor+1
   if(promoted){this.shuffleOrder.splice(at,1);this.shuffleOrder.splice(this.shuffleCursor+1,0,i);this.shuffleCursor++}
   else this.shuffleCursor=at
   this.shuffleNext=[];return promoted
 },
 shuffleCandidate(){
   if(this.shuffleCursor+1<this.shuffleOrder.length)return this.shuffleOrder[this.shuffleCursor+1]
   if(this.rollingSelection||this.repeat!=='all'||!this.queue.length)return -1
   if(!this.shuffleNext.length)this.shuffleNext=nextShuffleOrder(this.queue.length,this.index)
   return this.shuffleNext[0]
 },
 async loadStreamingSettings(){const provider=source;if(!provider?.settings)return;try{const prev=this.qualityId;const data=await provider.settings();if(source!==provider)return;this.streamSettings=data.settings;this.capabilities={ffmpeg:data.ffmpeg,ffprobe:data.ffprobe};if(this.current&&prev!==this.qualityId)this.loadResource(this.position,preparing||probingOutput()?wantPlay:!audio.paused);else this.schedulePrefetch()}catch{}},
 updateBrowser(){let end=0;try{for(let i=0;i<audio.buffered.length;i++)if(audio.buffered.start(i)<=audio.currentTime&&audio.buffered.end(i)>=audio.currentTime)end=audio.buffered.end(i)}catch{};this.browser={...this.browser,ready:audio.readyState,network:audio.networkState,buffered:end,paused:audio.paused,ended:audio.ended,support:this.resource?.stream?.mime?audio.canPlayType(this.resource.stream.mime):''}},
 // Keep the last reading visible while a new probe waits for safe playback startup.
 syncOutputProbe(){this.outputProbe=outputDiagnostics.result;this.outputProbePending=outputDiagnostics.refreshPending;this.outputProbeAttempted=outputDiagnostics.attempted},
 refreshOutput(){outputDiagnostics.invalidate();this.syncOutputProbe();this.detectOutput()},
 async detectOutput(){let label='System Default',known=false;try{const devices=await navigator.mediaDevices?.enumerateDevices?.();const outputs=devices?.filter(d=>d.kind==='audiooutput')||[];const id=audio.sinkId||'default';const selected=outputs.find(d=>d.deviceId===id);if(selected?.label){label=selected.label;known=true}}catch{}this.browser={...this.browser,output:label,deviceKnown:known}},
 async setQuality(value){const previous=this.qualityId;if(!source?.changeQuality?.(this,value)||previous===this.qualityId)return;if(this.current){const at=this.position,play=preparing||probingOutput()||!this.resource?wantPlay:!audio.paused;await this.loadResource(at,play)}else this.schedulePrefetch()},
 select(i,structural=false,fadeIn=true){
   if(i<0||i>=this.queue.length)return
   stopListening();newListening(null);pauseForChange()
   const changed=this.selectShuffle(i);this.index=i;this.rememberRandom(this.current.id)
   const trimmed=this.trimRandomHistory();newListening(this.current);this.position=0;this.duration=this.current.duration||0;this.media()
   if(structural||changed||trimmed)saveQueue(this);else checkpoint(this)
   this.loadResource(0,true,fadeIn);this.refillRandom()
 },
 async loadResource(at,play,fadeIn=false){
   const provider=source,n=++generation,active=()=>n===generation&&source===provider
   provider.cancelPrefetch?.();stopListening();audio.pause();fade.cancel();preparing=true;wantPlay=play;pendingSeek=null
   this.playing=false;this.position=at;this.loading=true;this.error='';this.resourceError=null;this.browser.started=Boolean(!play&&this.resource?.track_id===this.current?.id&&this.browser.started);this.browser.waiting=false;this.browser.playError=false;releaseResource(this.resource);this.resource=null
   const t=this.current,q=this.qualityId
   if(!t){preparing=false;return}
   audio.removeAttribute('src');audio.load();this.preparation=provider.preparation(q)
   try{
     const result=provider.load(t,q,{active,onProgress:message=>{if(active())this.preparation=message}})
     const data=result?.then?await result:result
     if(!active()){provider.release?.(data);return}
     const attached=this.attachResource(data,at,wantPlay,fadeIn)
     provider.onAttach?.(data,replacement=>{if(active())this.attachResource(replacement,this.position,wantPlay)})
     await attached;if(!active())return
     this.schedulePrefetch()
     provider.describe?.(t,q,description=>{if(active()){this.resource=description;this.updateBrowser()}})
   }catch(e){if(!active())return;preparing=false;pendingSeek=null;this.loading=false;this.playing=false;this.preparation='';this.error=e.message||'音频准备失败';this.resourceError={message:this.error,code:e.code}}
 },
 // All audio resources use the same attachment and playback lifecycle.
 async attachResource(data,at,play,fadeIn=false){attachment++;stopListening();preparing=true;audio.pause();fade.cancel();this.resource=data;this.position=at;pendingSeek=at>0?at:null;wantPlay=play;this.playing=false;this.error='';this.resourceError=null;this.browser.waiting=false;this.browser.playError=false;this.loading=true;this.preparation='';preparing=false;audio.src=data.url;audio.load();this.updateBrowser();this.detectOutput();this.media();if(wantPlay)await this.resume(fadeIn,FADE_MS.switchIn);else this.loading=false},
 // The same audio engine can be mounted again without retaining old mode callbacks.
 disposeMode(){
   if(!this._initialized)return;this.leaveMode()
   persistenceActive=false;clearTimeout(checkpointTimer);checkpointTimer=null
   generation++;wantPlay=false;preparing=false;pendingSeek=null;source?.dispose?.();source=null
   for(const cleanup of modeCleanup)cleanup?.();modeCleanup=[];this._initialized=false
   if('mediaSession' in navigator){for(const action of ['play','pause','nexttrack','previoustrack','seekto','seekbackward','seekforward']){try{navigator.mediaSession.setActionHandler(action,null)}catch{}}try{navigator.mediaSession.metadata=null;navigator.mediaSession.playbackState='none';navigator.mediaSession.setPositionState()}catch{}}
 },
 // Save the active mode's queue, stop the media resource and invalidate pending reads before navigation.
 leaveMode(){invalidateRandom();this.pause(false);checkpoint(this);generation++;preparing=false;pendingSeek=null;source?.cancelPrefetch?.();stopListening();newListening(null);releaseResource(this.resource);this.resource=null;this.preparation='';this.resourceError=null;this.playing=false;this.loading=false;audio.removeAttribute('src');audio.load();this.media()},
 async resume(useFade=true,duration=FADE_MS.resume){
   const n=generation,attached=attachment
   if(!this.current)return
   if(preparing){wantPlay=true;return}
   if(!this.resource||audio.error){if(source?.listening&&!source.listening.snapshot()&&this.duration>0&&this.position>=this.duration)this.position=0;this.loadResource(this.position,true,useFade);return}
   wantPlay=true
   if(probingOutput())return
   fade.cancel(false)
   let fadeToken=fade.revision
   if(audio.ended){if(!source?.listening?.snapshot())newListening(this.current);checkpoint(this)}
   // Never construct an AudioContext over active media. Wait for its close
   // before calling play(), but keep the cached path free of an extra await.
   if(audio.paused){
     const pending=outputDiagnostics.prepare()
     if(pending){
       const start={generation:n,attachment:attached};outputStart=start
       try{await pending}finally{if(outputStart===start)outputStart=null}
       if(n!==generation||attached!==attachment)return
       this.syncOutputProbe()
       if(!wantPlay||!audio.paused){if(!wantPlay)this.loading=false;return}
       fadeToken=fade.revision
     }else this.syncOutputProbe()
   }
   const smooth=this.fadeEnabled&&useFade
   if(smooth&&audio.paused)fade.setGain(0);else if(!smooth)fade.setGain(1)
   try{await audio.play();if(n===generation&&attached===attachment&&fadeToken===fade.revision&&wantPlay&&smooth)fade.to(1,duration)}catch(e){if(n===generation&&attached===attachment&&fadeToken===fade.revision){fade.cancel();if(e.name!=='AbortError'){this.loading=false;this.browser.playError=true;this.error='播放未开始，请再次点击播放或检查文件。'}}}
 },
 pause(useFade=true){
   wantPlay=false;fade.cancel(false)
   if(!useFade||!this.fadeEnabled||audio.paused||preparing){audio.pause();fade.cancel();return}
   const n=generation,attached=attachment,operation=fade.to(0,FADE_MS.pause),token=fade.revision
   return operation.then(done=>{if(done&&token===fade.revision&&n===generation&&attached===attachment&&!wantPlay){audio.pause();fade.cancel()}})
 },
 manualSwitch(action){
   if(!this.fadeEnabled||audio.paused||preparing||!this.resource)return action()
   const n=generation,attached=attachment,operation=fade.to(0,FADE_MS.switchOut),token=fade.revision
   return operation.then(done=>{
     if(!done||token!==fade.revision||n!==generation||attached!==attachment)return
     const result=action()
     // A queue entry may disappear during the fade; do not strand the old
     // resource at zero gain if no new resource was selected.
     if(n===generation&&attached===attachment&&token===fade.revision){if(!wantPlay&&!audio.paused)audio.pause();fade.cancel()}
     return result
   })
 },
 setFadeEnabled(value){this.fadeEnabled=!!value;try{localStorage.setItem('resonance.playbackFade',String(this.fadeEnabled))}catch{};if(!this.fadeEnabled){fade.cancel();if(!wantPlay)audio.pause()}},
 toggle(){if(!this.current)return;if(preparing||probingOutput()){wantPlay=!wantPlay;return}(audio.paused||this.fadeEnabled&&!wantPlay)?this.resume():this.pause()},
 seek(v){if(this.current&&Number.isFinite(Number(v))){fade.cancel();if(this.fadeEnabled&&!wantPlay&&!audio.paused)audio.pause();const t=Math.max(0,Math.min(this.duration||0,Number(v)));if(preparing||pendingSeek!==null)return;if(!this.resource){this.position=t;this.media();return}try{stopListening();audio.currentTime=t;this.position=t}catch{}}},
 schedulePrefetch(){source?.cancelPrefetch?.();const n=this.repeat==='one'?this.index:this.shuffle?this.shuffleCandidate():sequentialNext(this.queue.length,this.index,this.repeat);const t=this.queue[n];if(this.resource&&t&&n!==this.index)source?.prefetch?.(t,this.qualityId)},
 toggleShuffle(){
   if(this.rollingSelection){const order=this.shuffleOrder;this.index=this.index<0?-1:order.indexOf(this.index);this.queue=order.map(i=>this.queue[i])}
   this.clearRandomSource();this.shuffle=!this.shuffle;this.resetShuffle(this.index);this.schedulePrefetch();saveQueue(this)
 },
 setVolume(v){this.volume=Math.max(0,Math.min(1,Number(v)));try{fade.setVolume(this.volume);localStorage.setItem('resonance.volume',String(this.volume))}catch{}},
 add(items,next=false){
   const list=items.filter(t=>t.available!==0);if(!list.length)return
   if(this.shuffle){
     const oldLength=this.queue.length;this.queue.push(...list)
     const additions=list.map((_,i)=>oldLength+i)
     this.shuffleOrder.splice(next?this.shuffleCursor+1:this.shuffleOrder.length,0,...additions)
   }else this.queue.splice(next?this.index+1:this.queue.length,0,...list)
   this.shuffleNext=[];this.schedulePrefetch();saveQueue(this)
 },
 next(ended=false,transition=true){
   if(!ended&&transition)return this.manualSwitch(()=>this.next(false,false))
   const n=this.shuffle?this.shuffleCandidate():sequentialNext(this.queue.length,this.index,this.repeat)
   if(n>=0){const cycle=this.shuffle&&this.shuffleCursor+1>=this.shuffleOrder.length;if(cycle){this.shuffleOrder=this.shuffleNext;this.shuffleCursor=-1;this.shuffleNext=[]}this.select(n,cycle,!ended);return}
   if(this.rollingSelection){
     fade.cancel()
     const request=randomGeneration,at=this.index,playGeneration=generation
     if(ended){wantPlay=false;this.playing=false;this.loading=false;this.media()}
     return this.refillRandom().then(()=>{
       if(request!==randomGeneration||playGeneration!==generation||this.index!==at)return
       const next=this.shuffleCandidate();if(next>=0)ended?this.select(next,false,false):this.manualSwitch(()=>this.select(next,false,true))
       else {fade.cancel();if(ended){newListening(null);checkpoint(this)}this.error='暂无可补充的曲目，请重试下一首。'}
     })
   }
   if(ended){wantPlay=false;newListening(null);this.playing=false;this.loading=false;checkpoint(this)}else {if(!wantPlay&&!audio.paused)audio.pause();fade.cancel()}
 },
 prev(transition=true){if(this.position>3){this.seek(0);return}if(transition)return this.manualSwitch(()=>this.prev(false));if(this.shuffle){const at=this.index<0?this.shuffleCursor:this.shuffleCursor-1;if(at>=0)this.select(this.shuffleOrder[at]);else this.seek(0);return}if(this.index>0)this.select(this.index-1);else if(this.repeat==='all'&&this.queue.length)this.select(this.queue.length-1);else this.seek(0)},
 cycleRepeat(){this.repeat={off:'all',all:'one',one:'off'}[this.repeat];this.shuffleNext=[];this.schedulePrefetch();checkpoint(this)},
 remove(i){
   if(i<0||i>=this.queue.length)return
   this.rememberRandom(this.queue[i].id)
   if(this.shuffle){const map=Array.from({length:this.queue.length},(_,j)=>j===i?-1:j>i?j-1:j);const {order,cursor}=remapShuffle(this.shuffleOrder,this.shuffleCursor,map);this.shuffleOrder=order;this.shuffleCursor=cursor}
   if(i===this.index){generation++;preparing=false;pendingSeek=null;source?.cancelPrefetch?.();releaseResource(this.resource);this.resource=null;this.preparation='';this.resourceError=null;stopListening();newListening(null);pauseForChange();audio.removeAttribute('src');audio.load();this.queue.splice(i,1);this.index=-1;this.position=0;this.duration=0;this.playing=false;this.loading=false}else{this.queue.splice(i,1);if(i<this.index)this.index--}
   if(!this.queue.length)this.clearRandomSource()
   this.shuffleNext=[];saveQueue(this);this.schedulePrefetch();this.refillRandom()
 },
 move(i,d){
   if(i<0||i>=this.queue.length)return
   if(this.shuffle){
     const at=this.shuffleOrder.indexOf(i),j=at+d;if(at<0||j<0||j>=this.shuffleOrder.length)return
     ;[this.shuffleOrder[at],this.shuffleOrder[j]]=[this.shuffleOrder[j],this.shuffleOrder[at]]
     if(this.index>=0)this.shuffleCursor=this.shuffleOrder.indexOf(this.index)
   }else{
     const j=i+d;if(j<0||j>=this.queue.length)return
     ;[this.queue[i],this.queue[j]]=[this.queue[j],this.queue[i]];if(this.index===i)this.index=j;else if(this.index===j)this.index=i
   }
   this.shuffleNext=[];this.schedulePrefetch();saveQueue(this)
 },
 reset(){this.clearRandomSource();wantPlay=false;generation++;preparing=false;pendingSeek=null;source?.cancelPrefetch?.();releaseResource(this.resource);this.resource=null;this.preparation='';this.resourceError=null;this.shuffleOrder=[];this.shuffleCursor=-1;this.shuffleNext=[];stopListening();newListening(null);source?.listening?.reset();pauseForChange();audio.removeAttribute('src');audio.load();this.queue=[];this.index=-1;this.playing=false;this.position=0;this.duration=0;this.loading=false;this.error='';this.media();saveQueue(this)},
 media(){if(!('mediaSession'in navigator))return;try{const t=this.current;navigator.mediaSession.metadata=t?new MediaMetadata({title:t.title,artist:t.artist,album:t.album,artwork:source?.artwork(t,this.resource)||[]}):null;navigator.mediaSession.playbackState=t?(this.playing?'playing':'paused'):'none';if(t&&this.duration>0)navigator.mediaSession.setPositionState({duration:this.duration,position:Math.min(this.duration,this.position),playbackRate:1})}catch{}}
 }
})
