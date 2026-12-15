// One request at a time; a visible page owns the abort signal and the timer.
export function pollSignal(read,accept,signal,{delay=1000,schedule=setTimeout,cancel=clearTimeout}={}){
 let timer=null,pending=false
 const stop=()=>{if(timer!==null)cancel(timer);timer=null}
 async function refresh(){
  if(signal.aborted||pending)return
  stop();pending=true
  let value=null
  try{value=await read(signal)}catch{/* A failed diagnostic is only a missing observation. */}
  finally{pending=false}
  if(signal.aborted)return
  accept(value)
  timer=schedule(refresh,delay)
 }
 signal.addEventListener('abort',stop,{once:true})
 void refresh()
 return refresh
}
