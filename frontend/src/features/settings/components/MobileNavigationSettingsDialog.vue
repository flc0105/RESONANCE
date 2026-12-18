<script setup>
import {computed,inject,ref,watch} from 'vue'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import {mobileNavigationPreferencesKey,normalizeMobileNavigation,mobileNavigationCandidates,chooseMobileNavigation,resolveMobileNavigation} from '../../../app/mobile-navigation-preferences.js'
const props=defineProps({modelValue:Boolean})
const emit=defineEmits(['update:modelValue'])
const navigation=inject(mobileNavigationPreferencesKey)
const draft=ref(normalizeMobileNavigation()),error=ref('')
const candidates=computed(()=>mobileNavigationCandidates(navigation.groups.value))
const options=computed(()=>candidates.value.map(item=>({value:item[0],label:item[1]})))
const preview=computed(()=>resolveMobileNavigation(navigation.baseMobile,navigation.groups.value,draft.value))
const unavailable=index=>!candidates.value.some(item=>item[0]===draft.value[index])
const slotOptions=index=>unavailable(index)?[{value:draft.value[index],label:'暂不可用 · '+draft.value[index],disabled:true},...options.value]:options.value
watch(()=>props.modelValue,open=>{if(open){draft.value=normalizeMobileNavigation(navigation.preferences.value);error.value=''}},{immediate:true})
function choose(index,path){draft.value=chooseMobileNavigation(draft.value,index,path,candidates.value);error.value=''}
function reset(){draft.value=normalizeMobileNavigation();error.value=''}
function close(){emit('update:modelValue',false)}
function save(){if(navigation.save(draft.value))close();else error.value='无法保存导航偏好，请检查浏览器存储设置。'}
</script>
<template>
  <UiDialog :model-value="modelValue" title="手机底部导航" description="选择两个常用入口，音乐库和更多固定。" dialog-class="bounded-confirm-dialog mobile-navigation-settings-dialog" @update:model-value="close">
    <div class="mobile-tab-settings">
      <div v-for="(item,i) in preview" :key="i" class="mobile-tab-row">
        <span class="mobile-tab-position">第 {{i+1}} 项</span>
        <template v-if="i===0||i===3"><span class="mobile-tab-fixed"><component :is="item[2]" class="ic"/>{{item[1]}}</span><small class="muted">固定</small></template>
        <div v-else class="mobile-tab-choice"><UiSelect :model-value="draft[i-1]" :options="slotOptions(i-1)" :aria-label="'第 '+(i+1)+' 项'" @update:model-value="choose(i-1,$event)"/><small v-if="unavailable(i-1)" class="muted">原入口暂不可用，当前显示{{item[1]}}。</small></div>
      </div>
    </div>
    <div class="mobile-tab-preview"><div class="eyebrow">预览</div><div class="mobile-tab-preview-bar"><div v-for="item in preview" :key="item[0]" class="mobile-tab-preview-item" :title="item[3]||item[1]"><component :is="item[2]" class="ic"/><span>{{item[1]}}</span></div></div></div>
    <p v-if="error" class="notice error-text" role="alert">{{error}}</p>
    <template #footer><button class="btn mobile-tab-reset" @click="reset">恢复默认</button><button class="btn" @click="close">取消</button><button class="btn primary" @click="save">保存</button></template>
  </UiDialog>
</template>
<style scoped>
.mobile-tab-settings{display:grid;gap:10px}
.mobile-tab-row{display:flex;align-items:center;gap:12px;min-height:38px}
.mobile-tab-position{flex:none;width:54px;font-size:12px;color:var(--muted)}
.mobile-tab-fixed{display:flex;align-items:center;gap:8px;flex:1;font-size:13px}
.mobile-tab-fixed .ic{color:var(--muted)}
.mobile-tab-row small{font-size:11px;color:var(--muted)}
.mobile-tab-choice{flex:1;min-width:0;display:grid;gap:5px}
.mobile-tab-choice :deep(.ui-select){width:100%;min-width:0}
.mobile-tab-preview{margin-top:22px}
.mobile-tab-preview-bar{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border:1px solid var(--line);border-radius:10px;padding:10px 4px;margin-top:8px}
.mobile-tab-preview-item{display:flex;flex-direction:column;align-items:center;gap:5px;min-width:0;color:var(--muted);font-size:10px}
.mobile-tab-preview-item:first-child{color:var(--accent)}
.mobile-tab-preview-item .ic{width:20px;height:20px}
.mobile-tab-preview-item span{max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mobile-tab-reset{margin-right:auto}
</style>
