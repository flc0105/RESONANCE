export const trackSortOptions=[
  {value:'artist',label:'艺术家名称'},
  {value:'title',label:'曲目名称'},
  {value:'plays',label:'播放次数降序'},
  {value:'recent',label:'最近添加时间'}
]
export const favoriteSortOption={value:'favorite_added',label:'收藏时间'}

// A playlist is already loaded in its saved order; never mutate that array.
export function playlistTracks(items,{sort='',favoriteOnly=false,favorites=[],counts={}}={}){
  const favoriteIds=new Set(favorites)
  const rows=items.filter(t=>!favoriteOnly||favoriteIds.has(t.id))
  const text=(a,b)=>String(a??'').localeCompare(String(b??''),undefined,{sensitivity:'base'})
  const orders={artist:(a,b)=>text(a.artist,b.artist)||text(a.title,b.title),title:(a,b)=>text(a.title,b.title)||text(a.artist,b.artist),plays:(a,b)=>(counts[b.id]||0)-(counts[a.id]||0),recent:(a,b)=>(b.added_at||0)-(a.added_at||0),favorite_added:(a,b)=>String(b.favorite_added||'').localeCompare(String(a.favorite_added||''))}
  return orders[sort]?rows.sort(orders[sort]):rows
}
