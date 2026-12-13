import policy from '../../../../contracts/listening.json' with {type:'json'}
// Sample actual advancing media time, not the current position itself.
function sessionId(){const a=crypto.getRandomValues(new Uint8Array(16));a[6]=(a[6]&15)|64;a[8]=(a[8]&63)|128;const h=Array.from(a,x=>x.toString(16).padStart(2,'0')).join('');return `${h.slice(0,8)}-${h.slice(8,12)}-${h.slice(12,16)}-${h.slice(16,20)}-${h.slice(20)}`}
export class ListeningSession {
  constructor(trackId,id=sessionId(),saved=null){this.trackId=trackId;this.id=id;this.anchor=null;this.segments=[];this.unreported=0;this.qualified=saved?.qualified===true
    // A subthreshold session is only a local buffer, not server history.
    if(Array.isArray(saved?.segments)){
      this.segments=saved.segments.filter(s=>typeof s?.id==='string'&&Number.isFinite(s.start)&&Number.isFinite(s.end)&&Number.isFinite(s.seconds)&&s.end>s.start&&s.seconds>0)
      this.unreported=this.segments.reduce((n,s)=>n+s.seconds,0)
    }
  }
  snapshot(){return {trackId:this.trackId,id:this.id,qualified:this.qualified,...(this.segments.length?{segments:this.segments.map(s=>({...s}))}:{})}}
  start(position,now,wall=Date.now()/1000){this.anchor={position,now,wall}}
  stop(){this.anchor=null}
  sample(position,now,rate=1){
    if(!this.anchor)return
    const {position:previous,now:before,wall}=this.anchor,delta=position-previous,elapsed=(now-before)/1000,end=wall+elapsed
    this.start(position,now,end)
    if(!(delta>0&&elapsed>0&&delta<=elapsed*Math.max(1,rate)+.5))return
    const start=end-Math.min(elapsed,delta/Math.max(rate,.01)),last=this.segments.at(-1)
    if(!(end>start))return
    // Merge only adjacent observations at comparable rates; a seek or stall is not listening.
    if(last&&Math.abs(last.end-start)<.05&&Math.abs(last.seconds/(last.end-last.start)-delta/(end-start))<.05){last.end=end;last.seconds+=delta}
    else this.segments.push({id:sessionId(),start,end,seconds:delta})
    this.unreported+=delta
  }
  event(force=false){
    if(!this.segments.length)return null
    if(!this.qualified&&this.unreported<policy.minimumHistorySeconds)return null
    if(this.qualified&&!force&&this.unreported<policy.reportBatchSeconds&&this.segments.length<128)return null
    const initial=!this.qualified
    // Keep each HTTP batch within the existing 256-interval contract. A
    // heavily fragmented initial buffer must itself contain 15 valid seconds.
    let segments=this.segments.slice(0,256)
    if(initial&&segments.reduce((n,s)=>n+s.seconds,0)<policy.minimumHistorySeconds){
      segments=[...this.segments].sort((a,b)=>b.seconds-a.seconds).slice(0,256)
      if(segments.reduce((n,s)=>n+s.seconds,0)<policy.minimumHistorySeconds)return null
      segments.sort((a,b)=>a.start-b.start)
    }
    this.qualified=true
    const sent=new Set(segments.map(s=>s.id));this.segments=this.segments.filter(s=>!sent.has(s.id));this.unreported=this.segments.reduce((n,s)=>n+s.seconds,0)
    return {track_id:this.trackId,session_id:this.id,segments,...(initial?{initial:true}:{})}
  }
}
