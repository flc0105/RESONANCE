<script setup>
import {computed,ref,watch} from 'vue'
import {ChevronUp,ChevronDown,LockKeyhole} from 'lucide-vue-next'
import IconButton from '../../../shared/ui/IconButton.vue'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
import UiChoiceGroup from '../../../shared/ui/UiChoiceGroup.vue'
import {browserStorage} from '../../../app/session/session-state.js'
import {HOME_REGIONS,homeRegions,regionEnabled,toggleHomeRegion,moveHomeRegion,normalizeHomeLayout,chooseHomeStat,readHomeLayout,saveHomeLayout} from '../../home/home-layout.js'
const props=defineProps({modelValue:Boolean})
const emit=defineEmits(['update:modelValue'])
const storage=browserStorage(),draft=ref(normalizeHomeLayout()),error=ref(''),tab=ref('regions'),body=ref(null)
const tabs=[{id:'regions',label:'区块'},...HOME_REGIONS.filter(region=>region.settings)]
const regions=computed(()=>homeRegions(draft.value))
const group=computed(()=>HOME_REGIONS.find(region=>region.id===tab.value))
const fixedCount=HOME_REGIONS.filter(region=>region.fixed).length
watch(()=>props.modelValue,open=>{if(open){draft.value=readHomeLayout(storage);error.value='';selectTab('regions')}},{immediate:true})
function selectTab(id){tab.value=id;if(body.value)body.value.scrollTop=0}
function label(region,id){return region.items.find(item=>item.id===id).label}
function summary(region){
  if(region.settings==='slots')return `${draft.value.stats.length} 个统计槽位`
  if(region.settings==='items')return `${region.enabled(draft.value).length} / ${region.items.length} 项`
  return '独立区块'
}
function close(){emit('update:modelValue',false)}
function reset(){draft.value=normalizeHomeLayout();error.value=''}
function save(){if(saveHomeLayout(storage,draft.value))close();else error.value='无法保存首页偏好，请检查浏览器存储设置。'}
</script>
<template>
  <UiDialog :model-value="modelValue" title="首页布局" description="选择顶部统计内容、专辑分类及显示区域。" dialog-class="bounded-confirm-dialog home-layout-settings-dialog" @update:model-value="close">
    <UiChoiceGroup class="home-layout-tabs" :items="tabs" :model-value="tab" label="首页布局设置" variant="tab" @update:model-value="selectTab"/>
    <div ref="body" class="home-settings-body">
      <section v-if="tab==='regions'" class="home-setting-group">
        <p class="muted">固定区块始终显示，可选区块可独立显隐和排序。</p>
        <article v-for="(region,i) in regions" :key="region.id" class="home-region-card" :class="{'home-setting-hidden':!regionEnabled(draft,region)}">
          <div class="home-region-copy"><h3>{{region.label}}<LockKeyhole v-if="region.fixed" class="ic home-region-lock" role="img" aria-label="固定显示"/></h3><p class="muted">{{summary(region)}}</p></div>
          <!-- Stretch the native settings button over the card, with independent controls above it. -->
          <button v-if="region.settings" type="button" class="home-region-open" :aria-label="'设置 '+region.label" :title="region.fixed?'固定显示':undefined" @click="selectTab(region.id)"></button>
          <div class="home-region-actions">
            <UiCheckbox :model-value="regionEnabled(draft,region)" :disabled="region.fixed" :aria-label="'显示 '+region.label" @update:model-value="draft=toggleHomeRegion(draft,region.id,$event)"/>
            <IconButton :icon="ChevronUp" :label="'上移 '+region.label" :disabled="region.fixed||i===fixedCount" @click="draft=moveHomeRegion(draft,region.id,-1)"/>
            <IconButton :icon="ChevronDown" :label="'下移 '+region.label" :disabled="region.fixed||i===regions.length-1" @click="draft=moveHomeRegion(draft,region.id,1)"/>
          </div>
        </article>
      </section>
      <section v-else-if="group?.settings==='slots'" class="home-setting-group">
        <h3>{{group.label}}</h3><p class="muted">顶部统计始终显示。重复选择时自动交换位置。</p>
        <div v-for="(id,i) in draft.stats" :key="i" class="home-stat-choice"><span>位置 {{i+1}}</span><UiSelect :model-value="id" :options="group.items" :aria-label="'统计位置 '+(i+1)" @update:model-value="draft=chooseHomeStat(draft,i,$event)"/></div>
      </section>
      <section v-else-if="group?.settings==='items'" class="home-setting-group ordered-group">
        <h3>{{group.id==='listening'?'聆听排行':group.label}}</h3><p v-if="group.description" class="muted">{{group.description}}</p><p v-if="!regionEnabled(draft,group)" class="muted">当前区块已隐藏，设置仍可编辑。</p>
        <div v-for="(id,i) in group.order(draft)" :key="id" class="home-setting-row" :class="{'home-setting-hidden':!group.enabled(draft).includes(id)}">
          <UiCheckbox :model-value="group.enabled(draft).includes(id)" :disabled="!!group.required?.(draft,id)" :aria-label="'显示 '+label(group,id)" @update:model-value="draft=group.toggle(draft,id,$event)"/>
          <span class="home-setting-name">{{label(group,id)}}</span>
          <IconButton :icon="ChevronUp" :label="'上移 '+label(group,id)" :disabled="i===0" @click="draft=group.move(draft,id,-1)"/><IconButton :icon="ChevronDown" :label="'下移 '+label(group,id)" :disabled="i===group.order(draft).length-1" @click="draft=group.move(draft,id,1)"/>
        </div>
      </section>
    </div>
    <p v-if="error" class="notice error-text" role="alert">{{error}}</p>
    <template #footer><button class="btn home-layout-reset" @click="reset">恢复默认</button><button class="btn" @click="close">取消</button><button class="btn primary" @click="save">保存</button></template>
  </UiDialog>
</template>
<style scoped>
:global(.ui-dialog.home-layout-settings-dialog){width:min(560px,calc(100vw - 32px))}
:global(.ui-dialog.bounded-confirm-dialog.home-layout-settings-dialog .ui-dialog-content){display:flex;flex-direction:column;gap:12px;overflow:hidden;min-height:0}
.home-layout-tabs{display:flex;flex:none;gap:4px;overflow-x:auto;scrollbar-width:thin;border-bottom:1px solid var(--line)}
.home-layout-tabs :deep(.tab){flex:none;border:0;background:none;color:var(--muted);font:inherit;font-size:13px;padding:10px 8px;white-space:nowrap;cursor:pointer;border-bottom:2px solid transparent}
.home-layout-tabs :deep(.tab[aria-selected=true]){color:var(--text);font-weight:650;border-bottom-color:var(--accent)}
.home-settings-body{min-height:0;overflow:auto;flex:1 1 auto;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:var(--line2) transparent;min-width:0}
.home-setting-group{display:grid;gap:10px}.home-setting-group h3{font-size:13px;font-weight:650;margin:0}.home-setting-group p{font-size:12px;line-height:1.6;margin:0}
.home-region-card{position:relative;isolation:isolate;display:flex;align-items:center;gap:8px;justify-content:space-between;min-width:0;min-height:62px;border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--surface2)}
.home-region-copy{min-width:0;flex:1}.home-region-copy h3{display:flex;align-items:center;gap:6px}.home-region-copy p{margin-top:3px}.home-region-lock{width:13px;height:13px;color:var(--muted)}
.home-region-open{position:absolute;inset:0;z-index:1;border:0;border-radius:inherit;background:transparent;padding:0;cursor:pointer}.home-region-open:hover{box-shadow:inset 0 0 0 1px var(--line2)}.home-region-open:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.home-region-actions{position:relative;z-index:2;display:grid;grid-template-columns:repeat(3,30px);place-items:center;gap:5px;flex:none;pointer-events:none}.home-region-actions>*{pointer-events:auto}.home-region-actions :deep(.ui-checkbox){width:30px;height:30px;justify-content:center}.home-region-actions :deep(.ui-checkbox input){left:50%;top:50%;transform:translate(-50%,-50%)}.home-region-actions :deep(.icon-btn),.home-setting-row :deep(.icon-btn){flex:none;width:30px;height:30px}
.home-stat-choice{display:flex;align-items:center;gap:12px;min-width:0;min-height:43px;padding:5px 0}.home-stat-choice>span{flex:none;width:50px;font-size:12px;color:var(--muted)}.home-stat-choice :deep(.ui-select){flex:1;min-width:0}.home-layout-reset{margin-right:auto}
.ordered-group{gap:0}.ordered-group h3{margin:0 0 6px}.ordered-group p{margin-bottom:5px}
.home-setting-row{display:flex;align-items:center;gap:9px;min-height:43px;padding:5px 0}.home-setting-row:not(:last-child){border-bottom:1px solid var(--line)}
.home-setting-name{flex:1;min-width:0;overflow-wrap:anywhere;font-size:13px}.home-setting-hidden .home-setting-name,.home-setting-hidden h3{color:var(--muted)}
@media(max-width:440px){.home-region-card{padding-inline:10px}.home-region-actions{gap:3px}.home-layout-tabs :deep(.tab){padding-inline:7px}}
</style>
