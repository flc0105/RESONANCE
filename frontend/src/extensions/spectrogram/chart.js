import {time} from '../../shared/format/media.js'

const TIME_STEPS=[.000001,.000002,.000005,.00001,.00002,.00005,.0001,.0002,.0005,.001,.002,.005,.01,.02,.05,.1,.2,.5,1,2,5,10,20,30,60,120,300,600,1200]
const FREQ_STEPS=[1,2,5,10,20,50,100,200,500,1000,2000,5000,10000,20000,50000,100000,200000,500000]
const stepFor=(steps,ideal)=>steps.find(step=>step>=ideal)||steps.at(-1)

function ticks(end,step,pixels,minGap,format){
  const values=[0]
  for(let i=1;i*step<end;i++){
    if((end-i*step)/end*pixels>=minGap)values.push(i*step)
  }
  values.push(end)
  return values.map(value=>({value,position:value/end*pixels,label:format(value)}))
}
function timeLabel(value,step){
  if(step>=1)return time(value)
  const decimals=Math.max(1,Math.ceil(-Math.log10(step)))
  const scale=10**decimals,units=Math.round(value*scale)
  return `${time(units/scale)}.${String(units%scale).padStart(decimals,'0')}`
}

const CHART_FONT='system-ui, -apple-system, BlinkMacSystemFont, sans-serif'

// Use the same browser font as the SVG, including platform-specific glyph widths.
export function createChartTextMeasurer(){
  const context=document.createElement('canvas').getContext('2d')
  return (label,size)=>{
    context.font=`${size}px ${CHART_FONT}`
    const metrics=context.measureText(label)
    return Math.max(metrics.width,metrics.actualBoundingBoxLeft+metrics.actualBoundingBoxRight)
  }
}
function frequencyLabel(value,nyquist){
  // Spek-style whole-kHz endpoint for normal music rates; its position remains exact.
  const khz=value===nyquist&&nyquist>=20000?Math.round(value/1000):Number((value/1000).toFixed(4))
  return `${khz} kHz`
}

// Layout is in CSS pixels, not baked into the source image. Resizing never re-runs FFT.
export function chartLayout(facts,availableWidth,zoomed,measureText,availableHeight=Infinity){
  const fitWidth=Math.max(240,Math.floor(availableWidth))
  const compact=!zoomed&&fitWidth<540,top=compact?65:48,bottom=36,fontSize=compact?11:12
  const nyquist=facts.rate/2,barWidth=12,barGap=12,padding=8
  const labelWidth=label=>Math.ceil(measureText(label,fontSize))
  const levelLabel=v=>`${-v} dB`
  const freqLabel=v=>frequencyLabel(v,nyquist)
  // Include possible fractional low-rate labels, not just the rounded Nyquist label.
  const frequencySamples=[freqLabel(0),freqLabel(nyquist)]
  for(const step of FREQ_STEPS){
    if(step>=nyquist)break
    if(step<nyquist/12)continue
    for(let i=1;i*step<nyquist;i++)frequencySamples.push(freqLabel(i*step))
  }
  const left=Math.max(48,Math.max(...frequencySamples.map(labelWidth))+9+padding)
  const right=barGap+barWidth+7+Math.max(labelWidth(levelLabel(0)),labelWidth(levelLabel(-facts.minDb)))+padding
  const width=zoomed?facts.width+left+right:fitWidth
  const plotWidth=width-left-right
  const plotHeight=zoomed?facts.height:Math.max(180,Math.min(Math.max(260,Math.round(plotWidth*.62)),availableHeight-top-bottom))
  const height=top+plotHeight+bottom
  const freqStep=stepFor(FREQ_STEPS,nyquist/Math.max(1,Math.min(12,Math.floor(plotHeight/28))))
  let timeStep=stepFor(TIME_STEPS,facts.duration/Math.max(1,Math.floor(plotWidth/60)))
  const timeGap=Math.max(43,labelWidth(timeLabel(0,timeStep))+10,labelWidth(timeLabel(facts.duration,timeStep))+10)
  timeStep=stepFor(TIME_STEPS,facts.duration/Math.max(1,Math.floor(plotWidth/Math.max(60,timeGap))))
  const dbStep=plotHeight>=260?10:20
  return {width,height,left,top,plotWidth,plotHeight,fontSize,fontFamily:CHART_FONT,barX:left+plotWidth+barGap,barWidth,
    frequencies:ticks(nyquist,freqStep,plotHeight,18,freqLabel),
    times:ticks(facts.duration,timeStep,plotWidth,timeGap,v=>timeLabel(v,timeStep)),
    levels:ticks(-facts.minDb,dbStep,plotHeight,18,levelLabel)}
}

// Export the same SVG rulers and heatmap as a self-contained image, without external URLs.
export async function exportChart(svg,blob,facts,layout){
  const copy=svg.cloneNode(true)
  const embedded=await new Promise((resolve,reject)=>{
    const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(reader.error);reader.readAsDataURL(blob)
  })
  copy.querySelector('image').setAttribute('href',embedded)
  copy.setAttribute('xmlns','http://www.w3.org/2000/svg')
  const scale=Math.max(1,facts.width/layout.plotWidth,facts.height/layout.plotHeight)
  const width=Math.ceil(layout.width*scale),height=Math.ceil(layout.height*scale)
  copy.setAttribute('width',width);copy.setAttribute('height',height)
  const source=new Blob([new XMLSerializer().serializeToString(copy)],{type:'image/svg+xml;charset=utf-8'})
  const url=URL.createObjectURL(source)
  try{
    const img=new Image();img.src=url;await img.decode()
    const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height
    canvas.getContext('2d').drawImage(img,0,0,width,height)
    return await new Promise((resolve,reject)=>canvas.toBlob(value=>value?resolve(value):reject(new Error('无法保存 PNG')),'image/png'))
  }finally{URL.revokeObjectURL(url)}
}
