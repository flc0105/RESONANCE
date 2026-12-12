import {Mount} from '../../extension-contracts.js'
const trackInfo=()=>import('./DemoDialog.vue')
export default {
  id:'demo',order:0,
  name:'Demo',
  actions:[{
    id:'track-info',
    mount:Mount.TRACK_ACTIONS,
    label:'Demo · 曲目信息',
    component:trackInfo
  },{
    id:'track-page',
    mount:Mount.TRACK_ACTIONS,
    label:'Demo · 曲目信息页面',
    page:'track-info'
  }],
  pages:[{
    id:'track-info',label:'Demo · 曲目信息页面',contextKeys:['trackId'],component:trackInfo
  },{
    id:'library',label:'Demo · 目录库',navigation:true,component:()=>import('./DemoLibraryPage.vue')
  }]
}
