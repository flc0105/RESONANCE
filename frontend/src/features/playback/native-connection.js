// One attachment owns all pending remote work. SSE transport liveness comes
// from EventSource open/error, never from the frequency of playback events.
export function createNativeConnection(store,request,{interval=setInterval,clear=clearInterval}={}){
 let session=null,transport='connecting'
 function stopFallback(s){if(s.timer!==null){clear(s.timer);s.timer=null}}
 function startFallback(s){if(s.timer===null)s.timer=interval(()=>{if(session===s&&transport==='disconnected')refresh()},3000)}
 function detach(){const old=session;session=null;if(old){stopFallback(old);old.read?.abort.abort();old.abort.abort()}}
 function accept(value,issuedEpoch){
  if(!session||!value?.epoch)return false
  if(issuedEpoch!==undefined&&issuedEpoch!==store.epoch&&value.epoch!==store.epoch)return false
  return store.applyState(value)||store.epoch===value.epoch
 }
 // A reconnect or a newly observed epoch may need a fresh read rather than
 // an older in-flight fallback request. Superseded reads cannot mutate state.
 function readState(force=false,hint=null,quiet=false){
  const s=session;if(!s)return Promise.resolve(null)
  if(s.read&&!force){if(!quiet)s.read.quiet=false;return s.read.promise}
  s.read?.abort.abort()
  const read={abort:new AbortController(),hint,promise:null,quiet},epoch=store.epoch;s.read=read;s.latestRead=read
  read.promise=(async()=>{
   try{
    const value=await request('/state','GET',undefined,read.abort.signal)
    if(session===s&&s.read===read&&accept(value,epoch))return value
    return null
   }catch(e){if(session===s&&s.read===read&&!read.abort.signal.aborted&&!read.quiet)store.error=e.message;return null}
   finally{if(s.read===read)s.read=null}
  })()
  return read.promise
 }
 function refresh(){return readState()}
 function refreshDiagnostics(){return readState(false,null,true)}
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
 function attach(){if(session)return;const s={abort:new AbortController(),tail:Promise.resolve(),read:null,latestRead:null,timer:null};session=s;if(transport==='disconnected')startFallback(s)}
 function connected(){const reconnect=transport==='disconnected';transport='connected';if(session){stopFallback(session);if(reconnect)readState(true)}}
 function disconnected(){transport='disconnected';if(session)startFallback(session)}
 function command(action,data={}){
  const s=session
  if(!s){store.error='Native 播放连接尚未初始化，请重新进入播放模式';return Promise.resolve(null)}
  const queuedEpoch=store.epoch
  const run=async()=>{
   if(session!==s)return null
   if(!store.epoch){await refresh();if(session===s&&s.read)await s.read.promise}
   if(session!==s)return null
   const epoch=store.epoch
   if(!epoch){store.error=store.error||'无法同步 Native 播放会话，请重试';return null}
   if(queuedEpoch!==null&&queuedEpoch!==epoch){store.error='Native 播放会话已变化，请重试';return null}
   try{
    const value=await request('/command','POST',{action,...data,epoch},s.abort.signal)
    if(session!==s)return null
    if(!accept(value,epoch)){store.error='Native 播放会话已变化，请重试';return null}
    return value
   }catch(e){if(session!==s||s.abort.signal.aborted)return null;await refresh();if(session===s)store.error=e.message;return null}
  }
  const task=s.tail.then(run);s.tail=task;return task
 }
 return {attach,detach,refresh,refreshDiagnostics,synchronize,command,connected,disconnected,seed(value){return accept(value)},state(value){
  if(!session||!value?.epoch)return
  if(store.epoch&&value.epoch!==store.epoch){if(!store.hasRetiredEpoch(value.epoch)&&session.read?.hint!==value.epoch)readState(true,value.epoch);return}
  accept(value)
 },position(value){if(session)store.applyPosition(value)}}
}
