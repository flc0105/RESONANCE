<script setup>
import {computed,ref,watch,nextTick,onMounted,onBeforeUnmount} from 'vue'
import {calendarWeeks,listeningLevel,listeningDayLabel} from './listening-calendar.js'
const props=defineProps({days:{type:Array,required:true},busy:Boolean})
const weeks=computed(()=>calendarWeeks(props.days)),scroller=ref(null),selected=ref(null),tooltip=ref(null),tooltipLabel=ref(''),tooltipPosition=ref({})
const total=computed(()=>props.days.reduce((n,d)=>n+d.seconds,0)),activeDays=computed(()=>props.days.filter(d=>d.seconds>0).length)
const selectedDay=computed(()=>props.days.find(d=>d.date===selected.value))
const range=computed(()=>props.days.length?[props.days[0].date,props.days.at(-1).date].map(d=>d.replaceAll('-','/')).join(' – '):'')
// Match the approved Demo: omit the partial opening month when the range starts after mid-month.
const months=computed(()=>weeks.value.flatMap((week,i)=>week.month&&(i!==0||Number(props.days[0].date.slice(-2))<=15||week.days.some(d=>d?.date.endsWith('-01')))?[{label:week.month,column:i+1}]:[]))
let observer,tooltipRequest=0,atEnd=true
function hideTooltip(){tooltipRequest++;tooltipLabel.value=''}
async function showTooltip(event,day){
  const target=event.currentTarget,request=++tooltipRequest
  tooltipLabel.value=listeningDayLabel(day)
  await nextTick()
  if(request!==tooltipRequest||!tooltip.value)return
  const r=target.getBoundingClientRect(),t=tooltip.value.getBoundingClientRect()
  tooltipPosition.value={left:`${Math.max(5,Math.min(window.innerWidth-t.width-5,r.left+r.width/2-t.width/2))}px`,top:`${r.top>t.height+8?r.top-t.height-7:r.bottom+7}px`}
}
function clipMonths(){
  const el=scroller.value
  if(!el)return
  const r=el.getBoundingClientRect()
  for(const label of el.querySelectorAll('.calendar-months span')){const q=label.getBoundingClientRect();label.style.visibility=q.left<r.left||q.right>r.right?'hidden':'visible'}
}
function onScroll(){const el=scroller.value;if(el)atEnd=el.scrollWidth-el.clientWidth-el.scrollLeft<2;hideTooltip();clipMonths()}
function onResize(){if(scroller.value&&atEnd)scroller.value.scrollLeft=scroller.value.scrollWidth;hideTooltip();clipMonths()}
watch(scroller,el=>{observer?.disconnect();if(el){observer?.observe(el);atEnd=true;onResize()}},{flush:'post'})
watch(()=>[props.days[0]?.date,props.days.at(-1)?.date],async()=>{await nextTick();atEnd=true;onResize()},{immediate:true})
onMounted(()=>{observer=new ResizeObserver(onResize);if(scroller.value)observer.observe(scroller.value);window.addEventListener('scroll',hideTooltip,true);window.addEventListener('resize',hideTooltip)})
onBeforeUnmount(()=>{observer?.disconnect();window.removeEventListener('scroll',hideTooltip,true);window.removeEventListener('resize',hideTooltip)})
</script>
<template>
  <section class="panel listening-calendar" aria-label="聆听日历">
    <div class="calendar-head"><h2>聆听日历</h2><span v-if="range" class="calendar-range">{{range}}</span></div>
    <p class="calendar-summary">最近 {{props.days.length||365}} 天 · <b>{{activeDays}}</b> 天有聆听记录 · <b>{{Math.floor(total/3600)}}</b> 小时 <b>{{Math.floor(total/60)%60}}</b> 分钟</p>
    <div v-if="weeks.length" class="calendar-layout" :style="{'--weeks':weeks.length}">
      <div class="calendar-weekdays" aria-hidden="true"><span></span><span>周一</span><span></span><span>周三</span><span></span><span>周五</span><span></span></div>
      <div ref="scroller" class="calendar-scroll" tabindex="0" aria-label="聆听日历，按周横向滚动" @scroll="onScroll">
        <div class="calendar-inner">
          <div class="calendar-months"><span v-for="month in months" :key="month.column" :style="{gridColumn:month.column}">{{month.label}}</span></div>
          <div class="calendar-grid"><template v-for="(week,i) in weeks" :key="i"><template v-for="(day,j) in week.days" :key="j"><button v-if="day" type="button" class="calendar-day" :class="'level-'+listeningLevel(day.seconds)" :aria-label="listeningDayLabel(day)" :aria-pressed="selected===day.date" @pointerenter="showTooltip($event,day)" @pointerleave="hideTooltip" @focus="showTooltip($event,day)" @blur="hideTooltip" @click="selected=day.date"/><span v-else class="calendar-blank" aria-hidden="true"/></template></template></div>
        </div>
      </div>
    </div>
    <div v-else class="empty-state">{{busy?'正在加载…':'暂无聆听记录'}}</div>
    <div class="calendar-footer"><span aria-live="polite">{{selectedDay?listeningDayLabel(selectedDay):'点击日期查看聆听时长'}}</span><div class="calendar-legend" aria-label="颜色按时长：0、少于30分钟、30至60分钟、1至3小时、3小时以上"><span>少</span><i v-for="i in 5" :key="i" class="calendar-swatch" :class="'level-'+(i-1)" :title="['0','不足30分钟','30分钟至1小时','1至3小时','3小时以上'][i-1]"/><span>多</span></div></div>
    <Teleport to="body"><div v-if="tooltipLabel" ref="tooltip" class="calendar-tooltip" role="tooltip" :style="tooltipPosition">{{tooltipLabel}}</div></Teleport>
  </section>
</template>
<style scoped>
/* The approved HTML Demo's hierarchy, spacing, palette and feedback are retained.
   Scale the 15px Demo squares, 3px gaps and 3px corners together.
   The panel content box supplies the width; small screens retain readable cells. */
.listening-calendar{padding:19px 21px 16px;min-width:0;container-type:inline-size;background:var(--surface);border:1px solid var(--line);border-radius:8px;--l0:var(--surface2);--l1:color-mix(in srgb,var(--accent) 25%,var(--surface2));--l2:color-mix(in srgb,var(--accent) 48%,var(--surface2));--l3:color-mix(in srgb,var(--accent) 73%,var(--surface2));--l4:var(--accent)}
.calendar-head{display:flex;align-items:baseline;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px}
.calendar-head h2{font-size:19px;font-weight:650;letter-spacing:-.025em;margin:0}
.calendar-range{color:var(--muted);font-size:12px}
.calendar-summary{font-size:12px;color:var(--muted);line-height:1.6;margin:0 0 17px}
.calendar-summary b{font-weight:650;color:var(--text)}
.calendar-layout{--ratio:.2;--cell:max(12px,calc((100cqw - 40px)/(var(--weeks) + (var(--weeks) - 1)*var(--ratio))));--gap:calc(var(--cell)*var(--ratio));display:flex;gap:9px;min-width:0;align-items:start}
.calendar-weekdays{flex:none;width:27px;padding-top:21px;display:grid;grid-template-rows:repeat(7,var(--cell));gap:var(--gap);font-size:10px;line-height:var(--cell);color:var(--muted);text-align:right;white-space:nowrap}
.calendar-scroll{flex:1;min-width:0;overflow-x:auto;overflow-y:hidden;scrollbar-width:thin;padding:0 2px 5px;overscroll-behavior-inline:contain}
.calendar-inner{width:max-content}
.calendar-months{display:grid;grid-template-columns:repeat(var(--weeks),var(--cell));gap:var(--gap);height:21px;align-items:start;font-size:11px;color:var(--muted);white-space:nowrap}
.calendar-months span{width:max-content;overflow:visible;line-height:16px;pointer-events:none}
.calendar-grid{display:grid;grid-template-columns:repeat(var(--weeks),var(--cell));grid-template-rows:repeat(7,var(--cell));gap:var(--gap);grid-auto-flow:column;width:max-content}
.calendar-day,.calendar-blank,.calendar-swatch{width:var(--cell);height:var(--cell);border-radius:var(--gap);padding:0;display:block;min-width:0;min-height:0;box-sizing:border-box}
.calendar-day{border:1px solid color-mix(in srgb,var(--text) 5%,transparent);touch-action:manipulation;cursor:pointer}
.level-0{background:var(--l0)}.level-1{background:var(--l1)}.level-2{background:var(--l2)}.level-3{background:var(--l3)}.level-4{background:var(--l4)}
.calendar-day:hover,.calendar-day:focus-visible,.calendar-day[aria-pressed=true]{outline:1px solid var(--text);outline-offset:1px;z-index:1}
.calendar-footer{display:flex;justify-content:space-between;align-items:center;gap:9px;flex-wrap:wrap;margin:10px 0 0 36px;min-height:19px}
.calendar-footer span{font-size:11px;color:var(--muted)}
.calendar-legend{display:flex;align-items:center;gap:4px;flex:none}.calendar-legend .calendar-swatch{width:11px;height:11px;border-radius:2px}
.calendar-tooltip{position:fixed;z-index:20;pointer-events:none;border:1px solid var(--line2);border-radius:6px;background:var(--surface);color:var(--text);box-shadow:0 5px 18px #0004;padding:8px 10px;font-size:12px;white-space:nowrap}
@media(max-width:740px){.listening-calendar{padding:15px 12px}.calendar-head h2{font-size:17px}.calendar-range{font-size:11px}.calendar-summary{font-size:11px;margin-bottom:12px}.calendar-footer{margin-left:0}}
</style>
