export default {
  id:'apple-artist-artwork',
  name:'Apple Music Artist Artwork',
  actions:[{id:'avatar',mount:'artist.actions',label:'从 Apple Music 获取头像',dialogClass:'apple-artwork-dialog',component:()=>import('./AppleArtworkDialog.vue')}]
}
