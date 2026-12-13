import {inject,provide,shallowRef,watch} from 'vue'
import {api} from '../core/http/api.js'
import {dispatch} from './dispatch.js'
import {registeredActions,registeredPages,pageContext,extensionLoadError} from './registry.js'

const extensionHost=Symbol('extensionHost')

// One host per application mount; its requests and dialogs belong to the online session.
export function provideExtensions(enabled,router){
  const available=shallowRef([]),active=shallowRef(null),status=shallowRef('idle')
  const management=shallowRef(null),managing=shallowRef(false),managementError=shallowRef('')
  let session=null
  function close(){const previous=active.value;active.value=null;previous?.onDismiss?.()}
  function updateAvailable(ids){
    ids=ids.filter(id=>!extensionLoadError(id))
    if(active.value&&!ids.includes(active.value.action.extensionId))close()
    if(ids.length!==available.value.length||ids.some((id,i)=>id!==available.value[i]))available.value=ids
    status.value='ready'
  }
  async function manage(id,desired){
    const controller=session
    if(!controller||controller.signal.aborted||managing.value)return
    managing.value=true;managementError.value=''
    try{
      const items=await (id===undefined?api('/extensions/manage','GET',undefined,controller.signal):
        api('/extensions/manage/'+encodeURIComponent(id),'PUT',{enabled:desired},controller.signal))
      if(controller.signal.aborted)return
      management.value=items
      updateAvailable(items.filter(item=>item.state==='enabled').map(item=>item.id))
    }catch(e){
      if(!controller.signal.aborted){
        managementError.value=e.message||'无法更新插件状态'
        // A cleanup failure can occur after the persisted disable took effect.
        if(id!==undefined)try{
          const items=await api('/extensions/manage','GET',undefined,controller.signal)
          if(!controller.signal.aborted){management.value=items;updateAvailable(items.filter(item=>item.state==='enabled').map(item=>item.id))}
        }catch{}
      }
    }
    finally{if(!controller.signal.aborted)managing.value=false}
  }
  function actions(mount,context){return registeredActions(available.value,mount,context)}
  function pages(){return registeredPages(available.value)}
  function location(action,context){
    const registered=enabled()&&actions(action.mount,context).find(item=>item.key===action.key)
    if(!registered?.page)return null
    const page=pages().find(p=>p.extensionId===registered.extensionId&&p.id===registered.page)
    const query=page&&pageContext(page,registered.pageContext?registered.pageContext(context):context)
    return query?{path:page.path,query}:null
  }
  async function open(action,context,onResult,onDismiss){
    const registered=enabled()&&actions(action.mount,context).find(item=>item.key===action.key)
    if(!registered){onDismiss?.();return}
    if(registered.page){
      const target=location(registered,context)
      if(!target)return
      close()
      return router.push(target)
    }
    close()
    const token=Symbol('extension-dialog')
    const request={action:registered,context,component:null,error:'',token,onResult,onDismiss,
      dismiss:()=>{if(active.value?.token===token)close()},
      acceptResult:data=>{if(active.value?.token!==token)return;active.value=null;onResult?.(data)}}
    active.value=request
    await load(request)
  }
  async function load(request){
    const registered=request.action
    try{
      const module=await registered.component()
      if(active.value===request)active.value={...request,component:module.default}
    }catch(e){
      if(active.value===request)active.value={...request,error:e.message||'无法打开扩展'}
    }
  }
  function retry(){
    if(!active.value)return
    const request={...active.value,error:'',component:null}
    active.value=request
    return load(request)
  }
  async function invoke(action,context,signal){
    const registered=enabled()&&actions(action.mount).find(item=>item.key===action.key)
    if(!registered?.execute||signal?.aborted)return
    const owner=session
    const stillAvailable=()=>session===owner&&enabled()&&!signal?.aborted&&available.value.includes(registered.extensionId)
    const call=(name,params)=>dispatch(registered.extensionId,name,params,signal)
    const request=(mount,dialogContext)=>new Promise(resolve=>{
      const dialog=stillAvailable()&&actions(mount).find(a=>a.extensionId===registered.extensionId&&a.component)
      if(!dialog){resolve();return}
      const finish=value=>{signal?.removeEventListener('abort',abort);resolve(value)}
      const abort=()=>{if(active.value?.context===dialogContext)close();else finish()}
      signal?.addEventListener('abort',abort,{once:true})
      open(dialog,dialogContext,finish,()=>finish())
    })
    const result=await registered.execute(context,{call,request})
    return stillAvailable()?result:undefined
  }
  watch(enabled,(allowed,_,onCleanup)=>{
    available.value=[];close();status.value=allowed?'loading':'idle'
    if(!allowed)return
    const controller=new AbortController();session=controller
    onCleanup(()=>{
      controller.abort();session=null;available.value=[];close();status.value='idle'
      management.value=null;managing.value=false;managementError.value=''
    })
    api('/extensions','GET',undefined,controller.signal).then(ids=>{
      if(!controller.signal.aborted&&!management.value)updateAvailable(Array.isArray(ids)?ids:[])
    }).catch(e=>{if(!controller.signal.aborted&&!management.value){status.value='error';console.warn('Extensions unavailable:',e.message)}})
  },{immediate:true,flush:'sync'})
  const host={active,status,isAvailable:id=>available.value.includes(id),actions,pages,location,open,close,retry,invoke,management,managing,managementError,manage}
  provide(extensionHost,host)
  return host
}

export function useExtensions(){return inject(extensionHost)}
