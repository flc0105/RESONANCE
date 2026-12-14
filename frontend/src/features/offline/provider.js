import {get,list} from './storage.js'
import {eligible} from './state.js'
function authorize(){if(!eligible())throw new Error('请先登录音乐库')}
export function localTrack(meta){
  const specs=Object.fromEntries(['codec','bits','rate','channels','bitrate','duration','size'].filter(k=>meta.stream[k]!=null).map(k=>[k,meta.stream[k]]))
  return {...meta.track,...specs,lossless:meta.stream.lossless??null,available:1,cover:meta.track.cover?meta.id:null,download_quality:meta.quality}
}
export async function localTracks(){authorize();return (await list()).map(localTrack)}
export async function localDetails(id){authorize();const meta=await get('tracks',id);if(!meta)throw new Error('本地曲目不存在');return localTrack(meta)}
export async function localLyrics(id){authorize();return await get('lyrics',id)||{lines:[]}}
export async function localCover(id){authorize();return id?await get('covers',id):null}
export async function localResource(id){
  authorize();const [meta,blob,cover]=await Promise.all([get('tracks',id),get('audio',id),localCover(id)])
  if(!meta||!(blob instanceof Blob)||!blob.size||blob.size!==meta.stream.size)throw new Error('本地音频缺失或不完整，请重新下载')
  const url=URL.createObjectURL(blob);let artworkUrl
  try{if(cover)artworkUrl=URL.createObjectURL(cover);return {state:'ready',track_id:id,quality:meta.quality,mode:'local',reason:'Offline Download',source:meta.track,stream:meta.stream,url,artworkUrl}}
  catch(e){URL.revokeObjectURL(url);throw e}
}
export function releaseLocal(resource){if(resource?.mode==='local'){URL.revokeObjectURL(resource.url);if(resource.artworkUrl)URL.revokeObjectURL(resource.artworkUrl)}}
