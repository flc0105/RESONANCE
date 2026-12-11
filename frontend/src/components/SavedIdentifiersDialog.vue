<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
import UiDialog from './ui/UiDialog.vue'
import UiCheckbox from './ui/UiCheckbox.vue'
import {api} from '../api.js'
import {metadataSourceLabel} from '../metadata-source-labels.js'
const props=defineProps({albumId:String,name:String,sourceOptions:{type:Array,default:()=>[]},draftUnlinks:{type:Object,default:null}})
const emit=defineEmits(['close','saved','stage'])
const records=ref(null),selected=ref([]),loading=ref(false),busy=ref(false),error=ref('')
const path='/albums/'+encodeURIComponent(props.albumId)+'/meta/identifiers',controller=new AbortController()
let alive=true
async function load(){
  if(loading.value||busy.value)return
  loading.value=true;error.value='';selected.value=[];records.value=null
  try{const data=await api(path,'GET',undefined,controller.signal);if(alive){records.value=data;selected.value=Object.keys(props.draftUnlinks||{}).filter(k=>Object.hasOwn(data,k));if(props.draftUnlinks&&Object.keys(props.draftUnlinks).some(k=>JSON.stringify(props.draftUnlinks[k])!==JSON.stringify(data[k])))error.value='商品关联已变化，请取消草稿后重新读取'}}
  catch(e){if(alive)error.value=e.message}finally{if(alive)loading.value=false}
}
function select(key,value){selected.value=value?[...new Set([...selected.value,key])]:selected.value.filter(k=>k!==key)}
async function unlink(){
  if(busy.value||loading.value||!records.value||(!props.draftUnlinks&&!selected.value.length))return
  const expected=Object.fromEntries(selected.value.map(k=>[k,props.draftUnlinks?.[k]||records.value[k]]))
  if(props.draftUnlinks){emit('stage',expected);return}
  busy.value=true;error.value=''
  try{await api(path,'DELETE',{expected},controller.signal);if(alive)emit('saved')}
  catch(e){if(alive){error.value=e.message;records.value=null;selected.value=[]}}
  finally{if(alive)busy.value=false}
}
onMounted(load);onBeforeUnmount(()=>{alive=false;controller.abort()})
</script>
<template>
  <UiDialog :model-value="true" title="已保存商品关联" :description="name" :busy="busy" @update:model-value="v=>{if(!v)emit('close')}">
    <div class="saved-identifiers">
      <p class="muted small">解除关联将移除商品证据，保留已保存的元数据及来源名称。解除后不再证明这些字段对应原商品。{{draftUnlinks?'随元数据保存生效。':'此操作立即生效。'}}</p>
      <p v-if="loading" class="muted small" role="status">正在加载…</p>
      <template v-else-if="records">
        <p v-if="!Object.keys(records).length" class="muted small">暂无商品关联</p>
        <div v-for="(record,key) in records" :key="key" class="saved-identifier-row"><UiCheckbox :model-value="selected.includes(key)" :disabled="busy" @update:model-value="v=>select(key,v)">{{metadataSourceLabel(key,sourceOptions)}}</UiCheckbox><span class="muted small">{{Object.values(record).join(' / ')}}</span></div>
      </template>
      <div v-if="error" class="saved-identifier-error"><p class="error-text small" role="alert">{{error}}</p><button class="btn" :disabled="busy||loading" @click="load">重新读取</button></div>
    </div>
    <template #footer><button class="btn" :disabled="busy" @click="emit('close')">取消</button><button class="btn primary" :disabled="busy||loading||!records||(!draftUnlinks&&!selected.length)" @click="unlink">{{draftUnlinks?'应用到草稿':busy?'解除中…':'解除所选关联'}}</button></template>
  </UiDialog>
</template>
<style scoped>
.saved-identifiers{display:grid;gap:12px;min-width:0}.saved-identifiers p{margin:0}.saved-identifier-row{display:grid;grid-template-columns:minmax(100px,1fr) minmax(0,2fr);gap:12px;align-items:center;padding:10px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}.saved-identifier-error{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
</style>
