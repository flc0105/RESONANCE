<script setup>
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {api} from '../../../core/http/api'
import {useLibrary} from '../library'
import UiDialog from '../../../shared/ui/UiDialog.vue'
const l=useLibrary(),endpoint='/library/maintenance/albums',plan=ref(null),confirm=ref(null),busy=ref(false),error=ref('');let serial=0,controller
async function refresh(){controller?.abort();controller=new AbortController();const n=++serial,signal=controller.signal;error.value='';try{const data=await api(endpoint,'GET',undefined,signal);if(n===serial&&!signal.aborted)plan.value=data}catch(e){if(n===serial&&!signal.aborted){plan.value=null;error.value=e.message}}}
async function remove(){if(busy.value||!confirm.value?.count)return;busy.value=true;error.value='';try{const r=await api(endpoint+'/remove','POST',{signature:confirm.value.signature});confirm.value=null;l.notify(`已移除 ${r.removed} 项专辑资料`);try{await l.refresh()}catch(e){l.fail(e)}}catch(e){confirm.value=null;error.value=e.message;plan.value=null;return}finally{busy.value=false}await refresh()}
onMounted(refresh);onBeforeUnmount(()=>{serial++;controller?.abort()})
defineExpose({refresh,busy})
</script>
<template>
  <div v-if="plan?.count||error" class="orphan-album-cleanup"><span v-if="plan?.count" class="small">{{plan.count}} 项无曲目专辑资料</span><button v-if="plan?.count" class="btn" :disabled="busy" @click="confirm=plan">清理专辑资料</button><button v-else class="btn" @click="refresh">重试</button><p v-if="error" class="error-text small" role="alert">{{error}}</p></div>
  <UiDialog v-if="confirm" :model-value="true" title="清理专辑资料" :busy="busy" @update:model-value="confirm=null"><p>确定移除 {{confirm.count}} 项没有任何曲目记录的专辑资料及收藏？此操作无法撤销。</p><template #footer><button class="btn" :disabled="busy" @click="confirm=null">取消</button><button class="btn primary" :disabled="busy" @click="remove">确认移除</button></template></UiDialog>
</template>
<style scoped>.orphan-album-cleanup{display:flex;align-items:center;gap:8px;flex-wrap:wrap;flex:none;padding-top:8px;border-top:1px solid var(--line)}.orphan-album-cleanup>button{margin-left:auto}.orphan-album-cleanup p{flex:1 1 100%;margin:0}</style>
