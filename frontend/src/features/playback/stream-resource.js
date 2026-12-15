import {api} from '../../core/http/api.js'
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms))
// Online playback and downloads share the server preparation protocol.
export async function prepareStream(trackId,quality,{signal,active=()=>true,onProgress=()=>{}}={}){
  const current=()=>{if(signal?.aborted)throw new DOMException('已取消','AbortError');return active()}
  if(!current())return null
  let data
  try{data=await api('/stream/prepare','POST',{track_id:trackId,quality},signal)}catch(e){if(e.status===404&&!e.code)e.code='resource_unavailable';throw e}
  while(current()&&['queued','running'].includes(data.state)){
    onProgress(data.state==='queued'?'等待转码…':'正在转码…');await delay(700)
    if(!current())return null
    data=await api('/stream/status/'+data.key+'?lease=1','GET',undefined,signal)
  }
  if(!current())return null
  if(data.state!=='ready')throw new Error(data.error||'音频准备失败')
  return data
}
