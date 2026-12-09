export default {
  id:'metadata-manager',name:'Metadata Manager',
  pages:[{id:'batch',label:'批量元数据补全',navigation:true,component:()=>import('./MetadataBatchPage.vue')}],
  actions:[
    {id:'settings',mount:'extension.settings',label:'Metadata Manager 设置',component:()=>import('./MetadataSettings.vue'),ownsDialog:true},
    {id:'album.meta.identifiers',mount:'album.meta.identifiers',label:'平台商品关联',component:()=>import('../shared/catalog/MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true},
    ...['description','release_date','copyright','genre','record_label','release_type','composer','lyricist','arranger','producer','track_release_date','track_genre','track_copyright','isrc'].map(field=>({id:`album.meta.${field}`,mount:`album.meta.${field}`,label:'获取在线元数据',component:()=>import('../shared/catalog/MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true}))
  ]
}
