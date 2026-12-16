import {copyTrackValue} from './track-value.js'
export function sourceValue(value){return value&&value!=='tag'?value:'custom'}
// Preview tags for all track fields until an explicit overlay (including empty) exists.
export function trackValues(t,key){return t.meta[key]??(t.tag_meta?.[key]||(key==='credits'?{}:[]))}
export function trackSource(t,key){return t.sources[key]||(t.tag_meta?.[key]?.length?'tag':'')}
export function editTrack(t,key,value){t.meta[key]=copyTrackValue(value);t.sources[key]=sourceValue(t.sources[key]);t.dirty=true}
export function clearTrackValue(t,key){t.meta[key]=key==='credits'?{}:[];t.sources[key]='custom';t.dirty=true}
export function resetTrack(t,key){delete t.meta[key];delete t.sources[key];t.removedFields.add(key);t.dirty=true}
export function hasTagRecommendation(t,key){return !!t.tag_meta?.[key]?.length}
export function adoptTag(t,key){
  if(!hasTagRecommendation(t,key))return
  t.meta[key]=[...t.tag_meta[key]];t.sources[key]='tag';t.removedFields.delete(key);t.dirty=true
}
