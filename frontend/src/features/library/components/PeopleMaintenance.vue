<script setup>
import {computed,ref,onMounted,onBeforeUnmount} from 'vue'
import {Trash2} from 'lucide-vue-next'
import {api,query} from '../../../core/http/api'
import {useLibrary} from '../library'
import UiChoiceGroup from '../../../shared/ui/UiChoiceGroup.vue'
import UiPagination from '../../../shared/ui/UiPagination.vue'
import UiSearchField from '../../../shared/ui/UiSearchField.vue'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import Cover from './Cover.vue'
const l=useLibrary(),rows=ref([]),counts=ref({all:0,clean:0,personal:0,protected:0}),total=ref(0),page=ref(0),filter=ref('all'),search=ref(''),term=ref(''),selected=ref([]),plan=ref(null),loading=ref(false),busy=ref(false),error=ref('')
const limit=100,endpoint='/library/maintenance/people',filters=[{id:'all',label:'全部'},{id:'clean',label:'可清理'},{id:'personal',label:'有个人资料'},{id:'protected',label:'受保护'}]
const eligible=computed(()=>rows.value.filter(r=>!r.protected_reason)),pageSelected=computed(()=>eligible.value.length>0&&eligible.value.every(r=>selected.value.includes(r.id))),pageMixed=computed(()=>!pageSelected.value&&eligible.value.some(r=>selected.value.includes(r.id)))
const showAllPeople=ref(false),previewPeople=computed(()=>{const items=plan.value?.items||[];return [...items.filter(r=>r.personal),...items.filter(r=>!r.personal)]}),visiblePeople=computed(()=>showAllPeople.value?previewPeople.value:previewPeople.value.slice(0,5)),remainingPeople=computed(()=>Math.max(0,previewPeople.value.length-5))
const selectedCount=computed(()=>selected.value.length),canClean=computed(()=>counts.value.clean>0)
let serial=0,controller
function details(r){return [r.custom_avatar?'自定义头像':'',r.pinned?'艺术家置顶':'',r.composer_pinned?'作曲家置顶':'',r.has_presentation?'展示设置':''].filter(Boolean).join(' · ')}
function toggle(id,value){selected.value=value?[...new Set([...selected.value,id])]:selected.value.filter(v=>v!==id)}
function togglePage(value){const ids=eligible.value.map(r=>r.id);selected.value=value?[...new Set([...selected.value,...ids])]:selected.value.filter(v=>!ids.includes(v))}
async function load(next=0){
  controller?.abort();controller=new AbortController();const n=++serial,signal=controller.signal
  loading.value=true;error.value=''
  try{const data=await api(endpoint+'?'+query({q:term.value,filter:filter.value,limit,offset:next*limit}),'GET',undefined,signal);if(n!==serial||signal.aborted)return;rows.value=data.items;selected.value=selected.value.filter(id=>!data.items.some(r=>r.id===id&&r.protected_reason));counts.value=data.counts;total.value=data.total;page.value=next; if(!rows.value.length&&next>0&&next*limit>=data.total){await load(Math.max(0,Math.ceil(data.total/limit)-1));return}}
  catch(e){if(n===serial&&!signal.aborted)error.value=e.message}
  finally{if(n===serial)loading.value=false}
}
function searchList(){term.value=search.value.trim();selected.value=[];return load()}
function setFilter(v){filter.value=v;selected.value=[];return load()}
function refresh(){if(!busy.value)return load(page.value)}
async function preview(ids){if(loading.value||busy.value)return;busy.value=true;error.value='';try{showAllPeople.value=false;plan.value=await api(endpoint+'/preview','POST',{ids})}catch(e){error.value=e.message}finally{busy.value=false}}
async function remove(){
  if(busy.value||!plan.value?.ids.length)return
  const current=plan.value;busy.value=true;error.value=''
  try{const r=await api(endpoint+'/remove','POST',{ids:current.ids,signature:current.signature});plan.value=null;selected.value=selected.value.filter(id=>!current.ids.includes(id));l.notify(`已移除 ${r.removed} 位人物`);try{await l.refresh()}catch(e){l.fail(e)}await load(page.value);if(r.warning)error.value='部分图片未能清理，请在缓存页重试。'}catch(e){plan.value=null;error.value=e.message}finally{busy.value=false}
}
onMounted(()=>load())
onBeforeUnmount(()=>{serial++;controller?.abort()})
defineExpose({refresh,preview,selectedCount,canClean,loading,busy,removeSelected:()=>preview(selected.value.slice())})
</script>
<template>
  <div class="people-maintenance">
    <UiSearchField v-model="search" layout="text" class="people-search" :input-attrs="{class:'field',placeholder:'搜索人物', 'aria-label':'搜索人物'}" :submit-attrs="{class:'btn',disabled:loading||busy}" @submit="searchList"/>
    <UiChoiceGroup class="people-filters" label="人物筛选" :items="filters" :model-value="filter" :disabled="loading||busy" @update:model-value="setFilter"><template #default="{item}">{{item.label}} <span class="muted">{{counts[item.id]}}</span></template></UiChoiceGroup>
    <div class="people-selection"><UiCheckbox :model-value="pageSelected" :indeterminate="pageMixed" :disabled="loading||busy||!eligible.length" @update:model-value="togglePage">全选本页</UiCheckbox><span class="muted small">已选 {{selected.length}} 人</span><button v-if="selected.length" class="btn" :disabled="busy" @click="selected=[]">取消选择</button></div>
    <div v-if="rows.length" class="people-list">
      <div v-for="r in rows" :key="r.id" class="people-row"><UiCheckbox :model-value="selected.includes(r.id)" :disabled="loading||busy||!!r.protected_reason" :aria-label="'选择 '+r.name" @update:model-value="toggle(r.id,$event)"/><Cover class="people-cover" person :cover="r.cover" :alt="r.name"/><div class="people-label"><strong>{{r.name}}</strong><small v-if="details(r)" class="muted">{{details(r)}}</small><small v-if="r.protected_reason" class="muted">{{r.protected_reason==='alias'?'别名规则关联':'仍有曲目关联'}}</small></div><span v-if="r.protected_reason" class="pill">受保护</span><button v-else type="button" class="icon-btn" :disabled="loading||busy" :title="'移除 '+r.name" :aria-label="'移除 '+r.name" @click="preview([r.id])"><Trash2 class="ic"/></button></div>
    </div>
    <p v-else-if="!loading&&!error" class="empty-state">没有符合条件的人物</p>
    <UiPagination v-if="total" class="people-pages" :page="page+1" :pages="Math.ceil(total/limit)" :disabled="loading||busy" @change="load($event-1)"><template #prefix><span class="muted small" style="margin-right:auto">共 {{total}} 人</span></template></UiPagination>
    <p v-if="loading" class="muted small" role="status">正在加载…</p><p v-if="error" class="error-text small" role="alert">{{error}}</p>
    <UiDialog v-if="plan" :model-value="true" title="移除人物" dialog-class="bounded-confirm-dialog" :busy="busy" @update:model-value="plan=null"><div class="people-confirm"><p v-if="plan.ids.length">确定移除 {{plan.ids.length}} 位人物？相关个人资料将一并删除，无法撤销。</p><p v-else>没有符合清理条件的人物。</p><div v-if="visiblePeople.length" class="people-preview-list"><div v-for="r in visiblePeople" :key="r.id" class="people-row"><div class="people-label"><strong>{{r.name}}</strong><small v-if="details(r)" class="muted">{{details(r)}}</small></div></div></div><button v-if="remainingPeople" type="button" class="btn people-preview-more" :aria-expanded="showAllPeople" @click="showAllPeople=!showAllPeople">{{showAllPeople?'收起列表':`其余 ${remainingPeople} 位人物 · 查看全部`}}</button></div><template #footer><button class="btn" :disabled="busy" @click="plan=null">{{plan.ids.length?'取消':'关闭'}}</button><button v-if="plan.ids.length" class="btn primary" :disabled="busy" @click="remove">确认移除</button></template></UiDialog>
  </div>
</template>
<style scoped>
.people-maintenance{display:flex;flex:1 1 auto;flex-direction:column;gap:12px;min-height:0;min-width:0}.people-search,.people-filters,.people-selection,.people-pages{display:flex;align-items:center;gap:8px;flex:none;flex-wrap:wrap}.people-search :deep(.field){flex:1;min-width:0}.people-filters :deep(.btn){font-size:12px;padding:5px 10px}.people-filters :deep(.btn.active){border-color:var(--accent);color:var(--accent);background:var(--surface2)}.people-selection>.btn{margin-left:auto}.people-list{border:1px solid var(--line);border-radius:9px;padding:4px;flex:1 1 auto;min-height:0;overflow:auto;scrollbar-width:thin;scrollbar-color:var(--line2) transparent}.people-row{display:flex;align-items:center;gap:10px;padding:7px;min-width:0;border-bottom:1px solid var(--line)}.people-row:last-child{border-bottom:0}.people-cover{width:42px;height:42px;flex:none;border-radius:50%}.people-label{display:grid;gap:3px;min-width:0;flex:1;overflow-wrap:anywhere}.people-label strong{font-size:13px}.people-label small{font-size:11px}.people-pages{justify-content:flex-end}.people-confirm{display:grid;gap:8px}.people-confirm p{margin:0}.people-confirm .people-row{flex-wrap:wrap}.people-preview-list{border:1px solid var(--line);border-radius:8px;padding:0 8px}.people-preview-more{align-self:start;justify-self:start}.people-maintenance p{margin:0}@media(max-width:640px){.people-cover{width:36px;height:36px}.people-row{gap:7px;padding:6px}}
</style>
