import declaration from '../../../../backend/extensions/mora_tag_validator/extension.json' with {type:'json'}
export const {id:ID,name:NAME}=declaration
import {Mount} from '../extension-contracts.js'
import {FLAC_VALIDATION_MOUNT} from '../shared/flac-contracts.js'
const component=()=>import('./MoraDialog.vue')
export default {
  actions:[...[Mount.ALBUM_ACTIONS,Mount.FOLDER_ACTIONS].map(mount=>({
    id:mount, mount, label:'mora 标签检查', component, dialogClass:'scan-report-dialog'
  })),{id:'structure-validation',mount:FLAC_VALIDATION_MOUNT,label:'Structure Validation',
    component:()=>import('./StructureValidation.vue'),dialogClass:'fm-tool-dialog',descriptionKey:'rel'}]
}
