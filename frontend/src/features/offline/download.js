import {api} from '../../core/http/api.js'
import {prepareStream} from '../playback/stream-resource.js'
import {save} from './storage.js'
export async function fetchBlob(url,signal,expected,progress,kind='audio'){
  const res=await fetch(url,{credentials:'same-origin',cache:'no-store',signal})
  if(res.status===401)window.dispatchEvent(new Event('auth-expired'))
  if(res.status!==200){const e=new Error('HTTP '+res.status);e.status=res.status;throw e}
  const type=res.headers.get('Content-Type')||''
  if(!type.startsWith(kind+'/'))throw new Error('资源类型不正确：'+type)
  const length=Number(res.headers.get('Content-Length'))||0
  if(expected>0&&length>0&&expected!==length)throw new Error('音频大小已变化，请重新下载')
  // Let the browser assemble a Blob; only count streamed bytes in JavaScript.
  let blob
  if(progress&&res.body?.pipeThrough&&typeof TransformStream==='function'){
    let bytes=0;const stream=res.body.pipeThrough(new TransformStream({transform(chunk,controller){bytes+=chunk.byteLength;progress(bytes,length||expected||0);controller.enqueue(chunk)}}))
    blob=await new Response(stream,{headers:{'Content-Type':type}}).blob()
  }else{blob=await res.blob();progress?.(blob.size,length||expected||blob.size)}
  if(!blob.size||(length&&blob.size!==length)||(expected>0&&blob.size!==expected))throw new Error('资源下载不完整')
  return blob
}
const check=signal=>{if(signal.aborted)throw new DOMException('已取消','AbortError')}
export async function download(id,quality,signal,progress){
  const t=await api('/tracks/'+encodeURIComponent(id),'GET',undefined,signal);check(signal)
  const r=await prepareStream(id,quality,{signal,onProgress:progress});check(signal)
  const audio=await fetchBlob(r.url,signal,r.stream?.size,(n,total)=>progress(total?`${Math.floor(n/total*100)}%`:`${n} bytes`));check(signal)
  progress('正在保存歌词和封面…')
  const lyrics=await api('/lyrics/'+encodeURIComponent(id),'GET',undefined,signal);check(signal)
  let cover=null
  if(t.cover){try{cover=await fetchBlob('/api/artwork/'+encodeURIComponent(t.cover),signal,0,null,'image')}catch(e){if(e.status!==404)throw e}}check(signal)
  progress('正在写入本地存储…')
  await save({id,track:t,stream:{...r.stream,size:audio.size},quality,bytes:audio.size+(cover?.size||0),downloaded:Date.now()},audio,cover,lyrics,signal)
}
