import declaration from '../../../../backend/extensions/duplicate_audio_finder/extension.json' with {type:'json'}
import {Mount} from '../extension-contracts.js'
export const {id:ID,name:NAME}=declaration
export function scanContext(source){
  if(typeof source?.albumId==='string'&&source.albumId)return {albumId:source.albumId}
  if(typeof source?.library_id==='string'&&source.library_id&&typeof source.path==='string')return {library_id:source.library_id,path:source.path}
  return {}
}
export default {
  pages:[{id:'scan',label:NAME,navigation:true,context:scanContext,component:()=>import('./DuplicatePage.vue')}],
  actions:[Mount.ALBUM_ACTIONS,Mount.FOLDER_ACTIONS].map(mount=>({id:mount,mount,label:'重复音源检查',page:'scan',pageContext:scanContext}))
}
