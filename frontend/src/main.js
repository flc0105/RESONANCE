import {createApp} from 'vue'
import {createPinia} from 'pinia'
import {createRouter,createWebHistory} from 'vue-router'
import App from './App.vue'
import LibraryView from './views/LibraryView.vue'
import FoldersView from './views/FoldersView.vue'
import PlaybackView from './views/PlaybackView.vue'
import SettingsView from './views/SettingsView.vue'
import PlaylistsView from './views/PlaylistsView.vue'
import MenuView from './views/MenuView.vue'
import './theme-extra.css'
import './runtime.css'
import './ui.css'
import {browserStorage,folderRedirect,rememberFolder} from './session-state'
const routes=[{path:'/',redirect:'/albums'},...['albums','albums/:id','artists','sources','tracks','favorites'].map(path=>({path:'/'+path,component:LibraryView})),{path:'/folders',component:FoldersView},...['now-playing','lyrics','info','signal','queue'].map(path=>({path:'/'+path,component:PlaybackView})),{path:'/flac-manager',component:()=>import('./features/flac-manager/FlacManagerView.vue')},{path:'/settings',component:SettingsView},{path:'/playlists',component:PlaylistsView},{path:'/playlists/:id',component:PlaylistsView},{path:'/menu',component:MenuView},{path:'/:pathMatch(.*)*',redirect:'/albums'}]
// Migrate old bookmarks such as /#/info?id=... before initializing history.
if(location.pathname==='/' && location.hash.startsWith('#/')) {
  const old=location.hash.slice(1)
  if(!old.startsWith('//') && !old.includes('\\')) history.replaceState(history.state,'',old)
}
const router=createRouter({history:createWebHistory(),routes})
const storage=browserStorage()
router.beforeEach(to=>folderRedirect(storage,to)||true)
router.afterEach((to,from,failure)=>{if(!failure)rememberFolder(storage,to)})
createApp(App).use(createPinia()).use(router).mount('#app')
