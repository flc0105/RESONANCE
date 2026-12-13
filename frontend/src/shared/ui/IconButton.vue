<script setup>
defineProps({icon:[Object,Function],label:String,active:Boolean,disabled:Boolean})
</script>
<template><button type="button" class="icon-btn" :class="{active}" :disabled="disabled" :title="label" :aria-label="label"><component :is="icon" class="ic"/></button></template>
