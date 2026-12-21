import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {artistCreditParts,createArtistCreditLookup} from '../../../frontend/src/features/library/artist-credit.js'

test('artist credits preserve literal text, separate identities and offline fallback',()=>{
  const artist='A / MYTH & ROID',artist_links=[{text:'A',id:1},{text:' / '},{text:'MYTH & ROID',id:2}],track={artist,artist_links,albumartist:'Alias',albumartist_links:[{text:'Alias',id:3}]}
  assert.deepEqual(artistCreditParts(track),artist_links)
  assert.deepEqual(artistCreditParts(track,true),track.albumartist_links)
  assert.deepEqual(artistCreditParts(track,false,false),[{text:artist}])
  for(const links of [[{text:'wrong',id:1}],[{text:artist,id:0}],[{text:artist,id:'1'}],null])assert.deepEqual(artistCreditParts({...track,artist_links:links}),[{text:artist}])
})
test('lookup shares requests, bounds batches, caches only the current revision',async()=>{
  const calls=[],lookup=createArtistCreditLookup(async ids=>{calls.push(ids);return ids.map(id=>({id}))})
  const reads=Array.from({length:501},(_,i)=>lookup.read(String(i),1));assert.equal(lookup.read('0',1),reads[0])
  assert.equal((await Promise.all(reads)).length,501);assert.deepEqual(calls.map(c=>c.length),[500,1])
  await lookup.read('0',1);assert.equal(calls.length,2)
  await lookup.read('0',2);assert.equal(calls.length,3)
})
test('stale responses and failed requests cannot supply old artist identities',async()=>{
  let release,signal,attempt=0
  const lookup=createArtistCreditLookup((ids,s)=>{attempt++;if(attempt===1){signal=s;return new Promise(r=>release=r)}if(attempt===2)throw Error('network');return Promise.resolve(ids.map(id=>({id,artist_links:[{text:'A',id:2}]})))})
  const old=lookup.read('a',1);await Promise.resolve();const next=lookup.read('a',2);assert.equal(signal.aborted,true);assert.equal(await next,null)
  release([{id:'a',artist_links:[{text:'A',id:1}]}]);assert.equal(await old,null)
  assert.equal((await lookup.read('a',2)).artist_links[0].id,2)
  lookup.invalidate()
})
test('shared artist link uses identity route and isolates normal click',()=>{
  const read=p=>readFileSync(new URL('../../../frontend/src/'+p,import.meta.url),'utf8')
  const component=read('features/library/components/ArtistCredit.vue')
  assert.match(component,/:to="'\/artists\/'\+part.id" @click.stop/)
  const styles=read('shared/styles/ui.css')
  assert.match(styles,/@media\(hover:hover\)\{\.album-credit-link:hover,\.artist-credit-link:hover\{text-decoration:underline/)
  assert.match(styles,/\.album-credit-link:focus-visible,\.artist-credit-link:focus-visible\{[^}]*text-decoration:underline/)
  for(const file of ['features/library/components/TrackTable.vue','features/library/components/AlbumCard.vue','features/playback/components/PlayerBar.vue','features/library/LibraryView.vue','features/playback/PlaybackView.vue','features/library/ArtistDetailView.vue','features/home/HomeView.vue','app/shell/PlaybackSidebar.vue','features/offline/DownloadsView.vue'])assert.match(read(file),/<ArtistCredit\b/,file)
})
