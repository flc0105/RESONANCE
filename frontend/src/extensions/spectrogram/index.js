import declaration from '../../../../backend/extensions/spectrogram/extension.json' with {type:'json'}
import {Mount} from '../extension-contracts.js'
export const {id:ID,name:NAME}=declaration
export default {actions:[{
  id:'inspect',mount:Mount.FILE_ACTIONS,label:'Spectrogram',
  when:c=>c?.track?.codec==='FLAC'&&c.track.available!==0,
  component:()=>import('./SpectrogramDialog.vue'),dialogClass:'spectrogram-dialog'
}]}
