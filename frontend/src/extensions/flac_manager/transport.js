import {dispatch} from '../dispatch.js'
import {ID} from './index.js'
export const call=(action,params={},signal)=>dispatch(ID,action,params,signal)
export function imageBlob(data){
  const binary=atob(data.base64),bytes=new Uint8Array(binary.length)
  for(let i=0;i<binary.length;i++)bytes[i]=binary.charCodeAt(i)
  const safe=['image/jpeg','image/png','image/gif','image/webp'].includes(data.mime)
  return new Blob([bytes],{type:safe?data.mime:'application/octet-stream'})
}
