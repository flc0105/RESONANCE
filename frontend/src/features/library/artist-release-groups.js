import {ReleaseType} from '../metadata/metadata-fields.js'

const KEY='resonance.artistReleaseGrouping'
export function readReleaseGrouping(storage){try{return storage?.getItem(KEY)==='true'}catch{return false}}
export function saveReleaseGrouping(storage,value){try{storage?.setItem(KEY,String(!!value))}catch{}}
export function groupArtistReleases(albums){
  const groups=new Map([ReleaseType.ALBUM,ReleaseType.EP,ReleaseType.SINGLE,ReleaseType.COMPILATION,''].map(type=>[type,[]]))
  for(const album of albums)(groups.get(album.release_type)||groups.get('')).push(album)
  return [...groups].filter(([,albums])=>albums.length).map(([type,albums])=>({type,albums}))
}
