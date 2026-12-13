import {ref,watch,nextTick} from 'vue'

export function useHomeCarousel({section,recentItems,activity}){
const carousel=ref(null),canPrev=ref(false),canNext=ref(false)
let observer
function updateArrows(){const c=carousel.value;canPrev.value=!!c&&c.scrollLeft>1;canNext.value=!!c&&c.scrollLeft+c.clientWidth<c.scrollWidth-1}
function slide(dir){const c=carousel.value;if(!c)return;const step=(c.firstElementChild?.getBoundingClientRect().width||0)+(parseFloat(getComputedStyle(c).columnGap)||0);if(step)c.scrollBy({left:dir*Math.max(1,Math.round(c.clientWidth/step))*step,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})}
function resetCarousel(){if(!section.value)carousel.value?.scrollTo({left:0,behavior:'instant'});updateArrows()}
watch(carousel,c=>{observer?.disconnect();if(c){observer=new ResizeObserver(updateArrows);observer.observe(c)}updateArrows()},{flush:'post'})
// Scroll snapping retains the previous card when a new album moves ahead of it.
// Reset only after rendering a changed first album; timing-only refreshes keep manual paging.
watch(recentItems,(current,previous)=>{
  if(current[0]?.id!==previous[0]?.id)resetCarousel();else updateArrows()
},{flush:'post'})
function chooseActivity(value){activity.value=value;nextTick(resetCarousel)}
function disposeCarousel(){observer?.disconnect()}
return {carousel,canPrev,canNext,updateArrows,slide,chooseActivity,resetCarousel,disposeCarousel}
}
