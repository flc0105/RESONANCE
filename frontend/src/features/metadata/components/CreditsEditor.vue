<script setup>
import {ref,nextTick} from 'vue'
import {Plus,Trash2} from 'lucide-vue-next'
import UiTokenInput from '../../../shared/ui/UiTokenInput.vue'
const props=defineProps({modelValue:{type:Object,required:true},label:String,disabled:Boolean})
const emit=defineEmits(['update:modelValue'])
// Stable edit-session row identities keep Token drafts attached when a role is renamed.
let nextId=0
const rows=ref(Object.entries(props.modelValue).map(([role,names])=>({id:nextId++,role,names:[...names]})))
const editors=new Map(),roleInputs=new Map(),error=ref('')
function setEditor(id,editor){if(editor)editors.set(id,editor);else editors.delete(id)}
function setRoleInput(id,input){if(input)roleInputs.set(id,input);else roleInputs.delete(id)}
function publish(){
  const entries=[],seen=new Set()
  for(const row of rows.value){
    if(!row.names.length)continue
    const role=row.role.trim()
    if(!role||role.length>256){error.value='请填写有效职责名称';return false}
    if(seen.has(role)){error.value=`职责名称重复：${role}`;return false}
    seen.add(role);entries.push([role,[...row.names]])
  }
  error.value='';emit('update:modelValue',Object.fromEntries(entries));return true
}
function updateNames(row,names){row.names=[...names];publish()}
function commit(){for(const editor of editors.values())editor.commit();return publish()}
async function addRole(){
  if(props.disabled||rows.value.length>=256)return
  const row={id:nextId++,role:'',names:[]};rows.value.push(row)
  await nextTick();roleInputs.get(row.id)?.focus()
}
function removeRole(id){
  if(props.disabled)return
  // Commit other rows, but deliberately discard the removed row's pending input.
  for(const [key,editor] of editors)if(key!==id)editor.commit()
  editors.delete(id);roleInputs.delete(id)
  rows.value=rows.value.filter(row=>row.id!==id);publish()
}
function roleKey(event){if(event.isComposing||event.keyCode===229)return;if(event.key==='Enter'){event.preventDefault();event.target.blur()}}
defineExpose({commit})
</script>
<template>
  <div class="credits-editor" role="group" :aria-label="label+' · 制作人员'">
    <div v-for="row in rows" :key="row.id" class="credits-editor-role">
      <input :ref="input=>setRoleInput(row.id,input)" v-model="row.role" class="credit-role-name" :maxlength="256" :disabled="disabled" :aria-label="label+' · 职责名称'" placeholder="职责名称" @blur="publish" @keydown="roleKey"/>
      <UiTokenInput :ref="editor=>setEditor(row.id,editor)" :model-value="row.names" :label="label+' '+(row.role||'制作人员')" :disabled="disabled" @update:model-value="names=>updateNames(row,names)"/>
      <button type="button" class="icon-btn credit-role-remove" :disabled="disabled" :title="'移除职责 '+row.role" :aria-label="'移除职责 '+row.role" @click="removeRole(row.id)"><Trash2 class="ic"/></button>
    </div>
    <div class="credits-editor-footer">
      <button type="button" class="btn credit-role-add" :disabled="disabled||rows.length>=256" @click="addRole"><Plus class="ic"/>添加职责</button>
      <span v-if="error" class="error-text credit-role-error" role="alert">{{error}}</span>
    </div>
  </div>
</template>
<style scoped>
.credits-editor{display:grid;gap:6px;padding:9px 0 4px;border-top:1px solid var(--line)}
.credits-editor-role{display:grid;grid-template-columns:minmax(104px,28%) minmax(0,1fr) 26px;align-items:start;gap:6px;min-width:0}
.credit-role-name{box-sizing:border-box;width:100%;min-width:0;height:30px;padding:4px 7px;border:1px solid var(--line2);border-radius:5px;background:var(--surface);color:var(--text);font:inherit;font-size:12px}
.credit-role-name::placeholder{color:var(--muted)}.credit-role-name:focus{border-color:var(--accent)}
.credits-editor-role :deep(.token-field){height:auto;min-height:30px;flex-wrap:wrap;overflow:visible;gap:3px;padding:3px 5px;background:var(--surface);border-radius:5px}
.credits-editor-role :deep(.token){height:22px}.credits-editor-role :deep(.token-remove){height:22px}
.credit-role-remove.icon-btn{width:26px;height:30px}.credit-role-remove .ic,.credit-role-add .ic{width:14px;height:14px}.credit-role-remove:hover:not(:disabled){color:#dc5252}
.credits-editor-footer{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.credit-role-add.btn{height:26px;padding:0 5px;gap:4px;font-size:12px;background:transparent;border-color:transparent;color:var(--muted)}.credit-role-add.btn:hover:not(:disabled){color:var(--accent);background:var(--surface2)}.credit-role-error{font-size:12px;overflow-wrap:anywhere;margin:0}
@media(max-width:560px){.credits-editor-role{grid-template-columns:minmax(0,1fr) 26px;gap:4px}.credit-role-name{grid-column:1;grid-row:1}.credit-role-remove{grid-column:2;grid-row:1}.credits-editor-role :deep(.token-field){grid-column:1/-1;grid-row:2}}
</style>
