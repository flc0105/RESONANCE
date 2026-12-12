import declaration from '../../../../backend/extensions/album_organizer/extension.json' with {type:'json'}
export const {id:ID,name:NAME}=declaration
import {Mount} from '../../extension-contracts.js'
export default {
  actions:[{id:Mount.FOLDER_ACTIONS,mount:Mount.FOLDER_ACTIONS,label:'整理目录',component:()=>import('./OrganizerDialog.vue'),dialogClass:'organizer-dialog',customFooter:true}]
}
