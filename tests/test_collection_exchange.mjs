import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {importFormat,initialSelections,selectedTracks} from '../frontend/src/collection-exchange.js'

test('only JSON and M3U8 file extensions are accepted',()=>{
  assert.equal(importFormat('Aimer.JSON'),'json');assert.equal(importFormat('playlist.m3u8'),'m3u8')
  for(const name of ['playlist.m3u','csv.csv','json','test.json.txt',''])assert.equal(importFormat(name),'')
})
test('preview selects only unique matches and preserves input order after explicit choices',()=>{
  const entries=[{candidates:['b']},{candidates:['a','c']},{candidates:[]},{candidates:['a']}]
  const selections=initialSelections(entries)
  assert.deepEqual(selections,{0:'b',3:'a'})
  assert.deepEqual(selectedTracks(entries,selections),['b','a'])
  selections[1]='c';selections[2]='unknown';assert.deepEqual(selectedTracks(entries,selections),['b','c','a'])
  selections[1]='unknown';assert.deepEqual(selectedTracks(entries,selections),['b','a'])
})
test('shared collection dialog is wired to playlists and favorites without altering track menus',async()=>{
  const read=f=>readFile(new URL('../frontend/src/'+f,import.meta.url),'utf8')
  const [playlist,library,dialog]=await Promise.all(['views/PlaylistsView.vue','views/LibraryView.vue','components/CollectionExchangeDialog.vue'].map(read))
  assert.match(playlist,/CollectionExchangeDialog v-if="exchange"/);assert.match(playlist,/:target="id\?'playlist':'new'"/)
  assert.match(library,/CollectionExchangeDialog v-if="mode==='favorites'&&exchange"/);assert.match(library,/target="favorites"/)
  assert.match(dialog,/format\.value==='m3u8'\?'path':'metadata'/);assert.match(dialog,/fieldset v-if="format==='json'"/)
  assert.match(dialog,/\/collection\/import\/preview/);assert.match(dialog,/track_ids:selected.value/)
  assert.match(dialog,/row\.candidates\.length>1/);assert.match(dialog,/UiDialog/)
})
