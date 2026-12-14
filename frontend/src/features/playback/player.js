import {reactive} from 'vue'
import {getActivePinia} from 'pinia'
import {useBrowserPlayer} from './browser-player.js'
import {useNativePlayer,nativeRequest} from './native-player.js'
import {browserStorage,playbackPersistence} from '../../app/session/session-state.js'
import {getWorkspace} from '../../app/workspace.js'

// A control target belongs to this web client. Browser and Native keep distinct
// state owners; this facade only projects the selected owner's public API.
const instances=new WeakMap()
const key='resonance.playbackTarget'
export function usePlayer(){
 const pinia=getActivePinia(),native=useNativePlayer(pinia)
 if(instances.has(native))return instances.get(native)
 let browserStore=null
 const online=getWorkspace().online
 const control=reactive({target:'browser',ready:false,switching:false})
 const listeners=new Set()
 const emitAction=(target,ctx)=>{if(control.target===target)for(const listener of listeners)listener(ctx)}
 native.$onAction(ctx=>emitAction('native',ctx),true)
 const browser=()=>{if(!browserStore){browserStore=useBrowserPlayer(pinia);browserStore.$onAction(ctx=>emitAction('browser',ctx),true)}return browserStore}
 let interval=null,attached=false,attachGeneration=0,lastEvent=0
 const active=()=>control.target==='native'?native:browser()
 function saved(){try{return online&&localStorage.getItem(key)==='native'?'native':'browser'}catch{return 'browser'}}
 function persist(){try{if(online)localStorage.setItem(key,control.target)}catch{}}
 function detach(){attached=false;attachGeneration++;clearInterval(interval);interval=null}
 async function refresh(){const generation=attachGeneration;try{const state=await nativeRequest('/state');if(attached&&generation===attachGeneration)native.applyState(state)}catch(e){if(attached&&generation===attachGeneration)native.error=e.message}}
 function attach(){if(attached)return;attached=true;lastEvent=Date.now();interval=setInterval(()=>{if(Date.now()-lastEvent>2500)refresh()},3000)}
 const lifecycle={
  get playbackTarget(){return control.target},get switchingTarget(){return control.switching},
  $onAction(listener){listeners.add(listener);return ()=>listeners.delete(listener)},
  init(){control.target=saved();if(control.target==='browser')browser().init()},
  async restoreSession(tracks){control.ready=true;if(control.target==='native'){attach();await refresh()}else browser().restoreSession(tracks)},
  loadStreamingSettings(){return control.target==='browser'?browser().loadStreamingSettings():Promise.resolve()},
  async setPlaybackTarget(target){
   if(!online||!control.ready||!['browser','native'].includes(target)||target===control.target||control.switching)return
   control.switching=true
   const generation=attachGeneration
   try{
    if(target==='native'){
     const [caps,state]=await Promise.all([nativeRequest('/capabilities'),nativeRequest('/state')]);if(!caps.available||!caps.devices.some(d=>d.id===state.native.settings.device))throw Error('请先配置可用的 Native 输出设备')
     if(!control.ready||generation!==attachGeneration)return
     browser().disposeMode();native.applyState(state);control.target='native';attach();await refresh()
    }else{
     detach();browser().$reset();browser().init();await browser().loadStreamingSettings();if(!control.ready)return;browser().restoreSession();control.target='browser'
    }
    persist()
   }finally{control.switching=false}
  },
  acceptNativeState(value){if(attached&&control.target==='native'){lastEvent=Date.now();native.applyState(value)}},
  acceptNativePosition(value){if(attached&&control.target==='native'){lastEvent=Date.now();native.applyPosition(value)}},
  nativeDisconnected(){lastEvent=0},
  leaveMode(){if(control.target==='browser')browser().leaveMode();else detach()},
  disposeMode(){detach();if(browserStore?._initialized)browser().disposeMode();control.ready=false},
  clearSession(){detach();if(browserStore?._initialized)browser().clearSession();else playbackPersistence(browserStorage()).clear();native.$reset();control.ready=false},
 }
 const facade=new Proxy(lifecycle,{get(obj,prop){return Reflect.has(obj,prop)?Reflect.get(obj,prop):active()[prop]},set(obj,prop,value){if(Reflect.has(obj,prop))return Reflect.set(obj,prop,value);active()[prop]=value;return true}})
 instances.set(native,facade);return facade
}
