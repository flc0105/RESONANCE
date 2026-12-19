import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {readAlbumTrackView,saveAlbumTrackView,readTrackColumns,saveTrackColumns,TRACK_TABLE_COLUMN_IDS} from '../../../frontend/src/app/session/session-state.js'

const source=path=>readFileSync(new URL('../../../frontend/src/'+path,import.meta.url),'utf8')
const table=source('features/library/components/TrackTable.vue')
const picker=source('features/library/components/TrackDisplaySettings.vue')
const state=source('features/library/track-display.js')

test('one shared display-settings picker controls album presentation and both table column scopes',()=>{
 assert.match(picker,/useTrackDisplayPreferences\(props\.scope\)/)
 assert.match(picker,/TRACK_TABLE_COLUMNS/)
 assert.match(picker,/<UiCheckbox v-for="column in TRACK_TABLE_COLUMNS"/)
 assert.match(picker,/props\.scope==='album'/)
 assert.match(picker,/display\.view\.value==='table'/)
 assert.match(picker,/display\.view\.value==='list'/)
 assert.match(picker,/列表模式使用固定布局/)
 assert.match(state,/albumColumns:readTrackColumns\(storage,'album'\)/)
 assert.match(state,/libraryColumns:readTrackColumns\(storage,'library'\)/)
 assert.match(state,/albumView:readAlbumTrackView\(storage\)/)
})

test('TrackTable exposes only existing optional data columns and preserves required actions',()=>{
 for(const id of ['artist','quality','duration','plays'])assert.match(table,new RegExp(`showColumn\\('${id}'\\)`))
 for(const label of ['艺术家','规格','时长','播放次数'])assert.ok(table.includes(label))
 for(const forbidden of ['发行年份','ISRC'])assert.equal(table.includes(forbidden),false)
 assert.match(table,/columnScope:\{type:String,default:'library'\}/)
 assert.match(table,/props\.columnScope==='album'&&display\.view\.value==='list'/)
 assert.match(table,/TrackCollectionActions :track="t" compact only="favorite"/)
 assert.match(table,/class="icon-btn track-more"/)
 assert.match(table,/v-if="selecting" class="col-select"/)
 assert.match(table,/function trackNumber\(t,i\)/)
 assert.match(table,/t\.disc/)
 assert.match(table,/trackArtistDiffers\(t\)/)
 assert.match(table,/<template v-if=\"showColumn\('artist'\)\"><ArtistCredit/)
 const list=table.slice(table.indexOf('<div v-else ref=\"table\" class=\"album-track-list\">'),table.indexOf('<Teleport to=\"body\">'))
 assert.match(list,/album-track-duration/)
 assert.doesNotMatch(list,/showColumn\(|quality\(|mobile-play-count|Cover /)
})


test('album list places the related-version BookOpen control immediately before duration and keeps the table unchanged',()=>{
 const list=table.slice(table.indexOf('<div v-else ref="table" class="album-track-list">'),table.indexOf('<Teleport to="body">'))
 const tableView=table.slice(0,table.indexOf('<div v-else ref="table" class="album-track-list">'))
 const book=list.indexOf('<BookOpen class="ic" :stroke-width="1.6"/>')
 const meta=list.indexOf('class="album-track-meta"')
 const duration=list.indexOf('class="album-track-duration"')
 const actions=list.indexOf('class="album-track-actions"')
 assert.ok(meta>=0&&book>meta&&duration>book&&actions>duration)
 assert.match(list,/class="icon-btn track-related"/)
 assert.match(list,/<BookOpen class="ic" :stroke-width="1\.6"\/>/)
 const titleLineStart=list.indexOf('class="album-track-title-line"')
 const titleLineEnd=list.indexOf('</div>',titleLineStart)
 assert.doesNotMatch(list.slice(titleLineStart,titleLineEnd),/track-related/)
 assert.match(tableView,/class="track-title-cell"[\s\S]*class="icon-btn track-related"[\s\S]*<BookOpen class="ic"\/>/)
 const css=source('shared/styles/ui.css')
 assert.match(css,/\.album-track-meta\{display:flex;align-items:center;justify-content:flex-end;gap:4px;min-width:58px\}/)
 assert.match(css,/\.album-track-meta \.track-related \.ic\{width:15px;height:15px;stroke-width:1\.6\}/)
 assert.match(css,/\.track-title-cell \.track-related \.ic\{width:15px;height:15px;stroke-width:1\.6\}/)
 assert.match(css,/\.album-track-meta \.track-related\{width:22px;height:28px;padding:3px;flex-basis:22px\}/)
})

test('every TrackTable page exposes the same ordinary-table display settings entry',()=>{
 const pages=[
  'features/library/LibraryView.vue',
  'features/library/GenreView.vue',
  'features/library/BrowseView.vue',
  'features/search/SearchView.vue',
  'features/collections/PlaylistsView.vue'
 ]
 for(const page of pages){
  const text=source(page)
  assert.match(text,/TrackDisplaySettings/ ,page)
  assert.match(text,/scope="library"/,page)
 }
 const library=source('features/library/LibraryView.vue')
 assert.match(library,/TrackDisplaySettings scope="album"/)
 assert.match(library,/TrackTable :items="items" column-scope="album"/)
})

test('reactive display preferences keep album and ordinary scopes isolated in one shared store',()=>{
 const values=new Map(),storage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)}
 const code=state.replace(/^import .*\n/gm,'').replace(/\bexport\s+/g,'')
 const deps={computed:fn=>({get value(){return fn()}}),reactive:value=>value,browserStorage:()=>storage,readAlbumTrackView,saveAlbumTrackView,readTrackColumns,saveTrackColumns,TRACK_TABLE_COLUMN_IDS}
 const api=new Function(...Object.keys(deps),code+'\nreturn {useTrackDisplayPreferences}')(...Object.values(deps))
 const album=api.useTrackDisplayPreferences('album'),ordinary=api.useTrackDisplayPreferences('library')
 assert.equal(album.view.value,'table');assert.equal(ordinary.view.value,'table')
 album.setView('list');album.setColumns(['quality','plays'])
 assert.equal(album.view.value,'list');assert.deepEqual(album.columns.value,['quality','plays'])
 assert.equal(ordinary.view.value,'table');assert.deepEqual(ordinary.columns.value,['artist','quality','duration','plays'])
 ordinary.setColumns(['artist'])
 assert.deepEqual(ordinary.columns.value,['artist']);assert.deepEqual(album.columns.value,['quality','plays'])
 album.resetColumns();assert.deepEqual(album.columns.value,['artist','quality','duration','plays']);assert.deepEqual(ordinary.columns.value,['artist'])
 assert.equal(values.get('resonance.albumTrackView'),'\"list\"')
})
