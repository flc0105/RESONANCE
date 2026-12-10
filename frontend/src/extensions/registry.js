import demo from './demo/index.js'
import integrity from './integrity/index.js'
import mora from './mora/index.js'
import appleArtistArtwork from './apple-artist-artwork/index.js'
import qobuz from './qobuz/index.js'
import organizer from './organizer/index.js'
import metadataManager from './metadata-manager/index.js'
import onlineLyrics from './online-lyrics/index.js'

// Built-in extensions explicitly contribute actions and optional pages.
const extensions=[demo,integrity,mora,appleArtistArtwork,qobuz,organizer,metadataManager,onlineLyrics]

export function extensionName(id){return extensions.find(extension=>extension.id===id)?.name||id}

export function registeredActions(availableIds,mount){
  return extensions.filter(extension=>availableIds.includes(extension.id))
    .flatMap(extension=>(extension.actions||[]).filter(action=>action.mount===mount)
      .map(action=>({...action,extensionId:extension.id,key:`${extension.id}:${action.id}`})))
}
export function registeredPages(availableIds){
  return extensions.filter(extension=>availableIds.includes(extension.id))
    .flatMap(extension=>(extension.pages||[]).map(page=>({...page,extensionId:extension.id,
      path:`/extensions/${extension.id}/${page.id}`})))
}
// Only declared, required string context keys cross the navigation boundary.
export function pageContext(page,source){
  const context={}
  for(const key of page.contextKeys||[]){
    if(typeof source?.[key]!=='string'||!source[key].trim())return null
    context[key]=source[key]
  }
  return context
}
