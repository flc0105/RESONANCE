import {ref,computed,watch,nextTick,onBeforeUnmount} from 'vue'
import {onBeforeRouteLeave,onBeforeRouteUpdate} from 'vue-router'
import {api,query} from '../../core/http/api.js'
import {useLibraryActions} from './library-actions.js'
import {libraryPositions,fetchLibraryPages} from './library-position.js'
import {trackSortOptions,favoriteSortOption} from './track-sort.js'
import {browserStorage,initialListFilters,canSaveListFilters,saveListFilters} from '../../app/session/session-state.js'

// State is owned by one routed LibraryView instance; no cross-route singleton.
export function useLibraryPage({route,router,p,l,downloads,extensions}){
const items=ref([]),total=ref(0),busy=ref(false),err=ref(''),filter=ref(''),artistName=ref('')
let serial=0,readyPath=null
const view=ref(null)
const mode=computed(()=>route.path.startsWith('/albums/')?'album':route.path.slice(1))
const peopleListing=computed(()=>['artists','composers'].includes(mode.value))
const trackListing=computed(()=>mode.value==='tracks'||mode.value==='favorites')
const albumHeader=ref(null)
const album=computed(()=>albumHeader.value||items.value[0])
const heading=computed(()=>({albums:'专辑',artists:'艺术家',composers:'作曲家',sources:'音源分类',tracks:'曲目',album:'专辑',favorites:'我的收藏'})[mode.value])
const headingEnglish=computed(()=>({albums:'ALBUM',artists:'ARTIST',composers:'COMPOSER',sources:'SOURCE',tracks:'TRACK',favorites:'FAVORITES'})[mode.value])
const headingUnit=computed(()=>({albums:'张',artists:'位',composers:'位',sources:'类',tracks:'首',favorites:'首'})[mode.value])
const q=computed(()=>String(route.query.q||''))
const cap=100
const storage=browserStorage(),preferences=ref(initialListFilters(storage,route))
const favoriteOnly=computed(()=>mode.value==='favorites'||preferences.value.favorite==='1')
const sort=computed(()=>preferences.value.sort||'')
const sortOptions=[{value:'',label:'默认排序'},{value:'plays',label:'播放次数降序'}]
const listingSortOptions=computed(()=>[{value:'',label:'默认排序'},...trackSortOptions,...(mode.value==='favorites'?[favoriteSortOption]:[])])
const artistSortOptions=computed(()=>[{value:'',label:'字母排序'},{value:'plays',label:'总播放次数降序'},{value:'count',label:mode.value==='composers'?'作品数量降序':'专辑数量降序'}])
const artistFilters=computed(()=>[...(mode.value==='artists'?[{key:'scope',label:'艺术家范围',value:preferences.value.scope==='all'?'all':'',options:[{value:'',label:'主创艺术家'},{value:'all',label:'全部艺术家'}]}]:[]),{key:'pinned',label:'收藏',value:preferences.value.pinned==='1'?'1':'',options:[{value:'',label:'全部'},{value:'1',label:'仅收藏（置顶）'}]}])
const albumLiked=computed(()=>l.albumFavorites.includes(route.params.id))
const albumFilters=computed(()=>[{key:'favorite',label:'收藏',value:favoriteOnly.value?'1':'',options:[{value:'',label:'全部专辑'},{value:'1',label:'仅收藏'}]}])
const albumSortOptions=[{value:'',label:'艺术家名称'},{value:'album',label:'专辑名称'},{value:'recent',label:'最近添加时间'}]
function setFilter(key,value){
 if(key==='artist_id'||key==='composer_id'||key==='source'){router.replace({path:route.path,query:{...route.query,[key]:value||undefined}});return}
 if(!['sort','favorite','scope','pinned'].includes(key)||preferences.value[key]===value)return
 remember(listKey());preferences.value={...preferences.value,[key]:value}
 if(canSaveListFilters(route))saveListFilters(storage,route.path,preferences.value)
 load()
}
const {exchange,editingAlbum,savedAlbumMeta,collectionActions,imported,albumActions,albumAction,action}=useLibraryActions({route,p,l,downloads,extensions},{mode,albumHeader,album,busy,items,total,trackListing,q,favoriteOnly,collect,captureSelection})
function listKey(){return route.fullPath+'|'+JSON.stringify(['sort','favorite','scope','pinned'].map(key=>preferences.value[key]||''))}
function scrollPane(){return view.value?.closest('.main')}
function remember(path){const pane=scrollPane();if(pane&&readyPath===path)libraryPositions.remember(path,pane.scrollTop,items.value.length)}
onBeforeRouteLeave((to,from)=>remember(listKey()))
onBeforeRouteUpdate((to,from)=>{if(to.fullPath!==from.fullPath)remember(listKey())})
onBeforeUnmount(()=>{serial++})
async function load(more=false){
 const key=listKey(),requestId=++serial,m=mode.value
 const current=()=>requestId===serial&&listKey()===key
 if(!more){remember(key);readyPath=null}
 const saved=libraryPositions.get(key)
 busy.value=true;err.value=''
 if(m==='album'&&albumHeader.value?.album_id!==route.params.id)albumHeader.value=null
 if(!more){items.value=[];total.value=0;artistName.value=''}
 try{
  let result
  if(m==='album'){
   const header=await api('/tracks?'+query({album:route.params.id,limit:1}));if(!current())return
   albumHeader.value=header.items[0]?{...header.items[0],year:header.year,summary:header.album_summary,album_meta:header.album_meta,effective_album_meta:header.effective_album_meta}:null
  }else albumHeader.value=null
  if(m==='artists'||m==='composers'||m==='sources'){
   const a=await api(peopleListing.value?'/'+m+'?'+query({scope:m==='artists'&&preferences.value.scope==='all'?'all':undefined,q:q.value,pinned:preferences.value.pinned==='1'?'1':undefined,sort:sort.value}):'/sources');result={items:a,total:a.length}
  }else{
   const params={q:q.value,favorite:favoriteOnly.value?'1':undefined,sort:sort.value}
   if(m==='album')params.album=route.params.id
   else if(m==='tracks'||m==='favorites'){params.artist_id=route.query.artist_id;params.composer_id=route.query.composer_id;params.source=route.query.source}
   result=await fetchLibraryPages(async(offset,limit)=>{const page=await api((m==='albums'?'/albums':'/tracks')+'?'+query({...params,offset,limit}));if(current()&&(params.artist_id||params.composer_id))artistName.value=page.composer_name||page.artist_name;return page},{offset:more?items.value.length:0,count:more?cap:Math.max(cap,saved.count),pageSize:500,isCurrent:current})
  }
  if(!current()||!result)return
  items.value=more?[...items.value,...result.items]:result.items;total.value=result.total
  busy.value=false
  await nextTick()
  if(!current())return
  if(!more){const pane=scrollPane();if(pane)pane.scrollTop=saved.top}
  readyPath=key
 }catch(e){if(current())err.value=e.message}finally{if(current())busy.value=false}
}
watch(()=>route.fullPath,()=>{preferences.value=initialListFilters(storage,route);filter.value=q.value;load()},{immediate:true})
watch(()=>l.revision,()=>load())
watch(()=>l.collectionRevision,()=>{if(mode.value!=='albums'&&favoriteOnly.value)load()});
watch(()=>l.albumFavoriteRevision,()=>{if(mode.value==='albums'&&favoriteOnly.value)load()});
function search(){router.push({path:route.path,query:{...route.query,q:filter.value||undefined}})}
async function collect(){
 if(items.value.length===total.value)return items.value
 const key=listKey(),request=serial,params={album:mode.value==='album'?route.params.id:undefined,artist_id:route.query.artist_id,composer_id:route.query.composer_id,source:route.query.source,q:q.value,favorite:favoriteOnly.value?'1':undefined,sort:sort.value}
 const result=await fetchLibraryPages((offset,limit)=>api('/tracks?'+query({...params,offset,limit})),{count:Infinity,pageSize:1000,isCurrent:()=>serial===request&&listKey()===key})
 return result?.items||null
}

function captureSelection(){const key=listKey(),request=serial;return ()=>serial===request&&listKey()===key}

return {items,total,busy,err,filter,artistName,view,mode,peopleListing,trackListing,albumHeader,album,heading,headingEnglish,headingUnit,q,preferences,favoriteOnly,sort,sortOptions,listingSortOptions,artistSortOptions,artistFilters,albumLiked,albumFilters,albumSortOptions,setFilter,exchange,editingAlbum,savedAlbumMeta,collectionActions,imported,load,search,albumActions,albumAction,action}
}
