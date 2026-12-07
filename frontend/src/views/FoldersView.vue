<script setup>
import {ref,computed,watch,onMounted,onUnmounted,nextTick,provide} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {Folder,FileAudio,File,ChevronRight,ArrowUp,Play,ListStart,ListPlus,Plus,Ellipsis,Info,PanelLeftClose,PanelLeftOpen,Download,Puzzle,FolderX,RefreshCw,HardDrive,Search,X} from 'lucide-vue-next'
import {api,query,quality,time} from '../api'
import {useLibrary} from '../stores/library'
import {usePlayer} from '../stores/player'
import FolderNode from '../components/FolderNode.vue'
import UiSelect from '../components/ui/UiSelect.vue'
import {listenForMenuDismiss} from '../components/ui/dismiss-menu.js'
import {createFolderLoader,folderSummary,folderSize} from '../folder-data.js'
import {getWorkspace} from '../workspace'
import {useExtensions} from '../extensions/host.js'
const extensions=useExtensions()
const folderExtensionActions=computed(()=>extensions?.actions('folder.actions')||[])
const extension=getWorkspace().downloads,DownloadMenuItem=extension?.MenuItem
const r=useRoute(),router=useRouter(),l=useLibrary(),p=usePlayer(),downloads=extension?.useActions()
const items=ref([]),err=ref(''),busy=ref(false),layout=ref(null),menu=ref(null),menuBox=ref(null),fileList=ref(null)
const loader=createFolderLoader();provide('folderLoader',loader);provide('folderContext',menu)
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
function search(){router.replace({path:'/folders',query:{...r.query,q:searchInput.value.trim()||undefined}})}
watch(searchTerm,value=>{searchInput.value=value},{immediate:true})
const tracks=computed(()=>items.value.filter(x=>x.track).map(x=>x.track))
function go(id,rel=''){closeMenu();router.push({path:'/folders',query:{root:id,path:rel||undefined}})}
async function load(){
  const n=++seq,id=root.value?.id,rel=path.value,key=JSON.stringify([id,rel,searchTerm.value]);err.value='';closeMenu()
  if(!id){items.value=[];busy.value=false;visibleKey='';return}
  const changed=visibleKey!==key,cached=searchTerm.value?null:loader.peek(id,rel,l.revision)
  if(cached!==null){items.value=cached;visibleKey=key;busy.value=false;return}
  if(changed){items.value=[];visibleKey=key}
  if(!items.value.length)busy.value=true
  try{const rows=searchTerm.value?await api('/folders/'+encodeURIComponent(id)+'?'+query({path:rel,q:searchTerm.value})):await loader.load(id,rel,l.revision);if(n===seq)items.value=rows}catch(e){if(n===seq)err.value=e.message}finally{if(n===seq)busy.value=false}
}
watch([()=>root.value?.id,()=>r.query.root],([id,requested])=>{if(r.path==='/folders'&&id&&requested&&id!==requested)router.replace({path:'/folders',query:{root:id}})},{immediate:true})
watch([()=>root.value?.id,path,searchTerm,()=>l.revision],load,{immediate:true})
function retry(){if(root.value)retrySignal.value={rootId:root.value.id,path:path.value}}
watch(retrySignal,target=>{if(target.rootId===root.value?.id&&target.path===path.value)load()})
watch([()=>root.value?.id,path,searchTerm],()=>{closeMenu();if(fileList.value)fileList.value.scrollTop=0})
function click(f){if(f.directory)go(root.value.id,f.rel);else if(f.track)p.playTrack(tracks.value,tracks.value.findIndex(t=>t.id===f.track.id))}
async function action(kind){const selection=menu.value;closeMenu();if(!selection)return;try{let a=[];if(selection.track){a=[selection.track]}else{let offset=0;while(true){const result=await api('/tracks?'+query({root:selection.root,folder:selection.path,limit:1000,offset}));a.push(...result.items);offset+=result.items.length;if(offset>=result.total||!result.items.length)break}}if(!a.length){l.notify('目录下暂无已索引音乐');return}if(kind==='play')selection.track?p.playTrack(a):p.playList(a);else if(kind==='next'||kind==='queue'){p.add(a,kind==='next');l.notify(kind==='next'?'已添加为下一首':'已添加到队列末尾')}else if(kind==='download')await downloads.request(a);else l.choose(a)}catch(e){l.fail(e)}}
async function scanFolder(){const selection=menu.value;closeMenu();if(!selection||selection.track||l.scan.running)return;try{await l.start(false,{root:selection.root,...(selection.path?{folder:selection.path}:{})})}catch(e){l.fail(e)}}
function closeMenu(){menu.value=null}
function extensionAction(action){const selection=menu.value;closeMenu();if(selection&&!selection.track)extensions.open(action,{rootId:selection.root,path:selection.path,name:selection.name})}
async function openMenu(event,selection){const box=event.currentTarget.getBoundingClientRect();const pointer=event.type==='contextmenu';menu.value={...selection,x:pointer?event.clientX:box.right,y:pointer?event.clientY:box.bottom};await nextTick();if(!menu.value||!menuBox.value)return;const rect=menuBox.value.getBoundingClientRect();menu.value={...menu.value,x:Math.max(8,Math.min(menu.value.x,window.innerWidth-rect.width-8)),y:Math.max(8,Math.min(menu.value.y,window.innerHeight-rect.height-8))};menuBox.value.querySelector('button')?.focus({preventScroll:true})}
function folderMenu(e,id,rel,name){openMenu(e,{root:id,path:rel,name,origin:e.currentTarget.classList.contains('node-line')?'tree':'path'})}
function rowMenu(e,f){if(f.directory||f.track)openMenu(e,{root:root.value.id,path:f.rel,name:f.name,track:f.track,origin:'row'})}
function outside(e){if(menu.value&&!menuBox.value?.contains(e.target))closeMenu()}
function key(e){if(e.key==='Escape')closeMenu()}
function setWidth(n){const max=Math.max(160,Math.min(520,(layout.value?.clientWidth||800)-280));treeWidth.value=Math.round(Math.max(160,Math.min(max,n)))}
function saveWidth(){try{localStorage.setItem('resonance.folderWidth',String(treeWidth.value))}catch{}}
function startResize(e){if(e.button!==0)return;drag={x:e.clientX,width:layout.value?.querySelector('.tree')?.getBoundingClientRect().width||treeWidth.value};e.currentTarget.setPointerCapture(e.pointerId)}
function moveResize(e){if(drag)setWidth(drag.width+e.clientX-drag.x)}
function stopResize(){if(drag){drag=null;saveWidth()}}
function keyResize(e){if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;e.preventDefault();setWidth(e.key==='Home'?160:e.key==='End'?520:treeWidth.value+(e.key==='ArrowLeft'?-16:16));saveWidth()}
let stopDismiss
onMounted(()=>{stopDismiss=listenForMenuDismiss({outside,escape:key});window.addEventListener('resize',closeMenu);window.addEventListener('scroll',closeMenu,true)})
onUnmounted(()=>{seq++;stopDismiss?.();window.removeEventListener('resize',closeMenu);window.removeEventListener('scroll',closeMenu,true)})
</script>
<template>
<section class="view runtime-view" id="folders">
  <div class="section-head folder-heading"><div><div class="eyebrow">FILE DIRECTORY</div><div class="track-heading-line"><h1>文件目录</h1><span v-if="root&&!busy&&!err" class="track-heading-count">{{items.length}} 项</span></div><p>按文件夹浏览你的音乐</p></div><form v-if="root" class="track-search-form folder-search" @submit.prevent="search"><button type="submit" aria-label="搜索" title="搜索"><Search class="ic"/></button><input v-model="searchInput" type="search" class="track-search-input" placeholder="搜索目录" aria-label="递归搜索当前目录"><button v-if="searchInput||searchTerm" type="button" aria-label="清除搜索" @click="searchInput='';search()"><X class="ic"/></button></form></div>
  <div v-if="!root" class="panel empty-state"><RouterLink class="btn primary" to="/settings">添加音乐目录</RouterLink></div>
  <template v-else>
    <div class="pathbar compact-path" :class="{'context-target':menu?.origin==='path'}" data-context-hold @contextmenu.prevent="folderMenu($event,root.id,path,segments.at(-1)||root.name)">
      <button class="icon-btn path-up" @click="go(root.id,parentPath)" :disabled="!path" aria-label="上一级"><ArrowUp class="ic"/></button>
      <button class="icon-btn tree-toggle" :class="{active:showTree}" :aria-pressed="showTree" :aria-label="showTree?'隐藏目录树':'显示目录树'" :title="showTree?'隐藏目录树':'显示目录树'" @click="toggleTree"><component :is="showTree?PanelLeftClose:PanelLeftOpen" class="ic"/></button>
      <div class="path-crumbs"><UiSelect v-if="l.stats.roots.length>1" compact class="folder-root-picker" aria-label="切换音乐库" :model-value="root.id" :options="l.stats.roots.map(x=>({value:x.id,label:x.name}))" @update:model-value="go($event)"/><button v-else class="plain-button" @click="go(root.id)"><HardDrive class="ic"/>{{root.name}}</button><button v-if="l.stats.roots.length>1&&path" class="icon-btn root-home" title="返回音乐库根目录" aria-label="返回音乐库根目录" @click="go(root.id)"><HardDrive class="ic"/></button><template v-for="c in crumbs" :key="c.path"><ChevronRight class="ic"/><button class="plain-button" @click="go(root.id,c.path)" :title="c.name">{{c.name}}</button></template></div>
      <button class="icon-btn folder-menu-trigger" aria-label="当前目录操作" @click="folderMenu($event,root.id,path,segments.at(-1)||root.name)"><Ellipsis class="ic"/></button>
    </div>
    <div ref="layout" class="folder-layout resizable-folders" :class="{'tree-hidden':!showTree}" :style="{'--tree-width':treeWidth+'px'}">
      <div v-show="showTree" class="tree panel"><div class="panel-title">音乐库</div><FolderNode v-for="x in l.stats.roots" :key="x.id" :root="x" :name="x.name+(x.online?'':' · Offline')" :selected-root="root.id" :selected-path="path" @navigate="go" @folder-menu="folderMenu"/></div>
      <div v-if="showTree" class="tree-splitter" role="separator" tabindex="0" aria-label="调整目录树宽度" aria-orientation="vertical" :aria-valuenow="treeWidth" aria-valuemin="160" aria-valuemax="520" @pointerdown="startResize" @pointermove="moveResize" @pointerup="stopResize" @pointercancel="stopResize" @lostpointercapture="stopResize" @keydown="keyResize"></div>
      <div class="folder-content">
        <div v-if="busy" class="empty-state" role="status">正在加载…</div>
        <div v-show="!busy" ref="fileList" class="file-list" :class="{'folder-unavailable':err&&!items.length}" tabindex="0" aria-label="当前目录文件列表">
          <div v-if="segments.length" class="folder-file-row parent-folder-row"><button class="file-row plain-button" aria-label="返回上一级目录" @click="go(root.id,parentPath)"><ArrowUp class="ic folder-icon"/><div><strong>..</strong><small>返回上一级目录</small></div><ChevronRight class="ic"/></button></div>
          <div v-if="err" class="folder-error-state" :class="{'has-rows':items.length}" role="status">
            <FolderX class="ic folder-error-icon"/>
            <div class="folder-error-copy"><strong>{{root.online===false?'音乐库离线':'加载失败'}}</strong><p>{{err}}</p></div>
            <button type="button" class="btn folder-error-retry" @click="retry"><RefreshCw class="ic"/>重试</button>
          </div>
          <div v-for="f in items" :key="f.rel" class="folder-file-row" :class="{'context-target':menu?.origin==='row'&&menu.root===root.id&&menu.path===f.rel}" data-context-hold @contextmenu.prevent="rowMenu($event,f)">
            <button class="file-row plain-button" :disabled="!f.directory&&!f.track" @click="click(f)"><component :is="f.directory?Folder:f.track?FileAudio:File" class="ic" :class="{'folder-icon':f.directory}"/><div><strong :title="f.name">{{f.name}}</strong><small v-if="searchTerm" :title="f.rel">{{f.rel}}</small><small v-if="f.track">{{quality(f.track)}} · {{time(f.track.duration)}} · {{folderSize(f.track.size)}}</small><small v-else-if="f.directory" :title="'包含子目录的已索引音乐总量'">{{folderSummary(f)}}</small><small v-else>未索引 / 附属文件</small></div><ChevronRight v-if="f.directory||f.track" class="ic"/></button>
            <button v-if="f.directory||f.track" class="icon-btn folder-menu-trigger" :aria-label="f.name+' 更多操作'" @click="rowMenu($event,f)"><Ellipsis class="ic"/></button>
          </div>
          <div v-if="!busy&&!items.length&&!err" class="empty-state">{{searchTerm?'没有匹配结果':'目录为空'}}</div>
        </div>
      </div>
    </div>
    <p class="folder-readonly muted small">浏览目录不会修改原始文件。</p>
  </template>
  <Teleport to="body"><div v-if="menu" ref="menuBox" class="menu-pop folder-context-menu" :style="{left:menu.x+'px',top:menu.y+'px'}" @contextmenu.prevent>
    <div class="folder-menu-title" :title="menu.name">{{menu.name}}</div>
    <button v-if="!menu.track" :disabled="l.scan.running" @click="scanFolder"><RefreshCw class="ic"/>{{menu.path?'扫描该目录':'扫描该音乐库'}}</button>
    <button @click="action('play')"><Play class="ic"/>{{menu.track?'播放曲目':'播放目录'}}</button><button @click="action('next')"><ListStart class="ic"/>添加为下一首</button><button @click="action('queue')"><ListPlus class="ic"/>添加到队列末尾</button><button @click="action('playlist')"><Plus class="ic"/>加入歌单</button>
    <DownloadMenuItem v-if="menu.track&&DownloadMenuItem" :track="menu.track" @close="closeMenu"/><button v-else-if="!menu.track&&downloads" @click="action('download')"><Download class="ic"/>缓存到浏览器</button>
    <a v-if="menu.track&&menu.track.available!==0" :href="'/api/download/'+encodeURIComponent(menu.track.id)" download @click="closeMenu"><Download class="ic"/>下载</a>
    <RouterLink v-if="menu.track" :to="{path:'/info',query:{id:menu.track.id}}" @click="closeMenu"><Info class="ic"/>曲目信息</RouterLink>
    <RouterLink v-if="!menu.track||menu.track.codec==='FLAC'" :to="{path:'/flac-manager',query:menu.track?{scope:'track',id:menu.track.id}:{scope:'folder',root:menu.root,folder:menu.path}}" @click="closeMenu"><FileAudio class="ic"/>管理 FLAC</RouterLink>
    <template v-if="!menu.track"><button v-for="a in folderExtensionActions" :key="a.key" @click="extensionAction(a)"><Puzzle class="ic"/>{{a.label}}</button></template>
  </div></Teleport>
</section>
</template>

<style scoped>
.folder-heading{align-items:center;flex-wrap:nowrap;gap:12px}
.folder-heading>div{min-width:0}
.folder-search{flex:0 1 210px;max-width:44%;margin-left:auto}
.folder-search .track-search-input{min-width:0;width:100%}
@media(max-width:740px){.folder-search{flex-basis:144px}.folder-heading{gap:8px}}
</style>
