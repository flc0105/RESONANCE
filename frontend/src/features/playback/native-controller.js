import {createPlaybackContract} from './playback-contract.js'
import {useNativePlayer,resetNative,nativeRequest} from './native-player.js'
import {createNativeConnection} from './native-connection.js'
import {nativeSignalPath,nativeOutputLabel} from './native-diagnostics.js'
import {useLibrary} from '../library/library.js'
import {classifySpec} from './signal-spec.js'

// Commands are bound to the one connection owned by this controller. The Store
// holds observed state only; no remote action can resolve a second connection.
function createNativeCommands(store,request,notify){
 const notice=message=>{notify(message);return false}
 const send=async(action,data)=>{const result=await request(action,data);return result?.notice?notice(result.notice):result}
 const valid=(i,id)=>Number.isInteger(i)&&!!store.queue[i]&&(id===undefined||store.queue[i].id===id)
 const commands={
  playTrack(items,i=0){const t=items[i];if(!t||t.available===0)return notice('曲目不可用');if(t.id===store.current?.id)return commands.toggle();return send('play_list',{ids:items.map(t=>t.id),index:i,shuffle:store.shuffle})},
  playList(items,i=0,shuffle=store.shuffle){const first=items.findIndex(t=>t.available!==0);if(first<0)return notice('曲目不可用');return send('play_list',{ids:items.map(t=>t.id),index:i!==null&&items[i]?.available===0?first:i,shuffle})},
  startRandom(selection,isCurrent=()=>true,loaded=null){if(!isCurrent())return;if(loaded&&loaded.length<=100)return commands.playList(loaded,null,true);return send('random',{selection})},
  playQueueItem(i,id){if(!valid(i,id))return notice('队列已变化，请重试');return i===store.index?commands.toggle():send('play_item',{index:i,queueRevision:store.queueRevision})},
  add(items,next=false){if(!items.some(t=>t.available!==0))return notice('没有可加入队列的曲目');return send('add',{ids:items.map(t=>t.id),next})},
  remove(i,id){return valid(i,id)?send('remove',{index:i,queueRevision:store.queueRevision}):notice('队列已变化，请重试')},
  move(i,d,id){return valid(i,id)?send('move',{index:i,delta:d,queueRevision:store.queueRevision}):notice('队列已变化，请重试')},
  next(){return send('next')},prev(){return send('prev')},toggle(){return send('toggle')},resume(){return send('resume')},pause(){return send('pause')},reset(){return send('reset')},
  seek(position){return send('seek',{position:Number(position)})},setVolume(volume){return send('volume',{volume:Number(volume)})},toggleShuffle(){return send('shuffle')},cycleRepeat(){return send('repeat')}
 }
 return commands
}

// Configuration is mode-specific: the settings form only edits a draft and
// renders probe results. The server remains authoritative for validation.
export function createNativeConfiguration(request){
 const probe=(mpvPath,signal)=>request('/capabilities','POST',{mpvPath},signal)
 return {
  read:()=>request('/settings'),probe,
  async save(draft,signal){
   const caps=draft.checkedPath===draft.mpvPath&&draft.capabilities?.available?draft.capabilities:await probe(draft.mpvPath,signal)
   const fail=message=>{const error=Error(message);error.capabilities=caps;throw error}
   if(!caps.available)fail(caps.error||'mpv 不可用')
   if(draft.device&&!caps.devices.some(d=>d.id===draft.device))fail('所选输出设备不可用，请重新选择设备或清除选择')
   const settings=await request('/settings','PUT',{mpvPath:caps.mpvPath||draft.mpvPath,device:draft.device||null,exclusive:!!draft.device&&!!draft.exclusive&&!!caps.exclusive,exclusiveChannelWorkaround:draft.exclusiveChannelWorkaround},signal)
   return {settings,capabilities:caps,canEnter:!!settings.device}
  }
 }
}
const configuration=createNativeConfiguration(nativeRequest)

export function createNativeController(pinia){
 const store=useNativePlayer(pinia),connection=createNativeConnection(store,nativeRequest),commands=createNativeCommands(store,connection.command,message=>useLibrary(pinia).notify(message))
 async function synchronize(force=false){const state=await connection.synchronize(force);if(!state)throw Error(store.error||'无法同步 Native 播放会话，请重试');return state}
 function validSnapshot(diagnostic){return !!diagnostic&&diagnostic.epoch===store.epoch&&diagnostic.generation===store.generation&&diagnostic.trackId===store.current?.id&&diagnostic.playing===store.playing&&diagnostic.device===store.native.settings.device}
 return {
  ...createPlaybackContract(()=>store,()=>commands),
  init(){},async prepare(signal){const [caps,state]=await Promise.all([nativeRequest('/capabilities','GET',undefined,signal),nativeRequest('/state','GET',undefined,signal)]);if(!caps.available||!caps.devices.some(d=>d.id===state.native.settings.device))throw Error('请先配置可用的 Native 输出设备');return state.native.settings},
  async enter({prepared,signal}={}){if(signal?.aborted)return;connection.attach();await synchronize();if(prepared&&['device','mpvPath','exclusive','exclusiveChannelWorkaround'].some(key=>store.native.settings[key]!==prepared[key]))throw Error('Native 输出配置已变化，请重试')},
  async leave({keepPlaying=false,signal,wasReady=true}={}){if(signal?.aborted)return;if(!wasReady&&!keepPlaying&&store.playing){connection.attach();try{await synchronize()}catch(e){connection.detach();throw e}}if(signal?.aborted)return;if(store.playing&&!keepPlaying){const stopped=await commands.pause();if(!stopped||stopped.playing!==false)throw Error(store.error||'停止 Native 失败，请重试')}if(!signal?.aborted)connection.detach()},
  configure:configuration.save,syncConfiguration:()=>synchronize(true),
  detach:connection.detach,clear(){connection.detach();resetNative(store)},
  seekInput(){},seekCommit(value){return commands.seek(value)},volumeInput(){},volumeCommit(value){return commands.setVolume(value)},
  async observeSignalPath(signal){
   const value=await nativeRequest('/diagnostics','GET',undefined,signal),rt=value?.runtime,hw=rt?.hardware
   // Reject failed/obsolete observations; a partial observation with real facts is current.
   return validSnapshot(value)&&rt&&(rt.source||rt.output||rt.driver||rt.volume!=null||rt.mute!=null||[hw?.alive,hw?.name,hw?.rate,hw?.physical,hw?.virtual,hw?.transport].some(v=>v!=null))?value:null
  },
  signalPath(track,isCurrent,diagnostic){
   const snapshot=diagnostic?.snapshot,valid=isCurrent&&validSnapshot(snapshot),rt=valid?snapshot.runtime:null,codecs=diagnostic?.codecs
   const runtime=rt?{...rt,sourceSpec:classifySpec(rt.sourceSpec,codecs)}:null
   return {nodes:nativeSignalPath(classifySpec(track,codecs),runtime,{playing:isCurrent&&store.playing,stale:valid&&diagnostic.stale,updating:!valid&&(!diagnostic?.stale||!!snapshot)}),qualityPanel:false,transfer:null}
  },toast(){return store.error},
  get presentation(){return {preparation:'',notice:null}},
  get output(){const rt=store.native.runtime;return {label:nativeOutputLabel(rt),status:rt?.exclusive?'Exclusive':'',title:rt?.hardware?.name||store.native.settings.device||'Native',sidebarTitle:'Native',sidebarDetail:rt?.hardware?.rate?rt.hardware.rate/1000+' kHz':'—',refreshLabel:'刷新 Native 状态',refreshPending:false}},
  events(onListening){return {'native.state':{receive:connection.state,snapshot:true},'native.position':{receive:connection.position,snapshot:true},'native.listening':{receive:onListening,snapshot:false}}},connected:connection.connected,disconnected:connection.disconnected
 }
}

// Mode-specific configuration; independent of playback diagnostics.
export function useNativeConfiguration(){
 const store=useNativePlayer()
 return {read:configuration.read,probe:configuration.probe,
  get runtime(){return store.native.runtime}}
}
