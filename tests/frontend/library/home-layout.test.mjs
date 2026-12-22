import test from 'node:test'
import assert from 'node:assert/strict'
import {readFeatureSource,featureScript} from '../fixtures/feature-page-fixture.mjs'
import {browseLocation} from '../../../frontend/src/features/library/browse-state.js'
import {HOME_LAYOUT_KEY,HOME_STATS,HOME_SHELVES,HOME_RANKS,HOME_CHARTS,HOME_DISTRIBUTIONS,HOME_REGIONS,homeRegions,regionEnabled,visibleHomeRegions,homeDataNeeds,toggleHomeRegion,moveHomeRegion,toggleDistribution,moveDistribution,visibleRanks,toggleRank,moveRank,normalizeHomeLayout,chooseHomeStat,toggleHomeShelf,moveHomeShelf,readHomeLayout,saveHomeLayout} from '../../../frontend/src/features/home/home-layout.js'
import {calendarWeeks,listeningLevel,listeningDayLabel} from '../../../frontend/src/features/home/listening-calendar.js'

test('home layout has four unique slots, six configurable shelves and independent optional regions',()=>{
 const defaults=normalizeHomeLayout();assert.deepEqual(defaults,{regionOrder:['stats','shelves','listening','calendar','distribution'],listening:true,distribution:true,distributionOrder:HOME_DISTRIBUTIONS.map(s=>s.id),shelfOrder:HOME_SHELVES.map(s=>s.id),shelves:['added','played'],stats:['favorites','artists','albums','tracks'],rankOrder:HOME_RANKS.map(r=>r.id),rankEnabled:['artists','albums','tracks'],calendar:false,sources:true,audioSpecs:true,libraryGenres:true})
 assert.equal(HOME_STATS.length,9);assert.equal(HOME_SHELVES.length,6)
 assert.deepEqual(chooseHomeStat(defaults,0,'artists').stats,['artists','favorites','albums','tracks'])
 assert.deepEqual(chooseHomeStat(defaults,1,'duration').stats,['favorites','duration','albums','tracks'])
 assert.deepEqual(normalizeHomeLayout({stats:['size','size','invalid'],rankings:false,calendar:true,sources:'true'}),{regionOrder:['stats','shelves','listening','calendar','distribution'],listening:true,distribution:true,distributionOrder:HOME_DISTRIBUTIONS.map(s=>s.id),shelfOrder:HOME_SHELVES.map(s=>s.id),shelves:['added','played'],stats:['size','favorites','artists','albums'],rankOrder:HOME_RANKS.map(r=>r.id),rankEnabled:['artists','albums','tracks'],calendar:true,sources:true,audioSpecs:true,libraryGenres:true})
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

test('rank registry supports independent visibility, order and reset; calendar defaults off and distributions default on',()=>{
 const defaults=normalizeHomeLayout();assert.deepEqual(visibleRanks(defaults),['artists','albums','tracks']);assert.equal(HOME_CHARTS.length,4)
 let next=toggleRank(defaults,'artists',false);next=toggleRank(next,'genres',true);next=moveRank(next,'genres',-1);next=moveRank(next,'genres',-1);next=moveRank(next,'genres',-1)
 assert.deepEqual(visibleRanks(next),['genres','albums','tracks']);assert.deepEqual(visibleRanks(normalizeHomeLayout({...next,rankings:false})),['genres','albums','tracks']);assert.equal(Object.hasOwn(normalizeHomeLayout({rankings:false}),'rankings'),false)
 assert.deepEqual(normalizeHomeLayout(next),next)
})

test('shelf order survives toggles and storage; hidden rows keep their positions',()=>{
 let layout=normalizeHomeLayout();layout=moveHomeShelf(layout,'played',-1);assert.deepEqual(layout.shelves,['played','added']);layout=toggleHomeShelf(layout,'played',false);layout=toggleHomeShelf(layout,'played',true);assert.deepEqual(layout.shelves,['played','added']);assert.deepEqual(normalizeHomeLayout(layout),layout);assert.deepEqual(moveHomeShelf(layout,'played',-1),layout)
})

test('genre ring preserves full circles, shares, remainder and empty states',async()=>{
 const {genreSegments}=await import('../../../frontend/src/features/home/genre-ring.js')
 const full=genreSegments([{id:'a',seconds:100,total_seconds:100}]);assert.equal(full[0].length,100);assert.equal((full[0].path.match(/A /g)||[]).length,4);assert.equal((full[0].path.match(/M /g)||[]).length,2)
 const rows=genreSegments([{id:'a',seconds:90,total_seconds:100},{id:'b',seconds:4.1},{id:'c',seconds:.1}]);assert.equal(rows.at(-1).name,'其他');assert.ok(Math.abs(rows.reduce((sum,row)=>sum+row.length,0)-100)<1e-8);assert.deepEqual(genreSegments([]),[]);assert.deepEqual(genreSegments([{id:'a',seconds:0}]),[])
 for(const row of rows){assert.ok(!/NaN|Infinity/.test(row.path));assert.ok(row.path.endsWith('Z'));assert.equal((row.path.match(/A /g)||[]).length,6)}
})

test('genre ring keeps the original hit area while the visible sector scales around the ring center',async()=>{
 const genre=await readFeatureSource('features/home/GenreRank.vue')
 const {genreSegments}=await import('../../../frontend/src/features/home/genre-ring.js')
 const [first,second]=genreSegments([{id:'a',seconds:25,total_seconds:100},{id:'b',seconds:25}])
 assert.ok(first.path.startsWith('M '));assert.ok(second.path.startsWith('M '))
 assert.match(genre,/<g [^>]*:data-genre-index="i"[^>]*fill-rule="evenodd">[\s\S]*?<path :d="row.path" fill="transparent"\/>\s*<path :d="row.path"[^>]*class="genre-segment"/)
 assert.match(genre,/\.genre-segment\{[^}]*transform-box:view-box;transform-origin:center;[^}]*transition:transform/)
 const scale=Number(genre.match(/\.genre-segment\.is-active\{transform:scale\(([\d.]+)\)/)?.[1])
 const outerRadius=Number(first.path.match(/A ([\d.]+)/)[1])
 assert.ok(scale>1&&scale*outerRadius<60)
 assert.match(genre,/@media\(prefers-reduced-motion:reduce\)[^{]*\{[^}]*transition:none\}\.genre-segment\.is-active\{transform:none\}/)
})

test('home genre donut shares hover state between ring and legend and reuses the gated tooltip',async()=>{
 const genre=await readFeatureSource('features/home/GenreRank.vue')
 const tooltip=await readFeatureSource('shared/ui/UiTooltip.vue')
 assert.match(genre,/<UiTooltip[^>]*:disabled="!activeGenre"[^>]*:focusable="false"[^>]*follow-pointer/)
 assert.match(genre,/<UiTooltip[^>]*block anchor-cursor="default"[^>]*>/)
 assert.match(genre,/\.genre-chart\{display:flex;width:100%;flex:1 1 auto;flex-direction:column[^}]*min-height:0/ )
 assert.match(tooltip,/block:Boolean/)
 assert.match(tooltip,/anchorCursor:\{type:String,default:null\}/)
 assert.match(tooltip,/:style="props\.anchorCursor\?\{cursor:props\.anchorCursor\}:undefined"/)
 assert.match(tooltip,/\.ui-tooltip-anchor\{[^}]*cursor:help/)
 assert.match(tooltip,/ui-tooltip-anchor-block/ )
 assert.match(tooltip,/\.ui-tooltip-anchor\.ui-tooltip-anchor-block\{display:flex;flex:1 1 auto;flex-direction:column;width:100%;min-width:0;min-height:0\}/)
 assert.match(genre,/data-genre-index="i"/)
 assert.match(genre,/@pointermove="selectSegment"/)
 assert.match(genre,/activeIndex===i/)
 assert.match(genre,/duration\(activeGenre\.seconds\)/)
 assert.match(genre,/<span>播放时长<\/span>/)
 assert.match(genre,/:to="row\.id===null\?undefined:target\(row\)"/)
 assert.doesNotMatch(genre,/genreSegmentOffset|:transform=/)
 assert.doesNotMatch(genre,/brightness\(|translate\(/)
 assert.match(tooltip,/disabled:Boolean/)
 assert.match(tooltip,/watch\(\(\)=>props\.disabled/)
 assert.match(tooltip,/props\.focusable\?0:-1/)
 assert.match(tooltip,/followPointer:Boolean/)
 assert.match(tooltip,/pointer\.value=null/)
})

test('genre hover highlights only the hovered sector clearly, sets the actual tooltip anchor cursor and preserves legend navigation',async()=>{
 const genre=await readFeatureSource('features/home/GenreRank.vue')
 const segments=[{id:'a',name:'Jazz',seconds:120},{id:'b',name:'Rock',seconds:90},{id:'c',name:'Other',seconds:30}]
 const computed=fn=>({get value(){return fn()}}),ref=value=>({value})
 const create=new Function('computed','ref','defineProps','genreTotal','genreSegments',featureScript(genre)+'\nreturn {activeIndex,activeGenre,selectSegment}')
 const vm=create(computed,ref,()=>({rows:[],detail:false,duration:()=>'',target:()=>{}}),()=>240,()=>segments)
 const eventFor=index=>({target:{closest:selector=>selector==='[data-genre-index]'?{getAttribute:()=>String(index)}:null}})
 vm.selectSegment(eventFor(1));assert.equal(vm.activeIndex.value,1);assert.equal(vm.activeGenre.value,segments[1]);assert.deepEqual(segments.filter((_,i)=>vm.activeIndex.value===i),[segments[1]])
 vm.selectSegment(eventFor(0));assert.equal(vm.activeIndex.value,0);assert.equal(vm.activeGenre.value,segments[0]);assert.deepEqual(segments.filter((_,i)=>vm.activeIndex.value===i),[segments[0]])
 vm.selectSegment({target:{closest:()=>null}});assert.equal(vm.activeIndex.value,null)
 assert.equal((genre.match(/:class="\{'is-active':activeIndex===i\}"/g)||[]).length,2)
 assert.match(genre,/\.genre-segment\.is-active\{[^}]*drop-shadow\([^}]*currentColor/)
 assert.match(genre,/\.genre-label\.is-active \.genre-percent\{color:var\(--accent\)\}/)
 assert.match(genre,/\.genre-label i\{[^}]*background:currentColor;transition:box-shadow/)
 assert.match(genre,/\.genre-label\.is-active i\{box-shadow:[^}]*currentColor/)
 assert.equal((genre.match(/box-shadow\s*:/g)||[]).length,1)
 assert.doesNotMatch(genre,/saturate\(|stroke(?:-width)?\s*:|\.genre-label\.is-active\{[^}]*background/)
 assert.doesNotMatch(genre,/genre-ring\.has-active\s+\.genre-segment:not\(\.is-active\)|\.genre-segment:not\(\.is-active\)|opacity\s*:/)
 assert.doesNotMatch(genre,/opacity:\.88|cursor:help|genre-chart-tooltip\.ui-tooltip-anchor/)
 assert.doesNotMatch(genre,/genre-chart-tooltip|cursor:help|cursor:default/)
 assert.match(genre,/:to="row\.id===null\?undefined:target\(row\)"/)
})

test('album list spacing separates duration, favorite and More actions without changing the responsive row grid',async()=>{
 const css=await readFeatureSource('shared/styles/ui.css')
 assert.match(css,/\.album-track-actions\{[^}]*gap:5px;margin-left:2px/)
 assert.match(css,/\.album-track-actions\{gap:4px;margin-left:1px\}/)
 assert.match(css,/\.album-track-actions\{gap:3px;margin-left:1px\}/)
 assert.match(css,/grid-template-columns:28px minmax\(0,1fr\) auto auto/)
})

test('album track number and hover play icon share the same centered grid cell',async()=>{
 const css=await readFeatureSource('shared/styles/ui.css')
 const table=await readFeatureSource('features/library/components/TrackTable.vue')
 assert.match(css,/\.album-track-number,\.album-track-play-icon\{grid-area:1 \/ 1\}/)
 assert.match(table,/<span class=\"album-track-number\">/)
 assert.match(table,/<component :is=\"p\.current\?\.id===t\.id&&p\.playing\?Pause:Play\" class=\"ic album-track-play-icon\"\/>/)
})

test('all six genre sectors use adaptive rounded corners within their angular bounds',async()=>{
 const {genreSegments}=await import('../../../frontend/src/features/home/genre-ring.js')
 const rows=[46.8,23.7,19.6,4.9,4.7,.3].map((seconds,i)=>({id:i,seconds,total_seconds:100}))
 const segments=genreSegments(rows)
 let start=-Math.PI/2
 for(const row of segments){
  const span=2*Math.PI*row.length/100,gap=Math.min(2*Math.PI*.008,span*.15)
  const arcs=[...row.path.matchAll(/A ([^ ]+) ([^ ]+) 0 ([01]) ([01]) ([^ ]+) ([^ ]+)/g)].map(match=>match.slice(1).map(Number))
  assert.equal(arcs.length,6);const corner=arcs[1][0];assert.ok(corner>0&&corner<=7);assert.ok([1,2,4,5].every(i=>arcs[i][0]===corner));const outer=arcs[0][0],inner=arcs[3][0];assert.ok(outer<=55&&inner>=41);assert.ok(Math.abs((outer+inner)/2-48)<1e-9)
  if(row.length>=19.6){assert.equal(outer,55);assert.equal(inner,41)}
  if(row.length===.3){assert.ok(outer-inner<1)}
  assert.ok(2*Math.asin(corner/(outer-corner))<span-gap);assert.ok(2*Math.asin(corner/(inner+corner))<span-gap)
  // End of the outer corner lies on the end boundary of its own sector.
  const angle=Math.atan2(arcs[1][5]-60,arcs[1][4]-60),expected=start+span-gap/2
  assert.ok(Math.abs(Math.atan2(Math.sin(angle-expected),Math.cos(angle-expected)))<1e-9)
  start+=span
 }
 assert.equal(segments[0].color,'#7774e3');assert.ok(Math.abs(start-3*Math.PI/2)<1e-9)
})


test('distribution preferences default to three cards and preserve visibility and order',()=>{
 const layout=normalizeHomeLayout({sources:false,distributionOrder:['libraryGenres','invalid','libraryGenres']})
 assert.deepEqual(layout.distributionOrder,['libraryGenres','sources','audioSpecs']);assert.equal(layout.sources,false);assert.equal(layout.audioSpecs,true);assert.equal(layout.libraryGenres,true)
 const moved=moveDistribution(layout,'audioSpecs',-1);assert.deepEqual(moved.distributionOrder,['libraryGenres','audioSpecs','sources']);assert.deepEqual(normalizeHomeLayout(moved),moved)
})
test('natural year preserves future dates separately from out-of-range cells',()=>{
 const makeDays=(year,count,elapsed)=>Array.from({length:count},(_,i)=>({date:new Date(Date.UTC(year,0,1+i)).toISOString().slice(0,10),seconds:i<elapsed?0:null}))
 for(const [year,count,elapsed,columns] of [[2027,365,10,53],[2024,366,60,53],[2028,366,1,54],[2027,365,365,53]]){
  const days=makeDays(year,count,elapsed),weeks=calendarWeeks(days),cells=weeks.flatMap(w=>w.days)
  assert.equal(weeks.length,columns);assert.deepEqual(cells.filter(Boolean),days)
  assert.equal(cells.filter(d=>d&&d.seconds!==null).length,elapsed)
  assert.equal(cells.filter(d=>d&&d.seconds===null).length,count-elapsed)
  assert.equal(cells.filter(d=>d===null).length,columns*7-count)
  assert.ok(weeks.some(w=>w.month==='12月'))
 }
 const jan=calendarWeeks(makeDays(2027,365,10))
 assert.equal(jan[0].days[4],null);assert.equal(jan[0].days[5].date,'2027-01-01')
 assert.equal(jan[2].days[0].date,'2027-01-10');assert.equal(jan[2].days[0].seconds,0)
 assert.equal(jan[2].days[1].date,'2027-01-11');assert.equal(jan[2].days[1].seconds,null)
 assert.equal(jan.at(-1).days[5].date,'2027-12-31');assert.equal(jan.at(-1).days[6],null)
 assert.deepEqual(calendarWeeks([]),[])
})

test('calendar future cells use a non-interactive outline and leave statistics and selection unchanged',async()=>{
 const source=await readFeatureSource('features/home/ListeningCalendar.vue')
 assert.match(source,/<button v-if="day && day.seconds!==null"[^>]*class="calendar-day"/)
 assert.match(source,/<span v-else-if="day" class="calendar-future" aria-hidden="true"\/><span v-else class="calendar-blank" aria-hidden="true"\/>/)
 assert.match(source,/\.calendar-day,\.calendar-future,\.calendar-blank,\.calendar-swatch\{width:var\(--cell\);height:var\(--cell\)/)
 assert.match(source,/\.calendar-future\{border:1px solid color-mix\(in srgb,var\(--muted\) 30%,transparent\);background:transparent\}/)
 const days=[{date:'2027-01-01',seconds:3600},{date:'2027-01-02',seconds:0},{date:'2027-01-03',seconds:null}]
 const computed=fn=>({get value(){return fn()}}),ref=value=>({value}),noop=()=>{}
 const create=new Function('computed','ref','watch','nextTick','onMounted','onBeforeUnmount','defineProps','defineEmits','calendarWeeks','listeningLevel','listeningDayLabel',featureScript(source)+'\nreturn {total,activeDays,selected,selectedDay,months}')
 const vm=create(computed,ref,noop,noop,noop,noop,()=>({days,years:[2027],rangeKey:'2027'}),noop,calendarWeeks,listeningLevel,listeningDayLabel)
 assert.equal(vm.total.value,3600);assert.equal(vm.activeDays.value,1)
 vm.selected.value='2027-01-02';assert.deepEqual(vm.selectedDay.value,days[1])
 vm.selected.value='2027-01-03';assert.equal(vm.selectedDay.value,undefined)
})


test('distribution cards show only the six largest groups without changing full-library percentages or browse links',async()=>{
 const source=await readFeatureSource('features/home/SourceDistribution.vue')
 const setup=featureScript(source)
 const rows=Array.from({length:9},(_,i)=>({id:'g'+i,name:'group '+i,count:i+1}))
 const computed=fn=>({get value(){return fn()}})
 const create=(chart,distribution)=>new Function('computed','defineProps','browseLocation',setup+'\nreturn {rows,previewRows,total,percent,target,more}') (computed,()=>({chart,distribution}),browseLocation)
 assert.deepEqual(HOME_DISTRIBUTIONS.map(c=>c.label),['音源','音频规格','流派'])
 for(const config of HOME_DISTRIBUTIONS){
  const chart=config.fieldPath?{...config,field:'renamed-spec'}:config
  if(config.fieldPath){
   const plain=create(config,rows)
   assert.equal(plain.more.value,undefined);assert.equal(plain.target(rows[0]),undefined)
  }
  const genre=chart.id==='libraryGenres',vm=create(chart,genre?{total:20,items:rows}:rows)
  assert.deepEqual(vm.previewRows.value.map(r=>r.count),[9,8,7,6,5,4]);assert.equal(vm.rows.value.length,9)
  assert.equal(vm.total.value,genre?20:45);assert.equal(vm.percent(9),genre?45:20)
  assert.deepEqual(vm.more.value,chart.field?browseLocation(chart.field):chart.path)
  assert.deepEqual(vm.target(rows[0]),genre?{path:'/genres',query:{key:'g0',scope:'tracks'}}:chart.field?browseLocation(chart.field,rows[0].name,'tracks'):{path:'/tracks',query:{source:rows[0].name}})
  assert.equal(create(chart,genre?{total:20,items:rows.slice(0,3)}:rows.slice(0,3)).previewRows.value.length,3)
  assert.equal(create(chart,null).previewRows.value.length,0)
 }
 assert.match(source,/v-for="row in previewRows"/);assert.doesNotMatch(source,/source-total|曲目可属于多个流派|overflow-y:auto/)
})

test('calendar keeps fixed geometry even for a 54-week leap year and an empty pending range',async()=>{
 const source=await readFeatureSource('features/home/ListeningCalendar.vue')
 const days=(start,n)=>Array.from({length:n},(_,i)=>({date:new Date(Date.parse(start)+i*86400000).toISOString().slice(0,10),seconds:0}))
 const rolling=calendarWeeks(days('2025-12-19',365)),year=calendarWeeks(days('2026-01-01',365)),leap=calendarWeeks(days('2028-01-01',366))
 assert.equal(rolling.length,53);assert.equal(year.length,53);assert.equal(leap.length,54)
 assert.equal(rolling.findIndex(w=>w.month==='1月'),2);assert.equal(year.findIndex(w=>w.month==='1月'),0)
 assert.match(source,/--columns:54/);assert.doesNotMatch(source,/var\(--weeks\)|v-if="weeks.length" class="calendar-layout"/)
 assert.match(source,/class="calendar-status empty-state"/);assert.match(source,/grid-template-columns:repeat\(var\(--columns\),var\(--cell\)\)/)
})

test('region contract fixes mandatory regions, normalizes order, and preserves child choices when hidden',()=>{
 const defaults=normalizeHomeLayout()
 assert.deepEqual(HOME_REGIONS.map(r=>r.id),['stats','shelves','listening','calendar','distribution'])
 let layout=normalizeHomeLayout({regionOrder:['calendar','shelves','invalid','distribution','calendar','stats'],calendar:true,listening:false,distribution:false,rankEnabled:['genres'],sources:false})
 assert.deepEqual(homeRegions(layout).map(r=>r.id),['stats','shelves','calendar','distribution','listening'])
 assert.deepEqual(visibleHomeRegions(layout).map(r=>r.id),['stats','shelves','calendar'])
 assert.deepEqual(homeDataNeeds(layout),{fields:['added','played'],ranks:[],calendar:true})
 assert.deepEqual(toggleHomeRegion(layout,'stats',false),layout);assert.deepEqual(toggleHomeRegion(layout,'shelves',false),layout)
 assert.deepEqual(moveHomeRegion(layout,'calendar',-1),layout);assert.deepEqual(moveHomeRegion(layout,'stats',1),layout)
 layout=moveHomeRegion(layout,'listening',-1);layout=toggleHomeRegion(layout,'listening',true);layout=toggleHomeRegion(layout,'distribution',true)
 assert.deepEqual(layout.regionOrder,['stats','shelves','calendar','listening','distribution'])
 assert.deepEqual(homeDataNeeds(layout),{fields:['added','played','audioSpecs','libraryGenres'],ranks:['summary','genres'],calendar:true})
 assert.deepEqual(layout.rankEnabled,['genres']);assert.equal(layout.sources,false)
 assert.deepEqual(normalizeHomeLayout(layout),layout);assert.deepEqual(normalizeHomeLayout({stats:false,shelves:false}),defaults)
 for(const chart of HOME_DISTRIBUTIONS)layout=toggleDistribution(layout,chart.id,false)
 assert.equal(regionEnabled(layout,HOME_REGIONS.find(r=>r.id==='distribution')),true)
 assert.ok(!visibleHomeRegions(layout).some(r=>r.id==='distribution'))
 assert.deepEqual(homeDataNeeds(layout).fields,['added','played'])
 assert.deepEqual(homeDataNeeds(normalizeHomeLayout({stats:['composers'],listening:false,distribution:false})).fields,['composers','added','played'])
 assert.deepEqual(homeDataNeeds(normalizeHomeLayout({rankEnabled:[]})).ranks,['summary'])
 const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)}
 assert.ok(saveHomeLayout(storage,layout));assert.deepEqual(readHomeLayout(storage),layout)
 assert.ok(saveHomeLayout(storage,defaults));assert.deepEqual(readHomeLayout(storage),defaults)
})

test('settings dialog shares one draft across registered tabs, cancel, save and reset',async()=>{
 const source=await readFeatureSource('features/settings/components/HomeLayoutSettingsDialog.vue')
 const map=new Map(),storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)},props={modelValue:false},events=[],watches=[]
 const ref=value=>({value}),computed=fn=>({get value(){return fn()}}),watch=(...args)=>watches.push(args)
 const deps={ref,computed,watch,defineProps:()=>props,defineEmits:()=> (...args)=>events.push(args),browserStorage:()=>storage,HOME_REGIONS,homeRegions,regionEnabled,toggleHomeRegion,moveHomeRegion,normalizeHomeLayout,chooseHomeStat,readHomeLayout,saveHomeLayout}
 const vm=new Function(...Object.keys(deps),featureScript(source)+'\nreturn {draft,tab,tabs,group,selectTab,save,close,reset}')(...Object.values(deps))
 assert.deepEqual(vm.tabs.map(t=>t.id),['regions','stats','shelves','listening','distribution'])
 const open=()=>watches[0][1](true);open();vm.draft.value=toggleHomeRegion(vm.draft.value,'listening',false);vm.selectTab('listening');vm.draft.value=vm.group.value.toggle(vm.draft.value,'genres',true);vm.selectTab('stats');vm.draft.value=chooseHomeStat(vm.draft.value,0,'composers');vm.close();assert.equal(map.size,0)
 open();assert.equal(vm.tab.value,'regions');assert.equal(vm.draft.value.listening,true)
 vm.draft.value=toggleHomeRegion(vm.draft.value,'listening',false);vm.selectTab('listening');vm.draft.value=vm.group.value.toggle(vm.draft.value,'genres',true);vm.save();assert.equal(readHomeLayout(storage).listening,false);assert.ok(readHomeLayout(storage).rankEnabled.includes('genres'))
 open();vm.reset();assert.equal(vm.draft.value.listening,true);assert.equal(readHomeLayout(storage).listening,false);vm.save();assert.equal(map.size,0);assert.equal(events.length,3)
 assert.match(source,/v-for="\(region,i\) in regions"/);assert.match(source,/home-settings-body\{min-height:0;overflow:auto/)
})


test('region cards open settings independently of aligned visibility and sorting controls',async()=>{
 const source=await readFeatureSource('features/settings/components/HomeLayoutSettingsDialog.vue')
 const card=source.match(/<article v-for="\(region,i\) in regions"[\s\S]*?<\/article>/)[0]
 assert.match(card,/<LockKeyhole v-if="region.fixed"[^>]*aria-label="固定显示"/)
 assert.match(card,/<button v-if="region.settings" type="button" class="home-region-open"[^>]*@click="selectTab\(region.id\)"><\/button>/)
 assert.doesNotMatch(card,/home-region-detail|home-region-fixed|<template v-else>/)
 const actions=card.match(/<div class="home-region-actions">([\s\S]*?)<\/div>/)[1]
 assert.equal((actions.match(/<UiCheckbox\b/g)||[]).length,1)
 assert.equal((actions.match(/<IconButton\b/g)||[]).length,2)
 assert.match(actions,/:disabled="region.fixed"/)
 assert.match(actions,/:disabled="region.fixed\|\|i===fixedCount"/)
 assert.match(actions,/:disabled="region.fixed\|\|i===regions.length-1"/)
 assert.doesNotMatch(actions,/selectTab/)
 assert.match(source,/\.home-region-open\{position:absolute;inset:0;z-index:1/)
 assert.match(source,/\.home-region-actions\{[^}]*z-index:2;[^}]*grid-template-columns:repeat\(3,30px\)[^}]*pointer-events:none/)
 assert.match(source,/\.home-region-actions>\*\{pointer-events:auto\}/)
 assert.match(source,/\.home-setting-row:not\(:last-child\)\{border-bottom:1px solid var\(--line\)\}/)
 assert.doesNotMatch(source,/\.home-setting-row\{[^}]*border-bottom/)
 assert.equal(HOME_REGIONS.find(r=>r.id==='calendar').settings,undefined)
})

test('personalization uses a full-width label column and right-aligned actions without changing other panels',async()=>{
 const source=await readFeatureSource('features/settings/SettingsView.vue')
 assert.match(source,/<SettingsPanel v-if="workspace.online" title="个性化" class="personalization-panel">/)
 assert.equal((source.match(/class="personalization-panel"/g)||[]).length,1)
 assert.match(source,/\.personalization-panel :deep\(\.setting-control-row\)\{grid-template-columns:minmax\(0,1fr\) auto\}/)
 assert.match(source,/\.personalization-panel :deep\(\.setting-control\)\{justify-self:end\}/)
 for(const action of ['navigationOpen','mobileNavigationOpen','homeLayoutOpen'])assert.match(source,new RegExp(`@click="${action}=true">自定义…`))
})
