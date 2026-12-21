import {computed,ref,onScopeDispose,watch} from 'vue'

export const lyricSessionKey=Symbol('lyricSession')

// One session per application mount, shared by the full view and sidebar.
export function createLyricSession(player,isAvailable=()=>true){
  const override=ref(null)
  // Observe track identity rather than a particular controller's private action.
  const stop=watch(()=>player.current?.id??null,(id,previous)=>{
    if(id!==previous&&(!id||override.value?.id!==id))override.value=null
  })
  watch(()=>override.value?.owner&&!isAvailable(override.value.owner),unavailable=>{if(unavailable)override.value=null},{flush:'sync'})
  onScopeDispose(stop)
  return {override}
}

// The full lyrics view and the sidebar use the same track-specific state and clock.
export function useSyncedLyrics({target,isCurrent,player,workspace,api,onError,session}){
  const lyrics=ref({lines:[]}),offset=ref(0),loadedLyricId=ref(null),follow=ref(true)
  let serial=0
  const active=computed(()=>{
    if(!isCurrent.value||loadedLyricId.value!==target.value||!target.value)return -1
    const a=lyrics.value.lines||[],x=(player.position+offset.value)*1000
    let lo=0,hi=a.length-1,result=-1
    while(lo<=hi){const m=(lo+hi)>>1;const time=a[m]?.time_ms;if(typeof time==='number'&&time<=x){result=m;lo=m+1}else hi=m-1}
    return result
  })
  function resetLyrics(){++serial;lyrics.value={lines:[]};offset.value=0;loadedLyricId.value=null;follow.value=true}
  function showLyrics(id,data){lyrics.value=data;offset.value=(data.offset_ms||0)/1000;loadedLyricId.value=id}
  async function loadLyrics(id){
    if(!id)return
    const n=++serial
    try{
      const data=session.override.value?.id===id?session.override.value.data:await workspace.lyrics(id,api)
      if(n===serial&&target.value===id)showLyrics(id,data)
    }catch(e){if(n===serial&&target.value===id)throw e}
  }
  function applyLyricsResult(data,owner){
    const id=target.value;if(!id)return;++serial
    const adjusted={...data,offset_ms:loadedLyricId.value===id?Math.round(offset.value*1000):(data.offset_ms||0)}
    session.override.value={id,data:adjusted,owner};showLyrics(id,adjusted);follow.value=true
  }
  function adjustOffset(delta){
    const id=target.value;if(!id||loadedLyricId.value!==id)return
    offset.value+=delta
    const ms=Math.round(offset.value*1000)
    if(session.override.value?.id===id)session.override.value={...session.override.value,data:{...session.override.value.data,offset_ms:ms}}
    workspace.saveLyricOffset?.(id,ms,api).catch(e=>onError(new Error('歌词偏移保存失败：'+e.message)))
  }
  function seekLine(line){if(!isCurrent.value||loadedLyricId.value!==target.value||!target.value||typeof line?.time_ms!=='number')return;player.seek(Math.max(0,line.time_ms/1000-offset.value));follow.value=true}
  onScopeDispose(()=>{++serial})
  return {lyrics,offset,loadedLyricId,follow,active,resetLyrics,loadLyrics,applyLyricsResult,adjustOffset,seekLine}
}

export function scrollActiveLyric(box,follow,active,compact=false){
  if(!follow||!box||active<0)return
  const el=box.querySelector('[data-active="true"]')
  if(el){
    const row=el.getBoundingClientRect(),viewport=box.getBoundingClientRect()
    const anchor=compact?(box.clientHeight-row.height)/2:box.clientHeight*.35
    box.scrollTo({top:Math.max(0,row.top-viewport.top+box.scrollTop-anchor),behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})
  }
}
