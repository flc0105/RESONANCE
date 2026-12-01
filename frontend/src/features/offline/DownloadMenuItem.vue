<script setup>
import {computed,ref,watch} from 'vue'
import {Download,CheckCircle2,Clock} from 'lucide-vue-next'
import {useDownloads} from './downloads-store.js'
import {useLibrary} from '../../stores/library'
const props=defineProps({track:{type:Object,required:true}}),emit=defineEmits(['close'])
const downloads=useDownloads(),l=useLibrary(),ready=ref(false),error=ref(false)
let sequence=0
watch(()=>props.track.id,async()=>{const n=++sequence;ready.value=false;error.value=false;try{await downloads.refreshSaved();if(n===sequence)ready.value=true}catch(e){if(n===sequence)error.value=true}},{immediate:true})
const status=computed(()=>downloads.status(props.track.id))
async function request(){const track=props.track;emit('close');try{await downloads.request([track])}catch(e){l.fail(e)}}
</script>
<template>
  <button v-if="!ready" type="button" disabled><Download class="ic"/>{{error?'无法读取下载状态':'检查下载状态…'}}</button>
  <RouterLink v-else-if="status==='saved'" to="/downloads" @click="emit('close')"><CheckCircle2 class="ic"/>已下载</RouterLink>
  <RouterLink v-else-if="status==='pending'" to="/downloads" @click="emit('close')"><Clock class="ic"/>下载队列中</RouterLink>
  <button v-else-if="track.available!==0" type="button" @click="request"><Download class="ic"/>下载到浏览器</button>
</template>
