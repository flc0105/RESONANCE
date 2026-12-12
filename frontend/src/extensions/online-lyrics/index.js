import {Mount} from '../../extension-contracts.js'
export const ID='online-lyrics'
export default {
  id:ID,order:70,
  name:'Online Lyrics',
  actions:[{id:'search',mount:Mount.LYRICS_ACTIONS,label:'在线搜索',accessibleLabel:'在线搜索歌词',icon:'globe',ownsDialog:true,
    component:()=>import('./OnlineLyricsDialog.vue')}]
}
