import {download} from './download.js'
import {listIds} from './storage.js'
import {qualityOptions} from '../playback/stream-quality.js'
import {eligible,isOffline,read,write} from './state.js'

export const pendingJob=job=>job.status==='queued'||job.status==='running'||job.status==='cancelling'
export const downloadState=()=>({dialog:null,jobs:[],revision:0,savedIds:new Set(),checking:false})

// One queue for the whole application. Dialogs and routes only observe it.
export function createDownloadJobs(state,{execute=download,loadSaved=listIds,allowed=()=>eligible()&&!isOffline()}={}){
  let sequence=0,running=false,active=null,requesting=false,epoch=0,reading=null
  const busy=()=>state.jobs.some(pendingJob)
  function status(id){return state.jobs.some(j=>j.track.id===id&&pendingJob(j))?'pending':state.savedIds.has(id)?'saved':'available'}
  function refreshSaved(){
    if(reading)return reading
    const session=epoch
    const task=(async()=>{
      for(;;){const revision=state.revision,ids=await loadSaved()
        if(session!==epoch)return
        if(revision!==state.revision)continue
        state.savedIds=new Set(ids);return
      }
    })().finally(()=>{if(reading===task)reading=null})
    reading=task;return task
  }
  function removed(ids){for(const id of ids)state.savedIds.delete(id);state.revision++}
  const newTracks=tracks=>tracks.filter(t=>status(t.id)==='available')
  async function request(tracks){
    if(!allowed())throw new Error('请先连接音乐库')
    if(state.dialog||requesting)throw new Error('请先处理当前下载弹窗')
    const session=epoch;requesting=true
    try{
      const available=[...new Map(tracks.filter(t=>t?.id&&t.available!==0).map(t=>[t.id,t])).values()]
      if(!available.length)throw new Error('没有可下载的曲目')
      await refreshSaved()
      if(session!==epoch||!allowed())return
      const selected=newTracks(available)
      if(!selected.length)throw new Error('所选曲目均已下载或正在下载')
      state.jobs=state.jobs.filter(j=>j.status!=='done')
      const quality=read('quality')
      state.dialog={tracks:selected,quality:qualityOptions.some(o=>o.value===quality)?quality:'aac256',error:''}
    }finally{requesting=false}
  }
  function close(){state.dialog=null}
  async function submit(){
    const dialog=state.dialog
    if(!dialog||state.checking)return 0
    if(!allowed()){dialog.error='请先连接音乐库';return 0}
    if(!qualityOptions.some(o=>o.value===dialog.quality)){dialog.error='请选择下载音质';return 0}
    state.checking=true
    try{
      // Recheck committed storage and pending jobs at confirmation, not just when the menu opened.
      await refreshSaved()
      if(state.dialog!==dialog||!allowed())return 0
      const tracks=newTracks(dialog.tracks)
      if(!tracks.length){dialog.error='所选曲目均已下载或正在下载';return 0}
      write('quality',dialog.quality)
      const ids=new Set(tracks.map(t=>t.id))
      state.jobs=state.jobs.filter(j=>pendingJob(j)||!ids.has(j.track.id))
      const jobs=tracks.map(track=>({id:++sequence,track,quality:dialog.quality,status:'queued',progress:'等待下载',error:''}))
      state.jobs.push(...jobs);state.dialog=null
      void pump();return jobs.length
    }catch(e){if(state.dialog===dialog)dialog.error=e.message||String(e);return 0}
    finally{state.checking=false}
  }
  function cancel(id){
    const job=state.jobs.find(j=>j.id===id)
    if(!job)return
    if(job.status==='queued'){job.status='cancelled';job.progress='已取消'}
    else if(job.status==='running'&&active?.id===id){job.status='cancelling';job.progress='正在取消…';active.controller.abort()}
  }
  function cancelAll(){for(const job of state.jobs)cancel(job.id)}
  function reset(){epoch++;reading=null;cancelAll();state.dialog=null;state.jobs=[];state.savedIds=new Set();state.checking=false}
  function clearFinished(){
    state.jobs=state.jobs.filter(pendingJob)
  }
  async function pump(){
    if(running)return
    running=true
    try{
      for(let job; (job=state.jobs.find(j=>j.status==='queued'));){
        if(!allowed()){cancelAll();break}
        const controller=new AbortController();active={id:job.id,controller}
        job.status='running';job.progress='正在准备…'
        try{
          await refreshSaved()
          if(controller.signal.aborted)throw new DOMException('已取消','AbortError')
          if(!state.savedIds.has(job.track.id))await execute(job.track.id,job.quality,controller.signal,v=>{if(!controller.signal.aborted)job.progress=v})
          // Successful storage commit wins over a late cancellation.
          job.status='done';job.progress='已下载';if(state.jobs.includes(job)){state.savedIds.add(job.track.id);state.revision++}
        }catch(e){
          if(controller.signal.aborted||e.name==='AbortError'){job.status='cancelled';job.progress='已取消'}
          else{
            job.status='failed';job.progress='下载失败';job.error=e.name==='QuotaExceededError'?'存储空间不足':e.message||String(e)
            if(e.name==='QuotaExceededError'||[401,403].includes(e.status))cancelAll()
          }
        }finally{active=null}
      }
    }finally{running=false}
  }
  return {request,close,submit,cancel,cancelAll,reset,clearFinished,busy,status,refreshSaved,removed}
}
