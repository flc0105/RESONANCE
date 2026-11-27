<script setup>
import {ref,watch} from 'vue'
import {Disc3} from 'lucide-vue-next'
const props=defineProps({cover:String,alt:{type:String,default:'专辑封面'}});const failed=ref(false);watch(()=>props.cover,()=>failed.value=false)
</script>
<template><img v-if="cover&&!failed" class="art" :src="'/api/artwork/'+cover" :alt="alt" loading="lazy" draggable="false" @error="failed=true"><span v-else class="art cover-empty" role="img" :aria-label="alt"><Disc3 :size="44" :stroke-width="1.15"/></span></template>
