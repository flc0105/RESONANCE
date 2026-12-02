const name='mora 标准标签检查'
const component=()=>import('./MoraDialog.vue')
export default {
  id:'mora',
  name,
  actions:['album.actions','folder.actions'].map(mount=>({
    id:mount, mount, label:name, component, dialogClass:'scan-report-dialog'
  }))
}
