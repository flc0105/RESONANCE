import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {NAVIGATION_STORAGE_KEY as key,normalizeNavigationPreferences as normalize,readNavigationPreferences as read,saveNavigationPreferences as save,visibleNavigationGroups as visible,orderedNavigationGroups as ordered,setNavigationVisibility as toggle,moveNavigationItem as move} from '../../../frontend/src/app/navigation-preferences.js'
const pluginA='/extensions/a/page',pluginB='/extensions/b/page',pluginC='/extensions/c/page'
const groups=[{label:'LIBRARY',items:['/home','/albums','/artists','/composers','/genres','/browse','/tracks','/folders','/sources','/downloads'].map(p=>[p,p])},{label:'PLAYLISTS',items:[['/playlists'],['/favorites']]},{label:'PLAYBACK',items:[['/now-playing'],['/lyrics'],['/credits'],['/queue']]},{label:'MANAGEMENT',items:[['/info'],['/signal'],['/settings']]},{label:'EXTENSIONS',items:[[pluginA],[pluginB],[pluginC]]}]
const ids=g=>g.flatMap(x=>x.items.map(n=>n[0]))
const required=['/home','/albums','/artists','/tracks','/settings']
function store(){const values=new Map();return {values,getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)}}
test('default navigation is unchanged, and hiding every optional entry retains precisely the five required routes',()=>{
 const prefs=normalize();assert.deepEqual(visible(groups,prefs,false),groups)
 let next=prefs;for(const path of ids(groups))next=toggle(next,path,false)
 assert.deepEqual(ids(visible(groups,next,false)),required);assert.equal(visible(groups,next,false).length,2)
 assert.deepEqual(ordered(groups,next),groups);assert.deepEqual(visible(groups,next,true),groups)
 assert.deepEqual(prefs,normalize());assert.deepEqual(normalize({hidden:required}).hidden,[])
})
test('order applies within each group, including required and hidden rows; new items append only to customized groups',()=>{
 let p=move(normalize(),groups[0],'/albums',-1);p=toggle(p,'/home',false);p=toggle(p,'/composers',false)
 p=move(p,groups[0],'/composers',-1)
 assert.deepEqual(ids(ordered(groups,p)).slice(0,4),['/albums','/home','/composers','/artists'])
 assert.deepEqual(ids(visible(groups,p,false)).slice(0,3),['/albums','/home','/artists'])
 assert.deepEqual(move(p,groups[0],'/albums',-1),p)
 const expanded=[{...groups[0],items:[['/new'],...groups[0].items]},...groups.slice(1)]
 assert.equal(ordered(expanded,p)[0].items.at(-1)[0],'/new');assert.deepEqual(ordered(expanded,p)[1],groups[1])
})
test('plugin preferences survive disappearance, reorder and re-enable; no route or original definitions mutated',()=>{
 let p=move(normalize(),groups[4],pluginC,-1);p=toggle(p,pluginB,false)
 const unavailable={...groups[4],items:[[pluginA],[pluginB]]}
 p=move(p,unavailable,pluginB,-1)
 assert.deepEqual(p.order.extensions,[pluginB,pluginC,pluginA]);assert.deepEqual(ids(visible(groups,p,false)).slice(-2),[pluginC,pluginA])
 assert.deepEqual(ids(groups).slice(-3),[pluginA,pluginB,pluginC]);assert.deepEqual(p.hidden,[pluginB])
})
test('storage supports roundtrip, draft isolation, safe normalization, failures and reset',()=>{
 const s=store(),p=toggle(move(normalize(),groups[0],'/tracks',-1),pluginA,false);assert.equal(save(s,p),true);assert.deepEqual(read(s),p)
 const draft=toggle(read(s),'/genres',false);assert.notDeepEqual(draft,read(s));assert.deepEqual(read(s),p)
 s.setItem(key,'{');assert.deepEqual(read(s),normalize());s.setItem(key,JSON.stringify({hidden:['/home','/genres','/genres','//evil',4],order:{library:['/tracks','/tracks',null],__proto__:null,extensions:'bad'}}));assert.deepEqual(read(s),{hidden:['/genres'],order:{library:['/tracks']}})
 assert.equal(save(null,p),false);assert.equal(save({setItem(){throw Error('quota')}},p),false);assert.equal(save({removeItem(){throw Error('denied')}},normalize()),false)
 assert.equal(save(s,normalize()),true);assert.equal(s.values.has(key),false)
})
test('App supplies one preference and complete identity catalogue; menu, settings and playlist shortcuts consume the correct state',()=>{
 const src=p=>readFileSync(new URL('../../../frontend/src/'+p,import.meta.url),'utf8')
 const app=src('app/App.vue'),menu=src('app/MenuView.vue'),shell=src('app/shell/ShellNavigation.vue'),settings=src('features/settings/SettingsView.vue'),dialog=src('features/settings/components/NavigationSettingsDialog.vue')
 assert.match(app,/return groups.value.flatMap/);assert.match(app,/<ShellNavigation :groups="visibleGroups"/);assert.match(app,/getGroups:\(\)=>groups.value,getVisibleGroups:\(\)=>visibleGroups.value/)
 assert.match(menu,/visibleGroups:groups/);assert.match(shell,/g.items.some\(n=>n\[0\]==='\/playlists'\)/);assert.match(settings,/SettingsPanel v-if="workspace.online" title="个性化"/)
 assert.match(dialog,/normalizeNavigationPreferences\(navigation.preferences.value\)/);assert.match(dialog,/navigation.save\(draft.value\)/);assert.match(dialog,/isRequiredNavigation\(n\[0\]\)/)
})
