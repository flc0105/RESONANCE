import {createApp} from 'vue'
import {createPinia} from 'pinia'
import {createRouter,createWebHashHistory} from 'vue-router'
import App from './App.vue'
import LibraryView from './views/LibraryView.vue'
import FoldersView from './views/FoldersView.vue'
import PlaybackView from './views/PlaybackView.vue'
import SettingsView from './views/SettingsView.vue'
import PlaylistsView from './views/PlaylistsView.vue'
import MenuView from './views/MenuView.vue'
import './theme-extra.css'
import './runtime.css'
const routes=[{path:'/',redirect:'/albums'},...['albums','albums/:id','artists','sources','tracks'].map(path=>({path:'/'+path,component:LibraryView})),{path:'/folders',component:FoldersView},...['now-playing','lyrics','info','signal','queue'].map(path=>({path:'/'+path,component:PlaybackView})),{path:'/settings',component:SettingsView},{path:'/playlists',component:PlaylistsView},{path:'/playlists/:id',component:PlaylistsView},{path:'/menu',component:MenuView},{path:'/:pathMatch(.*)*',redirect:'/albums'}]
const router=createRouter({history:createWebHashHistory(),routes})
createApp(App).use(createPinia()).use(router).mount('#app')
