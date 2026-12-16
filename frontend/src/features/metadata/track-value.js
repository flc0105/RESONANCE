// Shared presentation and copying of canonical track field values.
export const hasTrackValue=value=>Array.isArray(value)?value.length>0:!!value&&typeof value==='object'&&Object.keys(value).length>0
export const copyTrackValue=value=>Array.isArray(value)?[...value]:Object.fromEntries(Object.entries(value).map(([role,names])=>[role,[...names]]))
export const formatTrackValue=value=>Array.isArray(value)?value.join('、'):Object.entries(value||{}).map(([role,names])=>`${role}: ${names.join('、')}`).join('\n')
const namesValid=value=>Array.isArray(value)&&value.length>0&&value.every(v=>typeof v==='string'&&v.trim())
export function validTrackValue(field,value){
  if(field!=='credits')return namesValid(value)
  return !!value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length>0&&Object.entries(value).every(([role,names])=>role.trim()===role&&role.length&&namesValid(names))
}
