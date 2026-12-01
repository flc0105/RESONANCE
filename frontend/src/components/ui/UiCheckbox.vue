<script setup>
import {Check} from 'lucide-vue-next'
defineProps({modelValue:Boolean,disabled:Boolean,id:String,ariaLabel:String})
const emit=defineEmits(['update:modelValue'])
</script>
<template>
  <label class="ui-checkbox" :class="{'ui-checkbox-disabled':disabled}">
    <input :id="id" :aria-label="ariaLabel" type="checkbox" :checked="modelValue" :disabled="disabled" @change="emit('update:modelValue',$event.target.checked)">
    <span class="ui-checkbox-mark" aria-hidden="true"><Check class="ic"/></span>
    <span v-if="$slots.default" class="ui-checkbox-label"><slot/></span>
  </label>
</template>
