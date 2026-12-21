<script setup>
import {computed,ref} from 'vue'
import NavigationSettingsDialog from './components/NavigationSettingsDialog.vue'
import HomeLayoutSettingsDialog from './components/HomeLayoutSettingsDialog.vue'
import MobileNavigationSettingsDialog from './components/MobileNavigationSettingsDialog.vue'
import {useRoute,useRouter} from 'vue-router'
import {settingsTabs,settingsSection,settingsLocation} from '../../app/settings-navigation.js'
import {getWorkspace} from '../../app/workspace'
import {seekBarStyle} from '../playback/waveform'
import TrackMergeDialog from '../library/components/TrackMergeDialog.vue'
import ArtistRulesSettings from './components/ArtistRulesSettings.vue'
import ArtistMergePreview from '../library/components/ArtistMergePreview.vue'
import UiDialog from '../../shared/ui/UiDialog.vue'
import ExtensionSettings from '../../extensions/ExtensionSettings.vue'
import UiTabs from '../../shared/ui/UiTabs.vue'
import NativePlaybackSettings from './components/NativePlaybackSettings.vue'
import StreamingSettings from './components/StreamingSettings.vue';import {usePlayer} from '../playback/player';import {Plus,Trash2,RefreshCw,LogOut,FolderOpen,ArrowUp,ArrowDown,GripVertical} from 'lucide-vue-next';import {theme,coverBlur} from '../../shared/styles/theme';import {useLibrary} from '../library/library';import UiSelect from '../../shared/ui/UiSelect.vue';import UiCheckbox from '../../shared/ui/UiCheckbox.vue';import SettingsPanel from '../../shared/ui/SettingsPanel.vue';import SettingField from '../../shared/ui/SettingField.vue';import IconButton from '../../shared/ui/IconButton.vue';
import {useSettingsPage,settingsVisibility} from './settings-page.js'
import {useAdminSettings} from './admin-settings.js'
const workspace=getWorkspace(),CacheSettings=workspace.downloads?.Settings,route=useRoute(),router=useRouter()
const l=useLibrary(),player=usePlayer(),draftMode=ref(player.playbackTarget)
const {cfg,busy,serverLocked,canSave,canScanNew,mergePlan,mergeChoices,save,saveArtistRules,confirmArtistMerge,cancelArtistMerge,invalidOpen,savedLibrary,canScanLibrary,scanLibrary,scanAll,coverOptions,themes}=useSettingsPage({l,player,online:workspace.online})
// Keep panels mounted across tab changes so local drafts and in-flight operations survive.
const tabs=settingsTabs(workspace.online)
const activeTab=computed({get:()=>settingsSection(route.query.section,workspace.online),set:section=>router.push(settingsLocation(section))})
const visible=computed(()=>settingsVisibility({online:workspace.online,draftMode:draftMode.value,player,cacheSettings:CacheSettings}))
const settingsBusy=serverLocked
const navigationOpen=ref(false),mobileNavigationOpen=ref(false),homeLayoutOpen=ref(false)
const lyricSourceLabels={sidecar_lrc:'同目录同名 LRC',directory_lrc:'独立目录 LRC',tag:'音频内嵌歌词',metadata:'曲目元数据'}
const lyricDragIndex=ref(-1)
function shiftLyricSource(index,delta){
  const priority=cfg.value?.lyrics?.priority
  if(!priority)return
  const target=index+delta
  if(target<0||target>=priority.length)return
  const [source]=priority.splice(index,1)
  priority.splice(target,0,source)
}
function startLyricDrag(index,event){
  if(settingsBusy.value)return
  lyricDragIndex.value=index
  if(event.dataTransfer){
    event.dataTransfer.effectAllowed='move'
    event.dataTransfer.setData('text/plain',String(index))
  }
}
function dropLyricSource(index,event){
  const from=lyricDragIndex.value
  if(from<0||from===index)return endLyricDrag()
  const priority=cfg.value?.lyrics?.priority
  if(!priority)return endLyricDrag()
  const [source]=priority.splice(from,1)
  priority.splice(index,0,source)
  endLyricDrag()
}
function endLyricDrag(){lyricDragIndex.value=-1}
const {changing,currentPassword,newPassword,confirmation,passwordBusy,updatePassword,logout}=useAdminSettings(l)
</script>
<template>
  <section class="view runtime-view settings-view" id="settings">
    <div class="section-head"><div><div class="eyebrow">SETTINGS</div><h1>设置</h1><p>按你的喜好调整播放器</p></div></div>
    <UiTabs v-model="activeTab" :items="tabs" id-prefix="settings" label="设置分区" class="settings-tabs"/>
    <div v-show="activeTab==='playback'" id="settings-panel-playback" role="tabpanel" aria-labelledby="settings-tab-playback" class="settings-stack settings-tab-panel">
      <SettingsPanel title="播放">
        <NativePlaybackSettings v-if="visible.server" @draft-mode="draftMode=$event"/>
        <SettingField v-if="visible.fade" label="淡入淡出" description="播放、暂停及手动切歌时平滑调整音量，仅对当前浏览器生效。"><template #default="{id}"><UiCheckbox :id="id" :model-value="player.fadeControl.enabled" @update:model-value="player.fadeControl.set">启用</UiCheckbox></template></SettingField>
      </SettingsPanel>
      <template v-if="cfg">
        <StreamingSettings v-if="cfg.streaming" :config="cfg.streaming" :busy="settingsBusy" :can-save="canSave('streaming')" :show-quality="visible.quality" @save="save('streaming')"/>
      </template>
      <CacheSettings v-if="visible.cache"/>
    </div>
    <div v-if="visible.server" v-show="activeTab==='library'" id="settings-panel-library" role="tabpanel" aria-labelledby="settings-tab-library" class="settings-stack settings-tab-panel">
      <template v-if="cfg">
        <SettingsPanel title="音乐库" description="填写服务端实际可访问的绝对路径。停用后隐藏该音乐库内容并暂停扫描，保留已有索引。">
          <div v-for="(library,i) in cfg.libraries" :key="i" class="root-form"><FolderOpen class="ic"/><input v-model="library.name" class="field" :disabled="settingsBusy" placeholder="名称" aria-label="目录名称"><input v-model="library.path" class="field path-field" :disabled="settingsBusy" placeholder="/mnt/music" aria-label="绝对路径"><div class="root-actions"><UiCheckbox v-model="library.enabled" :disabled="settingsBusy" :aria-label="`启用音乐库 ${library.name}`">启用</UiCheckbox><IconButton :icon="RefreshCw" :label="!library.enabled?'音乐库已停用':savedLibrary(library)?'扫描该音乐库':'请先保存音乐库'" :disabled="!canScanLibrary(library)" @click="scanLibrary(library)"/><button class="btn" :disabled="settingsBusy" @click="cfg.libraries.splice(i,1)"><Trash2 class="ic"/>移除</button></div></div>
          <template #footer><button class="btn" :disabled="settingsBusy" @click="cfg.libraries.push({name:'Music',path:'',enabled:true})"><Plus class="ic"/>添加音乐目录</button><button class="btn" :disabled="!canSave('libraries')" @click="save('libraries')">仅保存</button><button class="btn primary" :disabled="!canScanNew" @click="save('libraries',true)">保存并扫描新增目录</button></template>
        </SettingsPanel>
        <SettingsPanel title="音乐库索引">
          <div class="settings-scan"><div><strong>{{l.scan.message||'Ready'}}</strong><small>已处理 {{l.scan.processed||0}} · 新读取 {{l.scan.indexed||0}} · 错误 {{l.scan.error_count||0}}</small></div><span class="pill">{{l.scan.running?'Scanning':'Idle'}}</span></div>
          <details v-if="l.scan.errors?.length"><summary>扫描日志</summary><div v-for="(e,i) in l.scan.errors" :key="i" class="note-small">{{e}}</div></details>
          <template #footer><button class="btn" :disabled="settingsBusy" @click="scanAll()"><RefreshCw class="ic"/>增量扫描</button><button class="btn" :disabled="settingsBusy" @click="scanAll(true)">完整重扫</button><button class="btn" :disabled="settingsBusy" @click="invalidOpen=true">音乐库维护</button></template>
        </SettingsPanel>
        <SettingsPanel title="同步歌词" description="同一 LRC 文件内相邻相同时间戳的两行识别为原文和译文。">
          <SettingField label="歌词来源优先级" description="从上到下依次尝试。拖动排序，或使用箭头调整。"><template #default="{id}"><div :id="id" class="lyrics-priority-list" role="list"><div v-for="(source,index) in cfg.lyrics.priority" :key="source" class="lyrics-priority-row" :class="{'is-dragging':lyricDragIndex===index}" role="listitem" :draggable="!settingsBusy" @dragstart="startLyricDrag(index,$event)" @dragover.prevent @drop.prevent="dropLyricSource(index,$event)" @dragend="endLyricDrag"><GripVertical class="ic lyrics-priority-grip"/><span>{{lyricSourceLabels[source]||source}}</span><div class="lyrics-priority-actions"><button type="button" class="plain-button" :disabled="settingsBusy||index===0" :aria-label="`将${lyricSourceLabels[source]}上移`" @click="shiftLyricSource(index,-1)"><ArrowUp class="ic"/></button><button type="button" class="plain-button" :disabled="settingsBusy||index===cfg.lyrics.priority.length-1" :aria-label="`将${lyricSourceLabels[source]}下移`" @click="shiftLyricSource(index,1)"><ArrowDown class="ic"/></button></div></div></div></template></SettingField>
          <SettingField label="独立歌词目录" description="ARTIST - TITLE.lrc"><template #default="{id}"><input :id="id" v-model="cfg.lyrics.directory" :disabled="settingsBusy" class="field" placeholder="/mnt/lyrics"></template></SettingField>
          <template #footer><button class="btn primary" :disabled="!canSave('lyrics')" @click="save('lyrics')">保存设置</button></template>
        </SettingsPanel>
        <SettingsPanel title="专辑封面" description="首选来源不可用时自动尝试另一种来源。">
          <SettingField label="封面读取优先级" description="目录封面：cover.jpg 等"><template #default="{id}"><UiSelect :id="id" aria-label="封面读取优先级" v-model="cfg.artwork.priority" :disabled="settingsBusy" :options="coverOptions"/></template></SettingField>
          <template #footer><button class="btn primary" :disabled="!canSave('artwork')" @click="save('artwork')">保存并更新封面</button></template>
        </SettingsPanel>
        <ArtistRulesSettings :config="cfg.artist_rules" :busy="settingsBusy" :save-rules="saveArtistRules"/>
      </template>
    </div>
    <div v-show="activeTab==='appearance'" id="settings-panel-appearance" role="tabpanel" aria-labelledby="settings-tab-appearance" class="settings-stack settings-tab-panel">
      <SettingsPanel title="外观"><SettingField label="主题"><div class="theme-choices"><button v-for="t in themes" :key="t.value" class="theme-choice" :aria-pressed="theme===t.value" @click="theme=t.value">{{t.label}}</button></div></SettingField><SettingField label="封面模糊背景"><template #default="{id}"><UiCheckbox :id="id" v-model="coverBlur">启用</UiCheckbox></template></SettingField><SettingField label="播放进度条"><template #default="{id}"><UiSelect :id="id" aria-label="播放进度条" v-model="seekBarStyle" :options="[{value:'default',label:'普通'},{value:'waveform',label:'波形'}]"/></template></SettingField></SettingsPanel>
      <SettingsPanel v-if="workspace.online" title="个性化" class="personalization-panel"><SettingField label="侧栏导航" description="自定义导航入口的显示与顺序"><template #default="{id}"><button :id="id" class="btn" @click="navigationOpen=true">自定义…</button></template></SettingField><SettingField label="手机底部导航" description="自定义中间两个入口，仅手机端生效"><template #default="{id}"><button :id="id" class="btn" @click="mobileNavigationOpen=true">自定义…</button></template></SettingField><SettingField label="首页布局" description="自定义统计数字及首页显示区域"><template #default="{id}"><button :id="id" class="btn" @click="homeLayoutOpen=true">自定义…</button></template></SettingField></SettingsPanel>
    </div>
    <div v-if="visible.server" v-show="activeTab==='extensions'" id="settings-panel-extensions" role="tabpanel" aria-labelledby="settings-tab-extensions" class="settings-stack settings-tab-panel">
      <ExtensionSettings/>
    </div>
    <div v-show="activeTab==='account'" id="settings-panel-account" role="tabpanel" aria-labelledby="settings-tab-account" class="settings-stack settings-tab-panel">
      <SettingsPanel title="管理员 · admin" description="外部 API Token 由服务端管理。">
        <form v-if="changing" @submit.prevent="updatePassword" class="settings-password">
          <SettingField label="当前密码"><template #default="{id}"><input :id="id" type="password" class="field" v-model="currentPassword" autocomplete="current-password" required></template></SettingField>
          <SettingField label="新密码"><template #default="{id}"><input :id="id" type="password" class="field" v-model="newPassword" autocomplete="new-password" minlength="8" required></template></SettingField>
          <SettingField label="确认密码"><template #default="{id}"><input :id="id" type="password" class="field" v-model="confirmation" autocomplete="new-password" minlength="8" required></template></SettingField>
          <div class="settings-form-actions"><button class="btn primary" :disabled="passwordBusy">{{passwordBusy?'保存中…':'保存新密码'}}</button></div>
        </form>
        <template #footer><button class="btn" @click="changing=!changing;currentPassword='';newPassword='';confirmation=''" :disabled="passwordBusy">{{changing?'取消修改':'修改密码'}}</button><button class="btn" @click="logout"><LogOut class="ic"/>退出登录</button></template>
      </SettingsPanel>
    </div>
    <NavigationSettingsDialog v-if="workspace.online" v-model="navigationOpen"/>
    <MobileNavigationSettingsDialog v-if="workspace.online" v-model="mobileNavigationOpen"/>
    <HomeLayoutSettingsDialog v-if="workspace.online" v-model="homeLayoutOpen"/>
    <TrackMergeDialog v-if="invalidOpen&&visible.server" @close="invalidOpen=false"/>
  <UiDialog v-if="mergePlan" :model-value="true" title="确认归并艺术家" :busy="busy" @update:model-value="cancelArtistMerge">
    <ArtistMergePreview :plan="mergePlan" v-model:choices="mergeChoices" :busy="busy"/>
    <template #footer><button class="btn" :disabled="busy" @click="cancelArtistMerge">取消</button><button class="btn primary" :disabled="busy||l.scan.running" @click="confirmArtistMerge">确认归并</button></template>
  </UiDialog>
  </section>
</template>

<style scoped>
.settings-tabs{margin-bottom:16px;border-bottom:1px solid var(--line)}
.settings-tab-panel{min-width:0}
.personalization-panel :deep(.setting-control-row){grid-template-columns:minmax(0,1fr) auto}
.personalization-panel :deep(.setting-control){justify-self:end}
.root-actions{display:flex;align-items:center;gap:8px;flex:none;margin-left:auto}
.lyrics-priority-list{display:grid;gap:6px;min-width:260px}
.lyrics-priority-row{display:flex;align-items:center;gap:8px;min-height:34px;padding:4px 7px;border:1px solid var(--line);border-radius:6px;background:var(--surface);cursor:grab}
.lyrics-priority-row.is-dragging{opacity:.45}
.lyrics-priority-grip{color:var(--muted);width:15px;height:15px}
.lyrics-priority-row>span{flex:1;font-size:12px}
.lyrics-priority-actions{display:flex;gap:2px}
.lyrics-priority-actions button{padding:3px;color:var(--muted)}
.lyrics-priority-actions button:disabled{opacity:.3}
</style>
