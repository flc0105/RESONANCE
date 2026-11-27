<script setup>
import {ref,watch,nextTick,onBeforeUnmount,useId} from 'vue'
import {X} from 'lucide-vue-next'
const props=defineProps({modelValue:Boolean,title:{type:String,required:true},description:String,busy:Boolean,dialogClass:String})
const emit=defineEmits(['update:modelValue'])
const el=ref(null),uid=useId();let opener=null
function close(){if(!props.busy)emit('update:modelValue',false)}
watch(()=>props.modelValue,async open=>{await nextTick();if(!el.value)return;if(open&&!el.value.open){opener=document.activeElement;el.value.showModal();await nextTick();el.value?.querySelector('[data-autofocus]')?.focus()}else if(!open&&el.value.open){el.value.close();opener?.focus?.()}},{immediate:true,flush:'post'})
onBeforeUnmount(()=>{if(el.value?.open)el.value.close()})
</script>
<template><Teleport to="body"><dialog ref="el" class="ui-dialog" :class="dialogClass" :aria-labelledby="uid" @cancel.prevent="close" @click.self="close"><div class="ui-dialog-inner"><header class="ui-dialog-head"><div><h2 :id="uid">{{title}}</h2><p v-if="description">{{description}}</p></div><button type="button" class="icon-btn" aria-label="关闭" :disabled="busy" @click="close"><X class="ic"/></button></header><div class="ui-dialog-content"><slot/></div><footer v-if="$slots.footer" class="ui-dialog-footer"><slot name="footer"/></footer></div></dialog></Teleport></template>
