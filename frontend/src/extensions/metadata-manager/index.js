import {albumFields,trackFields} from '../../metadata-fields.js'
import {loadSources,acquireBatch} from './editor-actions.js'

export default {
  id:'metadata-manager',name:'Metadata Manager',
  pages:[{id:'batch',label:'批量元数据补全',navigation:true,component:()=>import('./MetadataBatchPage.vue')}],
  actions:[
    {id:'album.meta.sources',mount:'album.meta.sources',execute:loadSources},
    {id:'album.meta.batch',mount:'album.meta.batch',execute:acquireBatch},
    {id:'batch.confirm',mount:'metadata-manager.batch.confirm',label:'ISRC 不一致',component:()=>import('./BatchConfirm.vue'),ownsDialog:true},
    {id:'settings',mount:'extension.settings',label:'Metadata Manager 设置',component:()=>import('./MetadataSettings.vue'),ownsDialog:true},
    {id:'album.meta.identifiers',mount:'album.meta.identifiers',label:'平台商品关联',component:()=>import('../shared/catalog/MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true},
    ...[...albumFields.map(f=>f.key),...trackFields.map(f=>f.action)].map(field=>({id:`album.meta.${field}`,mount:`album.meta.${field}`,label:'获取在线元数据',component:()=>import('../shared/catalog/MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true}))
  ]
}
