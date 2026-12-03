// Local UI/session state only; no API responses, audio blobs or stream URLs are cached.
const QUEUE='resonance.playback.v1', POSITION='resonance.playback.position.v1'
const FOLDER='resonance.folderLocation.v1', PANEL='resonance.nowPlayingVisible'
const fields=['id','root','rel','title','artist','album','albumartist','album_id','date','disc','track','duration','codec','bits','rate','channels','bitrate','size','mtime','cover','source','available','item_id']
const scalar=v=>typeof v==='string'||typeof v==='number'&&Number.isFinite(v)||typeof v==='boolean'||v===null
function track(t){return t&&typeof t.id==='string'&&t.id?Object.fromEntries(fields.filter(k=>scalar(t[k])).map(k=>[k,t[k]])):null}
const read=(s,k)=>{try{return JSON.parse(s.getItem(k))}catch{return null}}
const write=(s,k,v)=>{try{s.setItem(k,JSON.stringify(v));return true}catch{return false}}
const remove=(s,k)=>{try{s.removeItem(k)}catch{}}
export function browserStorage(){try{return localStorage}catch{return null}}
const position=(v,t)=>Math.min(Math.max(0,Number.isFinite(v)?v:0),Number.isFinite(t?.duration)&&t.duration>0?t.duration:Infinity)
export function playbackPersistence(storage,scope=''){
 const queueKey=QUEUE+scope,positionKey=POSITION+scope
 let revision=null
 function clear(){revision=null;remove(storage,queueKey);remove(storage,positionKey)}
 function load(){
  const data=read(storage,queueKey)
  if(!data||data.version!==1||typeof data.revision!=='string'||!Array.isArray(data.queue))return null
  const queue=data.queue.map(track)
  if(queue.some(t=>!t)||!Number.isInteger(data.index)||data.index< -1||data.index>=queue.length)return null
  revision=data.revision
  const checkpoint=read(storage,positionKey),current=queue[data.index]
  const valid=checkpoint?.revision===revision&&checkpoint.index===data.index&&checkpoint.id===current?.id
  const listening=data.listening?.trackId===current?.id&&typeof data.listening?.id==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(data.listening.id)?data.listening:null
  return {queue,index:data.index,listening,position:current?position(valid?checkpoint.position:data.position,current):0,shuffle:data.shuffle===true,repeat:['off','all','one'].includes(data.repeat)?data.repeat:'off'}
 }
 function saveQueue(state,listening=null){
  if(!state.queue.length){clear();return}
  const queue=state.queue.map(track);if(queue.some(t=>!t))return
  const next=Date.now().toString(36)+'-'+Math.random().toString(36).slice(2)
  const data={version:1,revision:next,queue,index:state.index,position:position(state.position,queue[state.index]),shuffle:!!state.shuffle,repeat:state.repeat,...(listening?.trackId===queue[state.index]?.id?{listening}:{})}
  if(write(storage,queueKey,data)){revision=next;remove(storage,positionKey)}else{clear()}
 }
 function savePosition(state){const t=state.queue[state.index];if(revision&&t)write(storage,positionKey,{revision,index:state.index,id:t.id,position:position(state.position,t)})}
 return {load,saveQueue,savePosition,clear}
}
export function rememberedFolder(storage){const v=read(storage,FOLDER);return typeof v?.root==='string'&&v.root&&typeof v.path==='string'?{root:v.root,path:v.path}:null}
export function rememberFolder(storage,route){if(route.path==='/folders'&&typeof route.query?.root==='string'&&route.query.root){write(storage,FOLDER,{root:route.query.root,path:typeof route.query.path==='string'?route.query.path:''})}}
export function folderRedirect(storage,route){if(route.path!=='/folders'||Object.keys(route.query||{}).length)return null;const folder=rememberedFolder(storage);return folder?{path:'/folders',query:folder}:null}
export function clearFolder(storage){remove(storage,FOLDER)}
export function readPanel(storage){return read(storage,PANEL)!==false}
export function savePanel(storage,visible){write(storage,PANEL,!!visible)}

const HOME_PANEL='resonance.homeNowPlayingVisible', LIST_FILTERS='resonance.listFilters'
export function readHomePanel(storage){return read(storage,HOME_PANEL)===true}
export function saveHomePanel(storage,visible){write(storage,HOME_PANEL,!!visible)}

// Store only UI preferences, independently for each list or detail identity.
function listFields(path){
 if(path==='/artists')return ['q','scope','pinned','sort']
 if(path==='/albums')return ['q','sort']
 if(path==='/tracks')return ['q','favorite','sort']
 if(path==='/favorites')return ['q','sort']
 if(/^\/albums\/[^/]+$/.test(path)||/^\/playlists\/[^/]+$/.test(path))return ['favorite','sort']
 if(/^\/artists\/[^/]+$/.test(path))return ['sort']
 return []
}
function listEntries(storage){const value=read(storage,LIST_FILTERS);return Array.isArray(value)?value.filter(row=>Array.isArray(row)&&typeof row[0]==='string'&&row[1]&&typeof row[1]==='object'):[]}
function listQuery(path,query){return Object.fromEntries(listFields(path).filter(key=>typeof query[key]==='string'&&query[key]).map(key=>[key,query[key]]))}
export function readListFilters(storage,path){return listQuery(path,new Map(listEntries(storage)).get(path)||{})}
export function saveListFilters(storage,path,query){
 if(!listFields(path).length)return
 const entries=new Map(listEntries(storage));entries.delete(path)
 const clean=listQuery(path,query);if(Object.keys(clean).length)entries.set(path,clean)
 write(storage,LIST_FILTERS,[...entries].slice(-128))
}
// Query-backed library lists keep URL authority. Client-side artist and playlist
// sorting uses the same preference storage directly, without navigation or API reloads.
function routeList(route){
 const path=route?.path||'',q=route?.query||{}
 return ['/artists','/albums','/tracks','/favorites'].includes(path)&&!q.artist_id&&!q.source||/^\/albums\/[^/]+$/.test(path)
}
export function rememberListFilters(storage,route){if(routeList(route))saveListFilters(storage,route.path,route.query||{})}
export function listFilterRedirect(storage,to,from){
 if(!routeList(to)||to.path===from?.path)return null
 const query=to.query||{},saved=readListFilters(storage,to.path)
 if(!Object.keys(saved).length)return null
 // The artist detail breadcrumb carries only the discovery scope.
 const artistReturn=to.path==='/artists'&&/^\/artists\/[^/]+$/.test(from?.path||'')&&query.scope==='all'&&saved.scope==='all'
 if(Object.keys(query).length&&!(Object.keys(query).length===1&&artistReturn))return null
 const merged={...saved,...query}
 if(Object.keys(merged).every(key=>merged[key]===query[key]))return null
 return {path:to.path,query:merged,hash:to.hash||''}
}
