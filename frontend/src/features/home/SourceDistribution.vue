<script setup>
import {computed} from 'vue'
import {ChevronRight} from 'lucide-vue-next'
import {browseLocation} from '../library/browse-state.js'
const props=defineProps({distribution:{type:[Array,Object],default:null},busy:Boolean,chart:{type:Object,required:true}})
const isGenre=computed(()=>props.chart.id==='libraryGenres')
const rows=computed(()=>[...(isGenre.value?props.distribution?.items||[]:props.distribution||[])].sort((a,b)=>b.count-a.count||String(a.name).localeCompare(String(b.name))))
const previewRows=computed(()=>rows.value.slice(0,6))
const total=computed(()=>isGenre.value?props.distribution?.total||0:rows.value.reduce((n,r)=>n+r.count,0))
const percent=n=>total.value?100*n/total.value:0
const target=row=>isGenre.value?{path:'/genres',query:{key:row.id,scope:'tracks'}}:props.chart.field?browseLocation(props.chart.field,row.name,'tracks'):props.chart.filter?{path:'/tracks',query:{[props.chart.filter]:row.name}}:undefined
const more=computed(()=>props.chart.field?browseLocation(props.chart.field):props.chart.path)
const count=n=>Number(n).toLocaleString('en-US')
</script>
<template>
  <section class="panel source-distribution" :aria-label="chart.label">
    <div class="source-head"><h3>{{chart.label}}</h3><RouterLink v-if="more" class="source-link" :to="more">更多 <ChevronRight class="ic"/></RouterLink></div>
    <div v-if="rows.length" class="source-rows"><component :is="row.name&&more?'RouterLink':'div'" v-for="row in previewRows" :key="row.id??row.name" :to="row.name?target(row):undefined" class="source-row"><span class="source-name" :title="row.name||'未标记'">{{row.name||'未标记'}}</span><span class="source-count">{{count(row.count)}} · {{percent(row.count).toFixed(1)}}%</span><span class="source-meter"><span :style="{width:percent(row.count)+'%'}"/></span></component></div>
    <div v-else class="empty-state">{{busy?'正在加载…':'暂无'+chart.unit}}</div>
  </section>
</template>
<style scoped>
.source-distribution{padding:20px 22px;min-width:0}.source-head{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:18px}.source-link{display:inline-flex;align-items:center;gap:5px;white-space:nowrap;color:var(--muted);font-size:12px}.source-link .ic{width:14px;height:14px}.source-link:hover{color:var(--accent)}.source-head h3{font-size:17px;font-weight:630;margin:0}.source-rows{display:grid;gap:17px}.source-row{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:7px 12px;font-size:12px;min-width:0}.source-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.source-row:hover .source-name{color:var(--accent)}.source-meter{grid-column:1/-1;height:7px;border-radius:4px;background:var(--surface2);overflow:hidden}.source-meter>span{display:block;height:100%;border-radius:4px;background:var(--accent)}.source-count{font-variant-numeric:tabular-nums;text-align:right;color:var(--muted)}
@container(max-width:690px){.source-distribution{padding:16px 12px}.source-row{gap:7px 8px}}
</style>
