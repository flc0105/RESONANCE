import test from 'node:test'
import assert from 'node:assert/strict'
import {playbackPersistence,rememberFolder,folderRedirect,clearFolder,readPanel,savePanel,readHomePanel,saveHomePanel,initialListFilters,canSaveListFilters,withoutListSort,readListFilters,saveListFilters,readAlbumTrackView,saveAlbumTrackView,readTrackColumns,saveTrackColumns,TRACK_TABLE_COLUMN_IDS} from '../../../frontend/src/app/session/session-state.js'
const storage=()=>{const m=new Map();return {getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k),m}}
const a={id:'a',library_id:'A',title:'A',duration:300,added_at:1600000000123,codec:'FLAC',tags:[['ARTIST','A']],url:'private'},b={id:'b',library_id:'B',title:'B',duration:180}
test('queue, duplicates, cursor, modes survive reload; resource URLs and raw tags are excluded',()=>{
 const s=storage(),p=playbackPersistence(s),state={queue:[a,b,a],index:2,position:13.5,shuffle:true,repeat:'all'}
 p.saveQueue(state);p.savePosition({...state,position:52.25});const restored=playbackPersistence(s).load()
 assert.deepEqual(restored.queue.map(t=>t.id),['a','b','a']);assert.equal(restored.index,2);assert.equal(restored.position,52.25);assert.equal(restored.shuffle,true);assert.equal(restored.repeat,'all');assert.equal(restored.queue[0].added_at,1600000000123);assert.equal('tags'in restored.queue[0],false);assert.equal('url'in restored.queue[0],false)
})
test('queue edit resets checkpoint; stale revision cannot override new selection',()=>{
 const s=storage(),p=playbackPersistence(s),state={queue:[a,b],index:0,position:20,repeat:'off'};p.saveQueue(state);p.savePosition({...state,position:99});const old=s.getItem('resonance.playback.position.v1');p.saveQueue({...state,index:1,position:0});s.setItem('resonance.playback.position.v1',old);assert.equal(playbackPersistence(s).load().position,0)
})
test('queue without current, clear, invalid or unavailable storage',()=>{
 const s=storage(),p=playbackPersistence(s);p.saveQueue({queue:[a],index:-1,position:100});assert.equal(p.load().index,-1);assert.equal(p.load().position,0);p.saveQueue({queue:[],index:-1,position:0});assert.equal(p.load(),null);s.setItem('resonance.playback.v1','{');assert.equal(p.load(),null);assert.equal(playbackPersistence(null).load(),null);playbackPersistence(null).saveQueue({queue:[a],index:0,position:1})
})
test('checkpoint clamps to duration and negative positions',()=>{const p=playbackPersistence(storage());p.saveQueue({queue:[a],index:0,position:-20});assert.equal(p.load().position,0);p.savePosition({queue:[a],index:0,position:1000});assert.equal(p.load().position,300)})
test('folder navigation remembers last explicit directory, root navigation and other routes',()=>{const s=storage();rememberFolder(s,{path:'/folders',query:{library_id:'r',path:'日本語/Album'}});assert.deepEqual(folderRedirect(s,{path:'/folders',query:{}}),{path:'/folders',query:{library_id:'r',path:'日本語/Album'}});assert.equal(folderRedirect(s,{path:'/folders',query:{library_id:'r'}}),null);rememberFolder(s,{path:'/albums',query:{}});assert.equal(folderRedirect(s,{path:'/folders',query:{}}).query.path,'日本語/Album');rememberFolder(s,{path:'/folders',query:{library_id:'other'}});assert.deepEqual(folderRedirect(s,{path:'/folders',query:{}}).query,{library_id:'other',path:''});clearFolder(s);assert.equal(folderRedirect(s,{path:'/folders',query:{}}),null)})
test('global right panel preference defaults visible, remembers hidden, handles blocked storage',()=>{const s=storage();assert.equal(readPanel(s),true);savePanel(s,false);assert.equal(readPanel(s),false);savePanel(s,true);assert.equal(readPanel(s),true);assert.equal(readPanel(null),true);savePanel(null,false)})

const route=(path,query={})=>({path,query})
test('only browser preferences survive re-entry; searches and contextual links never save',()=>{
 const s=storage();saveListFilters(s,'/tracks',{q:'日本語',sort:'plays',favorite:'1'});saveListFilters(s,'/artists',{scope:'all',pinned:'1',sort:'plays'})
 assert.deepEqual(readListFilters(s,'/tracks'),{favorite:'1',sort:'plays'})
 assert.deepEqual(initialListFilters(s,route('/tracks',{q:'new'})),{favorite:'1',sort:'plays'})
 assert.deepEqual(initialListFilters(s,route('/tracks',{source:'mora'})),{})
 assert.deepEqual(initialListFilters(s,route('/tracks',{artist_id:'7',favorite:'1'})),{favorite:'1'})
 for(const query of [{q:'new'},{artist_id:'7'},{source:'mora'},{favorite:'1'}])assert.equal(canSaveListFilters(route('/tracks',query)),false)
 assert.equal(canSaveListFilters(route('/tracks')),true);assert.equal(canSaveListFilters(route('/sources')),false)
 assert.deepEqual(withoutListSort(route('/tracks',{q:'new',sort:'recent'})),{path:'/tracks',query:{q:'new'},hash:'',replace:true})
 assert.equal(withoutListSort(route('/tracks',{q:'new'})),null);assert.equal(withoutListSort(route('/folders',{sort:'recent'})),null)
 saveListFilters(s,'/tracks',{sort:'',favorite:''});assert.deepEqual(readListFilters(s,'/tracks'),{})
})
test('per-entity preferences are independent and never evict main pages',()=>{
 const s=storage();saveListFilters(s,'/albums',{sort:'recent',favorite:'1'});saveListFilters(s,'/artists/7',{sort:'asc'});saveListFilters(s,'/playlists/1',{favorite:'1',sort:'recent'})
 for(let i=0;i<150;i++)saveListFilters(s,'/albums/'+i,{favorite:'1'})
 assert.deepEqual(readListFilters(s,'/albums'),{favorite:'1',sort:'recent'});assert.deepEqual(readListFilters(s,'/artists/7'),{sort:'asc'});assert.deepEqual(readListFilters(s,'/playlists/1'),{favorite:'1',sort:'recent'});assert.deepEqual(readListFilters(s,'/playlists/2'),{})
})
test('filter persistence tolerates malformed and unavailable storage',()=>{
 const s=storage();s.setItem('resonance.listFilters','{');assert.deepEqual(initialListFilters(s,route('/tracks')),{})
 saveListFilters(s,'/tracks',{sort:['x'],q:'ok',unknown:'no'});assert.deepEqual(readListFilters(s,'/tracks'),{})
 saveListFilters(null,'/tracks',{sort:'title'});assert.deepEqual(readListFilters(null,'/tracks'),{})
})
test('home panel defaults hidden and persists independently of the ordinary right panel',()=>{
 const s=storage();assert.equal(readHomePanel(s),false);assert.equal(readPanel(s),true)
 saveHomePanel(s,true);savePanel(s,false);assert.equal(readHomePanel(s),true);assert.equal(readPanel(s),false)
 saveHomePanel(s,false);assert.equal(readPanel(s),false);assert.equal(readHomePanel(s),false);assert.equal(readHomePanel(null),false);saveHomePanel(null,true)
})

test('failed replacement keeps last committed queue and checkpoint; new cursor cannot contaminate old revision',()=>{
 const s=storage(),p=playbackPersistence(s),state={queue:[a,b],index:0,position:5,repeat:'off'}
 p.saveQueue(state);p.savePosition({...state,index:1,position:42});const before=new Map(s.m),set=s.setItem
 s.setItem=(k,v)=>{if(k==='resonance.playback.v1')throw new Error('QuotaExceededError');set(k,v)}
 assert.equal(p.saveQueue({...state,queue:[b,a],index:0}),false);p.savePosition({...state,index:0,position:99});assert.deepEqual(s.m,before)
 const restored=playbackPersistence(s).load();assert.equal(restored.queue[restored.index].id,'b');assert.equal(restored.position,42)
 s.setItem=set;p.saveQueue({...state,index:0,position:0});assert.equal(playbackPersistence(s).load().index,0)
})
test('cursor, repeat and listening checkpoint changes do not rewrite queue payload',()=>{
 const s=storage(),p=playbackPersistence(s),state={queue:[a,b],index:0,position:3,repeat:'off',shuffle:true,shuffleOrder:[0,1],shuffleCursor:0,rollingSelection:{favorite:true},rollingTotal:1500,rollingRecent:['a']}
 p.saveQueue(state);const snapshot=s.getItem('resonance.playback.v1');p.savePosition({...state,index:1,shuffleCursor:1,repeat:'one',position:20,rollingRecent:['a','b']},{trackId:'b',id:'12345678-1234-1234-1234-123456789abc'})
 assert.equal(s.getItem('resonance.playback.v1'),snapshot);const saved=playbackPersistence(s).load();assert.equal(saved.index,1);assert.equal(saved.shuffleCursor,1);assert.equal(saved.position,20);assert.equal(saved.repeat,'one');assert.equal(saved.listening.trackId,'b');assert.deepEqual(saved.rollingSelection,{favorite:true});assert.deepEqual(saved.rollingRecent,['a','b']);assert.equal(saved.rollingTotal,1500)
})

test('library_id is persisted and obsolete queue shape is discarded',()=>{const s=storage(),p=playbackPersistence(s);p.saveQueue({queue:[a],index:0});assert.equal(p.load().queue[0].library_id,'A');const d=JSON.parse(s.getItem('resonance.playback.v1'));d.queue=[{id:'old',root:'A'}];s.setItem('resonance.playback.v1',JSON.stringify(d));assert.equal(p.load(),null);assert.equal(s.getItem('resonance.playback.v1'),null)})

test('existing offline downloads need no server library identity; online still does',()=>{
 const s=storage(),offline=()=>playbackPersistence(s,'.offline',{requiresLibrary:false}),old={id:'downloaded',root:'old-library',duration:120};
 const p=offline(),state={queue:[old],index:0,position:2};assert.equal(p.saveQueue(state),true);p.savePosition({...state,position:12});
 const restored=offline().load();assert.equal(restored.queue[0].id,'downloaded');assert.equal(restored.position,12);assert.equal('root' in restored.queue[0],false);assert.equal(playbackPersistence(s).saveQueue(state),false);
})


test('album and ordinary track tables keep independent visible-column preferences',()=>{
 const s=storage(),defaults=['artist','quality','duration','plays']
 assert.equal(readAlbumTrackView(s),'table')
 assert.deepEqual(TRACK_TABLE_COLUMN_IDS,defaults)
 assert.deepEqual(readTrackColumns(s,'album'),defaults)
 assert.deepEqual(readTrackColumns(s,'library'),defaults)
 assert.equal(saveAlbumTrackView(s,'list'),true)
 assert.equal(saveTrackColumns(s,'album',['quality','plays']),true)
 assert.equal(saveTrackColumns(s,'library',['artist']),true)
 assert.equal(readAlbumTrackView(s),'list')
 assert.deepEqual(readTrackColumns(s,'album'),['quality','plays'])
 assert.deepEqual(readTrackColumns(s,'library'),['artist'])
 assert.equal(saveAlbumTrackView(s,'grid'),false)
 assert.equal(saveTrackColumns(s,'search',['artist']),false)
 assert.equal(saveTrackColumns(s,'album',['artist','new-column']),true)
 assert.deepEqual(readTrackColumns(s,'album'),['artist'])
 assert.deepEqual(readTrackColumns(s,'library'),['artist'])
})
test('track display preferences restore current defaults for malformed or unavailable storage',()=>{
 const s=storage(),defaults=['artist','quality','duration','plays']
 s.setItem('resonance.albumTrackView','compact')
 s.setItem('resonance.trackColumns.album','{')
 s.setItem('resonance.trackColumns.library',JSON.stringify(['not-a-column','plays','artist']))
 assert.equal(readAlbumTrackView(s),'table')
 assert.deepEqual(readTrackColumns(s,'album'),defaults)
 assert.deepEqual(readTrackColumns(s,'library'),['artist','plays'])
 assert.equal(readAlbumTrackView(null),'table')
 assert.deepEqual(readTrackColumns(null,'album'),defaults)
 assert.equal(saveAlbumTrackView(null,'list'),false)
 assert.equal(saveTrackColumns(null,'library',[]),false)
})
