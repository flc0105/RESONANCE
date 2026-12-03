export default {
  id:'organizer',name:'Album Organizer',
  actions:[{id:'folder.actions',mount:'folder.actions',label:'整理目录',component:()=>import('./OrganizerDialog.vue'),dialogClass:'organizer-dialog',customFooter:true}]
}
