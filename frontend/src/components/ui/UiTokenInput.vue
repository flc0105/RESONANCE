<script setup>
import {ref,nextTick} from 'vue'
import {X} from 'lucide-vue-next'
const props=defineProps({modelValue:{type:Array,required:true},disabled:Boolean,label:String,placeholder:{type:String,default:'添加'}})
const emit=defineEmits(['update:modelValue'])
const draft=ref(''),input=ref(null),editing=ref(-1)
const key=value=>value.trim().normalize('NFC').toLowerCase()
function commit(){
  const value=draft.value.trim(),at=editing.value
  if(!value){editing.value=-1;draft.value='';return [...props.modelValue]}
  const next=[...props.modelValue]
  if(at>=0&&at<next.length){if(!next.some((v,i)=>i!==at&&key(v)===key(value)))next[at]=value}
  else if(next.length<128&&!next.some(v=>key(v)===key(value)))next.push(value)
  editing.value=-1;draft.value=''
  if(next.length!==props.modelValue.length||next.some((v,i)=>v!==props.modelValue[i]))emit('update:modelValue',next)
  return next
}
function remove(i){if(props.disabled)return;const next=commit();emit('update:modelValue',next.filter((_,j)=>j!==i))}
async function edit(i){if(props.disabled)return;const next=commit();editing.value=i;draft.value=next[i];await nextTick();input.value?.focus();input.value?.select()}
function onKey(e){
  if(e.isComposing||e.keyCode===229)return
  if(e.key==='Enter'){e.preventDefault();commit()}
  else if(e.key==='Escape'&&draft.value){e.stopPropagation();e.preventDefault();editing.value=-1;draft.value=''}
}
defineExpose({commit})
</script>
<template>
  <div class="token-field" :class="{disabled}" role="group" :aria-label="label">
    <span v-for="(name,i) in modelValue" :key="i" class="token" :class="{editing:editing===i}">
      <button type="button" class="token-name" :title="name+' · 编辑'" :disabled="disabled" @click="edit(i)">{{name}}</button>
      <button type="button" class="token-remove" :title="'移除 '+name" :aria-label="'移除 '+name" :disabled="disabled" @click="remove(i)"><X class="ic"/></button>
    </span>
    <input ref="input" v-model="draft" type="text" :maxlength="256" :disabled="disabled" :aria-label="label+'（Enter 确认）'" :placeholder="modelValue.length?'+':placeholder" @keydown="onKey" @blur="commit"/>
  </div>
</template>
<style scoped>
.token-field{display:flex;align-items:center;gap:4px;box-sizing:border-box;width:100%;min-width:0;height:34px;padding:3px 6px;border:1px solid var(--line2);border-radius:7px;background:var(--surface2);overflow-x:auto;overflow-y:hidden;scrollbar-width:none;white-space:nowrap}.token-field::-webkit-scrollbar{display:none}.token-field:focus-within{border-color:var(--accent)}.token-field.disabled{opacity:.6}.token{display:inline-flex;align-items:center;flex:none;min-width:0;max-width:100%;height:24px;border-radius:5px;background:color-mix(in srgb,var(--text) 8%,transparent)}.token.editing{opacity:.5}.token button{font:inherit;color:inherit;background:transparent;border:0;padding:0;cursor:pointer}.token-name{font-size:12px!important;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding-left:7px!important;min-width:0}.token-remove{display:grid;place-items:center;width:22px;height:24px;flex:none;color:var(--muted)!important}.token-remove .ic{width:12px;height:12px}.token-remove:hover,.token-name:hover{color:var(--accent)!important}.token-field input{flex:1 0 56px;min-width:56px;width:56px;outline:none;background:transparent;border:0;color:var(--text);font:inherit;font-size:13px;padding:0 2px}.token-field input::placeholder{color:var(--muted)}
</style>
