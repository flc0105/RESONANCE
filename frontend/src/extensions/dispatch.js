import {api} from '../core/http/api.js'

// Only the envelope is shared; action results retain their own schema.
export async function dispatch(extension,action,params={},signal){
  const result=await api('/extensions/dispatch','POST',{extension,action,params},signal,{headers:{'X-Resonance-Extension':extension,'X-Resonance-Action':action}})
  if(result?.ok!==true)throw new Error(result?.error||'扩展请求失败')
  return result.data
}
