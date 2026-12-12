import {Mount} from '../../extension-contracts.js'
import {FLAC_VALIDATION_MOUNT} from '../shared/flac-contracts.js'
const name='mora 标准标签检查'
const component=()=>import('./MoraDialog.vue')
export default {
  id:'mora',order:20,
  name,
  actions:[...[Mount.ALBUM_ACTIONS,Mount.FOLDER_ACTIONS].map(mount=>({
    id:mount, mount, label:name, component, dialogClass:'scan-report-dialog'
  })),{id:'structure-validation',mount:FLAC_VALIDATION_MOUNT,label:'Structure Validation',
    component:()=>import('./StructureValidation.vue'),dialogClass:'fm-tool-dialog',descriptionKey:'rel'}]
}
