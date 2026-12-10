import {Mount} from '../../extension-contracts.js'
import {albumFields,trackFields} from '../../metadata-fields.js'
import {loadSources,acquireBatch,BATCH_CONFIRM_MOUNT} from './editor-actions.js'

export default {
  id:'metadata-manager',name:'Metadata Manager',
  pages:[{id:'batch',label:'批量元数据补全',navigation:true,component:()=>import('./MetadataBatchPage.vue')}],
  actions:[
    {id:Mount.ALBUM_META_SOURCES,mount:Mount.ALBUM_META_SOURCES,execute:loadSources},
    {id:Mount.ALBUM_META_BATCH,mount:Mount.ALBUM_META_BATCH,execute:acquireBatch},
    {id:'batch.confirm',mount:BATCH_CONFIRM_MOUNT,label:'ISRC 不一致',component:()=>import('./BatchConfirm.vue'),ownsDialog:true},
    {id:'settings',mount:Mount.EXTENSION_SETTINGS,label:'Metadata Manager 设置',component:()=>import('./MetadataSettings.vue'),ownsDialog:true},
    {id:Mount.ALBUM_META_IDENTIFIERS,mount:Mount.ALBUM_META_IDENTIFIERS,label:'平台商品关联',component:()=>import('../shared/catalog/MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true},
    ...[...albumFields,...trackFields].map(field=>({id:field.mount,mount:field.mount,label:'获取在线元数据',component:()=>import('../shared/catalog/MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true}))
  ]
}
