import declaration from '../../../../backend/extensions/netease_lyrics/extension.json' with {type:'json'}
export const {id:ID,name:NAME}=declaration
import {Mount} from '../../extension-contracts.js'
export default {
  actions:[{id:'search',mount:Mount.LYRICS_ACTIONS,label:'在线搜索',accessibleLabel:'在线搜索歌词',icon:'globe',ownsDialog:true,
    component:()=>import('./OnlineLyricsDialog.vue')}]
}
