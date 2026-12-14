import test from 'node:test'
import assert from 'node:assert/strict'
import {src,script,instantiate,ref,computed} from '../fixtures/ui-action-fixture.mjs'
import {Mount} from '../../../frontend/src/extensions/extension-contracts.js'
import {loadExtensions,registeredActions,registeredPages} from '../../../frontend/src/extensions/registry.js'
import {extensionEntries} from '../fixtures/extension-fixture.mjs'
await loadExtensions(await extensionEntries())

test('lyrics extension preserves mobile menu and desktop trigger, and scopes results to the selected track',async()=>{
 const text=await src('features/playback/components/LyricTools.vue'),dialog=await src('extensions/netease_lyrics/OnlineLyricsDialog.vue')
 for(const enabled of [false,true]){
  const props={track:{id:'a'},floating:true,follow:true,items:[{key:'translation'},{key:'favorite'},{key:'playlist'}]},calls=[]
  let available=enabled,changed,dispose,request
  const active=ref(null),extensions={active,actions:mount=>registeredActions(available?['netease_lyrics']:[],mount),
   open:(action,context,result,dismiss)=>{request={action,context,result,dismiss};active.value=request;calls.push(['search',context.trackId])},
   close:()=>{const old=active.value;active.value=null;old?.dismiss()}}
  const t=instantiate(text,{computed,watch:(_,fn)=>changed=fn,onBeforeUnmount:fn=>dispose=fn,defineProps:()=>props,defineEmits:()=> (...args)=>calls.push(args),useExtensions:()=>extensions,Mount,Globe:'Globe',Puzzle:'Puzzle',LocateFixed:'LocateFixed'},'{menuItems,favorite,select,lyricExtensions,openAction}')
  const key='netease_lyrics:search'
  assert.deepEqual(t.menuItems.value.map(x=>x.key),[...(enabled?[key]:[]),'translation','playlist']);assert.equal(t.favorite.value.key,'favorite')
  assert.ok(!t.menuItems.value.some(x=>x.key==='follow'));props.follow=false;assert.ok(!t.menuItems.value.some(x=>x.key==='follow'))
  if(enabled){t.select(key);assert.equal(request.action.label,'在线搜索');assert.equal(request.action.icon,'Globe');request.result({lines:[]});assert.deepEqual(calls,[['search','a'],['apply',{lines:[]},'netease_lyrics']]);active.value=null}
  t.select('translation');assert.deepEqual(calls.at(-1),['select','translation'])
  props.floating=false;assert.deepEqual(t.menuItems.value.map(item=>item.key),['translation','playlist']);t.select(t.favorite.value.key);assert.deepEqual(calls.at(-1),['select','favorite']);props.items=props.items.filter(item=>item.key!=='favorite');assert.equal(t.favorite.value,undefined)
  if(enabled){
   t.openAction(t.lyricExtensions.value[0]);const stale=request;props.track={id:'b'};changed();assert.equal(active.value,null);stale.result({lines:['stale']});assert.equal(calls.filter(c=>c[0]==='apply').length,1)
   t.openAction(t.lyricExtensions.value[0]);assert.equal(request.context.trackId,'b');dispose();assert.equal(active.value,null)
  }
  available=false;assert.deepEqual(t.lyricExtensions.value,[])
 }
 assert.match(dialog,/onMounted\(start\)/);assert.match(dialog,/onBeforeUnmount\(\(\)=>\{serial\+\+;controller.abort\(\)\}\)/)
 assert.match(text,/v-if="!floating"[\s\S]*class="btn lyric-extension-trigger"/);assert.match(text,/\.lyric-follow\.active,\.lyric-favorite\.active,\.lyric-toolbar\.floating \.lyric-follow\.active,\.lyric-toolbar\.floating \.lyric-favorite\.active\{color:var\(--accent\);background:color-mix\(in srgb,var\(--surface2\) \d+%,transparent\)\}/)
 assert.match(text,/class="lyric-favorite" :active="favorite.checked"/);assert.match(text,/\.lyric-favorite\.active :deep\(\.ic\)\{fill:currentColor\}/)
 const view=await src('features/playback/PlaybackView.vue'),menu=await src('shared/ui/UiActionMenu.vue')
 assert.match(view,/:is\(\.lyric-follow,\.lyric-favorite\):not\(\.active\)\)\{background:color-mix\(in srgb,var\(--surface2\) 38%,transparent\)\}/);assert.match(view,/:is\(\.lyric-follow,\.lyric-favorite\):not\(\.active\):hover/);assert.doesNotMatch(text,/border-color:color-mix\(in srgb,var\(--accent\)/)
 assert.match(await src('features/playback/components/TrackInfoPanel.vue'),/<UiActionMenu v-if="infoActions.length" outlined/);assert.match(menu,/\.action-menu-anchor\.outlined :deep\(\.icon-btn\)/)
 assert.match(view,/\.with-cover-blur :deep\(\.quality-line \.pill:not\(\.accent-pill\)\)/);assert.match(await src('features/playback/components/PlaybackBackdrop.vue'),/width:max\(112%,calc\(100% \+ 128px\)\)/)
})


test('online lyrics dialog retains search, preview, conflict refresh, save and cancellation over dispatch',async()=>{
 const text=await src('extensions/netease_lyrics/OnlineLyricsDialog.vue'),calls=[],emitted=[];let start,dispose,conflict=true,late
 const local={keyword:'Local - Song',directory:'/lyrics',filename:'Song.lrc',existing:'old'}
 const item={id:'42',artist:'Artist',title:'Song',album:'Album'},preview={text:'fixture',lines:[{time_ms:1000,text:'原文',translation:'译文'}],metadata:{version:'7'}}
 const dispatch=async(id,action,params,signal)=>{
  calls.push({id,action,params,signal})
  if(action==='online-context')return local
  if(action==='search'){if(late)return late;return {items:[item]}}
  if(action==='preview')return preview
  if(action==='check-update')return {state:'available',old_version:7,new_version:8,preview}
  if(action==='save'){if(conflict){const e=new Error('conflict');e.status=409;throw e}return {...preview,mode:'directory'}}
 }
 const make=()=>instantiate(text,{ref,computed,onMounted:f=>start=f,onBeforeUnmount:f=>dispose=f,defineProps:()=>({context:{trackId:'track / a',artist:'Local',title:'Song'}}),defineEmits:()=> (...a)=>emitted.push(a),dispatch,ID:'netease_lyrics'},'{keyword,results,candidate,context,error,overwrite,canSave,choose,update,temporary,save,search}')
 const vm=make();await start();assert.equal(vm.keyword.value,local.keyword);assert.deepEqual(vm.results.value,[item]);assert.deepEqual(calls.map(c=>c.action),['online-context','search']);assert.ok(calls.every(c=>c.id==='netease_lyrics'&&c.params.trackId==='track / a'))
 await vm.choose(item);assert.deepEqual(vm.candidate.value,preview);assert.equal(vm.canSave.value,false);vm.temporary();assert.deepEqual(emitted.at(-1),['result',{...preview,sourceLabel:'在线歌词 · 临时使用'}])
 vm.overwrite.value=true;await vm.save();assert.equal(vm.error.value,'conflict');assert.equal(vm.overwrite.value,false);assert.equal(calls.at(-1).action,'online-context')
 await vm.update();assert.deepEqual(vm.candidate.value,preview);conflict=false;vm.overwrite.value=true;await vm.save();assert.equal(emitted.at(-1)[1].mode,'directory');assert.equal(calls.at(-1).params.expected,'old')
 let resolve;late=new Promise(r=>resolve=r);const pending=vm.search();dispose();assert.equal(calls.at(-1).signal.aborted,true);resolve({items:[{id:'stale'}]});await pending;assert.deepEqual(vm.results.value,[])
})


