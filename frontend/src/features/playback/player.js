import {playbackStateFields,playbackCommands} from './playback-contract.js'
import {reactive} from 'vue'
import {getActivePinia} from 'pinia'
import {getWorkspace} from '../../app/workspace.js'
import {createBrowserController} from './browser-controller.js'
import {createNativeController} from './native-controller.js'

const instances=new WeakMap(),key='resonance.playbackTarget'
const viewFields=['features','output','quality','resource','resourceError','preparation','fadeEnabled','outputProbePending','outputRefreshLabel']
const viewActions=['seekInput','seekCommit','volumeInput','volumeCommit','refreshOutput','setQuality','setFadeEnabled']
export function createPlayer(controllers,storage){
 const control=reactive({target:'browser',ready:false,switching:false})
 let generation=0,transition=null,initialized=false
 const active=()=>controllers[control.target]
 function saved(){try{const target=storage?.getItem(key);return Object.hasOwn(controllers,target)?target:'browser'}catch{return 'browser'}}
 function persist(){try{storage?.setItem(key,control.target)}catch{}}
 function invalidate(){generation++;transition?.abort();transition=null;control.switching=false;control.ready=false}
 const player={
  get playbackTarget(){return control.target},get switchingTarget(){return control.switching},
  init(){if(initialized)return;control.target=saved();active().init();initialized=true},
  loadStreamingSettings(){if(initialized)return active().loadStreamingSettings?.()},
  dismissError(){active().commands.dismissError()},
  signalPath(track,isCurrent){return active().signalPath(track,isCurrent)},
  toast(signal){return active().toast(signal)},
  async restoreSession(tracks){player.init();control.ready=true;await active().enter(tracks)},
  async setPlaybackTarget(target){
   if(!control.ready||!Object.hasOwn(controllers,target)||target===control.target||control.switching)return
   control.switching=true;const serial=generation,abort=new AbortController();transition=abort
   const previous=active(),next=controllers[target],valid=()=>serial===generation&&!abort.signal.aborted
   try{
    const prepared=await next.prepare(abort.signal);if(!valid())return
    previous.detach()
    try{await next.activate(prepared);if(!valid())return;await next.enter();if(!valid())return}
    catch(e){if(valid()){next.detach();await previous.activate();if(valid())await previous.enter()}throw e}
    control.target=target;persist()
   }finally{if(transition===abort){transition=null;control.switching=false}}
  },
  sessionEvents(onListening){return Object.assign({},...Object.values(controllers).map(c=>c.events?.(onListening)))},
  transportConnected(){for(const c of Object.values(controllers))c.connected?.()},
  transportDisconnected(){for(const c of Object.values(controllers))c.disconnected?.()},
  leaveMode(){invalidate();for(const c of Object.values(controllers))c.detach();initialized=false},
  disposeMode(){player.leaveMode()},
  clearSession(){invalidate();for(const c of Object.values(controllers))c.clear();initialized=false},
 }
 for(const key of playbackStateFields)Object.defineProperty(player,key,{enumerable:true,get:()=>active().state[key]})
 for(const key of viewFields)Object.defineProperty(player,key,{enumerable:true,get:()=>active()[key]})
 for(const key of playbackCommands)player[key]=(...args)=>{if(initialized&&!control.switching)return active().commands[key](...args)}
 for(const key of viewActions)player[key]=(...args)=>{if(initialized&&!control.switching)return active()[key]?.(...args)}
 return player
}
export function usePlayer(){
 const pinia=getActivePinia();if(instances.has(pinia))return instances.get(pinia)
 const online=getWorkspace().online,controllers={browser:createBrowserController(pinia,!online)}
 if(online)controllers.native=createNativeController(pinia)
 let storage=null;try{if(online)storage=localStorage}catch{}
 const player=createPlayer(controllers,storage);instances.set(pinia,player);return player
}
