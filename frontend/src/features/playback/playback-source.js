import {api} from '../../core/http/api'
import {useLibrary} from '../library/library'
import {ListeningSession} from './listening'
import {qualityOptions} from './stream-quality'
import {prepareStream} from './stream-resource'

export function networkQuality(state){return state.qualityOverride||state.streamSettings.default_quality}
export function savedQuality(){try{const v=localStorage.getItem('resonance.quality');return qualityOptions.some(q=>q.value===v)?v:null}catch{return null}}
function originalResource(t){return {state:'ready',track_id:t.id,quality:'original',mode:'direct',reason:'Original · Direct Play',source:{...t,basis:'library-index'},stream:{...t,basis:'library-index',mime:({FLAC:'audio/flac',AAC:'audio/mp4',ALAC:'audio/mp4',MP3:'audio/mpeg',WAV:'audio/wav',VORBIS:'audio/ogg',OPUS:'audio/ogg'})[t.codec]||''},url:'/api/stream/'+encodeURIComponent(t.id)}}

// Owns network-only side effects for one player lifecycle.
function listeningTracker(storage){
  if(storage===undefined){try{storage=localStorage}catch{storage=null}}
  let listening=null,sending=false,disposed=false,enabled=false
  const pending=new Map(),prefix='resonance.listening.pending.'
  // Immutable batches are saved before transmission, so retry after refresh is safe.
  try{for(let i=0;i<storage.length;i++){const key=storage.key(i);if(key?.startsWith(prefix)){const event=JSON.parse(storage.getItem(key));if(event?.segments?.length)pending.set(key,event)}}}catch{}
  function orderedPending(){
    // localStorage enumeration order is not a delivery guarantee. Always send
    // the qualifying first batch before any tail for that session.
    return [...pending].sort(([,a],[,b])=>Number(!!b.initial)-Number(!!a.initial)||a.segments[0].start-b.segments[0].start)
  }
  function acknowledge(key){pending.delete(key);try{storage.removeItem(key)}catch{}}
  async function flush(){
    if(disposed||!enabled||sending||!pending.size)return
    sending=true
    try{while(!disposed&&enabled&&pending.size){
      const [key,event]=orderedPending()[0]
      try{await useLibrary().recordPlay(event);acknowledge(key)}
      catch(e){if(disposed)break;if([400,404,422].includes(e.status)){acknowledge(key);continue}break}
    }}finally{sending=false}
  }
  function report(force=false){let event,added=false;while((event=listening?.event(force))){added=true;const key=prefix+event.segments[0].id;pending.set(key,event);try{storage.setItem(key,JSON.stringify(event))}catch{}}if(added)flush()}
  function select(track,id,saved){report(true);listening=track?new ListeningSession(track.id,id,saved):null}
  function pagehide(){
    report(true)
    if(!enabled)return
    // If qualification is still pending, only send that batch on pagehide;
    // tails must not overtake it. For already acknowledged sessions, tails
    // can be delivered out of order (the server deduplicates by segment ID).
    const initialPending=new Set([...pending.values()].filter(event=>event.initial).map(event=>event.session_id))
    for(const [key,event] of orderedPending()){if(initialPending.has(event.session_id)&&!event.initial)continue;api('/play-events','POST',event,undefined,{keepalive:true}).then(()=>acknowledge(key)).catch(()=>{})}
  }
  return {flush,select,pagehide,
    activate(){enabled=true;flush()},
    deactivate(){enabled=false},
    snapshot(){return listening?.snapshot()??null},
    start(track,{position,now}){enabled=true;if(!listening&&track)select(track);if(!listening?.anchor)listening?.start(position,now)},
    sample({position,now,rate}){if(!listening)return;listening.sample(position,now,rate);report()},
    stop(){report(true);listening?.stop()},
    reset(){select(null)},
    dispose(){pagehide();disposed=true;listening=null}
  }
}

export function createNetworkPlayback({getResource,prefetchEnabled,updateBrowser}){
  const listening=listeningTracker()
  let prefetchTimer,leaseTimer,playTimer,disposed=false
  function cancelPrefetch(){clearTimeout(prefetchTimer)}
  return {
    qualityId:networkQuality,
    emptyMessage:'没有可播放的在线曲目',
    preparation:quality=>quality==='original'?'':'正在准备音频…',
    settings:()=>api('/quality-profiles'),
    randomTracks:(selection,exclude,recent,limit)=>api('/tracks/random','POST',{selection,exclude,recent,limit}),
    changeQuality(state,value){
      if(value!==null&&!qualityOptions.some(q=>q.value===value))return false
      state.qualityOverride=value
      try{if(value===null)localStorage.removeItem('resonance.quality');else localStorage.setItem('resonance.quality',value)}catch{}
      return true
    },
    load(track,quality,context){return quality==='original'?originalResource(track):prepareStream(track.id,quality,context)},
    describe(track,quality,update,onError){if(quality==='original')api('/stream/prepare','POST',{track_id:track.id,quality}).then(update).catch(error=>onError?.(error))},
    artwork(track){return track.cover?[{src:location.origin+'/api/artwork/'+track.cover,type:'image/jpeg'}]:[]},
    listening,
    start(){
      leaseTimer=setInterval(()=>{if(disposed)return;const resource=getResource();if(resource?.key)api('/stream/status/'+resource.key+'?lease=1').catch(()=>{});updateBrowser()},45000)
      window.addEventListener('online',listening.flush)
      playTimer=setInterval(listening.flush,15000)
    },
    cancelPrefetch,
    prefetch(track,quality){
      if(disposed||!prefetchEnabled()||quality==='original')return
      prefetchTimer=setTimeout(()=>{if(disposed)return;api('/stream/prepare','POST',{track_id:track.id,quality,prefetch:true}).catch(()=>{})},250)
    },
    dispose(){disposed=true;cancelPrefetch();clearInterval(leaseTimer);clearInterval(playTimer);window.removeEventListener('online',listening.flush);listening.dispose()}
  }
}

// The default is online. A feature may choose another source before mounting a player.
let sourceFactory=createNetworkPlayback
export function configurePlaybackSource(factory=createNetworkPlayback){sourceFactory=factory}
export function createPlaybackSource(context){return sourceFactory(context)}
