<script setup>
import {ref} from 'vue'
import {FileText,Upload} from 'lucide-vue-next'
defineProps({modelValue:Object,accept:String,disabled:Boolean,ariaLabel:String})
const emit=defineEmits(['update:modelValue'])
const picker=ref(null)
function change(event){const file=event.target.files?.[0];if(file)emit('update:modelValue',file);event.target.value=''}
</script>
<template>
  <div class="ui-file-picker">
    <input ref="picker" type="file" :accept="accept" :disabled="disabled" hidden @change="change">
    <button type="button" class="btn ui-file-trigger" :disabled="disabled" :aria-label="ariaLabel||'选择文件'" @click="picker?.click()"><Upload class="ic"/>{{modelValue?'更换文件':'选择文件'}}</button>
    <span class="ui-file-name" :title="modelValue?.name" aria-live="polite"><FileText v-if="modelValue" class="ic"/><span>{{modelValue?.name||'未选择文件'}}</span></span>
  </div>
</template>
<style scoped>
.ui-file-picker{display:flex;align-items:center;gap:10px;min-width:0;padding:6px;border:1px solid var(--line2);border-radius:8px;background:var(--surface2)}.ui-file-trigger{flex:none;white-space:nowrap}.ui-file-name{display:flex;align-items:center;gap:6px;min-width:0;color:var(--muted);font-size:13px}.ui-file-name>.ic{flex:none}.ui-file-name>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
</style>
