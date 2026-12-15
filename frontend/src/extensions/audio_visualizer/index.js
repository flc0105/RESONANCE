import declaration from '../../../../backend/extensions/audio_visualizer/extension.json' with {type:'json'}
export const {id:ID,name:NAME}=declaration
export default {pages:[{id:'spectrum',label:NAME,navigation:true,layout:'full',component:()=>import('./VisualizerPage.vue')}]}
