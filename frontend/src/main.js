import {createApp} from 'vue'
import {createPinia,disposePinia} from 'pinia'
import {createRouter,createWebHistory} from 'vue-router'
import App from './app/App.vue'
import {installContextHold} from './shared/ui/context-hold.js'
import {loadExtensions} from './extensions/registry.js'
import {routes} from './app/router.js'
import './shared/styles/theme-extra.css'
import './shared/styles/runtime.css'
import './shared/styles/ui.css'
import {startOfflineSupport} from './features/offline/bootstrap'
import {browserStorage,folderRedirect,rememberFolder,withoutListSort} from './app/session/session-state'
let app,pinia,router
// A mount owns one router and Pinia lifecycle. Features supply routes and setup options.
async function mountApplication(setup=()=>({})){
  await loadExtensions()
  if(app){app.unmount();router.options.history.destroy();disposePinia(pinia)}
  const storage=browserStorage()
  const {routerHistory=createWebHistory(),home='/home',extraRoutes=[],initialPath,
    guard=to=>folderRedirect(storage,to)||withoutListSort(to)||true,
    remember=(to,from,failure)=>{if(!failure)rememberFolder(storage,to)}}=setup()
  router=createRouter({history:routerHistory,routes:[{path:'/',redirect:home},...routes(),...extraRoutes,{path:'/:pathMatch(.*)*',redirect:home}]})
  router.beforeEach(guard)
  router.afterEach(remember)
  pinia=createPinia();app=createApp(App).use(pinia).use(router)
  if(initialPath)await router.replace(initialPath)
  else await router.isReady()
  app.mount('#app')
}
installContextHold()
startOfflineSupport(mountApplication)
