// The page owns a single matrix and request; nothing is retained on exit.
export function decodeSpectrum(value,trackId){
 const {bandEdges,frameInterval,frameStart,frameCount,duration,minDb,frames}=value||{}
 if(value?.trackId!==trackId||!Array.isArray(bandEdges)||bandEdges.length!==33||
    bandEdges[0]!==50||bandEdges.at(-1)!==16000||bandEdges.some((v,i)=>!Number.isFinite(v)||(i>0&&v<=bandEdges[i-1]))||
    frameInterval!==.05||frameStart!==0||minDb!==-80||!Number.isInteger(frameCount)||frameCount<1||frameCount>18000||
    !Number.isFinite(duration)||duration<=0||duration>900||Math.abs(frameCount-duration/frameInterval)>1.000001||
    typeof frames!=='string'||frames.length!==Math.ceil(frameCount*32/3)*4)throw Error('频谱数据无效')
 const bytes=Uint8Array.from(atob(frames),v=>v.charCodeAt(0))
 if(bytes.length!==frameCount*32)throw Error('频谱数据不完整')
 return {bandEdges,frameInterval,frameStart,frameCount,duration,minDb,bytes}
}

export function createSpectrumRequest(read,accept){
 let active=null
 function clear(){active?.abort();active=null;accept({data:null,loading:false,error:''})}
 async function load(trackId){
  clear();if(!trackId)return
  const request=new AbortController();active=request
  accept({data:null,loading:true,error:''})
  try{
   const value=await read(trackId,request.signal)
   if(active===request&&!request.signal.aborted)accept({data:decodeSpectrum(value,trackId),loading:false,error:''})
  }catch(e){if(active===request&&!request.signal.aborted)accept({data:null,loading:false,error:e.message||'频谱分析失败'})}
  finally{if(active===request)active=null}
 }
 return {load,clear}
}

// Read the existing playback clock, interpolating for at most one short update
// interval. No additional clock/position requests are made by the extension.
export function observedPosition(anchor,now){
 return Math.max(0,anchor.position)+(anchor.running?Math.max(0,Math.min(.5,(now-anchor.at)/1000)):0)
}
export function bandValue(data,position,band){
 if(!data||!Number.isFinite(position)||position<0||position>=data.duration)return 0
 const frame=Math.min(data.frameCount-1,Math.max(0,(position-data.frameStart)/data.frameInterval))
 const a=Math.floor(frame),b=Math.min(data.frameCount-1,a+1),fraction=frame-a
 return (data.bytes[a*32+band]*(1-fraction)+data.bytes[b*32+band]*fraction)/255
}

export function drawSpectrum(ctx,width,height,data,position,palette){
 ctx.clearRect(0,0,width,height)
 const left=2,right=2,top=Math.max(18,Math.min(30,height*.09)),bottom=height-27,plotWidth=Math.max(1,width-left-right),plotHeight=Math.max(1,bottom-top)
 const step=plotWidth/32,barWidth=step*.76
 // Display -80 to -15 dBFS, with peak clipping
 // confined to the visual scale. The decoded matrix and silence are unchanged.
 const gradient=ctx.createLinearGradient(0,top,0,bottom)
 gradient.addColorStop(0,palette.high);gradient.addColorStop(.55,palette.mid);gradient.addColorStop(1,palette.low)
 for(let i=0;i<32;i++){
  const v=bandValue(data,position,i),h=Math.min(1,v*80/65)*plotHeight
  if(h<.5)continue
  const x=left+i*step+(step-barWidth)/2,y=bottom-h,r=Math.min(3,barWidth/2,h/2)
  ctx.fillStyle=gradient;ctx.beginPath()
  if(typeof ctx.roundRect==='function')ctx.roundRect(x,y,barWidth,h,[r,r,Math.min(1,r),Math.min(1,r)])
  else ctx.rect(x,y,barWidth,h)
  ctx.fill();ctx.fillStyle=palette.tip
  const inset=Math.min(1.5,barWidth/4)
  ctx.fillRect(x+inset,y,Math.max(0,barWidth-2*inset),Math.min(1.5,h))
 }
 // The canvas width is the actual space available, not the viewport width.
 // Keep every band on narrow screens and reduce only the number of labels.
 ctx.font='11px system-ui, sans-serif';ctx.fillStyle=palette.muted;ctx.textBaseline='top'
 const labels=width<280?[50,1000,16000]:width<520?[50,200,1000,5000,16000]:[50,100,200,500,1000,2000,5000,10000,16000]
 for(const hz of labels){
  const x=left+Math.log(hz/50)/Math.log(16000/50)*plotWidth
  ctx.textAlign=hz===50?'left':hz===16000?'right':'center'
  ctx.fillText(hz<1000?String(hz)+(hz===50?' Hz':''):String(hz/1000)+(hz===1000?' kHz':'k'),x,bottom+10)
 }
}
