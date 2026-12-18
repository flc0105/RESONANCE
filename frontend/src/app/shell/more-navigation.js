// Mobile More is a navigation tab, not a second router or a cache of page data.
const MENU='/menu'
const detailParents=['/albums','/artists','/composers','/playlists']
const position=value=>Number.isFinite(value)?Math.max(0,value):0
export function isMoreRoute(path,groups,mobile){
  if(path===MENU)return true
  if(mobile.some(([key])=>key===path))return false
  const paths=groups.flatMap(group=>group.items.map(([key])=>key))
  return paths.includes(path)||detailParents.some(parent=>paths.includes(parent)&&path.startsWith(parent+'/')&&path.slice(parent.length+1).length>0&&!path.slice(parent.length+1).includes('/'))
}
export function createMoreNavigation({storage,offline,router,getRoute,getGroups,getVisibleGroups,mobile,getPane,
  isMobile=()=>matchMedia('(max-width:740px)').matches,eventTarget=window,schedule=setTimeout,unschedule=clearTimeout}){
  const key='resonance.mobileMore.v1'+(offline?'.offline':'')
  let saved={path:MENU,top:0,menuTop:0},pending=null,restoring=null
  try{
    const data=JSON.parse(storage.getItem(key))
    if(typeof data?.path==='string'&&data.path.startsWith('/')&&!data.path.startsWith('//')&&!data.path.includes('\\'))saved={path:data.path,top:position(data.top),menuTop:position(data.menuTop)}
  }catch{}
  function valid(path){
    try{return isMoreRoute(router.resolve(path).path,getVisibleGroups(),mobile)}catch{return false}
  }
  function active(){return isMoreRoute(getRoute().path,getGroups(),mobile)}
  function target(){return active()||!valid(saved.path)?MENU:saved.path}
  function href(){return router.resolve(target()).href}
  // Pages with independent scrolling explicitly mark their primary content pane.
  function scrollPane(){const main=getPane();return main?.querySelector?.('[data-more-scroll]')||main}
  function remember(path){
    const pane=scrollPane();if(!isMobile()||!pane||!valid(path))return
    const top=restoring?.path===path?restoring.top:position(pane.scrollTop)
    saved={path,top,menuTop:path===MENU?top:saved.menuTop}
    try{storage.setItem(key,JSON.stringify(saved))}catch{}
  }
  function cancelRestore(){
    const job=restoring;if(!job)return
    restoring=null;unschedule(job.timer)
    for(const name of ['pointerdown','touchstart','wheel','keydown'])job.main.removeEventListener(name,cancelRestore)
  }
  function restore(path,top){
    const main=getPane();if(!main||top<=0)return
    const job={path,top,main,timer:null,attempts:0};restoring=job
    for(const name of ['pointerdown','touchstart','wheel','keydown'])main.addEventListener(name,cancelRestore,{passive:true})
    // Async pages may not have their final height until their first request resolves.
    function apply(){
      if(restoring!==job)return
      if(!isMobile()||getRoute().fullPath!==path||getPane()!==main){cancelRestore();return}
      const pane=scrollPane()
      const max=Math.max(0,pane.scrollHeight-pane.clientHeight)
      if(max>=top||++job.attempts>=64){pane.scrollTop=Math.min(max,top);cancelRestore();return}
      job.timer=schedule(apply,80)
    }
    job.timer=schedule(apply,0)
  }
  function routeChanged(to,from){
    remember(from);cancelRestore()
    getPane()?.scrollTo(0,0)
    const requested=pending;pending=null
    if(isMobile()&&requested?.path===to&&valid(to))restore(to,requested.top)
  }
  function open(event){
    // Keep normal link behavior for modified clicks and opening in a new tab.
    if(event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return
    event.preventDefault()
    const path=target();if(path===getRoute().fullPath)return
    const request={path,top:path===MENU?saved.menuTop:saved.top};pending=request
    return router.push(path).finally(()=>{if(pending===request)pending=null})
  }
  const pagehide=()=>remember(getRoute().fullPath)
  eventTarget.addEventListener('pagehide',pagehide)
  function dispose(){pending=null;cancelRestore();eventTarget.removeEventListener('pagehide',pagehide)}
  return {active,target,href,open,routeChanged,dispose}
}
