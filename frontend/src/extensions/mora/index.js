const component=()=>import('./MoraDialog.vue')
export default {
  id:'mora',
  actions:['album.actions','folder.actions'].map(mount=>({
    id:mount, mount, label:'mora 标准标签检查', component, dialogClass:'scan-report-dialog'
  }))
}
