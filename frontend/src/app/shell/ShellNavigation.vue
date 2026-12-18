<script setup>
import {useRoute} from 'vue-router'
import {version} from '../../../package.json'
import {AudioLines,Disc3} from 'lucide-vue-next'
import {playbackLink,replacePlaybackLink} from '../../features/playback/playback-context'
defineProps({groups:Array,l:Object,offline:Boolean,homePath:Function})
const r=useRoute()
</script>
<template><aside class="sidebar"><RouterLink class="brand" :to="homePath()"><div class="brand-mark"><AudioLines class="ic"/></div><div><strong>RES<span>ONANCE</span></strong><small>PERSONAL MUSIC LIBRARY</small></div></RouterLink><div class="sidebar-scroll"><template v-for="g in groups" :key="g.label"><div class="nav-label gap-top">{{g.label}}</div><RouterLink v-for="n in g.items" :key="n[0]" class="nav-item" :class="{'router-link-active':(n[0]==='/artists'||n[0]==='/composers')&&r.path.startsWith(n[0]+'/')}" :to="playbackLink(r,n[0])" :replace="replacePlaybackLink(r,playbackLink(r,n[0]))"><component :is="n[2]" class="ic"/><span>{{n[1]}}</span></RouterLink><template v-if="g.label==='PLAYLISTS'&&g.items.some(n=>n[0]==='/playlists')"><RouterLink v-for="pl in l.playlists" :key="pl.id" :to="'/playlists/'+pl.id" class="nav-item playlist-link"><Disc3 class="ic"/><span>{{pl.name}}</span></RouterLink></template></template></div><div class="sidebar-bottom"><div v-if="!offline" class="library-online"><span class="live-dot"/><div><strong>{{l.scan.running?'正在扫描':'音乐库'}}</strong><small>{{l.stats.libraries.filter(x=>x.online).length}} / {{l.stats.libraries.length}} 个目录在线</small></div></div><div class="preview-mark">RESONANCE <span>v{{version}}</span></div></div></aside></template>
