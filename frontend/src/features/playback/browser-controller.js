import {createPlaybackContract} from './playback-contract.js'
import {useBrowserPlayer} from './browser-player.js'
import {browserStorage,playbackPersistence} from '../../app/session/session-state.js'
import {describeSignalPath,describeSignalToast} from './audio-diagnostics.js'
import {streamLabel,fileSize} from './stream-quality.js'
import {classifySpec} from './signal-spec.js'

// Each controller owns its lifecycle, presentation and interaction policy.
// The Browser execution strategy and store are deliberately left untouched.
export function createBrowserController(pinia,offline){
 let store=null,blockedSeek=false
 const get=()=>store??=useBrowserPlayer(pinia)
 const start=()=>{const existing=store,s=get();if(!s._initialized){if(existing)s.$reset();s.init()}}
 const detach=()=>{blockedSeek=false;return store?.disposeMode()}
 const transfer=resource=>{
  if(!resource?.stream)return null
  const source=resource.source.size,stream=resource.stream.size
  return {sourceSize:fileSize(source),streamSize:fileSize(stream),sizeChange:source?(stream<=source?'减少 ':'增加 ')+Math.abs((1-stream/source)*100).toFixed(1)+'%':'未知',cache:resource.mode==='local'?'离线下载':resource.transport==='temporary'?'播放缓存':resource.mode==='transcoded'?(resource.cache_hit?'命中缓存':'已转码完成'):'无需转码'}
 }
 return {
  ...createPlaybackContract(get),
  init:start,prepare:async()=>{},
  async enter({tracks,signal}={}){start();await get().loadStreamingSettings();if(signal?.aborted)return;get().restoreSession(tracks)},
  leave:detach,detach,
  clear(){if(store?._initialized){store.clearSession();store.disposeMode()}else playbackPersistence(browserStorage(),offline?'.offline':'').clear();store?.$reset()},
  refreshPreferences(){return get().loadStreamingSettings()},
  seekInput(value){const result=get().seek(value);blockedSeek=result===false;return result},seekCommit(){const blocked=blockedSeek;blockedSeek=false;return get().seekCommit(blocked)},volumeInput(value){return get().setVolume(value)},volumeCommit(){},
  observeSignalPath(){return get().readOutput()},
  signalPath(track,isCurrent,diagnostic){const s=get(),raw=isCurrent?s.resource:null,codecs=diagnostic?.codecs;const resource=raw?{...raw,source:classifySpec(raw.source,codecs),stream:classifySpec(raw.stream,codecs)}:null;return {nodes:describeSignalPath({track:classifySpec(track,codecs),resource,player:s,isCurrent,offline,output:diagnostic?.snapshot,probe:diagnostic?.probe}),qualityPanel:true,transfer:isCurrent?transfer(s.resource):null}},
  toast(signal){const s=get();return signal?describeSignalToast(s,offline):s.error},
  get presentation(){const s=get();return {preparation:s.preparation,notice:s.resourceError?{message:s.resourceError.message,code:s.resourceError.code}:null}},
  get output(){const s=get(),label=streamLabel(s.resource?.stream),disabled=!s.canMeasureOutput();return {label,status:'',title:'',sidebarTitle:s.preparation||(s.resource?.transport==='temporary'?'Playback Cache':s.resource?.mode==='transcoded'?'Transcoded · Cached':s.resource?.reason||'未播放'),sidebarDetail:label,refreshLabel:disabled?'暂停后刷新输出设备':'刷新输出设备',refreshPending:false,refreshDisabled:disabled,refresh:()=>s.refreshOutput()}},
  get qualityControl(){const s=get();return {id:s.qualityId,override:s.qualityOverride,capabilities:{...s.capabilities},streamLabel:streamLabel(s.resource?.stream),streamSize:s.resource?.stream?fileSize(s.resource.stream.size):null,preparation:s.preparation,errorMessage:s.resourceError?.message||'',select:value=>s.setQuality(value)}},
  get fadeControl(){return {enabled:get().fadeEnabled,set:value=>get().setFadeEnabled(value)}}
 }
}
