import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {defaultPresentation,cropOverflow,moveCrop,cropPosition} from '../frontend/src/artist-presentation.js'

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
 const source=await readFile(new URL('../frontend/src/components/ArtistHero.vue',import.meta.url),'utf8')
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
 assert.match(source,/v-if="canBanner"[^>]*@click="setMode\('banner'\)"/);assert.match(source,/<UiActionMenu :items="menuItems"/);assert.doesNotMatch(source,/@click="openEditor/)
 assert.match(source,/object-fit:cover/);assert.match(source,/@click="full=true"/);assert.match(source,/UiDialog v-model="full"/)
})
