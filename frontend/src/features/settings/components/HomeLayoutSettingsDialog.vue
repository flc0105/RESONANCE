<script setup>
import {computed,ref,watch} from 'vue'
import {ChevronUp,ChevronDown} from 'lucide-vue-next'
import IconButton from '../../../shared/ui/IconButton.vue'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
import {browserStorage} from '../../../app/session/session-state.js'
import {HOME_STATS,HOME_SHELVES,HOME_RANKS,HOME_CHARTS,HOME_DISTRIBUTIONS,moveDistribution,toggleRank,moveRank,normalizeHomeLayout,chooseHomeStat,toggleHomeShelf,moveHomeShelf,readHomeLayout,saveHomeLayout} from '../../home/home-layout.js'
const props=defineProps({modelValue:Boolean})
const emit=defineEmits(['update:modelValue'])
const storage=browserStorage(),draft=ref(normalizeHomeLayout()),error=ref('')
watch(()=>props.modelValue,open=>{if(open){draft.value=readHomeLayout(storage);error.value=''}},{immediate:true})
const groups=computed(()=>[
  {title:'专辑分类',description:'选择在首页显示的分类，至少保留一项。',order:draft.value.shelfOrder,definitions:HOME_SHELVES,enabled:draft.value.shelves,toggle:toggleHomeShelf,move:moveHomeShelf,required:id=>draft.value.shelves.length===1&&draft.value.shelves.includes(id)},
  {title:'聆听排行',order:draft.value.rankOrder,definitions:HOME_RANKS,enabled:draft.value.rankEnabled,toggle:toggleRank,move:moveRank,required:()=>false},
  {title:'聆听日历',order:['calendar'],definitions:HOME_CHARTS,enabled:draft.value.calendar?['calendar']:[],toggle:(layout,id,value)=>({...layout,[id]:value}),required:()=>false},
  {title:'曲库分布',order:draft.value.distributionOrder,definitions:HOME_DISTRIBUTIONS,enabled:HOME_DISTRIBUTIONS.filter(c=>draft.value[c.id]).map(c=>c.id),toggle:(layout,id,value)=>({...layout,[id]:value}),move:moveDistribution,required:()=>false}
])
function label(group,id){return group.definitions.find(item=>item.id===id).label}
function close(){emit('update:modelValue',false)}
function reset(){draft.value=normalizeHomeLayout();error.value=''}
function save(){if(saveHomeLayout(storage,draft.value))close();else error.value='无法保存首页偏好，请检查浏览器存储设置。'}
</script>
<template>
  <UiDialog :model-value="modelValue" title="首页布局" description="选择顶部统计内容、专辑分类及显示区域。" dialog-class="bounded-confirm-dialog home-layout-settings-dialog" @update:model-value="close">
    <section class="home-setting-group"><h3>顶部统计</h3>
      <div v-for="(id,i) in draft.stats" :key="i" class="home-stat-choice"><span>位置 {{i+1}}</span><UiSelect :model-value="id" :options="HOME_STATS" :aria-label="'统计位置 '+(i+1)" @update:model-value="draft=chooseHomeStat(draft,i,$event)"/></div>
    </section>
    <section v-for="group in groups" :key="group.title" class="home-setting-group ordered-group">
      <h3>{{group.title}}</h3><p v-if="group.description" class="muted">{{group.description}}</p>
      <div v-for="(id,i) in group.order" :key="id" class="home-setting-row" :class="{'home-setting-hidden':!group.enabled.includes(id)}">
        <UiCheckbox :model-value="group.enabled.includes(id)" :disabled="group.required(id)" :aria-label="'显示 '+label(group,id)" @update:model-value="draft=group.toggle(draft,id,$event)"/>
        <span class="home-setting-name">{{label(group,id)}}</span>
        <template v-if="group.move"><IconButton :icon="ChevronUp" :label="'上移 '+label(group,id)" :disabled="i===0" @click="draft=group.move(draft,id,-1)"/><IconButton :icon="ChevronDown" :label="'下移 '+label(group,id)" :disabled="i===group.order.length-1" @click="draft=group.move(draft,id,1)"/></template>
      </div>
    </section>
    <p v-if="error" class="notice error-text" role="alert">{{error}}</p>
    <template #footer><button class="btn home-layout-reset" @click="reset">恢复默认</button><button class="btn" @click="close">取消</button><button class="btn primary" @click="save">保存</button></template>
  </UiDialog>
</template>
<style scoped>
.home-setting-group{display:grid;gap:10px}.home-setting-group+.home-setting-group{margin-top:18px;padding-top:16px;border-top:1px solid var(--line)}
.home-setting-group h3{font-size:13px;font-weight:650;margin:0}.home-setting-group p{font-size:12px;line-height:1.6;margin:0}
.home-stat-choice{display:flex;align-items:center;gap:12px;min-width:0;min-height:43px;padding:5px 0}.home-stat-choice>span{flex:none;width:50px;font-size:12px;color:var(--muted)}.home-stat-choice :deep(.ui-select){flex:1;min-width:0}.home-layout-reset{margin-right:auto}
.ordered-group{gap:0}.ordered-group h3{margin:0 0 6px}.ordered-group p{margin-bottom:5px}
.home-setting-row{display:flex;align-items:center;gap:9px;min-height:43px;padding:5px 0;border-bottom:1px solid var(--line)}
.home-setting-row :deep(.icon-btn){flex:none;width:30px;height:30px}.home-setting-name{flex:1;min-width:0;overflow-wrap:anywhere;font-size:13px}.home-setting-hidden .home-setting-name{color:var(--muted)}
</style>
