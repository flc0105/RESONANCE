import {createApp} from 'vue'
import {createPinia,disposePinia} from 'pinia'
import {createRouter,createWebHistory} from 'vue-router'
import App from './App.vue'
import {installContextHold} from './components/ui/context-hold.js'
import LibraryView from './views/LibraryView.vue'
import FoldersView from './views/FoldersView.vue'
import PlaybackView from './views/PlaybackView.vue'
import SettingsView from './views/SettingsView.vue'
import PlaylistsView from './views/PlaylistsView.vue'
import MenuView from './views/MenuView.vue'
import {explicitPageRoutes,loadExtensions} from './extensions/registry.js'
import './theme-extra.css'
import './runtime.css'
import './ui.css'
import {startOfflineSupport} from './features/offline/bootstrap'
import {browserStorage,folderRedirect,rememberFolder,withoutListSort} from './session-state'
const routes=()=>[{path:'/search',component:()=>import('./views/SearchView.vue')},{path:'/home',component:()=>import('./views/HomeView.vue')},...['albums','albums/:id','artists','composers','sources','tracks','favorites'].map(path=>({path:'/'+path,component:LibraryView})),{path:'/genres',component:()=>import('./views/GenreView.vue')},{path:'/artists/:id',component:()=>import('./views/ArtistDetailView.vue')},{path:'/composers/:id',component:()=>import('./views/ArtistDetailView.vue'),meta:{personRole:'composer'}},{path:'/folders',component:FoldersView},...['now-playing','lyrics','credits','info','signal','queue'].map(path=>({path:'/'+path,component:PlaybackView})),...explicitPageRoutes(),{path:'/extensions/:extensionId/:pageId',name:'extension-page',component:()=>import('./extensions/ExtensionPage.vue')},{path:'/settings',component:SettingsView},{path:'/playlists',component:PlaylistsView},{path:'/playlists/:id',component:PlaylistsView},{path:'/menu',component:MenuView}]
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
