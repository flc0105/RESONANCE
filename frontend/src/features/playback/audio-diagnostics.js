import {streamLabel,fileSize} from './stream-quality.js'

// Probe the default output preference without connecting the playback element.
const positive=value=>Number.isFinite(value)&&value>0?value:null
export async function probeOutput(env=globalThis){
 const Context=env.AudioContext||env.webkitAudioContext
 if(!Context)return null
 let context
 try{
  context=new Context()
  return {sampleRate:positive(context.sampleRate),maxChannels:positive(context.destination?.maxChannelCount),baseLatency:positive(context.baseLatency),outputLatency:positive(context.outputLatency)}
 }catch{return null}
 finally{if(context)try{await context.close()}catch{}}
}

// One browser-session cache, independent of the Signal Path view. Only the
// playback startup path may call prepare(); a cache hit never delays play().
export function createOutputDiagnostics(env=globalThis){
 let result=null,fresh=false,attempted=false,generation=0,pending=null
 function invalidate(){generation++;fresh=false}
 env.navigator?.mediaDevices?.addEventListener?.('devicechange',invalidate)
 function prepare(){
  if(fresh)return null
  if(!pending){
   const current=generation
   pending=probeOutput(env).then(value=>{
    if(current===generation){result=value;fresh=true;attempted=true}
   }).finally(()=>{pending=null})
  }
  return pending
 }
 return {get result(){return result},get attempted(){return attempted},get refreshPending(){return generation>0&&!fresh},prepare,invalidate}
}

// Presentation only. Resource mode and measured specs, rather than the
// requested quality profile or the backend's diagnostic reason, drive labels.
const knownNumber=value=>Number(value)>0&&Number.isFinite(Number(value))
const codec=s=>{const name=s?.codec?.toUpperCase()||'';return name==='UNKNOWN'?'':name}
const lossy=s=>['AAC','MP3','OGG','OPUS','VORBIS','WMA','MP2','AC3','EAC3'].includes(codec(s))
const join=parts=>parts.filter(Boolean).join(' · ')
const kbps=value=>knownNumber(value)?`${Math.round(value/1000)} kbps`:''
const khz=value=>knownNumber(value)?`${value/1000} kHz`:''
const size=s=>Number.isFinite(s?.size)&&s.size>=0?fileSize(s.size):''
export function describeSpec(s){
 if(!s)return '—'
 const name=codec(s),bits=knownNumber(s.bits),rate=knownNumber(s.rate)
 if(lossy(s))return [name,kbps(s.bitrate)].filter(Boolean).join(' ')
 if(bits&&rate&&name)return streamLabel({...s,codec:name})
 if(bits&&rate)return `${s.bits}/${s.rate/1000}`
 return [name,bits?`${s.bits} bit`:'',rate?khz(s.rate):''].filter(Boolean).join(' ')||'—'
}
export function describeStream(s){
 if(!s)return ''
 const channels=knownNumber(s.channels)?`${s.channels} ch`:''
 return lossy(s)?join([khz(s.rate),channels,size(s)]):join([size(s),channels,kbps(s.bitrate)])
}
const changed=(a,b)=>knownNumber(a)&&knownNumber(b)&&Number(a)!==Number(b)
function conversion(source,stream){
 const a=source||{},b=stream||{},format=codec(a)&&codec(b)&&codec(a)!==codec(b),rate=changed(a.rate,b.rate),bits=changed(a.bits,b.bits),channels=changed(a.channels,b.channels)
 if(codec(b)==='AAC')return {title:'AAC Encoding',detail:codec(a)==='AAC'&&changed(a.bitrate,b.bitrate)?`${Math.round(a.bitrate/1000)} → ${kbps(b.bitrate)}`:kbps(b.bitrate)}
 const detail=[]
 if(format)detail.push(`${codec(a)} → ${codec(b)}`)
 if(bits&&rate)detail.push(`${a.bits}/${a.rate/1000} → ${b.bits}/${b.rate/1000}`)
 else if(bits)detail.push(`${a.bits} → ${b.bits} bit`)
 else if(rate)detail.push(`${a.rate/1000} → ${khz(b.rate)}`)
 if(channels)detail.push(`${a.channels} → ${b.channels} ch`)
 // Use a specific label only when the other dimensions are known unchanged.
 const complete=codec(a)&&codec(b)&&['bits','rate','channels'].every(k=>knownNumber(a[k])&&knownNumber(b[k]))
 const count=[format,rate,bits,channels].filter(Boolean).length
 const title=complete&&count===1?(format?'Lossless Conversion':rate?'Resampling':bits&&b.bits<a.bits?'Bit Depth Reduction':'Audio Conversion'):'Audio Conversion'
 return {title,detail:join(detail)}
}
function localConversion(x){
 if(x.quality==='original')return false
 const a=x.source||{},b=x.stream||{}
 // Offline descriptors do not record the server's processing mode. Only
 // observed format/spec changes are evidence of conversion; equal specs are not.
 return Boolean((codec(a)&&codec(b)&&codec(a)!==codec(b))||['rate','bits','channels'].some(k=>changed(a[k],b[k])))
}
export function describeResource(x){
 const local=x.mode==='local',temporary=x.transport==='temporary'
 const converted=x.mode==='transcoded'||(local&&localConversion(x))
 const change=converted?conversion(x.source,x.stream):null
 const tone=converted?'conversion':local&&x.quality!=='original'?'neutral':'good'
 if(local||temporary)return {label:'LOCAL',title:local?'Offline Download':'Playback Cache',detail:change?join([change.title,change.detail]):'',tone}
 return {label:'SERVER',title:change?.title||'Direct Play',detail:join([change?.detail,'HTTP Range',x.cache_hit?'Cached':'']),tone}
}
export function describePreparation({isCurrent,offline,track,loading,preparation,resourceError}){
 const label=offline?'LOCAL':'SERVER'
 const result=(title,detail='',tone='neutral')=>({label,title,detail,tone})
 if(isCurrent&&resourceError){
  const {message,code}=resourceError
  if(track?.available===0||code==='resource_unavailable'||/本地音频缺失|本地曲目不存在|文件或目录不可访问|Track offline/i.test(message))return result('音源不可用','','error')
  if(/请安装 FFmpeg 和 FFprobe/.test(message))return result('转码不可用，可使用 Original','','error')
  if(/转码失败|音源已变化|转码队列已满|转码任务|transcode failed/i.test(message))return result('转码失败，请重试','','error')
  if(/无法读取音源规格/.test(message))return result('无法读取音源规格','','error')
  return result(offline?'无法读取本地音频':'音频准备失败，请重试','','error')
 }
 if(track?.available===0)return result('音源不可用','','error')
 if(!isCurrent||!loading)return result('Not Started')
 if(offline)return result('Loading…')
 return result(preparation==='等待转码…'?'Queued':preparation==='正在转码…'?'Converting…':'Preparing')
}
// Keep the global toast's original message outside the Signal Path route.
export function describeSignalToast(player,offline){
 if(!player.error)return ''
 if(player.resourceError?.message===player.error)return describePreparation({isCurrent:true,offline,track:player.current,resourceError:player.resourceError}).title
 if(player.browser.playError&&player.error==='无法播放此文件，请检查文件、登录状态或浏览器格式支持。')return '无法播放此音频'
 if(player.browser.playError&&player.error==='播放未开始，请再次点击播放或检查文件。')return '播放未开始，请再次点击播放'
 return player.error
}
export function describeBrowser(browser,playing,loading=false){
 if(browser.playError)return 'Playback Error'
 if(browser.ended)return 'Finished'
 if(browser.paused){
  if(browser.started)return 'Paused'
  return loading||browser.ready<3?'Preparing':'Ready'
 }
 if(loading||browser.waiting||browser.ready<3)return 'Buffering'
 return playing?'Playing':'Preparing'
}
export function describeOutput(probe,streamRate,refreshPending=false,attempted=false){
 const parts=[]
 if(knownNumber(probe?.sampleRate))parts.push(`${refreshPending?'上次首选':'首选'} ${khz(probe.sampleRate)}`)
 else if(attempted&&!refreshPending)parts.push('采样率未知')
 if(refreshPending)parts.push('待刷新')
 else if(knownNumber(probe?.sampleRate)&&knownNumber(streamRate)&&Number(probe.sampleRate)!==Number(streamRate))parts.push('可能重采样')
 return join(parts)
}
// Build the five presentation nodes from one inspected-track context. Never
// borrow a playing resource or the output state for a different track.
export function describeSignalPath({track,resource,player,isCurrent,offline}){
 const x=isCurrent?resource:null,b=player.browser,ss=x?.stream,source=x?.source||track
 const server=x?describeResource(x):describePreparation({isCurrent,offline,track,loading:player.loading,preparation:player.preparation,resourceError:player.resourceError})
 const status=isCurrent&&ss?describeBrowser(b,player.playing,player.loading):'Idle'
 return [
  {label:'SOURCE',title:describeSpec(source),detail:size(source),tone:describeSpec(source)==='—'?'neutral':'good'},
  server,
  {label:'STREAM',title:describeSpec(ss),detail:describeStream(ss),tone:ss?server.tone:'neutral'},
  {label:'BROWSER',title:isCurrent&&ss?'HTMLAudioElement':'Idle',detail:isCurrent&&ss?status:'',tone:status==='Playback Error'?'error':'neutral'},
  {label:'OUTPUT',title:isCurrent?b.output:'—',detail:isCurrent?describeOutput(player.outputProbe,ss?.rate,player.outputProbePending,player.outputProbeAttempted):'',tone:'neutral'}
 ]
}
