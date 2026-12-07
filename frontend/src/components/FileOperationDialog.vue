<script setup>
import {ref,computed} from 'vue'
import UiDialog from './ui/UiDialog.vue'
import MusicLibraryPicker from './MusicLibraryPicker.vue'
import {api} from '../api.js'
const props=defineProps({operation:{type:Object,required:true},roots:{type:Array,required:true}})
const emit=defineEmits(['close','done'])
const selection=props.operation.selection,action=props.operation.action
const originalName=selection.path.split('/').at(-1)
const name=ref(action==='rename'?originalName:''),destination=ref(null),busy=ref(false),error=ref('')
const title=action==='mkdir'?'新建目录':action==='rename'?'重命名':selection.directory?'移动目录':'移动文件'
const parent=selection.path.split('/').slice(0,-1).join('/')
const join=(base,child)=>base?base+'/'+child:child
function label(root,rel){const r=props.roots.find(x=>x.id===root);return join(r?.name||root,rel).replace(/\/$/,'')}
const sourceLabel=computed(()=>label(selection.root,selection.path))
const targetLabel=computed(()=>action==='move'?(destination.value?label(destination.value.rootId,join(destination.value.rel,originalName)):''):label(selection.root,join(action==='mkdir'?selection.path:parent,name.value)))
const nameValid=computed(()=>name.value.trim()&&!name.value.startsWith('.')&&!/[\/\\\x00]/.test(name.value))
const canSubmit=computed(()=>!busy.value&&(action==='move'?!!destination.value&&!!props.roots.find(r=>r.id===destination.value.rootId)?.online&&!(destination.value.rootId===selection.root&&(destination.value.rel===parent||(selection.directory&&(destination.value.rel===selection.path||destination.value.rel.startsWith(selection.path+'/'))))):nameValid.value&&(action!=='rename'||name.value!==originalName)))
function close(){if(!busy.value)emit('close')}
async function execute(){
  if(!canSubmit.value)return
  busy.value=true;error.value=''
  try{
    const params={action,root:selection.root,path:selection.path,directory:selection.directory}
    if(action==='move')Object.assign(params,{target_root:destination.value.rootId,target_path:destination.value.rel})
    else params.name=name.value
    const result=await api('/folders/operate','POST',params)
    emit('done',result)
  }catch(e){error.value=e.message||String(e)}finally{busy.value=false}
}
</script>
<template>
  <UiDialog :model-value="true" :title="title" :busy="busy" @update:model-value="close">
    <form class="file-operation-form" @submit.prevent="execute">
      <div><small class="muted">{{action==='mkdir'?'创建位置':'当前位置'}}</small><div class="file-operation-path">{{sourceLabel}}</div></div>
      <label v-if="action==='move'">目标目录<MusicLibraryPicker v-model="destination" :roots="roots" :disabled="busy"/></label>
      <label v-else>{{action==='mkdir'?'目录名称':'新名称'}}<input v-model="name" class="field" required data-autofocus :disabled="busy" @focus="$event.target.select()"/></label>
      <div v-if="targetLabel"><small class="muted">{{action==='mkdir'?'新目录':'目标位置'}}</small><div class="file-operation-path">{{targetLabel}}</div></div>
      <p v-if="action!=='mkdir'" class="muted small">{{selection.directory?(action==='move'?'目录及其全部内容将一同移动。':'目录内的文件和子目录名称保持原样。'):'只操作所选文件，同目录中的其他文件保持原样。'}}</p>
      <p v-if="error" class="error-text" role="alert">{{error}}</p>
      <div class="ui-dialog-actions"><button type="button" class="btn" :disabled="busy" @click="close">取消</button><button class="btn primary" :disabled="!canSubmit">{{busy?'正在处理…':action==='mkdir'?'创建':action==='rename'?'保存':'确认移动'}}</button></div>
    </form>
  </UiDialog>
</template>
<style scoped>
.file-operation-form{display:grid;gap:14px;min-width:0}.file-operation-form label{display:grid;gap:6px;font-size:13px}.file-operation-path{overflow-wrap:anywhere;margin-top:4px;font-size:13px}.file-operation-form p{margin:0}
</style>
