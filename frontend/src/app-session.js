import {ref,onMounted,onUnmounted} from 'vue'
import {api} from './api'
import {clearFolder} from './session-state'
import {libraryPositions} from './library-position.js'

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
  let poll
  async function accept(status){
    if(signal.aborted)return
    auth.value=Boolean(status.authenticated);mustChange.value=Boolean(status.must_change_password)
    const allowed=auth.value&&!mustChange.value
    onAccess?.(allowed)
    if(allowed){await Promise.all([l.refresh(signal),p.loadStreamingSettings()]);if(!signal.aborted&&auth.value&&!mustChange.value)p.restoreSession()}
    else ctx.clearLibrarySession()
  }
  return {
    accept,bootstrap:async()=>accept(await api('/session')),
    expire(){onAccess?.(false)},
    mount(){window.addEventListener('auth-expired',expire);window.addEventListener('keydown',onKey);poll=setInterval(()=>{if(auth.value&&!mustChange.value)l.poll(signal).catch(e=>{if(!signal.aborted)l.fail(e)})},2000)},
    dispose(){clearInterval(poll);window.removeEventListener('auth-expired',expire);window.removeEventListener('keydown',onKey)}
  }
}
