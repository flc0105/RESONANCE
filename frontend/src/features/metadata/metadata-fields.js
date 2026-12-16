import contract from '../../../../contracts/metadata.json' with {type:'json'}
import {metadataFieldMount} from '../../extensions/extension-contracts.js'

export const ReleaseType=Object.freeze(contract.releaseTypes)
export const releaseTypes=Object.freeze(Object.values(ReleaseType))
const albumLabels={description:'专辑介绍',release_date:'专辑发行日期',copyright:'版权',record_label:'唱片公司',genre:'流派',release_type:'发行类别'}
const trackLabels={release_date:'发行日期',isrc:'ISRC',copyright:'版权',composer:'作曲',lyricist:'作词',arranger:'编曲',producer:'制作人',credits:'制作人员',genre:'流派'}
// Shared presentation order and registered acquisition mounts.
export const albumFields=contract.albumFields.map(key=>({key,label:albumLabels[key],action:key,mount:metadataFieldMount(key)}))
export const trackFields=Object.entries(contract.trackFields).map(([key,action])=>({key,label:trackLabels[key],action,mount:metadataFieldMount(action)}))
