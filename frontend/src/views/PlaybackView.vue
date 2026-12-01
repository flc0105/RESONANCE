<script setup>
import {getWorkspace} from '../workspace'
import {trackInfoFields} from '../track-info'
import {observeOutput,describeBrowser,describeOutput} from '../audio-diagnostics'
import OnlineLyricsDialog from '../components/OnlineLyricsDialog.vue'
import {ref,computed,watch,nextTick,onMounted,onUnmounted} from 'vue';import QualitySelector from '../components/QualitySelector.vue';import {streamLabel,fileSize} from '../stream-quality';import {useRoute,useRouter} from 'vue-router';import {playbackLink,playbackTarget,inspectedId} from '../playback-context';import {AudioLines,FileAudio,Server,Wifi,Globe,Headphones,MicVocal,ListPlus,Heart,Languages,ChevronUp,ChevronDown,Trash2,Play,Minus,Plus,LocateFixed,RefreshCw} from 'lucide-vue-next';import {usePlayer} from '../stores/player';import {useLibrary} from '../stores/library';import {api,quality,time} from '../api';import Cover from '../components/Cover.vue';import PlayerControls from '../components/PlayerControls.vue';import SeekBar from '../components/SeekBar.vue';import IconButton from '../components/IconButton.vue';import UiActionMenu from '../components/ui/UiActionMenu.vue';import TrackCollectionActions from '../components/TrackCollectionActions.vue'
const workspace=getWorkspace(),offline=!workspace.online,homePath=workspace.homePath;const p=usePlayer(),l=useLibrary(),r=useRoute(),router=useRouter();const mode=computed(()=>r.path.slice(1));const target=computed(()=>mode.value==='queue'?null:playbackTarget(r,p.current));const explicit=computed(()=>inspectedId(r));const isCurrent=computed(()=>Boolean(target.value&&target.value===p.current?.id));const details=ref(null),lyrics=ref({lines:[]}),err=ref(''),offset=ref(0),loadedLyricId=ref(null),follow=ref(true),translation=ref(true),toolsExpanded=ref(true),isMobileLyrics=ref(matchMedia('(max-width:740px)').matches),scroller=ref(null),panel=ref(null),lyricViewport=ref(null);let serial=0;const t=computed(()=>details.value?.id===target.value?details.value:target.value===p.current?.id?p.current:null);const active=computed(()=>{if(!isCurrent.value)return -1;let a=lyrics.value.lines||[],x=(p.position+offset.value)*1000,lo=0,hi=a.length-1,result=-1;while(lo<=hi){let m=(lo+hi)>>1;if(a[m].time_ms<=x){result=m;lo=m+1}else hi=m-1}return result});
function showLyrics(id,data){lyrics.value=data;offset.value=(data.offset_ms||0)/1000;loadedLyricId.value=id}
async function load(){
  const n=++serial,id=target.value;err.value='';if(details.value?.id!==id)details.value=null
  lyrics.value={lines:[]};offset.value=0;loadedLyricId.value=null;follow.value=true;if(!id)return
  try{
    if((explicit.value||mode.value==='info')&&details.value?.id!==id){const d=await workspace.details(id,api);if(n!==serial)return;details.value=d}
    if(mode.value==='lyrics'){
      const d=p.lyricOverride?.id===id?p.lyricOverride.data:await workspace.lyrics(id,api)
      if(n===serial)showLyrics(id,d)
    }
  }catch(e){if(n===serial)err.value=e.message}
}
function applyOnlineLyrics(data){
  const id=target.value;if(!id)return;++serial
  const adjusted={...data,offset_ms:loadedLyricId.value===id?Math.round(offset.value*1000):(data.offset_ms||0)}
  p.lyricOverride={id,data:adjusted};showLyrics(id,adjusted);follow.value=true;err.value=''
}
function adjustOffset(delta){
  const id=target.value;if(!id||loadedLyricId.value!==id)return
  offset.value+=delta
  const ms=Math.round(offset.value*1000)
  if(p.lyricOverride?.id===id)p.lyricOverride={id,data:{...p.lyricOverride.data,offset_ms:ms}}
  workspace.saveLyricOffset?.(id,ms,api).catch(e=>l.fail(new Error('歌词偏移保存失败：'+e.message)))
}
function playInspected(){if(!t.value||t.value.available===0)return;p.playList([t.value]);router.replace({path:r.path,query:{}})}
const lyricActions=computed(()=>[
  {key:'translation',label:'译文',icon:Languages,checked:translation.value},
  {key:'follow',label:'恢复跟随',icon:LocateFixed,disabled:follow.value},
  ...(!offline&&t.value?[{key:'favorite',label:l.favorites.includes(t.value.id)?'取消收藏':'收藏',icon:Heart,checked:l.favorites.includes(t.value.id),disabled:!!l.favoriteBusy[t.value.id]},{key:'playlist',label:'添加至歌单',icon:ListPlus}]:[])
])
function lyricAction(key){
  if(key==='translation')translation.value=!translation.value
  else if(key==='follow')follow.value=true
  else if(!offline&&t.value){if(key==='favorite'&&!l.favoriteBusy[t.value.id])l.toggleFavorite(t.value.id);else if(key==='playlist')l.choose([t.value])}
}


watch([target,mode,explicit],load,{immediate:true});watch([target,mode],()=>nextTick(()=>{if(panel.value)panel.value.scrollTop=0;if(lyricViewport.value)lyricViewport.value.scrollTop=0}));function mobileLyrics(){return isMobileLyrics.value}
function pauseLyricFollow(){if(mode.value==='lyrics'&&mobileLyrics())follow.value=false}
function scroll(){
  if(!follow.value||!scroller.value||active.value<0)return
  const box=mobileLyrics()?lyricViewport.value:scroller.value,el=scroller.value.querySelector('[data-active="true"]')
  if(box&&el)box.scrollTo({top:Math.max(0,el.getBoundingClientRect().top-box.getBoundingClientRect().top+box.scrollTop-box.clientHeight*.35),behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})
}
watch([active,follow,lyrics],()=>nextTick(scroll))
watch(translation,()=>{if(isMobileLyrics.value)nextTick(scroll)})
watch(toolsExpanded,()=>{if(isMobileLyrics.value)nextTick(scroll)})
let lyricLayoutMedia
function lyricLayoutChanged(event){isMobileLyrics.value=event.matches;if(mode.value==='lyrics')nextTick(()=>{if(panel.value)panel.value.scrollTop=0;if(lyricViewport.value)lyricViewport.value.scrollTop=0;if(scroller.value)scroller.value.scrollTop=0;scroll()})}
onMounted(()=>{lyricLayoutMedia=matchMedia('(max-width:740px)');lyricLayoutMedia.addEventListener('change',lyricLayoutChanged)})
onUnmounted(()=>lyricLayoutMedia?.removeEventListener('change',lyricLayoutChanged))
function seekLine(v){if(!isCurrent.value)return;p.seek(Math.max(0,v.time_ms/1000-offset.value));follow.value=true}
const tabs=[['/now-playing','封面'],['/lyrics','同步歌词'],['/info','曲目信息'],['/signal','Signal Path']];const fields=computed(()=>trackInfoFields(t.value,l.counts[t.value?.id]||0));const resource=computed(()=>isCurrent.value?p.resource:null);const outputProbe=ref(null);const steps=computed(()=>{const x=resource.value,b=p.browser,ss=x?.stream;return [[FileAudio,'SOURCE',streamLabel(x?.source||t.value),fileSize(x?.source?.size??t.value?.size)],[Server,x?.mode==='local'||x?.transport==='temporary'?'LOCAL':'SERVER',x?.reason||(isCurrent.value?p.preparation||'尚未准备':'尚未播放'),x?.mode==='local'?'IndexedDB · Offline Download':x?.transport==='temporary'?'IndexedDB · Playback Cache':x?.mode==='transcoded'?'FFmpeg · 完整文件缓存 · HTTP Range':x?'原始文件 · HTTP Range':'未检测'],[Wifi,'STREAM',streamLabel(ss),ss?`${fileSize(ss.size)} · ${ss.rate||'未知'} Hz · ${ss.channels||'未知'} ch${ss.bitrate?' · '+Math.round(ss.bitrate/1000)+' kbps':''}`:'实际媒体资源尚未就绪'],[Globe,'BROWSER',isCurrent.value&&ss?'HTMLAudioElement':'未激活',isCurrent.value&&ss?`${describeBrowser(b,p.playing)} · ReadyState ${b.ready}`:'未检测'],[Headphones,'OUTPUT',isCurrent.value?b.output:'未检测',isCurrent.value?describeOutput(outputProbe.value,ss?.rate,b.deviceKnown):'未检测']]});
let outputObserver
function refreshOutput(){p.detectOutput();outputObserver?.refresh()}
watch([mode,isCurrent],([view,current],_,onCleanup)=>{
 outputProbe.value=null
 if(view!=='signal'||!current)return
 const observer=observeOutput(result=>{outputProbe.value=result})
 outputObserver=observer
 onCleanup(()=>{observer.dispose();outputObserver=null})
 refreshOutput()
},{immediate:true});

</script>
<template><section class="view runtime-view" :id="mode" :class="{'playback-view':mode!=='queue'}"><template v-if="mode==='queue'"><div class="section-head"><div><div class="eyebrow">PLAYBACK</div><h1>播放队列</h1><p>{{p.queue.length}} 首 · 当前 {{p.index+1}}</p></div><button class="btn" @click="p.reset()">清空队列</button></div><div class="queue-large"><div v-for="(song,i) in p.queue" :key="i" class="queue-row" :class="{'playing-row':p.index===i}"><IconButton :icon="Play" :label="'播放 '+song.title" @click="p.select(i)"/><Cover class="tiny" :cover="song.cover"/><div><strong>{{song.title}}</strong><small>{{song.artist}} · {{quality(song)}}</small></div><span>{{time(song.duration)}}</span><IconButton :icon="ChevronUp" label="上移" :disabled="i===0" @click="p.move(i,-1)"/><IconButton :icon="ChevronDown" label="下移" :disabled="i===p.queue.length-1" @click="p.move(i,1)"/><IconButton :icon="Trash2" label="移除" @click="p.remove(i)"/></div><p v-if="!p.queue.length" class="empty-state">播放队列为空</p></div></template><template v-else><div class="breadcrumb">PLAYBACK / <span>{{t?.title||'Now Playing'}}</span></div><div class="subtabs"><RouterLink v-for="tab in tabs" :key="tab[0]" :to="playbackLink(r,tab[0])">{{tab[1]}}</RouterLink></div><div ref="panel" class="playback-panel" :class="['is-'+mode,{'has-track':!!t,'is-empty':!t}]"><div v-if="err" class="notice error-text playback-error">{{err}}</div><div v-if="!target" class="playback-placeholder empty-state"><h2>未选择曲目</h2><p>{{offline?'从下载选择一首曲目开始播放。':'从音乐库选择一首曲目开始播放。'}}</p><RouterLink class="btn primary" :to="homePath()">{{offline?'浏览下载':'浏览音乐库'}}</RouterLink></div><div v-else-if="!t&&!err" class="playback-placeholder empty-state">正在加载曲目…</div><template v-else-if="mode==='now-playing'&&t"><div class="now-stage"><Cover class="now-cover" :cover="t?.cover"/><div class="now-body"><div class="now-title"><div class="eyebrow">{{isCurrent?'NOW PLAYING':'TRACK PREVIEW'}}</div><h1>{{t?.title}}</h1><p>{{t?.artist}}</p><div class="quality-line"><span class="pill">{{t?.source}}</span><span class="pill accent-pill">{{quality(t)}}</span></div></div><template v-if="isCurrent"><SeekBar large/><PlayerControls large><template #leading><TrackCollectionActions :track="t" compact only="favorite"/></template></PlayerControls></template><button v-else class="btn primary preview-play" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目</button><div class="now-actions"><RouterLink :to="playbackLink(r,'/lyrics')"><MicVocal class="ic"/>同步歌词</RouterLink><button v-if="!offline" type="button" class="plain-button now-playlist" @click="l.choose([t])"><ListPlus class="ic"/>添加到歌单</button><TrackCollectionActions v-if="!isCurrent" :track="t" compact only="favorite"/></div></div></div></template><template v-else-if="mode==='lyrics'&&t">
  <div v-if="isMobileLyrics" class="lyrics-workspace">
    <div ref="lyricViewport" class="lyrics-stage" @wheel.passive="pauseLyricFollow" @touchmove.passive="pauseLyricFollow">
      <div class="lyric-left">
        <Cover class="lyric-cover" :cover="t?.cover"/>
        <div class="lyric-song-text"><h1>{{t?.title}}</h1><p>{{t?.artist}}</p></div>
        <div class="lyric-meta-actions"><div class="quality-line"><span v-if="t?.source" class="pill">{{t.source}}</span><span class="pill">{{quality(t)}}</span></div></div>
        <button v-if="!isCurrent" class="btn primary preview-play" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目以同步歌词</button>
        <div class="lyric-source"><MicVocal class="ic"/>{{lyrics.mode==='sidecar'?'同目录 LRC':lyrics.mode==='directory'?'独立目录 LRC':lyrics.mode==='temporary'?'在线歌词 · 临时使用':'未匹配歌词'}}</div>
      </div>
      <div class="lyric-right"><div ref="scroller" class="lyric-lines live-lyrics" @wheel.passive="follow=false" @touchmove.passive="follow=false"><button v-for="(line,i) in lyrics.lines" :key="i" type="button" class="lyric-line plain-button" :class="i===active?'current':i<active?'past':'future'" :data-active="i===active" :disabled="!isCurrent" @click="seekLine(line)"><b>{{line.text||'···'}}</b><small v-if="translation&&line.translation">{{line.translation}}</small></button><p v-if="!lyrics.lines?.length" class="empty-state">{{offline?'此曲目未下载同步歌词。':'未找到同步歌词。'}}</p></div></div>
    </div>
    <div v-show="toolsExpanded" class="lyric-tools" role="toolbar" aria-label="歌词工具">
      <div class="lyric-tools-actions">
        <OnlineLyricsDialog :key="t.id" :track="t" compact @apply="applyOnlineLyrics"/>
        <button type="button" class="lyric-toggle" :class="{active:translation}" :aria-pressed="translation" title="显示或隐藏译文" @click="translation=!translation">译文</button>
        <IconButton :icon="LocateFixed" :active="follow" :aria-pressed="follow" :label="follow?'暂停跟随':'恢复跟随'" @click="follow=!follow"/><TrackCollectionActions :track="t" compact/>
      </div>
      <div class="lyric-offset-group" role="group" aria-label="歌词时间偏移"><IconButton :icon="Minus" label="延迟 0.25 秒" :disabled="loadedLyricId!==target" @click="adjustOffset(-.25)"/><output aria-label="当前歌词偏移" :title="'歌词偏移 '+offset.toFixed(2)+' 秒'">{{offset>0?'+':''}}{{offset.toFixed(2)}} s</output><IconButton :icon="Plus" label="提前 0.25 秒" :disabled="loadedLyricId!==target" @click="adjustOffset(.25)"/></div>
      <button type="button" class="icon-btn lyric-tools-collapse" aria-expanded="true" aria-label="收起歌词工具" title="收起歌词工具" @click="toolsExpanded=false"><ChevronDown class="ic"/></button>
    </div>
    <button v-if="!toolsExpanded" type="button" class="icon-btn lyric-tools-expand" aria-expanded="false" aria-label="展开歌词工具" title="展开歌词工具" @click="toolsExpanded=true"><ChevronUp class="ic"/></button>
  </div>
  <div v-else class="lyrics-stage"><div class="lyric-left"><Cover class="lyric-cover" :cover="t?.cover"/><h1>{{t?.title}}</h1><p>{{t?.artist}}</p><div class="quality-line"><span class="pill">{{t?.source}}</span><span class="pill">{{quality(t)}}</span></div><button v-if="!isCurrent" class="btn primary preview-play" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目以同步歌词</button><div class="lyric-source"><MicVocal class="ic"/>{{lyrics.mode==='sidecar'?'同目录 LRC':lyrics.mode==='directory'?'独立目录 LRC':lyrics.mode==='temporary'?'在线歌词 · 临时使用':'未匹配歌词'}}</div></div><div class="lyric-right"><div class="lyric-header"><span>SYNCED LYRICS</span><div class="lyric-header-actions"><OnlineLyricsDialog :key="t.id" :track="t" @apply="applyOnlineLyrics"/><UiActionMenu :items="lyricActions" label="歌词工具" @select="lyricAction"><template #footer><div class="desktop-lyric-offset" role="group" aria-label="歌词时间偏移"><IconButton :icon="Minus" role="menuitem" label="延迟 0.25 秒" :disabled="loadedLyricId!==target" @click="adjustOffset(-.25)"/><output aria-label="当前歌词偏移">{{offset>0?'+':''}}{{offset.toFixed(2)}} s</output><IconButton :icon="Plus" role="menuitem" label="提前 0.25 秒" :disabled="loadedLyricId!==target" @click="adjustOffset(.25)"/></div></template></UiActionMenu></div></div><div ref="scroller" class="lyric-lines live-lyrics" @wheel="follow=false" @touchstart.passive="follow=false"><button v-for="(line,i) in lyrics.lines" :key="i" type="button" class="lyric-line plain-button" :class="i===active?'current':i<active?'past':'future'" :data-active="i===active" :disabled="!isCurrent" @click="seekLine(line)"><b>{{line.text||'···'}}</b><small v-if="translation&&line.translation">{{line.translation}}</small></button><p v-if="!lyrics.lines?.length" class="empty-state">{{offline?'此曲目未下载同步歌词。':'未找到同步歌词。'}}</p></div></div></div>
</template><template v-else-if="mode==='info'&&t"><div class="info-hero"><Cover class="hero-art" :cover="t.cover"/><div><div class="eyebrow">TRACK INFORMATION</div><h1>{{t.title}}</h1><p>{{t.artist}} · {{t.album}}</p><div class="info-actions"><span class="pill accent-pill">{{quality(t)}}</span><button v-if="!isCurrent" class="btn" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目</button><TrackCollectionActions :track="t"/><RouterLink v-if="!offline&&t.codec==='FLAC'&&t.available!==0" class="btn" :to="{path:'/flac-manager',query:{scope:'track',id:t.id}}"><FileAudio class="ic"/>管理 FLAC</RouterLink></div></div></div><div class="panel"><div class="panel-title">基础元数据</div><dl class="kv"><div v-for="(v,k) in fields" :key="k"><dt>{{k}}</dt><dd>{{v===0?0:v||'—'}}</dd></div></dl></div><div v-if="details?.tags" class="panel"><div class="panel-title">原始标签</div><dl class="kv"><div v-for="(row,i) in details.tags" :key="i"><dt>{{row[0]}}</dt><dd>{{row[1]}}</dd></div></dl></div></template><template v-else-if="mode==='signal'&&t"><div class="section-head"><div><div class="eyebrow">AUDIO SIGNAL PATH</div><h1>音频链路</h1><p>{{isCurrent?'实际播放资源 · 不修改原始音频':offline?'所选曲目的下载规格 · 尚未播放此曲目':'所选曲目的原始规格 · 尚未播放此曲目'}}</p></div></div><div class="signal-layout"><div class="panel signal-panel"><div v-for="(step,i) in steps" :key="i" class="signal-step"><div class="step-icon" :class="i===0||(resource&&i<3)?'good':'neutral'"><component :is="step[0]" class="ic"/></div><div><small>0{{i+1}} · {{step[1]}}</small><strong>{{step[2]}}</strong><p>{{step[3]}}</p></div><IconButton v-if="step[1]==='OUTPUT'&&isCurrent" class="signal-refresh" :icon="RefreshCw" label="刷新输出设备" @click="refreshOutput()"/></div><div class="notice">Bit-perfect：未验证。Web 无法可靠确认实际 DAC 输出。</div></div><div class="panel"><div class="panel-title">音质</div><QualitySelector/><p v-if="offline" class="note-small">使用已下载文件的实际规格。</p><template v-if="resource?.stream"><dl class="kv"><div><dt>原始文件</dt><dd>{{fileSize(resource.source.size)}}</dd></div><div><dt>传输文件</dt><dd>{{fileSize(resource.stream.size)}}</dd></div><div><dt>体积变化</dt><dd>{{resource.source.size?(resource.stream.size<=resource.source.size?'减少 ':'增加 ')+Math.abs((1-resource.stream.size/resource.source.size)*100).toFixed(1)+'%':'未知'}}</dd></div><div><dt>缓存</dt><dd>{{resource.mode==='local'?'离线下载':resource.transport==='temporary'?'播放缓存':resource.mode==='transcoded'?(resource.cache_hit?'命中缓存':'已转码完成'):'无需转码'}}</dd></div></dl></template></div></div></template></div></template></section></template>

<style scoped>
.now-playlist{display:inline-flex;align-items:center;gap:5px;color:inherit;font:inherit}
.lyric-header-actions{display:flex;align-items:center;gap:8px;justify-self:end}
.desktop-lyric-offset{display:flex;align-items:center;justify-content:space-between;gap:4px;min-width:0}
.desktop-lyric-offset output{font-size:12px;font-variant-numeric:tabular-nums;white-space:nowrap}
.desktop-lyric-offset .icon-btn{flex:none;justify-content:center;min-width:32px;padding:5px}
@media(max-width:740px){.lyric-tools{flex-wrap:wrap;justify-content:flex-start}.lyric-tools-actions .track-collection-actions{display:inline-flex;flex-wrap:nowrap;gap:0;margin:0}.lyric-tools .favorite-action.liked{color:var(--accent)}}
.signal-step>div:nth-child(2){flex:1;min-width:0}.signal-refresh{flex:none;margin-left:auto;align-self:center}
</style>
