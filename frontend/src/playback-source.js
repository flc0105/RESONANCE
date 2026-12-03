import {api} from './api'
import {useLibrary} from './stores/library'
import {ListeningSession} from './listening'
import {qualityOptions} from './stream-quality'
import {prepareStream} from './stream-resource'

export function networkQuality(state){return state.qualityOverride||state.streamSettings.default_quality}
export function savedQuality(){try{const v=localStorage.getItem('resonance.quality');return qualityOptions.some(q=>q.value===v)?v:null}catch{return null}}
function originalResource(t){return {state:'ready',track_id:t.id,quality:'original',mode:'direct',reason:'Original · Direct Play',source:{...t,basis:'library-index'},stream:{...t,basis:'library-index',mime:({FLAC:'audio/flac',AAC:'audio/mp4',ALAC:'audio/mp4',MP3:'audio/mpeg',WAV:'audio/wav',OGG:'audio/ogg',OPUS:'audio/ogg'})[t.codec]||''},url:'/api/stream/'+encodeURIComponent(t.id)}}

// Owns network-only side effects for one player lifecycle.
function listeningTracker(audio){
  let listening=null,sending=false,disposed=false
  const pending=new Map()
  async function flush(){
    if(disposed||sending||!pending.size)return
    sending=true
    try{for(const [id,event] of pending){
      if(disposed)break
      try{await useLibrary().recordPlay(event);if(disposed)break;if(pending.get(id)===event)pending.delete(id)}
      catch(e){if(disposed)break;if([400,404,422].includes(e.status)){if(pending.get(id)===event)pending.delete(id);continue}break}
    }}finally{sending=false}
  }
  function report(force=false){const event=listening?.event(force);if(event){pending.set(event.session_id,event);flush()}}
  function select(track){report(true);listening=track?new ListeningSession(track.id,track.duration):null}
  function pagehide(){
    report(true)
    for(const event of pending.values())api('/play-events','POST',event,undefined,{keepalive:true}).catch(()=>{})
  }
  return {flush,select,pagehide,
    start(track){if(!listening&&track)select(track);listening?.start(audio.currentTime,performance.now())},
    sample(){if(!listening)return;listening.sample(audio.currentTime,performance.now(),audio.playbackRate);report()},
    stop(){report(true);listening?.stop()},
    reset(){listening=null;pending.clear()},
    dispose(){pagehide();disposed=true;listening=null;pending.clear()}
  }
}

export function createNetworkPlayback(audio,store){
  const listening=listeningTracker(audio)
  let prefetchTimer,leaseTimer,playTimer,disposed=false
  function cancelPrefetch(){clearTimeout(prefetchTimer)}
  return {
    qualityId:networkQuality,
    emptyMessage:'没有可播放的在线曲目',
    preparation:quality=>quality==='original'?'':'正在准备音频…',
    settings:()=>api('/quality-profiles'),
    changeQuality(state,value){
      if(value!==null&&!qualityOptions.some(q=>q.value===value))return false
      state.qualityOverride=value
      try{if(value===null)localStorage.removeItem('resonance.quality');else localStorage.setItem('resonance.quality',value)}catch{}
      return true
    },
    load(track,quality,context){return quality==='original'?originalResource(track):prepareStream(track.id,quality,context)},
    describe(track,quality,update){if(quality==='original')api('/stream/prepare','POST',{track_id:track.id,quality}).then(update).catch(()=>{})},
    artwork(track){return track.cover?[{src:location.origin+'/api/artwork/'+track.cover,type:'image/jpeg'}]:[]},
    listening,
    start(){
      leaseTimer=setInterval(()=>{if(disposed)return;if(store.resource?.key)api('/stream/status/'+store.resource.key+'?lease=1').catch(()=>{});store.updateBrowser()},45000)
      window.addEventListener('online',listening.flush)
      playTimer=setInterval(listening.flush,15000)
    },
    cancelPrefetch,
    prefetch(track,quality){
      if(disposed||!store.streamSettings.prefetch||quality==='original')return
      prefetchTimer=setTimeout(()=>{if(disposed)return;api('/stream/prepare','POST',{track_id:track.id,quality,prefetch:true}).catch(()=>{})},250)
    },
    dispose(){disposed=true;cancelPrefetch();clearInterval(leaseTimer);clearInterval(playTimer);window.removeEventListener('online',listening.flush);listening.dispose()}
  }
}

// The default is online. A feature may choose another source before mounting a player.
let sourceFactory=createNetworkPlayback
export function configurePlaybackSource(factory=createNetworkPlayback){sourceFactory=factory}
export function createPlaybackSource(audio,store){return sourceFactory(audio,store)}
