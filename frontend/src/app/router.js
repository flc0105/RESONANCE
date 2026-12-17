import LibraryView from '../features/library/LibraryView.vue'
import FoldersView from '../features/folders/FoldersView.vue'
import PlaybackView from '../features/playback/PlaybackView.vue'
import SettingsView from '../features/settings/SettingsView.vue'
import PlaylistsView from '../features/collections/PlaylistsView.vue'
import MenuView from './MenuView.vue'
import {explicitPageRoutes} from '../extensions/registry.js'
export const routes=()=>[{path:'/search',component:()=>import('../features/search/SearchView.vue')},{path:'/home',component:()=>import('../features/home/HomeView.vue')},...['albums','albums/:id','artists','composers','sources','tracks','favorites'].map(path=>({path:'/'+path,component:LibraryView})),{path:'/genres',component:()=>import('../features/library/GenreView.vue')},{path:'/browse',component:()=>import('../features/library/BrowseView.vue')},{path:'/artists/:id',component:()=>import('../features/library/ArtistDetailView.vue')},{path:'/composers/:id',component:()=>import('../features/library/ArtistDetailView.vue'),meta:{personRole:'composer'}},{path:'/folders',component:FoldersView},...['now-playing','lyrics','credits','info','signal','queue'].map(path=>({path:'/'+path,component:PlaybackView})),...explicitPageRoutes(),{path:'/extensions/:extensionId/:pageId',name:'extension-page',component:()=>import('../extensions/ExtensionPage.vue')},{path:'/settings',component:SettingsView},{path:'/playlists',component:PlaylistsView},{path:'/playlists/:id',component:PlaylistsView},{path:'/menu',component:MenuView}]
