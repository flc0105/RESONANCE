// Optional gain envelope for the single media element. Never persist its gain
// as user volume; every superseded operation resolves without applying its tail.
// Browser-only transition timings (milliseconds); one source for every player action.
export const FADE_MS=Object.freeze({resume:300,pause:250,switchOut:400,switchIn:350})
export function createPlaybackFade(audio,{now=()=>performance.now(),schedule=fn=>setTimeout(fn,16),unschedule=clearTimeout}={}){
  let gain=1,volume=1,timer=null,finish=null,revision=0
  function apply(){
    const target=Math.max(0,Math.min(1,volume*gain))
    try{audio.volume=target;return Math.abs(audio.volume-target)<.001}catch{return false}
  }
  function cancel(reset=true){
    revision++;if(timer!==null)unschedule(timer);timer=null
    const done=finish;finish=null;done?.(false)
    if(reset){gain=1;apply()}
  }
  function setVolume(value){volume=value;apply()}
  function setGain(value){gain=value;return apply()}
  function to(target,ms){
    cancel(false)
    if(gain===target||!ms||volume===0){setGain(target);return Promise.resolve(true)}
    const from=gain,started=now(),token=revision
    return new Promise(resolve=>{
      finish=resolve
      const complete=()=>{timer=null;finish=null;resolve(true)}
      function frame(){
        if(token!==revision)return
        const t=Math.min(1,Math.max(0,(now()-started)/ms)),smooth=t*t*(3-2*t)
        if(!setGain(from+(target-from)*smooth)){gain=1;apply();complete();return}
        if(t===1)complete();else timer=schedule(frame)
      }
      frame()
    })
  }
  return {cancel,setVolume,setGain,to,get revision(){return revision},get gain(){return gain}}
}
