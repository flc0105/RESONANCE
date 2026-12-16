import declaration from '../../../../backend/extensions/flac_manager/extension.json' with {type:'json'}
export const {id:ID,name:NAME}=declaration
import {Mount} from '../extension-contracts.js'
const label='编辑 FLAC 元数据'
const nonempty=value=>typeof value==='string'&&value.length>0
export default {
  actions:[
    {id:'album',mount:Mount.ALBUM_ACTIONS,pageContext:c=>({scope:'album',album:c.albumId})},
    {id:'track',mount:Mount.TRACK_ACTIONS,when:c=>c?.track?.codec==='FLAC'&&c.track.available!==0,pageContext:c=>({scope:'track',id:c.trackId})},
    {id:'folder',mount:Mount.FOLDER_ACTIONS,pageContext:c=>({scope:'folder',library_id:c.library_id,folder:c.path})}
  ].map(action=>({...action,label,icon:'file-audio',placement:'primary',page:'manager'})),
  pages:[{id:'manager',label:'管理 FLAC',path:'/flac-manager',layout:'full',shellClass:'flac-manager-active',
    context(source){
      if(!source)return null
      if(source.scope==='track'&&nonempty(source.id))return {scope:'track',id:source.id}
      if(source.scope==='album'&&nonempty(source.album))return {scope:'album',album:source.album}
      if(source.scope==='folder'&&nonempty(source.library_id)&&typeof source.folder==='string')return {scope:'folder',library_id:source.library_id,folder:source.folder}
      return null
    },component:()=>import('./FlacManagerView.vue')}]
}
