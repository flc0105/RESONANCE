import {computed,ref,watch,onBeforeUnmount} from 'vue'
import {Heart,Users,Disc3,Music} from 'lucide-vue-next'
import {api,query} from '../../core/http/api.js'
import {useHomeCarousel} from './home-carousel.js'

export function useHomePage({l,p,route}){
const stats=computed(()=>[
  {path:'/favorites',label:'收藏曲目',value:l.favorites.length,icon:Heart},
  {path:'/artists',label:'艺术家',value:l.stats.artists,icon:Users},
  {path:'/albums',label:'专辑',value:l.stats.albums,icon:Disc3},
  {path:'/tracks',label:'曲目',value:l.stats.tracks,icon:Music}
])
const titles={added:'最近添加的专辑',played:'最近播放的专辑',artists:'最常听的艺术家',albums:'最常听的专辑',tracks:'最常听的曲目'}
const periods=[['7','最近 7 天'],['30','最近 30 天'],['all','全部时间']]
const period=ref('30'),activity=ref('added'),data=ref({}),busy=ref(false),error=ref('')
const section=computed(()=>typeof route.query.section==='string'&&Object.hasOwn(titles,route.query.section)?route.query.section:'')
const isActivity=computed(()=>['added','played'].includes(section.value))
const rankKinds=computed(()=>section.value?[section.value]:['artists','albums','tracks'])
const items=key=>data.value[key]?.items||[]
const recentItems=computed(()=>items(section.value||activity.value))
const summary=computed(()=>data.value.summary)
let request
const {carousel,canPrev,canNext,updateArrows,slide,chooseActivity,resetCarousel,disposeCarousel}=useHomeCarousel({section,recentItems,activity})
function more(key){return {path:'/home',query:{section:key}}}
async function load({append=false,reset=false}={}){
  request?.abort();const controller=new AbortController();request=controller
  if(reset)data.value={}
  busy.value=true;error.value='';const key=section.value
  try{
    const result=await api('/home?'+query({period:period.value,section:key,limit:24,offset:append?items(key).length:0}),'GET',undefined,controller.signal)
    if(controller.signal.aborted)return
    if(append&&key)result[key].items=[...items(key),...result[key].items]
    data.value=result
  }catch(e){if(!controller.signal.aborted)error.value=e.message||String(e)}
  finally{if(request===controller)busy.value=false}
}
watch([section,period],()=>{if(isActivity.value)activity.value=section.value;load({reset:true})},{immediate:true})
// Refresh the home summary when the library or a playback event changes, without polling other tabs.
watch([()=>l.revision,()=>l.listeningRevision],()=>{if(!section.value)load()})
onBeforeUnmount(()=>{request?.abort();disposeCarousel()})
const count=n=>Number(n||0).toLocaleString('en-US')
function duration(seconds){const n=Math.max(0,Math.floor(Number(seconds)||0)),h=Math.floor(n/3600),m=Math.floor(n/60)%60,sec=n%60;return [h?`${h}h`:'',m?`${m}m`:'',sec||!n?`${sec}s`:''].filter(Boolean).join(' ')}
function activityTime(t){
  const added=(section.value||activity.value)==='added',raw=added?t.added_at:t.played_at
  if(!raw)return ''
  const stamp=added?new Date(raw):new Date(raw.replace(' ','T')+'Z')
  if(!Number.isFinite(stamp.getTime()))return ''
  const today=new Date(),day=d=>Date.UTC(d.getFullYear(),d.getMonth(),d.getDate())
  const days=(day(today)-day(stamp))/86400000,action=added?'添加':'播放'
  return days===0?'今天'+action:days===1?'昨天'+action:days>1&&days<7?`${days} 天前${action}`:`${String(stamp.getFullYear()).padStart(4,'0')}/${String(stamp.getMonth()+1).padStart(2,'0')}/${String(stamp.getDate()).padStart(2,'0')}`
}
function rankName(key,t){return key==='artists'?t.name:key==='albums'?t.album:t.title}
function rankTarget(key,t){return '/'+key+'/'+t.id}
function play(t){p.playTrack([t])}
function ratio(key,t){return 100*t.seconds/Math.max(1,items(key)[0]?.seconds||0)}
return {stats,titles,periods,period,activity,data,busy,error,section,isActivity,rankKinds,items,recentItems,summary,carousel,canPrev,canNext,updateArrows,slide,chooseActivity,more,load,count,duration,activityTime,rankName,rankTarget,play,ratio}
}
