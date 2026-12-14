import {createPlaybackContract} from './playback-contract.js'
import {useBrowserPlayer} from './browser-player.js'
import {browserStorage,playbackPersistence} from '../../app/session/session-state.js'
import {describeSignalPath,describeSignalToast} from './audio-diagnostics.js'
import {streamLabel} from './stream-quality.js'

// Each controller owns its lifecycle, presentation and interaction policy.
// The Browser execution strategy and store are deliberately left untouched.
export function createBrowserController(pinia,offline){
 let store=null
 const get=()=>store??=useBrowserPlayer(pinia)
 const start=()=>{const existing=store,s=get();if(!s._initialized){if(existing)s.$reset();s.init()}}
 return {
  ...createPlaybackContract(get),features:{qualitySelection:true,fade:true},
  init:start,prepare:async()=>{},
  async enter(tracks){start();get().restoreSession(tracks)},
  async activate(){start();await get().loadStreamingSettings()},
  detach(){store?.disposeMode()},
  clear(){if(store?._initialized){store.clearSession();store.disposeMode()}else playbackPersistence(browserStorage(),offline?'.offline':'').clear();store?.$reset()},
  loadStreamingSettings(){return get().loadStreamingSettings()},
  seekInput(value){return get().seek(value)},seekCommit(){},volumeInput(value){return get().setVolume(value)},volumeCommit(){},
  signalPath(track,isCurrent){const s=get();return describeSignalPath({track,resource:isCurrent?s.resource:null,player:s,isCurrent,offline})},
  toast(signal){const s=get();return signal?describeSignalToast(s,offline):s.error},
  get output(){const s=get(),label=streamLabel(s.resource?.stream);return {label,status:'',title:'',sidebarTitle:s.preparation||(s.resource?.transport==='temporary'?'Playback Cache':s.resource?.mode==='transcoded'?'Transcoded · Cached':s.resource?.reason||'未播放'),sidebarDetail:label}},
  get quality(){const s=get();return {id:s.qualityId,override:s.qualityOverride,capabilities:s.capabilities}},
  get resource(){return get().resource},get resourceError(){return get().resourceError},get preparation(){return get().preparation},get fadeEnabled(){return get().fadeEnabled},get outputProbePending(){return get().outputProbePending},
  outputRefreshLabel:'刷新输出设备 · 下次播放前刷新',
  refreshOutput(){return get().refreshOutput()},setQuality(value){return get().setQuality(value)},setFadeEnabled(value){return get().setFadeEnabled(value)}
 }
}
