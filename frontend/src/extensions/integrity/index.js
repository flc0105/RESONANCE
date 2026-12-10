import {Mount} from '../../extension-contracts.js'
const name='音频完整性检查'
const component=()=>import('./IntegrityDialog.vue')
export default {
  id:'integrity',
  name,
  actions:[Mount.ALBUM_ACTIONS,Mount.FOLDER_ACTIONS].map(mount=>({
    id:mount, mount, label:name, component, dialogClass:'scan-report-dialog'
  }))
}
