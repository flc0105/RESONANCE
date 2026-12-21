<script setup>
import {computed,ref} from 'vue'
import {Search,X} from 'lucide-vue-next'
const props=defineProps({modelValue:{type:String,required:true},layout:{type:String,default:'filter'},inputAttrs:{type:Object,required:true},iconAttrs:{type:Object,default:()=>({class:'ic'})},submitAttrs:Object,clearAttrs:Object,showClear:Boolean})
const emit=defineEmits(['update:modelValue','submit','clear','input'])
const input=ref(null)
const value=computed({get:()=>props.modelValue,set:v=>emit('update:modelValue',v)})
function focus(){input.value?.focus()}
defineExpose({focus})
</script>
<template>
  <component :is="layout==='filter'?'div':'form'" class="ui-search-field" :class="'ui-search-field-'+layout" @submit.prevent="emit('submit')">
    <slot name="prefix"/>
    <button v-if="layout==='leading'" type="submit" v-bind="submitAttrs"><Search v-bind="iconAttrs"/></button>
    <Search v-else-if="layout==='filter'||layout==='key'" v-bind="iconAttrs"/>
    <input ref="input" v-model="value" v-bind="inputAttrs" @input="emit('input',$event)">
    <button v-if="layout==='text'||layout==='key'" type="submit" v-bind="submitAttrs"><Search v-if="layout==='text'" v-bind="iconAttrs"/>搜索</button>
    <slot/>
    <button v-if="showClear" type="button" v-bind="clearAttrs" @click="emit('clear')"><X class="ic"/></button>
  </component>
</template>
