<script setup>
import {computed,inject,ref,watch} from 'vue'
import {ChevronUp,ChevronDown} from 'lucide-vue-next'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
import IconButton from '../../../shared/ui/IconButton.vue'
import {navigationPreferencesKey,normalizeNavigationPreferences,orderedNavigationGroups,isRequiredNavigation,isNavigationVisible,setNavigationVisibility,moveNavigationItem} from '../../../app/navigation-preferences.js'
const props=defineProps({modelValue:Boolean})
const emit=defineEmits(['update:modelValue'])
const navigation=inject(navigationPreferencesKey)
const draft=ref(normalizeNavigationPreferences()),error=ref('')
const groups=computed(()=>orderedNavigationGroups(navigation.groups.value,draft.value))
watch(()=>props.modelValue,open=>{if(open){draft.value=normalizeNavigationPreferences(navigation.preferences.value);error.value=''}},{immediate:true})
function toggle(path,visible){draft.value=setNavigationVisibility(draft.value,path,visible);error.value=''}
function move(group,path,delta){draft.value=moveNavigationItem(draft.value,group,path,delta);error.value=''}
function reset(){draft.value=normalizeNavigationPreferences();error.value=''}
function close(){emit('update:modelValue',false)}
function save(){if(navigation.save(draft.value))close();else error.value='无法保存导航偏好，请检查浏览器存储设置。'}
</script>
<template>
  <UiDialog :model-value="modelValue" title="侧栏导航" description="选择显示的入口，并调整各分组内的顺序。" dialog-class="bounded-confirm-dialog navigation-settings-dialog" @update:model-value="close">
    <section v-for="g in groups" :key="g.label" class="navigation-settings-group" :aria-label="g.label">
      <h3 class="eyebrow">{{g.label}}</h3>
      <div v-for="(n,i) in g.items" :key="n[0]" class="navigation-settings-row" :class="{'navigation-hidden':!isNavigationVisible(n[0],draft)}">
        <UiCheckbox :model-value="isNavigationVisible(n[0],draft)" :disabled="isRequiredNavigation(n[0])" :aria-label="'显示 '+n[1]" @update:model-value="toggle(n[0],$event)"/>
        <component :is="n[2]" class="ic"/>
        <span class="navigation-settings-name">{{n[1]}} <small v-if="isRequiredNavigation(n[0])">必需</small></span>
        <IconButton :icon="ChevronUp" :label="'上移 '+n[1]" :disabled="i===0" @click="move(g,n[0],-1)"/>
        <IconButton :icon="ChevronDown" :label="'下移 '+n[1]" :disabled="i===g.items.length-1" @click="move(g,n[0],1)"/>
      </div>
    </section>
    <p v-if="error" class="notice error-text" role="alert">{{error}}</p>
    <template #footer><button class="btn navigation-reset" @click="reset">恢复默认</button><button class="btn" @click="close">取消</button><button class="btn primary" @click="save">保存</button></template>
  </UiDialog>
</template>
<style scoped>
.navigation-settings-group+.navigation-settings-group{margin-top:20px}
.navigation-settings-group h3{margin:0 0 6px}
.navigation-settings-row{display:flex;align-items:center;gap:9px;min-height:43px;padding:5px 0;border-bottom:1px solid var(--line)}
.navigation-settings-row>.ic{flex:none;color:var(--muted)}
.navigation-settings-row :deep(.icon-btn){flex:none;width:30px;height:30px}
.navigation-settings-name{flex:1;min-width:0;overflow-wrap:anywhere;font-size:13px}
.navigation-settings-name small{font-size:10px;color:var(--muted);margin-left:5px;white-space:nowrap}
.navigation-hidden .navigation-settings-name{color:var(--muted)}
.navigation-reset{margin-right:auto}
</style>
