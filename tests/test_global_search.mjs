import {readFeatureSource,featureScript} from './feature-page-fixture.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {query} from '../frontend/src/core/http/api.js'
import {fetchLibraryPages} from '../frontend/src/features/library/library-position.js'
import * as search from '../frontend/src/features/search/global-search.js'
const viewText=await readFeatureSource('features/search/SearchView.vue')
const appText=await readFile(new URL('../frontend/src/app/shell/search-state.js',import.meta.url),'utf8')
const headerText=await readFile(new URL('../frontend/src/app/shell/ShellHeader.vue',import.meta.url),'utf8')
const mainText=await readFile(new URL('../frontend/src/app/router.js',import.meta.url),'utf8')
const script=featureScript
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const settle=()=>new Promise(resolve=>setImmediate(resolve))
const results={artists:9,albums:24,tracks:137}
function data(q,kind,offset,limit){const total=q==='none'?0:results[kind];return {total,items:Array.from({length:Math.max(0,Math.min(limit,total-offset))},(_,i)=>({id:`${q}-${kind}-${offset+i}`}))}}
function fixture(initial={q:'Aimer'},fetcher=async(q,k,o,l)=>data(q,k,o,l),cache=search.createSearchCache()){
 const route={path:'/search',query:initial,fullPath:'/search?'+query(initial)},calls=[],played=[],errors=[],watchers=[],guards=[],leaves=[],unmounts=[]
 const library={revision:1,fail:e=>errors.push(e)},player={playList:(...a)=>played.push(a)},pane={scrollTop:0}
 function sync(){for(const w of watchers){const after=w.source();if(JSON.stringify(after)!==JSON.stringify(w.last)){w.last=after;w.fn()}}}
 function navigate(q,path='/search'){const to={path,query:q,fullPath:path+'?'+query(q)},from={...route};for(const fn of path==='/search'?guards:leaves)fn(to,from);Object.assign(route,to);pane.scrollTop=0;sync()}
 const deps={...search,ref,computed,inject:()=>cache,nextTick:async()=>{},watch:(source,fn,opts)=>{watchers.push({source,fn,last:source()});if(opts?.immediate)fn()},onBeforeRouteLeave:fn=>leaves.push(fn),onBeforeRouteUpdate:fn=>guards.push(fn),onBeforeUnmount:fn=>unmounts.push(fn),useRoute:()=>route,useRouter:()=>({push:v=>navigate(v.query,v.path)}),useLibrary:()=>library,usePlayer:()=>player,fetchLibraryPages,query,api:(path,method,body,signal)=>{const u=new URL(path,'https://fixture');const q=u.searchParams.get('q'),k=u.searchParams.get('type'),o=+u.searchParams.get('offset'),l=+u.searchParams.get('limit');calls.push({q,k,o,l,signal});return fetcher(q,k,o,l,signal)}}
 const state=new Function(...Object.keys(deps),script(viewText)+'\nreturn {view,groups,keyword,category,visibleGroups,noResults,summary,choose,displayItems,more,retry,playAll,playingAll,remember} ')(...Object.values(deps));state.view.value={closest:()=>pane}
 return {state,route,calls,played,errors,library,pane,cache,navigate,sync,unmount:()=>unmounts.forEach(fn=>fn())}
}
test('overview shows 6/6/10, true counts, category pagination and full-result playback',async()=>{
 const f=fixture(),s=f.state;await settle();assert.deepEqual(f.calls.map(c=>[c.k,c.o,c.l]),[['artists',0,6],['albums',0,6],['tracks',0,10]])
 assert.deepEqual(search.searchKinds.map(k=>s.displayItems(k).length),[6,6,10]);assert.match(s.summary.value,/137 首曲目/)
 s.choose('tracks');await settle();assert.equal(s.category.value,'tracks');assert.deepEqual(f.calls.slice(3).map(c=>[c.k,c.o,c.l]),[['tracks',10,50]])
 assert.equal(s.displayItems('tracks').length,60);await s.more('tracks');assert.equal(s.displayItems('tracks').length,120)
 await s.playAll();assert.equal(f.played[0][0].length,137);assert.deepEqual(f.played[0].slice(1),[0,false]);assert.equal(new Set(f.played[0][0].map(x=>x.id)).size,137)
 s.choose('all');await settle();assert.equal(s.displayItems('tracks').length,10);assert.equal(f.calls.filter(c=>c.k==='artists').length,1)
})
test('independent failure, retry, empty query and no results',async()=>{
 let broken=true;const f=fixture({q:'Aimer'},async(q,k,o,l)=>{if(k==='albums'&&broken)throw new Error('offline');return data(q,k,o,l)}),s=f.state;await settle()
 assert.equal(s.groups.value.albums.error,'offline');assert.equal(s.groups.value.artists.total,9);assert.equal(s.groups.value.tracks.total,137);assert.equal(s.noResults.value,false)
 broken=false;await s.retry('albums');assert.equal(s.groups.value.albums.total,24);assert.equal(f.calls.length,4)
 f.navigate({q:'none'});await settle();assert.equal(s.noResults.value,true);assert.deepEqual(s.visibleGroups.value,[])
 f.navigate({q:'  '});await settle();assert.equal(s.keyword.value,'');assert.equal(f.calls.length,7)
})
test('old requests cannot overwrite a new keyword or update after unmount',async()=>{
 const pending=[];const f=fixture({q:'old'},(q,k,o,l,signal)=>new Promise(resolve=>pending.push({q,k,o,l,signal,resolve}))),s=f.state;await settle()
 f.navigate({q:'new'});await settle();assert.equal(pending.length,6);assert.ok(pending.slice(0,3).every(x=>x.signal.aborted))
 for(const x of pending.slice(3))x.resolve(data(x.q,x.k,x.o,x.l));await settle()
 for(const x of pending.slice(0,3))x.resolve(data(x.q,x.k,x.o,x.l));await settle()
 assert.equal(s.groups.value.tracks.items[0].id,'new-tracks-0');f.navigate({q:'last'});await settle();f.unmount();assert.ok(pending.slice(6).every(x=>x.signal.aborted));for(const x of pending.slice(6))x.resolve(data(x.q,x.k,x.o,x.l));await settle();assert.equal(s.groups.value.tracks.items.length,0)
})
test('detail return restores category, loaded pages and scroll; revision invalidates cached data',async()=>{
 const f=fixture({q:'Aimer',type:'tracks'}),s=f.state;await settle();await s.more('tracks');assert.equal(s.displayItems('tracks').length,120);f.pane.scrollTop=1234
 f.navigate({},'/albums/a');f.unmount();const count=f.calls.length
 const restored=fixture({q:'Aimer',type:'tracks'},async(q,k,o,l)=>data(q,k,o,l),f.cache);await settle();assert.equal(restored.calls.length,0);assert.equal(restored.state.displayItems('tracks').length,120);assert.equal(restored.pane.scrollTop,1234)
 restored.library.revision++;restored.sync();await settle();assert.ok(restored.calls.length>=3);assert.equal(restored.state.displayItems('tracks').length,120);assert.equal(restored.pane.scrollTop,1234);assert.ok(count>0)
 restored.cache.clear();restored.navigate({},'/artists/1');assert.equal(restored.cache.get('Aimer'),undefined);assert.equal(restored.cache.positions.get(search.searchPositionKey('Aimer','tracks')).top,0)
})
test('Banner submits unified search, retains existing controls and search page reuses public components',()=>{
 const find=appText.match(/function find\(\)\{[^\n]+/)[0],clear=appText.match(/function clearSearchInput\(event\)\{[^\n]+/)[0],calls=[]
 const searchBox=ref(' Aimer '),route={path:'/home',query:{}}
 const action=new Function('search','r','router','offline','searchKeyword',find+'\n'+clear+'\nreturn {find,clearSearchInput}')(searchBox,route,{push:v=>calls.push(v)},false,search.searchKeyword)
 action.find();assert.deepEqual(calls[0],{path:'/search',query:{q:'Aimer'}});searchBox.value='';action.find();assert.equal(calls.length,1)
 route.path='/search';route.query.q='Aimer';action.clearSearchInput({target:{value:''}});assert.deepEqual(calls[1],{path:'/search'});action.find();assert.deepEqual(calls[2],{path:'/search',query:{q:undefined}})
 assert.match(mainText,/path:'\/search',component:\(\)=>import\('\.\.\/features\/search\/SearchView.vue'\)/);assert.match(appText,/\(e.metaKey\|\|e.ctrlKey\).*==='k'/);assert.match(headerText,/v-if="!offline" ref="searchArea"/);assert.match(viewText,/<ArtistCard/);assert.match(viewText,/<AlbumCard/);assert.match(viewText,/<TrackTable/);assert.doesNotMatch(viewText,/type="search"/)
})

// A category switch changes result count, not the shared library card geometry.
test('search cards use the library album grid in every category and frameless artist avatars',async()=>{
 const libraryText=await readFile(new URL('../frontend/src/features/library/LibraryView.vue',import.meta.url),'utf8')
 assert.match(libraryText,/class="album-grid"><AlbumCard/)
 assert.match(viewText,/class="album-grid"><AlbumCard/)
 assert.match(viewText,/class="album-grid search-artist-grid"><ArtistCard/)
 const styles=viewText.match(/<style scoped>([\s\S]*?)<\/style>/)[1]
 assert.doesNotMatch(viewText,/search-overview/)
 assert.doesNotMatch(styles,/\.album-grid\s*\{|\.album-meta/)
 assert.doesNotMatch(styles.split('@media(max-width:740px)')[0],/grid-template-columns|\.artist-avatar\s*\{/)
 assert.match(await readFile(new URL('../frontend/src/features/library/components/ArtistCard.vue',import.meta.url),'utf8'),/\.artist-card\{[^}]*border:0;background:transparent;border-radius:0/)
})

// Mobile artists are rows in both tabs; album geometry and shared ArtistCard stay intact.
test('mobile search artist layout places the circular avatar beside its text',()=>{
 const mobile=viewText.match(/<style scoped>([\s\S]*?)<\/style>/)[1].split('@media(max-width:740px)')[1]
 assert.ok(mobile)
 assert.match(mobile,/\.search-artist-grid\{grid-template-columns:minmax\(0,1fr\);gap:12px\}/)
 assert.match(mobile,/\.search-artist-grid :deep\(\.artist-card\)\{display:grid;grid-template-columns:64px minmax\(0,1fr\)/)
 assert.match(mobile,/\.search-artist-grid :deep\(\.artist-avatar\)\{grid-column:1;grid-row:1\/3;width:64px/)
 assert.match(mobile,/\.search-artist-grid :deep\(\.artist-card h2\)\{grid-column:2;grid-row:1/)
 assert.match(mobile,/\.search-artist-grid :deep\(\.artist-card p\)\{grid-column:2;grid-row:2/)
 assert.doesNotMatch(mobile,/\.album-grid|category|search-overview/)
})
