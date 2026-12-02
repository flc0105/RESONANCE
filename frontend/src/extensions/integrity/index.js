const component=()=>import('./IntegrityDialog.vue')
export default {
  id:'integrity',
  actions:['album.actions','folder.actions'].map(mount=>({
    id:mount, mount, label:'音频完整性检查', component, dialogClass:'scan-report-dialog'
  }))
}
