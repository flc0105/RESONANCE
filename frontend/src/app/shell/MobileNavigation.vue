<script setup>
import {computed} from 'vue'
import {mobileRouteOwner} from '../mobile-navigation-preferences.js'
import {useRoute} from 'vue-router'
import {playbackLink,replacePlaybackLink} from '../../features/playback/playback-context'
const props=defineProps({mobile:Array,more:{type:Object,required:true}})
const r=useRoute()
const owner=computed(()=>mobileRouteOwner(r.path,props.mobile))
</script>
<template><nav class="mobile-nav"><template v-for="n in mobile" :key="n[0]"><a v-if="n[0]==='/menu'" :href="more.href()" class="nav-item" :class="{'router-link-active':more.active()}" :aria-current="more.active()?'page':undefined" @click="more.open"><component :is="n[2]" class="ic"/><span>{{n[1]}}</span></a><RouterLink v-else :to="playbackLink(r,n[0])" :replace="replacePlaybackLink(r,playbackLink(r,n[0]))" class="nav-item" active-class="mobile-router-active" exact-active-class="mobile-router-exact" :class="{'router-link-active':owner===n[0]}" :aria-label="n[3]||n[1]" :title="n[3]||n[1]"><component :is="n[2]" class="ic"/><span>{{n[1]}}</span></RouterLink></template></nav></template>

<style scoped>
.mobile-nav .nav-item{min-width:0}
.mobile-nav .nav-item span{display:block;flex:none;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
</style>
