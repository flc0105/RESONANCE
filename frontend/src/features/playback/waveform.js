import {ref,shallowRef,watch,onScopeDispose} from 'vue'
import {api} from '../../core/http/api'

// Shared by every SeekBar; a track or style change invalidates the old response.
const key='resonance.seekBarStyle'
function savedStyle(){try{return localStorage.getItem(key)==='waveform'?'waveform':'default'}catch{return 'default'}}
export const seekBarStyle=ref(savedStyle())
watch(seekBarStyle,value=>{try{localStorage.setItem(key,value)}catch{}})
const waveform=shallowRef(null)
let requested=null, controller=null, consumers=0
function requestWaveform(id){
  if(id===requested)return
  requested=id
  controller?.abort()
  waveform.value=null
  if(!id)return
  const child=new AbortController();controller=child
  void (async()=>{
    // A previous track may still be undergoing the single server-side analysis.
    for(const delay of [0,500,1000,2000,4000,8000,16000,16000,16000]){
      if(delay)await new Promise(resolve=>setTimeout(resolve,delay))
      if(child.signal.aborted)return
      try{
        const {levels}=await api('/waveform/'+encodeURIComponent(id),'GET',undefined,child.signal)
        if(!child.signal.aborted&&Array.isArray(levels)&&levels.length&&levels.length<=512&&levels.every(v=>Number.isInteger(v)&&v>=0&&v<=255))waveform.value={id,levels}
        return
      }catch(e){if(child.signal.aborted||e.status!==503)return}
    }
  })()
}

export function useWaveform(wanted){
  consumers++
  watch(wanted,requestWaveform,{immediate:true})
  onScopeDispose(()=>{if(--consumers===0)requestWaveform(null)})
  return waveform
}

// Average energy over each display interval, including fractional boundary samples.
// Normalize to the strongest displayed interval, without boosting every quiet bar.
export function waveformPath(levels,bars,widthRatio=.40){
  const count=Math.min(bars,levels.length),step=1000/count,width=step*widthRatio
  if(!count)return ''
  const values=Array.from({length:count},(_,i)=>{
    const start=i*levels.length/count,end=(i+1)*levels.length/count
    let energy=0
    for(let j=Math.floor(start);j<Math.ceil(end);j++){
      const weight=Math.min(end,j+1)-Math.max(start,j)
      energy+=levels[j]**2*weight
    }
    return Math.sqrt(energy/(end-start))
  })
  const maximum=Math.max(...values)||1,rx=width/2
  return values.map((level,i)=>{
    const h=Math.max(1.5,level/maximum*30),x=i*step+(step-width)/2,y=(32-h)/2
    const ry=Math.min(1.25,h/2),r=x+width,b=y+h,f=n=>n.toFixed(2)
    return `M${f(x+rx)} ${f(y)}H${f(r-rx)}Q${f(r)} ${f(y)} ${f(r)} ${f(y+ry)}V${f(b-ry)}Q${f(r)} ${f(b)} ${f(r-rx)} ${f(b)}H${f(x+rx)}Q${f(x)} ${f(b)} ${f(x)} ${f(b-ry)}V${f(y+ry)}Q${f(x)} ${f(y)} ${f(x+rx)} ${f(y)}Z`
  }).join('')
}

// Compact timeline: real display pixels determine time resolution and stroke width.
export function compactWaveformPath(levels,pixelWidth){
  if(!Number.isFinite(pixelWidth)||pixelWidth<3||!levels.length)return ''
  const count=Math.min(levels.length,Math.floor(pixelWidth/3))
  return waveformPath(levels,count,Math.min(.40,1.15*count/pixelWidth))
}
