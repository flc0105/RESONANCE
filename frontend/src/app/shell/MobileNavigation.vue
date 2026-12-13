<script setup>
import {useRoute} from 'vue-router'
import {playbackLink,replacePlaybackLink} from '../../features/playback/playback-context'
defineProps({mobile:Array,more:{type:Object,required:true}})
const r=useRoute()
</script>
<template><nav class="mobile-nav"><template v-for="n in mobile" :key="n[0]"><a v-if="n[0]==='/menu'" :href="more.href()" class="nav-item" :class="{'router-link-active':more.active()}" :aria-current="more.active()?'page':undefined" @click="more.open"><component :is="n[2]" class="ic"/><span>{{n[1]}}</span></a><RouterLink v-else :to="playbackLink(r,n[0])" :replace="replacePlaybackLink(r,playbackLink(r,n[0]))" class="nav-item"><component :is="n[2]" class="ic"/><span>{{n[1]}}</span></RouterLink></template></nav></template>
