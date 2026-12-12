import {Mount} from '../../extension-contracts.js'
export default {
  id:'apple-artist-artwork',order:30,
  name:'Apple Music Artist Artwork',
  actions:[{id:'avatar',mount:Mount.ARTIST_ACTIONS,label:'从 Apple Music 获取头像',dialogClass:'apple-artwork-dialog',customFooter:true,component:()=>import('./AppleArtworkDialog.vue')}]
}
