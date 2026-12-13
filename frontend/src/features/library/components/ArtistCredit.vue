<script setup>
import {computed,inject,shallowRef,watch} from 'vue'
import {getWorkspace} from '../../../app/workspace'
import {artistCreditParts,artistCreditLookupKey} from '../artist-credit.js'
import {useLibrary} from '../library'
const props=defineProps({track:Object,primary:Boolean,live:Boolean})
const online=getWorkspace().online,library=useLibrary(),lookup=inject(artistCreditLookupKey,null),fresh=shallowRef(null)
watch(()=>props.live&&online?[props.track?.id,library.revision]:null,async (value,_,onCleanup)=>{
  fresh.value=null
  if(!value?.[0]||!lookup)return
  let active=true;onCleanup(()=>active=false)
  const result=await lookup.read(value[0],value[1]);if(active)fresh.value=result
},{immediate:true})
const parts=computed(()=>{
  const resolved=fresh.value?.id===props.track?.id?fresh.value:null
  const track=props.live?{...props.track,artist_links:resolved?.artist_links,albumartist_links:resolved?.albumartist_links}:props.track
  return artistCreditParts(track,props.primary,online)
})
</script>
<template><template v-for="(part,i) in parts" :key="i"><RouterLink v-if="part.id" class="artist-credit-link" :to="'/artists/'+part.id" @click.stop>{{part.text}}</RouterLink><template v-else>{{part.text}}</template></template></template>
<style scoped>
.artist-credit-link{color:inherit;font:inherit;text-decoration:none;cursor:pointer}
.artist-credit-link:focus-visible{outline:2px solid var(--accent);outline-offset:2px;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:.18em}
@media(hover:hover){.artist-credit-link:hover{text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:.18em;text-decoration-color:currentColor}}
</style>
