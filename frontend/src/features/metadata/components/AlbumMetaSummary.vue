<script setup>
import {ref,watch,nextTick,onMounted,onBeforeUnmount} from 'vue'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import {metadataSourceLabel,normalizeMetadataSources} from '../metadata-source-labels.js'
import {useExtensions} from '../../../extensions/host.js'
import {Mount} from '../../../extensions/extension-contracts.js'
const props=defineProps({description:String,source:String,name:String})
const excerpt=ref(null),measureNode=ref(null),measureText=ref(null),measureMore=ref(null)
const preview=ref(props.description||''),overflow=ref(false),expanded=ref(false)
let observer,disposed=false
const extensions=useExtensions(),sourceOptions=ref([])
const sourceName=()=>metadataSourceLabel(props.source,sourceOptions.value)
watch(()=>expanded.value,async(open,_,onCleanup)=>{
  if(!open)return
  const action=extensions?.actions(Mount.ALBUM_META_SOURCES)[0]
  if(!action){sourceOptions.value=[];return}
  const controller=new AbortController();onCleanup(()=>controller.abort())
  try{const data=await extensions.invoke(action,{},controller.signal);if(!controller.signal.aborted&&data)sourceOptions.value=normalizeMetadataSources(data).providers}catch{}
})
function measure(){
  const node=measureNode.value,text=measureText.value,more=measureMore.value
  if(!node||!text||!more||!node.clientWidth)return
  const full=props.description||'',limit=parseFloat(getComputedStyle(node).lineHeight)*2+1
  if(!Number.isFinite(limit))return
  more.hidden=true;text.textContent=full
  if(node.scrollHeight<=limit){preview.value=full;overflow.value=false;return}
  // Reserve space for the inline action within the same two rendered lines.
  more.hidden=false
  const chars=Array.from(full);let low=0,high=chars.length
  while(low<high){const mid=Math.ceil((low+high)/2);text.textContent=chars.slice(0,mid).join('').trimEnd()+'… ';if(node.scrollHeight<=limit)low=mid;else high=mid-1}
  preview.value=chars.slice(0,low).join('').trimEnd();overflow.value=true
}
onMounted(()=>{
  measure()
  if(typeof ResizeObserver!=='undefined'){observer=new ResizeObserver(measure);if(excerpt.value)observer.observe(excerpt.value)}
  document.fonts?.ready.then(()=>{if(!disposed)measure()})
})
watch(()=>props.description,async()=>{await nextTick();measure()})
onBeforeUnmount(()=>{disposed=true;observer?.disconnect()})
</script>
<template>
  <div class="album-meta-summary">
    <p ref="excerpt" class="album-meta-excerpt"><span>{{preview}}<template v-if="overflow">… </template></span><template v-if="overflow"><button type="button" class="album-meta-more" @click="expanded=true">查看全部</button></template></p>
    <p ref="measureNode" class="album-meta-excerpt album-meta-measure" aria-hidden="true"><span ref="measureText"></span><button ref="measureMore" type="button" tabindex="-1" class="album-meta-more">查看全部</button></p>
    <UiDialog :model-value="expanded" title="专辑介绍" :description="name" @update:model-value="expanded=$event">
      <p class="album-meta-full">{{description}}</p><small v-if="source" class="muted">{{sourceName()}}</small>
      <template #footer><button class="btn" @click="expanded=false">关闭</button></template>
    </UiDialog>
  </div>
</template>
<style scoped>
.album-meta-summary{min-width:0;position:relative}.album-meta-excerpt,.album-meta-full{font-size:13px;line-height:1.65;white-space:pre-wrap;overflow-wrap:anywhere;margin:0}.album-meta-excerpt{display:block}.album-meta-measure{position:absolute;inset:0 0 auto;visibility:hidden;pointer-events:none}.album-meta-more{display:inline;padding:0;border:0;background:transparent;color:var(--muted);font:inherit;font-size:12px;white-space:nowrap;cursor:pointer;vertical-align:baseline}.album-meta-more[hidden]{display:none}.album-meta-more:hover{text-decoration:underline}.album-meta-full+small{display:block;margin-top:8px}
</style>
