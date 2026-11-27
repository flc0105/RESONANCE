<script setup>
defineProps({title:{type:String,required:true},description:String})
</script>
<template>
  <section class="panel settings-panel">
    <header class="settings-panel-head"><h2>{{title}}</h2><p v-if="description">{{description}}</p></header>
    <div class="settings-panel-body"><slot/></div>
    <footer v-if="$slots.footer" class="settings-panel-footer"><slot name="footer"/></footer>
  </section>
</template>
