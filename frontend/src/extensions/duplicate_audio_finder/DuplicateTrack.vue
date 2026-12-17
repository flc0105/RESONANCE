<script setup>
import {computed} from 'vue'
import Cover from '../../features/library/components/Cover.vue'
import {quality,time,byteSize} from '../../shared/format/media.js'
import {Play,Info,FolderOpen} from 'lucide-vue-next'
import IconButton from '../../shared/ui/IconButton.vue'
const props=defineProps({row:{type:Object,required:true},libraryName:String})
const emit=defineEmits(['play'])
const t=computed(()=>props.row.track)
const folder=computed(()=>({path:'/folders',query:{library_id:t.value.library_id,path:t.value.rel.split('/').slice(0,-1).join('/')}}))
const names={identity:'Artist + Title',isrc:'ISRC',streaminfo:'STREAMINFO MD5',pcm:'实时 PCM MD5'}
const statuses={valid:'已取得',missing:'无有效值',conflict:'来源冲突',failed:'失败',unsupported:'不支持',stale:'已失效',pending:'待检查',unchecked:'未检查'}
const sources={tag:'Tag',mora:'mora Tag',external:'外置'}
</script>
<template>
  <div class="duplicate-track">
    <div class="duplicate-main">
      <Cover class="tiny duplicate-cover" :cover="t.cover"/>
      <div class="duplicate-identity"><strong>{{t.title}}</strong><small>{{t.artist}} · <RouterLink v-if="t.album_id" :to="'/albums/'+encodeURIComponent(t.album_id)">{{t.album}}</RouterLink><span v-else>{{t.album}}</span><template v-if="t.track"> · {{t.disc||1}}-{{t.track}}</template></small></div>
      <div class="duplicate-facts">
        <span class="duplicate-source">{{t.source||'Unknown'}}</span>
        <div class="duplicate-specs"><span>{{quality(t)}} · {{t.channels||'—'}} ch</span><small>{{time(t.duration)}} · {{byteSize(t.size)}}</small></div>
      </div>
      <div class="duplicate-actions"><IconButton :icon="Play" label="播放" :disabled="row.stale" @click="emit('play',t.id)"/><RouterLink class="icon-btn" :to="{path:'/info',query:{id:t.id}}" title="曲目信息" aria-label="曲目信息"><Info class="ic"/></RouterLink><RouterLink class="icon-btn" :to="folder" title="定位目录" aria-label="定位目录"><FolderOpen class="ic"/></RouterLink></div>
      <small class="duplicate-path muted">{{libraryName||t.library_id}} / {{t.rel}}</small>
      <details class="duplicate-evidence"><summary>证据详情<span v-if="row.stale" class="error-text"> · 已失效，请重新扫描</span><span v-else-if="row.checks.isrc.state==='conflict'" class="error-text"> · ISRC 冲突</span></summary>
        <dl><template v-for="(check,key) in row.checks" :key="key"><dt>{{names[key]}}</dt><dd><span>{{key==='streaminfo'&&check.state==='unchecked'&&row.streaminfo_md5?'仅读取':statuses[check.state]}}</span><span v-if="check.detail" class="muted"> · {{check.detail}}</span><template v-if="key==='isrc'"><div v-for="v in row.isrc" :key="v.source+v.value" class="mono">{{sources[v.source]}}: {{v.value}}</div></template><code v-if="key==='streaminfo'&&row.streaminfo_md5">{{row.streaminfo_md5}}</code><code v-if="key==='pcm'&&row.pcm_md5">{{row.pcm_md5}}</code></dd></template><template v-if="row.audio"><dt>实际音频规格</dt><dd>{{row.audio.rate}} Hz · {{row.audio.bits}} bit · {{row.audio.channels}} ch · {{row.audio.decoded_samples||row.audio.total_samples||'未知'}} samples</dd></template><template v-if="row.pcm_md5&&row.streaminfo_md5"><dt>声明与实证</dt><dd>{{row.pcm_md5===row.streaminfo_md5?'一致':'不一致'}}</dd></template></dl>
      </details>
    </div>
  </div>
</template>
<style scoped>
.duplicate-track{padding:10px 14px;min-width:0}
.duplicate-track+.duplicate-track{border-top:1px solid var(--line)}
.duplicate-main{
  display:grid;grid-template-columns:44px minmax(0,1fr) 214px 104px;
  grid-template-areas:"cover identity facts actions" ". path path path" ". evidence evidence evidence";
  align-items:center;gap:5px 12px;min-width:0
}
.duplicate-cover{grid-area:cover;width:44px;height:44px;border-radius:5px;align-self:center}
.duplicate-identity{grid-area:identity;display:grid;gap:3px;min-width:0;overflow-wrap:anywhere;line-height:1.4}
.duplicate-identity strong{font-size:13px;font-weight:600}
.duplicate-identity small,.duplicate-specs small{color:var(--muted);font-size:11px}
.duplicate-identity a{color:var(--text);text-decoration:underline;text-decoration-color:var(--line2);text-underline-offset:2px}
.duplicate-identity a:hover{color:var(--accent)}
.duplicate-facts{grid-area:facts;display:grid;grid-template-columns:64px minmax(0,1fr);align-items:center;gap:10px;min-width:0;font-size:12px;line-height:1.4;font-variant-numeric:tabular-nums}
.duplicate-source{color:var(--text);font-weight:600;font-size:12px;overflow-wrap:anywhere}
.duplicate-specs{display:grid;gap:3px;min-width:0;overflow-wrap:anywhere}
.duplicate-actions{grid-area:actions;display:grid;grid-template-columns:repeat(3,32px);gap:4px;align-items:center;justify-content:end;align-self:center}
.duplicate-actions :deep(.icon-btn){display:grid;place-items:center;box-sizing:border-box;width:32px;height:32px;min-width:32px;padding:0;line-height:1}
.duplicate-actions :deep(.ic){display:block;width:17px;height:17px}
.duplicate-path{grid-area:path;display:block;overflow-wrap:anywhere;font-size:11px;line-height:1.45;min-width:0}
.duplicate-evidence{grid-area:evidence;font-size:12px;min-width:0}
.duplicate-evidence summary{cursor:pointer;color:var(--muted);font-size:11px;width:fit-content;max-width:100%;overflow-wrap:anywhere}
.duplicate-evidence dl{display:grid;grid-template-columns:minmax(90px,145px) minmax(0,1fr);gap:6px 12px;margin:8px 0 0;padding:10px 12px;border:1px solid var(--line);border-radius:6px;background:color-mix(in srgb,var(--surface2) 30%,var(--surface));line-height:1.45}
.duplicate-evidence dt{color:var(--muted)}.duplicate-evidence dd{margin:0;overflow-wrap:anywhere;min-width:0}
.duplicate-evidence code{display:block;word-break:break-all;user-select:all}.duplicate-evidence .mono{user-select:all}
@container(max-width:620px){
  .duplicate-track{padding:10px}
  .duplicate-main{grid-template-columns:38px minmax(0,1fr) 104px;grid-template-areas:"cover identity identity" ". facts actions" ". path path" ". evidence evidence";gap:6px 9px}
  .duplicate-cover{width:38px;height:38px}
  .duplicate-facts{grid-template-columns:48px minmax(0,1fr);gap:8px}
  .duplicate-specs{gap:2px}
  .duplicate-evidence dl{padding:8px;grid-template-columns:minmax(68px,.8fr) minmax(0,1.2fr);gap:6px 8px}
  .duplicate-evidence dt{overflow-wrap:anywhere}
}
@container(max-width:350px){
  .duplicate-facts{grid-template-columns:minmax(0,1fr);gap:2px}
}
</style>
