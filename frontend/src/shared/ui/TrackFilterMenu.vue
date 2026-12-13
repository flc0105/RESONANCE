<script setup>
import {ref,computed,nextTick,onBeforeUnmount,watch,useId} from 'vue'
import {ArrowDownUp,ChevronDown,Check,X} from 'lucide-vue-next'
import {listenForMenuDismiss} from './dismiss-menu.js'
const props=defineProps({favoriteOnly:Boolean,showFavorite:Boolean,sort:String,sortOptions:{type:Array,default:()=>[]},artist:String,composer:String,source:String,filterGroups:{type:Array,default:()=>[]}})
const emit=defineEmits(['change'])
const id=useId(),trigger=ref(null),popup=ref(null),opened=ref(false),position=ref({})
const filtered=computed(()=>props.showFavorite&&props.favoriteOnly||!!props.artist||!!props.composer||!!props.source||props.filterGroups.some(g=>g.value!==g.options[0].value))
let stopDismiss
function place(){
  if(!trigger.value)return
  const r=trigger.value.getBoundingClientRect(),w=document.documentElement.clientWidth,h=window.innerHeight,width=Math.min(224,w-16)
  const below=h-r.bottom-12,above=r.top-12,up=below<Math.min(320,popup.value?.scrollHeight||240)&&above>below
  position.value={left:Math.max(8,Math.min(r.right-width,w-width-8))+'px',width:width+'px',maxHeight:Math.max(48,up?above:below)+'px',...(up?{bottom:h-r.top+5+'px'}:{top:r.bottom+5+'px'})}
}
function outside(e){if(!trigger.value?.contains(e.target)&&!popup.value?.contains(e.target))close(false)}
function scrolled(e){if(!popup.value?.contains(e.target))place()}
function close(restore=true){if(!opened.value)return;opened.value=false;stopDismiss?.();stopDismiss=null;window.removeEventListener('resize',place);window.removeEventListener('scroll',scrolled,true);if(restore)nextTick(()=>trigger.value?.focus({preventScroll:true}))}
function entries(){return [...(popup.value?.querySelectorAll('button:not(:disabled)')||[])]}
async function open(){if(opened.value)return;place();opened.value=true;stopDismiss=listenForMenuDismiss({outside,escape:e=>{e.preventDefault();close()}});window.addEventListener('resize',place);window.addEventListener('scroll',scrolled,true);await nextTick();if(opened.value){place();(popup.value?.querySelector('[aria-checked="true"]')||entries()[0])?.focus({preventScroll:true})}}
function choose(key,value){emit('change',key,value);close()}
function key(e){const a=entries(),i=a.indexOf(document.activeElement);if(e.key==='Tab'){close(false);trigger.value?.focus({preventScroll:true});return}if(!['ArrowDown','ArrowUp','Home','End'].includes(e.key))return;e.preventDefault();const n=e.key==='Home'?0:e.key==='End'?a.length-1:(i+(e.key==='ArrowDown'?1:-1)+a.length)%a.length;a[n]?.focus()}
watch(()=>[props.showFavorite,props.favoriteOnly,props.sort,props.artist,props.composer,props.source,props.filterGroups],()=>close(false))
onBeforeUnmount(()=>close(false))
</script>
<template>
  <button ref="trigger" type="button" class="track-filter-trigger" :class="{filtered, 'is-open':opened}" aria-label="筛选与排序" title="筛选与排序" aria-haspopup="menu" :aria-expanded="opened" :aria-controls="opened?id:undefined" @click="opened?close():open()" @keydown.down.prevent="open()" @keydown.up.prevent="open()"><ArrowDownUp class="ic"/><ChevronDown class="track-filter-chevron"/><span v-if="filtered" class="track-filter-dot" aria-hidden="true"/></button>
  <Teleport to="body">
    <div v-if="opened" :id="id" ref="popup" class="track-filter-popup" :style="position" role="menu" aria-label="筛选与排序" @keydown="key">
      <div v-for="group in filterGroups" :key="group.key" role="group" :aria-label="group.label" class="track-filter-group">
        <div class="track-filter-label">{{group.label}}</div>
        <button v-for="option in group.options" :key="option.value" type="button" role="menuitemradio" :aria-checked="group.value===option.value" @click="choose(group.key,option.value)"><span class="track-filter-check"><Check v-if="group.value===option.value" class="ic"/></span>{{option.label}}</button>
      </div>
      <div v-if="showFavorite||artist||composer||source" role="group" aria-label="筛选" class="track-filter-group">
        <div class="track-filter-label">筛选</div>
        <template v-if="showFavorite">
          <button type="button" role="menuitemradio" :aria-checked="!favoriteOnly" @click="choose('favorite','')"><span class="track-filter-check"><Check v-if="!favoriteOnly" class="ic"/></span>全部曲目</button>
          <button type="button" role="menuitemradio" :aria-checked="favoriteOnly" @click="choose('favorite','1')"><span class="track-filter-check"><Check v-if="favoriteOnly" class="ic"/></span>仅收藏</button>
        </template>
        <button v-if="artist" type="button" role="menuitem" :title="artist" @click="choose('artist_id','')"><X class="ic"/><span class="track-filter-text">清除艺术家：{{artist}}</span></button>
        <button v-if="composer" type="button" role="menuitem" :title="composer" @click="choose('composer_id','')"><X class="ic"/><span class="track-filter-text">清除作曲家：{{composer}}</span></button>
        <button v-if="source" type="button" role="menuitem" :title="source" @click="choose('source','')"><X class="ic"/><span class="track-filter-text">清除音源：{{source}}</span></button>
      </div>
      <div role="group" aria-label="排序" class="track-filter-group">
        <div class="track-filter-label">排序</div>
        <button v-for="option in sortOptions" :key="option.value" type="button" role="menuitemradio" :aria-checked="sort===option.value" @click="choose('sort',option.value)"><span class="track-filter-check"><Check v-if="sort===option.value" class="ic"/></span>{{option.label}}</button>
      </div>
    </div>
  </Teleport>
</template>
