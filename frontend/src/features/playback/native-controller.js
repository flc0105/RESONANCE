import {createPlaybackContract} from './playback-contract.js'
import {useNativePlayer,resetNative,nativeRequest} from './native-player.js'
import {createNativeConnection} from './native-connection.js'
import {nativeSignalPath,nativeOutputLabel,nativeOutputStatus} from './native-diagnostics.js'

// Commands are bound to the one connection owned by this controller. The Store
// holds observed state only; no remote action can resolve a second connection.
function createNativeCommands(store,send){
 const commands={
  playTrack(items,i=0){const t=items[i];if(!t)return;if(t.id===store.current?.id)return commands.toggle();if(t.available!==0)return commands.playList(items,i)},
  playList(items,i=0,shuffle=store.shuffle){return send('play_list',{ids:items.map(t=>t.id),index:i,shuffle})},
  startRandom(selection,isCurrent=()=>true,loaded=null){if(!isCurrent())return;if(loaded&&loaded.length<=100)return commands.playList(loaded,null,true);return send('random',{selection})},
  playQueueItem(i){return i===store.index?commands.toggle():send('play_item',{index:i,queueRevision:store.queueRevision})},
  add(items,next=false){return send('add',{ids:items.map(t=>t.id),next})},
  remove(i){return send('remove',{index:i,queueRevision:store.queueRevision})},
  move(i,d){return send('move',{index:i,delta:d,queueRevision:store.queueRevision})},
  next(){return send('next')},prev(){return send('prev')},toggle(){return send('toggle')},resume(){return send('resume')},pause(){return send('pause')},reset(){return send('reset')},
  seek(position){return send('seek',{position:Number(position)})},setVolume(volume){return send('volume',{volume:Number(volume)})},toggleShuffle(){return send('shuffle')},cycleRepeat(){return send('repeat')}
 }
 return commands
}

export function createNativeController(pinia){
 const store=useNativePlayer(pinia),connection=createNativeConnection(store,nativeRequest),commands=createNativeCommands(store,connection.command)
 return {
  ...createPlaybackContract(()=>store,()=>commands),features:{qualitySelection:false,fade:false},
  init(){},async prepare(signal){const [caps,state]=await Promise.all([nativeRequest('/capabilities','GET',undefined,signal),nativeRequest('/state','GET',undefined,signal)]);if(!caps.available||!caps.devices.some(d=>d.id===state.native.settings.device))throw Error('请先配置可用的 Native 输出设备');return state},
  async activate(state){connection.attach();if(state)connection.seed(state)},async enter(){connection.attach();await connection.refresh()},
  detach:connection.detach,clear(){connection.detach();resetNative(store)},
  // No streaming settings belong to a local-file output controller.
  seekInput(){},seekCommit(value){return commands.seek(value)},volumeInput(){},volumeCommit(value){return commands.setVolume(value)},
  signalPath(track,isCurrent){return nativeSignalPath(track,isCurrent?store.native.runtime:null)},toast(){return store.error},
  get output(){const rt=store.native.runtime;return {label:nativeOutputLabel(rt),status:nativeOutputStatus(rt),title:rt?.hardware?.name||store.native.settings.device||'Native',sidebarTitle:'Native',sidebarDetail:rt?.hardware?.rate?rt.hardware.rate/1000+' kHz':'—'}},
  outputRefreshLabel:'刷新 Native 状态',refreshOutput:connection.refresh,
  events(onListening){return {'native.state':{receive:connection.state,snapshot:true},'native.position':{receive:connection.position,snapshot:true},'native.listening':{receive:onListening,snapshot:false}}},connected:connection.connected,disconnected:connection.disconnected
 }
}

// Only the mode-specific settings page uses the Native configuration view.
export function useNativeConfiguration(){
 const store=useNativePlayer()
 return {get runtime(){return store.native.runtime}}
}
