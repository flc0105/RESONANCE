<script setup>
import {computed,ref,onMounted,onBeforeUnmount} from 'vue'
import {Image,Disc3,AudioWaveform} from 'lucide-vue-next'
import {api} from '../../../core/http/api'
import {useLibrary} from '../library'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
import {byteSize} from '../../../shared/format/media.js'
const l=useLibrary(),endpoint='/library/maintenance/cache',categories=[{id:'artwork',label:'人物图片',icon:Image},{id:'cover',label:'专辑封面',icon:Disc3},{id:'waveform',label:'波形缓存',icon:AudioWaveform}],stats=ref({}),selected=ref(categories.map(c=>c.id)),loading=ref(false),busy=ref(false),error=ref('')
let serial=0,controller
const available=computed(()=>categories.filter(c=>stats.value[c.id]?.count)),chosen=computed(()=>available.value.filter(c=>selected.value.includes(c.id))),total=computed(()=>chosen.value.reduce((sum,c)=>sum+(stats.value[c.id]?.bytes||0),0)),totalCount=computed(()=>chosen.value.reduce((sum,c)=>sum+stats.value[c.id].count,0)),canClean=computed(()=>available.value.length>0),canCleanSelected=computed(()=>chosen.value.length>0)
function toggle(id,v){selected.value=v?[...new Set([...selected.value,id])]:selected.value.filter(key=>key!==id)}
async function refresh(){if(busy.value)return;controller?.abort();controller=new AbortController();const n=++serial,signal=controller.signal;loading.value=true;error.value='';try{const data=await api(endpoint,'GET',undefined,signal);if(n===serial&&!signal.aborted)stats.value=data}catch(e){if(n===serial&&!signal.aborted)error.value=e.message}finally{if(n===serial)loading.value=false}}
async function clean(all=false){
  if(loading.value||busy.value)return
  const ids=(all?categories:chosen.value).map(c=>c.id);if(!ids.length)return
  busy.value=true;error.value=''
  try{const r=await api(endpoint+'/clean','POST',{categories:ids});stats.value=r.remaining;const removed=Object.values(r.removed);l.notify(`已清理 ${removed.reduce((n,v)=>n+v.count,0)} 个文件 · ${byteSize(removed.reduce((n,v)=>n+v.bytes,0))}`);if(r.errors.length)error.value='部分文件未能清理，请重试。'}catch(e){error.value=e.message}finally{busy.value=false}
}
onMounted(refresh);onBeforeUnmount(()=>{serial++;controller?.abort()})
defineExpose({refresh,clean,loading,busy,canClean,canCleanSelected})
</script>
<template>
  <div class="cache-maintenance">
    <div class="cache-list">
      <div v-for="c in categories" :key="c.id" class="cache-card" :class="{'selected':selected.includes(c.id)&&!!stats[c.id]?.count}">
        <div class="cache-card-head"><component :is="c.icon" class="ic"/><strong>{{c.label}}</strong><UiCheckbox :aria-label="c.label" :model-value="selected.includes(c.id)&&!!stats[c.id]?.count" :disabled="loading||busy||!stats[c.id]?.count" @update:model-value="toggle(c.id,$event)"/></div>
        <div class="cache-card-value"><strong>{{stats[c.id]?byteSize(stats[c.id].bytes):'—'}}</strong><span class="muted small">{{stats[c.id]?.count??'—'}} 个</span></div>
      </div>
    </div>
    <div class="cache-total"><div><strong>所选可清理空间</strong><span class="muted small">{{totalCount}} 个文件</span></div><strong class="cache-total-value">{{byteSize(total)}}</strong></div>
    <p v-if="loading" class="muted small" role="status">正在检查…</p><p v-if="error" class="error-text small" role="alert">{{error}}</p>
  </div>
</template>
<style scoped>
.cache-maintenance{display:grid;gap:14px;align-content:start;min-width:0}.cache-list{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.cache-card{display:grid;gap:14px;min-width:0;border:1px solid var(--line);border-radius:9px;padding:14px;background:var(--surface)}.cache-card.selected{border-color:var(--accent)}.cache-card-head{display:flex;align-items:center;gap:8px;min-width:0}.cache-card-head>.ic{color:var(--muted);flex:none}.cache-card-head>strong{flex:1;min-width:0;font-size:13px;overflow-wrap:anywhere}.cache-card-value{display:flex;align-items:baseline;justify-content:space-between;gap:8px;flex-wrap:wrap}.cache-card-value>strong{font-size:20px;font-weight:650;font-variant-numeric:tabular-nums}.cache-total{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 14px;background:var(--surface2);border-radius:9px}.cache-total>div{display:grid;gap:4px}.cache-total>div>strong{font-size:13px}.cache-total-value{font-size:24px;font-weight:650;font-variant-numeric:tabular-nums;white-space:nowrap}.cache-maintenance p{margin:0}@media(max-width:580px){.cache-list{grid-template-columns:1fr;gap:8px}.cache-card{grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:12px;padding:12px}.cache-card-head>.ui-checkbox{order:-1}.cache-card-value{display:grid;justify-items:end;gap:2px}.cache-card-value>strong{font-size:15px}.cache-total-value{font-size:20px}}
</style>
