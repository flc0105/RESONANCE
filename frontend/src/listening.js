// Sample actual advancing media time, not the current position itself.
function sessionId(){const a=crypto.getRandomValues(new Uint8Array(16));a[6]=(a[6]&15)|64;a[8]=(a[8]&63)|128;const h=Array.from(a,x=>x.toString(16).padStart(2,'0')).join('');return `${h.slice(0,8)}-${h.slice(8,12)}-${h.slice(12,16)}-${h.slice(16,20)}-${h.slice(20)}`}
export class ListeningSession {
  constructor(trackId,id=sessionId()){this.trackId=trackId;this.id=id;this.anchor=null;this.segments=[];this.unreported=0}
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
    if(!this.segments.length||!force&&this.unreported<15&&this.segments.length<128)return null
    const event={track_id:this.trackId,session_id:this.id,segments:this.segments};this.segments=[];this.unreported=0;return event
  }
}
