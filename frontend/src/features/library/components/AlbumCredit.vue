<script setup>
defineProps({name:String,to:[String,Object]})
</script>
<template><RouterLink v-if="to" class="album-credit-link" :to="to" @click.stop>{{name}}</RouterLink><template v-else>{{name}}</template></template>
