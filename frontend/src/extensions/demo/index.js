import declaration from '../../../../backend/extensions/demo/extension.json' with {type:'json'}
export const {id:ID,name:NAME}=declaration
import {Mount} from '../../extension-contracts.js'
const trackInfo=()=>import('./DemoDialog.vue')
export default {
  actions:[{
    id:'track-info',
    mount:Mount.TRACK_ACTIONS,
    label:`${NAME} · 曲目信息`,
    component:trackInfo
  },{
    id:'track-page',
    mount:Mount.TRACK_ACTIONS,
    label:`${NAME} · 曲目信息页面`,
    page:'track-info'
  }],
  pages:[{
    id:'track-info',label:`${NAME} · 曲目信息页面`,contextKeys:['trackId'],component:trackInfo
  },{
    id:'library',label:`${NAME} · 目录库`,navigation:true,component:()=>import('./DemoLibraryPage.vue')
  }]
}
