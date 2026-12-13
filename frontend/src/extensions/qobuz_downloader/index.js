import declaration from '../../../../backend/extensions/qobuz_downloader/extension.json' with {type:'json'}
import {Mount} from '../extension-contracts.js'
export const {id:ID,name:NAME}=declaration
export default {
  actions:[{id:'settings',mount:Mount.EXTENSION_SETTINGS,label:`${NAME} 设置`,component:()=>import('./ConnectionSettings.vue'),ownsDialog:true}],
  pages:[{id:'download',label:NAME,navigation:true,component:()=>import('./QobuzPage.vue')}]
}
