import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {importFormat,initialSelections,selectedTracks} from '../frontend/src/features/collections/collection-exchange.js'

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
  const [playlist,library,dialog]=await Promise.all(['features/collections/PlaylistsView.vue','features/library/LibraryView.vue','features/collections/components/CollectionExchangeDialog.vue'].map(read))
  assert.match(playlist,/CollectionExchangeDialog v-if="exchange"/);assert.match(playlist,/:target="id\?'playlist':'new'"/)
  assert.match(library,/CollectionExchangeDialog v-if="mode==='favorites'&&exchange"/);assert.match(library,/target="favorites"/)
  assert.match(dialog,/format\.value==='m3u8'\?'path':'metadata'/);assert.match(dialog,/fieldset v-if="format==='json'"/)
  assert.match(dialog,/\/collection\/import\/preview/);assert.match(dialog,/track_ids:selected.value/)
  assert.match(dialog,/row\.candidates\.length>1/);assert.match(dialog,/UiDialog/)
})


test('import file picker uses hidden native input and shared styled button',async()=>{
  const read=f=>readFile(new URL('../frontend/src/'+f,import.meta.url),'utf8')
  const [dialog,picker,library]=await Promise.all(['features/collections/components/CollectionExchangeDialog.vue','shared/ui/UiFilePicker.vue','features/library/LibraryView.vue'].map(read))
  assert.match(dialog,/<UiFilePicker :model-value="file"/);assert.doesNotMatch(dialog,/type="file"/)
  assert.match(picker,/<input[^>]+type="file"[^>]+hidden/);assert.match(picker,/class="btn ui-file-trigger"/)
  assert.match(dialog,/sort:favorites\?props.sort:undefined/);assert.match(library,/:count="l.favorites.length" :sort="sort"/)
  const script=picker.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
  const picked=[],state=new Function('ref','defineProps','defineEmits',script+'\nreturn {change}') (value=>({value}),()=>{},()=> (...args)=>picked.push(args))
  const file={name:'测试.json'},target={files:[file],value:'fakepath'};state.change({target})
  assert.deepEqual(picked,[['update:modelValue',file]]);assert.equal(target.value,'')
  state.change({target:{files:[],value:''}});assert.equal(picked.length,1)
})
