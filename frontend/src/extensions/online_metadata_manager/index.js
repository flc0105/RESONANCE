import declaration from '../../../../backend/extensions/online_metadata_manager/extension.json' with {type:'json'}
export const {id:ID,name:NAME}=declaration
import {Mount} from '../extension-contracts.js'
import {albumFields,trackFields} from '../../features/metadata/metadata-fields.js'
import {loadSources,acquireBatch,BATCH_CONFIRM_MOUNT} from './editor-actions.js'

export default {
  pages:[{id:'batch',label:'批量元数据补全',navigation:true,component:()=>import('./MetadataBatchPage.vue')}],
  actions:[
    {id:Mount.ALBUM_META_SOURCES,mount:Mount.ALBUM_META_SOURCES,execute:loadSources},
    {id:Mount.ALBUM_META_BATCH,mount:Mount.ALBUM_META_BATCH,execute:acquireBatch},
    {id:'batch.confirm',mount:BATCH_CONFIRM_MOUNT,label:'ISRC 不一致',component:()=>import('./BatchConfirm.vue'),ownsDialog:true},
    {id:'settings',mount:Mount.EXTENSION_SETTINGS,label:`${NAME} 设置`,component:()=>import('./MetadataSettings.vue'),ownsDialog:true},
    {id:Mount.ALBUM_META_IDENTIFIERS,mount:Mount.ALBUM_META_IDENTIFIERS,label:'平台商品关联',component:()=>import('./AssociationPanel.vue'),ownsDialog:true,dialogClass:'organizer-dialog'},
    ...[...albumFields,...trackFields].map(field=>({id:field.mount,mount:field.mount,label:'获取在线元数据',component:()=>import('./MetadataFieldPanel.vue'),dialogClass:'organizer-dialog',customFooter:true}))
  ]
}
