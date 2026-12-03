// Sample actual advancing media time, not the current position itself.
export const playThreshold = duration => duration > 0 && duration <= 30 ? duration * .9 : 30
function sessionId(){const a=crypto.getRandomValues(new Uint8Array(16));a[6]=(a[6]&15)|64;a[8]=(a[8]&63)|128;const h=Array.from(a,x=>x.toString(16).padStart(2,'0')).join('');return `${h.slice(0,8)}-${h.slice(8,12)}-${h.slice(12,16)}-${h.slice(16,20)}-${h.slice(20)}`}
export class ListeningSession {
  constructor(trackId,duration,id=sessionId()){this.trackId=trackId;this.duration=duration;this.id=id;this.listened=0;this.anchor=null;this.reported=0}
  start(position,now){this.anchor={position,now}}
  stop(){this.anchor=null}
  sample(position,now,rate=1){
    if(!this.anchor)return
    const delta=position-this.anchor.position, elapsed=(now-this.anchor.now)/1000
    this.start(position,now)
    if(delta>0&&elapsed>=0&&delta<=elapsed*Math.max(1,rate)+.5)this.listened+=delta
  }
  event(force=false){if(!(this.duration>0)||this.listened<playThreshold(this.duration)||this.listened<=this.reported)return null;if(!force&&this.reported&&this.listened-this.reported<15)return null;this.reported=this.listened;return {track_id:this.trackId,session_id:this.id,listened:this.listened}}
}
