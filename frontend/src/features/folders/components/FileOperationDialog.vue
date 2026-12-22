<script setup>
import {ref,computed,useId} from 'vue'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import MusicLibraryPicker from '../../settings/components/MusicLibraryPicker.vue'
import {api} from '../../../core/http/api.js'
const props=defineProps({operation:{type:Object,required:true},libraries:{type:Array,required:true}})
const emit=defineEmits(['close','done'])
const selection=props.operation.selection,action=props.operation.action
const originalName=selection.path.split('/').at(-1)
const name=ref(action==='rename'?originalName:''),destination=ref(null),busy=ref(false),error=ref('')
const title=action==='mkdir'?'新建目录':action==='rename'?'重命名':selection.directory?'移动目录':'移动文件'
const parent=selection.path.split('/').slice(0,-1).join('/')
const join=(base,child)=>base?base+'/'+child:child
function label(libraryId,rel){const r=props.libraries.find(x=>x.id===libraryId);return join(r?.name||libraryId,rel).replace(/\/$/,'')}
const sourceLabel=computed(()=>label(selection.library_id,selection.path))
const targetLabel=computed(()=>action==='move'?(destination.value?label(destination.value.library_id,join(destination.value.rel,originalName)):''):label(selection.library_id,join(action==='mkdir'?selection.path:parent,name.value)))
const nameValid=computed(()=>name.value.trim()&&!name.value.startsWith('.')&&!/[\/\\\x00]/.test(name.value))
const canSubmit=computed(()=>!busy.value&&(action==='move'?!!destination.value&&!!props.libraries.find(r=>r.id===destination.value.library_id)?.online&&!(destination.value.library_id===selection.library_id&&(destination.value.rel===parent||(selection.directory&&(destination.value.rel===selection.path||destination.value.rel.startsWith(selection.path+'/'))))):nameValid.value&&(action!=='rename'||name.value!==originalName)))
function close(){if(!busy.value)emit('close')}
async function execute(){
  if(!canSubmit.value)return
  busy.value=true;error.value=''
  try{
    const params={action,library_id:selection.library_id,path:selection.path,directory:selection.directory}
    if(action==='move')Object.assign(params,{target_library_id:destination.value.library_id,target_path:destination.value.rel})
    else params.name=name.value
    const result=await api('/folders/operate','POST',params)
    emit('done',result)
  }catch(e){error.value=e.message||String(e)}finally{busy.value=false}
}
const formId=useId()
</script>
<template>
  <UiDialog :model-value="true" :title="title" :busy="busy" @update:model-value="close">
    <form :id="formId" class="file-operation-form" @submit.prevent="execute">
      <div><small class="muted">{{action==='mkdir'?'创建位置':'当前位置'}}</small><div class="file-operation-path">{{sourceLabel}}</div></div>
      <label v-if="action==='move'">目标目录<MusicLibraryPicker v-model="destination" :libraries="libraries" :disabled="busy"/></label>
      <label v-else>{{action==='mkdir'?'目录名称':'新名称'}}<input v-model="name" class="field" required data-autofocus :disabled="busy" @focus="$event.target.select()"/></label>
      <div v-if="targetLabel"><small class="muted">{{action==='mkdir'?'新目录':'目标位置'}}</small><div class="file-operation-path">{{targetLabel}}</div></div>
      <p v-if="selection.directory&&action==='move'" class="muted small">移动目录及其可见内容。</p>
      <p v-if="error" class="error-text" role="alert">{{error}}</p>
    </form>
    <template #footer><button type="button" class="btn" :disabled="busy" @click="close">取消</button><button type="submit" :form="formId" class="btn primary" :disabled="!canSubmit">{{busy?'正在处理…':action==='mkdir'?'创建':action==='rename'?'保存':'确认移动'}}</button></template>
  </UiDialog>
</template>
<style scoped>
.file-operation-form{display:grid;gap:14px;min-width:0}.file-operation-form label{display:grid;gap:6px;font-size:13px}.file-operation-path{overflow-wrap:anywhere;margin-top:4px;font-size:13px}.file-operation-form p{margin:0}
</style>
