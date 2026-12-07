<script setup>
import {Check} from 'lucide-vue-next'
const props=defineProps({modelValue:Boolean,indeterminate:Boolean,disabled:Boolean,id:String,ariaLabel:String})
const emit=defineEmits(['update:modelValue'])
function change(event){emit('update:modelValue',event.target.checked);event.target.checked=props.modelValue}
</script>
<template>
  <label class="ui-checkbox" :class="{'ui-checkbox-disabled':disabled}">
    <input :id="id" :aria-label="ariaLabel" type="checkbox" :checked="modelValue" :indeterminate.prop="indeterminate" :disabled="disabled" @change="change">
    <span class="ui-checkbox-mark" aria-hidden="true"><span v-if="indeterminate" class="ui-checkbox-mixed">−</span><Check v-else class="ic"/></span>
    <span v-if="$slots.default" class="ui-checkbox-label"><slot/></span>
  </label>
</template>
