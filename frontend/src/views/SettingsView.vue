<script setup>
import {getWorkspace} from '../workspace'
import TrackMergeDialog from '../components/TrackMergeDialog.vue'
import ArtistRulesSettings from '../components/ArtistRulesSettings.vue'
import ExtensionSettings from '../extensions/ExtensionSettings.vue'
const CacheSettings=getWorkspace().downloads?.Settings
import {ref,onMounted} from 'vue';import StreamingSettings from '../components/StreamingSettings.vue';import {usePlayer} from '../stores/player';import {Plus,Trash2,RefreshCw,LogOut,FolderOpen} from 'lucide-vue-next';import {api} from '../api';import {theme,coverBlur} from '../theme';import {useLibrary} from '../stores/library';import UiSelect from '../components/ui/UiSelect.vue';import UiCheckbox from '../components/ui/UiCheckbox.vue';import SettingsPanel from '../components/ui/SettingsPanel.vue';import SettingField from '../components/ui/SettingField.vue';import IconButton from '../components/IconButton.vue';const l=useLibrary(),player=usePlayer();const cfg=ref(null),busy=ref(false),changing=ref(false),currentPassword=ref(''),newPassword=ref(''),confirmation=ref(''),passwordBusy=ref(false);async function updatePassword(){if(passwordBusy.value)return;if(newPassword.value!==confirmation.value){l.fail(new Error('两次输入的新密码不一致'));return}passwordBusy.value=true;try{await api('/password','POST',{current_password:currentPassword.value,new_password:newPassword.value});currentPassword.value='';newPassword.value='';confirmation.value='';changing.value=false;l.notify('管理员密码已修改，其他登录会话已失效')}catch(e){l.fail(e)}finally{passwordBusy.value=false}};onMounted(async()=>{try{cfg.value=await api('/settings')}catch(e){l.fail(e)}});async function save(scan=false){busy.value=true;try{cfg.value=await api('/settings','PUT',cfg.value);await l.refresh();await player.loadStreamingSettings();l.notify('设置已保存');if(scan)await l.start()}catch(e){l.fail(e)}finally{busy.value=false}}async function logout(){try{await api('/logout','POST',{});window.dispatchEvent(new Event('auth-expired'))}catch(e){l.fail(e)}}

const invalidOpen=ref(false)
function savedRoot(root){return l.stats.roots.find(r=>r.path===root.path)}
async function scanRoot(root){const saved=savedRoot(root);if(!saved||busy.value||l.scan.running)return;try{await l.start(false,{root:saved.id})}catch(e){l.fail(e)}}

const lyricOptions=[{value:'sidecar',label:'同目录优先'},{value:'directory',label:'独立目录优先'}]
const coverOptions=[{value:'directory',label:'目录封面优先（默认）'},{value:'embedded',label:'音频内嵌封面优先'}]
const themes=[{value:'dark',label:'Dark'},{value:'light',label:'Light'},{value:'system',label:'System'}]
</script>
<template>
  <section class="view runtime-view settings-view" id="settings">
    <div class="section-head"><div><div class="eyebrow">SETTINGS</div><h1>设置</h1><p>按你的喜好调整播放器</p></div></div>
    <div class="settings-stack">
      <template v-if="cfg">
        <SettingsPanel title="音乐库根目录" description="填写服务端实际可访问的绝对路径。外部挂载由系统负责，播放器只读扫描。">
          <div v-for="(root,i) in cfg.roots" :key="i" class="root-form"><FolderOpen class="ic"/><input v-model="root.name" class="field" placeholder="名称" aria-label="目录名称"><input v-model="root.path" class="field path-field" placeholder="/mnt/music" aria-label="绝对路径"><div class="root-actions"><IconButton :icon="RefreshCw" :label="savedRoot(root)?'扫描该音乐库':'请先保存音乐库'" :disabled="busy||l.scan.running||!savedRoot(root)" @click="scanRoot(root)"/><button class="btn" :disabled="l.scan.running" @click="cfg.roots.splice(i,1)"><Trash2 class="ic"/>移除</button></div></div>
          <template #footer><button class="btn" @click="cfg.roots.push({name:'Music',path:''})"><Plus class="ic"/>添加音乐目录</button><button class="btn primary" :disabled="busy||l.scan.running" @click="save(true)">保存并扫描</button></template>
        </SettingsPanel>
        <SettingsPanel title="同步歌词" description="同一 LRC 文件内相邻相同时间戳的两行识别为原文和译文。">
          <SettingField label="同目录同名 LRC"><template #default="{id}"><UiCheckbox :id="id" v-model="cfg.lyrics.sidecar">启用</UiCheckbox></template></SettingField>
          <SettingField label="独立歌词目录" description="ARTIST - TITLE.lrc · 在线歌词保存位置（手动保存）"><template #default="{id}"><input :id="id" v-model="cfg.lyrics.directory" class="field" placeholder="/mnt/lyrics"></template></SettingField>
          <SettingField label="匹配优先级"><template #default="{id}"><UiSelect :id="id" aria-label="匹配优先级" v-model="cfg.lyrics.priority" :options="lyricOptions"/></template></SettingField>
          <template #footer><button class="btn primary" :disabled="busy||l.scan.running" @click="save()">保存设置</button></template>
        </SettingsPanel>
        <SettingsPanel title="专辑封面" description="首选来源不可用时自动尝试另一种来源，不修改原始文件。">
          <SettingField label="封面读取优先级" description="目录封面：cover.jpg 等"><template #default="{id}"><UiSelect :id="id" aria-label="封面读取优先级" v-model="cfg.artwork.priority" :options="coverOptions"/></template></SettingField>
          <template #footer><button class="btn primary" :disabled="busy||l.scan.running" @click="save(true)">保存并更新封面</button></template>
        </SettingsPanel>
        <ArtistRulesSettings :config="cfg.artist_rules" :busy="busy||l.scan.running" @save="rules=>{cfg.artist_rules=rules;save()}"/>
        <StreamingSettings v-if="cfg.streaming" :config="cfg.streaming" :busy="busy||l.scan.running" @save="save()"/>
        <SettingsPanel title="音乐库索引">
          <div class="settings-scan"><div><strong>{{l.scan.message||'Ready'}}</strong><small>已处理 {{l.scan.processed||0}} · 新读取 {{l.scan.indexed||0}} · 错误 {{l.scan.error_count||0}}</small></div><span class="pill">{{l.scan.running?'Scanning':'Idle'}}</span></div>
          <details v-if="l.scan.errors?.length"><summary>扫描日志</summary><div v-for="(e,i) in l.scan.errors" :key="i" class="note-small">{{e}}</div></details>
          <template #footer><button class="btn" :disabled="l.scan.running" @click="l.start().catch(l.fail)"><RefreshCw class="ic"/>增量扫描</button><button class="btn" :disabled="l.scan.running" @click="l.start(true).catch(l.fail)">完整重扫</button><button class="btn" @click="invalidOpen=true">失效曲目</button></template>
        </SettingsPanel>
      </template>
      <ExtensionSettings v-if="getWorkspace().online"/>
      <CacheSettings v-if="CacheSettings"/>
      <SettingsPanel title="外观"><SettingField label="主题"><div class="theme-choices"><button v-for="t in themes" :key="t.value" class="theme-choice" :aria-pressed="theme===t.value" @click="theme=t.value">{{t.label}}</button></div></SettingField><SettingField label="封面模糊背景"><template #default="{id}"><UiCheckbox :id="id" v-model="coverBlur">启用</UiCheckbox></template></SettingField></SettingsPanel>
      <SettingsPanel title="管理员 · admin" description="外部 API Token 与网页登录密码独立，仅由服务端管理。">
        <form v-if="changing" @submit.prevent="updatePassword" class="settings-password">
          <SettingField label="当前密码"><template #default="{id}"><input :id="id" type="password" class="field" v-model="currentPassword" autocomplete="current-password" required></template></SettingField>
          <SettingField label="新密码"><template #default="{id}"><input :id="id" type="password" class="field" v-model="newPassword" autocomplete="new-password" minlength="8" required></template></SettingField>
          <SettingField label="确认密码"><template #default="{id}"><input :id="id" type="password" class="field" v-model="confirmation" autocomplete="new-password" minlength="8" required></template></SettingField>
          <div class="settings-form-actions"><button class="btn primary" :disabled="passwordBusy">{{passwordBusy?'保存中…':'保存新密码'}}</button></div>
        </form>
        <template #footer><button class="btn" @click="changing=!changing;currentPassword='';newPassword='';confirmation=''" :disabled="passwordBusy">{{changing?'取消修改':'修改密码'}}</button><button class="btn" @click="logout"><LogOut class="ic"/>退出登录</button></template>
      </SettingsPanel>
    </div>
    <TrackMergeDialog v-if="invalidOpen&&getWorkspace().online" @close="invalidOpen=false"/>
  </section>
</template>

<style scoped>
.root-actions{display:flex;align-items:center;gap:8px;flex:none;margin-left:auto}
</style>
