<script setup>
import UiSearchField from '../../shared/ui/UiSearchField.vue'
import {computed} from 'vue'
import {AudioLines,Search,Sun,Moon,ChevronLeft,ChevronRight,PanelRightClose,PanelRightOpen,Wifi,WifiOff,RefreshCw} from 'lucide-vue-next'
import {theme,toggleTheme} from '../../shared/styles/theme'
import IconButton from '../../shared/ui/IconButton.vue'
const props=defineProps({offline:Boolean,homePath:Function,pageTitle:String,l:Object,canToggleRight:Boolean,isHome:Boolean,rightVisible:Boolean,switchMode:Function,searchControls:{type:Object,required:true},navigationHistory:{type:Object,required:true}})
const emit=defineEmits(['toggle-right'])
const {search,searchInput,searchOpen,searchArea,showSearch,closeSearch,find,clearSearchInput}=props.searchControls
const mode=computed(()=>theme.value==='light'||(theme.value==='system'&&!matchMedia('(prefers-color-scheme: dark)').matches))
</script>
<template><header class="topbar"><div class="top-left"><IconButton :icon="ChevronLeft" label="返回" @click="navigationHistory.back()"/><IconButton :icon="ChevronRight" label="前进" @click="navigationHistory.forward()"/><div class="crumb-top">{{offline?'Offline':'Music Library'}} / <b :title="pageTitle">{{pageTitle}}</b></div><RouterLink class="mobile-brand" :to="homePath()"><span class="brand-mark"><AudioLines class="ic"/></span>RESONANCE</RouterLink></div><div class="top-right"><div v-if="!offline" ref="searchArea" class="global-search" :class="{'search-open':searchOpen}"><IconButton :icon="Search" label="搜索音乐库" :active="searchOpen" :aria-expanded="searchOpen" @click="searchOpen?closeSearch():showSearch()"/><UiSearchField v-if="searchOpen" ref="searchInput" v-model="search" class="search-box live-search" layout="key" :input-attrs="{type:'search',maxlength:512,placeholder:'搜索音乐库','aria-label':'搜索音乐库'}" :submit-attrs="{class:'key search-submit','aria-label':'提交搜索'}" @input="clearSearchInput" @submit="find"/></div><IconButton v-if="!offline" class="global-scan" :class="{scanning:l.scan.running}" :icon="RefreshCw" :label="l.scan.running?'正在扫描：'+(l.scan.processed||0)+' 个文件':'扫描全部音乐库'" :disabled="l.scan.running" :aria-busy="l.scan.running" @click="l.start().catch(l.fail)"/><IconButton v-if="canToggleRight" class="rightbar-toggle" :class="{'home-panel-toggle':isHome}" :icon="rightVisible?PanelRightClose:PanelRightOpen" :label="rightVisible?'隐藏正在播放侧栏':'显示正在播放侧栏'" :aria-pressed="rightVisible" @click="emit('toggle-right')"/><IconButton :icon="mode?Moon:Sun" label="切换主题" @click="toggleTheme()"/><IconButton v-if="switchMode" class="offline-mode-toggle" :icon="offline?WifiOff:Wifi" :label="offline?'返回 Online':'进入 Offline'" @click="switchMode"/><RouterLink v-if="!offline" aria-label="设置" class="avatar" to="/settings">A</RouterLink></div></header></template>
<style scoped>
/* Desktop search replaces its icon in the header row; mobile keeps the popover. */
.global-scan{flex-shrink:0}
.global-scan.scanning :deep(.ic){animation:scan-rotate 1.4s linear infinite}
@keyframes scan-rotate{to{transform:rotate(360deg)}}
@media(prefers-reduced-motion:reduce){.global-scan.scanning :deep(.ic){animation:none}}
.global-search{position:relative;flex:none;display:flex;align-items:center}
.live-app .global-search :deep(.search-submit){display:inline-flex;align-items:center;justify-content:center}
@media(min-width:741px){
 .top-right{min-width:0;flex-shrink:0;max-width:calc(100% - 85px)}
 .top-right>.avatar{flex-shrink:0}
 .global-search.search-open{flex:0 1 250px;min-width:0}
 .global-search.search-open>.icon-btn{display:none}
 .live-app .global-search .live-search{position:static;width:250px;max-width:100%;padding:0 10px}
}
@media(max-width:740px){.top-right{min-width:0;gap:5px}.top-right .icon-btn{flex-shrink:0}.live-app .topbar{position:relative}.global-search{position:static}.live-app .global-search .live-search{position:absolute;top:calc(100% + 5px);right:10px;left:10px;width:auto;height:40px;padding:0 10px;z-index:30;box-shadow:0 8px 24px #0003;background:var(--surface);border-color:var(--line2)}}
@media(max-width:360px){.topbar .mobile-brand{font-size:11px;gap:5px}.top-right{gap:2px}.top-right .icon-btn{padding:4px}}

</style>
