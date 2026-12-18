import test from 'node:test'
import assert from 'node:assert/strict'
import {HOME_LAYOUT_KEY,HOME_STATS,HOME_SHELVES,HOME_RANKS,HOME_CHARTS,visibleRanks,toggleRank,moveRank,normalizeHomeLayout,chooseHomeStat,toggleHomeShelf,moveHomeShelf,readHomeLayout,saveHomeLayout} from '../../../frontend/src/features/home/home-layout.js'
import {calendarWeeks,listeningLevel,listeningDayLabel} from '../../../frontend/src/features/home/listening-calendar.js'

test('home layout has four unique slots, six configurable shelves and independent optional regions',()=>{
 const defaults=normalizeHomeLayout();assert.deepEqual(defaults,{shelfOrder:HOME_SHELVES.map(s=>s.id),shelves:['added','played'],stats:['favorites','artists','albums','tracks'],rankOrder:HOME_RANKS.map(r=>r.id),rankEnabled:['artists','albums','tracks'],calendar:false,sources:false,audioSpecs:false})
 assert.equal(HOME_STATS.length,9);assert.equal(HOME_SHELVES.length,6)
 assert.deepEqual(chooseHomeStat(defaults,0,'artists').stats,['artists','favorites','albums','tracks'])
 assert.deepEqual(chooseHomeStat(defaults,1,'duration').stats,['favorites','duration','albums','tracks'])
 assert.deepEqual(normalizeHomeLayout({stats:['size','size','invalid'],rankings:false,calendar:true,sources:'true'}),{shelfOrder:HOME_SHELVES.map(s=>s.id),shelves:['added','played'],stats:['size','favorites','artists','albums'],rankOrder:HOME_RANKS.map(r=>r.id),rankEnabled:['artists','albums','tracks'],calendar:true,sources:false,audioSpecs:false})
 assert.deepEqual(chooseHomeStat(defaults,-1,'size'),defaults)
})
test('home layout save and reset are isolated; storage failure is reported',()=>{
 const map=new Map([['resonance.navigation','keep'],['resonance.mobileNavigation','keep']]),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)}
 const prefs=normalizeHomeLayout({stats:['size','duration','composers','libraries'],rankings:false,calendar:true,sources:true})
 assert.equal(saveHomeLayout(storage,prefs),true);assert.deepEqual(readHomeLayout(storage),prefs)
 assert.equal(saveHomeLayout(storage,normalizeHomeLayout()),true);assert.equal(map.has(HOME_LAYOUT_KEY),false);assert.equal(map.size,2)
 assert.equal(saveHomeLayout(null,prefs),false);assert.deepEqual(readHomeLayout(null),normalizeHomeLayout())
})
test('calendar maps dates into Sunday-first weeks with blank outside-range cells and fixed intensity',()=>{
 const days=Array.from({length:365},(_,i)=>({date:new Date(Date.UTC(2025,11,18+i)).toISOString().slice(0,10),seconds:i}))
 const weeks=calendarWeeks(days);assert.equal(weeks.length,53);assert.equal(weeks[0].days[0],null);assert.equal(weeks[0].days[4].date,'2025-12-18');assert.deepEqual(weeks.flatMap(w=>w.days).filter(Boolean),days)
 assert.equal(weeks[0].month,'12月');assert.ok(weeks.some(w=>w.month==='1月'))
 assert.deepEqual([0,1,1799,1800,3599,3600,10799,10800].map(listeningLevel),[0,1,1,2,2,3,3,4])
 assert.equal(listeningDayLabel({date:'2026-01-01',seconds:3661}),'2026-01-01 · 1 小时 1 分钟 1 秒')
})

test('shelf preferences preserve canonical order, reject unknown ids and never remove the final shelf',()=>{
 const defaults=normalizeHomeLayout()
 assert.deepEqual(normalizeHomeLayout({shelves:[]}).shelves,['added','played'])
 assert.deepEqual(normalizeHomeLayout({shelves:['random','invalid','added','random']}).shelves,['added','random'])
 const one=toggleHomeShelf(defaults,'played',false)
 assert.deepEqual(one.shelves,['added'])
 assert.deepEqual(toggleHomeShelf(one,'added',false),one)
 assert.deepEqual(toggleHomeShelf(one,'invalid',true),one)
 const all=HOME_SHELVES.reduce((layout,item)=>toggleHomeShelf(layout,item.id,true),one)
 assert.deepEqual(all.shelves,HOME_SHELVES.map(s=>s.id))
 const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)}
 assert.ok(saveHomeLayout(storage,one));assert.deepEqual(readHomeLayout(storage),one)
 assert.ok(saveHomeLayout(storage,defaults));assert.deepEqual(readHomeLayout(storage),defaults)
})

test('rank registry supports independent visibility, order and reset; charts default off',()=>{
 const defaults=normalizeHomeLayout();assert.deepEqual(visibleRanks(defaults),['artists','albums','tracks']);assert.equal(HOME_CHARTS.length,3)
 let next=toggleRank(defaults,'artists',false);next=toggleRank(next,'genres',true);next=moveRank(next,'genres',-1);next=moveRank(next,'genres',-1);next=moveRank(next,'genres',-1)
 assert.deepEqual(visibleRanks(next),['genres','albums','tracks']);assert.deepEqual(visibleRanks(normalizeHomeLayout({...next,rankings:false})),['genres','albums','tracks']);assert.equal(Object.hasOwn(normalizeHomeLayout({rankings:false}),'rankings'),false)
 assert.deepEqual(normalizeHomeLayout(next),next)
})

test('shelf order survives toggles and storage; hidden rows keep their positions',()=>{
 let layout=normalizeHomeLayout();layout=moveHomeShelf(layout,'played',-1);assert.deepEqual(layout.shelves,['played','added']);layout=toggleHomeShelf(layout,'played',false);layout=toggleHomeShelf(layout,'played',true);assert.deepEqual(layout.shelves,['played','added']);assert.deepEqual(normalizeHomeLayout(layout),layout);assert.deepEqual(moveHomeShelf(layout,'played',-1),layout)
})

test('genre arcs have valid non-overlapping dash geometry for tiny, full and other segments',async()=>{
 const {genreSegments}=await import('../../../frontend/src/features/home/genre-ring.js');const full=genreSegments([{id:'a',seconds:100,total_seconds:100}]);assert.equal(full[0].dash,'100 0');assert.equal(full[0].offset,0);const rows=genreSegments([{id:'a',seconds:90,total_seconds:100},{id:'b',seconds:4.1},{id:'c',seconds:.1}]);assert.equal(rows.at(-1).name,'其他');assert.ok(Math.abs(rows.reduce((sum,row)=>sum+row.length,0)-100)<1e-8);for(const row of rows){const [dash,gap]=row.dash.split(' ').map(Number);assert.ok(dash>0&&gap>=0);assert.ok(dash>=row.length*.85-1e-9);assert.ok(row.length-dash<=.45+1e-9);assert.ok(Number.isFinite(row.offset))}assert.deepEqual(genreSegments([]),[])
})


test('genre ring keeps uniform narrow gaps and tiny slices for the reported six genres',async()=>{
 const {genreSegments}=await import('../../../frontend/src/features/home/genre-ring.js')
 const rows=[46.8,23.7,19.6,4.9,4.7,.3].map((seconds,i)=>({id:i,seconds,total_seconds:100}))
 let end=0
 for(const row of genreSegments(rows)){
  const dash=Number(row.dash.split(' ')[0]),start=-row.offset
  assert.ok(start>=end-1e-9);assert.ok(dash>0);assert.ok(row.length-dash<=.45+1e-9);end=start+dash
 }
 assert.ok(end<100)
})
