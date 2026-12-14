import {artistCreditParts} from './artist-credit.js'

export function trackAlbumTarget(track,online=true){
 return online&&track?.album_id?'/albums/'+encodeURIComponent(track.album_id):null
}
export function trackArtistTargets(track,online=true){
 if(!online||!track)return []
 const parts=artistCreditParts(track).filter(part=>part.id)
 const unique=[...new Map(parts.map(part=>[part.id,part])).values()]
 return unique.map(part=>({key:'artist:'+part.id,label:unique.length===1?'转到艺术家':'转到艺术家 · '+part.text,to:'/artists/'+part.id}))
}
