<script setup>
import {Play,Pause,Trash2,ChevronUp,ChevronDown} from 'lucide-vue-next'
import {quality,time} from '../../../shared/format/media.js'
import Cover from '../../library/components/Cover.vue'
import ArtistCredit from '../../library/components/ArtistCredit.vue'
import IconButton from '../../../shared/ui/IconButton.vue'
import QueueSummary from './QueueSummary.vue'
defineProps({queueLength:Number,queueView:Array,queuePosition:Number,index:Number,playing:Boolean,rollingSelection:Boolean,rollingTotal:Number})
const emit=defineEmits(['reset','play','move','remove'])
</script>
<template><div class="section-head"><div><div class="eyebrow">PLAYBACK QUEUE</div><div class="track-heading-line"><h1>播放队列</h1><span class="track-heading-count">{{queueLength}} 首</span></div><p>{{queueLength?`当前第 ${index<0?0:queuePosition+1} 首`:'等待播放的曲目'}}</p></div><button class="btn" :disabled="!queueLength" :title="queueLength&&index>=0?'清空队列并停止播放':'清空队列'" @click="emit('reset')">清空队列</button></div><div class="queue-large"><p v-if="queueView[0]?.position>0" class="muted small">之前 {{queueView[0].position}} 首歌曲</p><div v-for="{song,i,position} in queueView" :key="i" class="queue-row" :class="{'playing-row':index===i}"><IconButton :icon="index===i&&playing?Pause:Play" :label="(index===i&&playing?'暂停 ':'播放 ')+song.title" @click="emit('play',i,song.id)"/><Cover class="tiny" :cover="song.cover"/><div><strong>{{song.title}}</strong><small><ArtistCredit :track="song" live/> · {{quality(song)}}</small></div><span>{{time(song.duration)}}</span><IconButton :icon="ChevronUp" label="上移" :disabled="position===0" @click="emit('move',i,-1,song.id)"/><IconButton :icon="ChevronDown" label="下移" :disabled="position===queueLength-1" @click="emit('move',i,1,song.id)"/><IconButton :icon="Trash2" label="移除" @click="emit('remove',i,song.id)"/></div><QueueSummary :remaining="queueView.length?queueLength-queueView.at(-1).position-1:0" :total="rollingSelection?rollingTotal:null"/><p v-if="!queueLength" class="empty-state">播放队列为空</p></div></template>
