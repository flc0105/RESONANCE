export default {
  id:'organizer',name:'Album Organizer',
  actions:[
    {id:'qobuz.settings',mount:'extension.settings',label:'Qobuz 设置',component:()=>import('./QobuzMetadataSettings.vue'),ownsDialog:true},
    {id:'folder.actions',mount:'folder.actions',label:'整理目录',component:()=>import('./OrganizerDialog.vue'),dialogClass:'organizer-dialog',customFooter:true},
    {id:'album.actions',mount:'album.actions',label:'获取在线元数据',component:()=>import('./MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true},
    ...['description','release_date','copyright','genre','composer','lyricist','track_genre'].map(field=>({id:`album.meta.${field}`,mount:`album.meta.${field}`,label:'获取在线元数据',component:()=>import('./MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true}))
  ]
}
