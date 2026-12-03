<script setup>
import {computed,ref,watch,nextTick,onBeforeUnmount} from 'vue'
import {useRoute} from 'vue-router'
import {Heart,Users,Disc3,Music,ChevronLeft,ChevronRight,Play} from 'lucide-vue-next'
import {api,query,quality} from '../api'
import {useLibrary} from '../stores/library'
import {usePlayer} from '../stores/player'
import Cover from '../components/Cover.vue'
import IconButton from '../components/IconButton.vue'
import {fetchLibraryPages} from '../library-position.js'

const l=useLibrary(),p=usePlayer(),route=useRoute()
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
const carousel=ref(null),canPrev=ref(false),canNext=ref(false)
let request,observer,albumRequest
const playingAlbum=ref(null)
function updateArrows(){const c=carousel.value;canPrev.value=!!c&&c.scrollLeft>1;canNext.value=!!c&&c.scrollLeft+c.clientWidth<c.scrollWidth-1}
function slide(dir){const c=carousel.value;if(!c)return;const step=(c.firstElementChild?.getBoundingClientRect().width||0)+(parseFloat(getComputedStyle(c).columnGap)||0);if(step)c.scrollBy({left:dir*Math.max(1,Math.round(c.clientWidth/step))*step,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})}
watch(carousel,c=>{observer?.disconnect();if(c){observer=new ResizeObserver(updateArrows);observer.observe(c);updateArrows()}},{flush:'post'})
watch(recentItems,()=>nextTick(updateArrows))
function chooseActivity(value){albumRequest?.abort();playingAlbum.value=null;activity.value=value;if(carousel.value)carousel.value.scrollLeft=0;nextTick(updateArrows)}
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
watch(section,()=>{albumRequest?.abort();playingAlbum.value=null})
onBeforeUnmount(()=>{request?.abort();albumRequest?.abort();observer?.disconnect()})
const count=n=>Number(n||0).toLocaleString('en-US')
function duration(seconds){const n=Math.max(0,Math.floor(Number(seconds)||0)),h=Math.floor(n/3600),m=Math.floor(n/60)%60,sec=n%60;return [h?`${h}h`:'',m?`${m}m`:'',sec||!n?`${sec}s`:''].filter(Boolean).join(' ')}
function activityTime(t){
  const added=(section.value||activity.value)==='added',raw=added?t.mtime:t.played_at
  if(!raw)return ''
  const stamp=added?new Date(raw/1e6):new Date(raw.replace(' ','T')+'Z')
  if(!Number.isFinite(stamp.getTime()))return ''
  const today=new Date(),day=d=>Date.UTC(d.getFullYear(),d.getMonth(),d.getDate())
  const days=(day(today)-day(stamp))/86400000,action=added?'添加':'播放'
  return days===0?'今天'+action:days===1?'昨天'+action:days>1&&days<7?`${days} 天前${action}`:stamp.toLocaleDateString()
}
function rankName(key,t){return key==='artists'?t.name:key==='albums'?t.album:t.title}
function rankTarget(key,t){return '/'+key+'/'+t.id}
function rankMeta(key,t){return key==='albums'?[t.albumartist,quality(t)].filter(Boolean).join(' · '):t.artist}
function play(t){albumRequest?.abort();playingAlbum.value=null;if(p.current?.id===t.id&&p.playing)p.toggle();else p.playList([t])}
async function playAlbum(album){
  albumRequest?.abort();const controller=new AbortController();albumRequest=controller;playingAlbum.value=album.id
  try{
    const result=await fetchLibraryPages((offset,limit)=>api('/tracks?'+query({album:album.id,offset,limit}),'GET',undefined,controller.signal),{count:Infinity,pageSize:1000,isCurrent:()=>!controller.signal.aborted})
    if(result?.items.length&&!controller.signal.aborted)p.playList(result.items)
  }catch(e){if(!controller.signal.aborted)l.fail(e)}
  finally{if(albumRequest===controller)playingAlbum.value=null}
}
function ratio(key,t){return 100*t.seconds/Math.max(1,items(key)[0]?.seconds||0)}
</script>

<template>
<section class="view runtime-view home-view" id="home">
 <div class="home-layout">
  <div class="page-heading"><div><div class="eyebrow">{{section&&!isActivity?'LISTENING':'HOME'}}</div><h1>{{titles[section]||'主页'}}</h1><p v-if="!section">你的音乐收藏与聆听记录</p></div><RouterLink v-if="section" class="btn" to="/home"><ChevronLeft class="ic"/>返回主页</RouterLink></div>
  <div v-if="!section" class="stats">
   <RouterLink v-for="s in stats" :key="s.path" class="stat" :to="s.path"><component :is="s.icon" class="stat-icon"/><div class="stat-copy"><strong>{{count(s.value)}}</strong><span>{{s.label}}</span></div><ChevronRight class="arrow"/></RouterLink>
  </div>
  <div v-if="error" class="notice error-text">{{error}} <button class="btn" @click="load()">重试</button></div>
  <section v-if="!section||isActivity" class="panel recent" aria-label="最近活动">
   <div v-if="!section" class="section-head"><div class="section-left"><h2>最近活动</h2><div class="tabs" role="group" aria-label="最近活动"><button v-for="a in [['added','最近添加'],['played','最近播放']]" :key="a[0]" class="tab" :aria-selected="activity===a[0]" @click="chooseActivity(a[0])">{{a[1]}}</button></div></div><div class="section-right"><IconButton class="outline" :icon="ChevronLeft" label="上一组" :disabled="!canPrev" @click="slide(-1)"/><IconButton class="outline" :icon="ChevronRight" label="下一组" :disabled="!canNext" @click="slide(1)"/><RouterLink class="text-link" :to="more(activity)">更多 <ChevronRight class="ic"/></RouterLink></div></div>
   <div v-if="recentItems.length" ref="carousel" :class="section?'activity-grid':'carousel'" tabindex="0" :aria-label="titles[section||activity]" @scroll.passive="updateArrows">
    <article v-for="t in recentItems" :key="t.id" class="music-card"><button type="button" class="artwrap" :aria-label="'播放 '+t.album" :disabled="playingAlbum===t.id" @click="playAlbum(t)"><Cover :cover="t.cover" :alt="t.album"/><span class="quality">{{quality(t)}}</span><span class="cover-play"><Play class="ic"/></span></button><div class="card-time">{{activityTime(t)}}</div><RouterLink class="card-title" :title="t.album" :to="rankTarget('albums',t)">{{t.album}}</RouterLink><div class="card-sub" :title="t.albumartist">{{t.albumartist}}</div><div class="card-album">{{t.count}} 首</div></article>
   </div><div v-else class="empty-state">{{busy?'正在加载…':'暂无专辑'}}</div>
  </section>
  <template v-if="!section||!isActivity">
   <div class="listening-head"><div><h2 v-if="!section">聆听统计</h2><p v-if="summary">累计聆听 {{Math.floor(summary.seconds/3600)}} 小时 {{Math.floor(summary.seconds/60)%60}} 分钟 · {{count(summary.plays)}} 次播放</p><p v-else>{{busy?'正在加载…':'暂无聆听记录'}}</p></div><div class="period" aria-label="统计时间范围"><button v-for="pair in periods" :key="pair[0]" :aria-pressed="period===pair[0]" @click="period=pair[0]">{{pair[1]}}</button></div></div>
   <div class="rank-grid" :class="{'single-rank':!!section}"><section v-for="key in rankKinds" :key="key" class="panel rank-panel" :class="{'tracks-panel':key==='tracks'}"><div v-if="!section" class="section-head"><h3>{{titles[key]}}</h3><RouterLink class="text-link" :to="more(key)">更多 <ChevronRight class="ic"/></RouterLink></div>
    <div v-if="items(key).length" class="rank-rows"><component v-for="(t,i) in items(key)" :key="t.id" :is="key==='tracks'?'button':'RouterLink'" :to="key==='tracks'?undefined:rankTarget(key,t)" :type="key==='tracks'?'button':undefined" class="rank-row" :title="rankName(key,t)" @click="key==='tracks'&&play(t)"><span class="rank-no">{{String(i+1).padStart(2,'0')}}</span><Cover class="rank-art" :class="{round:key==='artists'}" :cover="t.cover" :alt="rankName(key,t)"/><div class="rank-details"><div class="rank-top"><span class="rank-name">{{rankName(key,t)}}</span><span class="rank-time">{{duration(t.seconds)}}</span></div><div v-if="key!=='artists'" class="rank-meta">{{rankMeta(key,t)}}</div><div class="rank-meter" aria-hidden="true"><span :style="{width:ratio(key,t)+'%'}"/></div></div></component></div><div v-else class="empty-state">{{busy?'正在加载…':'暂无聆听记录'}}</div>
   </section></div>
  </template>
  <button v-if="section&&data[section]?.more" class="btn load-more" :disabled="busy" @click="load({append:true})">{{busy?'正在加载…':'加载更多'}}</button>
  <p v-if="!section" class="footer-note">RESONANCE · Personal Music Archive</p>
 </div>
</section>
</template>

<style scoped>
.home-view{container-type:inline-size;min-width:0;max-width:1480px!important}
.home-layout{min-width:0}
.home-layout button:not(.btn):not(.icon-btn){border:0;background:none;color:inherit;font:inherit;cursor:pointer}
.home-layout h1{font-size:35px;font-weight:680;letter-spacing:-.045em;line-height:1.15}
.home-layout h2{font-size:19px;font-weight:650;letter-spacing:-.025em}
.home-layout h3{font-size:17px;font-weight:630;margin:0}
.home-layout .eyebrow{font-size:10px;letter-spacing:.16em;font-weight:680;color:var(--muted);margin-bottom:9px}
.page-heading{display:flex;justify-content:space-between;align-items:end;gap:14px;margin-bottom:26px}
.page-heading p{font-size:13px;color:var(--muted);margin-top:8px}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px;margin-bottom:29px}
.stat{position:relative;display:flex;align-items:center;gap:15px;text-align:left;padding:20px 16px;min-height:99px;background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);transition:background .15s,border-color .15s;min-width:0}
.stat:hover{background:var(--surface2);border-color:var(--line2)}
.stat-icon{width:30px;height:30px;stroke-width:1.5;color:var(--accent);flex:none;margin:0 4px}
.stat-copy{min-width:0}.stat strong{display:block;font-size:28px;font-weight:650;line-height:1.12;letter-spacing:-.04em;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.stat span{display:block;font-size:12px;color:var(--muted);margin-top:6px}.stat .arrow{position:absolute;top:13px;right:12px;color:var(--dim);width:15px;height:15px}
.home-layout .panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);min-width:0}
.recent{padding:22px 22px 20px;margin-bottom:31px}.home-layout .section-head{display:flex;align-items:center;justify-content:space-between;gap:12px;min-width:0;margin:0 0 19px}
.section-left,.section-right{display:flex;align-items:center;gap:13px;min-width:0}.section-right{gap:6px}
.tabs{display:flex;gap:4px;align-items:center;min-width:0}.home-layout .tab{height:33px;position:relative;white-space:nowrap;padding:0 10px;color:var(--muted)!important;font-size:12px!important;font-weight:530}
.home-layout .tab[aria-selected=true]{color:var(--text)!important;font-weight:650}.tab[aria-selected=true]:after{content:'';position:absolute;bottom:0;left:10px;right:10px;height:2px;border-radius:2px;background:var(--accent)}
.home-layout .outline{width:34px;height:34px;border:1px solid var(--line2);background:var(--surface);border-radius:7px}.home-layout .outline:hover:not(:disabled){background:var(--surface2)}
.text-link{display:inline-flex;align-items:center;gap:5px;white-space:nowrap;color:var(--muted);font-size:12px;padding:5px 1px}.text-link:hover{color:var(--accent)}.text-link .ic{width:14px;height:14px}
.carousel{display:grid;grid-auto-flow:column;grid-auto-columns:calc((100% - 64px)/5);gap:16px;overflow-x:auto;scroll-snap-type:x mandatory;scroll-behavior:smooth;scrollbar-width:none}.carousel::-webkit-scrollbar{display:none}
.activity-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:18px}
.music-card{min-width:0;scroll-snap-align:start}.home-layout .artwrap{position:relative;display:block;width:100%;padding:0;aspect-ratio:1;overflow:hidden;border-radius:5px;box-shadow:0 4px 16px #0002;text-align:left}
.artwrap :deep(.art){width:100%;height:100%;object-fit:cover;transition:filter .18s}.artwrap:hover :deep(.art){filter:brightness(.9)}
.quality{position:absolute;bottom:7px;left:7px;max-width:calc(100% - 14px);color:#f5f5f6;border:1px solid #ffffff24;background:#16191cc9;backdrop-filter:blur(8px);padding:3px 5px;border-radius:4px;font-size:9px;white-space:nowrap}
.home-layout .cover-play{position:absolute;right:7px;bottom:7px;width:32px;height:32px;border-radius:50%;background:#f5f5f5;color:#242832;display:grid;place-items:center;opacity:0;transition:opacity .15s}.artwrap:hover .cover-play,.artwrap:focus-visible .cover-play{opacity:1}
.card-time{font-size:11px;color:var(--dim);margin-top:11px}.home-layout .card-title{font-size:14px!important;font-weight:630!important;display:block;margin-top:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;width:100%;text-align:left;padding:0}.home-layout .card-title:hover,.card-album:hover{color:var(--accent)}
.card-sub,.card-album{display:block;font-size:12px;color:var(--muted);overflow:hidden;white-space:nowrap;text-overflow:ellipsis;margin-top:4px}.card-album{font-size:11px;color:var(--dim)}
.listening-head{display:flex;align-items:center;justify-content:space-between;gap:14px;margin:0 0 15px}.listening-head p{color:var(--muted);font-size:12px;margin-top:6px}.period{display:flex;padding:3px;border:1px solid var(--line);border-radius:7px;background:var(--surface);gap:2px}.home-layout .period button{font-size:12px!important;color:var(--muted)!important;padding:6px 9px;border-radius:4px;white-space:nowrap}.home-layout .period button[aria-pressed=true]{color:var(--text)!important;background:var(--surface2);font-weight:620}
.rank-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:15px}.rank-panel{padding:20px 21px 18px}.rank-panel .section-head{margin-bottom:18px}.rank-rows{display:grid;gap:15px}
.home-layout .rank-row{display:grid;grid-template-columns:20px 58px minmax(0,1fr);gap:12px;align-items:center;width:100%;text-align:left;padding:0;min-width:0;border-radius:5px}.rank-row:hover .rank-name{color:var(--accent)}.rank-no{font-size:12px;font-variant-numeric:tabular-nums;color:var(--dim);text-align:center}
.home-layout :deep(.rank-art){width:58px;height:58px;object-fit:cover;background:var(--surface2);border-radius:5px}.home-layout :deep(.rank-art.round){border-radius:50%}.rank-details{min-width:0;display:flex;flex-direction:column;gap:7px}.rank-top{display:flex;align-items:center;justify-content:space-between;gap:8px;min-width:0}.rank-name{font-size:13px;font-weight:630;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.rank-time{font-size:12px;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600;color:var(--text);flex:none}.rank-meta{font-size:11px;color:var(--muted);overflow:hidden;white-space:nowrap;text-overflow:ellipsis;line-height:1.1}.rank-meter{height:5px;width:100%;background:var(--surface2);border-radius:4px;overflow:hidden}.rank-meter span{display:block;height:100%;border-radius:4px;background:var(--accent);opacity:.82;transition:width .22s}
.single-rank .rank-panel{grid-column:1/-1}.single-rank .rank-rows{width:100%;max-width:none}.footer-note{color:var(--dim);font-size:11px;text-align:center;margin-top:27px}
@container (max-width:1100px){.rank-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.tracks-panel{grid-column:1/-1}.tracks-panel .rank-rows{grid-template-columns:repeat(2,minmax(0,1fr))}.single-rank .rank-rows{grid-template-columns:1fr}}
@container (max-width:950px){.carousel{grid-auto-columns:calc((100% - 48px)/4)}.stat{gap:10px;padding:17px 12px}.stat-icon{width:26px;height:26px}.recent{padding:18px}.rank-panel{padding:18px 15px}.rank-row{gap:9px}.stat strong{font-size:25px}}
@container (max-width:690px){.carousel{grid-auto-columns:calc((100% - 32px)/3)}.stats{gap:9px}.stat{min-height:86px}.stat-icon{width:22px;height:22px}.stat strong{font-size:22px}.stat .arrow{top:9px;right:7px;width:12px;height:12px}.rank-grid{grid-template-columns:1fr}.tracks-panel .rank-rows{grid-template-columns:1fr}}
@media(max-width:740px){.page-heading{margin-bottom:20px}.home-layout h1{font-size:30px}.home-layout h2{font-size:17px}.stats{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;margin-bottom:22px}.stat{padding:13px 11px;min-height:79px;gap:11px}.stat-icon{width:26px;height:26px}.stat strong{font-size:25px}.stat span{margin-top:3px}.recent{padding:15px 12px;margin-bottom:25px}.recent .section-head{flex-wrap:wrap;row-gap:9px;margin-bottom:13px}.recent .section-left{gap:5px;flex-wrap:wrap}.recent .section-right{margin-left:auto}.recent .section-right .text-link{font-size:11px}.home-layout .tab{padding:0 7px;font-size:11px!important}.tab[aria-selected=true]:after{left:7px;right:7px}.carousel{grid-auto-columns:calc((100% - 22px)/2.25);gap:11px}.activity-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.card-title{font-size:13px}.card-sub{font-size:11px}.listening-head{align-items:flex-start;flex-wrap:wrap;gap:12px}.home-layout .period button{padding:6px 8px;font-size:11px!important}.rank-panel{padding:17px 14px}.rank-rows{gap:13px}.home-layout :deep(.rank-art){width:54px;height:54px}.home-layout .rank-row{grid-template-columns:18px 54px minmax(0,1fr)}.rank-time{font-size:11px}.home-layout .cover-play{opacity:1;width:28px;height:28px}}
@container (max-width:530px){.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.rank-grid{grid-template-columns:1fr}.tracks-panel .rank-rows{grid-template-columns:1fr}.recent .section-head,.listening-head{flex-wrap:wrap}.recent .section-right{margin-left:auto}}
@media(prefers-reduced-motion:reduce){.carousel{scroll-behavior:auto}.rank-meter span{transition:none}}
</style>
