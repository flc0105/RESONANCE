<script setup>
import {ref,computed,onMounted,onBeforeUnmount,useId} from 'vue'
import {dispatch} from '../dispatch.js'
import {ID} from './index.js'
import UiSelect from '../../shared/ui/UiSelect.vue'
import {chartLayout,createChartTextMeasurer,exportChart} from './chart.js'
const props=defineProps({context:{type:Object,required:true}})
const result=ref(null),channel=ref(0),busy=ref(false),error=ref(''),image=ref(''),zoomed=ref(false)
const content=ref(null),chart=ref(null),availableWidth=ref(1100),availableHeight=ref(650),saving=ref(false),exportError=ref('')
const gradientId=useId(),measureText=createChartTextMeasurer()
let controller,observer,pngBlob
function releaseImage(){if(image.value)URL.revokeObjectURL(image.value);image.value='';pngBlob=null}
async function load(){
  if(busy.value)return
  const request=new AbortController();controller=request;busy.value=true;error.value='';exportError.value='';releaseImage()
  try{
    const data=await dispatch(ID,'spectrogram.read',{trackId:props.context.trackId,channel:channel.value},request.signal)
    if(request.signal.aborted)return
    const bytes=Uint8Array.from(atob(data.png),c=>c.charCodeAt(0))
    pngBlob=new Blob([bytes],{type:'image/png'})
    image.value=URL.createObjectURL(pngBlob)
    const {png,...facts}=data;result.value=facts
  }catch(e){if(!request.signal.aborted)error.value=e.message||'时频谱分析失败'}
  finally{if(!request.signal.aborted)busy.value=false}
}
function choose(value){if(busy.value||saving.value||value===channel.value)return;channel.value=value;load()}
function channelLabel(i,n){return n===2?(i===0?'Left (L)':'Right (R)'):n===1?'Mono':`Channel ${i+1}`}
const channelOptions=computed(()=>Array.from({length:result.value?.channels||0},(_,i)=>({value:i,label:channelLabel(i,result.value.channels)})))
const layout=computed(()=>result.value?chartLayout(result.value,availableWidth.value,zoomed.value,measureText,availableHeight.value):null)
async function save(){
  if(saving.value||!chart.value||!pngBlob)return
  saving.value=true;exportError.value=''
  const request=controller,filename=result.value.name.replace(/\.flac$/i,'')+`-ch${channel.value+1}-spectrogram.png`
  try{
    const blob=await exportChart(chart.value,pngBlob,result.value,layout.value)
    if(request.signal.aborted)return
    const url=URL.createObjectURL(blob),link=document.createElement('a')
    link.href=url;link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
  }catch(e){if(!request.signal.aborted)exportError.value=e.message||'无法保存 PNG'}
  finally{saving.value=false}
}
function measureHeight(){availableHeight.value=Math.floor(window.innerHeight*.65)}
onMounted(()=>{
  measureHeight();window.addEventListener('resize',measureHeight)
  observer=new ResizeObserver(([entry])=>{availableWidth.value=entry.contentRect.width})
  observer.observe(content.value);return load()
})
onBeforeUnmount(()=>{observer?.disconnect();window.removeEventListener('resize',measureHeight);controller?.abort();releaseImage()})
</script>
<template>
  <div ref="content" class="spectrogram-content">
    <div class="spectrogram-toolbar">
      <strong class="spectrogram-name" :title="result?.name||context.track.rel">{{result?.name||context.track.rel?.split('/').at(-1)||context.track.title}}</strong>
      <div class="spectrogram-controls">
        <div v-if="result" class="spectrogram-channel"><span>声道</span><UiSelect compact aria-label="声道" :model-value="channel" :options="channelOptions" :disabled="busy||saving" @update:model-value="choose"/></div>
        <button v-if="image" class="btn" type="button" :aria-pressed="zoomed" :disabled="saving" @click="zoomed=!zoomed">{{zoomed?'适应窗口':'原始大小'}}</button>
        <button v-if="image" class="btn" type="button" :disabled="saving" @click="save">保存 PNG</button>
      </div>
    </div>
    <div v-if="busy" class="spectrogram-placeholder muted" role="status">正在分析原始音频…</div>
    <div v-else-if="error" class="spectrogram-placeholder" role="alert"><p class="error-text">{{error}}</p><button class="btn" type="button" @click="load">重试</button></div>
    <div v-else-if="image" class="spectrogram-viewport" :class="{zoomed}">
      <svg ref="chart" class="spectrogram-image" xmlns="http://www.w3.org/2000/svg" :width="layout.width" :height="layout.height" :viewBox="`0 0 ${layout.width} ${layout.height}`" role="img" aria-label="整曲时频谱：横轴时间，纵轴频率，颜色表示 dBFS" :font-family="layout.fontFamily" :font-size="layout.fontSize" fill="#e8e8e8">
        <defs><linearGradient :id="gradientId" x1="0" y1="1" x2="0" y2="0"><stop v-for="(color,i) in result.palette" :key="i" :offset="i/(result.palette.length-1)" :stop-color="color"/></linearGradient></defs>
        <rect width="100%" height="100%" fill="#000"/>
        <text :x="layout.left" y="15" font-size="12">FLAC · {{result.rate}} Hz · {{result.bits}} bit</text>
        <text :x="layout.left" y="32" font-size="12">Channel {{result.channel+1}} / {{result.channels}} · FFT {{result.fft}}</text>
        <text :x="layout.barX" :y="layout.top-15" font-size="11">dBFS</text>
        <image :href="image" :x="layout.left" :y="layout.top" :width="layout.plotWidth" :height="layout.plotHeight" preserveAspectRatio="none"/>
        <rect :x="layout.left" :y="layout.top" :width="layout.plotWidth" :height="layout.plotHeight" fill="none" stroke="#c5c5c5" stroke-width="1"/>
        <g v-for="tick in layout.frequencies" :key="tick.value" :transform="`translate(${layout.left},${layout.top+layout.plotHeight-tick.position})`">
          <path d="M-5 0H0" stroke="#bdbdbd"/><text x="-9" y="0" dy=".34em" text-anchor="end">{{tick.label}}</text>
        </g>
        <g v-for="tick in layout.times" :key="tick.value" :transform="`translate(${layout.left+tick.position},${layout.top+layout.plotHeight})`">
          <path d="M0 0V5" stroke="#bdbdbd"/><text y="22" text-anchor="middle">{{tick.label}}</text>
        </g>
        <rect :x="layout.barX" :y="layout.top" :width="layout.barWidth" :height="layout.plotHeight" :fill="`url(#${gradientId})`" stroke="#777" stroke-width=".5"/>
        <g v-for="tick in layout.levels" :key="tick.value" :transform="`translate(${layout.barX+layout.barWidth},${layout.top+tick.position})`">
          <path d="M0 0H4" stroke="#bdbdbd"/><text x="7" y="0" dy=".34em">{{tick.label}}</text>
        </g>
      </svg>
    </div>
    <p v-if="exportError" class="error-text small" role="alert">{{exportError}}</p>
    <p class="muted small spectrogram-note">原始采样率 · Hann 2048 · 0 至 −120 dBFS</p>
  </div>
</template>
<style scoped>
:global(.ui-dialog.spectrogram-dialog){width:min(1240px,calc(100vw - 24px))}
.spectrogram-content{display:grid;gap:10px;min-width:0}
.spectrogram-toolbar,.spectrogram-controls{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.spectrogram-name{flex:1;min-width:min(240px,100%);overflow-wrap:anywhere;font-size:13px}
.spectrogram-controls{margin-left:auto;justify-content:flex-end}
.spectrogram-controls .spectrogram-channel{display:flex;align-items:center;gap:6px;white-space:nowrap}
.spectrogram-channel .ui-select{min-width:112px}
.spectrogram-viewport{min-width:0;overflow:auto;overscroll-behavior:contain;border-radius:5px;max-height:65vh}
.spectrogram-image{display:block;max-width:none;background:#000;font-variant-numeric:tabular-nums}
.spectrogram-placeholder{display:grid;place-content:center;justify-items:center;gap:10px;min-height:180px;text-align:center}
.spectrogram-note{margin:0}
</style>
