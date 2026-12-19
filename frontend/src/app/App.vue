<script setup>
import {artistCreditLookupKey,createArtistCreditLookup} from '../features/library/artist-credit.js'
import {ref,watch,computed,onUnmounted,provide} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {navigationGroups,mobileNavigation} from './nav'
import {mobileNavigationPreferencesKey,MOBILE_NAVIGATION_STORAGE_KEY,readMobileNavigation,saveMobileNavigation,normalizeMobileNavigation,resolveMobileNavigation} from './mobile-navigation-preferences.js'
import {navigationPreferencesKey,NAVIGATION_STORAGE_KEY,readNavigationPreferences,saveNavigationPreferences,normalizeNavigationPreferences,visibleNavigationGroups} from './navigation-preferences.js'
import {browserStorage,readPanel,savePanel,readHomePanel,saveHomePanel} from './session/session-state'
import {usePlayer} from '../features/playback/player'
import {useLibrary} from '../features/library/library'
import PlayerBar from '../features/playback/components/PlayerBar.vue'
import AddToPlaylistDialog from '../features/collections/components/AddToPlaylistDialog.vue'
import {getWorkspace} from './workspace'
import UiToast from '../shared/ui/UiToast.vue'
import {provideExtensions} from '../extensions/host.js'
import ExtensionHost from '../extensions/ExtensionHost.vue'
import {api} from '../core/http/api'
import {setMetadataFields} from '../features/metadata/metadata-fields.js'
import {createLyricSession,lyricSessionKey} from '../features/playback/synced-lyrics'
import LoginShell from './shell/LoginShell.vue'
import ShellNavigation from './shell/ShellNavigation.vue'
import MobileNavigation from './shell/MobileNavigation.vue'
import ShellHeader from './shell/ShellHeader.vue'
import PlaybackSidebar from './shell/PlaybackSidebar.vue'
import {useSidebarPane,useSidebarLyrics} from './shell/sidebar-state.js'
import {useShellSearch} from './shell/search-state.js'
import {createMoreNavigation} from './shell/more-navigation.js'
import {createNavigationHistory} from './navigation-history.js'
const workspace=getWorkspace(),offline=!workspace.online,homePath=workspace.homePath,baseMobile=mobileNavigation()
const DownloadDialog=workspace.downloads?.Dialog
const p=usePlayer(),l=useLibrary(),r=useRoute(),router=useRouter();p.init()
const playbackToast=computed(()=>p.toast()||'')
const main=ref(null)
const pageTitle=computed(()=>{
  if(r.path==='/search')return '搜索结果'
  if(r.path.startsWith('/playlists/'))return l.playlists.find(pl=>String(pl.id)===String(r.params.id))?.name||'我的歌单'
  const path=r.path.startsWith('/albums/')?'/albums':r.path.startsWith('/artists/')?'/artists':r.path.startsWith('/composers/')?'/composers':r.path
  const extensionPage=extensions.pages().find(page=>page.path===path)
  if(extensionPage)return extensionPage.label
  return groups.value.flatMap(g=>g.items).find(n=>n[0]===path)?.[1]||(path==='/menu'?'更多':'音乐库')
})
const storage=browserStorage(),libraryPanel=ref(readPanel(storage)),homePanel=ref(readHomePanel(storage))
const isHome=computed(()=>r.path==='/home'&&!r.query.section)
const rightVisible=computed(()=>isHome.value?homePanel.value:libraryPanel.value)
function toggleRight(){if(isHome.value){homePanel.value=!homePanel.value;saveHomePanel(storage,homePanel.value)}else{libraryPanel.value=!libraryPanel.value;savePanel(storage,libraryPanel.value)}}
const pane=useSidebarPane(),{rightbarDesktop,sidebarView}=pane
const playbackView=computed(()=>['/now-playing','/lyrics','/credits','/signal','/info'].includes(r.path))
// Extension page layout controls its own content, not access to the shared sidebar.
const extensionView=computed(()=>r.name==='extension-page'||r.meta?.extensionPage===true)
const wide=computed(()=>playbackView.value||(r.path==='/home'&&(!isHome.value||!homePanel.value))||['/settings','/genres','/browse'].includes(r.path)||(extensionView.value&&!rightVisible.value))
const canToggleRight=computed(()=>!wide.value||isHome.value||extensionView.value)
const searchControls=useShellSearch({offline,r,router})
const session=workspace.useSession({p,l,storage,onKey:searchControls.key})
const {ready,auth,mustChange,switchMode}=session
searchControls.bindSession(session)
const onlineSession=()=>!offline&&ready.value&&auth.value&&!mustChange.value
const extensions=provideExtensions(onlineSession,router)
watch(onlineSession,(allowed,_,onCleanup)=>{
  setMetadataFields(null)
  if(!allowed)return
  const controller=new AbortController()
  onCleanup(()=>controller.abort())
  api('/metadata/fields','GET',undefined,controller.signal).then(catalog=>{
    if(!controller.signal.aborted)setMetadataFields(catalog)
  }).catch(error=>{
    if(!controller.signal.aborted)console.warn('Metadata fields unavailable:',error.message)
  })
},{immediate:true})
const lyricSession=createLyricSession(p,extensions.isAvailable)
provide(lyricSessionKey,lyricSession)
const artistCreditLookup=createArtistCreditLookup((ids,signal)=>api('/tracks/artist-credits','POST',{track_ids:ids},signal))
provide(artistCreditLookupKey,artistCreditLookup)
watch(auth,allowed=>{if(!allowed)artistCreditLookup.invalidate()})
onUnmounted(()=>artistCreditLookup.invalidate())

const lyrics=useSidebarLyrics({p,workspace,ready,auth,mustChange,wide,rightVisible,rightbarDesktop,sidebarView,lyricSession})
const groups=computed(()=>navigationGroups(extensions.pages()))
const preferences=ref(readNavigationPreferences(storage))
const visibleGroups=computed(()=>visibleNavigationGroups(groups.value,preferences.value,offline))
function saveNavigation(value){
  const next=normalizeNavigationPreferences(value)
  if(!saveNavigationPreferences(storage,next))return false
  preferences.value=next;return true
}
provide(navigationPreferencesKey,{groups,visibleGroups,preferences,save:saveNavigation})
function syncNavigation(event){if(event.storageArea===storage&&(event.key===NAVIGATION_STORAGE_KEY||event.key===null))preferences.value=readNavigationPreferences(storage)}
if(!offline){window.addEventListener('storage',syncNavigation);onUnmounted(()=>window.removeEventListener('storage',syncNavigation))}
const mobilePreferences=ref(readMobileNavigation(storage))
const mobile=computed(()=>resolveMobileNavigation(baseMobile,groups.value,mobilePreferences.value,offline))
function saveMobile(value){
  const next=normalizeMobileNavigation(value)
  if(!saveMobileNavigation(storage,next))return false
  mobilePreferences.value=next;return true
}
provide(mobileNavigationPreferencesKey,{groups,baseMobile,preferences:mobilePreferences,save:saveMobile})
function syncMobile(event){if(event.storageArea===storage&&(event.key===MOBILE_NAVIGATION_STORAGE_KEY||event.key===null))mobilePreferences.value=readMobileNavigation(storage)}
if(!offline){window.addEventListener('storage',syncMobile);onUnmounted(()=>window.removeEventListener('storage',syncMobile))}
const navigationHistory=createNavigationHistory(router,{bounded:offline})
onUnmounted(navigationHistory.dispose)
const more=createMoreNavigation({storage,offline,router,getRoute:()=>r,getGroups:()=>groups.value,getVisibleGroups:()=>visibleGroups.value,getMobile:()=>mobile.value,getPane:()=>main.value})
watch(()=>r.fullPath,more.routeChanged,{flush:'sync'})
onUnmounted(more.dispose)
searchControls.bindRoute()
</script>
<template><LoginShell v-if="!ready||!auth||mustChange" :session="session"/><div v-else class="app live-app" :class="{'wide-view':wide,'rightbar-hidden':wide||!rightVisible,'playback-view-active':playbackView,'folders-view-active':r.path==='/folders',[extensions.pages().find(page=>page.path===r.path)?.shellClass||'extension-shell-default']:true}"><ShellNavigation :groups="visibleGroups" :l="l" :offline="offline" :home-path="homePath"/><ShellHeader :offline="offline" :home-path="homePath" :page-title="pageTitle" :l="l" :can-toggle-right="canToggleRight" :is-home="isHome" :right-visible="rightVisible" :switch-mode="switchMode" :search-controls="searchControls" :navigation-history="navigationHistory" @toggle-right="toggleRight"/><main class="main" ref="main"><RouterView/></main><PlaybackSidebar v-if="!wide&&rightVisible&&rightbarDesktop" :p="p" :pane="pane" :lyrics="lyrics"/><PlayerBar/><MobileNavigation :mobile="mobile" :more="more"/><UiToast :message="l.error||playbackToast||l.notice" :error="!!(l.error||p.error)" :action="l.error||p.error?null:l.noticeAction" @dismiss="l.error='';p.dismissError();l.dismissNotice()"/><AddToPlaylistDialog v-if="!offline"/><DownloadDialog v-if="DownloadDialog"/><ExtensionHost v-if="!offline"/></div></template>
