<script setup>
import {ref,computed,watch,onMounted,onBeforeUnmount} from 'vue'
import {call,imageBlob} from './transport.js'
import {Hash} from 'lucide-vue-next'
import {listenForMenuDismiss} from '../../components/ui/dismiss-menu'
import UiSelect from '../../components/ui/UiSelect.vue'
import UiImageFile from '../../components/ui/UiImageFile.vue'
import {humanSize,exactSize} from './format.js'
const props=defineProps({snapshot:Object,drafts:Array,block:Object,editable:Boolean});const emit=defineEmits(['changed']);const error=ref(''),busy=ref(false);let seq=0
const original=computed(()=>props.block.index===null?null:props.snapshot.blocks[props.block.index]);const draft=computed(()=>props.block.picture||{});const detail=computed(()=>({...original.value?.detail,...draft.value}));const url=ref(''),filename=ref('')
watch(()=>original.value?[props.snapshot.id,props.snapshot.token,original.value.index]:null,async (source,_,onCleanup)=>{
  const controller=new AbortController();let objectUrl=''
  url.value='';filename.value=''
  onCleanup(()=>{controller.abort();if(objectUrl)URL.revokeObjectURL(objectUrl)})
  if(!source)return
  try{
    const [id,token,index]=source,result=await call('picture',{id,token,index},controller.signal)
    if(controller.signal.aborted)return
    objectUrl=URL.createObjectURL(imageBlob(result));filename.value=result.filename;url.value=objectUrl
  }catch(e){if(!controller.signal.aborted)error.value=e.message}
},{immediate:true})
const options=Array.from({length:21},(_,i)=>({value:String(i),label:`${i} · ${['Other','32×32 File Icon','Other File Icon','Front Cover','Back Cover','Leaflet','Media','Lead Artist','Artist','Conductor','Band','Composer','Lyricist','Recording Location','During Recording','During Performance','Screen Capture','Bright Fish','Illustration','Band Logo','Publisher Logo'][i]}`}))
const hashOpen=ref(false),hashAnchor=ref(null);let dismissHash
onMounted(()=>{dismissHash=listenForMenuDismiss({outside:e=>{if(!hashAnchor.value?.contains(e.target))hashOpen.value=false},escape:()=>{hashOpen.value=false}})})
onBeforeUnmount(()=>{seq++;dismissHash?.()})
function set(change){if(!props.editable)return;for(const d of props.drafts){const b=d.layout.find(x=>x.id===props.block.id);b.picture={...b.picture,...change}}emit('changed')}
function mixed(k){return new Set(props.drafts.map(d=>{const b=d.layout.find(x=>x.id===props.block.id);return b?.picture?.[k]??d.original.blocks[b?.index]?.detail?.[k]??(k==='type'?3:'')})).size>1}
async function upload(event){const file=event.target.files?.[0];event.target.value='';if(!file||!props.editable)return;if(file.size>15*1024*1024){error.value='图片上限 15 MiB';return}const n=++seq;busy.value=true;error.value='';try{const data=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result).split(',')[1]);r.onerror=reject;r.readAsDataURL(file)});if(n!==seq)return;set({data})}catch(e){error.value=String(e)}finally{if(n===seq)busy.value=false}}
function attr(k,v){if(!props.editable)return;if(k!=='description'&&(v.trim()===''||!Number.isInteger(Number(v))||Number(v)<0)){error.value='请输入非负整数';return}error.value='';set({[k]:k==='description'?v:Number(v)})}
</script>
<template><div class="fm-tab"><div class="fm-artwork"><div class="fm-image"><UiImageFile :src="draft.data?(draft.data.startsWith('iVBOR')?'data:image/png;base64,':'data:image/jpeg;base64,')+draft.data:url&&['image/jpeg','image/png','image/gif','image/webp'].includes(original.detail.mime)?url:''" :alt="draft.data?'待保存图片':'原始内嵌图片'" :download-url="url" :download-name="filename" :editable="editable" :busy="busy" accept="image/jpeg,image/png" @choose="upload"/><div v-if="original&&!draft.data" class="fm-image-info muted small"><p class="fm-image-summary"><span :title="exactSize(original.detail.size)">{{humanSize(original.detail.size)}}</span><span v-if="original.detail.image_width&&original.detail.image_height">{{original.detail.image_width}} × {{original.detail.image_height}}</span><span>{{original.detail.mime}}</span><span v-if="original.detail.sha256" ref="hashAnchor" class="fm-image-hash-anchor"><button type="button" class="fm-image-hash-toggle" :title="original.detail.sha256" aria-label="Image SHA-256" :aria-expanded="hashOpen" @click="hashOpen=!hashOpen"><Hash class="ic"/></button><span v-if="hashOpen" class="fm-image-hash-popover" role="status"><strong>SHA-256</strong><code>{{original.detail.sha256}}</code></span></span></p></div><p v-if="draft.data" class="muted small">待保存图片 · 实际尺寸、MIME 和深度将在预览中解析。</p></div><div class="fm-form fm-picture-form"><label class="fm-picture-wide">Picture Type<UiSelect :model-value="mixed('type')?'':String(detail.type??3)" :options="options" :disabled="!editable" aria-label="Picture Type" @update:model-value="attr('type',$event)"/></label><label v-for="k in ['width','height','depth','colors','description']" :key="k" :class="{'fm-picture-wide':k==='description'}">{{k.charAt(0).toUpperCase()+k.slice(1)}}<input class="field" :type="k==='description'?'text':'number'" min="0" :disabled="!editable" :value="mixed(k)?'':draft.data?(draft[k]??''):(detail[k]??'')" :placeholder="mixed(k)?'≪Multivalued≫':''" @change="attr(k,$event.target.value)"></label></div></div><p v-if="error" class="error-text">{{error}}</p></div></template>
