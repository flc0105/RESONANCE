import {ref,computed,watch,onUnmounted,nextTick,provide} from 'vue'
import {createFolderLoader,createFolderSearch,folderSearchScope} from './folder-data.js'
import {useFolderLayout} from './folder-layout.js'
import {useFolderMenu} from './folder-menu.js'

// This view owns browse/search snapshots, request generation and file relocation.
export function useFolderPage({r,router,l,p,downloads,extensions}){
const items=ref([]),err=ref(''),busy=ref(false),fileList=ref(null)
const fileOperation=ref(null)
const {disposeMenu,menu,menuBox,closeMenu,action,scanFolder,extensionAction,openMenu,folderMenu,rowMenu,folderExtensionActions,fileExtensionActions,fileExtensionAction,primaryContext,primaryActions,menuWritable}=useFolderMenu({l,p,downloads,extensions})
const loader=createFolderLoader(),folderSearch=createFolderSearch();provide('folderLoader',loader);provide('folderContext',menu)
// Retry the same directory in both panes through the shared loader.
const retrySignal=ref(null);provide('folderRetry',retrySignal)
let seq=0,visibleKey=''
const {layout,treeWidth,showTree,toggleTree,startResize,moveResize,stopResize,keyResize}=useFolderLayout(closeMenu)

const currentLibrary=computed(()=>l.stats.libraries.find(x=>x.id===r.query.library_id)||l.stats.libraries[0])
const path=computed(()=>r.query.library_id&&currentLibrary.value?.id!==r.query.library_id?'':String(r.query.path||'')),segments=computed(()=>path.value.split('/').filter(Boolean))
const parentPath=computed(()=>segments.value.slice(0,-1).join('/'))
const crumbs=computed(()=>segments.value.map((n,i)=>({name:n,path:segments.value.slice(0,i+1).join('/')})))
const searchInput=ref(''),searchTerm=computed(()=>String(r.query.q||'').trim())
let savedScope='all'
try{savedScope=folderSearchScope(localStorage.getItem('resonance.folderSearchScope'))}catch{}
const preferredScope=ref(savedScope)
// The URL carries the search scope while currentLibrary/path remain the browse anchor.
const scope=computed(()=>searchTerm.value?folderSearchScope(r.query.scope):preferredScope.value)
const allSearch=computed(()=>!!searchTerm.value&&scope.value==='all')
const searchPath=computed(()=>scope.value==='folder'?path.value:'')
const librariesKey=computed(()=>allSearch.value?JSON.stringify(l.stats.libraries.map(x=>x.id)):'')
const groups=ref([]),collapsed=ref({})
const displayGroups=computed(()=>allSearch.value?groups.value.filter(g=>g.status!=='done'||g.rows.length):currentLibrary.value?[{library_id:currentLibrary.value.id,rows:items.value}]:[])
const count=computed(()=>allSearch.value?groups.value.reduce((n,g)=>n+g.rows.length,0):items.value.length)
const searchedCount=computed(()=>groups.value.filter(g=>g.status==='done').length)
const pendingCount=computed(()=>groups.value.filter(g=>g.status==='loading').length)
const allCollapsed=computed(()=>displayGroups.value.length>0&&displayGroups.value.every(g=>collapsed.value[g.library_id]))
function groupName(id){return l.stats.libraries.find(x=>x.id===id)?.name||id}
function groupOffline(id){return l.stats.libraries.find(x=>x.id===id)?.online===false}
function toggleGroup(id){closeMenu();collapsed.value={...collapsed.value,[id]:!collapsed.value[id]}}
function toggleGroups(){closeMenu();collapsed.value=allCollapsed.value?{}:Object.fromEntries(displayGroups.value.map(g=>[g.library_id,true]))}
function searchQuery(term,selected){return {library_id:currentLibrary.value?.id,path:path.value||undefined,q:term||undefined,scope:term?selected:undefined}}
// Search snapshots belong to this directory-view session, not the persistent browse cache.
const searchSnapshots=new Map()
let renderedSearch=null
const searchKey=q=>JSON.stringify([q.library_id||'',q.path||'',q.q||'',q.scope||'all'])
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
// Tree/currentLibrary selection starts ordinary browsing. File rows and physical ancestors
// retain the return link without changing the meaning of the filesystem parent.
function go(id,rel=''){closeMenu();router.push({path:'/folders',query:{library_id:id,path:rel||undefined}})}
function browse(id,rel=''){
  const searchBack=searchTerm.value?rememberSearch():returnSnapshot.value?.key
  closeMenu();router.push({path:'/folders',query:{library_id:id,path:rel||undefined,...(searchBack?{searchBack}:{})}})
}
async function loadGroup(id,n=seq){
  const result=await folderSearch.request(id,'',searchTerm.value)
  if(n!==seq||!result)return
  groups.value=groups.value.map(g=>g.library_id===id?{...g,rows:result.error?g.rows:result.rows,status:result.error?'error':'done',error:result.error}:g)
}
function retryGroup(id){
  if(!allSearch.value||!groups.value.some(g=>g.library_id===id&&g.status==='error'))return
  groups.value=groups.value.map(g=>g.library_id===id?{...g,status:'loading',error:''}:g)
  collapsed.value={...collapsed.value,[id]:false}
  return loadGroup(id)
}
async function load(force=false){
  const n=++seq,id=currentLibrary.value?.id,rel=path.value,key=JSON.stringify(allSearch.value?['all',librariesKey.value,searchTerm.value]:[id,searchTerm.value?searchPath.value:rel,searchTerm.value,searchTerm.value?scope.value:''])
  const nextSearchKey=currentSearchKey.value
  if(renderedSearch&&renderedSearch.key!==nextSearchKey)rememberSearch()
  const snapshot=force!==true&&nextSearchKey&&renderedSearch?.key!==nextSearchKey?searchSnapshots.get(nextSearchKey):null
  renderedSearch=nextSearchKey?{key:nextSearchKey,query:searchQuery(searchTerm.value,scope.value),revision:l.revision,libraries:librariesKey.value}:null
  const valid=!!snapshot&&snapshot.revision===l.revision&&snapshot.libraries===librariesKey.value
  err.value='';closeMenu();folderSearch.cancel()
  if(!id){items.value=[];groups.value=[];busy.value=false;visibleKey='';return}
  const changed=visibleKey!==key
  if(allSearch.value){
    if(changed||snapshot)collapsed.value=snapshot?.collapsed||{}
    const old=valid?snapshot.groups:changed?[]:groups.value
    groups.value=l.stats.libraries.map(x=>{
      const previous=old.find(g=>g.library_id===x.id)
      return valid&&previous&&previous.status!=='loading'?previous:{library_id:x.id,rows:previous?.rows||[],status:'loading',error:''}
    })
    items.value=[];visibleKey=key;busy.value=false
    if(valid)await restoreScroll(snapshot,n)
    if(n!==seq)return
    await Promise.all(groups.value.filter(g=>g.status==='loading').map(g=>loadGroup(g.library_id,n)))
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
watch([()=>currentLibrary.value?.id,()=>r.query.library_id],([id,requested])=>{if(r.path==='/folders'&&id&&requested&&id!==requested)router.replace({path:'/folders',query:allSearch.value?{library_id:id,q:searchTerm.value,scope:'all'}:{library_id:id}})},{immediate:true})
watch([()=>currentLibrary.value?.id,path,searchTerm,()=>searchTerm.value?scope.value:'',librariesKey,()=>l.revision],load,{immediate:true})
function retry(){if(searchTerm.value)return load(true);if(currentLibrary.value)retrySignal.value={library_id:currentLibrary.value.id,path:path.value}}
watch(retrySignal,target=>{if(!searchTerm.value&&target.library_id===currentLibrary.value?.id&&target.path===path.value)load()})
watch([()=>currentLibrary.value?.id,path,searchTerm,()=>searchTerm.value?scope.value:''],()=>{closeMenu();if(fileList.value)fileList.value.scrollTop=0})
function click(f,id){if(f.directory)browse(id,f.rel);else if(f.track)p.playTrack(tracks.value,tracks.value.findIndex(t=>t.id===f.track.id))}
function openFileOperation(action){
  const selection=menu.value
  if(!selection||!menuWritable.value||(action==='mkdir'?!selection.directory:!selection.path))return
  closeMenu();fileOperation.value={action,selection}
}
function remapLocation(query,selection,result){
  if(!selection.directory||query.library_id!==selection.library_id)return query
  const rel=query.path||''
  if(rel!==selection.path&&!rel.startsWith(selection.path+'/'))return query
  return {...query,library_id:result.library_id,path:result.path+rel.slice(selection.path.length)}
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
  const original={...r.query,library_id:currentLibrary.value?.id}
  const query={...(action==='mkdir'?original:remapLocation(original,selection,result))}
  const back=keys.get(query.searchBack)
  if(back)query.searchBack=back
  try{
    if(query.library_id!==original.library_id||query.path!==original.path||query.searchBack!==original.searchBack)await router.replace({path:'/folders',query})
  }catch(e){l.fail(e)}
  // Refresh even when this browser has no SSE connection.
  try{await l.refresh()}catch(e){l.revision++;l.fail(e)}
  l.notify(action==='mkdir'?'目录已创建':action==='rename'?'已重命名':'已移动')
}
onUnmounted(()=>{seq++;folderSearch.cancel();disposeMenu()})
return {items,err,busy,fileList,fileOperation,retrySignal,currentLibrary,path,segments,parentPath,crumbs,searchInput,searchTerm,scope,allSearch,searchPath,groups,collapsed,displayGroups,count,searchedCount,pendingCount,allCollapsed,groupName,groupOffline,toggleGroup,toggleGroups,returnSnapshot,returnToSearch,search,exitSearch,setScope,tracks,go,browse,retryGroup,load,retry,click,openFileOperation,fileOperationDone,layout,treeWidth,showTree,toggleTree,startResize,moveResize,stopResize,keyResize,menu,menuBox,closeMenu,action,scanFolder,extensionAction,openMenu,folderMenu,rowMenu,folderExtensionActions,fileExtensionActions,fileExtensionAction,primaryContext,primaryActions,menuWritable}
}
