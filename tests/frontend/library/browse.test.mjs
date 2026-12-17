import test from 'node:test'
import assert from 'node:assert/strict'
import {selectedBrowseFields,readBrowseFields,saveBrowseFields,browseValues,browseLocation,browseScope} from '../../../frontend/src/features/library/browse-state.js'
import {readFile} from 'node:fs/promises'
const catalog={fields:[{id:'release_type',scope:'album'},{id:'lyrics',scope:'credits'},{id:'credits:Guitar',scope:'credits'}],defaults:['release_type','lyrics']}
test('contract defaults and local preferences preserve order, remove stale and duplicate fields',()=>{
 assert.deepEqual(selectedBrowseFields(catalog,null),catalog.defaults)
 assert.deepEqual(selectedBrowseFields(catalog,['credits:Guitar','gone','lyrics','lyrics']),['credits:Guitar','lyrics'])
 assert.deepEqual(selectedBrowseFields(catalog,['gone']),catalog.defaults)
 const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v)}
 assert.equal(saveBrowseFields(storage,['lyrics','credits:Guitar']),true)
 assert.deepEqual(readBrowseFields(storage),['lyrics','credits:Guitar'])
 assert.equal(saveBrowseFields(null,[]),false);assert.equal(readBrowseFields(null),null)
})
test('search and count sorting respect the dimension unit without changing source rows',()=>{
 const rows=[{value:'Sony Music',albums:2,tracks:10},{value:'Universal',albums:4,tracks:3},{value:'Sony Japan',albums:1,tracks:2}]
 assert.deepEqual(browseValues(rows,'sony','count','albums').map(x=>x.value),['Sony Music','Sony Japan'])
 assert.deepEqual(browseValues(rows,'','count','albums').map(x=>x.value),['Universal','Sony Music','Sony Japan'])
 assert.deepEqual(browseValues(rows,'','count','tracks').map(x=>x.value),['Sony Music','Universal','Sony Japan'])
 assert.deepEqual(browseValues(rows,'','name','albums').map(x=>x.value),['Sony Japan','Sony Music','Universal'])
 assert.equal(rows[0].value,'Sony Music')
 assert.equal(browseScope(catalog.fields[0]),'albums');assert.equal(browseScope(catalog.fields[1]),'tracks')
})
test('URL keeps literal field and value, including slashes, ampersands and Unicode',()=>{
 assert.deepEqual(browseLocation('credits:Guitar','A / B & 冨','tracks'),{path:'/browse',query:{field:'credits:Guitar',value:'A / B & 冨',scope:'tracks'}})
 assert.deepEqual(browseLocation('lyrics'),{path:'/browse',query:{field:'lyrics'}})
})
test('browse route and group playback use the same selection and existing components',async()=>{
 const view=await readFile(new URL('../../../frontend/src/features/library/BrowseView.vue',import.meta.url),'utf8')
 const nav=await readFile(new URL('../../../frontend/src/app/nav.js',import.meta.url),'utf8')
 const router=await readFile(new URL('../../../frontend/src/app/router.js',import.meta.url),'utf8')
 assert.match(nav,/\['\/browse','分类浏览'/);assert.match(router,/path:'\/browse'/)
 assert.match(view,/p\.startRandom\(\{browse_field:fieldId\.value,browse_value:value\.value\}/)
 assert.match(view,/fetchLibraryPages\(\(offset,limit\)=>api\(resultPath\(offset,limit,'tracks'\)\)/)
 assert.match(view,/<AlbumCard v-for=/);assert.match(view,/<TrackTable v-else-if=/)
})
