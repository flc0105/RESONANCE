<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {api} from '../../../core/http/api'
import {useLibrary} from '../library'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import {albumFields} from '../../metadata/metadata-fields.js'

const props=defineProps({ids:{type:Array,default:null}}),emit=defineEmits(['close','removed'])
const l=useLibrary(),plan=ref(null),loading=ref(false),busy=ref(false),error=ref('')
const albumLabels=Object.fromEntries(albumFields.map(f=>[f.key,f.label]))
let controller,serial=0
async function preview(){
  controller?.abort();controller=new AbortController();const signal=controller.signal,n=++serial
  loading.value=true;error.value='';plan.value=null
  try{const result=await api('/tracks/unavailable/remove/preview','POST',{ids:props.ids},signal);if(n===serial&&!signal.aborted)plan.value=result}
  catch(e){if(n===serial&&!signal.aborted)error.value=e.message}
  finally{if(n===serial)loading.value=false}
}
async function remove(){
  if(busy.value||loading.value||!plan.value?.ids.length)return
  busy.value=true;error.value='';const selected=plan.value
  try{const result=await api('/tracks/unavailable/remove','POST',{ids:selected.ids,safe_only:selected.safe_only,personal:selected.personal,signature:selected.signature});
    try{await l.refresh()}catch(e){l.fail(e)}
    l.notify(`已移除 ${result.removed} 首失效曲目`);emit('removed',selected.ids);emit('close')
  }catch(e){error.value=e.message;plan.value=null}
  finally{busy.value=false}
}
onMounted(preview)
onBeforeUnmount(()=>{serial++;controller?.abort()})
</script>
<template>
  <UiDialog :model-value="true" title="移除失效" :busy="busy" @update:model-value="emit('close')">
    <div class="track-remove-content">
      <p v-if="loading" class="muted small" role="status">正在检查失效曲目…</p>
      <template v-if="plan">
        <p v-if="plan.ids.length">确定移除 {{plan.ids.length}} 首失效曲目？</p>
        <p v-else>没有符合清理条件的失效曲目。</p>
        <p v-if="plan.track_personal" class="error-text small">其中 {{plan.track_personal}} 首有个人数据，相关收藏、歌单引用、播放记录、歌词偏移、曲目元数据等将一并删除，无法撤销。</p>
        <details v-if="plan.albums?.some(a=>a.favorite||Object.keys(a.meta).length||Object.keys(a.identifiers).length)" open class="remove-albums">
          <summary>一并移除的专辑资料（无法撤销）</summary>
          <div v-for="a in plan.albums.filter(a=>a.favorite||Object.keys(a.meta).length||Object.keys(a.identifiers).length)" :key="a.id" class="remove-album">
            <strong>{{a.album}} · {{a.artist}}</strong><small class="muted">最后 {{a.tracks}} 首曲目 · {{Object.keys(a.meta).length}} 项元数据 · {{Object.keys(a.identifiers).length}} 个商品关联{{a.favorite?' · 已收藏':''}}</small>
            <div v-for="(value,key) in a.meta" :key="key" class="small">{{albumLabels[key]||key}}：{{Array.isArray(value)?value.join('、'):value}}</div>
            <div v-for="(value,key) in a.identifiers" :key="key" class="small muted">{{key}}：{{Object.values(value).join(' / ')}}</div>
          </div>
        </details>
        <p v-if="plan.protected" class="muted small">已排除 {{plan.protected}} 首所在音乐库离线、文件仍存在或无法确认的曲目。</p>
        <p v-if="plan.offline" class="error-text small">所选曲目中有 {{plan.offline}} 首所在音乐库暂时离线。</p>
        <p v-if="plan.uncertain" class="error-text small">所选曲目中有 {{plan.uncertain}} 首原文件仍存在或无法确认。</p>
      </template>
      <p v-if="error" class="error-text small" role="alert">{{error}}</p>
    </div>
    <template #footer>
      <button class="btn" :disabled="busy" data-autofocus @click="emit('close')">{{plan?.ids.length?'取消':'关闭'}}</button>
      <button v-if="error&&!plan" class="btn" :disabled="loading||busy" @click="preview">重新检查</button>
      <button v-if="plan?.ids.length" class="btn primary" :disabled="busy||loading" @click="remove">{{busy?'正在移除…':'确认移除'}}</button>
    </template>
  </UiDialog>
</template>
<style scoped>
.track-remove-content{display:grid;gap:10px}.track-remove-content p{margin:0;overflow-wrap:anywhere}
.remove-albums{display:grid;gap:8px}.remove-album{display:grid;gap:4px;padding:8px 0;overflow-wrap:anywhere;border-bottom:1px solid var(--line)}
</style>
