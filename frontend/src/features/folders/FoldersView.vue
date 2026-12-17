<script setup>
import {settingsLocation} from '../../app/settings-navigation.js'
import UiSearchField from '../../shared/ui/UiSearchField.vue'
import {useRoute,useRouter} from 'vue-router'
import {FileAudio,ChevronRight,ChevronDown,ArrowUp,Play,ListStart,ListPlus,Plus,Ellipsis,Info,PanelLeftClose,PanelLeftOpen,Download,Puzzle,FolderX,RefreshCw,HardDrive,Search,FolderPlus,Pencil,FolderInput} from 'lucide-vue-next'
import {useLibrary} from '../library/library'
import {usePlayer} from '../playback/player'
import FolderNode from './components/FolderNode.vue'
import UiSelect from '../../shared/ui/UiSelect.vue'
import FileOperationDialog from './components/FileOperationDialog.vue'
import {folderSearchScopes} from './folder-data.js'
import FolderFileRow from './components/FolderFileRow.vue'
import {getWorkspace} from '../../app/workspace'
import {useExtensions} from '../../extensions/host.js'
import {useFolderPage} from './folder-page.js'
const extensions=useExtensions(),extension=getWorkspace().downloads,DownloadMenuItem=extension?.MenuItem
const r=useRoute(),router=useRouter(),l=useLibrary(),p=usePlayer(),downloads=extension?.useActions()
const {
  items,err,busy,fileList,fileOperation,retrySignal,currentLibrary,path,
  segments,parentPath,crumbs,searchInput,searchTerm,scope,allSearch,searchPath,
  groups,collapsed,displayGroups,count,searchedCount,pendingCount,allCollapsed,groupName,
  groupOffline,toggleGroup,toggleGroups,returnSnapshot,returnToSearch,search,exitSearch,setScope,
  tracks,go,browse,retryGroup,load,retry,click,openFileOperation,
  fileOperationDone,layout,treeWidth,showTree,toggleTree,startResize,moveResize,stopResize,
  keyResize,menu,menuBox,closeMenu,action,scanFolder,extensionAction,openMenu,
  folderMenu,rowMenu,folderExtensionActions,fileExtensionActions,fileExtensionAction,primaryContext,primaryActions,menuWritable
}=useFolderPage({r,router,l,p,downloads,extensions})
</script>
<template>
<section class="view runtime-view" id="folders">
  <div class="section-head folder-heading"><div><div class="eyebrow">FILE DIRECTORY</div><div class="track-heading-line"><h1>文件目录</h1><span v-if="currentLibrary&&(allSearch?(!pendingCount||count):!busy&&!err)" class="track-heading-count">{{count}} 项</span></div><p>按文件夹浏览你的音乐</p></div><UiSearchField v-if="currentLibrary" v-model="searchInput" class="track-search-form folder-search" layout="leading" :input-attrs="{class:'track-search-input',type:'search',placeholder:'搜索目录','aria-label':'搜索目录'}" :submit-attrs="{'aria-label':'搜索',title:'搜索'}" :show-clear="!!(searchInput||searchTerm)" :clear-attrs="{'aria-label':'清除搜索'}" @submit="search" @clear="exitSearch"><template #prefix><UiSelect compact class="folder-scope-picker" aria-label="搜索范围" :model-value="scope" :options="folderSearchScopes" @update:model-value="setScope"/></template></UiSearchField></div>
  <div v-if="!currentLibrary" class="panel empty-state"><RouterLink class="btn primary" :to="settingsLocation('library')">添加音乐目录</RouterLink></div>
  <template v-else>
    <div class="pathbar compact-path" :class="{'context-target':menu?.origin==='path'}" data-context-hold @contextmenu.prevent="!searchTerm&&folderMenu($event,currentLibrary.id,path,segments.at(-1)||currentLibrary.name)">
      <button class="icon-btn path-up" @click="searchTerm?exitSearch():browse(currentLibrary.id,parentPath)" :disabled="!path&&!searchTerm" :aria-label="searchTerm?'退出搜索':'上一级'" :title="searchTerm?'退出搜索':'上一级'"><ArrowUp class="ic"/></button>
      <button class="icon-btn tree-toggle" :class="{active:showTree}" :aria-pressed="showTree" :aria-label="showTree?'隐藏目录树':'显示目录树'" :title="showTree?'隐藏目录树':'显示目录树'" @click="toggleTree"><component :is="showTree?PanelLeftClose:PanelLeftOpen" class="ic"/></button>
      <div v-if="searchTerm" class="path-crumbs folder-search-crumbs"><Search class="ic"/><span>{{allSearch?'全部音乐库':currentLibrary.name}}</span><template v-if="scope==='folder'"><template v-for="c in crumbs" :key="c.path"><ChevronRight class="ic"/><span>{{c.name}}</span></template></template><ChevronRight class="ic"/><span>搜索结果</span></div>
      <div v-else class="path-crumbs"><UiSelect v-if="l.stats.libraries.length>1" compact class="folder-root-picker" aria-label="切换音乐库" :model-value="currentLibrary.id" :options="l.stats.libraries.map(x=>({value:x.id,label:x.name}))" @update:model-value="go($event)"/><button v-else class="plain-button" @click="browse(currentLibrary.id)"><HardDrive class="ic"/>{{currentLibrary.name}}</button><button v-if="l.stats.libraries.length>1&&path" class="icon-btn root-home" title="返回音乐库根目录" aria-label="返回音乐库根目录" @click="browse(currentLibrary.id)"><HardDrive class="ic"/></button><template v-for="c in crumbs" :key="c.path"><ChevronRight class="ic"/><button class="plain-button" @click="browse(currentLibrary.id,c.path)" :title="c.name">{{c.name}}</button></template></div>
      <button v-if="allSearch&&displayGroups.length" class="icon-btn folder-group-toggle" :aria-label="allCollapsed?'展开全部':'折叠全部'" :title="allCollapsed?'展开全部':'折叠全部'" @click="toggleGroups"><component :is="allCollapsed?ChevronRight:ChevronDown" class="ic"/></button>
      <button v-if="!searchTerm" class="icon-btn folder-menu-trigger" aria-label="当前目录操作" @click="folderMenu($event,currentLibrary.id,path,segments.at(-1)||currentLibrary.name)"><Ellipsis class="ic"/></button>
    </div>
    <div ref="layout" class="folder-layout resizable-folders" :class="{'tree-hidden':!showTree}" :style="{'--tree-width':treeWidth+'px'}">
      <div v-show="showTree" class="tree panel"><div class="panel-title">音乐库</div><FolderNode v-for="x in l.stats.libraries" :key="x.id" :library="x" :name="x.name+(x.online?'':' · Offline')" :selected-library="currentLibrary.id" :selected-path="path" :hide-selection="allSearch" @navigate="go" @folder-menu="folderMenu"/></div>
      <div v-if="showTree" class="tree-splitter" role="separator" tabindex="0" aria-label="调整目录树宽度" aria-orientation="vertical" :aria-valuenow="treeWidth" aria-valuemin="160" aria-valuemax="520" @pointerdown="startResize" @pointermove="moveResize" @pointerup="stopResize" @pointercancel="stopResize" @lostpointercapture="stopResize" @keydown="keyResize"></div>
      <div class="folder-content">
        <div v-if="busy" class="empty-state" role="status">正在加载…</div>
        <div v-show="!busy" ref="fileList" class="file-list" :class="{'folder-unavailable':err&&!items.length}" tabindex="0" @contextmenu.self.prevent="!searchTerm&&folderMenu($event,currentLibrary.id,path,segments.at(-1)||currentLibrary.name)" :aria-label="searchTerm?'搜索结果':'当前目录文件列表'">
          <div v-if="!searchTerm&&(segments.length||returnSnapshot)" class="folder-file-row parent-folder-row" :class="{'has-search-return':returnSnapshot}"><button v-if="segments.length" class="file-row plain-button" aria-label="返回上一级目录" @click="browse(currentLibrary.id,parentPath)"><ArrowUp class="ic folder-icon"/><div><strong>..</strong><small>返回上一级目录</small></div><ChevronRight class="ic"/></button><button v-if="returnSnapshot" type="button" class="file-row plain-button folder-return-search" aria-label="返回搜索结果" :title="'返回搜索结果 · '+returnSnapshot.query.q" @click="returnToSearch"><Search class="ic"/><div><strong>返回搜索结果</strong><small>{{returnSnapshot.query.q}}</small></div><ChevronRight class="ic"/></button></div>
          <div v-if="err" class="folder-error-state" :class="{'has-rows':items.length}" role="status">
            <FolderX class="ic folder-error-icon"/>
            <div class="folder-error-copy"><strong>{{currentLibrary.online===false?'音乐库离线':'加载失败'}}</strong><p>{{err}}</p></div>
            <button type="button" class="btn folder-error-retry" @click="retry"><RefreshCw class="ic"/>重试</button>
          </div>
          <div v-for="group in displayGroups" :key="group.library_id" :class="{'folder-search-group':allSearch}">
            <div v-if="allSearch" class="folder-group-header">
              <button type="button" class="plain-button folder-group-name" :aria-expanded="!collapsed[group.library_id]" @click="toggleGroup(group.library_id)"><component :is="collapsed[group.library_id]?ChevronRight:ChevronDown" class="ic"/><HardDrive class="ic"/><strong :title="groupName(group.library_id)">{{groupName(group.library_id)}}</strong><small>{{group.rows.length}} 项</small><small v-if="group.status==='loading'" role="status">正在搜索…</small><small v-else-if="group.status==='error'" role="status">{{groupOffline(group.library_id)?'Offline':'加载失败'}}</small></button>
              <button v-if="group.status==='error'" type="button" class="icon-btn" :title="'重试 '+groupName(group.library_id)" :aria-label="'重试 '+groupName(group.library_id)" @click="retryGroup(group.library_id)"><RefreshCw class="ic"/></button>
            </div>
            <template v-if="!allSearch||!collapsed[group.library_id]">
              <div v-if="allSearch&&group.status==='error'" class="folder-group-error" role="status">{{group.error}}</div>
              <FolderFileRow v-for="f in group.rows" :key="JSON.stringify([group.library_id,f.rel])" :f="f" :search-term="searchTerm" :context-target="menu?.origin==='row'&&menu.library_id===group.library_id&&menu.path===f.rel" @open="click(f,group.library_id)" @menu="rowMenu($event,f,group.library_id)"/>
            </template>
          </div>
          <div v-if="allSearch" class="folder-search-summary muted small" role="status">{{count}} 项 · 已搜索 {{searchedCount}}/{{groups.length}} 个音乐库</div>
          <div v-if="allSearch&&!pendingCount&&searchedCount===groups.length&&!count" class="empty-state">没有匹配结果</div>
          <div v-if="!allSearch&&!busy&&!items.length&&!err" class="empty-state" @contextmenu.prevent="!searchTerm&&folderMenu($event,currentLibrary.id,path,segments.at(-1)||currentLibrary.name)">{{searchTerm?'没有匹配结果':'目录为空'}}</div>
        </div>
      </div>
    </div>
  </template>
  <Teleport to="body"><div v-if="menu" ref="menuBox" class="menu-pop folder-context-menu" :style="{left:menu.x+'px',top:menu.y+'px'}" @contextmenu.prevent>
    <div class="folder-menu-title" :title="menu.name">{{menu.name}}</div>
    <button v-if="menu.directory" :disabled="!menuWritable" @click="openFileOperation('mkdir')"><FolderPlus class="ic"/>新建目录</button>
    <button v-if="menu.path" :disabled="!menuWritable" @click="openFileOperation('rename')"><Pencil class="ic"/>重命名</button>
    <button v-if="menu.path" :disabled="!menuWritable" @click="openFileOperation('move')"><FolderInput class="ic"/>{{menu.directory?'移动目录':'移动文件'}}</button>
    <template v-if="menu.directory||menu.track"><div class="folder-menu-divider"/>
    <button v-if="!menu.track" :disabled="l.scan.running" @click="scanFolder"><RefreshCw class="ic"/>{{menu.path?'扫描该目录':'扫描该音乐库'}}</button>
    <button @click="action('play')"><Play class="ic"/>{{menu.track?'播放曲目':'播放目录'}}</button><button @click="action('next')"><ListStart class="ic"/>添加为下一首</button><button @click="action('queue')"><ListPlus class="ic"/>添加到队列末尾</button><button @click="action('playlist')"><Plus class="ic"/>加入歌单</button>
    <DownloadMenuItem v-if="menu.track&&DownloadMenuItem" :track="menu.track" @close="closeMenu"/><button v-else-if="!menu.track&&downloads" @click="action('download')"><Download class="ic"/>缓存到浏览器</button>
    <a v-if="menu.track&&menu.track.available!==0" :href="'/api/download/'+encodeURIComponent(menu.track.id)" download @click="closeMenu"><Download class="ic"/>下载</a>
    <RouterLink v-if="menu.track" :to="{path:'/info',query:{id:menu.track.id}}" @click="closeMenu"><Info class="ic"/>曲目信息</RouterLink>
    <RouterLink v-for="a in primaryActions" :key="a.key" :to="extensions.location(a,primaryContext)" @click="closeMenu"><component :is="a.icon==='file-audio'?FileAudio:Puzzle" class="ic"/>{{a.label}}</RouterLink>
    <button v-for="a in fileExtensionActions" :key="a.key" @click="fileExtensionAction(a)"><Puzzle class="ic"/>{{a.label}}</button>
    <template v-if="!menu.track"><button v-for="a in folderExtensionActions.filter(a=>a.placement!=='primary')" :key="a.key" @click="extensionAction(a)"><Puzzle class="ic"/>{{a.label}}</button></template>
    </template>
  </div></Teleport>
  <FileOperationDialog v-if="fileOperation" :operation="fileOperation" :libraries="l.stats.libraries" @close="fileOperation=null" @done="fileOperationDone"/>
</section>
</template>

<style scoped>
.folder-context-menu{max-height:calc(100dvh - 16px);overflow:auto;overscroll-behavior:contain}.folder-context-menu>button,.folder-context-menu>a{flex:none}.folder-menu-divider{height:1px;background:var(--line);margin:3px 2px;flex:none}
.live-app .parent-folder-row.has-search-return{gap:0}
.live-app .parent-folder-row.has-search-return:hover{background:transparent}
.live-app .parent-folder-row.has-search-return .file-row:hover{background:var(--surface2)}
.live-app .parent-folder-row.has-search-return .file-row+.file-row{border-left:1px solid var(--line)}
.live-app .parent-folder-row .folder-return-search strong{font-size:13px;font-weight:550}
@media(max-width:460px){.live-app .parent-folder-row.has-search-return .file-row{gap:6px;padding-left:7px;padding-right:7px}.parent-folder-row.has-search-return .file-row>.ic{flex-shrink:0;width:16px;height:16px}.parent-folder-row.has-search-return .file-row>.ic:last-child{width:12px;height:12px}}
.folder-heading{align-items:center;flex-wrap:wrap;gap:12px}
.folder-heading>div{min-width:0}
.folder-search{flex:0 1 326px;max-width:58%;min-width:min(100%,220px);margin-left:auto}
.folder-search :deep(.folder-scope-picker){display:flex;flex:none;width:auto;max-width:none;min-height:28px;height:28px;margin-left:3px;padding:3px 6px;gap:4px;border:0;border-right:1px solid var(--line);border-radius:0;background:transparent;font-size:12px}
.folder-search :deep(.folder-scope-picker .ic){width:13px;height:13px}
.folder-search-crumbs{font-size:12px;color:var(--muted)}
.folder-search-crumbs span{flex:none}
.folder-search-crumbs span:last-child{color:var(--text);font-weight:550}
.folder-search-group{min-width:0}
.folder-group-header{position:sticky;top:0;z-index:1;display:flex;align-items:center;min-width:0;min-height:34px;background:var(--surface2);border-bottom:1px solid var(--line);padding:0 6px}
.folder-group-name{display:flex;align-items:center;flex:1;min-width:0;gap:7px;padding:7px 4px;text-align:left;color:var(--text);font-size:12px}
.folder-group-name strong{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600}
.folder-group-name small{color:var(--muted);font-size:11px;white-space:nowrap}
.folder-group-name .ic{width:15px;height:15px;color:var(--muted)}
.folder-group-header:hover{background:var(--surface)}
.folder-group-error{padding:10px 12px;color:var(--muted);font-size:12px;overflow-wrap:anywhere}
.folder-search-summary{text-align:center;padding:12px 8px}
.folder-search :deep(.track-search-input){min-width:0;width:100%}
@media(max-width:740px){.folder-search{flex-basis:250px;max-width:60%}.folder-heading{gap:8px}}
@media(max-width:460px){.folder-heading{flex-wrap:wrap}.folder-search{flex:1 1 100%;max-width:none;margin-left:0}}
</style>
