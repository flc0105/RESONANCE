import {ref,onMounted,onUnmounted} from 'vue'
import {api} from '../../core/http/api'
import {clearFolder} from './session-state'
import {libraryPositions} from '../../features/library/library-position.js'

// Shared authentication form and lifecycle. A session strategy supplies startup and observers.
export function useAppSession({p,l,storage,onKey},createSession=createOnlineSession){
  const ready=ref(false),auth=ref(false),mustChange=ref(false),username=ref('admin'),password=ref(''),newPassword=ref(''),confirmation=ref(''),busy=ref(false),error=ref('')
  const lifecycle=new AbortController()
  const ctx={p,l,storage,onKey,auth,mustChange,error,signal:lifecycle.signal,expire,clearLibrarySession}
  const session=createSession(ctx)
  function clearLibrarySession(){p.clearSession();clearFolder(storage);libraryPositions.clear()}
  async function bootstrap(){try{await session.bootstrap()}catch(e){error.value=e.message}finally{ready.value=true}}
  async function login(){if(busy.value)return;error.value='';busy.value=true;try{const status=await api('/login','POST',{username:username.value,password:password.value});password.value='';await session.accept(status)}catch(e){error.value=e.message}finally{busy.value=false}}
  async function changePassword(){if(busy.value)return;error.value='';if(newPassword.value!==confirmation.value){error.value='两次输入的新密码不一致';return}busy.value=true;try{const status=await api('/password','POST',{current_password:password.value,new_password:newPassword.value});password.value='';newPassword.value='';confirmation.value='';await session.accept(status)}catch(e){error.value=e.message}finally{busy.value=false}}
  function expire(){session.expire?.();auth.value=false;mustChange.value=false;password.value='';newPassword.value='';confirmation.value='';clearLibrarySession();l.dialog=null}
  async function logout(){try{await api('/logout','POST',{});expire()}catch(e){error.value=e.message}}
  onMounted(()=>{bootstrap();session.mount()})
  onUnmounted(()=>{lifecycle.abort();session.dispose();p.disposeMode()})
  return {ready,auth,mustChange,username,password,newPassword,confirmation,busy,error,login,changePassword,logout}
}

export function createOnlineSession(ctx,onAccess){
  const {p,l,auth,mustChange,signal,expire,onKey}=ctx
  let active=null
  function stop(){
    if(!active)return
    active.controller.abort();active.source?.close();clearTimeout(active.retry);active=null
  }
  function connect(current){
    if(active!==current||signal.aborted)return
    const source=new EventSource('/api/events');current.source=source
    const valid=()=>active===current&&current.source===source&&!signal.aborted
    source.onopen=()=>{if(valid())current.delay=1000}
    source.addEventListener('snapshot',event=>{
      if(!valid())return
      const data=JSON.parse(event.data);l.scan=data['scan.state'];p.acceptNativeState?.(data['native.state']);p.acceptNativePosition?.(data['native.position']);sync(current)
    })
    source.addEventListener('native.state',event=>{if(valid())p.acceptNativeState?.(JSON.parse(event.data))})
    source.addEventListener('native.position',event=>{if(valid())p.acceptNativePosition?.(JSON.parse(event.data))})
    source.addEventListener('native.listening',event=>{if(valid()){const value=JSON.parse(event.data);l.counts[value.id]=Math.max(l.counts[value.id]||0,value.count);l.listeningRevision++}})
    source.addEventListener('scan.state',event=>{if(valid())l.scan=JSON.parse(event.data)})
    source.addEventListener('library.changed',event=>{
      if(!valid())return
      const scan=JSON.parse(event.data);l.notify('扫描结束：'+scan.processed+' 个文件');sync(current)
    })
    source.addEventListener('collection.changed',()=>{if(valid())sync(current)})
    source.onerror=()=>{
      if(!valid())return
      source.close();current.source=null;p.nativeDisconnected?.()
      // Reconnect only after a transport failure, never query scan status.
      const delay=current.delay;current.delay=Math.min(delay*2,30000)
      current.retry=setTimeout(async()=>{
        if(active!==current||signal.aborted)return
        try{
          const status=await api('/session','GET',undefined,current.controller.signal)
          if(active!==current||signal.aborted)return
          if(!status.authenticated||status.must_change_password){expire();return}
        }catch(e){if(active!==current||signal.aborted)return}
        connect(current)
      },delay)
    }
  }
  function sync(current){
    current.dirty=true
    if(current.refreshing)return current.refreshing
    current.refreshing=(async()=>{
      while(current.dirty&&active===current&&!signal.aborted){
        current.dirty=false
        try{await l.refresh(current.controller.signal)}catch(e){if(active===current&&!signal.aborted)l.fail(e)}
      }
    })().finally(()=>{current.refreshing=null})
    return current.refreshing
  }
  async function accept(status){
    if(signal.aborted)return
    stop()
    auth.value=Boolean(status.authenticated);mustChange.value=Boolean(status.must_change_password)
    const allowed=auth.value&&!mustChange.value
    onAccess?.(allowed)
    if(allowed){
      const current={controller:new AbortController(),source:null,retry:null,delay:1000,dirty:false,refreshing:null};active=current
      // Initial REST load keeps the library usable even if event connections are full.
      const loaded=sync(current);connect(current)
      await Promise.all([loaded,p.loadStreamingSettings()]);if(active===current&&!signal.aborted&&auth.value&&!mustChange.value)p.restoreSession()
    }else ctx.clearLibrarySession()
  }
  return {
    accept,bootstrap:async()=>accept(await api('/session')),
    expire(){stop();l.scan={running:false};onAccess?.(false)},
    mount(){window.addEventListener('auth-expired',expire);window.addEventListener('keydown',onKey)},
    dispose(){stop();window.removeEventListener('auth-expired',expire);window.removeEventListener('keydown',onKey)}
  }
}
