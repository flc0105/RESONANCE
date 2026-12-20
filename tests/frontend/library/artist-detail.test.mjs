import '../fixtures/metadata-catalog.mjs'
import {readFeatureSource,featureScript} from '../fixtures/feature-page-fixture.mjs'
import {Mount} from '../../../frontend/src/extensions/extension-contracts.js'
import {ReleaseType} from '../../../frontend/src/features/metadata/metadata-fields.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {fetchLibraryPages,createLibraryPositions} from '../../../frontend/src/features/library/library-position.js'
import {query} from '../../../frontend/src/core/http/api.js';import {albumDuration,time} from '../../../frontend/src/shared/format/media.js'
import {trackSortOptions,favoriteSortOption} from '../../../frontend/src/features/library/track-sort.js'
import {readListFilters,saveListFilters,initialListFilters,canSaveListFilters} from '../../../frontend/src/app/session/session-state.js'
const src=readFeatureSource
const script=featureScript
const instantiate=(text,args,result)=>new Function('Mount','ReleaseType',...Object.keys(args),script(text)+'\nreturn '+result)(Mount,ReleaseType,...Object.values(args))
const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
const response=id=>({artist:{id,name:'Artist '+id,count:3,photo:'artist-photo-hero',cover:'artist-photo'},primary:[{id:'a',album:'Beta',year:'2020'},{id:'b',album:'Alpha',year:'2024'},{id:'c',album:'Zeta',year:''}],appearances:[{id:'d',album:'Guest',year:'2023'}],favorites:[{id:'x'},{id:'y'}],favorite_count:2})

test('artist page preserves both scopes, sorts albums and uses existing track filters and player',async()=>{
 const text=await src('features/library/ArtistDetailView.vue'),requests=[],plays=[],errors=[],route={fullPath:'/artists/7?scope=all',params:{id:'7'},query:{scope:'all'}},l={revision:0,collectionRevision:0,fail:e=>errors.push(e)},player={playList:(...a)=>plays.push(a),playTrack(items,i){if(this.current?.id===items[i]?.id)plays.push('toggle');else plays.push([items,i])},toggle:()=>plays.push('toggle')}
 const state=instantiate(text,{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>({}),browserStorage:()=>null,readListFilters:()=>({}),saveListFilters:()=>{},useLibrary:()=>l,usePlayer:()=>player,getWorkspace:()=>({cover:key=>'/api/artwork/'+key}),libraryPositions:createLibraryPositions(),fetchLibraryPages,query,api:async path=>{requests.push(path);return path.startsWith('/artists/')?response(7):{items:[{id:'x'},{id:'y'},{id:'z'}],total:3}}},'{load,detail,artist,sort,primary,appearances,favorites,listLink,trackLink,favoriteLink,photo,photoFailed,playArtist,playFavorite}')
 await state.load();assert.equal(state.artist.value.id,7);assert.deepEqual(state.primary.value.map(a=>a.id),['b','a','c']);state.sort.value='asc';assert.deepEqual(state.primary.value.map(a=>a.id),['a','b','c']);state.sort.value='name';assert.deepEqual(state.primary.value.map(a=>a.id),['b','a','c'])
 assert.deepEqual(state.listLink.value,{path:'/artists',query:{scope:'all'}});assert.deepEqual(state.trackLink.value,{path:'/tracks',query:{artist_id:'7'}});assert.deepEqual(state.favoriteLink.value,{path:'/tracks',query:{artist_id:'7',favorite:'1'}})
 assert.equal(state.photo.value,'/api/artwork/artist-photo-hero');state.photoFailed.value=true;assert.equal(state.photo.value,'');await state.load();assert.equal(state.photo.value,'/api/artwork/artist-photo-hero')
 await state.playArtist();assert.match(requests.at(-1),/artist_id=7/);assert.deepEqual(plays[0][0].map(x=>x.id),['x','y','z']);state.playFavorite(1);assert.equal(plays[1][1],1);player.current={id:'y'};player.playing=true;state.playFavorite(1);assert.equal(plays[2],'toggle');assert.deepEqual(errors,[])
 assert.match(text,/<AlbumCard v-for="album in primary"/);assert.match(text,/<AlbumCard v-for="album in appearances"/);assert.match(text,/<TrackCollectionActions :track="track" compact/);assert.match(text,/\(\)=>l\.collectionRevision/)
 const list=await src('features/library/LibraryView.vue'),card=await src('features/library/components/ArtistCard.vue'),main=await src('app/router.js')
 assert.match(list,/:filter-groups="artistFilters"/);assert.match(list,/scope:m==='artists'&&preferences.value.scope==='all'\?'all':undefined,q:q.value,pinned:/);assert.match(card,/path:\(role==='composer'\?'\/composers\/':'\/artists\/'\)\+artist.id/);assert.match(main,/path:'\/artists\/:id'/)
})

test('artist navigation ignores stale responses and stops pending playback on unmount',async()=>{
 const text=await src('features/library/ArtistDetailView.vue'),route={fullPath:'/artists/7',params:{id:'7'},query:{}},pending=[],plays=[];let unmount
 const state=instantiate(text,{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:f=>unmount=f,onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>({}),browserStorage:()=>null,readListFilters:()=>({}),saveListFilters:()=>{},useLibrary:()=>({fail:e=>{throw e}}),usePlayer:()=>({playList:a=>plays.push(a)}),getWorkspace:()=>({cover:()=>''}),libraryPositions:createLibraryPositions(),fetchLibraryPages,query,api:(path,method,data,signal)=>new Promise(resolve=>pending.push({path,signal,resolve}))},'{load,detail,playArtist}')
 const old=state.load();route.fullPath='/artists/8';route.params.id='8';const current=state.load();assert.equal(pending[0].signal.aborted,true);pending[1].resolve(response(8));await current;pending[0].resolve(response(7));await old;assert.equal(state.detail.value.artist.id,8)
 const playing=state.playArtist();unmount();pending[2].resolve({items:[{id:'x'}],total:1});await playing;assert.deepEqual(plays,[])
})

test('shared album card collects all tracks using the same pagination utility',async()=>{
 const text=await src('features/library/components/AlbumCard.vue'),selected=[],requests=[],played=[],errors=[];let dispose,release,fail=false
 const state=instantiate(text,{ref,onBeforeUnmount:f=>dispose=f,defineProps:()=>({album:{id:'album'}}),useLibrary:()=>({choose:x=>selected.push(x),fail:e=>errors.push(e.message)}),usePlayer:()=>({playList:x=>played.push(x)}),fetchLibraryPages,query,api:async path=>{const offset=Number(new URLSearchParams(path.split('?')[1]).get('offset'));requests.push(offset);if(release)await new Promise(r=>release=r);if(fail)throw Error('read failed');return {items:Array.from({length:offset?1:1000},(_,i)=>({id:i+offset})),total:1001}}},'{albumAction,pending}')
 const add=state.albumAction('add');assert.equal(state.pending.value,'add');await state.albumAction('add');await state.albumAction('play');await add;assert.deepEqual(requests,[0,1000]);assert.equal(selected[0].length,1001);assert.deepEqual(played,[]);assert.equal(state.pending.value,'')
 await state.albumAction('play');assert.deepEqual(requests,[0,1000,0,1000]);assert.equal(played[0].length,1001)
 fail=true;await state.albumAction('add');assert.deepEqual(errors,['read failed']);assert.equal(state.pending.value,'');fail=false
 release=true;const stale=state.albumAction('play');dispose();release();await stale;assert.equal(played.length,1)
 assert.match(text,/<div class="artwrap"><RouterLink[\s\S]*<\/RouterLink><button type="button" class="cover-play"/);assert.match(text,/:aria-busy="pending==='add'"/);assert.match(text,/:disabled="!!pending"/)
 assert.match(await src('features/library/LibraryView.vue'),/<AlbumCard v-for="a in items"/)
})

test('artist discovery uses independent scope and star groups in the shared menu',async()=>{
 const list=await src('features/library/LibraryView.vue'),menu=await src('shared/ui/TrackFilterMenu.vue')
 assert.doesNotMatch(list,/artist-scope-switch/)
 assert.match(list,/:filter-groups="artistFilters"/)
 assert.match(list,/key:'scope'.*label:'全部艺术家'/)
 assert.match(list,/key:'pinned'.*label:'仅收藏（置顶）'/)
 assert.match(menu,/choose\(group.key,option.value\)/)
})

test('library preferences stay out of navigation and contextual filters never overwrite them',async()=>{
 const text=await src('features/library/LibraryView.vue'),card=await src('features/library/components/ArtistCard.vue'),calls=[],requests=[],data=new Map(),storage={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)}
 saveListFilters(storage,'/artists',{scope:'all',pinned:'1',sort:'plays'});saveListFilters(storage,'/albums',{sort:'recent'})
 const route={path:'/artists',fullPath:'/artists',query:{},params:{}}
 const router={push:x=>calls.push(x),replace:x=>calls.push(x)}
 let onRouteChange
 const vm=instantiate(text,{ref,computed,watch:(source,cb,opts)=>{if(opts?.immediate)onRouteChange=cb},nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>router,usePlayer:()=>({}),useLibrary:()=>({}),useExtensions:()=>null,getWorkspace:()=>({}),browserStorage:()=>storage,initialListFilters,canSaveListFilters,saveListFilters,libraryPositions:createLibraryPositions(),fetchLibraryPages,query,trackSortOptions,favoriteSortOption,api:async path=>{requests.push(path);return (path.startsWith('/artists')||path.startsWith('/composers'))?[{id:1,name:'Aimer'}]:{items:[{id:'a'}],total:1}}},'{load,search,setFilter,filter,items,albumSortOptions,artistSortOptions,sort,preferences}')
 await vm.load();assert.match(requests.at(-1),/scope=all/);assert.match(requests.at(-1),/sort=plays/)
 vm.filter.value='UBIQUE';vm.search();assert.deepEqual(calls.at(-1),{path:'/artists',query:{q:'UBIQUE'}})
 route.query={q:'UBIQUE'};route.fullPath='/artists?q=UBIQUE';onRouteChange();await vm.load();assert.match(requests.at(-1),/scope=all/);assert.match(requests.at(-1),/q=UBIQUE/)
 vm.setFilter('scope','');assert.equal(readListFilters(storage,'/artists').scope,'all');assert.equal(calls.length,1)
 route.path='/albums';route.fullPath='/albums';route.query={};onRouteChange();await vm.load();assert.match(requests.at(-1),/sort=recent/)
 assert.deepEqual(vm.albumSortOptions.map(x=>x.value),['','album','recent']);vm.setFilter('sort','album');assert.equal(readListFilters(storage,'/albums').sort,'album');assert.equal(calls.length,1)
 route.path='/tracks';route.query={artist_id:'7',favorite:'1'};route.fullPath='/tracks?artist_id=7&favorite=1';onRouteChange();await vm.load();vm.setFilter('sort','title');assert.deepEqual(readListFilters(storage,'/tracks'),{});assert.match(requests.at(-1),/sort=title/)
 route.path='/composers';route.fullPath='/composers';route.query={};onRouteChange();await vm.load();assert.equal(vm.artistSortOptions.value.at(-1).label,'作品数量降序');vm.setFilter('sort','count');await vm.load();assert.match(requests.at(-1),/\/composers\?.*sort=count/);assert.equal(readListFilters(storage,'/composers').sort,'count');assert.equal(readListFilters(storage,'/artists').sort,'plays')
 route.path='/artists';route.fullPath='/artists';onRouteChange();await vm.load();assert.equal(vm.artistSortOptions.value.at(-1).label,'专辑数量降序');vm.setFilter('sort','count');await vm.load();assert.match(requests.at(-1),/\/artists\?.*sort=count/);assert.equal(readListFilters(storage,'/artists').sort,'count')
 assert.match(text,/<TrackFilterMenu v-if="mode==='albums'" :sort="sort" :sort-options="albumSortOptions"/)
 assert.match(card,/html\[data-theme="light"\] \.artist-pin\{border-color:var\(--accent\)\}/)
})

test('artist album sort is remembered per artist without issuing another detail request',async()=>{
 const text=await src('features/library/ArtistDetailView.vue'),data=new Map(),storage={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)},route={fullPath:'/artists/7',params:{id:'7'},query:{}},calls=[],watches=[]
 const init=()=>instantiate(text,{ref,computed,watch:(source,cb,opts)=>{watches.push([source,cb]);if(opts?.immediate&&typeof source==='function')cb(source())},nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>({}),browserStorage:()=>storage,readListFilters,saveListFilters,useLibrary:()=>({}),usePlayer:()=>({}),getWorkspace:()=>({}),libraryPositions:createLibraryPositions(),fetchLibraryPages,query,api:async path=>{calls.push(path);return response(7)}},'{sort,setSort}')
 const view=init();assert.equal(view.sort.value,'desc');view.setSort('asc');assert.equal(init().sort.value,'asc');route.params.id='8';assert.equal(init().sort.value,'desc');route.params.id='7';const again=init();assert.equal(again.sort.value,'asc');again.setSort('desc');assert.equal(init().sort.value,'desc');assert.deepEqual(calls,[])
})

test('track results random selection keeps active filters without collecting all pages',async()=>{
 const text=await src('features/library/LibraryView.vue'),rows=Array.from({length:1205},(_,i)=>({id:String(i)})),route={path:'/tracks',query:{},fullPath:'/tracks',params:{}},requests=[],plays=[],data=new Map(),storage={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)}
 saveListFilters(storage,'/tracks',{sort:'title',favorite:'1'})
 let release;const player={playList:(...args)=>plays.push(args),startRandom:async(selection,current,loaded)=>{await new Promise(resolve=>release=resolve);if(current())plays.push([selection,loaded])}}
 const vm=instantiate(text,{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>({}),usePlayer:()=>player,useLibrary:()=>({fail:e=>{throw e}}),useExtensions:()=>null,getWorkspace:()=>({}),browserStorage:()=>storage,initialListFilters,canSaveListFilters,saveListFilters,libraryPositions:createLibraryPositions(),fetchLibraryPages,query,trackSortOptions,favoriteSortOption,api:async path=>{requests.push(path);const q=new URLSearchParams(path.split('?')[1]),offset=Number(q.get('offset')),limit=Number(q.get('limit'));return {items:rows.slice(offset,offset+limit),total:rows.length}}},'{load,action,items}')
 await vm.load();assert.equal(vm.items.value.length,100);const before=requests.length;const random=vm.action('shuffle');release();await random;assert.deepEqual(plays[0],[{q:'',artist_id:'',source:'',favorite:true},null]);assert.equal(requests.length,before)
 await vm.action('play');assert.equal(plays[1][0].length,1205);assert.equal(plays[1][1],0);assert.equal(plays[1][2],false);assert.ok(requests.every(p=>p.includes('favorite=1')&&p.includes('sort=title')))
 const obsolete=vm.action('shuffle');route.fullPath='/albums';release();await obsolete;assert.equal(plays.length,2)
 const split=await src('shared/ui/PlayMenu.vue'),playlist=await src('features/collections/PlaylistsView.vue');assert.match(split,/label:'随机播放'/);assert.match(split,/:icon="ChevronDown"/);assert.match(playlist,/@shuffle="shufflePlaylist"/);assert.match(playlist,/p.startRandom\(\{playlist:selected,favorite\}/);assert.equal((text.match(/<PlayMenu /g)||[]).length,1)
})


test('artist detail edits only its aliases, preserves draft on conflict and refreshes on success',async()=>{
 const text=await src('features/library/ArtistDetailView.vue'),route={fullPath:'/artists/7',params:{id:'7'},query:{}},calls=[],notices=[],routes=[];let reject=true,active=true,merge=false
 const l={revision:0,scan:{running:false},refresh:async()=>l.revision++,notify:v=>notices.push(v),fail:e=>{throw e}}
 const vm=instantiate(text,{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>({replace:async v=>routes.push(v)}),browserStorage:()=>null,readListFilters:()=>({}),saveListFilters:()=>{},useLibrary:()=>l,usePlayer:()=>({}),getWorkspace:()=>({cover:()=>''}),libraryPositions:createLibraryPositions(),fetchLibraryPages,query,api:async(path,method,data)=>{calls.push([path,method,data]);if(method==='PUT'){if(reject)throw new Error('Alias conflict');if(merge&&data.aliases.includes('sana')&&!data.confirmed_merges)return {merge_required:['sana'],merge_plan:{signature:'merge-token',groups:[]}};return {aliases:[...data.aliases],active}}const r=response(7);r.artist.aliases=['Sana'];return r}},'{load,...aliasState}')
 await vm.load();vm.artistAction('pin',key=>assert.equal(key,'pin'));vm.artistAction('aliases');assert.deepEqual(vm.aliasDraft.value,['Sana']);assert.equal(vm.aliasOpen.value,true)
 vm.aliasInput.value=' サナ ';vm.addAlias();assert.deepEqual(vm.aliasDraft.value,['Sana','サナ']);vm.aliasInput.value='Sana';vm.addAlias();assert.equal(vm.aliasDraft.value.length,2)
 await vm.saveAliases();assert.equal(vm.aliasError.value,'Alias conflict');assert.equal(vm.aliasOpen.value,true);assert.equal(l.revision,0)
 reject=false;await vm.saveAliases();assert.deepEqual(calls.at(-1),['/artists/7/aliases','PUT',{aliases:['Sana','サナ']}]);assert.equal(vm.aliasOpen.value,false);assert.equal(l.revision,1);assert.equal(notices.length,1)
 vm.artistAction('aliases');merge=true;vm.aliasDraft.value=['sana','锁那'];await vm.saveAliases();assert.deepEqual(vm.aliasMerges.value,['sana']);assert.equal(vm.aliasOpen.value,true);assert.equal(l.revision,1);assert.equal(notices.length,1)
 vm.removeAlias(1);assert.deepEqual(vm.aliasMerges.value,[]);await vm.saveAliases();assert.deepEqual(vm.aliasMerges.value,['sana']);await vm.saveAliases();assert.deepEqual(calls.at(-1),['/artists/7/aliases','PUT',{aliases:['sana'],confirmed_merges:{signature:'merge-token',choices:{}}}]);assert.equal(vm.aliasOpen.value,false);assert.equal(l.revision,2)
 vm.artistAction('aliases');vm.aliasDraft.value=[];active=false;await vm.saveAliases();assert.deepEqual(routes,[{path:'/artists',query:{}}]);assert.equal(l.revision,3)
})

test('album footer uses full duration and count from unfiltered aggregation',async()=>{
 const text=await src('features/library/LibraryView.vue'),route={path:'/albums/one',params:{id:'one'},query:{},fullPath:'/albums/one'},calls=[]
 const vm=instantiate(text,{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>({}),usePlayer:()=>({}),useLibrary:()=>({}),useExtensions:()=>null,getWorkspace:()=>({}),browserStorage:()=>null,initialListFilters,canSaveListFilters,saveListFilters,libraryPositions:createLibraryPositions(),fetchLibraryPages,query,trackSortOptions,favoriteSortOption,api:async path=>{calls.push(path);return {items:[{id:'a',album_id:'one',duration:120}],total:1,year:'2025',album_summary:{count:11,duration:2129}}}},'{load,album,total,setFilter}')
 await vm.load();assert.deepEqual(vm.album.value.summary,{count:11,duration:2129});assert.equal(vm.total.value,1);assert.match(calls[0],/album=one&limit=1/)
 assert.match(text,/<p class="hero-meta">{{album.source}}<template v-if="album.effective_album_meta\?\.meta\?\.genre\?\.length">.*?album.effective_album_meta.meta.genre.join/ );assert.match(text,/<footer[^>]*class="album-detail-footer muted">[\s\S]*?albumHeader.summary.count[\s\S]*?albumDuration\(albumHeader.summary.duration\)[\s\S]*?albumHeader.effective_album_meta.meta.copyright/);assert.ok(text.indexOf('<footer v-if=')>text.indexOf('class="btn load-more"'));assert.doesNotMatch(text,/<span class="track-heading-count">{{album.summary/);assert.equal(albumDuration(7545),'2小时5分钟');assert.equal(albumDuration(5040),'1小时24分钟');assert.equal(albumDuration(2129),'35分钟');assert.equal(albumDuration(59),'59秒');assert.equal(albumDuration(3600),'1小时0分钟');assert.equal(albumDuration(0),'0秒');assert.equal(time(7545),'125:45')
})

test('composer detail reuses artist page with composer-only filters and navigation',async()=>{
 const text=await src('features/library/ArtistDetailView.vue'),requests=[],played=[],route={meta:{personRole:'composer'},fullPath:'/composers/7',params:{id:'7'},query:{}},l={fail:e=>{throw e}}
 const state=instantiate(text,{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>({}),browserStorage:()=>null,readListFilters:()=>({}),saveListFilters:()=>{},useLibrary:()=>l,usePlayer:()=>({playList:items=>played.push(items)}),getWorkspace:()=>({cover:key=>key}),libraryPositions:createLibraryPositions(),fetchLibraryPages,query,api:async path=>{requests.push(path);return path.startsWith('/composers/')?{...response(7),artist:{id:7,name:'TK',count:2,cover:null,photo:null},appearances:[]}:{items:[{id:'a'},{id:'b'}],total:2}}},'{load,artist,listLink,trackLink,favoriteLink,photo,background,playArtist}')
 await state.load();assert.equal(requests[0],'/composers/7');assert.deepEqual(state.listLink.value,{path:'/composers',query:{}});assert.deepEqual(state.trackLink.value,{path:'/tracks',query:{composer_id:'7'}});assert.deepEqual(state.favoriteLink.value,{path:'/tracks',query:{composer_id:'7',favorite:'1'}});assert.equal(state.photo.value,'');assert.equal(state.background.value,'');await state.playArtist();assert.match(requests.at(-1),/composer_id=7/);assert.doesNotMatch(requests.at(-1),/artist_id/);assert.equal(played[0].length,2)
 const list=await src('features/library/LibraryView.vue'),card=await src('features/library/components/ArtistCard.vue'),main=await src('app/router.js'),cover=await src('features/library/components/Cover.vue'),playback=await src('features/playback/components/TrackCreditsPanel.vue')
 assert.match(main,/path:'\/composers\/:id',component:\(\)=>import\('\.\.\/features\/library\/ArtistDetailView.vue'\)/);assert.match(list,/v-else-if="peopleListing" class="artist-grid"><ArtistCard/);assert.match(card,/:person="role==='composer'"/);assert.match(cover,/person\?UserRound:Disc3/);assert.match(playback,/role==='Composer'&&composerLink\(value\)/)
})


test('album list uses its own favorite filter and detail heart does not change track filtering',async()=>{
 const text=await src('features/library/LibraryView.vue'),route={path:'/albums',params:{},query:{},fullPath:'/albums'},calls=[],data=new Map(),storage={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)},l={albumFavorites:['one'],favoriteBusy:{},albumFavoriteBusy:{},revision:0,collectionRevision:0,albumFavoriteRevision:0,fail:e=>{throw e}}
 saveListFilters(storage,'/albums',{favorite:'1',sort:'recent'})
 const vm=instantiate(text,{ref,computed,watch:()=>{},nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>({}),usePlayer:()=>({}),useLibrary:()=>l,useExtensions:()=>null,getWorkspace:()=>({}),browserStorage:()=>storage,initialListFilters,canSaveListFilters,saveListFilters,libraryPositions:createLibraryPositions(),fetchLibraryPages,query,trackSortOptions,favoriteSortOption,api:async path=>{calls.push(path);return {items:[{id:'a',album_id:'one'}],total:1}}},'{load,albumLiked,albumFilters,preferences,setFilter}')
 await vm.load();assert.match(calls[0],/^\/albums\?/);assert.match(calls[0],/favorite=1/);assert.match(calls[0],/sort=recent/);assert.equal(vm.albumFilters.value[0].value,'1')
 route.path='/albums/one';route.fullPath=route.path;route.params.id='one';vm.preferences.value=initialListFilters(storage,route);await vm.load();assert.equal(vm.albumLiked.value,true);assert.match(calls.at(-1),/^\/tracks\?/);assert.doesNotMatch(calls.at(-1),/favorite=1/);assert.deepEqual(readListFilters(storage,'/albums/one'),{})
 assert.match(text,/<button class="btn primary" @click="action\('play'\)">[\s\S]*?<IconButton :icon="Heart" class="album-favorite-button favorite-action"[\s\S]*?@click="l.toggleAlbumFavorite\(route.params.id\)"\/><UiActionMenu/);assert.match(text,/:filter-groups="albumFilters"/)
})


test('release grouping remembers preference while retaining eligibility, complete coverage and album order',async()=>{
 const text=await src('features/library/ArtistDetailView.vue'),route={fullPath:'/artists/7',params:{id:'7'},query:{},meta:{}},watches=[],calls=[],data=new Map(),storage={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)}
 const vm=instantiate(text,{ref,computed,watch:(source,callback)=>watches.push([source,callback]),nextTick:async()=>{},onBeforeUnmount:()=>{},onBeforeRouteLeave:()=>{},onBeforeRouteUpdate:()=>{},useRoute:()=>route,useRouter:()=>({}),browserStorage:()=>storage,readListFilters:()=>({}),saveListFilters:()=>{},useLibrary:()=>({}),usePlayer:()=>({}),getWorkspace:()=>({}),libraryPositions:createLibraryPositions(),fetchLibraryPages,query,api:async path=>{calls.push(path);return response(7)}},'{detail,primary,sort,groupByReleaseType,releaseGroups,canGroupByReleaseType,appearances,peoplePath,toggleReleaseGrouping}')
 const set=types=>{vm.detail.value={...response(7),primary:types.map((release_type,i)=>({id:String(i),album:String.fromCharCode(90-i),year:String(2020+i),release_type}))}}
 const cases=[[],[null],['Album'],[null,null,null],['Album',null,null],['Album','Album',null],['Album','Album','Album'],['Album','Single','EP'],Array(10).fill(null),['Album',...Array(9).fill(null)],[...Array(5).fill('Album'),...Array(5).fill(null)],Array(10).fill('Album'),['Album','Single','EP','Compilation','Album','Album','Single','EP','Single','Compilation'],['invalid',null,'Album']]
 const expected=[false,false,false,false,true,true,false,true,false,true,true,false,true,true]
 for(const [i,types] of cases.entries()){
  set(types);assert.equal(vm.canGroupByReleaseType.value,expected[i],JSON.stringify(types))
  assert.equal(vm.releaseGroups.value.flatMap(g=>g.albums).length,types.length)
  assert.equal(new Set(vm.releaseGroups.value.flatMap(g=>g.albums.map(a=>a.id))).size,types.length)
  for(const sort of ['desc','asc','name']){vm.sort.value=sort;for(const group of vm.releaseGroups.value)assert.deepEqual(group.albums,vm.primary.value.filter(a=>group.albums.includes(a)))}
 }
 set(['Single',null,'Album','Compilation','EP','Album']);assert.deepEqual(vm.releaseGroups.value.map(g=>g.type),['Album','EP','Single','Compilation','']);assert.equal(vm.groupByReleaseType.value,false)
 vm.toggleReleaseGrouping();set(['Album','EP']);assert.equal(vm.groupByReleaseType.value,true);assert.equal(data.get('resonance.artistReleaseGrouping'),'true')
 vm.detail.value=null;assert.equal(vm.groupByReleaseType.value,true);assert.equal(vm.canGroupByReleaseType.value,false)
 set(['Album','Album']);assert.equal(vm.canGroupByReleaseType.value,false);vm.toggleReleaseGrouping();assert.equal(vm.groupByReleaseType.value,true)
 set(['Album','Single']);route.params.id='8';assert.equal(vm.groupByReleaseType.value,true);assert.equal(vm.canGroupByReleaseType.value,true)
 route.meta.personRole='composer';assert.equal(vm.canGroupByReleaseType.value,false);assert.deepEqual(vm.releaseGroups.value,[]);assert.deepEqual(vm.appearances.value.map(a=>a.id),['d']);assert.deepEqual(calls,[]);assert.equal(vm.groupByReleaseType.value,true);vm.toggleReleaseGrouping();assert.equal(data.get('resonance.artistReleaseGrouping'),'true');route.meta.personRole=undefined;vm.toggleReleaseGrouping();assert.equal(data.get('resonance.artistReleaseGrouping'),'false')
 assert.match(text,/v-if="canGroupByReleaseType"[^>]*aria-pressed="groupByReleaseType"/);assert.match(text,/v-if="groupByReleaseType&&canGroupByReleaseType"/);assert.match(text,/<AlbumCard v-for="album in group.albums"/);assert.match(text,/<AlbumCard v-for="album in primary"/)
})
