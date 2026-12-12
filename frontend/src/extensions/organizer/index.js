import {Mount} from '../../extension-contracts.js'
export default {
  id:'organizer',order:50,name:'Album Organizer',
  actions:[{id:Mount.FOLDER_ACTIONS,mount:Mount.FOLDER_ACTIONS,label:'整理目录',component:()=>import('./OrganizerDialog.vue'),dialogClass:'organizer-dialog',customFooter:true}]
}
