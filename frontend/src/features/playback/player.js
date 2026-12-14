import {playbackStateFields,playbackCommands} from './playback-contract.js'
import {reactive} from 'vue'
import {getActivePinia} from 'pinia'
import {getWorkspace} from '../../app/workspace.js'
import {createBrowserController} from './browser-controller.js'
import {createNativeController} from './native-controller.js'

const instances=new WeakMap(),key='resonance.playbackTarget'
const gestures=['seekInput','seekCommit','volumeInput','volumeCommit']
export function createPlayer(controllers,storage){
 const control=reactive({target:'browser',phase:'idle',error:'',signalSnapshot:null})
 let transition=null,commandGeneration=0,restoreTracks
 const active=()=>controllers[control.target]
 function saved(){try{const target=storage?.getItem(key);return Object.hasOwn(controllers,target)?target:'browser'}catch{return 'browser'}}
 function persist(){try{storage?.setItem(key,control.target)}catch{}}
 function invalidate(){control.signalSnapshot=null;commandGeneration++;transition?.abort();transition=null;control.phase='idle';control.error='';restoreTracks=undefined}
 function begin(phase){commandGeneration++;const abort=new AbortController();transition=abort;control.phase=phase;control.error='';return abort}
 function verify(abort){if(transition!==abort||abort.signal.aborted)throw Error('播放会话已结束，请重试')}
 function finish(abort,phase){if(transition===abort){transition=null;control.phase=phase;if(phase==='ready')control.error=''}}
 function unavailable(){control.error=control.phase==='switching'?'正在切换播放模式，请稍后重试':'播放会话尚未就绪，请重试';return false}
 function invoke(fn){
  if(control.phase==='failed'){const recovery=player.restoreSession(),generation=commandGeneration;return recovery.then(()=>generation===commandGeneration?invoke(fn):false,()=>false)}
  if(control.phase!=='ready')return unavailable()
  control.error=''
  const generation=commandGeneration
  const fail=e=>{if(generation===commandGeneration)control.error=e.message;return false}
  const accepted=result=>generation===commandGeneration&&result!==false&&result!==null
  try{const result=fn();return result?.then?result.then(accepted,fail):accepted(result)}catch(e){return fail(e)}
 }
 // Optional capabilities are explicit, not a flattened superset of Store fields.
 function capability(name,action){
  const owner=active(),value=owner[name];if(!value)return null
  return {...value,[action]:(...args)=>invoke(()=>{if(owner!==active())throw Error('播放模式已变化，请重试');return value[action](...args)})}
 }
 const player={
  get playbackTarget(){return control.target},get switchingTarget(){return control.phase==='switching'},get lifecycle(){return control.phase},
  get qualityControl(){return capability('qualityControl','select')},get fadeControl(){return capability('fadeControl','set')},
  get presentation(){return active().presentation},get output(){const owner=active(),{refresh,...view}=owner.output;return {...view,...owner.signalOutput?.(control.signalSnapshot)}},
  init(){if(control.phase!=='idle')return;control.target=saved();active().init();control.phase='initialized'},
  refreshPreferences(){if(control.phase==='ready')return active().refreshPreferences?.()},
  dismissError(){control.error='';active().commands.dismissError()},
  signalPath(track,isCurrent){try{return active().signalPath(track,isCurrent,control.signalSnapshot)}catch{return {nodes:[],qualityPanel:control.target==='browser',transfer:null}}},
  async observeSignalPath(signal){const owner=active(),generation=commandGeneration;try{const value=await owner.observeSignalPath?.(signal);if(owner===active()&&generation===commandGeneration&&!signal?.aborted)control.signalSnapshot=value??null;return value}catch{return null}},
  get signalSession(){return active().signalSession??null},
  clearSignalPath(){control.signalSnapshot=null},
  toast(signal){return control.error||active().toast(signal)},
  async restoreSession(tracks){
   player.init();if(control.phase==='ready')return true
   if(tracks!==undefined)restoreTracks=tracks
   if(!['initialized','failed'].includes(control.phase))throw Error('播放会话正在初始化')
   const abort=begin('entering'),owner=active()
   try{await owner.enter({tracks:restoreTracks,signal:abort.signal});verify(abort);finish(abort,'ready');return true}
   catch(e){if(transition===abort){owner.detach();control.error=e.message;finish(abort,'failed')}throw e}
  },
  async setPlaybackTarget(target,{configuration,keepPlaying=false}={}){
   if(!Object.hasOwn(controllers,target))throw Error('播放模式不可用')
   if(!['ready','failed'].includes(control.phase))throw Error('播放会话尚未就绪，请重试')
   const oldPhase=control.phase,previous=active(),next=controllers[target],changing=target!==control.target
   const abort=begin('switching');let savedConfiguration=null,entered=false,leaving=false,syncingConfiguration=false
   try{
    if(configuration!==undefined){
     if(!next.configure)throw Error('播放模式不支持此配置')
     savedConfiguration=await next.configure(configuration,abort.signal);verify(abort)
     if(!changing&&oldPhase==='ready'){syncingConfiguration=true;await next.syncConfiguration?.();verify(abort);syncingConfiguration=false}
     if(!savedConfiguration.canEnter){finish(abort,oldPhase);return {target:control.target,configuration:savedConfiguration,switched:false}}
    }
    if(!changing&&oldPhase==='ready'){finish(abort,'ready');return {target,configuration:savedConfiguration,switched:false}}
    const prepared=await next.prepare(abort.signal);verify(abort)
    // The target is ready (but does not start audio) before disturbing the old mode.
    entered=true;await next.enter({prepared,signal:abort.signal});verify(abort)
    if(changing){leaving=true;await previous.leave({keepPlaying,signal:abort.signal,wasReady:oldPhase==='ready'});verify(abort)}
    control.signalSnapshot=null;control.target=target;persist();finish(abort,'ready');return {target,configuration:savedConfiguration,switched:changing}
   }catch(e){
    if(transition===abort){
     if(syncingConfiguration){next.detach();control.error=e.message;finish(abort,'failed')}
     else if(entered)next.detach()
     // A failed exit must keep the old target. A controller may need to restore
     // its attachment after a partially completed exit.
     if(changing&&leaving&&oldPhase==='ready'){
      try{await previous.enter({signal:abort.signal});verify(abort)}catch(recovery){if(transition===abort){control.error=recovery.message;finish(abort,'failed')}e=Error(e.message+'；恢复原播放模式失败：'+recovery.message)}
     }
     finish(abort,oldPhase)
    }
    if(savedConfiguration){const error=Error((changing?'播放配置已保存，但模式未完成切换：':'播放配置已保存，但状态同步失败：')+e.message);error.configuration=savedConfiguration;throw error}
    throw e
   }
  },
  refreshOutput(){try{return Promise.resolve(active().output.refresh?.()).catch(()=>{})}catch{}},
  sessionEvents(onListening){return Object.assign({},...Object.values(controllers).map(c=>c.events?.(onListening)))},
  transportConnected(){for(const c of Object.values(controllers))c.connected?.()},
  transportDisconnected(){for(const c of Object.values(controllers))c.disconnected?.()},
  leaveMode(){invalidate();for(const c of Object.values(controllers))c.detach()},
  disposeMode(){player.leaveMode()},
  clearSession(){invalidate();for(const c of Object.values(controllers))c.clear()},
 }
 for(const key of playbackStateFields)Object.defineProperty(player,key,{enumerable:true,get:()=>key==='error'?control.error||active().state.error:active().state[key]})
 for(const key of playbackCommands)player[key]=(...args)=>invoke(()=>active().commands[key](...args))
 for(const key of gestures)player[key]=(...args)=>invoke(()=>active()[key](...args))
 return player
}
export function usePlayer(){
 const pinia=getActivePinia();if(instances.has(pinia))return instances.get(pinia)
 const online=getWorkspace().online,controllers={browser:createBrowserController(pinia,!online)}
 if(online)controllers.native=createNativeController(pinia)
 let storage=null;try{if(online)storage=localStorage}catch{}
 const player=createPlayer(controllers,storage);instances.set(pinia,player);return player
}
