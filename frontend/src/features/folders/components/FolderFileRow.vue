<script setup>
import {Folder,FileAudio,File,ChevronRight,Ellipsis} from 'lucide-vue-next'
import {quality,time} from '../../../shared/format/media.js'
import {folderSummary} from '../folder-data.js'
import {byteSize} from '../../../shared/format/media.js'
defineProps({f:{type:Object,required:true},searchTerm:String,contextTarget:Boolean})
const emit=defineEmits(['open','menu'])
</script>
<template>
<div class="folder-file-row" :class="{'context-target':contextTarget}" data-context-hold @contextmenu.prevent="emit('menu',$event)">
                <button class="file-row plain-button" :disabled="!f.directory&&!f.track" @click="emit('open')"><component :is="f.directory?Folder:f.track?FileAudio:File" class="ic" :class="{'folder-icon':f.directory}"/><div><strong :title="f.name">{{f.name}}</strong><small v-if="searchTerm" :title="f.rel">{{f.rel}}</small><small v-if="f.track">{{quality(f.track)}} · {{time(f.track.duration)}} · {{byteSize(f.track.size)}}</small><small v-else-if="f.directory" :title="'包含子目录的已索引音乐总量'">{{folderSummary(f)}}</small><small v-else>未索引 / 附属文件</small></div><ChevronRight v-if="f.directory||f.track" class="ic"/></button>
                <button class="icon-btn folder-menu-trigger" :aria-label="f.name+' 更多操作'" @click="emit('menu',$event)"><Ellipsis class="ic"/></button>
              </div>
</template>
