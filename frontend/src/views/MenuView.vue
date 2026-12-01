<script setup>
import {navigationGroups} from '../nav';import {ChevronRight} from 'lucide-vue-next'
const groups=navigationGroups()
</script>
<template><section class="view runtime-view" id="menu"><div class="section-head"><div><div class="eyebrow">RESONANCE</div><h1>更多</h1></div></div><template v-for="g in groups" :key="g.label"><div class="eyebrow">{{g.label}}</div><div class="menu-links"><RouterLink v-for="n in g.items" :key="n[0]" :to="n[0]"><component :is="n[2]" class="ic"/><span>{{n[1]}}</span><ChevronRight class="ic"/></RouterLink></div></template></section></template>
