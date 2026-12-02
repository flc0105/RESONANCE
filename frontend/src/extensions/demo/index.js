export default {
  id:'demo',
  actions:[{
    id:'track-info',
    mount:'track.actions',
    label:'Demo · 曲目信息',
    component:()=>import('./DemoDialog.vue')
  }]
}
