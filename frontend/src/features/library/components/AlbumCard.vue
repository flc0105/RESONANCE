<script setup>
import ArtistCredit from './ArtistCredit.vue'
import {ref,onBeforeUnmount} from 'vue'
import {Play,Plus,LoaderCircle} from 'lucide-vue-next'
import Cover from './Cover.vue'
import {api,query} from '../../../core/http/api';import {quality} from '../../../shared/format/media.js'
import {useLibrary} from '../library'
import {usePlayer} from '../../playback/player'
import {fetchLibraryPages} from '../library-position.js'
const props=defineProps({album:{type:Object,required:true}}),l=useLibrary(),p=usePlayer(),pending=ref('')
let mounted=true
onBeforeUnmount(()=>{mounted=false})
async function albumAction(action){
 if(pending.value)return
 const id=props.album.id,current=()=>mounted&&props.album.id===id
 pending.value=action
 try{
  const result=await fetchLibraryPages((offset,limit)=>api('/tracks?'+query({album:id,limit,offset})),{count:Infinity,pageSize:1000,isCurrent:current})
  if(!current()||!result)return
  if(action==='play')p.playList(result.items)
  else if(result.items.length)l.choose(result.items)
  else l.fail(new Error('此专辑没有可添加的曲目。'))
 }catch(e){if(current())l.fail(e)}finally{pending.value=''}
}
</script>
<template>
<article class="album-card"><div class="artwrap"><RouterLink :to="'/albums/'+album.id" class="album-cover-link"><Cover :cover="album.cover"/><span class="art-quality">{{quality(album)}}</span></RouterLink><button type="button" class="cover-play" :disabled="!!pending" :aria-busy="pending==='play'" :aria-label="'播放 '+album.album" :title="'播放 '+album.album" @click="albumAction('play')"><LoaderCircle v-if="pending==='play'" class="ic album-action-loading"/><Play v-else class="ic"/></button></div><div class="album-line"><RouterLink class="album-name" :to="'/albums/'+album.id">{{album.album}}</RouterLink><button type="button" class="icon-btn album-add" aria-label="添加专辑至歌单" title="添加专辑至歌单" :disabled="!!pending" :aria-busy="pending==='add'" @click="albumAction('add')"><LoaderCircle v-if="pending==='add'" class="ic album-action-loading"/><Plus v-else class="ic"/></button></div><div class="album-artist"><ArtistCredit :track="album" primary/> <span v-if="album.year">· {{album.year}}</span></div><div class="album-meta"><span class="source-dot"/>{{album.source}}<span class="micro-divider"/>{{album.count}} 首</div></article>
</template>

<style scoped>
.album-cover-link{display:block;width:100%;height:100%}
.cover-play{border:0;padding:0;cursor:pointer}
.artwrap:focus-within .cover-play,.cover-play[aria-busy=true]{opacity:1}
.album-action-loading{animation:album-action-spin .9s linear infinite}
@keyframes album-action-spin{to{transform:rotate(360deg)}}
@media(prefers-reduced-motion:reduce){.album-action-loading{animation:none}}
</style>
