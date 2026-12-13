<script setup>
import {ref,watch} from 'vue'
import {Plus,Trash2} from 'lucide-vue-next'
import SettingsPanel from '../../../shared/ui/SettingsPanel.vue'
import SettingField from '../../../shared/ui/SettingField.vue'
import {useLibrary} from '../../library/library'
const props=defineProps({config:{type:Object,required:true},busy:Boolean})
const emit=defineEmits(['save'])
const library=useLibrary(),separators=ref([]),protectedNames=ref([]),aliases=ref([])
watch(()=>props.config,config=>{
  separators.value=[...config.separators]
  protectedNames.value=[...config.protected_names]
  aliases.value=Object.entries(config.aliases).map(([source,target])=>({source,target}))
},{immediate:true})
function save(){
  const entries=aliases.value.map(({source,target})=>[source.trim(),target.trim()]).filter(([source,target])=>source&&target)
  const mapping=new Map()
  for(const [source,target] of entries){
    if(mapping.has(source)&&mapping.get(source)!==target){library.fail(new Error('同一别名只能归并到一个艺术家'));return}
    mapping.set(source,target)
  }
  emit('save',{separators:separators.value.filter(Boolean),protected_names:protectedNames.value.map(n=>n.trim()).filter(Boolean),aliases:Object.fromEntries(mapping)})
}
</script>
<template>
  <SettingsPanel title="艺术家归类" description="按规则整理艺术家。">
    <SettingField label="自定义分隔符" description="按原样匹配。">
      <div class="artist-rule-list">
        <div v-for="(value,i) in separators" :key="i" class="artist-rule-row"><input v-model="separators[i]" class="field" aria-label="分隔符" placeholder="、"><button type="button" class="btn" aria-label="移除分隔符" :disabled="busy" @click="separators.splice(i,1)"><Trash2 class="ic"/></button></div>
        <button type="button" class="btn" :disabled="busy" @click="separators.push('')"><Plus class="ic"/>添加分隔符</button>
      </div>
    </SettingField>
    <SettingField label="受保护名称" description="保留名称中的分隔符。">
      <div class="artist-rule-list">
        <div v-for="(value,i) in protectedNames" :key="i" class="artist-rule-row"><input v-model="protectedNames[i]" class="field" aria-label="受保护名称" placeholder="艺术家名称"><button type="button" class="btn" aria-label="移除受保护名称" :disabled="busy" @click="protectedNames.splice(i,1)"><Trash2 class="ic"/></button></div>
        <button type="button" class="btn" :disabled="busy" @click="protectedNames.push('')"><Plus class="ic"/>添加名称</button>
      </div>
    </SettingField>
    <SettingField label="别名与归并" description="多个名称归入同一个艺术家。">
      <div class="artist-rule-list">
        <div v-for="(alias,i) in aliases" :key="i" class="artist-rule-row"><input v-model="alias.source" class="field" aria-label="别名" placeholder="原名称"><span aria-hidden="true">→</span><input v-model="alias.target" class="field" aria-label="归并目标" placeholder="目标名称"><button type="button" class="btn" aria-label="移除别名" :disabled="busy" @click="aliases.splice(i,1)"><Trash2 class="ic"/></button></div>
        <button type="button" class="btn" :disabled="busy" @click="aliases.push({source:'',target:''})"><Plus class="ic"/>添加别名</button>
      </div>
    </SettingField>
    <template #footer><button type="button" class="btn primary" :disabled="busy" @click="save">保存设置</button></template>
  </SettingsPanel>
</template>
<style scoped>
.artist-rule-list{display:grid;gap:8px;width:100%;min-width:0}
.artist-rule-list>.btn{justify-self:start}
.artist-rule-row{display:flex;align-items:center;gap:8px;min-width:0}
.artist-rule-row>.field{flex:1;min-width:0;width:0}
.artist-rule-row>.btn{flex:none}
</style>
