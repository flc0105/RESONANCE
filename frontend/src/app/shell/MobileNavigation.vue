<script setup>
import {useRoute} from 'vue-router'
import {playbackLink,replacePlaybackLink} from '../../features/playback/playback-context'
defineProps({mobile:Array})
const r=useRoute()
</script>
<template><nav class="mobile-nav"><RouterLink v-for="n in mobile" :key="n[0]" :to="playbackLink(r,n[0])" :replace="replacePlaybackLink(r,playbackLink(r,n[0]))" class="nav-item"><component :is="n[2]" class="ic"/><span>{{n[1]}}</span></RouterLink></nav></template>
