<script setup>
import {computed} from 'vue';import {useExtensions} from '../extensions/host.js';import {navigationGroups} from '../nav';import {ChevronRight} from 'lucide-vue-next'
const extensions=useExtensions()
const groups=computed(()=>navigationGroups(extensions.pages()))
</script>
<template><section class="view runtime-view" id="menu"><div class="section-head"><div><div class="eyebrow">MORE</div><h1>更多</h1></div></div><template v-for="g in groups" :key="g.label"><div class="eyebrow">{{g.label}}</div><div class="menu-links"><RouterLink v-for="n in g.items" :key="n[0]" :to="n[0]"><component :is="n[2]" class="ic"/><span>{{n[1]}}</span><ChevronRight class="ic"/></RouterLink></div></template></section></template>
