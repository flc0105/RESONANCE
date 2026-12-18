<script setup>
import {computed} from 'vue'
import {browseLocation} from '../library/browse-state.js'
const props=defineProps({sources:{type:Array,required:true},busy:Boolean,chart:{type:Object,required:true}})
const rows=computed(()=>[...props.sources].sort((a,b)=>b.count-a.count||String(a.name).localeCompare(String(b.name))))
const total=computed(()=>rows.value.reduce((n,r)=>n+r.count,0))
const percent=n=>total.value?100*n/total.value:0
const target=row=>props.chart.field?browseLocation(props.chart.field,row.name,'tracks'):{path:'/tracks',query:{[props.chart.filter]:row.name}}
const more=computed(()=>props.chart.field?browseLocation(props.chart.field):props.chart.path)
const count=n=>Number(n).toLocaleString('en-US')
</script>
<template>
  <section class="panel source-distribution" :aria-label="chart.label">
    <div class="source-head"><h2>{{chart.label}}</h2><RouterLink class="source-link" :to="more">更多</RouterLink></div>
    <p class="source-total">{{count(total)}} 首曲目 · {{rows.length}} 类{{chart.unit}}</p>
    <div v-if="rows.length" class="source-rows"><component :is="row.name?'RouterLink':'div'" v-for="row in rows" :key="row.name" :to="row.name?target(row):undefined" class="source-row"><span class="source-name" :title="row.name||'未标记'">{{row.name||'未标记'}}</span><span class="source-meter"><span :style="{width:percent(row.count)+'%'}"/></span><span class="source-count">{{count(row.count)}} · {{percent(row.count).toFixed(1)}}%</span></component></div>
    <div v-else class="empty-state">{{busy?'正在加载…':'暂无'+chart.unit}}</div>
  </section>
</template>
<style scoped>
.source-distribution{padding:20px 22px;min-width:0}.source-head{display:flex;justify-content:space-between;align-items:center;gap:10px}.source-link,.source-total{color:var(--muted);font-size:12px}.source-link:hover{color:var(--accent)}.source-total{margin:6px 0 17px}.source-rows{display:grid;gap:12px;max-height:320px;overflow-y:auto;scrollbar-width:thin}.source-row{display:grid;grid-template-columns:minmax(70px,1fr) minmax(30px,3fr) minmax(92px,auto);align-items:center;gap:12px;font-size:12px;min-width:0}.source-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.source-row:hover .source-name{color:var(--accent)}.source-meter{height:7px;border-radius:4px;background:var(--surface2);overflow:hidden}.source-meter>span{display:block;height:100%;border-radius:4px;background:var(--accent)}.source-count{font-variant-numeric:tabular-nums;text-align:right;color:var(--muted)}
@container(max-width:690px){.source-distribution{padding:16px 12px}.source-row{gap:8px;grid-template-columns:minmax(60px,1fr) minmax(20px,2fr) minmax(80px,auto)}}
</style>
