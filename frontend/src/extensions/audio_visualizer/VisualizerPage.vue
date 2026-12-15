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
let anchor={position:0,at:0,running:false},raf=null,resizeObserver=null,themeObserver=null,paintAt=0,geometry=null
function stop(){if(raf!==null)cancelAnimationFrame(raf);raf=null}
function resize(){
 const element=canvas.value;if(!element||!visible.value)return
 const {width,height}=element.getBoundingClientRect();if(!width||!height)return
 const ratio=Math.min(window.devicePixelRatio||1,2),style=getComputedStyle(element)
 element.width=Math.round(width*ratio);element.height=Math.round(height*ratio)
 const ctx=element.getContext('2d');if(!ctx)return
 ctx.setTransform(ratio,0,0,ratio,0,0)
 geometry={ctx,width,height,palette:{muted:style.getPropertyValue('--muted').trim(),line:style.getPropertyValue('--line2').trim(),high:style.getPropertyValue('--spectrum-high').trim(),low:style.getPropertyValue('--spectrum-low').trim(),tip:style.getPropertyValue('--spectrum-tip').trim()}}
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
 if(now-paintAt>=1000/30){paint(now);paintAt=now}
 // A stalled or disconnected clock freezes until the next actual position.
 if(now-anchor.at<500)raf=requestAnimationFrame(animate)
 else paint(now)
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
.view.visualizer-page{max-width:1240px;--spectrum-high:#75d9ea;--spectrum-low:#28769e;--spectrum-tip:#a4e9f4;min-width:0}
:global(html[data-theme="light"] .visualizer-page){--spectrum-high:#36afc8;--spectrum-low:#216e99;--spectrum-tip:#7bd0df}
.visualizer-head{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:26px}
.visualizer-head h1{font-size:36px;line-height:1.15;margin:8px 0 0}.source-note{padding-bottom:4px;font-size:13px}
.visualizer-track{display:flex;align-items:center;gap:16px;margin-bottom:24px;min-width:0}.visualizer-art{width:64px;height:64px;border-radius:9px;flex:none;object-fit:cover}
.visualizer-title{min-width:0;flex:1;display:flex;flex-direction:column;gap:6px}.visualizer-title strong{font-size:17px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.visualizer-title span{font-size:13px}
.visualizer-status{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:13px;flex:none}.visualizer-status i{width:8px;height:8px;border-radius:50%;background:var(--dim)}.visualizer-status.running i{background:var(--green)}
.visualizer-chart{position:relative;overflow:hidden;border:1px solid var(--line2);border-radius:14px;background:color-mix(in srgb,var(--bg) 90%,var(--surface2));padding:16px 12px 8px}
.visualizer-chart canvas{display:block;width:100%;height:clamp(240px,50vh,480px)}
.visualizer-overlay{position:absolute;inset:20px 40px 50px;display:flex;flex-direction:column;gap:10px;align-items:center;justify-content:center;text-align:center;color:var(--muted);pointer-events:none}.visualizer-overlay p{max-width:95%;margin:0;overflow-wrap:anywhere}.visualizer-overlay button{pointer-events:auto}
.visualizer-foot{display:flex;justify-content:space-between;gap:10px;font-size:12px;margin-top:12px}
@media(max-width:600px){.visualizer-head{margin-bottom:20px}.visualizer-head h1{font-size:29px}.source-note{font-size:11px}.visualizer-art{width:48px;height:48px}.visualizer-track{gap:10px;margin-bottom:16px}.visualizer-title strong{font-size:15px}.visualizer-chart{padding:8px 4px 4px}.visualizer-chart canvas{height:clamp(220px,43vh,390px)}.visualizer-status{font-size:11px}}
</style>
