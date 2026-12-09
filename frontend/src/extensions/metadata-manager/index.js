import {albumFields,trackFields} from '../shared/catalog/fields.js'

export default {
  id:'metadata-manager',name:'Metadata Manager',
  pages:[{id:'batch',label:'批量元数据补全',navigation:true,component:()=>import('./MetadataBatchPage.vue')}],
  actions:[
    {id:'settings',mount:'extension.settings',label:'Metadata Manager 设置',component:()=>import('./MetadataSettings.vue'),ownsDialog:true},
    {id:'album.meta.identifiers',mount:'album.meta.identifiers',label:'平台商品关联',component:()=>import('../shared/catalog/MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true},
    ...[...albumFields.map(f=>f.key),...trackFields.map(f=>f.action)].map(field=>({id:`album.meta.${field}`,mount:`album.meta.${field}`,label:'获取在线元数据',component:()=>import('../shared/catalog/MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true}))
  ]
}
