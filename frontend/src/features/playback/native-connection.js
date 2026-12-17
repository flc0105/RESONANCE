// Transport connectivity and Native position freshness are independent. The
// attached connection requests transport renewal when push stops; REST is not
// a playback clock.
const MONITOR_MS=1000,POSITION_STALE_MS=3000,IDLE_POLL_MS=3000,READ_TIMEOUT_MS=8000
export function createNativeConnection(store,request,{interval=setInterval,clear=clearInterval,now=()=>performance.now()}={}){
 let session=null,transport='connecting',transportRevision=0,reconnect=null
 function stopMonitor(s){if(s.timer!==null){clear(s.timer);s.timer=null}}
 function updateMonitor(s){
  if(session!==s)return
  if(s.read||s.needsSync||store.playing||transport==='disconnected'){
   if(s.timer===null)s.timer=interval(()=>monitor(s),MONITOR_MS)
  }else stopMonitor(s)
 }
 function monitor(s){
  if(session!==s)return
  const time=now()
  if(s.read){
   if(time-s.read.started>=READ_TIMEOUT_MS&&!s.read.abort.signal.aborted){store.error='无法同步 Native 播放会话，请重试';s.read.abort.abort()}
   return
  }
  if(store.playing){
   if(time-s.lastPush>=POSITION_STALE_MS&&time-s.lastReconnect>=POSITION_STALE_MS)renew(s)
   return
  }
  if((transport==='disconnected'||s.needsSync)&&time-s.lastRead>=IDLE_POLL_MS)readState()
 }
 // The Online Session owns EventSource and its reconnect/backoff lifecycle.
 function renew(s){
  if(session!==s||!reconnect)return false
  s.lastReconnect=now();return reconnect()===true
 }
 function detach(){const old=session;session=null;if(old){stopMonitor(old);old.read?.abort.abort();old.abort.abort()}}
 function observed(s,value){
  // A replayed or rejected frame does not establish a fresh playback clock.
  if(value.epoch===store.epoch&&value.generation===store.generation&&value.revision>=store.revision&&value.revision>s.pushRevision&&Number.isFinite(value.position)){
   s.lastPush=now();s.pushRevision=value.revision
  }
 }
 function accept(value,issuedEpoch,pushed=false){
  const s=session;if(!s||!value?.epoch)return false
  if(issuedEpoch!==undefined&&issuedEpoch!==store.epoch&&value.epoch!==store.epoch)return false
  const epoch=store.epoch,generation=store.generation,playing=store.playing
  const applied=store.applyState(value)
  if(applied){
   if(epoch!==store.epoch||generation!==store.generation||(!playing&&store.playing)){s.lastPush=now();s.pushRevision=-1}
   if(pushed)observed(s,value)
   updateMonitor(s)
  }
  return applied||store.epoch===value.epoch
 }
 // A reconnect or a newly observed identity needs a fresh read rather than an
 // older in-flight request. Aborted or superseded reads cannot mutate state.
 function readState(force=false){
  const s=session;if(!s)return Promise.resolve(null)
  if(s.read&&!force)return s.read.promise
  s.read?.abort.abort()
  const read={abort:new AbortController(),started:now(),promise:null},epoch=store.epoch;s.read=read;s.latestRead=read;s.lastRead=read.started
  const canceled=new Promise(resolve=>read.abort.signal.addEventListener('abort',()=>resolve(null),{once:true}))
  read.promise=(async()=>{
   try{
    const value=await Promise.race([request('/state','GET',undefined,read.abort.signal),canceled])
    if(session===s&&s.read===read&&!read.abort.signal.aborted&&accept(value,epoch)){s.needsSync=false;s.hint=null;return value}
    return null
   }catch(e){if(session===s&&s.read===read&&!read.abort.signal.aborted)store.error=e.message;return null}
   finally{if(s.read===read){s.read=null;updateMonitor(s)}}
  })()
  updateMonitor(s)
  return read.promise
 }
 function refresh(){return readState()}
 // Entry and configuration commits require the latest completed read, including
 // a read superseded by an SSE epoch change or reconnect during initialization.
 async function synchronize(force=false){
  const s=session;if(!s)return null
  let pending=readState(force)
  while(session===s){
   const value=await pending;if(session!==s)return null
   if(s.latestRead.promise===pending)return value
   pending=s.latestRead.promise
  }
  return null
 }
 function recover(s,value){
  if(!value?.epoch||store.hasRetiredEpoch(value.epoch))return
  const same=value.epoch===store.epoch
  if(same&&(value.generation<=store.generation||value.revision<store.revision))return
  // Coalesce repeated hints, including when the first read failed. Only a new
  // identity can supersede the read; the monitor retries an unresolved hint.
  const hint=same?`${value.epoch}:${value.generation}`:value.epoch
  if(s.needsSync&&s.hint===hint)return
  s.needsSync=true;s.hint=hint;readState(true)
 }
 function attach(){
  if(session)return
  const time=now(),s={abort:new AbortController(),tail:Promise.resolve(),read:null,latestRead:null,timer:null,needsSync:false,hint:null,lastPush:time,pushRevision:-1,lastRead:time,lastReconnect:-Infinity}
  session=s;updateMonitor(s)
 }
 function connected(){
  const returning=transport==='disconnected';transport='connected';transportRevision++
  if(session){session.lastPush=now();if(returning){session.needsSync=true;readState(true)}}
 }
 function disconnected(){transport='disconnected';transportRevision++;if(session)updateMonitor(session)}
 function command(action,data={}){
  const s=session
  if(!s){store.error='Native 播放连接尚未初始化，请重新进入播放模式';return Promise.resolve(null)}
  const queuedEpoch=store.epoch
  const run=async()=>{
   if(session!==s)return null
   if(!store.epoch)await synchronize()
   if(session!==s)return null
   const epoch=store.epoch
   if(!epoch){store.error=store.error||'无法同步 Native 播放会话，请重试';return null}
   if(queuedEpoch!==null&&queuedEpoch!==epoch){store.error='Native 播放会话已变化，请重试';return null}
   const issuedTransport=transportRevision
   try{
    const value=await request('/command','POST',{action,...data,epoch},s.abort.signal)
    if(session!==s)return null
    const {notice,...state}=value||{}
    if(!accept(state,epoch)){store.error='Native 播放会话已变化，请重试';return null}
    return value
   }catch(e){
    if(session!==s||s.abort.signal.aborted)return null
    // The command may have reached the server. Resync, but never replay it.
    s.needsSync=true;await synchronize(true)
    if(session===s){
     // REST confirmed a different server while the old event source survived.
     if(store.epoch!==epoch&&transportRevision===issuedTransport)renew(s)
     store.error=e.message
    }
    return null
   }
  }
  const task=s.tail.then(run);s.tail=task;return task
 }
 return {attach,detach,refresh,synchronize,command,connected,disconnected,setReconnect(fn){reconnect=fn},seed(value){return accept(value)},state(value){
  const s=session;if(!s||!value?.epoch)return
  if(store.epoch&&value.epoch!==store.epoch){recover(s,value);return}
  accept(value,undefined,true)
 },position(value){
  const s=session;if(!s||!value?.epoch)return
  if(store.applyPosition(value))observed(s,value)
  else recover(s,value)
 }}
}
