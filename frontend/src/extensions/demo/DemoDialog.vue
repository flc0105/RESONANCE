<script setup>
import {ID} from './index.js'
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {quality,time} from '../../shared/format/media.js'
import {dispatch} from '../dispatch.js'
import Cover from '../../features/library/components/Cover.vue'
const props=defineProps({context:{type:Object,required:true}})
const track=ref(null),loading=ref(true),error=ref('')
let controller
async function load(){
  controller?.abort()
  const request=controller=new AbortController()
  track.value=null;loading.value=true;error.value=''
  try{
    const data=await dispatch(ID,'track.info',{trackId:props.context.trackId},request.signal)
    if(!request.signal.aborted)track.value=data
  }catch(e){if(!request.signal.aborted)error.value=e.message}
  finally{if(!request.signal.aborted)loading.value=false}
}
onMounted(load)
onBeforeUnmount(()=>controller?.abort())
</script>
<template>
  <p v-if="loading" class="muted" role="status">正在读取曲目信息…</p>
  <div v-else-if="error">
    <p class="error-text" role="alert">{{error}}</p>
    <button class="btn" type="button" @click="load">重试</button>
  </div>
  <div v-else-if="track" class="demo-track">
    <div class="demo-heading"><Cover :cover="track.cover"/><div><strong>{{track.title}}</strong><p class="muted">{{track.artist}}</p></div></div>
    <dl class="demo-details">
      <dt>标题</dt><dd>{{track.title||'—'}}</dd>
      <dt>艺术家</dt><dd>{{track.artist||'—'}}</dd>
      <dt>专辑</dt><dd>{{track.album||'—'}}</dd>
      <dt>规格</dt><dd>{{quality(track)}}</dd>
      <dt>时长</dt><dd>{{time(track.duration)}}</dd>
      <dt>Track ID</dt><dd>{{track.id}}</dd>
    </dl>
  </div>
</template>
<style scoped>
.demo-track{display:grid;gap:16px;min-width:0}.demo-heading{display:grid;grid-template-columns:64px minmax(0,1fr);align-items:center;gap:12px}.demo-heading strong{font-size:17px;overflow-wrap:anywhere}.demo-heading p{margin:4px 0 0;overflow-wrap:anywhere}.demo-details{display:grid;grid-template-columns:auto minmax(0,1fr);gap:9px 14px;margin:0;font-size:13px}.demo-details dt{color:var(--muted)}.demo-details dd{margin:0;text-align:right;overflow-wrap:anywhere}
</style>
