<script setup>
import {computed} from 'vue';import {Heart,ListPlus} from 'lucide-vue-next';import {useLibrary} from '../../library/library'
import {getWorkspace} from '../../../app/workspace'
const offline=!getWorkspace().online;const props=defineProps({track:{type:Object,required:true},compact:Boolean,link:Boolean,only:{type:String,default:''}});const l=useLibrary(),liked=computed(()=>l.favorites.includes(props.track.id));
</script>
<template><div v-if="!offline" class="track-collection-actions" :class="{compact}"><button v-if="only!=='playlist'" type="button" :class="[compact?'icon-btn':link?'plain-button collection-link':'btn','favorite-action',{liked}]" :aria-label="liked?'取消收藏':'收藏曲目'" :title="liked?'取消收藏':'收藏曲目'" :aria-pressed="liked" :disabled="!!l.favoriteBusy[track.id]" @click="l.toggleFavorite(track.id)"><Heart class="ic"/><span v-if="!compact">{{liked?'已收藏':'收藏'}}</span></button><button v-if="only!=='favorite'" type="button" :class="[compact?'icon-btn compact-add':'btn']" aria-label="添加至歌单" title="添加至歌单" @click="l.choose([track])"><ListPlus class="ic"/><span v-if="!compact">添加至歌单</span></button></div></template>

<style scoped>
.collection-link{display:inline-flex;align-items:center;gap:5px;color:inherit;font:inherit}.collection-link.liked{color:var(--accent)}
</style>
