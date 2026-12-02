<script setup>
import {getWorkspace} from '../workspace'
import {trackInfoFields} from '../track-info'
import {observeOutput,describeBrowser,describeOutput} from '../audio-diagnostics'
import LyricTools from '../components/LyricTools.vue'
import PlaybackBackdrop from '../components/PlaybackBackdrop.vue'
import {coverBlur} from '../theme'
import {ref,computed,watch,nextTick,onMounted,onUnmounted} from 'vue';import QualitySelector from '../components/QualitySelector.vue';import {streamLabel,fileSize} from '../stream-quality';import {useRoute,useRouter} from 'vue-router';import {playbackLink,playbackTarget,inspectedId} from '../playback-context';import {FileAudio,Server,Wifi,Globe,Headphones,MicVocal,ListPlus,Heart,Languages,Trash2,Play,RefreshCw,Disc3,Info,AudioLines} from 'lucide-vue-next';import {usePlayer} from '../stores/player';import {useLibrary} from '../stores/library';import {api,quality,time} from '../api';import Cover from '../components/Cover.vue';import PlayerControls from '../components/PlayerControls.vue';import SeekBar from '../components/SeekBar.vue';import IconButton from '../components/IconButton.vue';import UiActionMenu from '../components/ui/UiActionMenu.vue';import TrackCollectionActions from '../components/TrackCollectionActions.vue'
const workspace=getWorkspace(),offline=!workspace.online,homePath=workspace.homePath;const p=usePlayer(),l=useLibrary(),r=useRoute(),router=useRouter();const mode=computed(()=>r.path.slice(1));const target=computed(()=>mode.value==='queue'?null:playbackTarget(r,p.current));const explicit=computed(()=>inspectedId(r));const isCurrent=computed(()=>Boolean(target.value&&target.value===p.current?.id));const details=ref(null),lyrics=ref({lines:[]}),err=ref(''),offset=ref(0),loadedLyricId=ref(null),follow=ref(true),translation=ref(true),isMobileLyrics=ref(matchMedia('(max-width:740px)').matches),scroller=ref(null),panel=ref(null);let serial=0;const t=computed(()=>details.value?.id===target.value?details.value:target.value===p.current?.id?p.current:null);const active=computed(()=>{if(!isCurrent.value)return -1;let a=lyrics.value.lines||[],x=(p.position+offset.value)*1000,lo=0,hi=a.length-1,result=-1;while(lo<=hi){let m=(lo+hi)>>1;if(a[m].time_ms<=x){result=m;lo=m+1}else hi=m-1}return result});
const artistCover=ref(null),showArtistCover=ref(false)
watch([target,mode],async ([id,view],_,onCleanup)=>{
  artistCover.value=null;showArtistCover.value=false
  if(offline||view!=='now-playing'||!id)return
  const controller=new AbortController()
  onCleanup(()=>controller.abort())
  try{
    const result=await api('/tracks/'+encodeURIComponent(id)+'/artist-cover','GET',undefined,controller.signal)
    if(!controller.signal.aborted&&target.value===id&&mode.value===view)artistCover.value=result.cover||null
  }catch{/* An unavailable avatar leaves the normal album cover. */}
},{immediate:true})
function toggleArtistCover(){if(mode.value==='now-playing'&&artistCover.value)showArtistCover.value=!showArtistCover.value}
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
const collectionActions=computed(()=>!offline&&t.value?[{key:'favorite',label:l.favorites.includes(t.value.id)?'取消收藏':'收藏',icon:Heart,checked:l.favorites.includes(t.value.id),disabled:!!l.favoriteBusy[t.value.id]},{key:'playlist',label:'添加至歌单',icon:ListPlus}]:[])
const lyricActions=computed(()=>[{key:'translation',label:'译文',icon:Languages,checked:translation.value},...collectionActions.value])
const canManageFlac=computed(()=>!offline&&t.value?.codec==='FLAC'&&t.value.available!==0)
const infoActions=computed(()=>[...collectionActions.value,...(canManageFlac.value?[{key:'flac',label:'管理 FLAC',icon:FileAudio}]:[])])
function collectionAction(key){
  if(offline||!t.value)return
  if(key==='favorite'&&!l.favoriteBusy[t.value.id])l.toggleFavorite(t.value.id)
  else if(key==='playlist')l.choose([t.value])
}
function lyricAction(key){if(key==='translation')translation.value=!translation.value;else collectionAction(key)}
function infoAction(key){if(key==='flac'&&canManageFlac.value)router.push({path:'/flac-manager',query:{scope:'track',id:t.value.id}});else collectionAction(key)}

watch([target,mode,explicit],load,{immediate:true});watch([target,mode],()=>nextTick(()=>{if(panel.value)panel.value.scrollTop=0;if(scroller.value)scroller.value.scrollTop=0}));
function scroll(){
  if(!follow.value||!scroller.value||active.value<0)return
  const box=scroller.value,el=box.querySelector('[data-active="true"]')
  if(el)box.scrollTo({top:Math.max(0,el.getBoundingClientRect().top-box.getBoundingClientRect().top+box.scrollTop-box.clientHeight*.35),behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})
}
watch([active,follow,lyrics],()=>nextTick(scroll))
watch(translation,()=>{if(isMobileLyrics.value)nextTick(scroll)})
let lyricLayoutMedia
function lyricLayoutChanged(event){isMobileLyrics.value=event.matches;if(mode.value==='lyrics')nextTick(()=>{if(panel.value)panel.value.scrollTop=0;if(scroller.value)scroller.value.scrollTop=0;scroll()})}
onMounted(()=>{lyricLayoutMedia=matchMedia('(max-width:740px)');lyricLayoutMedia.addEventListener('change',lyricLayoutChanged)})
onUnmounted(()=>lyricLayoutMedia?.removeEventListener('change',lyricLayoutChanged))
function seekLine(v){if(!isCurrent.value)return;p.seek(Math.max(0,v.time_ms/1000-offset.value));follow.value=true}
const tabs=[['/now-playing','封面',Disc3],['/lyrics','同步歌词',MicVocal],['/info','曲目信息',Info],['/signal','Signal Path',AudioLines]];const fields=computed(()=>trackInfoFields(t.value,l.counts[t.value?.id]||0));const resource=computed(()=>isCurrent.value?p.resource:null);const outputProbe=ref(null);const steps=computed(()=>{const x=resource.value,b=p.browser,ss=x?.stream;return [[FileAudio,'SOURCE',streamLabel(x?.source||t.value),fileSize(x?.source?.size??t.value?.size)],[Server,x?.mode==='local'||x?.transport==='temporary'?'LOCAL':'SERVER',x?.reason||(isCurrent.value?p.preparation||'尚未准备':'尚未播放'),x?.mode==='local'?'IndexedDB · Offline Download':x?.transport==='temporary'?'IndexedDB · Playback Cache':x?.mode==='transcoded'?'FFmpeg · 完整文件缓存 · HTTP Range':x?'原始文件 · HTTP Range':'未检测'],[Wifi,'STREAM',streamLabel(ss),ss?`${fileSize(ss.size)} · ${ss.rate||'未知'} Hz · ${ss.channels||'未知'} ch${ss.bitrate?' · '+Math.round(ss.bitrate/1000)+' kbps':''}`:'实际媒体资源尚未就绪'],[Globe,'BROWSER',isCurrent.value&&ss?'HTMLAudioElement':'未激活',isCurrent.value&&ss?`${describeBrowser(b,p.playing)} · ReadyState ${b.ready}`:'未检测'],[Headphones,'OUTPUT',isCurrent.value?b.output:'未检测',isCurrent.value?describeOutput(outputProbe.value,ss?.rate,b.deviceKnown):'未检测']]});
let outputObserver
function refreshOutput(force=true){if(p.canProbeOutput())p.detectOutput();outputObserver?.refresh(force)}
watch([mode,isCurrent],([view,current],_,onCleanup)=>{
 outputProbe.value=null
 if(view!=='signal'||!current)return
 const observer=observeOutput(result=>{outputProbe.value=result},()=>p.canProbeOutput())
 outputObserver=observer
 onCleanup(()=>{observer.dispose();outputObserver=null})
 refreshOutput(false)
},{immediate:true});
watch([()=>p.playing,()=>p.loading],()=>{
 if(outputObserver&&p.canProbeOutput())refreshOutput(false)
});

</script>
<template><section class="view runtime-view" :id="mode" :class="{'playback-view':mode!=='queue'}"><template v-if="mode==='queue'"><div class="section-head"><div><div class="eyebrow">PLAYBACK QUEUE</div><div class="track-heading-line"><h1>播放队列</h1><span class="track-heading-count">{{p.queue.length}} 首</span></div><p>{{p.queue.length?`当前第 ${p.index+1} 首`:'等待播放的曲目'}}</p></div><button class="btn" @click="p.reset()">清空队列</button></div><div class="queue-large"><div v-for="(song,i) in p.queue" :key="i" class="queue-row" :class="{'playing-row':p.index===i}"><IconButton :icon="Play" :label="'播放 '+song.title" @click="p.select(i)"/><Cover class="tiny" :cover="song.cover"/><div><strong>{{song.title}}</strong><small>{{song.artist}} · {{quality(song)}}</small></div><span>{{time(song.duration)}}</span><IconButton :icon="ChevronUp" label="上移" :disabled="i===0" @click="p.move(i,-1)"/><IconButton :icon="ChevronDown" label="下移" :disabled="i===p.queue.length-1" @click="p.move(i,1)"/><IconButton :icon="Trash2" label="移除" @click="p.remove(i)"/></div><p v-if="!p.queue.length" class="empty-state">播放队列为空</p></div></template><template v-else><div class="playback-heading"><div class="breadcrumb">PLAYBACK / <span>{{t?.title||'Now Playing'}}</span></div><nav class="playback-switcher" aria-label="播放详情"><RouterLink v-for="tab in tabs" :key="tab[0]" :to="playbackLink(r,tab[0])" class="icon-btn" :title="tab[1]" :aria-label="tab[1]"><component :is="tab[2]" class="ic"/></RouterLink></nav></div><div ref="panel" class="playback-panel" :class="['is-'+mode,{'has-track':!!t,'is-empty':!t}]"><div v-if="err" class="notice error-text playback-error">{{err}}</div><div v-if="!target" class="playback-placeholder empty-state"><h2>未选择曲目</h2><p>{{offline?'从下载选择一首曲目开始播放。':'从音乐库选择一首曲目开始播放。'}}</p><RouterLink class="btn primary" :to="homePath()">{{offline?'浏览下载':'浏览音乐库'}}</RouterLink></div><div v-else-if="!t&&!err" class="playback-placeholder empty-state">正在加载曲目…</div><template v-else-if="mode==='now-playing'&&t"><div class="now-stage" :class="{'with-cover-blur':coverBlur&&t.cover}"><PlaybackBackdrop v-if="coverBlur&&t.cover" :cover="t.cover"/><button v-if="artistCover" type="button" class="now-cover now-cover-toggle" :title="showArtistCover?'显示专辑封面':'显示艺术家头像'" :aria-label="showArtistCover?'显示专辑封面':'显示艺术家头像'" @click="toggleArtistCover"><Cover :cover="showArtistCover?artistCover:t?.cover" :alt="showArtistCover?'艺术家头像':'专辑封面'"/></button><Cover v-else class="now-cover" :cover="t?.cover"/><div class="now-body"><div class="now-title"><div class="eyebrow">{{isCurrent?'NOW PLAYING':'TRACK PREVIEW'}}</div><h1>{{t?.title}}</h1><p>{{t?.artist}}</p><div class="quality-line"><span class="pill">{{t?.source}}</span><span class="pill accent-pill">{{quality(t)}}</span></div></div><template v-if="isCurrent"><SeekBar large/><PlayerControls large/></template><button v-else class="btn primary preview-play" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目</button><div class="now-actions"><RouterLink :to="playbackLink(r,'/lyrics')"><MicVocal class="ic"/>同步歌词</RouterLink><button v-if="!offline" type="button" class="plain-button now-playlist" @click="l.choose([t])"><ListPlus class="ic"/>添加到歌单</button><TrackCollectionActions :track="t" link only="favorite"/></div></div></div></template><template v-else-if="mode==='lyrics'&&t">
  <div v-if="isMobileLyrics" class="lyrics-workspace" :class="{'with-cover-blur':coverBlur&&t.cover}">
    <PlaybackBackdrop v-if="coverBlur&&t.cover" :cover="t.cover"/>
    <div class="lyrics-stage">
      <div class="lyric-left">
        <Cover class="lyric-cover" :cover="t?.cover"/>
        <div class="lyric-song-text"><h1 :title="t?.title">{{t?.title}}</h1><p :title="t?.artist">{{t?.artist}}</p></div>
        <div class="lyric-meta-actions"><div class="quality-line"><span v-if="t?.source" class="pill">{{t.source}}</span><span class="pill">{{quality(t)}}</span></div></div>
        <button v-if="!isCurrent" class="btn primary preview-play" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目以同步歌词</button>
        <div class="lyric-source"><MicVocal class="ic"/>{{lyrics.mode==='sidecar'?'同目录 LRC':lyrics.mode==='directory'?'独立目录 LRC':lyrics.mode==='temporary'?'在线歌词 · 临时使用':'未匹配歌词'}}</div>
      </div>
      <div class="lyric-right"><div ref="scroller" class="lyric-lines live-lyrics" @wheel.passive="follow=false" @touchmove.passive="follow=false"><button v-for="(line,i) in lyrics.lines" :key="i" type="button" class="lyric-line plain-button" :class="i===active?'current':i<active?'past':'future'" :data-active="i===active" :disabled="!isCurrent" @click="seekLine(line)"><b>{{line.text||'···'}}</b><small v-if="translation&&line.translation">{{line.translation}}</small></button><p v-if="!lyrics.lines?.length" class="empty-state">{{offline?'此曲目未下载同步歌词。':'未找到同步歌词。'}}</p></div></div>
    </div>
    <LyricTools :track="t" floating :follow="follow" :items="lyricActions" :offset="offset" :offset-disabled="loadedLyricId!==target" @apply="applyOnlineLyrics" @toggle-follow="follow=!follow" @select="lyricAction" @adjust-offset="adjustOffset"/>
  </div>
  <div v-else class="lyrics-stage" :class="{'with-cover-blur':coverBlur&&t.cover}"><PlaybackBackdrop v-if="coverBlur&&t.cover" :cover="t.cover"/><div class="lyric-left"><Cover class="lyric-cover" :cover="t?.cover"/><h1>{{t?.title}}</h1><p>{{t?.artist}}</p><div class="quality-line"><span class="pill">{{t?.source}}</span><span class="pill">{{quality(t)}}</span></div><button v-if="!isCurrent" class="btn primary preview-play" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目以同步歌词</button><div class="lyric-source"><MicVocal class="ic"/>{{lyrics.mode==='sidecar'?'同目录 LRC':lyrics.mode==='directory'?'独立目录 LRC':lyrics.mode==='temporary'?'在线歌词 · 临时使用':'未匹配歌词'}}</div></div><div class="lyric-right"><div class="lyric-header"><span>SYNCED LYRICS</span><LyricTools :track="t" :follow="follow" :items="lyricActions" :offset="offset" :offset-disabled="loadedLyricId!==target" @apply="applyOnlineLyrics" @toggle-follow="follow=!follow" @select="lyricAction" @adjust-offset="adjustOffset"/></div><div ref="scroller" class="lyric-lines live-lyrics" @wheel="follow=false" @touchstart.passive="follow=false"><button v-for="(line,i) in lyrics.lines" :key="i" type="button" class="lyric-line plain-button" :class="i===active?'current':i<active?'past':'future'" :data-active="i===active" :disabled="!isCurrent" @click="seekLine(line)"><b>{{line.text||'···'}}</b><small v-if="translation&&line.translation">{{line.translation}}</small></button><p v-if="!lyrics.lines?.length" class="empty-state">{{offline?'此曲目未下载同步歌词。':'未找到同步歌词。'}}</p></div></div></div>
</template><template v-else-if="mode==='info'&&t"><div class="info-hero"><Cover class="hero-art" :cover="t.cover"/><div><div class="eyebrow">TRACK INFORMATION</div><h1>{{t.title}}</h1><p>{{t.artist}} · {{t.album}}</p><div class="info-actions"><span class="pill accent-pill">{{quality(t)}}</span><button v-if="!isCurrent" class="btn" :disabled="t.available===0" @click="playInspected"><Play class="ic"/>播放此曲目</button><UiActionMenu v-if="infoActions.length" outlined :items="infoActions" label="更多操作" @select="infoAction"/></div></div></div><div class="panel"><div class="panel-title">基础元数据</div><dl class="kv"><div v-for="(v,k) in fields" :key="k"><dt>{{k}}</dt><dd>{{v===0?0:v||'—'}}</dd></div></dl></div><div v-if="details?.tags" class="panel"><div class="panel-title">原始标签</div><dl class="kv"><div v-for="(row,i) in details.tags" :key="i"><dt>{{row[0]}}</dt><dd>{{row[1]}}</dd></div></dl></div></template><template v-else-if="mode==='signal'&&t"><div class="section-head"><div><div class="eyebrow">AUDIO SIGNAL PATH</div><h1>音频链路</h1><p>{{isCurrent?'查看当前播放的音频规格':offline?'已下载曲目的音频规格 · 尚未播放':'原始音频规格 · 尚未播放'}}</p></div></div><div class="signal-layout"><div class="panel signal-panel"><div v-for="(step,i) in steps" :key="i" class="signal-step"><div class="step-icon" :class="i===0||(resource&&i<3)?'good':'neutral'"><component :is="step[0]" class="ic"/></div><div><small>0{{i+1}} · {{step[1]}}</small><strong>{{step[2]}}</strong><p>{{step[3]}}</p></div><IconButton v-if="step[1]==='OUTPUT'&&isCurrent" class="signal-refresh" :icon="RefreshCw" label="刷新输出设备" @click="refreshOutput()"/></div><div class="notice">Bit-perfect：未验证。Web 无法可靠确认实际 DAC 输出。</div></div><div class="panel"><div class="panel-title">音质</div><QualitySelector/><p v-if="offline" class="note-small">使用已下载文件的实际规格。</p><template v-if="resource?.stream"><dl class="kv"><div><dt>原始文件</dt><dd>{{fileSize(resource.source.size)}}</dd></div><div><dt>传输文件</dt><dd>{{fileSize(resource.stream.size)}}</dd></div><div><dt>体积变化</dt><dd>{{resource.source.size?(resource.stream.size<=resource.source.size?'减少 ':'增加 ')+Math.abs((1-resource.stream.size/resource.source.size)*100).toFixed(1)+'%':'未知'}}</dd></div><div><dt>缓存</dt><dd>{{resource.mode==='local'?'离线下载':resource.transport==='temporary'?'播放缓存':resource.mode==='transcoded'?(resource.cache_hit?'命中缓存':'已转码完成'):'无需转码'}}</dd></div></dl></template></div></div></template></div></template></section></template>

<style scoped>
.now-cover-toggle{display:block;padding:0;border:0;background:transparent;cursor:pointer;overflow:hidden}
.now-cover-toggle :deep(.art){display:block;width:100%;height:100%;border-radius:inherit}
.now-cover-toggle :deep(.cover-empty){display:flex}
.now-playlist{display:inline-flex;align-items:center;gap:5px;color:inherit;font:inherit}
.with-cover-blur{position:relative;isolation:isolate}
.with-cover-blur :deep(.quality-line .pill:not(.accent-pill)),.with-cover-blur :deep(.online-lyrics-trigger){background:color-mix(in srgb,var(--surface2) 38%,transparent);border-color:color-mix(in srgb,var(--line2) 65%,transparent)}
.with-cover-blur :deep(.online-lyrics-trigger:hover){background:color-mix(in srgb,var(--surface2) 60%,transparent)}
.lyric-header>span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.signal-step>div:nth-child(2){flex:1;min-width:0}.signal-refresh{flex:none;margin-left:auto;align-self:center}
</style>
