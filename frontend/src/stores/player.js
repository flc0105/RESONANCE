import {defineStore} from 'pinia'
import {markRaw,watch} from 'vue'
import {browserStorage,playbackPersistence} from '../session-state'
import {defaultStreaming} from '../stream-quality'
import {shuffledIndices,newShuffleOrder,nextShuffleOrder,validShuffleState,remapShuffle,sequentialNext} from '../queue-order.js'
import {createPlaybackSource,networkQuality,savedQuality} from '../playback-source'
const audio=markRaw(new Audio()); audio.preload='metadata'
let modeCleanup=[],source,persistence
let persistenceActive=false,checkpointTimer=null
function checkpoint(store){clearTimeout(checkpointTimer);checkpointTimer=null;if(persistenceActive)persistence.savePosition(store)}
let generation=0,pendingSeek=null,preparing=false,wantPlay=false
function releaseResource(resource){source?.cancel?.();source?.release?.(resource)}
function sample(){if(!preparing&&pendingSeek===null)source?.listening?.sample()}
function stopListening(){if(!audio.seeking)sample();source?.listening?.stop()}
function newListening(track,id){source?.listening?.select(track,id)}
function saveQueue(store){if(persistenceActive)persistence.saveQueue(store,source?.listening?.snapshot())}

export const usePlayer=defineStore('player',{
 state:()=>({queue:[],index:-1,lyricOverride:null,playing:false,position:0,duration:0,volume:1,shuffle:false,repeat:'off',error:'',loading:false,qualityOverride:savedQuality(),streamSettings:{...defaultStreaming},capabilities:{ffmpeg:null,ffprobe:null},resource:null,preparation:'',shuffleOrder:[],shuffleCursor:-1,shuffleNext:[],browser:{ready:0,network:0,buffered:0, support:'',output:'System Default',deviceKnown:false}}),
 getters:{current:s=>s.queue[s.index]||null,upNextIndices:s=>s.shuffle?s.shuffleOrder.slice(s.shuffleCursor+1):Array.from({length:Math.max(0,s.queue.length-s.index-1)},(_,i)=>s.index+i+1),upNext:s=>s.upNextIndices.map(i=>s.queue[i]),qualityId:s=>source?source.qualityId(s):networkQuality(s)},
 actions:{
 init(){
   if(this._initialized)return
   this._initialized=true
   source=createPlaybackSource(audio,this)
   persistence=playbackPersistence(browserStorage(),source.persistenceSuffix||'')
   const store=this
   const listen=(target,name,fn)=>{
     target?.addEventListener?.(name,fn)
     modeCleanup.push(()=>target?.removeEventListener?.(name,fn))
   }
   const observe=(...args)=>modeCleanup.push(watch(...args))
   observe([()=>store.queue,()=>store.index,()=>store.shuffle,()=>store.repeat,()=>store.shuffleOrder,()=>store.shuffleCursor],()=>{
     if(persistenceActive){clearTimeout(checkpointTimer);checkpointTimer=null;saveQueue(store)}
   },{deep:true,flush:'post'})
   observe(()=>store.position,()=>{
     if(persistenceActive&&!checkpointTimer)checkpointTimer=setTimeout(()=>checkpoint(store),1000)
   })
   listen(window,'pagehide',()=>{if(persistenceActive)saveQueue(store);if(!audio.paused&&!audio.seeking)sample();source?.listening?.pagehide?.()})
   listen(document,'visibilitychange',()=>{if(document.visibilityState==='hidden'&&persistenceActive)saveQueue(store)})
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
     store.playing=true;store.loading=false;store.error='';store.media();if(newSession)saveQueue(store)
   })
   listen(audio,'pause',()=>{
     if(preparing||!audio.paused)return
     stopListening();store.playing=false;store.media();checkpoint(store)
   })
   listen(audio,'waiting',()=>{if(!preparing){stopListening();store.loading=true}})
   listen(audio,'canplay',()=>{if(!preparing)store.loading=false})
   listen(audio,'ended',()=>{
     if(preparing||!audio.ended)return
     stopListening();store.position=audio.currentTime
     if(store.repeat==='one'){newListening(store.current);audio.currentTime=0;store.position=0;saveQueue(store);store.resume()}
     else store.next(true)
   })
   listen(audio,'error',()=>{
     if(preparing||!store.current||!audio.getAttribute('src'))return
     source?.listening?.stop();store.loading=false;store.playing=false
     store.error='无法播放此文件，请检查文件、登录状态或浏览器格式支持。'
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
   for(const event of ['progress','loadeddata','playing','waiting','pause','emptied','error'])listen(audio,event,()=>store.updateBrowser())
   listen(navigator.mediaDevices,'devicechange',()=>store.detectOutput())
   source.start?.()
   try{this.volume=Number(localStorage.getItem('resonance.volume')??1);audio.volume=Math.min(1,Math.max(0,this.volume))}catch{}
   if('mediaSession' in navigator){
     const handlers={play:()=>this.resume(),pause:()=>this.pause(),nexttrack:()=>this.next(),previoustrack:()=>this.prev(),seekto:d=>this.seek(d.seekTime),seekbackward:d=>this.seek(this.position-(d.seekOffset||10)),seekforward:d=>this.seek(this.position+(d.seekOffset||10))}
     for(const [action,fn] of Object.entries(handlers)){try{navigator.mediaSession.setActionHandler(action,fn)}catch{}}
   }
 },
 restoreSession(availableTracks){
   if(persistenceActive)return
   const saved=persistence.load()
   if(saved){
     if(availableTracks){
       const map=new Map(availableTracks.map(t=>[t.id,t])),indices=[],queue=[]
       for(const t of saved.queue){indices.push(map.has(t.id)?queue.length:-1);if(map.has(t.id))queue.push(map.get(t.id))}
       if(saved.shuffleOrder){const remapped=remapShuffle(saved.shuffleOrder,saved.shuffleCursor,indices);saved.shuffleOrder=remapped.order;saved.shuffleCursor=remapped.cursor}
       saved.index=indices[saved.index]??-1;saved.queue=queue;if(saved.index<0)saved.position=0
     }
     this.queue=saved.queue;this.index=saved.index;this.position=saved.position;this.duration=this.current?.duration||0;this.shuffle=saved.shuffle;this.repeat=saved.repeat
     if(this.shuffle&&validShuffleState(saved.shuffleOrder,saved.shuffleCursor,this.queue.length,this.index)){this.shuffleOrder=saved.shuffleOrder;this.shuffleCursor=saved.shuffleCursor;this.shuffleNext=[]}else this.resetShuffle(this.index)
     this.playing=false;this.loading=false;wantPlay=false;this.resource=null;if(saved.listening?.trackId===this.current?.id&&saved.listening)newListening(this.current,saved.listening.id);this.media()
   }
   persistenceActive=true;source?.listening?.activate()
 },
 clearSession(){persistenceActive=false;clearTimeout(checkpointTimer);checkpointTimer=null;persistence.clear();this.reset();source?.listening?.deactivate()},
 playTrack(items,i=0){const t=items[i];if(!t)return;if(this.current?.id===t.id){this.toggle();return}if(t.available!==0)this.playList(items,i)},
 playQueueItem(i){if(i===this.index){this.toggle();return}this.select(i)},
 // An explicit null start chooses the first entry from a freshly shuffled order.
 playList(items,i=0,shuffle=this.shuffle){
   const list=items.filter(t=>t.available!==0);if(!list.length){this.error=source.emptyMessage;return}
   const first=i===null&&shuffle?-1:items[i]?.available!==0&&items[i]?items.slice(0,i).filter(t=>t.available!==0).length:0
   this.queue=list;this.shuffle=shuffle;this.resetShuffle(first)
   this.select(first<0?this.shuffleOrder[0]:first)
 },
 resetShuffle(first=-1){this.shuffleOrder=this.shuffle?newShuffleOrder(this.queue.length,first):[];this.shuffleCursor=this.shuffle&&first>=0?0:-1;this.shuffleNext=[]},
 selectShuffle(i){
   if(!this.shuffle)return
   const at=this.shuffleOrder.indexOf(i)
   if(at<0){this.resetShuffle(i);return}
   // An explicit jump to an unplayed entry promotes it to the next position.
   if(at>this.shuffleCursor+1){this.shuffleOrder.splice(at,1);this.shuffleOrder.splice(this.shuffleCursor+1,0,i);this.shuffleCursor++}
   else this.shuffleCursor=at
   this.shuffleNext=[]
 },
 shuffleCandidate(){
   if(this.shuffleCursor+1<this.shuffleOrder.length)return this.shuffleOrder[this.shuffleCursor+1]
   if(this.repeat!=='all'||!this.queue.length)return -1
   if(!this.shuffleNext.length)this.shuffleNext=nextShuffleOrder(this.queue.length,this.index)
   return this.shuffleNext[0]
 },
 async loadStreamingSettings(){const provider=source;if(!provider?.settings)return;try{const prev=this.qualityId;const data=await provider.settings();if(source!==provider)return;this.streamSettings=data.settings;this.capabilities={ffmpeg:data.ffmpeg,ffprobe:data.ffprobe};if(this.current&&prev!==this.qualityId)this.loadResource(this.position,preparing?wantPlay:!audio.paused);else this.schedulePrefetch()}catch{}},
 updateBrowser(){let end=0;try{for(let i=0;i<audio.buffered.length;i++)if(audio.buffered.start(i)<=audio.currentTime&&audio.buffered.end(i)>=audio.currentTime)end=audio.buffered.end(i)}catch{};this.browser={...this.browser,ready:audio.readyState,network:audio.networkState,buffered:end,support:this.resource?.stream?.mime?audio.canPlayType(this.resource.stream.mime):''}},
 // Diagnostics may only open a temporary output context while the media engine is idle.
 canProbeOutput(){return !preparing&&!this.loading&&!this.playing&&audio.paused},
 async detectOutput(){let label='System Default',known=false;try{const devices=await navigator.mediaDevices?.enumerateDevices?.();const outputs=devices?.filter(d=>d.kind==='audiooutput')||[];const id=audio.sinkId||'default';const selected=outputs.find(d=>d.deviceId===id);if(selected?.label){label=selected.label;known=true}}catch{}this.browser={...this.browser,output:label,deviceKnown:known}},
 async setQuality(value){const previous=this.qualityId;if(!source?.changeQuality?.(this,value)||previous===this.qualityId)return;if(this.current){const at=this.position,play=preparing||!this.resource?wantPlay:!audio.paused;await this.loadResource(at,play)}else this.schedulePrefetch()},
 select(i){if(i<0||i>=this.queue.length)return;if(this.lyricOverride?.id!==this.queue[i].id)this.lyricOverride=null;stopListening();newListening(null);audio.pause();this.selectShuffle(i);this.index=i;newListening(this.current);this.position=0;this.duration=this.current.duration||0;this.media();saveQueue(this);this.loadResource(0,true)},
 async loadResource(at,play){
   const provider=source,n=++generation,active=()=>n===generation&&source===provider
   provider.cancelPrefetch?.();stopListening();audio.pause();preparing=true;wantPlay=play;pendingSeek=null
   this.playing=false;this.position=at;this.loading=true;this.error='';releaseResource(this.resource);this.resource=null
   const t=this.current,q=this.qualityId
   if(!t){preparing=false;return}
   audio.removeAttribute('src');audio.load();this.preparation=provider.preparation(q)
   try{
     const result=provider.load(t,q,{active,onProgress:message=>{if(active())this.preparation=message}})
     const data=result?.then?await result:result
     if(!active()){provider.release?.(data);return}
     const attached=this.attachResource(data,at,wantPlay)
     provider.onAttach?.(data,replacement=>{if(active())this.attachResource(replacement,this.position,wantPlay)})
     await attached;if(!active())return
     this.schedulePrefetch()
     provider.describe?.(t,q,description=>{if(active()){this.resource=description;this.updateBrowser()}})
   }catch(e){if(!active())return;preparing=false;pendingSeek=null;this.loading=false;this.playing=false;this.preparation='';this.error=e.message||'音频准备失败'}
 },
 // All audio resources use the same attachment and playback lifecycle.
 async attachResource(data,at,play){stopListening();preparing=true;audio.pause();this.resource=data;this.position=at;pendingSeek=at>0?at:null;wantPlay=play;this.playing=false;this.error='';this.loading=true;this.preparation='';preparing=false;audio.src=data.url;audio.load();this.updateBrowser();this.detectOutput();this.media();if(wantPlay)await this.resume();else this.loading=false},
 // The same audio engine can be mounted again without retaining old mode callbacks.
 disposeMode(){
   if(!this._initialized)return;this.leaveMode()
   persistenceActive=false;clearTimeout(checkpointTimer);checkpointTimer=null
   generation++;wantPlay=false;preparing=false;pendingSeek=null;source?.dispose?.();source=null
   for(const cleanup of modeCleanup)cleanup?.();modeCleanup=[];this._initialized=false
   if('mediaSession' in navigator){for(const action of ['play','pause','nexttrack','previoustrack','seekto','seekbackward','seekforward']){try{navigator.mediaSession.setActionHandler(action,null)}catch{}}try{navigator.mediaSession.metadata=null;navigator.mediaSession.playbackState='none';navigator.mediaSession.setPositionState()}catch{}}
 },
 // Save the active mode's queue, stop the media resource and invalidate pending reads before navigation.
 leaveMode(){this.pause();if(persistenceActive)saveQueue(this);generation++;preparing=false;pendingSeek=null;source?.cancelPrefetch?.();stopListening();newListening(null);releaseResource(this.resource);this.resource=null;this.preparation='';this.playing=false;this.loading=false;audio.removeAttribute('src');audio.load();this.media()},
 async resume(){const n=generation;if(!this.current)return;if(preparing){wantPlay=true;return}if(!this.resource||audio.error){if(source?.listening&&!source.listening.snapshot()&&this.duration>0&&this.position>=this.duration)this.position=0;this.loadResource(this.position,true);return}if(audio.ended){if(!source?.listening?.snapshot())newListening(this.current);saveQueue(this)}wantPlay=true;try{await audio.play()}catch(e){if(n===generation&&e.name!=='AbortError'){this.loading=false;this.error='播放未开始，请再次点击播放或检查文件。'}}},
 pause(){wantPlay=false;audio.pause()},
 toggle(){if(!this.current)return;if(preparing){wantPlay=!wantPlay;return}audio.paused?this.resume():this.pause()},
 seek(v){if(this.current&&Number.isFinite(Number(v))){const t=Math.max(0,Math.min(this.duration||0,Number(v)));if(preparing||pendingSeek!==null)return;if(!this.resource){this.position=t;this.media();return}try{stopListening();audio.currentTime=t;this.position=t}catch{}}},
 schedulePrefetch(){source?.cancelPrefetch?.();const n=this.repeat==='one'?this.index:this.shuffle?this.shuffleCandidate():sequentialNext(this.queue.length,this.index,this.repeat);const t=this.queue[n];if(this.resource&&t&&n!==this.index)source?.prefetch?.(t,this.qualityId)},
 toggleShuffle(){this.shuffle=!this.shuffle;this.resetShuffle(this.index);this.schedulePrefetch();saveQueue(this)},
 setVolume(v){this.volume=Math.max(0,Math.min(1,Number(v)));try{audio.volume=this.volume;localStorage.setItem('resonance.volume',String(this.volume))}catch{}},
 add(items){
   const oldLength=this.queue.length;this.queue.push(...items.filter(t=>t.available!==0))
   if(this.shuffle){const additions=Array.from({length:this.queue.length-oldLength},(_,i)=>oldLength+i);const pending=this.shuffleOrder.slice(this.shuffleCursor+1);this.shuffleOrder=[...this.shuffleOrder.slice(0,this.shuffleCursor+1),...shuffledIndices([...pending,...additions])]}
   this.shuffleNext=[];this.schedulePrefetch();saveQueue(this)
 },
 next(ended=false){
   const n=this.shuffle?this.shuffleCandidate():sequentialNext(this.queue.length,this.index,this.repeat)
   if(n>=0){if(this.shuffle&&this.shuffleCursor+1>=this.shuffleOrder.length){this.shuffleOrder=this.shuffleNext;this.shuffleCursor=-1;this.shuffleNext=[]}this.select(n)}
   else if(ended){newListening(null);this.playing=false;this.loading=false;saveQueue(this)}
 },
 prev(){if(this.position>3){this.seek(0);return}if(this.shuffle){const at=this.index<0?this.shuffleCursor:this.shuffleCursor-1;if(at>=0)this.select(this.shuffleOrder[at]);else this.seek(0);return}if(this.index>0)this.select(this.index-1);else if(this.repeat==='all'&&this.queue.length)this.select(this.queue.length-1);else this.seek(0)},
 cycleRepeat(){this.repeat={off:'all',all:'one',one:'off'}[this.repeat];this.shuffleNext=[];this.schedulePrefetch();saveQueue(this)},
 remove(i){
   if(i<0||i>=this.queue.length)return
   if(this.shuffle){const map=Array.from({length:this.queue.length},(_,j)=>j===i?-1:j>i?j-1:j);const {order,cursor}=remapShuffle(this.shuffleOrder,this.shuffleCursor,map);this.shuffleOrder=order;this.shuffleCursor=cursor}
   if(i===this.index){this.lyricOverride=null;generation++;preparing=false;pendingSeek=null;source?.cancelPrefetch?.();releaseResource(this.resource);this.resource=null;this.preparation='';stopListening();newListening(null);audio.pause();audio.removeAttribute('src');audio.load();this.queue.splice(i,1);this.index=-1;this.position=0;this.duration=0;this.playing=false;this.loading=false}else{this.queue.splice(i,1);if(i<this.index)this.index--}
   this.shuffleNext=[];saveQueue(this);this.schedulePrefetch()
 },
 move(i,d){
   const j=i+d;if(i<0||i>=this.queue.length||j<0||j>=this.queue.length)return
   ;[this.queue[i],this.queue[j]]=[this.queue[j],this.queue[i]];if(this.index===i)this.index=j;else if(this.index===j)this.index=i
   if(this.shuffle)this.shuffleOrder=this.shuffleOrder.map(k=>k===i?j:k===j?i:k)
   this.shuffleNext=[];this.schedulePrefetch();saveQueue(this)
 },
 reset(){wantPlay=false;this.lyricOverride=null;generation++;preparing=false;pendingSeek=null;source?.cancelPrefetch?.();releaseResource(this.resource);this.resource=null;this.preparation='';this.shuffleOrder=[];this.shuffleCursor=-1;this.shuffleNext=[];stopListening();newListening(null);source?.listening?.reset();audio.pause();audio.removeAttribute('src');audio.load();this.queue=[];this.index=-1;this.playing=false;this.position=0;this.duration=0;this.loading=false;this.error='';this.media();saveQueue(this)},
 media(){if(!('mediaSession'in navigator))return;try{const t=this.current;navigator.mediaSession.metadata=t?new MediaMetadata({title:t.title,artist:t.artist,album:t.album,artwork:source?.artwork(t,this.resource)||[]}):null;navigator.mediaSession.playbackState=t?(this.playing?'playing':'paused'):'none';if(t&&this.duration>0)navigator.mediaSession.setPositionState({duration:this.duration,position:Math.min(this.duration,this.position),playbackRate:1})}catch{}}
 }
})
