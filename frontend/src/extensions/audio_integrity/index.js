import declaration from '../../../../backend/extensions/audio_integrity/extension.json' with {type:'json'}
export const {id:ID,name:NAME}=declaration
import {Mount} from '../extension-contracts.js'
const component=()=>import('./IntegrityDialog.vue')
export default {
  actions:[Mount.ALBUM_ACTIONS,Mount.FOLDER_ACTIONS].map(mount=>({
    id:mount, mount, label:'音频完整性检查', component, dialogClass:'scan-report-dialog'
  }))
}
