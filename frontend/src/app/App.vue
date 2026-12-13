<script setup>
import {artistCreditLookupKey,createArtistCreditLookup} from '../features/library/artist-credit.js'
import ArtistCredit from '../features/library/components/ArtistCredit.vue'
import {ref,watch,computed,onMounted,onUnmounted,nextTick,provide} from 'vue';import {useRoute,useRouter} from 'vue-router';import {AudioLines,Search,Sun,Moon,ChevronLeft,ChevronRight,ArrowUpRight,MicVocal,ListMusic,LocateFixed,Plus,LogOut,Disc3,PanelRightClose,PanelRightOpen,Wifi,WifiOff,RefreshCw} from 'lucide-vue-next';import {theme,toggleTheme} from '../shared/styles/theme';import {navigationGroups,mobileNavigation} from './nav';import {playbackLink,replacePlaybackLink} from '../features/playback/playback-context';import {browserStorage,readPanel,savePanel,readHomePanel,saveHomePanel} from './session/session-state';import {usePlayer} from '../features/playback/player';import {useLibrary} from '../features/library/library';import Cover from '../features/library/components/Cover.vue';import IconButton from '../shared/ui/IconButton.vue';import PlayerBar from '../features/playback/components/PlayerBar.vue';import AddToPlaylistDialog from '../features/collections/components/AddToPlaylistDialog.vue'
import {getWorkspace} from './workspace'
import UiToast from '../shared/ui/UiToast.vue'
import {provideExtensions} from '../extensions/host.js'
import ExtensionHost from '../extensions/ExtensionHost.vue'
import SidebarLyrics from '../features/playback/components/SidebarLyrics.vue'
import QueueSummary from '../features/playback/components/QueueSummary.vue'
import {api} from '../core/http/api'
import {createSearchCache,searchCacheKey,searchKeyword} from '../features/search/global-search.js'
import {useSyncedLyrics,createLyricSession,lyricSessionKey} from '../features/playback/synced-lyrics'
import {streamLabel} from '../features/playback/stream-quality'
import {describeSignalToast} from '../features/playback/audio-diagnostics'
const workspace=getWorkspace(),offline=!workspace.online,homePath=workspace.homePath,mobile=mobileNavigation()
const DownloadDialog=workspace.downloads?.Dialog
const p=usePlayer(),l=useLibrary(),r=useRoute(),router=useRouter();p.init()
const playbackToast=computed(()=>r.path==='/signal'?describeSignalToast(p,offline):p.error)
const search=ref(''),main=ref(null),searchInput=ref(null),searchOpen=ref(false),searchArea=ref(null)
const searchCache=createSearchCache();provide(searchCacheKey,searchCache)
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
const rightPane=ref(null),paneHeight=ref(null),compactAt=ref(130)
let paneDrag=null
function identityBox(){return rightPane.value?.querySelector('.right-identity')}
// The divider follows the identity region's height, including the space reclaimed when its layout changes.
function measurePane(){
  const identity=identityBox(),cover=identity?.querySelector('.right-cover');if(!identity||!cover)return null
  const height=identity.getBoundingClientRect().height
  if(paneHeight.value===null||paneHeight.value>compactAt.value)compactAt.value=height-cover.getBoundingClientRect().height+70
  return height
}
function setPaneHeight(height){
  const pane=rightPane.value,identity=identityBox();if(!pane||!identity)return
  const style=getComputedStyle(pane),contentHeight=pane.clientHeight-parseFloat(style.paddingTop)-parseFloat(style.paddingBottom)
  const max=Math.min(identity.clientWidth,Math.max(70,contentHeight-225))+compactAt.value-70
  const next=Math.max(64,Math.min(max,height))
  paneHeight.value=next>=max?null:next
}
function startPaneResize(e){if(e.button!==0)return;const height=measurePane();if(height===null)return;paneDrag={id:e.pointerId,y:e.clientY,height};e.currentTarget.setPointerCapture(e.pointerId)}
function movePaneResize(e){if(paneDrag?.id===e.pointerId)setPaneHeight(paneDrag.height+e.clientY-paneDrag.y)}
function stopPaneResize(e){if(paneDrag?.id===e.pointerId)paneDrag=null}
function keyPaneResize(e){if(!['ArrowUp','ArrowDown','Home','End'].includes(e.key))return;e.preventDefault();if(e.key==='End')paneHeight.value=null;else{const height=measurePane();if(height!==null)setPaneHeight(e.key==='Home'?64:height+(e.key==='ArrowUp'?-16:16))}}
const sidebarView=ref('queue'),rightbarMedia=matchMedia('(min-width:981px)'),rightbarDesktop=ref(rightbarMedia.matches)
function rightbarLayoutChanged(event){rightbarDesktop.value=event.matches}
onMounted(()=>rightbarMedia.addEventListener('change',rightbarLayoutChanged))
onUnmounted(()=>rightbarMedia.removeEventListener('change',rightbarLayoutChanged))
const playbackView=computed(()=>['/now-playing','/lyrics','/credits','/signal','/info'].includes(r.path));const wide=computed(()=>playbackView.value||(r.path==='/home'&&(!isHome.value||!homePanel.value))||['/settings','/genres'].includes(r.path)||Boolean(extensions.pages().find(page=>page.path===r.path&&page.layout==='full'))||r.path.startsWith('/extensions/'));const mode=computed(()=>theme.value==='light'||(theme.value==='system'&&!matchMedia('(prefers-color-scheme: dark)').matches))
function showSearch(){if(offline)return;searchOpen.value=true;nextTick(()=>searchInput.value?.focus())}
function closeSearch(){searchOpen.value=false}
function find(){const q=searchKeyword(search.value);if(offline||(!q&&r.path!=='/search'))return;router.push({path:'/search',query:{q:q||undefined}})}
function clearSearchInput(event){if(!event.target.value&&r.path==='/search'&&r.query.q)router.push({path:'/search'})}
function key(e){if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();showSearch()}else if(e.key==='Escape'&&searchOpen.value)closeSearch()}
function outsideSearch(e){if(searchOpen.value&&!searchArea.value?.contains(e.target))closeSearch()}
onMounted(()=>document.addEventListener('pointerdown',outsideSearch,true))
onUnmounted(()=>document.removeEventListener('pointerdown',outsideSearch,true))
const {ready,auth,mustChange,username,password,newPassword,confirmation,busy,error,login,changePassword,logout,switchMode}=workspace.useSession({p,l,storage,onKey:key})
watch([auth,mustChange],([allowed,change])=>{if(!allowed||change){searchCache.clear();search.value='';searchOpen.value=false}else if(r.path==='/search'){search.value=searchKeyword(r.query.q);searchOpen.value=true}},{flush:'sync'})
const extensions=provideExtensions(()=>!offline&&ready.value&&auth.value&&!mustChange.value,router)
const lyricSession=createLyricSession(p,extensions.isAvailable)
provide(lyricSessionKey,lyricSession)
const artistCreditLookup=createArtistCreditLookup((ids,signal)=>api('/tracks/artist-credits','POST',{track_ids:ids},signal))
provide(artistCreditLookupKey,artistCreditLookup)
watch(auth,allowed=>{if(!allowed)artistCreditLookup.invalidate()})
onUnmounted(()=>artistCreditLookup.invalidate())

// An empty queue needs one lyric lookup to decide whether to show the signal card.
// The clock is consumed only by the mounted lyrics view, never by the queue.
const sidebarTarget=computed(()=>ready.value&&auth.value&&!mustChange.value&&!wide.value&&rightVisible.value&&rightbarDesktop.value&&(sidebarView.value==='lyrics'||!p.upNext.length)?p.current?.id||null:null)
const sidebarIsCurrent=computed(()=>Boolean(sidebarTarget.value))
const {lyrics:sidebarLyricData,follow:sidebarFollow,active:sidebarActive,loadedLyricId:sidebarLoadedId,resetLyrics:resetSidebarLyrics,loadLyrics:loadSidebarLyrics,seekLine:sidebarSeekLine}=useSyncedLyrics({target:sidebarTarget,isCurrent:sidebarIsCurrent,player:p,workspace,api,session:lyricSession})
watch([sidebarTarget,lyricSession.override],async ([id])=>{
  resetSidebarLyrics()
  if(!id)return
  try{await loadSidebarLyrics(id)}catch{/* An unsuccessful read is not a confirmed empty lyric. */}
},{immediate:true})
const sidebarHasLines=computed(()=>sidebarLoadedId.value===sidebarTarget.value&&Boolean(sidebarLyricData.value.lines?.length))
const sidebarBothEmpty=computed(()=>!p.upNext.length&&(!p.current||(sidebarLoadedId.value===p.current.id&&!sidebarHasLines.value)))

const groups=computed(()=>navigationGroups(extensions.pages()))
watch(()=>r.fullPath,()=>main.value?.scrollTo(0,0),{flush:'sync'})
watch(()=>[r.path,r.query.q],([path,q],previous)=>{if(path==='/search'){search.value=searchKeyword(q);if(!previous||previous[0]!==path||previous[1]!==q)searchOpen.value=true}},{immediate:true,flush:'sync'})
</script>
<template><div v-if="!ready||!auth||mustChange" class="login-shell"><form class="panel login-card" @submit.prevent="mustChange?changePassword():login()"><div class="brand-mark"><AudioLines class="ic"/></div><div class="eyebrow">PERSONAL MUSIC ARCHIVE</div><h1>RESONANCE</h1><p class="muted">{{!ready?'连接服务器…':mustChange?'首次登录 · 请修改初始密码':'登录你的私人音乐库'}}</p><template v-if="ready"><template v-if="mustChange"><label>当前初始密码<input class="field" v-model="password" type="password" autocomplete="current-password" required></label><label>新密码<input class="field" v-model="newPassword" type="password" autocomplete="new-password" minlength="8" required></label><label>确认新密码<input class="field" v-model="confirmation" type="password" autocomplete="new-password" minlength="8" required></label><p class="muted small">至少 8 个字符。修改后将使此前的网页登录会话失效。</p><button class="btn primary" type="submit" :disabled="busy">{{busy?'保存中…':'修改密码并进入音乐库'}}</button><button type="button" class="btn" :disabled="busy" @click="logout">退出登录</button></template><template v-else><label>用户名<input class="field" v-model="username" autocomplete="username" autocapitalize="none" spellcheck="false" required></label><label>密码<input class="field" v-model="password" type="password" autocomplete="current-password" required></label><button class="btn primary" type="submit" :disabled="busy">{{busy?'登录中…':'进入音乐库'}}</button></template><p v-if="error" class="error-text" role="alert">{{error}}</p></template></form></div><div v-else class="app live-app" :class="{'wide-view':wide,'rightbar-hidden':wide||!rightVisible,'playback-view-active':playbackView,'folders-view-active':r.path==='/folders',[extensions.pages().find(page=>page.path===r.path)?.shellClass||'extension-shell-default']:true}"><aside class="sidebar"><RouterLink class="brand" :to="homePath()"><div class="brand-mark"><AudioLines class="ic"/></div><div><strong>RES<span>ONANCE</span></strong><small>PERSONAL MUSIC ARCHIVE</small></div></RouterLink><div class="sidebar-scroll"><template v-for="g in groups" :key="g.label"><div class="nav-label gap-top">{{g.label}}</div><RouterLink v-for="n in g.items" :key="n[0]" class="nav-item" :class="{'router-link-active':(n[0]==='/artists'||n[0]==='/composers')&&r.path.startsWith(n[0]+'/')}" :to="playbackLink(r,n[0])" :replace="replacePlaybackLink(r,playbackLink(r,n[0]))"><component :is="n[2]" class="ic"/><span>{{n[1]}}</span></RouterLink><template v-if="g.label==='PLAYLISTS'"><RouterLink v-for="pl in l.playlists" :key="pl.id" :to="'/playlists/'+pl.id" class="nav-item playlist-link"><Disc3 class="ic"/><span>{{pl.name}}</span></RouterLink></template></template></div><div class="sidebar-bottom"><div v-if="!offline" class="library-online"><span class="live-dot"/><div><strong>{{l.scan.running?'正在扫描':'音乐库'}}</strong><small>{{l.stats.roots.filter(x=>x.online).length}} / {{l.stats.roots.length}} 个目录在线</small></div></div><div class="preview-mark">RESONANCE <span>v0.1.36</span></div></div></aside><header class="topbar"><div class="top-left"><IconButton :icon="ChevronLeft" label="返回" @click="router.back()"/><IconButton :icon="ChevronRight" label="前进" @click="router.forward()"/><div class="crumb-top">{{offline?'Offline':'Music Library'}} / <b :title="pageTitle">{{pageTitle}}</b></div><RouterLink class="mobile-brand" :to="homePath()"><span class="brand-mark"><AudioLines class="ic"/></span>RESONANCE</RouterLink></div><div class="top-right"><div v-if="!offline" ref="searchArea" class="global-search" :class="{'search-open':searchOpen}"><IconButton :icon="Search" label="搜索音乐库" :active="searchOpen" :aria-expanded="searchOpen" @click="searchOpen?closeSearch():showSearch()"/><form v-if="searchOpen" class="search-box live-search" @submit.prevent="find"><Search class="ic"/><input ref="searchInput" v-model="search" type="search" maxlength="512" @input="clearSearchInput" placeholder="搜索音乐库" aria-label="搜索音乐库"><button class="key search-submit" type="submit" aria-label="提交搜索">搜索</button></form></div><IconButton v-if="!offline" class="global-scan" :class="{scanning:l.scan.running}" :icon="RefreshCw" :label="l.scan.running?'正在扫描：'+(l.scan.processed||0)+' 个文件':'扫描全部音乐库'" :disabled="l.scan.running" :aria-busy="l.scan.running" @click="l.start().catch(l.fail)"/><IconButton v-if="!wide||isHome" class="rightbar-toggle" :class="{'home-panel-toggle':isHome}" :icon="rightVisible?PanelRightClose:PanelRightOpen" :label="rightVisible?'隐藏正在播放侧栏':'显示正在播放侧栏'" :aria-pressed="rightVisible" @click="toggleRight"/><IconButton :icon="mode?Moon:Sun" label="切换主题" @click="toggleTheme()"/><IconButton v-if="switchMode" class="offline-mode-toggle" :icon="offline?WifiOff:Wifi" :label="offline?'返回 Online':'进入 Offline'" @click="switchMode"/><RouterLink v-if="!offline" aria-label="设置" class="avatar" to="/settings">A</RouterLink></div></header><main class="main" ref="main"><RouterView/></main><aside class="rightbar" v-if="!wide&&rightVisible&&rightbarDesktop" ref="rightPane" :class="{'both-empty':sidebarBothEmpty,'resized-identity':paneHeight!==null,'compact-identity':paneHeight!==null&&paneHeight<=compactAt}" :style="{'--right-identity-height':paneHeight===null?null:paneHeight+'px','--right-identity-overhead':(compactAt-70)+'px'}">
  <div class="right-title"><span>NOW PLAYING</span><RouterLink aria-label="展开" to="/now-playing" :replace="replacePlaybackLink(r,'/now-playing')"><ArrowUpRight class="ic"/></RouterLink></div>
  <div class="right-identity">
    <RouterLink class="right-cover" to="/now-playing" :replace="replacePlaybackLink(r,'/now-playing')"><Cover :cover="p.current?.cover"/></RouterLink>
    <div class="right-song"><div><h2 :title="p.current?.title">{{p.current?.title||'未选择曲目'}}</h2><p :title="p.current?.artist"><ArtistCredit v-if="p.current?.artist" :track="p.current" live/><template v-else>选择音乐开始播放</template></p></div></div>
  </div>
  <div class="right-pane-splitter" role="separator" tabindex="0" aria-label="调整播放侧栏上下空间" aria-orientation="horizontal" @pointerdown="startPaneResize" @pointermove="movePaneResize" @pointerup="stopPaneResize" @pointercancel="stopPaneResize" @lostpointercapture="stopPaneResize" @keydown="keyPaneResize" @dblclick="paneHeight=null"></div>
  <div class="right-lower">
    <RouterLink v-if="sidebarBothEmpty" class="right-quality" to="/signal" :replace="replacePlaybackLink(r,'/signal')"><span class="quality-icon"><AudioLines class="ic"/></span><div><strong>{{p.preparation||(p.resource?.transport==='temporary'?'Playback Cache':p.resource?.mode==='transcoded'?'Transcoded · Cached':p.resource?.reason||'未播放')}}</strong><small>{{streamLabel(p.resource?.stream)}}</small></div><ChevronRight class="ic"/></RouterLink>
    <div class="right-title queue-head right-view-head">
      <span>{{sidebarView==='lyrics'?'SYNCED LYRICS':'UP NEXT'}}</span>
      <div class="right-view-actions">
        <RouterLink v-if="sidebarView==='queue'" to="/queue">全部 <ChevronRight class="ic"/></RouterLink>
        <IconButton v-if="sidebarView==='lyrics'&&sidebarHasLines" :icon="LocateFixed" :active="sidebarFollow" :aria-pressed="sidebarFollow" :label="sidebarFollow?'暂停跟随':'恢复跟随'" @click="sidebarFollow=!sidebarFollow"/>
        <div class="right-view-switch" role="group" aria-label="右侧播放视图">
          <IconButton :icon="ListMusic" label="播放队列" :active="sidebarView==='queue'" :aria-pressed="sidebarView==='queue'" @click="sidebarView='queue'"/>
          <IconButton :icon="MicVocal" label="同步歌词" :active="sidebarView==='lyrics'" :aria-pressed="sidebarView==='lyrics'" @click="sidebarView='lyrics'"/>
        </div>
      </div>
    </div>
    <SidebarLyrics v-if="sidebarView==='lyrics'" :target="sidebarTarget" :lines="sidebarLyricData.lines" :active="sidebarActive" v-model:follow="sidebarFollow" @seek="sidebarSeekLine"/>
    <div v-else class="right-queue-scroll" aria-label="播放队列">
      <div v-for="(t,i) in p.upNext" :key="i" class="mini-track plain-button" @click="p.playQueueItem(p.upNextIndices[i])"><Cover class="tiny" :cover="t.cover"/><div><button type="button" class="artist-credit-title" @click.stop="p.playQueueItem(p.upNextIndices[i])"><strong>{{t.title}}</strong></button><small><ArtistCredit :track="t" live/></small></div></div>
      <QueueSummary :remaining="p.upNextIndices.length-p.upNext.length" :total="p.rollingSelection?p.rollingTotal:null"/>
      <div v-if="!p.upNext.length" class="right-empty-state muted small"><ListMusic class="ic" aria-hidden="true"/><p>播放队列为空</p></div>
    </div>
  </div>
</aside><PlayerBar/><nav class="mobile-nav"><RouterLink v-for="n in mobile" :key="n[0]" :to="playbackLink(r,n[0])" :replace="replacePlaybackLink(r,playbackLink(r,n[0]))" class="nav-item"><component :is="n[2]" class="ic"/><span>{{n[1]}}</span></RouterLink></nav><UiToast :message="l.error||playbackToast||l.notice" :error="!!(l.error||p.error)" :action="l.error||p.error?null:l.noticeAction" @dismiss="l.error='';p.error='';l.dismissNotice()"/><AddToPlaylistDialog v-if="!offline"/><DownloadDialog v-if="DownloadDialog"/><ExtensionHost v-if="!offline"/></div></template>

<style scoped>
/* Desktop search replaces its icon in the header row; mobile keeps the popover. */
.global-scan{flex-shrink:0}
.global-scan.scanning :deep(.ic){animation:scan-rotate 1.4s linear infinite}
@keyframes scan-rotate{to{transform:rotate(360deg)}}
@media(prefers-reduced-motion:reduce){.global-scan.scanning :deep(.ic){animation:none}}
.global-search{position:relative;flex:none;display:flex;align-items:center}
.live-app .global-search .search-submit{display:inline-flex;align-items:center;justify-content:center}
@media(min-width:741px){
 .top-right{min-width:0;flex-shrink:0;max-width:calc(100% - 85px)}
 .top-right>.avatar{flex-shrink:0}
 .global-search.search-open{flex:0 1 250px;min-width:0}
 .global-search.search-open>.icon-btn{display:none}
 .live-app .global-search .live-search{position:static;width:250px;max-width:100%;padding:0 10px}
}
@media(max-width:740px){.top-right{min-width:0;gap:5px}.top-right .icon-btn{flex-shrink:0}.live-app .topbar{position:relative}.global-search{position:static}.live-app .global-search .live-search{position:absolute;top:calc(100% + 5px);right:10px;left:10px;width:auto;height:40px;padding:0 10px;z-index:30;box-shadow:0 8px 24px #0003;background:var(--surface);border-color:var(--line2)}}
@media(max-width:360px){.topbar .mobile-brand{font-size:11px;gap:5px}.top-right{gap:2px}.top-right .icon-btn{padding:4px}}

</style>
