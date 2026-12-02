import {inject,provide,shallowRef,watch} from 'vue'
import {api} from '../api.js'
import {registeredActions} from './registry.js'

const extensionHost=Symbol('extensionHost')

// One host per application mount; its requests and dialogs belong to the online session.
export function provideExtensions(enabled){
  const available=shallowRef([]),active=shallowRef(null)
  function close(){active.value=null}
  function actions(mount){return registeredActions(available.value,mount)}
  async function open(action,context){
    const registered=enabled()&&actions(action.mount).find(item=>item.key===action.key)
    if(!registered)return
    const request={action:registered,context,component:null,error:''}
    active.value=request
    try{
      const module=await registered.component()
      if(active.value===request)active.value={...request,component:module.default}
    }catch(e){
      if(active.value===request)active.value={...request,error:e.message||'无法打开扩展'}
    }
  }
  watch(enabled,(allowed,_,onCleanup)=>{
    available.value=[];close()
    if(!allowed)return
    const controller=new AbortController()
    onCleanup(()=>{controller.abort();available.value=[];close()})
    api('/extensions','GET',undefined,controller.signal).then(ids=>{
      if(!controller.signal.aborted)available.value=Array.isArray(ids)?ids:[]
    }).catch(e=>{if(!controller.signal.aborted)console.warn('Extensions unavailable:',e.message)})
  },{immediate:true,flush:'sync'})
  const host={active,actions,open,close}
  provide(extensionHost,host)
  return host
}

export function useExtensions(){return inject(extensionHost)}
