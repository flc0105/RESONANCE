import {createLibraryPositions} from '../library/library-position.js'

export const searchCacheKey=Symbol('globalSearchCache')
export const searchKinds=['artists','albums','tracks']
export const searchPreviews={artists:6,albums:6,tracks:10}
export const searchPageSize=60
export function searchCategory(value){return searchKinds.includes(value)?value:'all'}
export function searchKeyword(value){return typeof value==='string'?value.trim():''}
export function emptySearchGroups(){return Object.fromEntries(searchKinds.map(kind=>[kind,{items:[],total:0,loaded:false,busy:false,error:'',requested:0}]))}
export function searchPositionKey(keyword,category){return 'search:'+JSON.stringify([keyword,category])}

// One cache per authenticated app mount; never write metadata results to storage.
export function createSearchCache(max=8){
 const entries=new Map(),positions=createLibraryPositions(max*4)
 let epoch=0
 return {
  positions,get epoch(){return epoch},
  get(keyword){const value=entries.get(keyword);if(value){entries.delete(keyword);entries.set(keyword,value)}return value},
  remember(keyword,revision,groups){
   if(!keyword)return
   const copy=Object.fromEntries(searchKinds.map(kind=>[kind,{...groups[kind],items:[...groups[kind].items],busy:false}]))
   entries.delete(keyword);entries.set(keyword,{revision,groups:copy})
   while(entries.size>max)entries.delete(entries.keys().next().value)
  },
  clear(){entries.clear();positions.clear();epoch++}
 }
}
