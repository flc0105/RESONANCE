import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {MOBILE_NAVIGATION_STORAGE_KEY as key,normalizeMobileNavigation as normalize,readMobileNavigation as read,saveMobileNavigation as save,mobileNavigationCandidates as candidates,chooseMobileNavigation as choose,resolveMobileNavigation as resolve,mobileRouteOwner as owner} from '../../../frontend/src/app/mobile-navigation-preferences.js'
import {isMoreRoute} from '../../../frontend/src/app/shell/more-navigation.js'
import {visibleNavigationGroups} from '../../../frontend/src/app/navigation-preferences.js'
const icon={name:'Icon'},plugin='/extensions/a/page',other='/extensions/b/page'
const base=[['/home','音乐库',icon],['/folders','目录',icon],['/lyrics','歌词',icon],['/menu','更多',icon]]
const groups=[{label:'LIBRARY',items:[['/home','主页',icon],['/albums','专辑',icon],['/artists','艺术家',icon],['/composers','作曲家',icon],['/folders','文件目录',icon],['/browse','分类浏览',icon]]},{label:'PLAYLISTS',items:[['/playlists','我的歌单',icon],['/favorites','我的收藏',icon]]},{label:'PLAYBACK',items:[['/lyrics','同步歌词',icon],['/queue','播放队列',icon]]},{label:'MANAGEMENT',items:[['/settings','设置',icon]]},{label:'EXTENSIONS',items:[[plugin,'Very long plugin name',icon],[other,'Other plugin',icon]]}]
const paths=items=>items.map(item=>item[0])
const slots=(value,g=groups)=>paths(resolve(base,g,value)).slice(1,3)
function store(){const values=new Map();return {values,getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)}}
test('default four tabs preserve names, icons, order and offline is unchanged',()=>{
 assert.deepEqual(resolve(base,groups).map(item=>item.slice(0,3)),base)
 const offline=[['/downloads','下载',icon],['/now-playing','播放',icon],base[2],base[3]]
 assert.equal(resolve(offline,groups,[plugin,'/browse'],true),offline)
 assert.deepEqual(resolve(base,groups,['/browse','/favorites']).map(n=>n[1]),['音乐库','分类浏览','收藏','更多'])
 assert.equal(resolve(base,groups,[plugin,'/browse'])[1][3],'Very long plugin name')
})
test('candidates use complete current groups, excluding fixed routes, deduplicating stable ids, not sidebar visibility',()=>{
 const hidden=visibleNavigationGroups(groups,{hidden:['/browse',plugin],order:{}},false)
 assert.ok(!paths(candidates(hidden)).includes('/browse'));assert.ok(paths(candidates(groups)).includes('/browse'));assert.ok(paths(candidates(groups)).includes(plugin))
 assert.deepEqual(slots(['/browse',plugin]),['/browse',plugin]);assert.ok(!paths(candidates(groups)).includes('/home'));assert.ok(!paths(candidates(groups)).includes('/menu'))
 const expanded=[...groups,{label:'NEW',items:[['/menu'],['/browse'],['/new','New',icon]]}];assert.equal(paths(candidates(expanded)).filter(x=>x==='/browse').length,1);assert.ok(paths(candidates(expanded)).includes('/new'))
})
test('selection swaps occupied slots, preserves input draft and rejects fixed, missing or invalid choices',()=>{
 const pair=['/browse','/favorites'],items=candidates(groups)
 assert.deepEqual(choose(pair,0,'/favorites',items),['/favorites','/browse']);assert.deepEqual(choose(pair,1,'/browse',items),['/favorites','/browse']);assert.deepEqual(pair,['/browse','/favorites'])
 assert.deepEqual(choose(pair,0,'/albums',items),['/albums','/favorites']);for(const invalid of ['/home','/menu','/unknown'])assert.deepEqual(choose(pair,0,invalid,items),pair)
 assert.deepEqual(choose(pair,3,'/albums',items),pair)
})
test('missing plugins resolve without stealing valid slot, retain saved selection and return automatically',()=>{
 const gone=groups.slice(0,-1),pair=[plugin,'/folders']
 assert.deepEqual(slots(pair,gone),['/lyrics','/folders']);assert.deepEqual(slots(pair),pair);assert.deepEqual(slots([plugin,other],gone),['/folders','/lyrics']);assert.deepEqual(slots(['/lyrics',plugin],gone),['/lyrics','/folders']);assert.deepEqual(pair,[plugin,'/folders'])
})
test('normalize corrupted storage, roundtrip, independent reset and report write failures',()=>{
 assert.deepEqual(normalize(),['/folders','/lyrics']);assert.deepEqual(normalize(['/lyrics','/lyrics']),['/lyrics','/folders']);assert.deepEqual(normalize(['/menu','/folders']),['/lyrics','/folders']);assert.deepEqual(normalize(['//host','/home']),['/folders','/lyrics']);assert.deepEqual(normalize(['/browse?x=1',plugin]),['/folders',plugin]);assert.deepEqual(normalize({0:'/browse'}),['/folders','/lyrics'])
 const s=store();s.setItem('resonance.navigation','sidebar');assert.equal(save(s,[plugin,'/browse']),true);assert.deepEqual(read(s),[plugin,'/browse']);assert.equal(save(s,normalize()),true);assert.equal(s.values.has(key),false);assert.equal(s.getItem('resonance.navigation'),'sidebar')
 s.setItem(key,'{');assert.deepEqual(read(s),normalize());assert.equal(save(null,normalize()),false);assert.equal(save({setItem(){throw Error('quota')}},[plugin,'/browse']),false);assert.equal(save({removeItem(){throw Error('denied')}},normalize()),false)
})
test('exact and one-level entity detail routes have a single owner; hidden detail remains a More route when not promoted',()=>{
 for(const root of ['/albums','/artists','/composers','/playlists']){
  const tabs=resolve(base,groups,[root,'/lyrics']);assert.equal(owner(root,tabs),root);assert.equal(owner(root+'/123',tabs),root);assert.equal(isMoreRoute(root+'/123',groups,tabs),false);assert.equal(owner(root+'/123/extra',tabs),null);assert.equal(isMoreRoute(root+'/123/extra',groups,tabs),false)
  assert.equal(isMoreRoute(root+'/123',groups,base),true)
 }
 const tabs=resolve(base,groups,[plugin,'/browse']);assert.equal(owner(plugin,tabs),plugin);assert.equal(owner(plugin+'/detail',tabs),null);assert.equal(isMoreRoute('/menu',groups,tabs),true);assert.equal(isMoreRoute('/search',groups,tabs),false)
})
test('App, settings and mobile shell consume shared reactive tabs, original playback links and independent storage',()=>{
 const src=p=>readFileSync(new URL('../../../frontend/src/'+p,import.meta.url),'utf8')
 const app=src('app/App.vue'),settings=src('features/settings/SettingsView.vue'),dialog=src('features/settings/components/MobileNavigationSettingsDialog.vue'),nav=src('app/shell/MobileNavigation.vue')
 assert.match(app,/computed\(\(\)=>resolveMobileNavigation\(baseMobile,groups.value,mobilePreferences.value,offline\)\)/);assert.match(app,/getMobile:\(\)=>mobile.value/);assert.match(app,/event.key===MOBILE_NAVIGATION_STORAGE_KEY/);assert.match(app,/provide\(mobileNavigationPreferencesKey,\{groups,baseMobile,preferences:mobilePreferences,save:saveMobile\}\)/)
 assert.match(settings,/侧栏导航.*手机底部导航/);assert.match(settings,/<MobileNavigationSettingsDialog v-if="workspace.online" v-model="mobileNavigationOpen"/);assert.match(dialog,/normalizeMobileNavigation\(navigation.preferences.value\)/);assert.match(dialog,/navigation.save\(draft.value\)/);assert.match(dialog,/resolveMobileNavigation\(navigation.baseMobile,navigation.groups.value,draft.value\)/)
 assert.match(nav,/mobileRouteOwner\(r.path,props.mobile\)/);assert.match(nav,/owner===n\[0\]/);assert.match(nav,/\.mobile-nav \.nav-item span\{[^}]*flex:none[^}]*text-overflow:ellipsis/);assert.match(nav,/playbackLink\(r,n\[0\]\)/);assert.match(nav,/replacePlaybackLink\(r,playbackLink/)
})
