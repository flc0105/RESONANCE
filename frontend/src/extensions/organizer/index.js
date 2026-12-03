export default {
  id:'organizer',name:'Album Organizer',
  actions:[
    {id:'folder.actions',mount:'folder.actions',label:'整理目录',component:()=>import('./OrganizerDialog.vue'),dialogClass:'organizer-dialog',customFooter:true},
    {id:'album.actions',mount:'album.actions',label:'获取在线元数据',component:()=>import('./MetadataPanel.vue'),dialogClass:'organizer-dialog',customFooter:true}
  ]
}
