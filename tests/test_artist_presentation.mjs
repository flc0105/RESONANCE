import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {defaultPresentation,cropOverflow,moveCrop,cropPosition} from '../frontend/src/features/library/artist-presentation.js'

test('cover crop uses actual overflow, supports both orientations and bounds',()=>{
 assert.deepEqual(defaultPresentation,{mode:'avatar',x:50,y:20,blur:36})
 const tall=cropOverflow(1000,350,1000,2000)
 assert.deepEqual(tall,{x:0,y:1650})
 assert.deepEqual(moveCrop(defaultPresentation,tall,20,330),{x:50,y:0})
 assert.deepEqual(moveCrop(defaultPresentation,tall,20,-1650),{x:50,y:100})
 const wide=cropOverflow(300,300,1000,500)
 assert.deepEqual(wide,{x:300,y:0})
 assert.deepEqual(moveCrop(defaultPresentation,wide,75,50),{x:25,y:20})
 assert.deepEqual(cropOverflow(0,300,1000,500),{x:0,y:0})
 assert.equal(cropPosition({x:25,y:20}),'25% 20%')
})
test('header settings save only on confirmation, reset and ignore stale image response',async()=>{
 const source=await readFile(new URL('../frontend/src/features/library/components/ArtistHero.vue',import.meta.url),'utf8')
 const script=source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
 const props={artist:{id:4,name:'A',photo:'artist-a-hero',custom_avatar:true,presentation:{...defaultPresentation,mode:'banner'}},photo:'image',actions:[{key:'upload',label:'修改头像'},{key:'pin'}]},calls=[],events=[],watchers=[],errors=[]
 let release,unmount
 const ref=value=>({value}),computed=fn=>({get value(){return fn()}})
 const args={Crop:{},SlidersHorizontal:{},ref,computed,watch:(f,cb,o)=>{watchers.push(cb);if(o?.immediate)cb(f())},onBeforeUnmount:f=>unmount=f,defineProps:()=>props,defineEmits:()=> (...x)=>events.push(x),useLibrary:()=>({fail:e=>errors.push(e)}),defaultPresentation,cropOverflow,moveCrop,cropPosition,api:(...x)=>{calls.push(x);return new Promise(r=>release=r)}}
 const a=new Function(...Object.keys(args),script+'\nreturn {openEditor,draft,settings,reset,save,opened,setMode,saving,avatar,canBanner,menuItems,selectMenu,editorType} ')(...Object.values(args))
 assert.equal(a.avatar.value,false);assert.deepEqual(a.menuItems.value.map(i=>i.key),['upload','pin','presentation-crop']);a.selectMenu('presentation-crop');assert.equal(a.opened.value,true);a.draft.value.y=80;assert.equal(a.settings.value.y,20);a.reset();assert.equal(a.draft.value.y,20);a.opened.value=false;assert.equal(calls.length,0)
 a.openEditor('crop');a.draft.value.y=70;const s=a.save(a.draft.value,true);assert.equal(calls[0][0],'/artists/4/presentation');assert.equal(calls[0][2].photo,'artist-a-hero');release({...defaultPresentation,mode:'banner',y:70});await s;assert.equal(a.settings.value.y,70);assert.equal(a.opened.value,false)
 a.setMode('avatar');props.artist.photo='artist-b-hero';props.artist.presentation={...defaultPresentation};watchers[1]();release({...defaultPresentation,mode:'avatar',y:70});await Promise.resolve();assert.equal(a.settings.value.mode,'avatar');assert.equal(events.length,1);assert.deepEqual(errors,[])
 assert.equal(a.avatar.value,true);assert.deepEqual(a.menuItems.value.map(i=>i.key),['upload','pin','presentation-blur']);a.selectMenu('presentation-blur');assert.equal(a.editorType.value,'blur');a.draft.value.blur=5;a.reset();assert.equal(a.draft.value.blur,36);a.draft.value.blur=24;const blurSave=a.save(a.draft.value,true);assert.equal(calls[2][2].blur,24);release({...defaultPresentation,blur:24});await blurSave;assert.equal(a.settings.value.blur,24);assert.equal(a.opened.value,false)
 props.artist.custom_avatar=false;props.photo='';props.artist.presentation={...defaultPresentation,mode:'banner'};watchers[0](props.artist.presentation);assert.equal(a.avatar.value,true);assert.equal(a.canBanner.value,false);await a.setMode('banner');assert.equal(calls.length,3);a.selectMenu('presentation-crop');assert.equal(a.opened.value,false);a.selectMenu('upload');assert.deepEqual(events.at(-1),['select','upload']);unmount()
 assert.match(source,/<div v-if="canBanner" class="mode-switch"[^>]*><button[^>]*@click="setMode\('banner'\)"/);assert.doesNotMatch(source,/:disabled="!canBanner/);assert.match(source,/<UiActionMenu :items="menuItems"/);assert.doesNotMatch(source,/@click="openEditor/)
 assert.match(source,/object-fit:cover/);assert.match(source,/@click="full=true"/);assert.match(source,/UiImageOverlay v-model="full"/);assert.doesNotMatch(source,/UiDialog v-model="full"/)
})

test('shared image overlay owns focus while open and restores the trigger on close or unmount',async()=>{
 const source=await readFile(new URL('../frontend/src/shared/ui/UiImageOverlay.vue',import.meta.url),'utf8')
 const script=source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*\n/gm,'')
 const props={modelValue:false},events=[],listeners=new Map(),calls=[]
 const opener={isConnected:true,focus:()=>calls.push('restore')},button={focus:()=>calls.push('focus')}
 const document={activeElement:opener,addEventListener:(name,fn)=>listeners.set(name,fn),removeEventListener:(name,fn)=>{if(listeners.get(name)===fn)listeners.delete(name)}}
 let change,unmount
 const args={document,ref:value=>({value}),watch:(f,cb,o)=>{change=cb;if(o?.immediate)cb(f())},nextTick:()=>Promise.resolve(),onBeforeUnmount:f=>unmount=f,defineProps:()=>props,defineEmits:()=> (...x)=>events.push(x)}
 const a=new Function(...Object.keys(args),script+'\nreturn {layer,close}')( ...Object.values(args))
 assert.equal(listeners.size,0);assert.deepEqual(calls,[])
 a.layer.value={querySelector:()=>button,contains:target=>target===button};props.modelValue=true;await change(true)
 assert.equal(listeners.size,1);assert.deepEqual(calls,['focus'])
 listeners.get('focusin')({target:button});assert.equal(calls.length,1)
 listeners.get('focusin')({target:opener});assert.deepEqual(calls,['focus','focus'])
 a.close();assert.deepEqual(events,[['update:modelValue',false]])
 props.modelValue=false;await change(false);assert.equal(listeners.size,0);assert.equal(calls.at(-1),'restore')
 props.modelValue=true;await change(true);unmount();assert.equal(listeners.size,0);assert.equal(calls.at(-1),'restore')
 assert.match(source,/<Teleport to="body">/);assert.match(source,/@click.self="close"/);assert.match(source,/@keydown.esc.stop.prevent="close"/);assert.match(source,/@keydown.tab.prevent="focusClose"/);assert.match(source,/object-fit:contain/);assert.doesNotMatch(source,/<dialog\b|<UiDialog\b/)
})


test('photo controls share frosted theme tokens, including the Avatar primary action',async()=>{
 const hero=await readFile(new URL('../frontend/src/features/library/components/ArtistHero.vue',import.meta.url),'utf8')
 const ui=await readFile(new URL('../frontend/src/shared/styles/ui.css',import.meta.url),'utf8')
 assert.match(ui,/--media-glass-bg:rgba\(25,31,38,\.32\)/)
 assert.match(ui,/html\[data-theme="light"\]\{--media-glass-bg:rgba\(255,255,255,\.42\)/)
 assert.match(hero,/\.photo-tools :deep\(\.action-menu-anchor>\.icon-btn\),\.mode-switch,\.mode-avatar :deep\(\.identity-actions \.btn\)\{[^}]*background:var\(--artist-glass-bg\)[^}]*-webkit-backdrop-filter:var\(--media-glass-filter\);backdrop-filter:var\(--media-glass-filter\)/)
 assert.match(hero,/\.mode-avatar :deep\(\.identity-actions \.btn\.primary\)[^}]*background:var\(--artist-glass-bg\);color:var\(--text\);border-color:var\(--media-glass-border\)/)
 assert.match(hero,/\.mode-avatar :deep\(\.identity-actions \.btn\.primary:not\(:disabled\):hover\)[^}]*background:var\(--artist-glass-hover\)/)
 assert.doesNotMatch(hero,/\.identity-actions[^{}]*\{[^}]*background:[^;}]*--accent/)
 assert.doesNotMatch(hero,/\.identity-actions \.btn:not\(\.primary\)/)
})
