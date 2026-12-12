import declaration from '../../../../backend/extensions/qobuz_downloader/extension.json' with {type:'json'}
export const {id:ID,name:NAME}=declaration
export default {
  actions:[],
  pages:[{id:'download',label:NAME,navigation:true,component:()=>import('./QobuzPage.vue')}]
}
