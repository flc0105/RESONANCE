<script setup>
import {useId} from 'vue'
defineProps({label:{type:String,required:true},description:String})
const id=useId()
</script>
<template>
  <div class="setting-control-row">
    <div class="setting-control-label"><label :for="id">{{label}}</label><small v-if="description">{{description}}</small></div>
    <div class="setting-control"><slot :id="id"/></div>
  </div>
</template>
