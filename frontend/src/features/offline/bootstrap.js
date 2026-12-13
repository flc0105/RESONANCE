import {createWebHistory,createWebHashHistory,createMemoryHistory} from 'vue-router'
import DownloadsView from './DownloadsView.vue'
import {chooseOffline,setOffline,offlinePaths,eligible,read,setModeNavigator} from './state'
import {configureWorkspace} from '../../app/workspace'
import {createOfflineWorkspace} from './workspace'
import {configurePlaybackSource} from '../playback/playback-source'
import {createLocalPlayback,createCachedNetworkPlayback} from './playback'

// Keep the cacheable root document through navigation and both playback modes.
export async function startOfflineSupport(mountApplication){
  const shell=import.meta.env.VITE_OFFLINE_SHELL==='1'
  const extraRoutes=[{path:'/downloads',component:DownloadsView}]
  const mountMode=(offline,initial=false)=>mountApplication(()=>{
    setOffline(offline)
    configureWorkspace(createOfflineWorkspace(offline))
    configurePlaybackSource(offline?createLocalPlayback:createCachedNetworkPlayback)
    if(shell){
      if(offline||!initial||!location.hash.startsWith('#/'))history.replaceState(null,'',offline?'/#/downloads':'/#/home')
    }else if(!initial)history.replaceState(null,'',offline?'/':'/home')
    if(offline)return {extraRoutes,routerHistory:createMemoryHistory(),home:'/downloads',initialPath:'/downloads',guard:to=>offlinePaths.includes(to.path)?true:'/downloads',remember:()=>{}}
    return {extraRoutes,routerHistory:shell?createWebHashHistory('/'):createWebHistory()}
  })
  setModeNavigator(value=>mountMode(value))
  const offline=shell?await chooseOffline():import.meta.env.DEV&&location.pathname==='/'&&eligible()&&read('mode')==='offline'
  await mountMode(offline,true)
}
