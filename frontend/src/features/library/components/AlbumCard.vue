<script setup>
import ArtistCredit from './ArtistCredit.vue'
import {Play,Plus} from 'lucide-vue-next'
import Cover from './Cover.vue'
import {api,query} from '../../../core/http/api';import {quality} from '../../../shared/format/media.js'
import {useLibrary} from '../library'
import {fetchLibraryPages} from '../library-position.js'
const props=defineProps({album:{type:Object,required:true}}),l=useLibrary()
async function addAlbum(){try{const id=props.album.id;const result=await fetchLibraryPages((offset,limit)=>api('/tracks?'+query({album:id,limit,offset})),{count:Infinity,pageSize:1000});l.choose(result.items)}catch(e){l.fail(e)}}
</script>
<template>
<article class="album-card"><RouterLink :to="'/albums/'+album.id" class="artwrap"><Cover :cover="album.cover"/><span class="cover-play"><Play class="ic"/></span><span class="art-quality">{{quality(album)}}</span></RouterLink><div class="album-line"><RouterLink class="album-name" :to="'/albums/'+album.id">{{album.album}}</RouterLink><button type="button" class="icon-btn album-add" aria-label="添加专辑至歌单" title="添加专辑至歌单" @click="addAlbum()"><Plus class="ic"/></button></div><div class="album-artist"><ArtistCredit :track="album" primary/> <span v-if="album.year">· {{album.year}}</span></div><div class="album-meta"><span class="source-dot"/>{{album.source}}<span class="micro-divider"/>{{album.count}} 首</div></article>
</template>
