<script setup>
import {computed,ref,watch} from 'vue'
import {Download} from 'lucide-vue-next'
import {useDownloads} from './downloads-store.js'
import {api} from '../../core/http/api.js'
import {useLibrary} from '../library/library'
import {selectableQualityOptions} from '../playback/stream-quality.js'
import UiDialog from '../../shared/ui/UiDialog.vue'
import UiSelect from '../../shared/ui/UiSelect.vue'
import Cover from '../library/components/Cover.vue'
const downloads=useDownloads(),l=useLibrary(),capabilities=ref({ffmpeg:false,ffprobe:false})
const dialog=computed(()=>downloads.state.dialog)
const open=computed({get:()=>!!dialog.value,set:v=>{if(!v)downloads.close()}})
// Transcoding downloads is a server capability, independent of playback target.
watch(()=>dialog.value,async (value,_,onCleanup)=>{
 if(!value)return
 const controller=new AbortController();onCleanup(()=>controller.abort())
 capabilities.value={ffmpeg:false,ffprobe:false}
 try{const result=await api('/quality-profiles','GET',undefined,controller.signal);if(!controller.signal.aborted)capabilities.value={ffmpeg:result.ffmpeg,ffprobe:result.ffprobe}}
 catch(e){if(!controller.signal.aborted)l.fail(e)}
})
const options=computed(()=>selectableQualityOptions(capabilities.value))
const canSubmit=computed(()=>!downloads.state.checking&&options.value.some(o=>o.value===dialog.value?.quality&&!o.disabled))
async function submit(){if(canSubmit.value&&await downloads.submit())l.notify('已加入下载队列',{to:'/downloads',label:'查看下载'})}
</script>
<template>
  <UiDialog v-model="open" title="缓存到浏览器" :description="dialog?`${dialog.tracks.length} 首曲目`:undefined" :busy="downloads.state.checking">
    <template v-if="dialog">
      <div v-if="dialog.tracks.length===1" class="download-target"><Cover class="tiny" :cover="dialog.tracks[0].cover"/><div><strong>{{dialog.tracks[0].title}}</strong><small>{{dialog.tracks[0].artist}} · {{dialog.tracks[0].album}}</small></div></div>
      <p v-else class="muted small">{{dialog.tracks[0].title}} 等 {{dialog.tracks.length}} 首曲目</p>
      <div class="download-quality-label"><label for="download-quality">下载音质</label><UiSelect id="download-quality" v-model="dialog.quality" :options="options" :disabled="downloads.state.checking" aria-label="下载音质" data-autofocus/></div>
      <p v-if="dialog.error" class="error-text" role="alert">{{dialog.error}}</p>
    </template>
    <template #footer><button type="button" class="btn" :disabled="downloads.state.checking" @click="open=false">取消</button><button type="button" class="btn primary" :disabled="!canSubmit" @click="submit"><Download class="ic"/>开始下载</button></template>
  </UiDialog>
</template>
<style scoped>
.download-target{display:flex;align-items:center;gap:12px;margin-bottom:16px;min-width:0}.download-target .tiny{flex:none}.download-target>div{display:grid;gap:4px;min-width:0;overflow-wrap:anywhere}.download-target small{color:var(--muted)}.download-quality-label{display:grid;gap:7px;margin-top:12px}
</style>
