<script setup>
import {ref,shallowRef,computed,watch,onMounted,onBeforeUnmount} from 'vue'
import {ID} from './index.js'
import {dispatch} from '../dispatch.js'
import {usePlayer} from '../../features/playback/player.js'
import Cover from '../../features/library/components/Cover.vue'
import {quality} from '../../shared/format/media.js'
import {createSpectrumRequest,observedPosition,drawSpectrum} from './spectrum.js'

const player=usePlayer(),canvas=ref(null),visible=ref(false),observation=shallowRef({data:null,loading:false,error:''})
const current=computed(()=>player.current),trackId=computed(()=>current.value?.id||null)
const running=computed(()=>player.lifecycle==='ready'&&player.playing&&!player.loading)
const status=computed(()=>!current.value?'Idle':player.switchingTarget?'Switching':player.loading?'Buffering':player.playing?'Playing':player.error?'Unavailable':'Paused')
const request=createSpectrumRequest((id,signal)=>dispatch(ID,'spectrum.read',{trackId:id},signal),value=>{observation.value=value;render()})
const frameInterval=1000/60
let anchor={position:0,at:0,running:false},raf=null,resizeObserver=null,themeObserver=null,paintAt=0,geometry=null
function stop(){if(raf!==null)cancelAnimationFrame(raf);raf=null}
function resize(){
 const element=canvas.value;if(!element||!visible.value)return
 const {width,height}=element.getBoundingClientRect();if(!width||!height)return
 const ratio=Math.min(window.devicePixelRatio||1,2),style=getComputedStyle(element)
 element.width=Math.round(width*ratio);element.height=Math.round(height*ratio)
 const ctx=element.getContext('2d');if(!ctx)return
 ctx.setTransform(ratio,0,0,ratio,0,0)
 geometry={ctx,width,height,palette:{muted:style.getPropertyValue('--spectrum-muted').trim(),high:style.getPropertyValue('--spectrum-high').trim(),mid:style.getPropertyValue('--spectrum-mid').trim(),low:style.getPropertyValue('--spectrum-low').trim(),tip:style.getPropertyValue('--spectrum-tip').trim()}}
 render()
}
function paint(now){
 if(!visible.value||!geometry)return
 const {ctx,width,height,palette}=geometry
 drawSpectrum(ctx,width,height,observation.value.data,observedPosition(anchor,now),palette)
}
function animate(now){
 raf=null
 if(!visible.value||!running.value||!observation.value.data)return
 // A stalled or disconnected clock freezes until the next actual position.
 if(now-anchor.at>=500){paint(now);return}
 // Keep the frame deadline aligned across display refresh rates and timestamp rounding.
 if(now-paintAt>=frameInterval-.5){
  paint(now);paintAt+=Math.max(1,Math.floor((now-paintAt+.5)/frameInterval))*frameInterval
 }
 raf=requestAnimationFrame(animate)
}
function render(){
 stop();if(!visible.value)return
 paint(performance.now());paintAt=performance.now()
 if(running.value&&observation.value.data&&paintAt-anchor.at<500)raf=requestAnimationFrame(animate)
}
function load(){if(visible.value)void request.load(trackId.value)}
function visibility(){visible.value=!document.hidden;if(visible.value)resize()}
watch([visible,trackId],([shown,id])=>{if(shown&&id)void request.load(id);else request.clear()},{flush:'sync'})
watch([()=>player.position,running,()=>player.playbackTarget,trackId],([position,active])=>{
 anchor={position:Number.isFinite(position)?position:0,at:performance.now(),running:active};render()
},{immediate:true,flush:'sync'})
onMounted(()=>{
 resizeObserver=new ResizeObserver(resize);resizeObserver.observe(canvas.value)
 themeObserver=new MutationObserver(resize);themeObserver.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']})
 document.addEventListener('visibilitychange',visibility);visibility()
})
onBeforeUnmount(()=>{
 visible.value=false;request.clear();stop();resizeObserver?.disconnect();themeObserver?.disconnect()
 document.removeEventListener('visibilitychange',visibility);geometry=null
})
</script>
<template>
 <section class="view runtime-view visualizer-page">
  <header class="visualizer-head">
   <div><div class="eyebrow">AUDIO VISUALIZER</div><h1>Spectrum</h1></div>
   <span class="muted source-note">Source audio · synchronized</span>
  </header>
  <div class="visualizer-track">
   <Cover class="visualizer-art" :cover="current?.cover"/>
   <div class="visualizer-title"><strong>{{current?.title||'尚未选择曲目'}}</strong><span class="muted">{{current?quality(current):'选择曲目开始播放'}}<template v-if="current?.channels"> · {{current.channels}} ch</template></span></div>
   <span class="visualizer-status" :class="{running}"><i/>{{status}}</span>
  </div>
  <div class="visualizer-chart">
   <div class="visualizer-scale">−80 to −15 dBFS</div>
   <canvas ref="canvas" role="img" aria-label="当前曲目的32频段源音频频谱"/>
   <div v-if="observation.loading||observation.error||!current" class="visualizer-overlay" role="status">
    <span v-if="observation.loading">正在分析音频…</span>
    <template v-else-if="observation.error"><p>{{observation.error}}</p><button class="btn" @click="load">重试</button></template>
    <span v-else>播放曲目后显示频谱</span>
   </div>
  </div>
  <div class="visualizer-foot muted"><span>32 bands · 50 Hz–16 kHz</span><span v-if="current">{{player.playbackTarget==='native'?'Native':'Browser'}}</span></div>
 </section>
</template>
<style scoped>
.view.visualizer-page{max-width:1240px;width:100%;min-width:0;container-type:inline-size}
.visualizer-head{display:flex;align-items:flex-end;justify-content:space-between;gap:8px 20px;flex-wrap:wrap;margin-bottom:24px}
.visualizer-head h1{font-size:clamp(25px,4cqw,36px);line-height:1.15;margin:6px 0 0}.source-note{font-size:13px;min-width:0;overflow-wrap:anywhere}
.visualizer-track{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:6px 14px;margin-bottom:20px;min-width:0}.visualizer-art{width:56px;height:56px;aspect-ratio:1;border-radius:9px;object-fit:cover}
.visualizer-title{min-width:0;display:flex;flex-direction:column;gap:4px}.visualizer-title strong{font-size:17px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.visualizer-title span{font-size:13px;overflow-wrap:anywhere}
.visualizer-status{display:flex;align-items:center;gap:6px;color:var(--muted);font-size:13px;white-space:nowrap}.visualizer-status i{width:7px;height:7px;flex:none;border-radius:50%;background:var(--dim)}.visualizer-status.running i{background:var(--green)}
/* Local dark stage uses the existing light/dark theme accent colors as gradient endpoints. */
.visualizer-chart{--spectrum-high:#c1abef;--spectrum-mid:#a17bdb;--spectrum-low:#7152a8;--spectrum-tip:#eee5ff;--spectrum-muted:#bcb3ce;position:relative;min-width:0;overflow:hidden;border-radius:16px;background:radial-gradient(ellipse at 50% 108%,#3b2b53 0%,transparent 70%),linear-gradient(145deg,#231c2d,#16131d 65%,#211b2c);padding:12px clamp(10px,2.5cqw,28px) 10px;color:#e2d9ef}
.visualizer-scale{font-size:10px;line-height:16px;color:var(--spectrum-muted);text-align:right;font-variant-numeric:tabular-nums;letter-spacing:.03em}
.visualizer-chart canvas{display:block;min-width:0;width:100%;height:clamp(170px,min(36cqw,50svh),340px)}
.visualizer-overlay{position:absolute;inset:24px 14px 32px;display:flex;flex-direction:column;gap:10px;align-items:center;justify-content:center;text-align:center;color:var(--spectrum-muted);pointer-events:none}.visualizer-overlay p{max-width:100%;margin:0;overflow-wrap:anywhere}.visualizer-overlay button{pointer-events:auto}
.visualizer-foot{display:flex;justify-content:space-between;flex-wrap:wrap;gap:4px 12px;font-size:12px;margin-top:10px;overflow-wrap:anywhere}
@container (max-width:520px){
 .visualizer-head{align-items:flex-start;flex-direction:column;margin-bottom:16px;gap:5px}.source-note{font-size:12px}
 .visualizer-track{grid-template-columns:auto minmax(0,1fr);gap:3px 10px;margin-bottom:14px}.visualizer-art{width:46px;height:46px;grid-row:span 2;align-self:center}.visualizer-title strong{font-size:15px}.visualizer-title span{font-size:12px}.visualizer-status{grid-column:2;font-size:11px;white-space:normal}
 .visualizer-chart{border-radius:12px;padding:8px 8px 6px}.visualizer-chart canvas{height:clamp(160px,min(60cqw,48svh),240px)}.visualizer-overlay{inset:20px 8px 28px;font-size:12px}.visualizer-foot{font-size:11px;margin-top:8px}
}
@media (max-height:650px){
 @container (max-width:520px){
  .visualizer-head{margin-bottom:10px}.visualizer-track{margin-bottom:9px}.visualizer-chart canvas{height:clamp(132px,min(60cqw,26svh),184px)}
 }
}
</style>
