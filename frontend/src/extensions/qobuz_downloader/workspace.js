export const activeStates=['queued','downloading','pausing','publish_queued','publishing']
export const writeStates=['awaiting','publish_failed']
export const publishStates=['publish_queued','publishing']
export function stepFor(job){return !job?0:job.state==='completed'?3:writeStates.includes(job.state)||publishStates.includes(job.state)?2:1}
export function queueRows(job){
  if(!job?.tracks)return []
  const writing=publishStates.includes(job.state),done=job.state==='completed'
  const rows=job.tracks.map((track,i)=>{
    const progress=!writing&&!done&&job.progress?.trackId===track.id?job.progress:null
    const status=done?'done':writing?(i<job.completed?'done':job.state==='publishing'&&i===job.completed?'active':'waiting'):track.actual?'done':progress?'active':'waiting'
    return {...track,progress,status}
  })
  const rank={active:0,waiting:1,done:2}
  return rows.sort((a,b)=>rank[a.status]-rank[b.status])
}
