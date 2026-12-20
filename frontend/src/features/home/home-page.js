import {computed,ref,watch,nextTick,onMounted,onBeforeUnmount} from 'vue'
import {Heart,Users,Disc3,Music,Clock,HardDrive,LibraryBig,Music2} from 'lucide-vue-next'
import {api,query} from '../../core/http/api.js'
import {useHomeCarousel} from './home-carousel.js'
import {HOME_STATS,HOME_SHELVES,HOME_ACTIVITY,HOME_RANKS,HOME_DISTRIBUTIONS,visibleHomeRegions,homeDataNeeds,normalizeHomeLayout} from './home-layout.js'
import {byteSize} from '../../shared/format/media.js'

export function useHomePage({l,p,route,layout=ref(normalizeHomeLayout())}){
const stats=computed(()=>{
  const values={
    favorites:{path:'/favorites',value:l.favorites.length,icon:Heart},
    artists:{path:'/artists',value:l.stats.artists,icon:Users},
    albums:{path:'/albums',value:l.stats.albums,icon:Disc3},
    tracks:{path:'/tracks',value:l.stats.tracks,icon:Music},
    duration:{path:'/tracks',value:l.stats.duration,icon:Clock,format:n=>n==null?'—':n<60?`${Math.floor(n)}s`:n<3600?`${Math.floor(n/60)}m`:`${count(Math.floor(n/3600))}h${Math.floor(n/60)%60?' '+Math.floor(n/60)%60+'m':''}`},
    size:{path:'/tracks',value:l.stats.size,icon:HardDrive,format:byteSize},
    albumFavorites:{path:{path:'/home',query:{section:'favorites'}},value:l.albumFavorites?.length,icon:Heart},
    composers:{path:'/composers',value:data.value.composers,icon:Music2,format:n=>n==null?'—':count(n)},
    libraries:{path:{path:'/settings',query:{section:'library'}},value:l.stats.libraries?.length,icon:LibraryBig}
  }
  return layout.value.stats.map(id=>({id,label:HOME_STATS.find(s=>s.value===id).label,...values[id]}))
})
const titles=Object.fromEntries([...HOME_SHELVES,...HOME_RANKS].map(item=>[item.id,item.label]))
const rankDefinition=key=>HOME_RANKS.find(r=>r.id===key)
const periods=[['7','最近 7 天'],['30','最近 30 天'],['all','全部时间']]
const period=ref('30'),activity=ref(layout.value.shelves[0]),preview=ref({}),detail=ref({}),error=ref('')
const section=computed(()=>typeof route.query.section==='string'&&Object.hasOwn(titles,route.query.section)?route.query.section:'')
const isActivity=computed(()=>HOME_ACTIVITY.includes(section.value))
const visibleShelves=computed(()=>layout.value.shelves.map(id=>HOME_SHELVES.find(s=>s.id===id)))
const selectedActivity=computed(()=>layout.value.shelves.includes(activity.value)?activity.value:layout.value.shelves[0])
const regions=computed(()=>visibleHomeRegions(layout.value))
const needs=computed(()=>homeDataNeeds(layout.value))
const showRankings=computed(()=>section.value?!isActivity.value:regions.value.some(region=>region.id==='listening'))
const renderRegions=computed(()=>section.value?(showRankings.value?['listening']:['shelves']):regions.value.map(region=>region.id))
const rankKinds=computed(()=>section.value?[section.value]:needs.value.ranks.filter(id=>id!=='summary'))
const charts=computed(()=>layout.value.distributionOrder.filter(id=>needs.value.fields.includes(id)).map(id=>{
 const chart=HOME_DISTRIBUTIONS.find(item=>item.id===id)
 return chart.fieldPath?{...chart,field:l.stats.browseTargets?.[chart.fieldPath]}:chart
}))
const calendarSelection=ref('rolling'),calendarYears=ref([]),calendarRanges=new Set(['rolling'])
const calendarEntry=range=>`calendar/${range}`
const calendarRange=key=>key.startsWith('calendar/')?key.slice(9):null
const calendarKey=computed(()=>calendarEntry(calendarSelection.value))
// The same preview queue stores shelves, charts and individual ranking fields.
// Rank entries are scoped to a period, so late responses cannot replace another period.
const rankEntry=(range,field)=>`rank/${range}/${field}`
const rankRange=key=>key.startsWith('rank/')?key.split('/')[1]:null
const rankField=key=>key.split('/')[2]
const rankFields=()=>needs.value.ranks
const rankEntries=range=>rankFields().map(field=>rankEntry(range,field))
const allRankEntries=()=>periods.flatMap(([range])=>rankEntries(range))
const analytics=[...HOME_DISTRIBUTIONS.map(c=>c.id),'composers']
const enabled=()=>[...needs.value.fields,...allRankEntries(),...(needs.value.calendar?[...calendarRanges].map(calendarEntry):[])]
const activeKey=key=>enabled().includes(key)
const inFlight=key=>!!homeRequest?.keys.includes(key)&&!homeRequest.discarded.has(key)
const data=computed(()=>section.value?detail.value:Object.fromEntries([
  ...needs.value.fields.filter(key=>key in preview.value).map(key=>[key,preview.value[key]]),
  ...rankFields().filter(field=>rankEntry(period.value,field) in preview.value).map(field=>[field,preview.value[rankEntry(period.value,field)]]),
  ...(needs.value.calendar&&calendarKey.value in preview.value?[['calendar',preview.value[calendarKey.value]]]:[])
]))
const items=key=>data.value[key]?.items||[]
const recentItems=computed(()=>items(section.value||selectedActivity.value))
const summary=computed(()=>data.value.summary)
// A dirty entry keeps its earliest due time. Taking it out of the queue before
// a request means an event during that request schedules another pass.
const pending=new Map(),failed=new Set(),lastStarted=new Map(),stale=new Map(),states=ref({}),detailBusy=ref(false)
const timezone=()=>Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC'
const now=()=>Date.now()
const localDate=()=>new Date(now())
let calendarZone=timezone(),calendarDate=localDate().toDateString()
const calendarYearOptions=computed(()=>[...new Set([localDate().getFullYear(),...calendarYears.value,...(calendarSelection.value==='rolling'?[]:[Number(calendarSelection.value)])])].sort((a,b)=>b-a))
const paused=()=>disposed||!!section.value||(typeof document!=='undefined'&&document.hidden)
const loading=key=>states.value[key]!=='ready'&&states.value[key]!=='error'
const busy=computed(()=>section.value?detailBusy.value:loading(selectedActivity.value))
const shelfFailed=computed(()=>section.value?!!error.value:states.value[selectedActivity.value]==='error')
const rankLoading=field=>section.value?detailBusy.value:loading(rankEntry(period.value,field))
const rankError=field=>section.value?!!error.value:states.value[rankEntry(period.value,field)]==='error'
const rankFailed=computed(()=>rankError('summary'))
const rankBusy=computed(()=>rankLoading('summary'))
let disposed=false,timer,midnightTimer,homeRequest,detailRequest,draining,firstPaint=true
const {carousel,canPrev,canNext,updateArrows,slide,chooseActivity:selectActivity,disposeCarousel}=useHomeCarousel({section,recentItems,activity})
function chooseActivity(value){if(layout.value.shelves.includes(value))selectActivity(value)}
function more(key){return {path:'/home',query:{section:key}}}
function dueAt(key,delay,interval){return Math.max(now()+delay,(lastStarted.get(key)??-Infinity)+interval)}
function enqueue(key,due){
  if(!activeKey(key))return
  pending.set(key,Math.min(pending.get(key)??Infinity,due));failed.delete(key)
  if(states.value[key]!=='ready')states.value[key]='pending'
}
function mark(keys,delay=0,interval=0){for(const key of keys)enqueue(key,dueAt(key,delay,interval))}
function defer(key,due){stale.set(key,Math.min(stale.get(key)??Infinity,pending.get(key)??Infinity,due));pending.delete(key)}
// Reject late results even if the same entry is enabled again before the response.
function discard(key){if(homeRequest?.keys.includes(key))homeRequest.discarded.add(key);pending.delete(key);failed.delete(key);lastStarted.delete(key);stale.delete(key);delete states.value[key];delete preview.value[key]}
function invalidateRanks(delay=0,interval=0){
  for(const key of allRankEntries()){
    if(rankRange(key)===period.value){mark([key],delay,interval);continue}
    // Inactive ranges are refreshed on selection; missing entries still prefetch.
    if(states.value[key]==='ready'||inFlight(key)){
      defer(key,dueAt(key,delay,interval))
    }
  }
}
function invalidateCalendars(ranges,delay=0,interval=0){
  if(!needs.value.calendar)return
  for(const range of ranges){
    const key=calendarEntry(range)
    if(!activeKey(key))continue
    if(key===calendarKey.value)mark([key],delay,interval)
    else if(states.value[key]==='ready'||inFlight(key))defer(key,dueAt(key,delay,interval))
  }
}
function refreshSelectedCalendar(){
  const key=calendarKey.value
  if(stale.has(key)){const due=stale.get(key);stale.delete(key);enqueue(key,due)}
}
function chooseCalendar(range){
  range=String(range)
  syncCalendarDate()
  if(!needs.value.calendar||(range!=='rolling'&&!calendarYearOptions.value.includes(Number(range))))return
  if(range===calendarSelection.value){schedule();return}
  const old=calendarKey.value
  if(pending.has(old)&&states.value[old]==='ready')defer(old,pending.get(old))
  calendarSelection.value=range;calendarRanges.add(range)
  refreshSelectedCalendar();mark([calendarKey.value].filter(key=>failed.has(key)));markMissing();schedule()
}
function refreshSelectedRanks(){
  for(const key of rankEntries(period.value))if(stale.has(key)){
    const due=stale.get(key);stale.delete(key);enqueue(key,due)
  }
}
function cancelHome(){
  if(!homeRequest)return
  const job=homeRequest;homeRequest=null;job.controller.abort()
  for(const key of job.keys){if(activeKey(key))mark([key])}
}
function markMissing(){mark(enabled().filter(key=>states.value[key]!=='ready'&&!failed.has(key)&&!inFlight(key)&&!pending.has(key)))}
function schedule(){
  clearTimeout(timer);for(const key of pending.keys())if(!activeKey(key))pending.delete(key)
  if(paused()||draining||!pending.size)return
  const delay=Math.max(0,Math.min(...pending.values())-now())
  if(delay)timer=setTimeout(schedule,delay);else runHome()
}
// Allow the current shelf to reach the DOM before starting heavier queries.
// A bounded fallback also works in a throttled/background browser.
async function yieldPaint(){
  await nextTick(()=>{})
  if(typeof requestAnimationFrame!=='function')return
  await new Promise(resolve=>{const fallback=setTimeout(resolve,100);requestAnimationFrame(()=>requestAnimationFrame(()=>{clearTimeout(fallback);resolve()}))})
}
function runHome(){
  if(paused())return Promise.resolve()
  if(draining)return draining
  draining=(async()=>{
    while(!paused()){
      const due=[...pending].filter(([key,at])=>activeKey(key)&&at<=now()).map(([key])=>key)
      if(!due.length)break
      const shelves=due.filter(key=>HOME_ACTIVITY.includes(key)),current=selectedActivity.value
      const currentRanks=due.filter(key=>rankRange(key)===period.value)
      const calendarRead=due.includes(calendarKey.value)?calendarKey.value:due.find(key=>calendarRange(key))
      const reads=due.filter(key=>analytics.includes(key)&&key!=='composers')
      if(calendarRead)reads.push(calendarRead)
      const background=due.find(key=>rankRange(key))
      // Current shelf, remaining shelves, selected rankings, charts, then other periods.
      const keys=firstPaint&&shelves.includes(current)?[current]:shelves.length?shelves:currentRanks.length?currentRanks:reads.length?reads:due.includes('composers')?['composers']:due.filter(key=>background&&rankRange(key)===rankRange(background))
      if(!keys.length)break
      const controller=new AbortController(),range=rankRange(keys[0])||period.value,rankKeys=keys.filter(key=>rankRange(key)).map(rankField),job={controller,keys,discarded:new Set()};homeRequest=job
      const requestedCalendar=keys.find(key=>calendarRange(key))
      for(const key of keys){pending.delete(key);stale.delete(key);lastStarted.set(key,now())}
      try{
        const options={
          period:range,
          shelves:keys.filter(key=>HOME_ACTIVITY.includes(key)).join(','),
          rankings:rankKeys.length?'1':'0',
          summary:rankKeys.includes('summary')?'1':'0',
          rank_keys:rankKeys.filter(field=>field!=='summary').join(','),
          ...Object.fromEntries(HOME_DISTRIBUTIONS.map(chart=>[chart.id,keys.includes(chart.id)?'1':'0'])),
          calendar:requestedCalendar?'1':'0',
          calendar_range:requestedCalendar?calendarRange(requestedCalendar):'rolling',
          composers:keys.includes('composers')?'1':'0',
          timezone:timezone()
        }
        const result=await api('/home?'+query(options),'GET',undefined,controller.signal)
        if(!controller.signal.aborted&&!disposed&&homeRequest===job){
          for(const key of keys){if(!activeKey(key)||job.discarded.has(key))continue
            const field=rankRange(key)?rankField(key):calendarRange(key)?'calendar':key
            if(!Object.hasOwn(result,field)){failed.add(key);if(states.value[key]!=='ready')states.value[key]='error';continue}
            preview.value[key]=result[field];states.value[key]='ready';failed.delete(key)
            if(field==='calendar'){
              calendarYears.value=result[field].years
              if(calendarSelection.value!=='rolling'&&Number(calendarSelection.value)!==localDate().getFullYear()&&!calendarYears.value.includes(Number(calendarSelection.value)))chooseCalendar('rolling')
            }
          }
          if(!failed.size&&!section.value)error.value=''
        }
      }catch(e){if(!controller.signal.aborted&&!disposed){for(const key of keys){if(activeKey(key)&&!job.discarded.has(key)){failed.add(key);if(states.value[key]!=='ready')states.value[key]='error'}}if(keys.some(key=>activeKey(key)&&!job.discarded.has(key)&&(!rankRange(key)||rankRange(key)===period.value)&&(!calendarRange(key)||key===calendarKey.value)))error.value=e.message||String(e)}}
      finally{if(homeRequest===job)homeRequest=null}
      if(firstPaint){firstPaint=false;await yieldPaint()}
    }
  })().finally(()=>{draining=null;schedule()})
  return draining
}
async function loadDetail({append=false}={}){
  detailRequest?.abort();const controller=new AbortController();detailRequest=controller
  const key=section.value,range=period.value
  if(!key)return
  detailBusy.value=true;error.value=''
  try{
    const result=await api('/home?'+query({period:range,section:key,limit:24,offset:append?items(key).length:0,timezone:timezone()}),'GET',undefined,controller.signal)
    if(controller.signal.aborted||disposed||section.value!==key||period.value!==range)return
    if(append)result[key].items=[...items(key),...result[key].items]
    detail.value=result
  }catch(e){if(!controller.signal.aborted)error.value=e.message||String(e)}
  finally{if(detailRequest===controller)detailBusy.value=false}
}
function load(options={}){
  if(section.value){if(options.reset)detail.value={};return loadDetail(options)}
  syncCalendarDate();error.value='';mark([...failed]);markMissing()
  // A manual retry of a refresh failure should also retry a retained cache.
  return runHome()
}
function enter(key){
  error.value='';detailRequest?.abort();detail.value={};detailBusy.value=false
  if(key){if(layout.value.shelves.includes(key))activity.value=key;cancelHome();clearTimeout(timer);loadDetail()}
  else{syncCalendarDate();refreshSelectedRanks();refreshSelectedCalendar();mark([...failed].filter(key=>(!rankRange(key)||rankRange(key)===period.value)&&(!calendarRange(key)||key===calendarKey.value)));markMissing();schedule()}
}
watch(section,enter,{immediate:true})
watch(period,()=>{
  // A queued refresh for the previous period becomes stale, not a background re-query.
  for(const key of pending.keys())if(rankRange(key)&&rankRange(key)!==period.value&&states.value[key]==='ready'){
    defer(key,pending.get(key))
  }
  refreshSelectedRanks();mark(rankEntries(period.value).filter(key=>failed.has(key)));markMissing();schedule()
  if(section.value&&!isActivity.value){detail.value={};loadDetail()}
})
watch(layout,()=>{
  if(activity.value!==selectedActivity.value)activity.value=selectedActivity.value
  for(const key of new Set([...Object.keys(states.value),...pending.keys(),...(homeRequest?.keys||[])]))if(!activeKey(key))discard(key)
  if(!needs.value.calendar){calendarRanges.clear();calendarRanges.add('rolling');calendarSelection.value='rolling';calendarYears.value=[]}
  // Do not abort a shared request just because one of its fields was hidden.
  // Its still-enabled results are useful, and newly enabled fields are queued once.
  if(!section.value&&!failed.size)error.value=''
  markMissing();schedule()
},{flush:'sync'})
// Collection snapshots may also contain library metadata edits, so keep the
// general revision as a conservative fallback; listening has its own cadence.
watch(()=>l.revision,()=>{mark(enabled().filter(key=>!rankRange(key)&&!calendarRange(key)),150);invalidateCalendars(calendarRanges,150);invalidateRanks(150);schedule()})
// Acknowledged batches can be delivered late. Compare their actual intervals to
// each visited range rather than assuming every play happened today.
function affectedCalendarRanges(intervals){
  const today=localDate(),year=today.getFullYear()
  if(!intervals?.length)return ['rolling',String(year),...(today.getMonth()===0&&today.getDate()===1?[String(year-1)]:[])]
  const rollingStart=new Date(today);rollingStart.setHours(0,0,0,0);rollingStart.setDate(rollingStart.getDate()-364)
  const tomorrow=new Date(today);tomorrow.setHours(24,0,0,0)
  const affected=[...calendarRanges].filter(range=>{
    const start=range==='rolling'?rollingStart:new Date(Number(range),0,1)
    const end=range==='rolling'?tomorrow:new Date(Number(range)+1,0,1)
    return intervals.some(segment=>segment.start<end.getTime()/1000&&segment.end>start.getTime()/1000)
  })
  // Newly imported older listening may extend the selectable years even when
  // it does not overlap the selected heatmap.
  if(calendarYears.value.length&&intervals.some(segment=>new Date(segment.start*1000).getFullYear()<calendarYears.value.at(-1)))affected.push(calendarSelection.value)
  return affected
}
watch(()=>l.listeningRevision,()=>{
  mark(['played'],0,30000);mark(['rediscover'],0,60000);syncCalendarDate()
  invalidateCalendars(affectedCalendarRanges(l.listeningIntervals),0,60000)
  invalidateRanks(0,60000);schedule()
},{flush:'sync'})
watch([()=>l.albumFavoriteRevision,()=>JSON.stringify(l.albumFavorites||[])],()=>{mark(['favorites','rediscover'],150);schedule()})
watch(()=>JSON.stringify(l.enabledLibraryIds??null),()=>{
  // A visibility change must never render stale albums from a disabled library.
  cancelHome();for(const key of new Set([...Object.keys(states.value),...pending.keys(),...enabled()]))discard(key)
  calendarRanges.clear();calendarRanges.add(calendarSelection.value);calendarYears.value=[]
  detailRequest?.abort();detail.value={};firstPaint=true;mark(enabled())
  if(section.value)loadDetail();else schedule()
},{flush:'sync'})
function syncCalendarDate(){
  const zone=timezone(),date=localDate(),stamp=date.toDateString()
  if(zone!==calendarZone){
    calendarZone=zone
    if(needs.value.calendar){
      cancelHome()
      for(const range of calendarRanges)discard(calendarEntry(range))
      calendarRanges.clear();calendarRanges.add(calendarSelection.value);calendarYears.value=[]
      mark([calendarKey.value])
    }
  }
  if(stamp!==calendarDate){
    const previousYear=new Date(calendarDate).getFullYear(),year=date.getFullYear()
    calendarDate=stamp
    if(needs.value.calendar)calendarYears.value=[...new Set([year,...calendarYears.value])]
    mark(['random','rediscover','anniversary'])
    invalidateCalendars(['rolling',String(year),String(previousYear)])
  }
}
function refreshDate(){
  clearTimeout(midnightTimer);if(disposed)return
  const date=localDate();date.setHours(24,0,0,0)
  midnightTimer=setTimeout(()=>{syncCalendarDate();schedule();refreshDate()},Math.max(1,date.getTime()-now()))
}
function visibilityChanged(){if(!paused()){syncCalendarDate();refreshDate();schedule()}}
onMounted(()=>{if(typeof document!=='undefined'){document.addEventListener('visibilitychange',visibilityChanged);refreshDate()}})
onBeforeUnmount(()=>{disposed=true;clearTimeout(timer);clearTimeout(midnightTimer);homeRequest?.controller.abort();detailRequest?.abort();if(typeof document!=='undefined')document.removeEventListener('visibilitychange',visibilityChanged);disposeCarousel()})
const count=n=>Number(n||0).toLocaleString('en-US')
function duration(seconds){const n=Math.max(0,Math.floor(Number(seconds)||0)),h=Math.floor(n/3600),m=Math.floor(n/60)%60,sec=n%60;return [h?`${h}h`:'',m?`${m}m`:'',sec||!n?`${sec}s`:''].filter(Boolean).join(' ')}
function activityTime(t){
  const key=section.value||selectedActivity.value
  if(key==='random')return ''
  if(key==='anniversary')return t.release_date||''
  const added=key==='added',raw=added?t.added_at:key==='favorites'?t.favorite_at:t.played_at
  if(!raw)return ''
  const stamp=added?new Date(raw):new Date(raw.replace(' ','T')+'Z')
  if(!Number.isFinite(stamp.getTime()))return ''
  const today=new Date(),day=d=>Date.UTC(d.getFullYear(),d.getMonth(),d.getDate())
  const days=(day(today)-day(stamp))/86400000,action=added?'添加':key==='favorites'?'收藏':'播放'
  return days===0?'今天'+action:days===1?'昨天'+action:days>1&&days<7?`${days} 天前${action}`:`${String(stamp.getFullYear()).padStart(4,'0')}/${String(stamp.getMonth()+1).padStart(2,'0')}/${String(stamp.getDate()).padStart(2,'0')}`
}
function rankName(key,t){return t[rankDefinition(key)?.name||'title']}
function rankTarget(key,t){const rank=rankDefinition(key);return rank?.kind==='donut'?{path:'/genres',query:{key:t.id}}:'/'+(rank?.target||key)+'/'+t.id}
function play(t){p.playTrack([t])}
function ratio(key,t){return 100*t.seconds/Math.max(1,items(key)[0]?.seconds||0)}
return {renderRegions,stats,titles,rankDefinition,charts,calendarSelection,calendarYearOptions,calendarKey,chooseCalendar,loading,periods,period,activity,visibleShelves,selectedActivity,showRankings,data,busy,rankBusy,shelfFailed,rankFailed,rankLoading,rankError,error,section,isActivity,rankKinds,items,recentItems,summary,carousel,canPrev,canNext,updateArrows,slide,chooseActivity,more,load,count,duration,activityTime,rankName,rankTarget,play,ratio}
}
