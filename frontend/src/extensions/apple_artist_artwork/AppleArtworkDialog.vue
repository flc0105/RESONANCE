<script setup>
import {ID} from './index.js'
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {Search,UserRound} from 'lucide-vue-next'
import {dispatch} from '../dispatch.js'
import {useLibrary} from '../../features/library/library'
import UiSelect from '../../shared/ui/UiSelect.vue'
const props=defineProps({context:{type:Object,required:true},footerActions:Object})
const emit=defineEmits(['close'])
const library=useLibrary(),extension=ID
const artistId=props.context.artistId
const term=ref(props.context.name||''),country=ref('jp'),hits=ref([]),selected=ref(''),preview=ref(null)
const countries=['jp','us','tw','hk','cn','gb','kr'].map(value=>({value,label:value.toUpperCase()}))
const isURL=value=>/^https?:\/\//i.test(value.trim())
const loading=ref(false),previewing=ref(false),saving=ref(false),error=ref(''),searched=ref(false),imageFailed=ref(false),imageReady=ref(false)
let request=null,disposed=false
function begin(){request?.abort();request=new AbortController();return request}
function current(controller){return !disposed&&request===controller&&!controller.signal.aborted}
function resetPreview(){preview.value=null;selected.value='';imageFailed.value=false;imageReady.value=false;previewing.value=false}
async function search(){
  if(saving.value||disposed)return
  const value=term.value.trim();if(!value)return
  const controller=begin();error.value='';hits.value=[];searched.value=false;resetPreview();loading.value=false
  if(isURL(value))return loadPreview(value,controller)
  loading.value=true
  try{
    const data=await dispatch(extension,'artist.search',{term:value,country:country.value},controller.signal)
    if(current(controller)){hits.value=data;searched.value=true}
  }catch(e){if(current(controller))error.value=e.message}
  finally{if(current(controller))loading.value=false}
}
async function loadPreview(url,controller=begin()){
  if(saving.value||disposed)return
  resetPreview();loading.value=false;selected.value=url;previewing.value=true;error.value=''
  try{
    const data=await dispatch(extension,'artist.preview',{artistId,url},controller.signal)
    if(current(controller))preview.value=data
  }catch(e){if(current(controller))error.value=e.message}
  finally{if(current(controller))previewing.value=false}
}
async function apply(){
  if(saving.value||!preview.value?.previewId||!imageReady.value||imageFailed.value||disposed)return
  const controller=begin(),previewId=preview.value.previewId;saving.value=true;error.value=''
  try{
    // Do not abort a committed save when the dialog closes; refresh the library even after unmount.
    await dispatch(extension,'artist.apply',{artistId,previewId})
    library.revision++;library.notify('头像已更新')
    if(current(controller))emit('close')
  }catch(e){if(current(controller))error.value=e.message;else library.fail(e)}
  finally{if(current(controller))saving.value=false}
}
function loaded(event){if(event.target.getAttribute('src')===preview.value?.image){imageReady.value=true;imageFailed.value=false}}
function failed(event){if(event.target.getAttribute('src')===preview.value?.image){imageFailed.value=true;imageReady.value=false}}
onMounted(search)
onBeforeUnmount(()=>{disposed=true;request?.abort()})
</script>
<template>
  <section class="apple-artwork">
    <div class="apple-target"><UserRound class="ic"/><strong>{{context.name}}</strong></div>
    <form class="apple-search" @submit.prevent="search">
      <input v-model="term" class="field" aria-label="艺术家名称或 Apple Music URL" placeholder="艺术家名称或 Apple Music URL" :disabled="saving" data-autofocus>
      <UiSelect v-model="country" :options="countries" aria-label="地区" :disabled="saving||isURL(term)"/>
      <button class="btn" type="submit" :disabled="saving||!term.trim()"><Search class="ic"/>{{isURL(term)?'预览':'搜索'}}</button>
    </form>
    <div v-if="loading||searched||selected" class="apple-columns" :class="{'has-preview':searched&&!!selected,direct:!searched&&!!selected}">
      <div v-if="searched||!selected" class="apple-results">
        <p v-if="loading" class="muted" role="status">正在搜索…</p>
        <p v-else-if="searched&&!hits.length" class="muted">未找到艺术家</p>
        <button v-for="hit in hits" :key="hit.id" type="button" class="apple-hit" :class="{selected:selected===hit.url}" :disabled="saving" :aria-pressed="selected===hit.url" @click="loadPreview(hit.url)">
          <span class="apple-thumb"><UserRound class="ic"/><img v-if="hit.thumbnail" :src="hit.thumbnail" alt="" referrerpolicy="no-referrer" @error="$event.target.style.display='none'"></span>
          <span class="apple-hit-name"><strong>{{hit.name}}</strong><small>{{hit.genre}}</small></span>
        </button>
      </div>
      <div v-if="selected" class="apple-preview" :class="{'is-loading':previewing||(preview&&!imageReady&&!imageFailed)}">
        <p v-if="previewing||(preview&&!imageReady&&!imageFailed)" class="apple-loading muted" role="status"><span class="apple-spinner" aria-hidden="true"></span>正在加载…</p>
        <div v-if="preview&&!imageFailed" v-show="imageReady" class="apple-image">
          <img :key="preview.image" :src="preview.image" :alt="preview.name||'头像预览'" referrerpolicy="no-referrer" @load="loaded" @error="failed">
        </div>
        <strong v-if="preview">{{preview.name||'Apple Music'}}</strong>
        <span v-if="preview?.width" class="muted">{{preview.width}} × {{preview.height}} · PNG</span>
        <span v-if="preview?.source==='direct'" class="muted">URL 指定尺寸，原生尺寸未知</span>
        <span v-if="preview&&!preview.width" class="error-text">原始尺寸未知</span>
        <span v-else-if="preview&&!preview.previewId" class="error-text">图片超过像素上限</span>
        <span v-if="imageFailed" class="error-text">预览加载失败</span>
      </div>
    </div>
    <p v-if="error" class="error-text apple-error" role="alert">{{error}}</p>
    <Teleport v-if="footerActions" :to="footerActions"><div class="apple-controls"><button type="button" class="btn" @click="emit('close')">关闭</button><button type="button" class="btn primary" :disabled="saving||loading||previewing||!preview?.previewId||!imageReady||imageFailed" @click="apply">{{saving?'正在设置…':'设为头像'}}</button></div></Teleport>
  </section>
</template>
<style scoped>
.apple-artwork{display:grid;gap:14px;min-width:0}.apple-target{display:flex;align-items:center;gap:8px;min-width:0}.apple-target strong{overflow-wrap:anywhere}.apple-search{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:8px;align-items:center}.apple-search input{min-width:0;width:100%;height:36px}.apple-search :deep(.ui-select){min-width:64px;width:auto}.apple-search .btn{display:inline-flex;align-items:center;gap:6px;white-space:nowrap}.apple-columns{display:grid;grid-template-columns:minmax(0,1fr);gap:16px;align-items:start}.apple-columns.has-preview{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.apple-columns.direct{grid-template-columns:minmax(0,320px);justify-content:center}.apple-results{display:grid;align-content:start;gap:5px;max-height:360px;overflow:auto;min-width:0;scrollbar-width:thin;scrollbar-color:color-mix(in srgb,var(--muted) 35%,transparent) transparent}.apple-hit{display:flex;align-items:center;gap:10px;padding:8px;border:1px solid transparent;border-radius:8px;background:var(--surface2);color:var(--text);text-align:left;cursor:pointer;min-width:0}.apple-hit.selected{border-color:var(--accent)}.apple-hit:disabled{cursor:default;opacity:.7}.apple-thumb{position:relative;width:42px;height:42px;flex:none;border-radius:7px;overflow:hidden;display:grid;place-items:center;background:var(--surface);color:var(--muted)}.apple-thumb img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}.apple-hit-name{display:grid;gap:4px;min-width:0;overflow-wrap:anywhere}.apple-hit-name small{color:var(--muted)}.apple-preview{display:grid;gap:7px;min-width:0;justify-items:center;text-align:center;overflow-wrap:anywhere}.apple-preview.is-loading{align-self:stretch;align-content:center;min-height:96px}.apple-loading{display:flex;align-items:center;justify-content:center;gap:8px;margin:0;font-size:13px}.apple-spinner{width:16px;height:16px;flex:none;border:2px solid color-mix(in srgb,var(--accent) 22%,transparent);border-top-color:var(--accent);border-radius:50%;animation:apple-preview-spin .8s linear infinite}@keyframes apple-preview-spin{to{transform:rotate(360deg)}}@media(prefers-reduced-motion:reduce){.apple-spinner{animation:none}}.apple-image{display:grid;justify-items:center;min-width:0;width:100%}.apple-image img{display:block;width:auto;height:auto;max-width:100%;max-height:300px;border-radius:12px;object-fit:contain}.apple-preview>span{font-size:12px}.apple-controls{display:contents}.apple-controls .btn{min-height:34px;margin:0}.apple-controls .btn:disabled{opacity:.45;cursor:default}.apple-error{margin:0;overflow-wrap:anywhere}
@media(max-width:560px){.apple-columns.has-preview{grid-template-columns:minmax(0,1fr)}.apple-results{max-height:180px}.apple-image img{max-height:240px}.apple-search .btn{padding-inline:9px}}
</style>
<style>
.apple-artwork-dialog{width:min(740px,calc(100vw - 24px))}
</style>
