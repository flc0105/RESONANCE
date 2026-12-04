// Touch long-press shares the existing contextmenu handlers. Do not hijack
// scrolling, text editing, mouse right-click or ordinary taps.
export function installContextHold(doc=document, win=window){
  let pending=null, timer=null, blocked=null
  const listen=(target,type,fn)=>target.addEventListener(type,fn,true)
  function cancel(){if(timer!==null)win.clearTimeout(timer);timer=null;pending=null}
  const editing='input,textarea,select,[contenteditable]:not([contenteditable=false]),:disabled'
  function suppressNative(e){
    if(pending?.target.contains(e.target)&&!e.target.closest?.(editing))e.preventDefault()
  }
  function clearHeldSelection(target){
    const selection=win.getSelection?.()
    if(selection&&!selection.isCollapsed&&(target.contains(selection.anchorNode)||target.contains(selection.focusNode)))selection.removeAllRanges()
  }
  function down(e){
    if(pending){if(pending.fired)blocked={x:pending.x,y:pending.y,until:Date.now()+800};cancel();return} // another finger cancels this gesture
    blocked=null
    if(e.pointerType!=='touch'||!e.isPrimary)return
    const target=e.target.closest?.('[data-context-hold]')
    if(!target||e.target.closest?.(editing))return
    pending={target,id:e.pointerId,x:e.clientX,y:e.clientY,fired:false,event:null}
    timer=win.setTimeout(()=>{
      timer=null
      const p=pending
      if(!p||!p.target.isConnected){cancel();return}
      p.fired=true
      clearHeldSelection(p.target)
      p.event=new win.MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:p.x,clientY:p.y,button:2})
      p.target.dispatchEvent(p.event)
    },500)
  }
  function move(e){if(pending&&e.pointerId===pending.id&&!pending.fired&&Math.hypot(e.clientX-pending.x,e.clientY-pending.y)>10)cancel()}
  function end(e){if(!pending||e.pointerId!==pending.id)return;if(pending.fired)blocked={x:pending.x,y:pending.y,until:Date.now()+800};cancel()}
  function context(e){
    if(pending&&e===pending.event)return
    if((pending&&pending.target.contains(e.target))||(blocked&&Date.now()<blocked.until&&Math.hypot(e.clientX-blocked.x,e.clientY-blocked.y)<25)){
      e.preventDefault();e.stopImmediatePropagation()
    }
  }
  function click(e){
    if(blocked&&Date.now()<blocked.until&&Math.hypot(e.clientX-blocked.x,e.clientY-blocked.y)<25){e.preventDefault();e.stopImmediatePropagation();blocked=null}
  }
  const scroll=()=>{if(pending&&!pending.fired)cancel()}
  const bindings=[[doc,'pointerdown',down],[doc,'pointermove',move],[doc,'pointerup',end],[doc,'pointercancel',end],[doc,'contextmenu',context],[doc,'selectstart',suppressNative],[doc,'dragstart',suppressNative],[doc,'click',click],[doc,'scroll',scroll],[win,'blur',cancel]]
  for(const [target,type,fn] of bindings)listen(target,type,fn)
  return ()=>{cancel();blocked=null;for(const [target,type,fn] of bindings)target.removeEventListener(type,fn,true)}
}
