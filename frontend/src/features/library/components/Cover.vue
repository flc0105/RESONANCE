<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {Disc3,UserRound} from 'lucide-vue-next'
import {getWorkspace} from '../../../app/workspace'
const workspace=getWorkspace()
const props=defineProps({cover:String,local:Boolean,person:Boolean,alt:{type:String,default:'专辑封面'}})
const failed=ref(false),src=ref('');let url=null,serial=0
function release(){if(url){URL.revokeObjectURL(url);url=null}}
watch([()=>props.cover,()=>props.local],async ([cover,local])=>{
  const n=++serial;release();failed.value=false;src.value='';if(!cover)return
  try{const resource=workspace.cover(cover,local);const value=resource?.then?await resource:resource;if(n!==serial||!value)return;if(typeof value==='string')src.value=value;else{url=URL.createObjectURL(value);src.value=url}}catch{if(n===serial)failed.value=true}
},{immediate:true})
onBeforeUnmount(()=>{serial++;release()})
</script>
<template><img v-if="src&&!failed" class="art" :src="src" :alt="alt" loading="lazy" draggable="false" @error="failed=true"><span v-else class="art cover-empty" role="img" :aria-label="alt"><component :is="person?UserRound:Disc3" :size="44" :stroke-width="1.15"/></span></template>
