import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {fetchLibraryPages,createLibraryPositions} from '../frontend/src/library-position.js'
import {query} from '../frontend/src/api.js'
const src=async file=>readFile(new URL('../frontend/src/'+file,import.meta.url),'utf8')
const script=text=>text.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
const instantiate=(text,args,result)=>new Function(...Object.keys(args),script(text)+'\nreturn '+result)(...Object.values(args))
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const response=id=>({artist:{id,name:'Artist '+id,count:3,photo:'artist-photo-hero',cover:'artist-photo'},primary:[{id:'a',album:'Beta',year:'2020'},{id:'b',album:'Alpha',year:'2024'},{id:'c',album:'Zeta',year:''}],appearances:[{id:'d',album:'Guest',year:'2023'}],favorites:[{id:'x'},{id:'y'}],favorite_count:2})

test('artist page preserves both scopes, sorts albums and uses existing track filters and player',async()=>{
 const text=await src('views/ArtistDetailView.vue'),requests=[],plays=[],errors=[],route={fullPath:'/artists/7?scope=all',params:{id:'7'},query:{scope:'all'}},l={revision:0,collectionRevision:0,fail:e=>errors.push(e)},player={playList:(...a)=>plays.push(a),toggle:()=>plays.push('toggle')}
 const state=instantiate(text,{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useLibrary:()=>l,usePlayer:()=>player,getWorkspace:()=>({cover:key=>'/api/artwork/'+key}),libraryPositions:createLibraryPositions(),fetchLibraryPages,query,api:async path=>{requests.push(path);return path.startsWith('/artists/')?response(7):{items:[{id:'x'},{id:'y'},{id:'z'}],total:3}}},'{load,detail,artist,sort,primary,appearances,favorites,listLink,trackLink,favoriteLink,photo,photoFailed,playArtist,playFavorite}')
 await state.load();assert.equal(state.artist.value.id,7);assert.deepEqual(state.primary.value.map(a=>a.id),['b','a','c']);state.sort.value='asc';assert.deepEqual(state.primary.value.map(a=>a.id),['a','b','c']);state.sort.value='name';assert.deepEqual(state.primary.value.map(a=>a.id),['b','a','c'])
 assert.deepEqual(state.listLink.value,{path:'/artists',query:{scope:'all'}});assert.deepEqual(state.trackLink.value,{path:'/tracks',query:{artist_id:'7'}});assert.deepEqual(state.favoriteLink.value,{path:'/tracks',query:{artist_id:'7',favorite:'1'}})
 assert.equal(state.photo.value,'/api/artwork/artist-photo-hero');state.photoFailed.value=true;assert.equal(state.photo.value,'');await state.load();assert.equal(state.photo.value,'/api/artwork/artist-photo-hero')
 await state.playArtist();assert.match(requests.at(-1),/artist_id=7/);assert.deepEqual(plays[0][0].map(x=>x.id),['x','y','z']);state.playFavorite(1);assert.equal(plays[1][1],1);player.current={id:'y'};player.playing=true;state.playFavorite(1);assert.equal(plays[2],'toggle');assert.deepEqual(errors,[])
 assert.match(text,/<AlbumCard v-for="album in primary"/);assert.match(text,/<AlbumCard v-for="album in appearances"/);assert.match(text,/<TrackCollectionActions :track="track" compact/);assert.match(text,/\(\)=>l\.collectionRevision/)
 const list=await src('views/LibraryView.vue'),card=await src('components/ArtistCard.vue'),main=await src('main.js')
 assert.match(list,/role="switch"[^>]*:aria-checked="route.query.scope==='all'"/);assert.match(list,/query\(\{scope:route.query.scope==='all'\?'all':undefined,q:q.value\}\)/);assert.match(card,/path:'\/artists\/'\+artist.id/);assert.match(main,/path:'\/artists\/:id'/)
})

test('artist navigation ignores stale responses and stops pending playback on unmount',async()=>{
 const text=await src('views/ArtistDetailView.vue'),route={fullPath:'/artists/7',params:{id:'7'},query:{}},pending=[],plays=[];let unmount
 const state=instantiate(text,{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:f=>unmount=f,onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useLibrary:()=>({fail:e=>{throw e}}),usePlayer:()=>({playList:a=>plays.push(a)}),getWorkspace:()=>({cover:()=>''}),libraryPositions:createLibraryPositions(),fetchLibraryPages,query,api:(path,method,data,signal)=>new Promise(resolve=>pending.push({path,signal,resolve}))},'{load,detail,playArtist}')
 const old=state.load();route.fullPath='/artists/8';route.params.id='8';const current=state.load();assert.equal(pending[0].signal.aborted,true);pending[1].resolve(response(8));await current;pending[0].resolve(response(7));await old;assert.equal(state.detail.value.artist.id,8)
 const playing=state.playArtist();unmount();pending[2].resolve({items:[{id:'x'}],total:1});await playing;assert.deepEqual(plays,[])
})

test('shared album card collects all tracks using the same pagination utility',async()=>{
 const text=await src('components/AlbumCard.vue'),selected=[],requests=[]
 const state=instantiate(text,{defineProps:()=>({album:{id:'album'}}),useLibrary:()=>({choose:x=>selected.push(x),fail:e=>{throw e}}),fetchLibraryPages,query,api:async path=>{const offset=Number(new URLSearchParams(path.split('?')[1]).get('offset'));requests.push(offset);return {items:Array.from({length:offset?1:1000},(_,i)=>({id:i+offset})),total:1001}}},'{addAlbum}')
 await state.addAlbum();assert.deepEqual(requests,[0,1000]);assert.equal(selected[0].length,1001)
 assert.match(await src('views/LibraryView.vue'),/<AlbumCard v-for="a in items"/)
})

test('artist discovery switch preserves the original compact theme-token styling',async()=>{
 const list=await src('views/LibraryView.vue')
 assert.match(list,/\.artist-scope-switch\{[^}]*border:1px solid var\(--line\);background:var\(--surface\);color:var\(--muted\)/)
 assert.match(list,/\.scope-track\{width:29px;height:16px;[^}]*background:var\(--line2\)/)
 assert.match(list,/\.artist-scope-switch\[aria-checked=true\]\{color:var\(--accent\)\}/)
 assert.match(list,/role="switch"[^>]*:aria-checked="route.query.scope==='all'"/)
 assert.match(list,/setFilter\('scope',route.query.scope==='all'\?'':'all'\)/)
 assert.doesNotMatch(list,/\.artist-scope-switch:(hover|focus-visible)/)
})


test('discovery search and sorting preserve the current URL filters',async()=>{
 const text=await src('views/LibraryView.vue'),card=await src('components/ArtistCard.vue'),calls=[],requests=[]
 const route={path:'/artists',fullPath:'/artists?scope=all&q=Aimer',query:{scope:'all',q:'Aimer'},params:{}}
 const router={push:x=>calls.push(x),replace:x=>calls.push(x)}
 const vm=instantiate(text,{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>router,usePlayer:()=>({}),useLibrary:()=>({}),useExtensions:()=>null,getWorkspace:()=>({}),libraryPositions:createLibraryPositions(),fetchLibraryPages,query,api:async path=>{requests.push(path);return path.startsWith('/artists')?[{id:1,name:'Aimer'}]:{items:[{id:'a'}],total:1}}},'{load,search,setFilter,filter,items,albumSortOptions}')
 await vm.load();assert.match(requests.at(-1),/scope=all/);assert.match(requests.at(-1),/q=Aimer/);assert.equal(vm.items.value[0].name,'Aimer')
 vm.filter.value='UBIQUE';vm.search();assert.deepEqual(calls.at(-1),{path:'/artists',query:{scope:'all',q:'UBIQUE'}})
 vm.setFilter('scope','');assert.equal(calls.at(-1).query.q,'Aimer')
 route.path='/albums';route.fullPath='/albums?q=abc&sort=recent';route.query={q:'abc',sort:'recent'};await vm.load();assert.match(requests.at(-1),/sort=recent/);assert.match(requests.at(-1),/q=abc/)
 assert.deepEqual(vm.albumSortOptions.map(x=>x.value),['','album','recent']);vm.setFilter('sort','album');assert.equal(calls.at(-1).query.q,'abc')
 assert.match(text,/<TrackFilterMenu v-if="mode==='albums'" :sort="sort" :sort-options="albumSortOptions"/)
 assert.match(card,/html\[data-theme="light"\] \.artist-pin\{border-color:var\(--accent\)\}/)
})
