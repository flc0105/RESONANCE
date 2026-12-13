<script setup>
import {ref,computed,watch,onBeforeUnmount} from 'vue'
import {Crop,Image,UserCircle,SlidersHorizontal} from 'lucide-vue-next'
import {api} from '../../../core/http/api'
import {useLibrary} from '../library'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import UiImageOverlay from '../../../shared/ui/UiImageOverlay.vue'
import UiActionMenu from '../../../shared/ui/UiActionMenu.vue'
import {defaultPresentation,cropOverflow,moveCrop,cropPosition} from '../artist-presentation.js'
const props=defineProps({artist:{type:Object,required:true},photo:String,background:String,actions:Array,busy:Boolean})
const emit=defineEmits(['select','photo-error','saved'])
const library=useLibrary(),hero=ref(null),editor=ref(null),opened=ref(false),full=ref(false),saving=ref(false),editorType=ref('crop'),ratio=ref(1040/365),draft=ref({...defaultPresentation}),settings=ref({...defaultPresentation}),saveError=ref('')
let drag=null,disposed=false,revision=0
watch(()=>props.artist.presentation,value=>{if(!saving.value)settings.value={...defaultPresentation,...value}},{immediate:true})
watch(()=>props.artist.photo,()=>{revision++;opened.value=false;full.value=false;drag=null;settings.value={...defaultPresentation,...props.artist.presentation}})
onBeforeUnmount(()=>{disposed=true;revision++})
const canBanner=computed(()=>Boolean(props.artist.custom_avatar&&props.photo))
const avatar=computed(()=>!canBanner.value||settings.value.mode==='avatar')
const menuItems=computed(()=>[...(props.actions||[]),avatar.value
  ?{key:'presentation-blur',label:'背景模糊',icon:SlidersHorizontal}
  :{key:'presentation-crop',label:'调整构图',icon:Crop}])
function selectMenu(key){
  if(key==='presentation-crop')openEditor('crop')
  else if(key==='presentation-blur')openEditor('blur')
  else emit('select',key)
}
const bgStyle=computed(()=>props.background?{backgroundImage:`url('${props.background}')`, '--artist-blur':`${settings.value.blur}px`}:{'--artist-blur':`${settings.value.blur}px`})
const draftBg=computed(()=>({...bgStyle.value,'--artist-blur':`${draft.value.blur}px`}))
async function save(value,close=false){
  if(saving.value)return
  const id=props.artist.id,token=revision; saving.value=true;saveError.value=''
  try{
    const result=await api('/artists/'+encodeURIComponent(id)+'/presentation','PUT',{...value,photo:props.artist.photo||null})
    if(disposed||token!==revision)return
    settings.value=result;emit('saved',result);if(close)opened.value=false
  }catch(e){if(!disposed&&token===revision){saveError.value=e.message;library.fail(e)}}
  finally{saving.value=false}
}
function setMode(mode){if(canBanner.value&&mode!==settings.value.mode&&!props.busy)return save({...settings.value,mode})}
function openEditor(type){
  if(saving.value||props.busy||(type==='crop'&&avatar.value)||(type==='blur'&&!avatar.value))return
  const r=hero.value?.getBoundingClientRect();if(r?.width&&r.height)ratio.value=r.width/r.height
  editorType.value=type;draft.value={...settings.value};saveError.value='';opened.value=true
}
function reset(){if(editorType.value==='crop')draft.value={...draft.value,x:defaultPresentation.x,y:defaultPresentation.y};else draft.value={...draft.value,blur:defaultPresentation.blur}}
function pointerDown(e){
  if(saving.value||e.button!==0)return
  const frame=e.currentTarget,r=frame.getBoundingClientRect(),img=editor.value
  if(!img?.naturalWidth)return
  drag={id:e.pointerId,clientX:e.clientX,clientY:e.clientY,start:{x:draft.value.x,y:draft.value.y},overflow:cropOverflow(r.width,r.height,img.naturalWidth,img.naturalHeight)}
  frame.setPointerCapture(e.pointerId)
}
function pointerMove(e){if(drag?.id===e.pointerId)draft.value={...draft.value,...moveCrop(drag.start,drag.overflow,e.clientX-drag.clientX,e.clientY-drag.clientY)}}
function pointerEnd(e){if(drag?.id===e.pointerId)drag=null}
function arrow(e){const deltas={ArrowLeft:[-8,0],ArrowRight:[8,0],ArrowUp:[0,-8],ArrowDown:[0,8]};if(!deltas[e.key]||saving.value)return;e.preventDefault();const r=e.currentTarget.getBoundingClientRect(),img=editor.value;if(img?.naturalWidth)draft.value={...draft.value,...moveCrop(draft.value,cropOverflow(r.width,r.height,img.naturalWidth,img.naturalHeight),...deltas[e.key])}}
</script>
<template>
  <div class="artist-header" :class="{'mode-avatar':avatar}">
    <div v-if="avatar" class="avatar-background" :style="bgStyle"/>
    <div ref="hero" class="artist-hero">
      <template v-if="!avatar">
        <div class="hero-bg" :style="bgStyle"/>
        <button class="hero-photo" type="button" :aria-label="'查看 '+artist.name+' 全图'" @click="full=true"><img class="hero-image" :src="photo" :alt="artist.name" :style="{objectPosition:cropPosition(settings)}" draggable="false" @error="$emit('photo-error')"></button>
        <div class="hero-shade"/>
      </template>
      <button v-else class="avatar-photo" type="button" :disabled="!photo&&!background" :aria-label="'查看 '+artist.name+' 全图'" @click="full=true"><img v-if="photo||background" :src="photo||background" :alt="artist.name" draggable="false" @error="$emit('photo-error')"><UserCircle v-else :size="96" :stroke-width="1"/></button>
    </div>
    <div class="photo-tools">
      <div v-if="canBanner" class="mode-switch" role="group" aria-label="艺术家展示模式"><button type="button" :aria-pressed="!avatar" :disabled="saving||busy" @click="setMode('banner')"><Image class="ic"/>Banner</button><button type="button" :aria-pressed="avatar" :disabled="saving||busy" @click="setMode('avatar')"><UserCircle class="ic"/>Avatar</button></div>
      <UiActionMenu :items="menuItems" :disabled="busy||saving" label="头像操作" @select="selectMenu"/>
    </div>
    <slot/>
  </div>
  <UiImageOverlay v-model="full" :src="photo||background" :alt="artist.name"/>
  <UiDialog v-model="opened" :title="editorType==='crop'?'调整构图':'背景模糊'" :busy="saving" dialog-class="artist-presentation-dialog">
    <template v-if="editorType==='crop'">
      <div class="crop-frame" tabindex="0" aria-label="拖动图片或使用方向键调整构图" :style="{aspectRatio:ratio,maxWidth:`${ratio*52}dvh`}" @pointerdown="pointerDown" @pointermove="pointerMove" @pointerup="pointerEnd" @pointercancel="pointerEnd" @lostpointercapture="pointerEnd" @keydown="arrow"><img ref="editor" :src="photo" :alt="artist.name" :style="{objectPosition:cropPosition(draft)}" draggable="false"></div>
      <div class="crop-sliders"><label>水平 <input v-model.number="draft.x" type="range" min="0" max="100" step="0.1" :disabled="saving"></label><label>垂直 <input v-model.number="draft.y" type="range" min="0" max="100" step="0.1" :disabled="saving"></label></div>
    </template>
    <template v-else><div class="blur-preview"><div class="avatar-background" :style="draftBg"/><img v-if="photo||background" :src="photo||background" :alt="artist.name"><b>{{artist.name}}</b></div><label class="blur-label">模糊强度 {{Math.round(draft.blur)}}<input v-model.number="draft.blur" type="range" min="0" max="64" step="1" :disabled="saving"></label></template>
    <p v-if="saveError" class="error-text">{{saveError}}</p>
    <template #footer><button type="button" class="btn" :disabled="saving" @click="reset">重置</button><button type="button" class="btn" :disabled="saving" @click="opened=false">取消</button><button type="button" class="btn primary" :disabled="saving" @click="save(draft,true)">保存</button></template>
  </UiDialog>
</template>
<style scoped>
/* The Avatar background includes the portrait and identity rows. In Banner mode,
   the two equal 1fr tracks reserve that same identity height inside the photo
   and below it, even when the name or controls wrap. */
.artist-header{--portrait-height:clamp(200px,26vw,265px);--identity-bottom:25px;position:relative;isolation:isolate;overflow:hidden;border-radius:8px;display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:var(--portrait-height) 1fr 19px 1fr}.artist-hero{position:relative;grid-column:1;grid-row:1/3;min-height:0;overflow:hidden;border:1px solid var(--line);border-radius:8px;background:#333f43;isolation:isolate}.artist-header:not(.mode-avatar) .hero-photo{position:absolute;inset:0}.hero-bg,.avatar-background{position:absolute;inset:-70px;background-image:linear-gradient(115deg,#27363f,#85786b 54%,#374b50);background-size:cover;background-position:center;filter:blur(var(--artist-blur,36px)) brightness(.62);transform:scale(1.09);z-index:-1;pointer-events:none}.hero-photo{width:100%;height:100%;display:block;border:0;padding:0;background:transparent;cursor:zoom-in}.hero-image{width:100%;height:100%;object-fit:cover;display:block}.hero-shade{position:absolute;inset:0;pointer-events:none;background:linear-gradient(90deg,#0002,transparent 22%,transparent 78%,#0002),linear-gradient(0deg,#15181c66,transparent 25%)}
/* Use the Lyrics glass palette, with a little extra surface tint for photo contrast. */
.artist-header{--artist-glass-bg:color-mix(in srgb,var(--media-glass-bg) 55%,var(--surface));--artist-glass-hover:color-mix(in srgb,var(--artist-glass-bg) 70%,var(--surface));--artist-glass-active:color-mix(in srgb,var(--artist-glass-bg) 68%,var(--accent))}
.photo-tools{position:absolute;right:12px;top:12px;display:flex;gap:6px;z-index:2;align-items:center}
.photo-tools :deep(.action-menu-anchor>.icon-btn),.mode-switch,.mode-avatar :deep(.identity-actions .btn){background:var(--artist-glass-bg);color:var(--text);border:1px solid var(--media-glass-border);-webkit-backdrop-filter:var(--media-glass-filter);backdrop-filter:var(--media-glass-filter);box-shadow:none}
.photo-tools :deep(.action-menu-anchor>.icon-btn),.mode-switch{font-size:11px;min-height:30px;height:30px;padding:5px 9px}
.photo-tools :deep(.action-menu-anchor>.icon-btn){width:32px;padding:5px}
.mode-switch{display:flex;border-radius:7px;padding:2px;gap:2px}
.mode-switch button{display:flex;align-items:center;gap:4px;padding:3px 7px;border:0;border-radius:4px;background:transparent;color:var(--text);font:inherit;cursor:pointer}
.mode-switch button:not(:disabled):hover,.photo-tools :deep(.action-menu-anchor>.icon-btn:not(:disabled):hover),.mode-avatar :deep(.identity-actions .btn:not(:disabled):hover){background:var(--artist-glass-hover);color:var(--text)}
.mode-switch button[aria-pressed=true],.mode-switch button[aria-pressed=true]:hover,.photo-tools :deep(.action-menu-anchor>.icon-btn.active),.photo-tools :deep(.action-menu-anchor>.icon-btn.active:hover){background:var(--artist-glass-active);color:var(--text);border-color:var(--accent)}
.mode-avatar :deep(.identity-actions .btn.primary),.mode-avatar :deep(.identity-actions .btn[aria-pressed=true]){background:var(--artist-glass-bg);color:var(--text);border-color:var(--media-glass-border)}
.mode-avatar :deep(.identity-actions .btn.primary .ic){color:currentColor}
.mode-avatar :deep(.identity-actions .btn.primary:not(:disabled):hover),.mode-avatar :deep(.identity-actions .btn[aria-pressed=true]:not(:disabled):hover){background:var(--artist-glass-hover);color:var(--text);border-color:var(--media-glass-border)}
.mode-switch button[aria-pressed=true]{box-shadow:inset 0 0 0 1px var(--accent)}.mode-switch button:disabled{cursor:default}.mode-switch .ic{width:13px;height:13px}
.artist-header :deep(.identity){grid-column:1;grid-row:4;flex-direction:column;align-items:stretch;gap:16px;margin:0;padding:0 20px var(--identity-bottom)}.artist-header :deep(.identity-actions){flex:auto;justify-content:flex-end}.artist-header.mode-avatar{grid-template-rows:var(--portrait-height) auto;background:#333f43;color:white}.mode-avatar .artist-hero{grid-row:1;border-color:transparent;background:transparent;display:grid;place-items:center;isolation:auto}.avatar-photo{width:clamp(128px,17vw,180px);aspect-ratio:1;border:0;border-radius:50%;overflow:hidden;background:#ffffff20;color:white;display:grid;place-items:center;padding:0;cursor:zoom-in;box-shadow:0 8px 28px #0003;margin-top:18px}.avatar-photo img{width:100%;height:100%;object-fit:cover}.mode-avatar :deep(.identity){grid-row:2;text-align:center}.mode-avatar :deep(.identity .summary){justify-content:center;color:#ffffffb9}.mode-avatar :deep(.identity .eyebrow){color:#ffffffb9}.mode-avatar :deep(.identity-actions){justify-content:center}
.crop-frame{width:100%;margin-inline:auto;overflow:hidden;border-radius:7px;cursor:grab;touch-action:none;background:var(--surface2)}.crop-frame:active{cursor:grabbing}.crop-frame img{display:block;width:100%;height:100%;object-fit:cover;pointer-events:none;user-select:none}.crop-sliders{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}.crop-sliders input,.blur-label input{width:100%;accent-color:var(--accent)}.blur-preview{position:relative;isolation:isolate;overflow:hidden;background:#333f43;border-radius:8px;min-height:190px;display:grid;justify-items:center;align-content:center;gap:12px;color:white;padding:20px}.blur-preview img{width:104px;height:104px;object-fit:cover;border-radius:50%}.blur-label{margin-top:12px}
@container(max-width:610px){.artist-header{--portrait-height:210px;--identity-bottom:20px}.photo-tools{top:8px;right:8px;gap:4px}.mode-switch button{padding:3px 5px}.mode-switch .ic{display:none}.mode-avatar .artist-hero{padding-top:35px}.artist-header :deep(.identity){padding-inline:10px}.artist-header :deep(.identity h1){font-size:clamp(30px,8vw,39px)}}
@media(max-width:740px){.artist-header.mode-avatar :deep(.identity-actions){justify-content:center!important}}
</style>
<style>
.ui-dialog.artist-presentation-dialog{width:min(760px,calc(100vw - 24px))}
</style>
