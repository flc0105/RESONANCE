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
  return {queue,index:data.index,position:current?position(valid?checkpoint.position:data.position,current):0,shuffle:data.shuffle===true,repeat:['off','all','one'].includes(data.repeat)?data.repeat:'off'}
 }
 function saveQueue(state){
  if(!state.queue.length){clear();return}
  const queue=state.queue.map(track);if(queue.some(t=>!t))return
  const next=Date.now().toString(36)+'-'+Math.random().toString(36).slice(2)
  const data={version:1,revision:next,queue,index:state.index,position:position(state.position,queue[state.index]),shuffle:!!state.shuffle,repeat:state.repeat}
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
