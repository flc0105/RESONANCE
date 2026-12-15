<script setup>
import {ref,watch} from 'vue'
import {Plus,Trash2} from 'lucide-vue-next'
import SettingsPanel from '../../../shared/ui/SettingsPanel.vue'
import SettingField from '../../../shared/ui/SettingField.vue'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import {useLibrary} from '../../library/library'
const props=defineProps({config:{type:Object,required:true},busy:Boolean})
const emit=defineEmits(['save'])
const library=useLibrary(),separators=ref([]),protectedNames=ref([]),aliases=ref([]),mergeOpen=ref(false),mergeDraft=ref([]),mergeSearch=ref(''),mergeMatches=ref(null)
const listOpen=ref(false),listKind=ref('separators'),listDraft=ref([])
const listRules={
  separators:{title:'自定义分隔符',description:'按原样匹配。',label:'分隔符',placeholder:'、',add:'添加分隔符',remove:'移除分隔符',values:separators},
  protected_names:{title:'受保护名称',description:'保留名称中的分隔符。',label:'受保护名称',placeholder:'艺术家名称',add:'添加名称',remove:'移除受保护名称',values:protectedNames}
}
function openList(kind){
  if(props.busy)return
  listKind.value=kind;listDraft.value=[...listRules[kind].values.value];listOpen.value=true
}
function saveList(){
  const lists={separators:separators.value,protected_names:protectedNames.value,[listKind.value]:listDraft.value}
  if(save(aliases.value,false,lists))listOpen.value=false
}
watch(()=>props.config,config=>{
  separators.value=[...config.separators]
  protectedNames.value=[...config.protected_names]
  aliases.value=Object.entries(config.aliases).map(([source,target])=>({source,target}))
},{immediate:true})
function openMerge(){
  mergeDraft.value=aliases.value.map(row=>({...row}));mergeSearch.value='';mergeMatches.value=null;mergeOpen.value=true
}
// Freeze the filter until the next search so editing a matching row cannot hide its input.
function filterMerge(value=mergeSearch.value){
  const q=value.trim().toLocaleLowerCase()
  mergeMatches.value=q?mergeDraft.value.filter(row=>[row.source,row.target].some(value=>value.toLocaleLowerCase().includes(q))):null
}
function addMerge(){mergeSearch.value='';mergeMatches.value=null;mergeDraft.value.push({source:'',target:''})}
function save(rows=aliases.value,fromMerge=false,lists={separators:separators.value,protected_names:protectedNames.value}){
  if(props.busy)return
  if(fromMerge&&rows.some(({source,target})=>Boolean(source.trim())!==Boolean(target.trim()))){library.fail(new Error('请填写原名称及归并目标'));return}
  const entries=rows.map(({source,target})=>[source.trim(),target.trim()]).filter(([source,target])=>source&&target)
  const mapping=new Map()
  for(const [source,target] of entries){
    if(mapping.has(source)&&mapping.get(source)!==target){library.fail(new Error('同一别名只能归并到一个艺术家'));return}
    mapping.set(source,target)
  }
  if(fromMerge){aliases.value=rows.map(row=>({...row}));mergeOpen.value=false}
  const rules={separators:lists.separators.filter(Boolean),protected_names:lists.protected_names.map(n=>n.trim()).filter(Boolean),aliases:Object.fromEntries(mapping)}
  separators.value=rules.separators;protectedNames.value=rules.protected_names
  emit('save',rules)
  return true
}
</script>
<template>
  <SettingsPanel title="艺术家归类" description="按规则整理艺术家。">
    <SettingField label="自定义分隔符" description="按原样匹配。">
      <div class="rule-entry"><small class="muted">{{separators.length}} 项</small><button type="button" class="btn" :disabled="busy" @click="openList('separators')">管理分隔符</button></div>
    </SettingField>
    <SettingField label="受保护名称" description="保留名称中的分隔符。">
      <div class="rule-entry"><small class="muted">{{protectedNames.length}} 项</small><button type="button" class="btn" :disabled="busy" @click="openList('protected_names')">管理名称</button></div>
    </SettingField>
    <SettingField label="别名与归并" description="多个名称归入同一个艺术家。">
      <div class="rule-entry"><small class="muted">{{aliases.length}} 条规则</small><button type="button" class="btn" :disabled="busy" @click="openMerge">归并艺术家</button></div>
    </SettingField>
  </SettingsPanel>
  <UiDialog v-model="listOpen" :title="listRules[listKind].title" :description="listRules[listKind].description" :busy="busy" dialog-class="bounded-confirm-dialog">
    <div class="artist-rule-list">
      <div v-for="(value,i) in listDraft" :key="i" class="artist-rule-row"><input v-model="listDraft[i]" class="field" :aria-label="listRules[listKind].label" :placeholder="listRules[listKind].placeholder" :disabled="busy"><button type="button" class="btn" :aria-label="listRules[listKind].remove" :disabled="busy" @click="listDraft.splice(i,1)"><Trash2 class="ic"/></button></div>
      <button type="button" class="btn" :disabled="busy" @click="listDraft.push('')"><Plus class="ic"/>{{listRules[listKind].add}}</button>
    </div>
    <template #footer><button type="button" class="btn" :disabled="busy" @click="listOpen=false">取消</button><button type="button" class="btn primary" :disabled="busy" @click="saveList">保存设置</button></template>
  </UiDialog>
  <UiDialog v-model="mergeOpen" title="归并艺术家" description="多个名称归入同一个艺术家。" :busy="busy" dialog-class="artist-merge-rules-dialog bounded-confirm-dialog">
    <div class="artist-rule-list">
      <input v-model="mergeSearch" @input="filterMerge($event.target.value)" class="field" data-autofocus aria-label="搜索归并规则" placeholder="搜索原名称或归并目标">
      <div v-if="mergeDraft.length" class="merge-labels" aria-hidden="true"><span>原名称</span><span>归并目标</span></div>
      <div v-for="(alias,i) in mergeDraft" v-show="mergeMatches===null||mergeMatches.includes(alias)" :key="i" class="artist-rule-row"><input v-model="alias.source" class="field" aria-label="原名称" placeholder="原名称" :disabled="busy"><span aria-hidden="true">→</span><input v-model="alias.target" class="field" aria-label="归并目标" placeholder="目标名称" :disabled="busy"><button type="button" class="btn" aria-label="移除归并规则" :disabled="busy" @click="mergeDraft.splice(i,1)"><Trash2 class="ic"/></button></div>
      <button type="button" class="btn" :disabled="busy" @click="addMerge"><Plus class="ic"/>添加归并规则</button>
    </div>
    <template #footer><button type="button" class="btn" :disabled="busy" @click="mergeOpen=false">取消</button><button type="button" class="btn primary" :disabled="busy" @click="save(mergeDraft,true)">保存并归并</button></template>
  </UiDialog>
</template>
<style scoped>
.rule-entry{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.rule-entry>.btn{min-width:7em}
.merge-labels{display:grid;grid-template-columns:1fr 1fr;gap:24px;color:var(--muted);font-size:12px;padding-right:40px}
:global(.ui-dialog.artist-merge-rules-dialog){width:min(680px,calc(100vw - 32px))}
.artist-rule-list{display:grid;gap:8px;width:100%;min-width:0}
.artist-rule-list>.btn{justify-self:start}
.artist-rule-row{display:flex;align-items:center;gap:8px;min-width:0}
.artist-rule-row>.field{flex:1;min-width:0;width:0}
.artist-rule-row>.btn{flex:none}
</style>
