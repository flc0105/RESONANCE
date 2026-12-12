import declaration from '../../../../backend/extensions/apple_artist_artwork/extension.json' with {type:'json'}
export const {id:ID,name:NAME}=declaration
import {Mount} from '../../extension-contracts.js'
export default {
  actions:[{id:'avatar',mount:Mount.ARTIST_ACTIONS,label:'从 Apple Music 获取头像',dialogClass:'apple-artwork-dialog',customFooter:true,component:()=>import('./AppleArtworkDialog.vue')}]
}
