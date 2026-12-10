<script setup>
import {Mount} from '../extension-contracts.js'
import {ref,computed,watch,onMounted,onUnmounted,nextTick,provide} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {Folder,FileAudio,File,ChevronRight,ChevronDown,ArrowUp,Play,ListStart,ListPlus,Plus,Ellipsis,Info,PanelLeftClose,PanelLeftOpen,Download,Puzzle,FolderX,RefreshCw,HardDrive,Search,X,FolderPlus,Pencil,FolderInput} from 'lucide-vue-next'
import {api,query,quality,time} from '../api'
import {useLibrary} from '../stores/library'
import {usePlayer} from '../stores/player'
import FolderNode from '../components/FolderNode.vue'
import UiSelect from '../components/ui/UiSelect.vue'
import FileOperationDialog from '../components/FileOperationDialog.vue'
import {listenForMenuDismiss} from '../components/ui/dismiss-menu.js'
import {createFolderLoader,createFolderSearch,folderSearchScopes,folderSearchScope,folderSummary,folderSize} from '../folder-data.js'
import {getWorkspace} from '../workspace'
import {useExtensions} from '../extensions/host.js'
const extensions=useExtensions()
const folderExtensionActions=computed(()=>extensions?.actions(Mount.FOLDER_ACTIONS)||[])
const primaryContext=computed(()=>menu.value?.track?{trackId:menu.value.track.id,track:menu.value.track}:{rootId:menu.value?.root,path:menu.value?.path,name:menu.value?.name})
const primaryActions=computed(()=>menu.value?(extensions?.actions(menu.value.track?Mount.TRACK_ACTIONS:Mount.FOLDER_ACTIONS,primaryContext.value)||[]).filter(a=>a.placement==='primary'):[])
const extension=getWorkspace().downloads,DownloadMenuItem=extension?.MenuItem
const r=useRoute(),router=useRouter(),l=useLibrary(),p=usePlayer(),downloads=extension?.useActions()
const items=ref([]),err=ref(''),busy=ref(false),layout=ref(null),menu=ref(null),menuBox=ref(null),fileList=ref(null)
const fileOperation=ref(null)
const menuWritable=computed(()=>!!l.stats.roots.find(x=>x.id===menu.value?.root)?.online&&!l.scan?.running)
const loader=createFolderLoader(),folderSearch=createFolderSearch();provide('folderLoader',loader);provide('folderContext',menu)
// Retry the same directory in both panes through the shared loader.
const retrySignal=ref(null);provide('folderRetry',retrySignal)
let seq=0,drag=null,initialWidth=224,visibleKey='' 
try{initialWidth=Number(localStorage.getItem('resonance.folderWidth'))||224}catch{}
const treeWidth=ref(Math.max(160,Math.min(520,initialWidth)))
let initialTree=typeof matchMedia==='function'?!matchMedia('(max-width:740px)').matches:true
try{const saved=localStorage.getItem('resonance.folderTreeVisible');if(saved!==null)initialTree=saved==='true'}catch{}
const showTree=ref(initialTree)
function toggleTree(){closeMenu();showTree.value=!showTree.value;try{localStorage.setItem('resonance.folderTreeVisible',String(showTree.value))}catch{}}

const root=computed(()=>l.stats.roots.find(x=>x.id===r.query.root)||l.stats.roots[0])
const path=computed(()=>r.query.root&&root.value?.id!==r.query.root?'':String(r.query.path||'')),segments=computed(()=>path.value.split('/').filter(Boolean))
const parentPath=computed(()=>segments.value.slice(0,-1).join('/'))
const crumbs=computed(()=>segments.value.map((n,i)=>({name:n,path:segments.value.slice(0,i+1).join('/')})))
const searchInput=ref(''),searchTerm=computed(()=>String(r.query.q||'').trim())
let savedScope='all'
try{savedScope=folderSearchScope(localStorage.getItem('resonance.folderSearchScope'))}catch{}
const preferredScope=ref(savedScope)
// The URL carries the search scope while root/path remain the browse anchor.
const scope=computed(()=>searchTerm.value?folderSearchScope(r.query.scope):preferredScope.value)
const allSearch=computed(()=>!!searchTerm.value&&scope.value==='all')
const searchPath=computed(()=>scope.value==='folder'?path.value:'')
const rootsKey=computed(()=>allSearch.value?JSON.stringify(l.stats.roots.map(x=>x.id)):'')
const groups=ref([]),collapsed=ref({})
const displayGroups=computed(()=>allSearch.value?groups.value.filter(g=>g.status!=='done'||g.rows.length):root.value?[{rootId:root.value.id,rows:items.value}]:[])
const count=computed(()=>allSearch.value?groups.value.reduce((n,g)=>n+g.rows.length,0):items.value.length)
const searchedCount=computed(()=>groups.value.filter(g=>g.status==='done').length)
const pendingCount=computed(()=>groups.value.filter(g=>g.status==='loading').length)
const allCollapsed=computed(()=>displayGroups.value.length>0&&displayGroups.value.every(g=>collapsed.value[g.rootId]))
function groupName(id){return l.stats.roots.find(x=>x.id===id)?.name||id}
function groupOffline(id){return l.stats.roots.find(x=>x.id===id)?.online===false}
function toggleGroup(id){closeMenu();collapsed.value={...collapsed.value,[id]:!collapsed.value[id]}}
function toggleGroups(){closeMenu();collapsed.value=allCollapsed.value?{}:Object.fromEntries(displayGroups.value.map(g=>[g.rootId,true]))}
function searchQuery(term,selected){return {root:root.value?.id,path:path.value||undefined,q:term||undefined,scope:term?selected:undefined}}
// Search snapshots belong to this directory-view session, not the persistent browse cache.
const searchSnapshots=new Map()
let renderedSearch=null
const searchKey=q=>JSON.stringify([q.root||'',q.path||'',q.q||'',q.scope||'all'])
const currentSearchKey=computed(()=>searchTerm.value?searchKey(searchQuery(searchTerm.value,scope.value)):'')
const returnSnapshot=computed(()=>!searchTerm.value?searchSnapshots.get(String(r.query.searchBack||'')):null)
function rememberSearch(){
  if(!renderedSearch)return ''
  const {key}=renderedSearch
  searchSnapshots.delete(key)
  searchSnapshots.set(key,{...renderedSearch,items:items.value,groups:groups.value,collapsed:collapsed.value,error:err.value,busy:busy.value,scrollTop:fileList.value?.scrollTop||0})
  while(searchSnapshots.size>8)searchSnapshots.delete(searchSnapshots.keys().next().value)
  return key
}
function returnToSearch(){
  const snapshot=returnSnapshot.value
  if(snapshot){closeMenu();router.push({path:'/folders',query:snapshot.query})}
}
async function restoreScroll(snapshot,n){
  if(!snapshot)return
  await nextTick()
  if(n===seq&&fileList.value)fileList.value.scrollTop=snapshot.scrollTop
}
function search(){
  const term=searchInput.value.trim(),q=searchQuery(term,scope.value)
  if(term&&searchKey(q)!==currentSearchKey.value)searchSnapshots.delete(searchKey(q))
  router.replace({path:'/folders',query:q})
}
function exitSearch(){searchInput.value='';search()}
function setScope(value){preferredScope.value=folderSearchScope(value);try{localStorage.setItem('resonance.folderSearchScope',preferredScope.value)}catch{};if(searchTerm.value){const q=searchQuery(searchTerm.value,preferredScope.value);if(searchKey(q)!==currentSearchKey.value)searchSnapshots.delete(searchKey(q));router.replace({path:'/folders',query:q})}}
watch(searchTerm,value=>{searchInput.value=value},{immediate:true})
const tracks=computed(()=>displayGroups.value.flatMap(g=>g.rows.filter(x=>x.track).map(x=>x.track)))
// Tree/root selection starts ordinary browsing. File rows and physical ancestors
// retain the return link without changing the meaning of the filesystem parent.
function go(id,rel=''){closeMenu();router.push({path:'/folders',query:{root:id,path:rel||undefined}})}
function browse(id,rel=''){
  const searchBack=searchTerm.value?rememberSearch():returnSnapshot.value?.key
  closeMenu();router.push({path:'/folders',query:{root:id,path:rel||undefined,...(searchBack?{searchBack}:{})}})
}
async function loadGroup(id,n=seq){
  const result=await folderSearch.request(id,'',searchTerm.value)
  if(n!==seq||!result)return
  groups.value=groups.value.map(g=>g.rootId===id?{...g,rows:result.error?g.rows:result.rows,status:result.error?'error':'done',error:result.error}:g)
}
function retryGroup(id){
  if(!allSearch.value||!groups.value.some(g=>g.rootId===id&&g.status==='error'))return
  groups.value=groups.value.map(g=>g.rootId===id?{...g,status:'loading',error:''}:g)
  collapsed.value={...collapsed.value,[id]:false}
  return loadGroup(id)
}
async function load(force=false){
  const n=++seq,id=root.value?.id,rel=path.value,key=JSON.stringify(allSearch.value?['all',rootsKey.value,searchTerm.value]:[id,searchTerm.value?searchPath.value:rel,searchTerm.value,searchTerm.value?scope.value:''])
  const nextSearchKey=currentSearchKey.value
  if(renderedSearch&&renderedSearch.key!==nextSearchKey)rememberSearch()
  const snapshot=force!==true&&nextSearchKey&&renderedSearch?.key!==nextSearchKey?searchSnapshots.get(nextSearchKey):null
  renderedSearch=nextSearchKey?{key:nextSearchKey,query:searchQuery(searchTerm.value,scope.value),revision:l.revision,roots:rootsKey.value}:null
  const valid=!!snapshot&&snapshot.revision===l.revision&&snapshot.roots===rootsKey.value
  err.value='';closeMenu();folderSearch.cancel()
  if(!id){items.value=[];groups.value=[];busy.value=false;visibleKey='';return}
  const changed=visibleKey!==key
  if(allSearch.value){
    if(changed||snapshot)collapsed.value=snapshot?.collapsed||{}
    const old=valid?snapshot.groups:changed?[]:groups.value
    groups.value=l.stats.roots.map(x=>{
      const previous=old.find(g=>g.rootId===x.id)
      return valid&&previous&&previous.status!=='loading'?previous:{rootId:x.id,rows:previous?.rows||[],status:'loading',error:''}
    })
    items.value=[];visibleKey=key;busy.value=false
    if(valid)await restoreScroll(snapshot,n)
    if(n!==seq)return
    await Promise.all(groups.value.filter(g=>g.status==='loading').map(g=>loadGroup(g.rootId,n)))
    if(!valid)await restoreScroll(snapshot,n)
    return
  }
  groups.value=[]
  if(valid&&!snapshot.pending){items.value=snapshot.items;err.value=snapshot.error;visibleKey=key;busy.value=false;await restoreScroll(snapshot,n);return}
  const cached=searchTerm.value?null:loader.peek(id,rel,l.revision)
  if(cached!==null){items.value=cached;visibleKey=key;busy.value=false;return}
  if(changed){items.value=[];visibleKey=key}
  busy.value=!items.value.length
  try{
    if(searchTerm.value){renderedSearch.pending=true;const result=await folderSearch.request(id,searchPath.value,searchTerm.value);if(n===seq&&result){renderedSearch.pending=false;if(result.error)err.value=result.error;else items.value=result.rows}}
    else {const rows=await loader.load(id,rel,l.revision);if(n===seq)items.value=rows}
  }catch(e){if(n===seq)err.value=e.message}finally{if(n===seq)busy.value=false}
  await restoreScroll(snapshot,n)
}
watch([()=>root.value?.id,()=>r.query.root],([id,requested])=>{if(r.path==='/folders'&&id&&requested&&id!==requested)router.replace({path:'/folders',query:allSearch.value?{root:id,q:searchTerm.value,scope:'all'}:{root:id}})},{immediate:true})
watch([()=>root.value?.id,path,searchTerm,()=>searchTerm.value?scope.value:'',rootsKey,()=>l.revision],load,{immediate:true})
function retry(){if(searchTerm.value)return load(true);if(root.value)retrySignal.value={rootId:root.value.id,path:path.value}}
watch(retrySignal,target=>{if(!searchTerm.value&&target.rootId===root.value?.id&&target.path===path.value)load()})
watch([()=>root.value?.id,path,searchTerm,()=>searchTerm.value?scope.value:''],()=>{closeMenu();if(fileList.value)fileList.value.scrollTop=0})
function click(f,id){if(f.directory)browse(id,f.rel);else if(f.track)p.playTrack(tracks.value,tracks.value.findIndex(t=>t.id===f.track.id))}
async function action(kind){const selection=menu.value;closeMenu();if(!selection)return;try{let a=[];if(selection.track){a=[selection.track]}else{let offset=0;while(true){const result=await api('/tracks?'+query({root:selection.root,folder:selection.path,limit:1000,offset}));a.push(...result.items);offset+=result.items.length;if(offset>=result.total||!result.items.length)break}}if(!a.length){l.notify('目录下暂无已索引音乐');return}if(kind==='play')selection.track?p.playTrack(a):p.playList(a);else if(kind==='next'||kind==='queue'){p.add(a,kind==='next');l.notify(kind==='next'?'已添加为下一首':'已添加到队列末尾')}else if(kind==='download')await downloads.request(a);else l.choose(a)}catch(e){l.fail(e)}}
async function scanFolder(){const selection=menu.value;closeMenu();if(!selection||selection.track||l.scan.running)return;try{await l.start(false,{root:selection.root,...(selection.path?{folder:selection.path}:{})})}catch(e){l.fail(e)}}
function closeMenu(){menu.value=null}
function extensionAction(action){const selection=menu.value;closeMenu();if(selection&&!selection.track)extensions.open(action,{rootId:selection.root,path:selection.path,name:selection.name})}
async function openMenu(event,selection){const box=event.currentTarget.getBoundingClientRect();const pointer=event.type==='contextmenu';menu.value={...selection,x:pointer?event.clientX:box.right,y:pointer?event.clientY:box.bottom};await nextTick();if(!menu.value||!menuBox.value)return;const rect=menuBox.value.getBoundingClientRect();menu.value={...menu.value,x:Math.max(8,Math.min(menu.value.x,window.innerWidth-rect.width-8)),y:Math.max(8,Math.min(menu.value.y,window.innerHeight-rect.height-8))};menuBox.value.querySelector('button')?.focus({preventScroll:true})}
function folderMenu(e,id,rel,name){openMenu(e,{root:id,path:rel,name,directory:true,origin:e.currentTarget.classList.contains('node-line')?'tree':'path'})}
function rowMenu(e,f,id){openMenu(e,{root:id,path:f.rel,name:f.name,directory:!!f.directory,track:f.track,origin:'row'})}
function openFileOperation(action){
  const selection=menu.value
  if(!selection||!menuWritable.value||(action==='mkdir'?!selection.directory:!selection.path))return
  closeMenu();fileOperation.value={action,selection}
}
function remapLocation(query,selection,result){
  if(!selection.directory||query.root!==selection.root)return query
  const rel=query.path||''
  if(rel!==selection.path&&!rel.startsWith(selection.path+'/'))return query
  return {...query,root:result.root,path:result.path+rel.slice(selection.path.length)}
}
async function fileOperationDone(result){
  const operation=fileOperation.value
  fileOperation.value=null
  if(!operation)return
  const {action,selection}=operation
  // A mutation makes all cached filesystem snapshots stale, but keep their
  // folds/scroll and remap a browse anchor when its directory was relocated.
  rememberSearch();renderedSearch=null
  const keys=new Map(),snapshots=[...searchSnapshots.entries()]
  searchSnapshots.clear()
  for(const [old,snapshot] of snapshots){
    const query=action==='mkdir'?snapshot.query:remapLocation(snapshot.query,selection,result)
    const key=searchKey(query);keys.set(old,key)
    searchSnapshots.set(key,{...snapshot,key,query,revision:-1})
  }
  const original={...r.query,root:root.value?.id}
  const query={...(action==='mkdir'?original:remapLocation(original,selection,result))}
  const back=keys.get(query.searchBack)
  if(back)query.searchBack=back
  try{
    if(query.root!==original.root||query.path!==original.path||query.searchBack!==original.searchBack)await router.replace({path:'/folders',query})
  }catch(e){l.fail(e)}
  // Refresh even when this browser has no SSE connection.
  try{await l.refresh()}catch(e){l.revision++;l.fail(e)}
  l.notify(action==='mkdir'?'目录已创建':action==='rename'?'已重命名':'已移动')
}
function outside(e){if(menu.value&&!menuBox.value?.contains(e.target))closeMenu()}
function key(e){if(e.key==='Escape')closeMenu()}
function dismissOnScroll(e){if(!(e.target instanceof Node)||!menuBox.value?.contains(e.target))closeMenu()}
function setWidth(n){const max=Math.max(160,Math.min(520,(layout.value?.clientWidth||800)-280));treeWidth.value=Math.round(Math.max(160,Math.min(max,n)))}
function saveWidth(){try{localStorage.setItem('resonance.folderWidth',String(treeWidth.value))}catch{}}
function startResize(e){if(e.button!==0)return;drag={x:e.clientX,width:layout.value?.querySelector('.tree')?.getBoundingClientRect().width||treeWidth.value};e.currentTarget.setPointerCapture(e.pointerId)}
function moveResize(e){if(drag)setWidth(drag.width+e.clientX-drag.x)}
function stopResize(){if(drag){drag=null;saveWidth()}}
function keyResize(e){if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;e.preventDefault();setWidth(e.key==='Home'?160:e.key==='End'?520:treeWidth.value+(e.key==='ArrowLeft'?-16:16));saveWidth()}
let stopDismiss
onMounted(()=>{stopDismiss=listenForMenuDismiss({outside,escape:key});window.addEventListener('resize',closeMenu);window.addEventListener('scroll',dismissOnScroll,true)})
onUnmounted(()=>{seq++;folderSearch.cancel();stopDismiss?.();window.removeEventListener('resize',closeMenu);window.removeEventListener('scroll',dismissOnScroll,true)})
</script>
<template>
<section class="view runtime-view" id="folders">
  <div class="section-head folder-heading"><div><div class="eyebrow">FILE DIRECTORY</div><div class="track-heading-line"><h1>文件目录</h1><span v-if="root&&(allSearch?(!pendingCount||count):!busy&&!err)" class="track-heading-count">{{count}} 项</span></div><p>按文件夹浏览你的音乐</p></div><form v-if="root" class="track-search-form folder-search" @submit.prevent="search"><UiSelect compact class="folder-scope-picker" aria-label="搜索范围" :model-value="scope" :options="folderSearchScopes" @update:model-value="setScope"/><button type="submit" aria-label="搜索" title="搜索"><Search class="ic"/></button><input v-model="searchInput" type="search" class="track-search-input" placeholder="搜索目录" aria-label="搜索目录"><button v-if="searchInput||searchTerm" type="button" aria-label="清除搜索" @click="exitSearch"><X class="ic"/></button></form></div>
  <div v-if="!root" class="panel empty-state"><RouterLink class="btn primary" to="/settings">添加音乐目录</RouterLink></div>
  <template v-else>
    <div class="pathbar compact-path" :class="{'context-target':menu?.origin==='path'}" data-context-hold @contextmenu.prevent="!searchTerm&&folderMenu($event,root.id,path,segments.at(-1)||root.name)">
      <button class="icon-btn path-up" @click="searchTerm?exitSearch():browse(root.id,parentPath)" :disabled="!path&&!searchTerm" :aria-label="searchTerm?'退出搜索':'上一级'" :title="searchTerm?'退出搜索':'上一级'"><ArrowUp class="ic"/></button>
      <button class="icon-btn tree-toggle" :class="{active:showTree}" :aria-pressed="showTree" :aria-label="showTree?'隐藏目录树':'显示目录树'" :title="showTree?'隐藏目录树':'显示目录树'" @click="toggleTree"><component :is="showTree?PanelLeftClose:PanelLeftOpen" class="ic"/></button>
      <div v-if="searchTerm" class="path-crumbs folder-search-crumbs"><Search class="ic"/><span>{{allSearch?'全部音乐库':root.name}}</span><template v-if="scope==='folder'"><template v-for="c in crumbs" :key="c.path"><ChevronRight class="ic"/><span>{{c.name}}</span></template></template><ChevronRight class="ic"/><span>搜索结果</span></div>
      <div v-else class="path-crumbs"><UiSelect v-if="l.stats.roots.length>1" compact class="folder-root-picker" aria-label="切换音乐库" :model-value="root.id" :options="l.stats.roots.map(x=>({value:x.id,label:x.name}))" @update:model-value="go($event)"/><button v-else class="plain-button" @click="browse(root.id)"><HardDrive class="ic"/>{{root.name}}</button><button v-if="l.stats.roots.length>1&&path" class="icon-btn root-home" title="返回音乐库根目录" aria-label="返回音乐库根目录" @click="browse(root.id)"><HardDrive class="ic"/></button><template v-for="c in crumbs" :key="c.path"><ChevronRight class="ic"/><button class="plain-button" @click="browse(root.id,c.path)" :title="c.name">{{c.name}}</button></template></div>
      <button v-if="allSearch&&displayGroups.length" class="icon-btn folder-group-toggle" :aria-label="allCollapsed?'展开全部':'折叠全部'" :title="allCollapsed?'展开全部':'折叠全部'" @click="toggleGroups"><component :is="allCollapsed?ChevronRight:ChevronDown" class="ic"/></button>
      <button v-if="!searchTerm" class="icon-btn folder-menu-trigger" aria-label="当前目录操作" @click="folderMenu($event,root.id,path,segments.at(-1)||root.name)"><Ellipsis class="ic"/></button>
    </div>
    <div ref="layout" class="folder-layout resizable-folders" :class="{'tree-hidden':!showTree}" :style="{'--tree-width':treeWidth+'px'}">
      <div v-show="showTree" class="tree panel"><div class="panel-title">音乐库</div><FolderNode v-for="x in l.stats.roots" :key="x.id" :root="x" :name="x.name+(x.online?'':' · Offline')" :selected-root="root.id" :selected-path="path" :hide-selection="allSearch" @navigate="go" @folder-menu="folderMenu"/></div>
      <div v-if="showTree" class="tree-splitter" role="separator" tabindex="0" aria-label="调整目录树宽度" aria-orientation="vertical" :aria-valuenow="treeWidth" aria-valuemin="160" aria-valuemax="520" @pointerdown="startResize" @pointermove="moveResize" @pointerup="stopResize" @pointercancel="stopResize" @lostpointercapture="stopResize" @keydown="keyResize"></div>
      <div class="folder-content">
        <div v-if="busy" class="empty-state" role="status">正在加载…</div>
        <div v-show="!busy" ref="fileList" class="file-list" :class="{'folder-unavailable':err&&!items.length}" tabindex="0" @contextmenu.self.prevent="!searchTerm&&folderMenu($event,root.id,path,segments.at(-1)||root.name)" :aria-label="searchTerm?'搜索结果':'当前目录文件列表'">
          <div v-if="!searchTerm&&(segments.length||returnSnapshot)" class="folder-file-row parent-folder-row" :class="{'has-search-return':returnSnapshot}"><button v-if="segments.length" class="file-row plain-button" aria-label="返回上一级目录" @click="browse(root.id,parentPath)"><ArrowUp class="ic folder-icon"/><div><strong>..</strong><small>返回上一级目录</small></div><ChevronRight class="ic"/></button><button v-if="returnSnapshot" type="button" class="file-row plain-button folder-return-search" aria-label="返回搜索结果" :title="'返回搜索结果 · '+returnSnapshot.query.q" @click="returnToSearch"><Search class="ic"/><div><strong>返回搜索结果</strong><small>{{returnSnapshot.query.q}}</small></div><ChevronRight class="ic"/></button></div>
          <div v-if="err" class="folder-error-state" :class="{'has-rows':items.length}" role="status">
            <FolderX class="ic folder-error-icon"/>
            <div class="folder-error-copy"><strong>{{root.online===false?'音乐库离线':'加载失败'}}</strong><p>{{err}}</p></div>
            <button type="button" class="btn folder-error-retry" @click="retry"><RefreshCw class="ic"/>重试</button>
          </div>
          <div v-for="group in displayGroups" :key="group.rootId" :class="{'folder-search-group':allSearch}">
            <div v-if="allSearch" class="folder-group-header">
              <button type="button" class="plain-button folder-group-name" :aria-expanded="!collapsed[group.rootId]" @click="toggleGroup(group.rootId)"><component :is="collapsed[group.rootId]?ChevronRight:ChevronDown" class="ic"/><HardDrive class="ic"/><strong :title="groupName(group.rootId)">{{groupName(group.rootId)}}</strong><small>{{group.rows.length}} 项</small><small v-if="group.status==='loading'" role="status">正在搜索…</small><small v-else-if="group.status==='error'" role="status">{{groupOffline(group.rootId)?'Offline':'加载失败'}}</small></button>
              <button v-if="group.status==='error'" type="button" class="icon-btn" :title="'重试 '+groupName(group.rootId)" :aria-label="'重试 '+groupName(group.rootId)" @click="retryGroup(group.rootId)"><RefreshCw class="ic"/></button>
            </div>
            <template v-if="!allSearch||!collapsed[group.rootId]">
              <div v-if="allSearch&&group.status==='error'" class="folder-group-error" role="status">{{group.error}}</div>
              <div v-for="f in group.rows" :key="JSON.stringify([group.rootId,f.rel])" class="folder-file-row" :class="{'context-target':menu?.origin==='row'&&menu.root===group.rootId&&menu.path===f.rel}" data-context-hold @contextmenu.prevent="rowMenu($event,f,group.rootId)">
                <button class="file-row plain-button" :disabled="!f.directory&&!f.track" @click="click(f,group.rootId)"><component :is="f.directory?Folder:f.track?FileAudio:File" class="ic" :class="{'folder-icon':f.directory}"/><div><strong :title="f.name">{{f.name}}</strong><small v-if="searchTerm" :title="f.rel">{{f.rel}}</small><small v-if="f.track">{{quality(f.track)}} · {{time(f.track.duration)}} · {{folderSize(f.track.size)}}</small><small v-else-if="f.directory" :title="'包含子目录的已索引音乐总量'">{{folderSummary(f)}}</small><small v-else>未索引 / 附属文件</small></div><ChevronRight v-if="f.directory||f.track" class="ic"/></button>
                <button class="icon-btn folder-menu-trigger" :aria-label="f.name+' 更多操作'" @click="rowMenu($event,f,group.rootId)"><Ellipsis class="ic"/></button>
              </div>
            </template>
          </div>
          <div v-if="allSearch" class="folder-search-summary muted small" role="status">{{count}} 项 · 已搜索 {{searchedCount}}/{{groups.length}} 个音乐库</div>
          <div v-if="allSearch&&!pendingCount&&searchedCount===groups.length&&!count" class="empty-state">没有匹配结果</div>
          <div v-if="!allSearch&&!busy&&!items.length&&!err" class="empty-state" @contextmenu.prevent="!searchTerm&&folderMenu($event,root.id,path,segments.at(-1)||root.name)">{{searchTerm?'没有匹配结果':'目录为空'}}</div>
        </div>
      </div>
    </div>
    <p class="folder-readonly muted small">浏览目录不会修改原始文件。</p>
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
    <template v-if="!menu.track"><button v-for="a in folderExtensionActions.filter(a=>a.placement!=='primary')" :key="a.key" @click="extensionAction(a)"><Puzzle class="ic"/>{{a.label}}</button></template>
    </template>
  </div></Teleport>
  <FileOperationDialog v-if="fileOperation" :operation="fileOperation" :roots="l.stats.roots" @close="fileOperation=null" @done="fileOperationDone"/>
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
.folder-search .track-search-input{min-width:0;width:100%}
@media(max-width:740px){.folder-search{flex-basis:250px;max-width:60%}.folder-heading{gap:8px}}
@media(max-width:460px){.folder-heading{flex-wrap:wrap}.folder-search{flex:1 1 100%;max-width:none;margin-left:0}}
</style>
