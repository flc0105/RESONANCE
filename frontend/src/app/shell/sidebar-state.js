import {ref,computed,watch,onMounted,onUnmounted} from 'vue'
import {useSyncedLyrics} from '../../features/playback/synced-lyrics'
import {api} from '../../core/http/api'
import {MIN_PANEL_HEIGHT,readPanelSize,savePanelSize} from '../session/session-state.js'

// Owned by App, not the conditional sidebar view: layout and lyric state survive hiding the panel.
export function useSidebarPane(storage){
  // The expanded title can wrap, so the measured compact threshold varies with the track.
  const saved=readPanelSize(storage)
  const rightPane=ref(null),paneHeight=ref(saved?.height??null),compactAt=ref(saved?.compactAt??130)
  function rememberSize(){savePanelSize(storage,paneHeight.value,compactAt.value)}
  let paneDrag=null
  function identityBox(){return rightPane.value?.querySelector('.right-identity')}
  // The divider follows the identity region's height, including the space reclaimed when its layout changes.
  function measurePane(){
    const identity=identityBox(),cover=identity?.querySelector('.right-cover');if(!identity||!cover)return null
    const height=identity.getBoundingClientRect().height
    if(paneHeight.value===null||paneHeight.value>compactAt.value)compactAt.value=height-cover.getBoundingClientRect().height+70
    return height
  }
  function setPaneHeight(height){
    const pane=rightPane.value,identity=identityBox();if(!pane||!identity)return
    const style=getComputedStyle(pane),contentHeight=pane.clientHeight-parseFloat(style.paddingTop)-parseFloat(style.paddingBottom)
    const max=Math.min(identity.clientWidth,Math.max(70,contentHeight-225))+compactAt.value-70
    const next=Math.max(MIN_PANEL_HEIGHT,Math.min(max,height))
    paneHeight.value=next>=max?null:next
  }
  function startPaneResize(e){if(e.button!==0)return;const height=measurePane();if(height===null)return;paneDrag={id:e.pointerId,y:e.clientY,height};e.currentTarget.setPointerCapture(e.pointerId)}
  function movePaneResize(e){if(paneDrag?.id===e.pointerId)setPaneHeight(paneDrag.height+e.clientY-paneDrag.y)}
  function stopPaneResize(e){
    if(paneDrag?.id!==e.pointerId)return
    paneDrag=null
    rememberSize()
  }
  function resetPaneHeight(){paneHeight.value=null;rememberSize()}
  function keyPaneResize(e){
    if(!['ArrowUp','ArrowDown','Home','End'].includes(e.key))return
    e.preventDefault()
    if(e.key==='End')return resetPaneHeight()
    const height=measurePane()
    if(height===null)return
    setPaneHeight(e.key==='Home'?MIN_PANEL_HEIGHT:height+(e.key==='ArrowUp'?-16:16))
    rememberSize()
  }
  const sidebarView=ref('queue'),rightbarMedia=matchMedia('(min-width:981px)'),rightbarDesktop=ref(rightbarMedia.matches)
  function rightbarLayoutChanged(event){rightbarDesktop.value=event.matches}
  onMounted(()=>rightbarMedia.addEventListener('change',rightbarLayoutChanged))
  onUnmounted(()=>rightbarMedia.removeEventListener('change',rightbarLayoutChanged))
  return {rightPane,paneHeight,compactAt,startPaneResize,movePaneResize,stopPaneResize,keyPaneResize,resetPaneHeight,sidebarView,rightbarDesktop}
}
export function useSidebarLyrics({p,workspace,ready,auth,mustChange,wide,rightVisible,rightbarDesktop,sidebarView,lyricSession}){
  // An empty queue needs one lyric lookup to decide whether to show the signal card.
  // The clock is consumed only by the mounted lyrics view, never by the queue.
  const sidebarTarget=computed(()=>ready.value&&auth.value&&!mustChange.value&&!wide.value&&rightVisible.value&&rightbarDesktop.value&&(sidebarView.value==='lyrics'||!p.upNext.length)?p.current?.id||null:null)
  const sidebarIsCurrent=computed(()=>Boolean(sidebarTarget.value))
  const {lyrics:sidebarLyricData,follow:sidebarFollow,active:sidebarActive,loadedLyricId:sidebarLoadedId,resetLyrics:resetSidebarLyrics,loadLyrics:loadSidebarLyrics,seekLine:sidebarSeekLine}=useSyncedLyrics({target:sidebarTarget,isCurrent:sidebarIsCurrent,player:p,workspace,api,session:lyricSession})
  watch([sidebarTarget,lyricSession.override],async ([id])=>{
    resetSidebarLyrics()
    if(!id)return
    try{await loadSidebarLyrics(id)}catch{/* An unsuccessful read is not a confirmed empty lyric. */}
  },{immediate:true})
  const sidebarHasLines=computed(()=>sidebarLoadedId.value===sidebarTarget.value&&Boolean(sidebarLyricData.value.lines?.length))
  const sidebarBothEmpty=computed(()=>!p.upNext.length&&(!p.current||(sidebarLoadedId.value===p.current.id&&!sidebarHasLines.value)))

  return {sidebarTarget,sidebarLyricData,sidebarFollow,sidebarActive,sidebarSeekLine,sidebarHasLines,sidebarBothEmpty}
}
