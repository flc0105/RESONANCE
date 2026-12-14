import test from 'node:test'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'

const component=await readFile(new URL('../../../frontend/src/features/library/components/TrackTable.vue',import.meta.url),'utf8')
const script=component.slice(component.indexOf('function closeMenus()'),component.indexOf('async function openMenu('))
function fixture({height=500,width=320,top=220,bottom=248,right=310,content=900,menuWidth=180}={}){
 const inside={},button={getBoundingClientRect:()=>({top,bottom,right})},box={offsetWidth:menuWidth,scrollHeight:content,offsetHeight:200,clientHeight:198,contains:x=>x===inside}
 const menu={value:{kind:'actions'}},menuStyle={value:{}},menuBox={value:box},window={innerHeight:height},document={documentElement:{clientWidth:width}}
 class Node{ }
 Object.setPrototypeOf(inside,Node.prototype)
 const vm=new Function('menu','menuStyle','menuBox','window','document','Node','button','nextTick',`let trigger=button,menuSerial=0;${script};return {placeMenu,closeOnScroll,closeMenus}`)(menu,menuStyle,menuBox,window,document,Node,button,async()=>{})
 return {...vm,menu,menuStyle,button,inside,box}
}
test('track menu chooses available viewport space, keeps all actions reachable, and stays open during internal scrolling',async()=>{
 const low=fixture({top:400,bottom:428});await low.placeMenu(low.button)
 assert.equal(low.menuStyle.value.top,'auto');assert.equal(low.menuStyle.value.bottom,'103px');assert.equal(low.menuStyle.value['--track-menu-height'],'389px');assert.ok(parseFloat(low.menuStyle.value.left)>=8)
 low.closeOnScroll({target:low.inside});assert.ok(low.menu.value);low.closeOnScroll({target:{}});assert.equal(low.menu.value,null)
 const high=fixture({top:35,bottom:63,right:38});await high.placeMenu(high.button)
 assert.equal(high.menuStyle.value.bottom,'auto');assert.equal(high.menuStyle.value.top,'66px');assert.equal(high.menuStyle.value['--track-menu-height'],'426px');assert.equal(high.menuStyle.value.left,'8px')
 const fits=fixture({top:330,bottom:358,content:80});await fits.placeMenu(fits.button);assert.equal(fits.menuStyle.value.top,'361px')
 const dynamic=fixture({top:310,bottom:338,content:80});await dynamic.placeMenu(dynamic.button);assert.equal(dynamic.menuStyle.value.top,'341px');dynamic.box.scrollHeight=900;await dynamic.placeMenu(dynamic.button);assert.equal(dynamic.menuStyle.value.top,'auto')
 const closed=fixture();closed.closeMenus();await closed.placeMenu(closed.button);assert.deepEqual(closed.menuStyle.value,{})
})
