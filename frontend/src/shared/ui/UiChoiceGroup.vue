<script setup>
const props=defineProps({items:{type:Array,required:true},modelValue:{type:String,required:true},label:{type:String,required:true},disabled:Boolean,variant:{type:String,default:'active'}})
const emit=defineEmits(['update:modelValue'])
function select(id){if(!props.disabled&&props.items.some(item=>item.id===id))emit('update:modelValue',id)}
</script>
<template>
  <div role="group" :aria-label="label">
    <button v-for="item in items" :key="item.id" type="button" :class="[variant==='tab'?'tab':'btn',{[variant]:variant!=='tab'&&modelValue===item.id}]" :aria-pressed="variant==='tab'?undefined:modelValue===item.id" :aria-selected="variant==='tab'?modelValue===item.id:undefined" :disabled="disabled" @click="select(item.id)"><slot :item="item">{{item.label}}</slot></button>
  </div>
</template>
