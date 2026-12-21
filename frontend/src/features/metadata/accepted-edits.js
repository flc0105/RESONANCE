import {albumFields as fields,trackFields} from './metadata-fields.js'
import {validTrackValue} from './track-value.js'
import {EditOperation} from './metadata-editor.js'

export function validAlbumValue(field,value){
  return field==='genre'?Array.isArray(value)&&value.length>0&&value.every(v=>typeof v==='string'&&v.trim()):typeof value==='string'&&!!value.trim()
}

// The core editor accepts only known field edits; providers do not own its draft.
export function acceptedMetadataEdits(result,scope,onlyField,rows){
  const accepted=[]
  const allowed=scope==='album'?fields:trackFields
  for(const change of result?.edits||[]){
    const {field,operation,value,source,trackId}=change
    if(change.scope!==scope||!allowed.some(f=>f.key===field)||(onlyField&&field!==onlyField))continue
    if(operation===EditOperation.SET&&(typeof source!=='string'||!source.trim()))continue
    if(scope==='album'){
      if(operation!==EditOperation.SET||!validAlbumValue(field,value))continue
      accepted.push(change)
    }else if(rows.has(trackId)&&(operation===EditOperation.CLEAR||operation===EditOperation.SET&&validTrackValue(field,value)))accepted.push(change)
  }
  return accepted
}
