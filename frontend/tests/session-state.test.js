import test from 'node:test'
import assert from 'node:assert/strict'
import {playbackPersistence,rememberFolder,folderRedirect,clearFolder,readPanel,savePanel,readHomePanel,saveHomePanel,rememberListFilters,listFilterRedirect,readListFilters,saveListFilters} from '../src/session-state.js'
const storage=()=>{const m=new Map();return {getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k),m}}
const a={id:'a',title:'A',duration:300,codec:'FLAC',tags:[['ARTIST','A']],url:'private'},b={id:'b',title:'B',duration:180}
test('queue, duplicates, cursor, modes survive reload; resource URLs and raw tags are excluded',()=>{
 const s=storage(),p=playbackPersistence(s),state={queue:[a,b,a],index:2,position:13.5,shuffle:true,repeat:'all'}
 p.saveQueue(state);p.savePosition({...state,position:52.25});const restored=playbackPersistence(s).load()
 assert.deepEqual(restored.queue.map(t=>t.id),['a','b','a']);assert.equal(restored.index,2);assert.equal(restored.position,52.25);assert.equal(restored.shuffle,true);assert.equal(restored.repeat,'all');assert.equal('tags'in restored.queue[0],false);assert.equal('url'in restored.queue[0],false)
})
test('queue edit resets checkpoint; stale revision cannot override new selection',()=>{
 const s=storage(),p=playbackPersistence(s),state={queue:[a,b],index:0,position:20,repeat:'off'};p.saveQueue(state);p.savePosition({...state,position:99});const old=s.getItem('resonance.playback.position.v1');p.saveQueue({...state,index:1,position:0});s.setItem('resonance.playback.position.v1',old);assert.equal(playbackPersistence(s).load().position,0)
})
test('queue without current, clear, invalid or unavailable storage',()=>{
 const s=storage(),p=playbackPersistence(s);p.saveQueue({queue:[a],index:-1,position:100});assert.equal(p.load().index,-1);assert.equal(p.load().position,0);p.saveQueue({queue:[],index:-1,position:0});assert.equal(p.load(),null);s.setItem('resonance.playback.v1','{');assert.equal(p.load(),null);assert.equal(playbackPersistence(null).load(),null);playbackPersistence(null).saveQueue({queue:[a],index:0,position:1})
})
test('checkpoint clamps to duration and negative positions',()=>{const p=playbackPersistence(storage());p.saveQueue({queue:[a],index:0,position:-20});assert.equal(p.load().position,0);p.savePosition({queue:[a],index:0,position:1000});assert.equal(p.load().position,300)})
test('folder navigation remembers last explicit directory, root navigation and other routes',()=>{const s=storage();rememberFolder(s,{path:'/folders',query:{root:'r',path:'日本語/Album'}});assert.deepEqual(folderRedirect(s,{path:'/folders',query:{}}),{path:'/folders',query:{root:'r',path:'日本語/Album'}});assert.equal(folderRedirect(s,{path:'/folders',query:{root:'r'}}),null);rememberFolder(s,{path:'/albums',query:{}});assert.equal(folderRedirect(s,{path:'/folders',query:{}}).query.path,'日本語/Album');rememberFolder(s,{path:'/folders',query:{root:'other'}});assert.deepEqual(folderRedirect(s,{path:'/folders',query:{}}).query,{root:'other',path:''});clearFolder(s);assert.equal(folderRedirect(s,{path:'/folders',query:{}}),null)})
test('global right panel preference defaults visible, remembers hidden, handles blocked storage',()=>{const s=storage();assert.equal(readPanel(s),true);savePanel(s,false);assert.equal(readPanel(s),false);savePanel(s,true);assert.equal(readPanel(s),true);assert.equal(readPanel(null),true);savePanel(null,false)})

const route=(path,query={})=>({path,query})
test('list filters survive re-entry and reload; explicit URL and same-page clear win',()=>{
 const s=storage(),home=route('/home'),tracks=route('/tracks',{q:'日本語',sort:'plays',favorite:'1'})
 rememberListFilters(s,tracks)
 assert.deepEqual(listFilterRedirect(s,route('/tracks'),home),{...tracks,hash:''})
 assert.deepEqual(listFilterRedirect(s,route('/tracks')), {...tracks,hash:''})
 assert.equal(listFilterRedirect(s,route('/tracks',{q:'new'}),home),null)
 assert.equal(listFilterRedirect(s,route('/tracks',{q:''}),home),null)
 assert.equal(listFilterRedirect(s,route('/tracks'),tracks),null)
 rememberListFilters(s,route('/tracks'));assert.equal(listFilterRedirect(s,route('/tracks'),home),null)
})
test('list and entity filter preferences are isolated; contextual links do not pollute the global list',()=>{
 const s=storage(),home=route('/home'),artist=route('/artists',{q:'Aimer',scope:'all',pinned:'1',sort:'plays'}),tracks=route('/tracks',{sort:'title'}),playlist=route('/playlists/1',{sort:'recent',favorite:'1'})
 for(const r of [artist,tracks,route('/albums',{sort:'recent'}),route('/albums/a',{favorite:'1'})])rememberListFilters(s,r)
 saveListFilters(s,playlist.path,playlist.query);saveListFilters(s,'/artists/7',{sort:'asc'})
 rememberListFilters(s,route('/playlists/1'));rememberListFilters(s,route('/artists/7',{scope:'all'}))
 rememberListFilters(s,route('/tracks',{artist_id:'7',favorite:'1'}));rememberListFilters(s,route('/tracks',{source:'mora',sort:'recent'}))
 assert.equal(listFilterRedirect(s,route('/tracks',{artist_id:'7'}),home),null)
 assert.equal(listFilterRedirect(s,route('/tracks',{source:'mora'}),home),null)
 assert.deepEqual(listFilterRedirect(s,route('/tracks'),home).query,tracks.query)
 assert.deepEqual(listFilterRedirect(s,route('/artists'),home).query,artist.query)
 assert.deepEqual(listFilterRedirect(s,route('/artists',{scope:'all'}),route('/artists/7')).query,artist.query)
 assert.deepEqual(readListFilters(s,'/artists/7'),{sort:'asc'})
 assert.deepEqual(readListFilters(s,'/playlists/1'),playlist.query)
 assert.deepEqual(readListFilters(s,'/playlists/2'),{})
 assert.equal(listFilterRedirect(s,route('/playlists/1'),home),null)
 saveListFilters(s,'/playlists/1',{sort:'',favorite:''});assert.deepEqual(readListFilters(s,'/playlists/1'),{})
 assert.deepEqual(listFilterRedirect(s,route('/albums/a'),home).query,{favorite:'1'})
 assert.deepEqual(listFilterRedirect(s,route('/albums'),home).query,{sort:'recent'})
 assert.equal(listFilterRedirect(s,route('/downloads'),home),null)
})
test('filter persistence tolerates malformed and unavailable storage',()=>{
 const s=storage();s.setItem('resonance.listFilters','{');assert.equal(listFilterRedirect(s,route('/tracks')),null)
 rememberListFilters(s,route('/tracks',{sort:['x'],q:'ok',unknown:'no'}));assert.deepEqual(listFilterRedirect(s,route('/tracks')).query,{q:'ok'})
 rememberListFilters(null,route('/tracks',{sort:'title'}));assert.equal(listFilterRedirect(null,route('/tracks')),null)
})
test('home panel defaults hidden and persists independently of the ordinary right panel',()=>{
 const s=storage();assert.equal(readHomePanel(s),false);assert.equal(readPanel(s),true)
 saveHomePanel(s,true);savePanel(s,false);assert.equal(readHomePanel(s),true);assert.equal(readPanel(s),false)
 saveHomePanel(s,false);assert.equal(readPanel(s),false);assert.equal(readHomePanel(s),false);assert.equal(readHomePanel(null),false);saveHomePanel(null,true)
})
