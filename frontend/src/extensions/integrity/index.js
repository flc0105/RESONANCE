const name='音频完整性检查'
const component=()=>import('./IntegrityDialog.vue')
export default {
  id:'integrity',
  name,
  actions:['album.actions','folder.actions'].map(mount=>({
    id:mount, mount, label:name, component, dialogClass:'scan-report-dialog'
  }))
}
