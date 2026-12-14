import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'
import {loadExtensions,registeredActions,registeredPages} from '../../../frontend/src/extensions/registry.js'
import {extensionEntries} from '../fixtures/extension-fixture.mjs'
await loadExtensions(await extensionEntries())

test('top bar follows routes and collection headings retain counts and capacity',async()=>{
 const app=await src('app/App.vue'),download=await src('features/offline/DownloadsView.vue'),library=await src('features/library/LibraryView.vue')
 const r={path:'/albums',params:{}},l={playlists:[{id:'p',name:'My Playlist'}]},groups=[{items:[['/albums','专辑'],['/artists','艺术家'],['/downloads','下载'],['/lyrics','同步歌词'],['/playlists','我的歌单']]}]
 const code=app.slice(app.indexOf('const pageTitle='),app.indexOf('const storage='))
 const title=new Function('computed','r','l','groups','extensions',code+'return pageTitle')(computed,r,l,ref(groups),{pages:()=>registeredPages(['demo','flac_manager'])})
 for(const [path,value] of [['/albums','专辑'],['/albums/a','专辑'],['/artists','艺术家'],['/artists/7','艺术家'],['/downloads','下载'],['/lyrics','同步歌词'],['/playlists/p','My Playlist'],['/flac-manager','管理 FLAC'],['/menu','更多'],['/extensions/demo/track-info','Demo · 曲目信息页面']]){r.path=path;r.params.id='p';assert.equal(title.value,value)}
 assert.match(await src('app/shell/ShellHeader.vue'),/<b :title="pageTitle">{{pageTitle}}<\/b>/);assert.match(download,/{{filtered.length}} 首 · {{fileSize\(filteredBytes\)}}/);assert.match(download,/总计 {{fileSize\(used\)}}/)
})


