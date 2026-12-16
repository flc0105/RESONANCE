import {createPlaybackContract} from './playback-contract.js'
import {useBrowserPlayer} from './browser-player.js'
import {browserStorage,playbackPersistence} from '../../app/session/session-state.js'
import {streamLabel,fileSize} from './stream-quality.js'

// The controller owns the playback lifecycle and ordinary presentation.
// Diagnostic consumers receive facts, not rendered nodes.
export function createBrowserController(pinia,offline){
 let store=null,blockedSeek=false,enabledLibraries=null
 const get=()=>store??=useBrowserPlayer(pinia)
 const start=()=>{const existing=store,s=get();if(!s._initialized){if(existing)s.$reset();s.init()}}
 const detach=()=>{blockedSeek=false;return store?.disposeMode()}
 return {
  ...createPlaybackContract(get),
  init:start,prepare:async()=>{},
  async enter({tracks,signal}={}){start();await get().loadStreamingSettings();if(signal?.aborted)return;get().restoreSession(tracks);if(!offline&&enabledLibraries!==null)get().retainEnabledLibraries(enabledLibraries)},
  retainEnabledLibraries(libraries){if(offline)return;enabledLibraries=[...libraries];if(store?._initialized)store.retainEnabledLibraries(enabledLibraries)},
  leave:detach,detach,
  clear(){enabledLibraries=null;if(store?._initialized){store.clearSession();store.disposeMode()}else playbackPersistence(browserStorage(),offline?'.offline':'').clear();store?.$reset()},
  refreshPreferences(){return get().loadStreamingSettings()},
  seekInput(value){const result=get().seek(value);blockedSeek=result===false;return result},seekCommit(){const blocked=blockedSeek;blockedSeek=false;return get().seekCommit(blocked)},volumeInput(value){return get().setVolume(value)},volumeCommit(){},
  observeSignalPath(){return get().readOutput()},
  diagnosticFacts(){const s=get();return {resource:s.resource,player:{browser:{...s.browser},playing:s.playing,loading:s.loading,preparation:s.preparation,resourceError:s.resourceError},offline}},
  transportSnapshot(){return get().transportSnapshot()},
  toast(){return get().error},
  get presentation(){const s=get();return {preparation:s.preparation,notice:s.resourceError?{message:s.resourceError.message,code:s.resourceError.code}:null}},
  get output(){const s=get(),label=streamLabel(s.resource?.stream);return {label,status:'',title:'',sidebarTitle:s.preparation||(s.resource?.transport==='temporary'?'Playback Cache':s.resource?.mode==='transcoded'?'Transcoded · Cached':s.resource?.reason||'未播放'),sidebarDetail:label}},
  get qualityControl(){const s=get();return {id:s.qualityId,override:s.qualityOverride,capabilities:{...s.capabilities},streamLabel:streamLabel(s.resource?.stream),streamSize:s.resource?.stream?fileSize(s.resource.stream.size):null,preparation:s.preparation,errorMessage:s.resourceError?.message||'',select:value=>s.setQuality(value)}},
  get fadeControl(){return {enabled:get().fadeEnabled,set:value=>get().setFadeEnabled(value)}}
 }
}
