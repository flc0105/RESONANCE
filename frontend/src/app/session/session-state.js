import {validShuffleState} from '../../features/playback/queue-order.js'
// Local UI/session state only; no API responses, audio blobs or stream URLs are cached.
const QUEUE='resonance.playback.v1', POSITION='resonance.playback.position.v1'
const FOLDER='resonance.folderLocation.v1', PANEL='resonance.nowPlayingVisible'
const fields=['id','library_id','rel','title','artist','album','albumartist','album_id','date','disc','track','duration','codec','bits','rate','channels','bitrate','size','mtime','added_at','cover','source','available','item_id']
const scalar=v=>typeof v==='string'||typeof v==='number'&&Number.isFinite(v)||typeof v==='boolean'||v===null
function track(t,requiresLibrary){return t&&typeof t.id==='string'&&t.id&&(!requiresLibrary||typeof t.library_id==='string'&&t.library_id)?Object.fromEntries(fields.filter(k=>scalar(t[k])).map(k=>[k,t[k]])):null}
const read=(s,k)=>{try{return JSON.parse(s.getItem(k))}catch{return null}}
const write=(s,k,v)=>{try{s.setItem(k,JSON.stringify(v));return true}catch{return false}}
const remove=(s,k)=>{try{s.removeItem(k)}catch{}}
export function browserStorage(){try{return localStorage}catch{return null}}
const position=(v,t)=>Math.min(Math.max(0,Number.isFinite(v)?v:0),Number.isFinite(t?.duration)&&t.duration>0?t.duration:Infinity)
export function playbackPersistence(storage,scope='',{requiresLibrary=true}={}){
 const queueKey=QUEUE+scope,positionKey=POSITION+scope
 let revision=null
 function clear(){revision=null;remove(storage,queueKey);remove(storage,positionKey)}
 function load(){
  const data=read(storage,queueKey)
  if(!data||data.version!==1||typeof data.revision!=='string'||!Array.isArray(data.queue))return null
  const queue=data.queue.map(t=>track(t,requiresLibrary))
  if(queue.some(t=>!t)||!Number.isInteger(data.index)||data.index< -1||data.index>=queue.length){clear();return null}
  revision=data.revision
  const checkpoint=read(storage,positionKey)
  const valid=checkpoint?.revision===revision&&Number.isInteger(checkpoint.index)&&checkpoint.index>=-1&&checkpoint.index<queue.length&&checkpoint.id===(queue[checkpoint.index]?.id??null)
  const state=valid?{...data,...checkpoint}:data,index=state.index,current=queue[index]
  const listening=state.listening?.trackId===current?.id&&typeof state.listening?.id==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(state.listening.id)?state.listening:null
  const shuffleState=data.shuffle===true&&validShuffleState(data.shuffleOrder,state.shuffleCursor,queue.length,index)?{shuffleOrder:data.shuffleOrder,shuffleCursor:state.shuffleCursor}:{}
  return {...shuffleState,queue,index,listening,position:current?position(state.position,current):0,shuffle:data.shuffle===true,repeat:['off','all','one'].includes(state.repeat)?state.repeat:'off',rollingSelection:data.rollingSelection||null,rollingTotal:data.rollingTotal||0,rollingRecent:Array.isArray(state.rollingRecent)?state.rollingRecent.slice(-100):[]}
 }
 function progress(state,listening){
  const current=state.queue[state.index]
  return {index:state.index,id:current?.id??null,position:position(state.position,current),repeat:state.repeat,shuffleCursor:state.shuffleCursor,rollingRecent:state.rollingRecent,...(listening!==undefined?{listening:listening?.trackId===current?.id?listening:null}:{})}
 }
 function saveQueue(state,listening=null){
  if(!state.queue.length){clear();return true}
  const queue=state.queue.map(t=>track(t,requiresLibrary));if(queue.some(t=>!t)){revision=null;return false}
  const next=Date.now().toString(36)+'-'+Math.random().toString(36).slice(2)
  const data={version:1,revision:next,queue,...progress(state,listening),shuffle:!!state.shuffle,...(state.shuffle&&validShuffleState(state.shuffleOrder,state.shuffleCursor,queue.length,state.index)?{shuffleOrder:state.shuffleOrder}:{}),rollingSelection:state.rollingSelection,rollingTotal:state.rollingTotal}
  if(write(storage,queueKey,data)){revision=next;remove(storage,positionKey);return true}
  // Do not overwrite the last successful session or associate a new cursor with its queue.
  revision=null;return false
 }
 function savePosition(state,listening){if(revision)write(storage,positionKey,{revision,...progress(state,listening)})}
 return {load,saveQueue,savePosition,clear}
}
export function rememberedFolder(storage){const v=read(storage,FOLDER);return typeof v?.library_id==='string'&&v.library_id&&typeof v.path==='string'?{library_id:v.library_id,path:v.path}:null}
export function rememberFolder(storage,route){if(route.path==='/folders'&&typeof route.query?.library_id==='string'&&route.query.library_id){write(storage,FOLDER,{library_id:route.query.library_id,path:typeof route.query.path==='string'?route.query.path:''})}}
export function folderRedirect(storage,route){if(route.path!=='/folders'||Object.keys(route.query||{}).length)return null;const folder=rememberedFolder(storage);return folder?{path:'/folders',query:folder}:null}
export function clearFolder(storage){remove(storage,FOLDER)}
export function readPanel(storage){return read(storage,PANEL)!==false}
export function savePanel(storage,visible){write(storage,PANEL,!!visible)}
const PANEL_SIZE='resonance.nowPlayingPaneSize'
export const MIN_PANEL_HEIGHT=64
export function readPanelSize(storage){
 const size=read(storage,PANEL_SIZE)
 return Number.isFinite(size?.height)&&size.height>=MIN_PANEL_HEIGHT&&Number.isFinite(size.compactAt)&&size.compactAt>=70?size:null
}
export function savePanelSize(storage,height,compactAt){
 if(height===null)remove(storage,PANEL_SIZE)
 else write(storage,PANEL_SIZE,{height,compactAt})
}

const HOME_PANEL='resonance.homeNowPlayingVisible', LIST_FILTERS='resonance.listFilters'
export function readHomePanel(storage){return read(storage,HOME_PANEL)===true}
export function saveHomePanel(storage,visible){write(storage,HOME_PANEL,!!visible)}

// Only explicit UI filter choices are persisted, independently for each list or entity.
function listFields(path){
 if(path==='/artists')return ['scope','pinned','sort']
 if(path==='/composers')return ['pinned','sort']
 if(path==='/albums')return ['favorite','sort']
 if(path==='/favorites')return ['sort']
 if(path==='/tracks')return ['favorite','sort']
 if(/^\/albums\/[^/]+$/.test(path)||/^\/playlists\/[^/]+$/.test(path))return ['favorite','sort']
 if(/^\/(artists|composers)\/[^/]+$/.test(path))return ['sort']
 return []
}
function listQuery(path,query){return Object.fromEntries(listFields(path).filter(key=>typeof query[key]==='string'&&query[key]).map(key=>[key,query[key]]))}
function listEntries(storage){const value=read(storage,LIST_FILTERS);return Array.isArray(value)?value.filter(row=>Array.isArray(row)&&typeof row[0]==='string'&&row[1]&&typeof row[1]==='object').map(([path,query])=>[path,listQuery(path,query)]).filter(([,query])=>Object.keys(query).length):[]}
export function readListFilters(storage,path){return listQuery(path,new Map(listEntries(storage)).get(path)||{})}
export function saveListFilters(storage,path,query){
 if(!listFields(path).length)return
 const entries=new Map(listEntries(storage));entries.delete(path)
 const clean=listQuery(path,query);if(Object.keys(clean).length)entries.set(path,clean)
 write(storage,LIST_FILTERS,[...entries])
}
// Searches use the normal list preferences without saving their temporary changes.
// Explicit artist/source links have their own temporary filter state.
export function initialListFilters(storage,route){
 const q=route.query||{},saved=q.artist_id||q.composer_id||q.source?{}:readListFilters(storage,route.path)
 const explicit=Object.fromEntries(listFields(route.path).filter(key=>key!=='sort'&&typeof q[key]==='string').map(key=>[key,q[key]]))
 return {...saved,...explicit}
}
export function canSaveListFilters(route){return listFields(route.path).length>0&&!Object.keys(route.query||{}).length}
export function withoutListSort(route){
 if(!listFields(route.path).length||!Object.hasOwn(route.query||{},'sort'))return null
 const {sort,...query}=route.query
 return {path:route.path,query,hash:route.hash||'',replace:true}
}


// Track-table display preferences are browser-local and separate for album and ordinary lists.
export const TRACK_TABLE_COLUMN_IDS=Object.freeze(['artist','quality','duration','plays'])
const TRACK_COLUMNS_KEY='resonance.trackColumns', ALBUM_TRACK_VIEW_KEY='resonance.albumTrackView'
const trackColumnScopes=new Set(['album','library'])
export function readAlbumTrackView(storage){const value=read(storage,ALBUM_TRACK_VIEW_KEY);return value==='list'||value==='table'?value:'table'}
export function saveAlbumTrackView(storage,value){return (value==='list'||value==='table')&&write(storage,ALBUM_TRACK_VIEW_KEY,value)}
export function readTrackColumns(storage,scope){
 if(!trackColumnScopes.has(scope))return [...TRACK_TABLE_COLUMN_IDS]
 const value=read(storage,TRACK_COLUMNS_KEY+'.'+scope)
 return Array.isArray(value)?TRACK_TABLE_COLUMN_IDS.filter(id=>value.includes(id)):[...TRACK_TABLE_COLUMN_IDS]
}
export function saveTrackColumns(storage,scope,columns){
 if(!trackColumnScopes.has(scope)||!Array.isArray(columns))return false
 return write(storage,TRACK_COLUMNS_KEY+'.'+scope,TRACK_TABLE_COLUMN_IDS.filter(id=>columns.includes(id)))
}
