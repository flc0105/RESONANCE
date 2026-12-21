<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {browserStorage} from '../../app/session/session-state.js'
import {HOME_LAYOUT_KEY,readHomeLayout} from './home-layout.js'
import ListeningCalendar from './ListeningCalendar.vue'
import SourceDistribution from './SourceDistribution.vue'
import GenreRank from './GenreRank.vue'
import UiChoiceGroup from '../../shared/ui/UiChoiceGroup.vue'
import ArtistCredit from '../library/components/ArtistCredit.vue'
import {useRoute} from 'vue-router'
import {ChevronLeft,ChevronRight} from 'lucide-vue-next'
import {quality} from '../../shared/format/media.js'
import {useLibrary} from '../library/library'
import {usePlayer} from '../playback/player'
import Cover from '../library/components/Cover.vue'
import IconButton from '../../shared/ui/IconButton.vue'
import UiPageHeading from '../../shared/ui/UiPageHeading.vue'
import {useHomePage} from './home-page.js'
const l=useLibrary(),p=usePlayer(),route=useRoute()
const storage=browserStorage(),layout=ref(readHomeLayout(storage))
function syncLayout(event){if(event.storageArea===storage&&(event.key===HOME_LAYOUT_KEY||event.key===null))layout.value=readHomeLayout(storage)}
onMounted(()=>window.addEventListener('storage',syncLayout))
onBeforeUnmount(()=>window.removeEventListener('storage',syncLayout))
const {
  renderRegions,stats,titles,rankDefinition,charts,calendarSelection,calendarYearOptions,calendarKey,chooseCalendar,loading,periods,period,activity,visibleShelves,selectedActivity,showRankings,data,busy,rankBusy,shelfFailed,rankFailed,rankLoading,rankError,error,
  section,isActivity,rankKinds,items,recentItems,summary,carousel,canPrev,
  canNext,updateArrows,slide,chooseActivity,more,load,count,duration,
  activityTime,rankName,rankTarget,play,ratio
}=useHomePage({l,p,route,layout})
// A function ref retains the single carousel element inside the keyed region loop.
const setCarousel=el=>{carousel.value=el}
</script>

<template>
<section class="view runtime-view home-view" id="home">
 <div class="home-layout">
  <UiPageHeading class="page-heading">
   <template #eyebrow>{{section&&!isActivity?'LISTENING':'HOME'}}</template>
   <template #title>{{titles[section]||'主页'}}</template>
   <template v-if="!section" #subtitle>你的音乐收藏与聆听记录</template>
   <template v-if="section" #actions><RouterLink class="btn" to="/home"><ChevronLeft class="ic"/>返回主页</RouterLink></template>
  </UiPageHeading>
  <template v-for="region in renderRegions" :key="region">
  <div v-if="error&&(region==='shelves'||(section&&region==='listening'))" class="notice error-text">{{error}} <button class="btn" @click="load()">重试</button></div>
  <div v-if="region==='stats'" class="stats">
   <RouterLink v-for="s in stats" :key="s.id" class="stat" :class="{'stat-measure':s.id==='duration'||s.id==='size'}" :to="s.path"><component :is="s.icon" class="stat-icon"/><div class="stat-copy"><strong>{{s.format?s.format(s.value):count(s.value)}}</strong><span>{{s.label}}</span></div><ChevronRight class="arrow"/></RouterLink>
  </div>
  <section v-else-if="region==='shelves'" class="panel recent" :aria-label="titles[section||selectedActivity]">
   <div v-if="!section" class="section-head shelf-head" :class="{'many-shelves':visibleShelves.length>3}"><h2 class="shelf-title">{{titles[selectedActivity]}}</h2><UiChoiceGroup v-if="visibleShelves.length>1" class="tabs shelf-tabs" label="专辑分类" variant="tab" :items="visibleShelves" :model-value="selectedActivity" @update:model-value="chooseActivity"/><div class="section-right"><IconButton class="outline" :icon="ChevronLeft" label="上一组" :disabled="!canPrev" @click="slide(-1)"/><IconButton class="outline" :icon="ChevronRight" label="下一组" :disabled="!canNext" @click="slide(1)"/><RouterLink class="text-link" :to="more(selectedActivity)">更多 <ChevronRight class="ic"/></RouterLink></div></div>
   <div v-if="recentItems.length" :ref="setCarousel" :key="section||selectedActivity" :class="section?'activity-grid':'carousel'" tabindex="0" :aria-label="titles[section||selectedActivity]" @scroll.passive="updateArrows">
    <article v-for="t in recentItems" :key="t.id" class="music-card"><RouterLink class="artwrap" :aria-label="t.album" :to="rankTarget('albums',t)"><Cover :cover="t.cover" :alt="t.album"/><span class="quality">{{quality(t)}}</span></RouterLink><div v-if="activityTime(t)" class="card-time">{{activityTime(t)}}</div><RouterLink class="card-title" :title="t.album" :to="rankTarget('albums',t)">{{t.album}}</RouterLink><div class="card-sub" :title="t.albumartist"><ArtistCredit :track="t" primary/></div><div class="card-album">{{t.count}} 首</div></article>
   </div><div v-else-if="!shelfFailed" class="empty-state">{{busy?'正在加载…':'暂无专辑'}}</div>
  </section>
  <template v-else-if="region==='listening'">
   <div class="listening-head" :class="{'home-listening-head':!section}"><div><h2 v-if="!section">聆听统计</h2><p v-if="summary">累计聆听 {{Math.floor(summary.seconds/3600)}} 小时 {{Math.floor(summary.seconds/60)%60}} 分钟 · {{count(summary.plays)}} 次播放</p><p v-else-if="!rankFailed">{{rankBusy?'正在加载…':'暂无聆听记录'}}</p></div><div class="period" aria-label="统计时间范围"><button v-for="pair in periods" :key="pair[0]" :aria-pressed="period===pair[0]" :class="{active:period===pair[0]}" @click="period=pair[0]">{{pair[1]}}</button></div></div>
   <div v-if="rankKinds.length" class="rank-grid" :class="{'single-rank':!!section}"><section v-for="key in rankKinds" :key="key" class="panel rank-panel" :class="{'donut-panel':rankDefinition(key).kind==='donut'}"><div v-if="!section" class="section-head"><h3>{{titles[key]}}</h3><RouterLink class="text-link" :to="more(key)">更多 <ChevronRight class="ic"/></RouterLink></div>
    <GenreRank v-if="rankDefinition(key).kind==='donut'&&items(key).length" :rows="items(key)" :detail="!!section" :duration="duration" :target="t=>rankTarget(key,t)"/><div v-else-if="items(key).length" class="rank-rows"><component v-for="(t,i) in items(key)" :key="t.id" :is="rankDefinition(key).kind==='person'?'RouterLink':'div'" :to="rankDefinition(key).kind==='person'?rankTarget(key,t):undefined" class="rank-row" :title="rankName(key,t)" @click="rankDefinition(key).kind==='track'?play(t):rankDefinition(key).kind==='album'?$router.push(rankTarget(key,t)):undefined"><span class="rank-no">{{String(i+1).padStart(2,'0')}}</span><Cover class="rank-art" :class="{round:rankDefinition(key).kind==='person'}" :cover="t.cover" :alt="rankName(key,t)"/><div class="rank-details"><div class="rank-top"><button v-if="rankDefinition(key).kind==='track'" type="button" class="rank-name artist-credit-title" @click.stop="play(t)">{{rankName(key,t)}}</button><RouterLink v-else-if="rankDefinition(key).kind==='album'" class="rank-name" :to="rankTarget(key,t)" @click.stop>{{rankName(key,t)}}</RouterLink><span v-else class="rank-name">{{rankName(key,t)}}</span><span class="rank-time">{{duration(t.seconds)}}</span></div><div v-if="rankDefinition(key).kind!=='person'" class="rank-meta"><ArtistCredit :track="t" :primary="rankDefinition(key).kind==='album'"/></div><div class="rank-meter" aria-hidden="true"><span :style="{width:ratio(key,t)+'%'}"/></div></div></component></div><div v-else-if="!rankError(key)" class="empty-state">{{rankLoading(key)?'正在加载…':'暂无聆听记录'}}</div>
   </section></div>
  </template>
  <ListeningCalendar v-else-if="region==='calendar'" class="home-calendar" :days="data.calendar?.days||[]" :years="calendarYearOptions" :range-key="calendarSelection" :busy="loading(calendarKey)" @select-range="chooseCalendar"/>
  <section v-else-if="region==='distribution'" class="library-distribution" aria-label="曲库分布">
    <div class="listening-head"><h2>曲库分布</h2></div>
    <div class="distribution-grid"><SourceDistribution class="distribution-panel" v-for="chart in charts" :key="chart.id" :chart="chart" :distribution="data[chart.id]" :busy="loading(chart.id)"/></div>
  </section>
  </template>
  <button v-if="section&&data[section]?.more" class="btn load-more" :disabled="busy" @click="load({append:true})">{{busy?'正在加载…':'加载更多'}}</button>
  <p v-if="!section" class="footer-note">RESONANCE · Personal Music Library</p>
 </div>
</section>
</template>

<style scoped>
.home-view{container-type:inline-size;min-width:0;max-width:1480px!important}
.home-layout{min-width:0}
.home-layout :deep(button:not(.btn):not(.icon-btn):not(.calendar-day):not(.calendar-option)){border:0;background:none;color:inherit;font:inherit;cursor:pointer}
.home-layout h1{font-size:35px;font-weight:680;letter-spacing:-.045em;line-height:1.15}
.home-layout h2{font-size:19px;font-weight:650;letter-spacing:-.025em}
.home-layout h3{font-size:17px;font-weight:630;margin:0}
.home-layout .eyebrow{font-size:10px;letter-spacing:.16em;font-weight:680;color:var(--muted);margin-bottom:9px}
.page-heading{display:flex;justify-content:space-between;align-items:end;gap:14px;margin-bottom:26px}
.page-heading p{font-size:13px;color:var(--muted);margin-top:9px}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px;margin-bottom:29px}
.stat{position:relative;display:flex;align-items:center;gap:15px;text-align:left;padding:20px 16px;min-height:99px;background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);transition:background .15s,border-color .15s;min-width:0}
.stat:hover{background:var(--surface2);border-color:var(--line2)}
.stat-icon{width:30px;height:30px;stroke-width:1.5;color:var(--accent);flex:none;margin:0 4px}
.stat-copy{min-width:0}.stat strong{display:block;font-size:28px;font-weight:650;line-height:1.12;letter-spacing:-.04em;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.stat span{display:block;font-size:12px;color:var(--muted);margin-top:6px}.stat .arrow{position:absolute;top:13px;right:12px;color:var(--dim);width:15px;height:15px}
.home-layout .panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);min-width:0}
.recent{padding:22px 22px 20px;margin-bottom:31px}.home-layout .section-head{display:flex;align-items:center;justify-content:space-between;gap:12px;min-width:0;margin:0 0 19px}
.section-left,.section-right{display:flex;align-items:center;gap:13px;min-width:0}.section-right{gap:6px}
.tabs{display:flex;gap:4px;align-items:center;min-width:0}.home-layout :deep(.tab){height:33px;position:relative;white-space:nowrap;padding:0 10px;color:var(--muted)!important;font-size:12px!important;font-weight:530}
.home-layout :deep(.tab[aria-selected=true]){color:var(--text)!important;font-weight:650}.tabs :deep(.tab[aria-selected=true]):after{content:'';position:absolute;bottom:0;left:10px;right:10px;height:2px;border-radius:2px;background:var(--accent)}
.home-layout .outline{width:34px;height:34px;border:1px solid var(--line2);background:var(--surface);border-radius:7px}.home-layout .outline:hover:not(:disabled){background:var(--surface2)}
.text-link{display:inline-flex;align-items:center;gap:5px;white-space:nowrap;color:var(--muted);font-size:12px;padding:5px 1px}.text-link:hover{color:var(--accent)}.text-link .ic{width:14px;height:14px}
.carousel{display:grid;grid-auto-flow:column;grid-auto-columns:calc((100% - 64px)/5);gap:16px;overflow-x:auto;scroll-snap-type:x mandatory;scroll-behavior:smooth;scrollbar-width:none}.carousel::-webkit-scrollbar{display:none}
.activity-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:18px}
.music-card{min-width:0;scroll-snap-align:start}.home-layout .artwrap{position:relative;display:block;width:100%;padding:0;aspect-ratio:1;overflow:hidden;border-radius:5px;box-shadow:0 4px 16px #0002;text-align:left}
.artwrap :deep(.art){width:100%;height:100%;object-fit:cover;transition:filter .18s}.artwrap:hover :deep(.art){filter:brightness(.9)}
.quality{position:absolute;bottom:7px;left:7px;max-width:calc(100% - 14px);color:#f5f5f6;border:1px solid #ffffff24;background:#16191cc9;backdrop-filter:blur(8px);padding:3px 5px;border-radius:4px;font-size:9px;white-space:nowrap}
.card-time{font-size:11px;color:var(--dim);margin-top:11px}.home-layout .card-title{font-size:14px!important;font-weight:630!important;display:block;margin-top:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;width:100%;text-align:left;padding:0}.home-layout .card-title:hover,.card-album:hover{color:var(--accent)}
.card-sub,.card-album{display:block;font-size:12px;color:var(--muted);overflow:hidden;white-space:nowrap;text-overflow:ellipsis;margin-top:4px}.card-album{font-size:11px;color:var(--dim)}
.listening-head{display:flex;align-items:center;justify-content:space-between;gap:14px;margin:0 0 15px}.home-listening-head{margin-top:24px}.listening-head p{color:var(--muted);font-size:12px;margin-top:6px}.period{display:flex;padding:3px;border:1px solid var(--line);border-radius:7px;background:var(--surface);gap:2px}.home-layout .period button{font-size:12px!important;color:var(--muted)!important;padding:6px 9px;border-radius:4px;white-space:nowrap}.home-layout .period button.active[aria-pressed=true]{color:var(--text)!important;background:var(--surface2);font-weight:650;box-shadow:inset 0 0 0 1px var(--line2)}
.rank-grid,.distribution-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:15px}.rank-panel{padding:20px 21px 18px}.rank-panel,.distribution-panel{min-height:300px;box-sizing:border-box}.single-rank .rank-panel{min-height:0}.rank-panel .section-head{margin-bottom:18px}.donut-panel{display:flex;flex-direction:column}.donut-panel .section-head{flex:none}.rank-rows{display:grid;gap:15px}
.home-layout .rank-row{cursor:pointer;display:grid;grid-template-columns:20px 58px minmax(0,1fr);gap:12px;align-items:center;width:100%;text-align:left;padding:0;min-width:0;border-radius:5px}.rank-row:hover .rank-name{color:var(--accent)}.rank-no{font-size:12px;font-variant-numeric:tabular-nums;color:var(--dim);text-align:center}
.home-layout :deep(.rank-art){width:58px;height:58px;object-fit:cover;background:var(--surface2);border-radius:5px}.home-layout :deep(.rank-art.round){border-radius:50%}.rank-details{min-width:0;display:flex;flex-direction:column;gap:7px}.rank-top{display:flex;align-items:center;justify-content:space-between;gap:8px;min-width:0}.rank-name{font-size:13px;font-weight:630;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.rank-time{font-size:12px;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600;color:var(--text);flex:none}.rank-meta{font-size:11px;color:var(--muted);overflow:hidden;white-space:nowrap;text-overflow:ellipsis;line-height:1.1}.rank-meter{height:5px;width:100%;background:var(--surface2);border-radius:4px;overflow:hidden}.rank-meter span{display:block;height:100%;border-radius:4px;background:var(--accent);opacity:.82;transition:width .22s}
.single-rank .rank-panel{grid-column:1/-1}.single-rank .rank-rows{width:100%;max-width:none}.footer-note{color:var(--dim);font-size:11px;text-align:center;margin-top:27px}
@container (max-width:1100px){.rank-grid,.distribution-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.single-rank .rank-rows{grid-template-columns:1fr}}
@container (max-width:950px){.carousel{grid-auto-columns:calc((100% - 48px)/4)}.stat{gap:10px;padding:17px 12px}.stat-icon{width:26px;height:26px}.recent{padding:18px}.rank-panel{padding:18px 15px}.rank-row{gap:9px}.stat strong{font-size:25px}}
@container (max-width:690px){.carousel{grid-auto-columns:calc((100% - 32px)/3)}.stats{gap:9px}.stat{min-height:86px}.stat-icon{width:22px;height:22px}.stat strong{font-size:22px}.stat .arrow{top:9px;right:7px;width:12px;height:12px}.rank-grid,.distribution-grid{grid-template-columns:1fr}}
@media(max-width:740px){.page-heading{margin-bottom:20px}.home-layout h1{font-size:30px}.home-layout h2{font-size:17px}.stats{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px;margin-bottom:22px}.stat{padding:13px 11px;min-height:79px;gap:11px}.stat-icon{width:26px;height:26px}.stat strong{font-size:25px}.stat span{margin-top:3px}.recent{padding:15px 12px;margin-bottom:25px}.recent .section-head{flex-wrap:wrap;row-gap:9px;margin-bottom:13px}.recent .section-left{gap:5px;flex-wrap:wrap}.recent .section-right{margin-left:auto}.recent .section-right .text-link{font-size:11px}.home-layout :deep(.tab){padding:0 7px;font-size:11px!important}.tabs :deep(.tab[aria-selected=true]):after{left:7px;right:7px}.carousel{grid-auto-columns:calc((100% - 22px)/2.25);gap:11px}.activity-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.card-title{font-size:13px}.card-sub{font-size:11px}.listening-head{align-items:flex-start;flex-wrap:wrap;gap:12px}.home-layout .period button{padding:6px 8px;font-size:11px!important}.rank-panel{padding:17px 14px}.rank-rows{gap:13px}.home-layout :deep(.rank-art){width:54px;height:54px}.home-layout .rank-row{grid-template-columns:18px 54px minmax(0,1fr)}.rank-time{font-size:11px}}
@container (max-width:530px){.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.rank-grid,.distribution-grid{grid-template-columns:1fr}.recent .section-head,.listening-head{flex-wrap:wrap}.recent .section-right{margin-left:auto}}
@media(prefers-reduced-motion:reduce){.carousel{scroll-behavior:auto}.rank-meter span{transition:none}}
.shelf-head{display:flex;flex-wrap:wrap;gap:8px 16px!important}.shelf-title{flex:none;white-space:nowrap}.shelf-tabs{flex:1 1 auto;overflow-x:auto;scrollbar-width:none;max-width:100%;flex-wrap:nowrap}.shelf-tabs::-webkit-scrollbar{display:none}.shelf-tabs :deep(.tab){flex:none}.shelf-head .section-right{margin-left:auto;flex:none}.home-calendar,.library-distribution{margin-top:24px;min-width:0}.library-distribution .listening-head{margin-bottom:15px}.stat-measure strong{font-size:clamp(17px,2cqw,24px)}
@container(max-width:1100px){.shelf-head.many-shelves .shelf-tabs{order:3;flex:1 0 100%}}
@container(max-width:530px){.shelf-head .shelf-tabs{order:3;flex:1 0 100%}}
@container(max-width:690px){.stat-measure strong{font-size:18px}}
@media(max-width:740px){.rank-grid,.distribution-grid{grid-template-columns:1fr}.rank-panel,.distribution-panel{min-height:260px}.single-rank .rank-panel{min-height:0}.stat-measure strong{font-size:18px}.shelf-head .shelf-tabs{order:3;flex:1 0 100%}.shelf-tabs :deep(.tab){font-size:12px!important}}
</style>
